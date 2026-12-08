"""Comprehensive tests for CiteVault offline policy, workspaces, page citations, and codebase intelligence."""

from __future__ import annotations

import uuid
from pathlib import Path
from unittest.mock import patch

import chromadb
import pytest
from fastapi.testclient import TestClient

from src.backend import RAGBackend
from src.codebase.filter import iter_source_files
from src.codebase.parser import parse_python_ast
from src.codebase.validator import validate_github_url, validate_local_directory
from src.database import create_db_and_tables, get_engine
from src.domain import Document
from src.ingestion.chunking import TextChunker
from src.llm_handler import LLMHandler, OfflinePolicyError, ProviderUnavailableError
from src.retrieval.hybrid import BM25HybridRetriever
from src.vector_store import ChromaVectorStore


@pytest.fixture
def isolated_backend():
    engine = get_engine("sqlite://")
    create_db_and_tables(engine)
    coll = ChromaVectorStore.open(
        chromadb.EphemeralClient(), f"test_citevault_{uuid.uuid4().hex}"
    ).collection
    return RAGBackend(engine=engine, collection=coll)


class TestOfflinePolicyAndSystemRoutes:
    def test_offline_mode_blocks_cloud_models_at_handler_boundary(self):
        for cloud_model in ("gpt-4o", "claude-sonnet-4-5", "glm-5.1"):
            with pytest.raises(OfflinePolicyError):
                LLMHandler(model=cloud_model, offline_mode=True)

    def test_offline_mode_blocks_remote_ollama_host(self):
        with pytest.raises(OfflinePolicyError):
            LLMHandler(
                model="qwen2.5-coder:3b",
                ollama_base_url="https://remote-server.example.com:11434",
                offline_mode=True,
            )

    def test_strict_local_mode_surfaces_error_instead_of_dummy(self):
        handler = LLMHandler(
            model="qwen2.5-coder:3b",
            ollama_base_url="http://127.0.0.1:1",  # unused port
            offline_mode=True,
            allow_dummy_fallback=False,
        )
        with pytest.raises(ProviderUnavailableError):
            handler.generate("Hello?")

    def test_api_blocks_cloud_model_in_offline_mode(self, monkeypatch, tmp_path):
        monkeypatch.setenv("APP_OFFLINE_MODE", "true")
        from src.api.main import app

        with TestClient(app) as client:
            sample = tmp_path / "note.txt"
            sample.write_text("CiteVault indexes documents and code locally with citations.", encoding="utf-8")
            with sample.open("rb") as f:
                up = client.post("/api/upload", files={"file": ("note.txt", f, "text/plain")})
            assert up.status_code == 201

            resp = client.post(
                "/api/query",
                json={"query": "What does CiteVault index?", "model": "gpt-4o"},
            )
            assert resp.status_code == 403
            assert "offline mode" in resp.json()["detail"].lower()

    def test_system_status_and_models_hide_cloud_when_offline(self, monkeypatch):
        monkeypatch.setenv("APP_OFFLINE_MODE", "true")
        from src.api.main import app

        with patch("src.api.routes.system.check_ollama_status") as mock_status:
            mock_status.return_value = {
                "reachable": True,
                "base_url": "http://localhost:11434",
                "models": ["qwen2.5-coder:3b"],
                "error": None,
            }
            with TestClient(app) as client:
                sys_res = client.get("/api/system/status")
                assert sys_res.status_code == 200
                body = sys_res.json()
                assert body["app_name"] == "CiteVault"
                assert body["offline_mode"] is True
                assert body["ollama_reachable"] is True

                mod_res = client.get("/api/models")
                assert mod_res.status_code == 200
                providers = {m["provider"] for m in mod_res.json()["models"]}
                assert providers == {"ollama"}


class TestPageAwarePdfCitations:
    def test_chunker_assigns_page_numbers_from_page_spans(self):
        p1 = "Alpha section describes vector indexing on the first page of the manual."
        p2 = "Beta section explains BM25 reciprocal rank fusion on the second page."
        content = f"{p1}\n\n{p2}"
        spans = [(0, len(p1), 1), (len(p1) + 2, len(content), 2)]
        doc = Document(
            content=content,
            metadata={"filename": "manual.pdf", "page_spans": spans},
        )
        chunker = TextChunker(chunk_size=90, chunk_overlap=0, strategy="recursive")
        chunks = chunker.chunk(doc)
        assert len(chunks) >= 2
        pages_by_text = {c.content: c.metadata.get("page_number") for c in chunks}
        assert any(p == 1 and "Alpha" in text for text, p in pages_by_text.items())
        assert any(p == 2 and "Beta" in text for text, p in pages_by_text.items())
        assert all("page_spans" not in c.metadata for c in chunks)


class TestWorkspaceIsolation:
    def test_documents_and_hybrid_retrieval_isolated_per_workspace(
        self, isolated_backend: RAGBackend, tmp_path: Path
    ):
        ws_a = isolated_backend.create_workspace("Workspace A")["id"]
        ws_b = isolated_backend.create_workspace("Workspace B")["id"]

        file_a = tmp_path / "alpha.txt"
        file_a.write_text(
            "Project Alpha uses ZephyrProtocol for offline encrypted storage.",
            encoding="utf-8",
        )
        file_b = tmp_path / "beta.txt"
        file_b.write_text(
            "Project Beta relies on NebulaRouter for local scheduling.",
            encoding="utf-8",
        )

        isolated_backend.ingest_file(file_a, workspace_id=ws_a)
        isolated_backend.ingest_file(file_b, workspace_id=ws_b)

        assert [d["filename"] for d in isolated_backend.list_documents(ws_a)] == ["alpha.txt"]
        assert [d["filename"] for d in isolated_backend.list_documents(ws_b)] == ["beta.txt"]

        hybrid = BM25HybridRetriever(isolated_backend.vector_store)
        hits_a = hybrid.retrieve("NebulaRouter ZephyrProtocol", top_k=5, where={"workspace_id": ws_a})
        hits_b = hybrid.retrieve("NebulaRouter ZephyrProtocol", top_k=5, where={"workspace_id": ws_b})

        assert hits_a and all(h.metadata["workspace_id"] == ws_a for h in hits_a)
        assert all("NebulaRouter" not in h.content for h in hits_a)
        assert hits_b and all(h.metadata["workspace_id"] == ws_b for h in hits_b)
        assert all("ZephyrProtocol" not in h.content for h in hits_b)

        assert isolated_backend.delete_workspace(ws_b) is True
        assert isolated_backend.list_documents(ws_b) == []
        assert len(isolated_backend.list_documents(ws_a)) == 1


class TestCodebaseIntelligence:
    def test_github_url_validation_rejects_unsafe_inputs(self):
        norm, name = validate_github_url("https://github.com/octocat/Hello-World")
        assert norm == "https://github.com/octocat/Hello-World.git"
        assert name == "Hello-World"

        for bad in (
            "http://github.com/octocat/Hello-World",
            "file:///etc/passwd",
            "ssh://git@github.com/octocat/Hello-World",
            "https://user:pass@github.com/octocat/Hello-World",
            "https://gitlab.com/octocat/Hello-World",
            "https://github.com/octocat/Hello-World?token=abc",
            "https://github.com/octocat/..",
        ):
            with pytest.raises(ValueError):
                validate_github_url(bad)

    def test_filter_excludes_secrets_and_build_dirs(self, tmp_path: Path):
        (tmp_path / ".git").mkdir()
        (tmp_path / ".git" / "config").write_text("secret", encoding="utf-8")
        (tmp_path / "node_modules").mkdir()
        (tmp_path / "node_modules" / "pkg.js").write_text("console.log(1)", encoding="utf-8")
        (tmp_path / ".env").write_text("OPENAI_API_KEY=sk-test", encoding="utf-8")
        (tmp_path / "private.pem").write_text("KEY", encoding="utf-8")
        (tmp_path / "app.py").write_text("def hello():\n    return 'hi'\n", encoding="utf-8")

        files = [rel for _, rel, _ in iter_source_files(tmp_path)]
        assert files == ["app.py"]

    def test_python_ast_extracts_exact_symbols_and_lines(self):
        src = (
            "import os\n\n"
            "def authenticate(user: str) -> bool:\n"
            "    return bool(user)\n\n"
            "class Vault:\n"
            "    def open(self) -> str:\n"
            "        return 'ok'\n"
        )
        chunks = parse_python_ast(src, "src/auth.py")
        by_sym = {c.symbol_name: c for c in chunks}
        assert "authenticate" in by_sym
        assert by_sym["authenticate"].start_line == 3
        assert by_sym["authenticate"].end_line == 4
        assert "Vault" in by_sym
        assert by_sym["Vault"].start_line == 6
        assert by_sym["Vault"].end_line == 8

    def test_local_repo_incremental_indexing_query_and_safe_delete(
        self, isolated_backend: RAGBackend, tmp_path: Path
    ):
        repo_dir = tmp_path / "sample_repo"
        repo_dir.mkdir()
        auth_py = repo_dir / "auth.py"
        auth_py.write_text(
            "def verify_local_token(token: str) -> bool:\n"
            "    '''Verify offline session token.'''\n"
            "    return token.startswith('cv_')\n",
            encoding="utf-8",
        )
        utils_py = repo_dir / "utils.py"
        utils_py.write_text("def add_nums(a: int, b: int) -> int:\n    return a + b\n", encoding="utf-8")

        ws_id = isolated_backend.create_workspace("Code WS")["id"]
        created = isolated_backend.ingest_repository(
            source_type="local",
            source=str(repo_dir),
            workspace_id=ws_id,
        )
        repo_id = created["id"]
        assert created["files_count"] == 2
        assert created["files_indexed"] == 2
        assert created["source_label"] == "local:sample_repo"  # raw path not exposed

        # Query in repository mode -> returns file_path and line range citations
        res = isolated_backend.query(
            "Where is verify_local_token implemented?",
            workspace_id=ws_id,
            source_mode="repository",
        )
        assert res["sources"]
        top_src = res["sources"][0]
        assert top_src["source_kind"] == "repository"
        assert top_src["file_path"] == "auth.py"
        assert top_src["start_line"] == 1
        assert top_src["end_line"] == 3

        # Document-only mode finds nothing because only a repository is indexed here
        doc_only = isolated_backend.query(
            "Where is verify_local_token implemented?",
            workspace_id=ws_id,
            source_mode="document",
        )
        assert doc_only["sources"] == []

        # Refresh without edits -> both files skipped
        refreshed_noop = isolated_backend.refresh_repository(repo_id)
        assert refreshed_noop is not None
        assert refreshed_noop["files_skipped"] == 2
        assert refreshed_noop["files_indexed"] == 0

        # Modify one file & delete the other -> incremental index updates cleanly
        auth_py.write_text(
            "def verify_local_token(token: str) -> bool:\n"
            "    return len(token) > 10\n",
            encoding="utf-8",
        )
        utils_py.unlink()
        refreshed = isolated_backend.refresh_repository(repo_id)
        assert refreshed is not None
        assert refreshed["files_indexed"] == 1
        assert refreshed["files_deleted"] == 1
        assert refreshed["files_count"] == 1

        # Code Explorer file read & path-traversal rejection
        file_payload = isolated_backend.get_repository_file_content(repo_id, "auth.py")
        assert file_payload is not None
        assert "verify_local_token" in file_payload["content"]
        assert isolated_backend.get_repository_file_content(repo_id, "../secret.txt") is None

        # Deleting repo removes vectors/records, never the user's local directory
        deleted_chunks = isolated_backend.delete_repository(repo_id)
        assert deleted_chunks is not None and deleted_chunks > 0
        assert repo_dir.exists()
        assert auth_py.exists()


class TestPhase4To8Capabilities:
    def test_zero_outbound_network_during_ingest_and_hybrid_query(self, isolated_backend, monkeypatch, tmp_path):
        import socket

        real_connect = socket.create_connection

        def guarded_connect(address, *args, **kwargs):
            host = address[0] if isinstance(address, tuple) else str(address)
            if host not in ("127.0.0.1", "::1", "localhost"):
                raise RuntimeError(f"Outbound connection forbidden in offline mode: {host}")
            return real_connect(address, *args, **kwargs)

        monkeypatch.setattr(socket, "create_connection", guarded_connect)

        md = tmp_path / "offline_spec.md"
        md.write_text(
            "# Storage Layer\nCiteVault uses SQLite and ChromaDB locally.\n\n"
            "## Retrieval\nHybrid search combines BM25 and dense vectors.\n",
            encoding="utf-8",
        )
        doc = isolated_backend.ingest_file(md)
        assert doc["chunks_count"] >= 1

        res = isolated_backend.query("How does retrieval combine BM25 and dense vectors?")
        assert res["sources"]
        assert "citation_validation" in res
        assert res["sources"][0].get("section") in ("Storage Layer", "Retrieval")

    def test_markdown_html_docx_parsing_and_corrupt_pdf_422_and_reindex(self, tmp_path):
        from docx import Document as DocxDoc
        from fastapi.testclient import TestClient

        from src.api.main import app

        # Corrupt PDF -> HTTP 422 on upload + ErrorResponse shape
        bad_pdf = tmp_path / "corrupt.pdf"
        bad_pdf.write_bytes(b"%PDF-1.4\nnot-a-valid-pdf-body")

        docx_path = tmp_path / "table_sample.docx"
        d = DocxDoc()
        d.add_paragraph("Overview of local inference.")
        tbl = d.add_table(rows=2, cols=2)
        tbl.cell(0, 0).text = "Component"
        tbl.cell(0, 1).text = "Runtime"
        tbl.cell(1, 0).text = "LLM"
        tbl.cell(1, 1).text = "Ollama"
        d.save(str(docx_path))

        with TestClient(app) as client:
            with bad_pdf.open("rb") as f:
                bad_resp = client.post("/api/upload", files={"file": ("corrupt.pdf", f, "application/pdf")})
            assert bad_resp.status_code == 422
            bad_body = bad_resp.json()
            assert bad_body["error"] == "http_422"
            assert bad_body["detail"]

            with docx_path.open("rb") as f:
                ok_resp = client.post(
                    "/api/upload",
                    files={
                        "file": (
                            "table_sample.docx",
                            f,
                            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        )
                    },
                )
            assert ok_resp.status_code == 201
            doc_id = ok_resp.json()["document_id"]

            chunks_full = client.get(f"/api/documents/{doc_id}/chunks", params={"full": "true"})
            assert chunks_full.status_code == 200
            joined = "\n".join(c["content"] for c in chunks_full.json()["chunks"])
            assert "Component | Runtime" in joined
            assert "LLM | Ollama" in joined

            reindexed = client.post(
                f"/api/documents/{doc_id}/reindex",
                json={"chunk_size": 250, "chunk_overlap": 40, "strategy": "fixed"},
            )
            assert reindexed.status_code == 200
            assert reindexed.json()["doc_id"] == doc_id
            assert reindexed.json()["chunks_count"] >= 1

    def test_tree_sitter_ast_symbols_stats_jobs_and_transient_token(self, isolated_backend, tmp_path):
        from fastapi.testclient import TestClient

        from src.api.main import app
        from src.codebase.parser import parse_code_file

        ts_code = (
            "export class AuthService {\n"
            "  verifyToken(token: string): boolean {\n"
            "    return token.length > 0;\n"
            "  }\n"
            "}\n"
            "export function hashKey(input: string): string {\n"
            "  return input;\n"
            "}\n"
        )
        chunks = parse_code_file(ts_code, "auth.ts", "typescript", max_chars=500)
        assert chunks
        assert any(c.parser_kind == "tree_sitter" for c in chunks)
        names = {c.symbol_name for c in chunks}
        assert "AuthService" in names or "hashKey" in names

        java_code = (
            "public class Greeter {\n"
            "  public String hello(String name) {\n"
            "    return \"Hi \" + name;\n"
            "  }\n"
            "}\n"
        )
        j_chunks = parse_code_file(java_code, "Greeter.java", "java", max_chars=500)
        assert j_chunks and j_chunks[0].parser_kind == "tree_sitter"

        repo_dir = tmp_path / "polyglot_repo"
        repo_dir.mkdir()
        (repo_dir / "auth.ts").write_text(ts_code, encoding="utf-8")
        (repo_dir / "Greeter.java").write_text(java_code, encoding="utf-8")

        with TestClient(app) as client:
            job_resp = client.post(
                "/api/repositories",
                params={"background": "true"},
                json={"source_type": "local", "source": str(repo_dir)},
            )
            assert job_resp.status_code == 202
            job_id = job_resp.json()["id"]

            import time

            job_data = None
            for _ in range(40):
                poll = client.get(f"/api/jobs/{job_id}")
                assert poll.status_code == 200
                job_data = poll.json()
                if job_data["status"] in ("completed", "failed"):
                    break
                time.sleep(0.05)

            assert job_data is not None and job_data["status"] == "completed"
            repo_id = job_data["result"]["id"]

            sym_resp = client.get(f"/api/repositories/{repo_id}/symbols", params={"q": "hashKey"})
            assert sym_resp.status_code == 200
            assert any(s["symbol_name"] == "hashKey" for s in sym_resp.json()["symbols"])

            stats_resp = client.get(f"/api/repositories/{repo_id}/stats")
            assert stats_resp.status_code == 200
            stats = stats_resp.json()
            assert stats["files_count"] == 2
            assert stats["symbols_count"] >= 2
            assert "tree_sitter" in stats["parsers"]

        # Verify transient github_token never persists in stored repo records
        with patch("src.codebase.ingestor.subprocess.run") as mock_run:
            from types import SimpleNamespace

            mock_run.return_value = SimpleNamespace(returncode=1, stderr="auth failed ghp_secret123", stdout="")
            with pytest.raises(RuntimeError) as exc_info:
                isolated_backend.ingest_repository(
                    source_type="github",
                    source="https://github.com/example/private-repo",
                    github_token="ghp_secret123",
                )
            assert "ghp_secret123" not in str(exc_info.value)

    def test_intent_router_context_budget_and_citation_validator(self):
        from src.domain import SearchResult
        from src.query_engine.citation_validator import validate_answer_citations
        from src.query_engine.prompt import build_context
        from src.retrieval.router import route_query_scope

        assert route_query_scope("Where is verifyToken defined in auth.ts?", "auto") == "repository"
        assert route_query_scope("Summarize section 2 of the PDF paper", "auto") == "document"
        assert route_query_scope("Explain how CiteVault handles workspaces", "auto") == "all"
        assert route_query_scope("Where is verifyToken defined?", "document") == "document"

        results = [
            SearchResult(
                chunk_id="c1",
                doc_id="d1",
                content="function verify() { return true; } " * 10,
                score=0.9,
                metadata={
                    "filename": "auth.ts",
                    "file_path": "auth.ts",
                    "start_line": 10,
                    "end_line": 15,
                },
            ),
            SearchResult(
                chunk_id="c1_dup",
                doc_id="d1",
                content="function verify() { return true; } " * 10,
                score=0.85,
                metadata={
                    "filename": "auth.ts",
                    "file_path": "auth.ts",
                    "start_line": 10,
                    "end_line": 15,
                },
            ),
            SearchResult(
                chunk_id="c2",
                doc_id="d2",
                content="Extra prose that should be clipped if budget is tight. " * 20,
                score=0.7,
                metadata={
                    "filename": "spec.pdf",
                    "page_number": 2,
                },
            ),
        ]
        ctx = build_context(results, max_chars=500)
        assert len(ctx) <= 500
        assert ctx.count("auth.ts:L10-15") == 1

        report = validate_answer_citations(
            "Verification lives in [auth.ts:L10-15], whereas [ghost.py:L1-5] is invented.",
            results,
        )
        assert report["verified_names"] == ["auth.ts"]
        assert report["unverified_names"] == ["ghost.py"]
        assert report["all_verified"] is False

    def test_service_delegation_and_cross_file_dependencies(self, isolated_backend, tmp_path):
        from fastapi.testclient import TestClient

        from src.api.main import app
        from src.codebase.parser import extract_file_imports
        from src.services import DocumentService, RepositoryService, WorkspaceService

        assert isinstance(isolated_backend.workspace_service, WorkspaceService)
        assert isinstance(isolated_backend.document_service, DocumentService)
        assert isinstance(isolated_backend.repository_service, RepositoryService)

        repo_dir = tmp_path / "dep_repo"
        (repo_dir / "pkg").mkdir(parents=True)
        (repo_dir / "web").mkdir(parents=True)

        (repo_dir / "pkg" / "__init__.py").write_text("", encoding="utf-8")
        (repo_dir / "pkg" / "helpers.py").write_text(
            "def normalize_key(val: str) -> str:\n    return val.strip().lower()\n",
            encoding="utf-8",
        )
        (repo_dir / "pkg" / "service.py").write_text(
            "import json\nfrom .helpers import normalize_key\n\n"
            "def run(val: str) -> str:\n    return json.dumps(normalize_key(val))\n",
            encoding="utf-8",
        )
        (repo_dir / "web" / "api.ts").write_text(
            "export function fetchStatus(): string { return 'ok'; }\n",
            encoding="utf-8",
        )
        (repo_dir / "web" / "app.tsx").write_text(
            "import React from 'react';\n"
            "import { fetchStatus } from './api';\n"
            "export function AppView() { return fetchStatus(); }\n",
            encoding="utf-8",
        )

        py_imports = extract_file_imports(
            (repo_dir / "pkg" / "service.py").read_text(encoding="utf-8"),
            "pkg/service.py",
            "python",
        )
        assert py_imports == ["json", ".helpers"]

        ts_imports = extract_file_imports(
            (repo_dir / "web" / "app.tsx").read_text(encoding="utf-8"),
            "web/app.tsx",
            "tsx",
        )
        assert ts_imports == ["react", "./api"]

        with TestClient(app) as client:
            create_resp = client.post(
                "/api/repositories",
                json={"source_type": "local", "source": str(repo_dir), "name": "dep-repo"},
            )
            assert create_resp.status_code == 201
            repo_id = create_resp.json()["id"]

            deps_resp = client.get(f"/api/repositories/{repo_id}/dependencies")
            assert deps_resp.status_code == 200
            deps_body = deps_resp.json()
            assert deps_body["dependency_count"] >= 4
            edges = {(d["source_file"], d["target_module"]): d["resolved_file"] for d in deps_body["dependencies"]}
            assert edges[("pkg/service.py", ".helpers")] == "pkg/helpers.py"
            assert edges[("pkg/service.py", "json")] is None
            assert edges[("web/app.tsx", "./api")] == "web/api.ts"
            assert edges[("web/app.tsx", "react")] is None

            file_resp = client.get(f"/api/repositories/{repo_id}/file", params={"path": "pkg/service.py"})
            assert file_resp.status_code == 200
            file_deps = file_resp.json()["dependencies"]
            assert any(d["resolved_file"] == "pkg/helpers.py" for d in file_deps)

            stats_resp = client.get(f"/api/repositories/{repo_id}/stats")
            assert stats_resp.status_code == 200
            assert stats_resp.json()["resolved_dependencies_count"] == 2

