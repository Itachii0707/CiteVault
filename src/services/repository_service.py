"""Repository acquisition, AST symbol/dependency browsing, and background job service."""

from __future__ import annotations

import json
import shutil
import threading
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlmodel import Session, col, select

from src.codebase.filter import iter_source_files
from src.codebase.ingestor import clone_or_pull_github_repo, index_repository_tree, make_repo_id
from src.codebase.parser import parse_code_file
from src.codebase.validator import validate_github_url, validate_local_directory
from src.models.repository import (
    IndexJobRecord,
    RepositoryDependencyRecord,
    RepositoryFileRecord,
    RepositoryRecord,
    RepositorySymbolRecord,
)
from src.models.workspace import DEFAULT_WORKSPACE_ID, Workspace
from src.vector_store import ChromaVectorStore


class RepositoryService:
    """Manages repository ingestion, Code Explorer metadata, imports, and background jobs."""

    def __init__(
        self,
        *,
        session_factory: Callable[[], Session],
        vector_store: ChromaVectorStore,
        workspaces_dir: Path,
    ) -> None:
        self._session = session_factory
        self._vector_store = vector_store
        self._workspaces_dir = workspaces_dir

    @staticmethod
    def repo_summary_dict(
        repo: RepositoryRecord,
        extra: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Shape repository metadata without exposing raw local filesystem paths."""
        out: dict[str, Any] = {
            "id": repo.id,
            "workspace_id": repo.workspace_id,
            "name": repo.name,
            "source_type": repo.source_type,
            "source_label": repo.source_url if repo.source_type == "github" else f"local:{repo.name}",
            "branch": repo.branch,
            "commit_sha": repo.commit_sha,
            "status": repo.status,
            "files_count": repo.files_count,
            "chunks_count": repo.chunks_count,
            "last_indexed_at": repo.last_indexed_at.isoformat(),
            "created_at": repo.created_at.isoformat(),
        }
        if extra:
            for k in ("files_indexed", "files_skipped", "files_deleted"):
                if k in extra:
                    out[k] = extra[k]
        return out

    def ingest_repository(
        self,
        *,
        source_type: str,
        source: str,
        workspace_id: str = DEFAULT_WORKSPACE_ID,
        name: str | None = None,
        github_token: str | None = None,
    ) -> dict[str, Any]:
        """Acquire (GitHub clone or read-only local directory) and index a codebase."""
        repo_id = make_repo_id()
        if source_type == "github":
            normalized_url, inferred_name = validate_github_url(source)
            clone_dir = self._workspaces_dir / workspace_id / "repos" / repo_id
            branch, commit_sha = clone_or_pull_github_repo(
                normalized_url,
                clone_dir,
                refresh=False,
                github_token=github_token,
            )
            repo = RepositoryRecord(
                id=repo_id,
                workspace_id=workspace_id,
                name=(name or inferred_name).strip(),
                source_type="github",
                source_url=normalized_url,
                local_path=str(clone_dir),
                branch=branch,
                commit_sha=commit_sha,
            )
            root_dir = clone_dir
        elif source_type == "local":
            resolved_dir = validate_local_directory(source)
            repo = RepositoryRecord(
                id=repo_id,
                workspace_id=workspace_id,
                name=(name or resolved_dir.name).strip(),
                source_type="local",
                source_url="",
                local_path=str(resolved_dir),
            )
            root_dir = resolved_dir
        else:
            raise ValueError("source_type must be 'github' or 'local'.")

        with self._session() as session:
            if session.get(Workspace, workspace_id) is None:
                session.add(Workspace(id=workspace_id, name=workspace_id))
            session.add(repo)
            session.commit()
            summary = index_repository_tree(
                session=session,
                vector_store=self._vector_store,
                repo=repo,
                root_dir=root_dir,
            )
        return self.repo_summary_dict(repo, extra=summary)

    def refresh_repository(
        self,
        repo_id: str,
        *,
        github_token: str | None = None,
    ) -> dict[str, Any] | None:
        """Incrementally re-index a registered repository (pulling if GitHub)."""
        with self._session() as session:
            repo = session.get(RepositoryRecord, repo_id)
            if repo is None:
                return None
            root_dir = Path(repo.local_path)
            if repo.source_type == "github" and repo.source_url:
                clone_or_pull_github_repo(
                    repo.source_url,
                    root_dir,
                    refresh=True,
                    github_token=github_token,
                )
            elif not root_dir.is_dir():
                raise ValueError("Registered local repository folder is no longer accessible.")
            summary = index_repository_tree(
                session=session,
                vector_store=self._vector_store,
                repo=repo,
                root_dir=root_dir,
            )
            return self.repo_summary_dict(repo, extra=summary)

    def list_repositories(self, workspace_id: str | None = None) -> list[dict[str, Any]]:
        """Return registered repositories, optionally filtered by workspace."""
        with self._session() as session:
            stmt = select(RepositoryRecord)
            if workspace_id:
                stmt = stmt.where(RepositoryRecord.workspace_id == workspace_id)
            rows = session.exec(stmt.order_by(col(RepositoryRecord.created_at).desc())).all()
            return [self.repo_summary_dict(r) for r in rows]

    def get_repository_files(self, repo_id: str) -> list[dict[str, Any]] | None:
        """Return indexed files for a repository."""
        with self._session() as session:
            repo = session.get(RepositoryRecord, repo_id)
            if repo is None:
                return None
            files = session.exec(
                select(RepositoryFileRecord)
                .where(RepositoryFileRecord.repo_id == repo_id)
                .order_by(col(RepositoryFileRecord.file_path).asc())
            ).all()
            return [
                {
                    "file_path": f.file_path,
                    "language": f.language,
                    "chunks_count": f.chunks_count,
                    "content_hash": f.content_hash[:12],
                    "updated_at": f.updated_at.isoformat(),
                }
                for f in files
            ]

    def get_repository_file_content(self, repo_id: str, rel_path: str) -> dict[str, Any] | None:
        """Safely read an indexed source file inside the repository for Code Explorer."""
        with self._session() as session:
            repo = session.get(RepositoryRecord, repo_id)
            if repo is None:
                return None
            root = Path(repo.local_path).resolve()
            candidate = (root / rel_path).resolve()
            if not candidate.is_relative_to(root) or not candidate.is_file():
                return None
            indexed = session.get(RepositoryFileRecord, f"{repo_id}:{rel_path}")
            if indexed is None:
                allowed = {r: lang for _, r, lang in iter_source_files(root)}
                if rel_path not in allowed:
                    return None
                language = allowed[rel_path]
            else:
                language = indexed.language
            text = candidate.read_text(encoding="utf-8", errors="replace")
            symbols = [
                {
                    "symbol_name": c.symbol_name,
                    "symbol_type": c.symbol_type,
                    "start_line": c.start_line,
                    "end_line": c.end_line,
                    "parser_kind": c.parser_kind,
                }
                for c in parse_code_file(text, file_path=rel_path, language=language)
            ]
            deps = session.exec(
                select(RepositoryDependencyRecord)
                .where(RepositoryDependencyRecord.repo_id == repo_id)
                .where(RepositoryDependencyRecord.source_file == rel_path)
                .order_by(col(RepositoryDependencyRecord.target_module).asc())
            ).all()
            return {
                "repo_id": repo_id,
                "file_path": rel_path,
                "language": language,
                "content": text,
                "symbols": symbols,
                "dependencies": [
                    {
                        "source_file": d.source_file,
                        "target_module": d.target_module,
                        "resolved_file": d.resolved_file,
                        "language": d.language,
                    }
                    for d in deps
                ],
            }

    def get_repository_symbols(
        self,
        repo_id: str,
        query: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]] | None:
        """Return extracted AST symbols for a repository, optionally filtered by name."""
        with self._session() as session:
            repo = session.get(RepositoryRecord, repo_id)
            if repo is None:
                return None
            stmt = select(RepositorySymbolRecord).where(RepositorySymbolRecord.repo_id == repo_id)
            if query and query.strip():
                stmt = stmt.where(col(RepositorySymbolRecord.symbol_name).contains(query.strip()))
            rows = session.exec(
                stmt.order_by(
                    col(RepositorySymbolRecord.file_path).asc(),
                    col(RepositorySymbolRecord.start_line).asc(),
                ).limit(limit)
            ).all()
            return [
                {
                    "file_path": s.file_path,
                    "language": s.language,
                    "symbol_name": s.symbol_name,
                    "symbol_type": s.symbol_type,
                    "start_line": s.start_line,
                    "end_line": s.end_line,
                    "parser_kind": s.parser_kind,
                }
                for s in rows
            ]

    def get_repository_dependencies(
        self,
        repo_id: str,
        file_path: str | None = None,
    ) -> list[dict[str, Any]] | None:
        """Return cross-file import/dependency edges for a repository."""
        with self._session() as session:
            repo = session.get(RepositoryRecord, repo_id)
            if repo is None:
                return None
            stmt = select(RepositoryDependencyRecord).where(
                RepositoryDependencyRecord.repo_id == repo_id
            )
            if file_path and file_path.strip():
                stmt = stmt.where(RepositoryDependencyRecord.source_file == file_path.strip())
            rows = session.exec(
                stmt.order_by(
                    col(RepositoryDependencyRecord.source_file).asc(),
                    col(RepositoryDependencyRecord.target_module).asc(),
                )
            ).all()
            return [
                {
                    "source_file": d.source_file,
                    "target_module": d.target_module,
                    "resolved_file": d.resolved_file,
                    "language": d.language,
                }
                for d in rows
            ]

    def get_repository_stats(self, repo_id: str) -> dict[str, Any] | None:
        """Return language, parser, file, symbol, and chunk breakdowns for a repository."""
        with self._session() as session:
            repo = session.get(RepositoryRecord, repo_id)
            if repo is None:
                return None
            files = session.exec(
                select(RepositoryFileRecord).where(RepositoryFileRecord.repo_id == repo_id)
            ).all()
            symbols = session.exec(
                select(RepositorySymbolRecord).where(RepositorySymbolRecord.repo_id == repo_id)
            ).all()
            deps = session.exec(
                select(RepositoryDependencyRecord).where(RepositoryDependencyRecord.repo_id == repo_id)
            ).all()
            languages: dict[str, int] = {}
            for f in files:
                languages[f.language] = languages.get(f.language, 0) + 1
            parsers: dict[str, int] = {}
            for s in symbols:
                parsers[s.parser_kind] = parsers.get(s.parser_kind, 0) + 1
            return {
                "repo_id": repo.id,
                "name": repo.name,
                "workspace_id": repo.workspace_id,
                "files_count": repo.files_count,
                "chunks_count": repo.chunks_count,
                "symbols_count": len(symbols),
                "dependencies_count": len(deps),
                "resolved_dependencies_count": sum(1 for d in deps if d.resolved_file),
                "languages": languages,
                "parsers": parsers,
                "branch": repo.branch,
                "commit_sha": repo.commit_sha,
                "last_indexed_at": repo.last_indexed_at.isoformat(),
            }

    def start_repository_job(
        self,
        *,
        job_type: str,
        workspace_id: str,
        work_fn: Any,
        target_id: str = "",
    ) -> dict[str, Any]:
        """Execute a repository indexing operation asynchronously and track status in SQLite."""
        job_id = f"job_{uuid.uuid4().hex[:12]}"
        job = IndexJobRecord(
            id=job_id,
            workspace_id=workspace_id,
            target_id=target_id,
            job_type=job_type,
            status="running",
            detail="Indexing started",
        )
        with self._session() as session:
            session.add(job)
            session.commit()

        def _runner() -> None:
            try:
                result = work_fn()
                with self._session() as session:
                    row = session.get(IndexJobRecord, job_id)
                    if row is not None:
                        row.status = "completed"
                        row.detail = "Indexing finished"
                        if isinstance(result, dict) and result.get("id"):
                            row.target_id = str(result["id"])
                        row.result_json = json.dumps(result) if result is not None else ""
                        row.updated_at = datetime.now(UTC)
                        session.add(row)
                        session.commit()
            except Exception as exc:
                with self._session() as session:
                    row = session.get(IndexJobRecord, job_id)
                    if row is not None:
                        row.status = "failed"
                        row.detail = str(exc)
                        row.updated_at = datetime.now(UTC)
                        session.add(row)
                        session.commit()

        threading.Thread(target=_runner, daemon=True).start()
        return self.get_index_job(job_id) or {"id": job_id, "status": "running"}

    def get_index_job(self, job_id: str) -> dict[str, Any] | None:
        """Fetch status and result payload for a background indexing job."""
        with self._session() as session:
            row = session.get(IndexJobRecord, job_id)
            if row is None:
                return None
            return {
                "id": row.id,
                "workspace_id": row.workspace_id,
                "target_id": row.target_id,
                "job_type": row.job_type,
                "status": row.status,
                "detail": row.detail,
                "result": json.loads(row.result_json) if row.result_json else None,
                "created_at": row.created_at.isoformat(),
                "updated_at": row.updated_at.isoformat(),
            }

    def delete_repository(self, repo_id: str) -> int | None:
        """Remove a repository's chunks, records, and managed clone (never local user folders)."""
        with self._session() as session:
            repo = session.get(RepositoryRecord, repo_id)
            if repo is None:
                return None
            chunks_deleted = self._vector_store.delete_by_where({"repo_id": repo_id})
            for model in (
                RepositoryFileRecord,
                RepositorySymbolRecord,
                RepositoryDependencyRecord,
            ):
                for row in session.exec(select(model).where(model.repo_id == repo_id)).all():
                    session.delete(row)
            if repo.source_type == "github" and repo.local_path:
                shutil.rmtree(repo.local_path, ignore_errors=True)
            session.delete(repo)
            session.commit()
            return chunks_deleted
