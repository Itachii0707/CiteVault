"""Phase 12 hardware & pipeline stage benchmark script for CiteVault."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import chromadb
import psutil

from src.backend import RAGBackend
from src.codebase.parser import parse_code_file
from src.database import create_db_and_tables, get_engine
from src.ingestion import DocumentLoader, TextChunker
from src.retrieval.dense import DenseRetriever
from src.retrieval.hybrid import BM25HybridRetriever


def _read_gpu_vram_mib() -> dict[str, int | str] | None:
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,memory.total,memory.used", "--format=csv,noheader,nounits"],
            text=True,
            timeout=5,
        ).strip()
        parts = [p.strip() for p in out.splitlines()[0].split(",")]
        return {"name": parts[0], "vram_total_mib": int(parts[1]), "vram_used_mib": int(parts[2])}
    except Exception:
        return None


def main() -> None:
    proc = psutil.Process(os.getpid())
    ram_start_mb = round(proc.memory_info().rss / (1024 * 1024), 2)
    gpu_before = _read_gpu_vram_mib()

    with tempfile.TemporaryDirectory(dir=ROOT / ".cache" / "tmp") as tmp:
        tmp_path = Path(tmp)
        engine = get_engine("sqlite://")
        create_db_and_tables(engine)
        coll = chromadb.EphemeralClient().create_collection("phase12_bench")
        backend = RAGBackend(engine=engine, collection=coll, workspaces_dir=tmp_path / "ws")

        # 1. Document parsing + chunking + ingestion benchmark (12 Markdown docs)
        docs_dir = tmp_path / "docs"
        docs_dir.mkdir()
        doc_files: list[Path] = []
        for i in range(12):
            p = docs_dir / f"guide_{i}.md"
            p.write_text(
                f"# Guide {i}\n"
                + (f"Section {i}: CiteVault uses local ChromaDB HNSW and BM25 rank fusion. " * 25)
                + "\n## Offline Policy\nCloud API calls are blocked when APP_OFFLINE_MODE=true.\n",
                encoding="utf-8",
            )
            doc_files.append(p)

        loader = DocumentLoader()
        chunker = TextChunker(chunk_size=600, chunk_overlap=100)
        t0 = time.perf_counter()
        parsed_chunks = sum(len(chunker.chunk(loader.load(p))) for p in doc_files)
        parse_chunk_ms = round((time.perf_counter() - t0) * 1000, 2)

        t0 = time.perf_counter()
        for p in doc_files:
            backend.ingest_file(p)
        doc_ingest_ms = round((time.perf_counter() - t0) * 1000, 2)

        # 2. Codebase AST parsing + batched ingestion + incremental refresh skip
        repo_dir = tmp_path / "sample_polyglot_repo"
        repo_dir.mkdir()
        for i in range(15):
            (repo_dir / f"mod_{i}.py").write_text(
                f"def handler_{i}(x: int) -> int:\n    '''Compute metric {i}.'''\n    return x + {i}\n",
                encoding="utf-8",
            )
        for i in range(10):
            (repo_dir / f"svc_{i}.ts").write_text(
                f"export function serviceFn{i}(id: string): string {{ return id + '_{i}'; }}\n",
                encoding="utf-8",
            )

        t0 = time.perf_counter()
        ast_total = 0
        for p in sorted(repo_dir.iterdir()):
            lang = "python" if p.suffix == ".py" else "typescript"
            ast_total += len(parse_code_file(p.read_text(encoding="utf-8"), p.name, lang))
        code_parse_ms = round((time.perf_counter() - t0) * 1000, 2)

        t0 = time.perf_counter()
        repo_info = backend.ingest_repository(source_type="local", source=str(repo_dir))
        repo_ingest_ms = round((time.perf_counter() - t0) * 1000, 2)

        t0 = time.perf_counter()
        refresh_info = backend.refresh_repository(repo_info["id"])
        repo_refresh_skip_ms = round((time.perf_counter() - t0) * 1000, 2)

        # 3. Retrieval benchmarks: Dense vs. Hybrid (BM25 + RRF)
        dense = DenseRetriever(backend.vector_store)
        hybrid = BM25HybridRetriever(backend.vector_store)
        # Warm BM25 corpus build vs steady-state query
        t0 = time.perf_counter()
        _ = hybrid.retrieve("How does CiteVault enforce APP_OFFLINE_MODE?", top_k=5)
        hybrid_cold_ms = round((time.perf_counter() - t0) * 1000, 2)

        dense_times: list[float] = []
        hybrid_times: list[float] = []
        queries = [
            "How does CiteVault enforce APP_OFFLINE_MODE?",
            "Where is handler_3 implemented in Python?",
            "Which TypeScript function handles serviceFn4?",
        ]
        for q in queries:
            t0 = time.perf_counter()
            dense.retrieve(q, top_k=5)
            dense_times.append((time.perf_counter() - t0) * 1000)

            t0 = time.perf_counter()
            hybrid.retrieve(q, top_k=5)
            hybrid_times.append((time.perf_counter() - t0) * 1000)

        # 4. Live local Ollama LLM + full RAG end-to-end latency
        t0 = time.perf_counter()
        rag_cold_res, rag_cold_tel = backend.query_with_telemetry(
            "How does CiteVault enforce APP_OFFLINE_MODE?",
            top_k=5,
            model="qwen2.5-coder:3b",
        )
        e2e_cold_ms = round((time.perf_counter() - t0) * 1000, 2)

        t0 = time.perf_counter()
        rag_warm_res, rag_warm_tel = backend.query_with_telemetry(
            "Where is handler_3 implemented in Python?",
            top_k=5,
            model="qwen2.5-coder:3b",
        )
        e2e_warm_ms = round((time.perf_counter() - t0) * 1000, 2)

    ram_peak_mb = round(proc.memory_info().rss / (1024 * 1024), 2)
    gpu_after = _read_gpu_vram_mib()

    report = {
        "hardware": {
            "cpu_logical_cores": psutil.cpu_count(),
            "system_ram_gb": round(psutil.virtual_memory().total / (1024**3), 2),
            "process_rss_start_mb": ram_start_mb,
            "process_rss_end_mb": ram_peak_mb,
            "gpu_before": gpu_before,
            "gpu_after_ollama": gpu_after,
        },
        "ingestion_ms": {
            "docs_parse_and_chunk_12_files": parse_chunk_ms,
            "docs_chunks_produced": parsed_chunks,
            "docs_full_ingest_embed_12_files": doc_ingest_ms,
            "code_ast_parse_25_files": code_parse_ms,
            "code_ast_chunks": ast_total,
            "repo_full_batched_ingest_25_files": repo_ingest_ms,
            "repo_incremental_skip_refresh_25_files": repo_refresh_skip_ms,
            "repo_refresh_skipped_count": refresh_info["files_skipped"] if refresh_info else 0,
        },
        "retrieval_ms": {
            "dense_avg": round(sum(dense_times) / len(dense_times), 2),
            "hybrid_cold_corpus_build": hybrid_cold_ms,
            "hybrid_warm_avg": round(sum(hybrid_times) / len(hybrid_times), 2),
        },
        "generation_and_e2e_ms": {
            "model": "qwen2.5-coder:3b",
            "cold_total_ms": e2e_cold_ms,
            "cold_retrieve_ms": round(rag_cold_tel.retrieve_ms, 2),
            "cold_generate_ms": round(rag_cold_tel.generate_ms, 2),
            "cold_tokens_out": rag_cold_tel.completion_tokens,
            "warm_total_ms": e2e_warm_ms,
            "warm_retrieve_ms": round(rag_warm_tel.retrieve_ms, 2),
            "warm_generate_ms": round(rag_warm_tel.generate_ms, 2),
            "warm_tokens_out": rag_warm_tel.completion_tokens,
            "cold_answer_preview": rag_cold_res["answer"][:140],
            "warm_answer_preview": rag_warm_res["answer"][:140],
        },
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
