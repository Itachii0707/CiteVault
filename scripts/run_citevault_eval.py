"""Run CiteVault's curated docs+code evaluation benchmark against local Chroma + BM25."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import chromadb

from src.backend import RAGBackend
from src.database import create_db_and_tables, get_engine
from src.domain import SearchResult
from src.query_engine.citation_validator import validate_answer_citations


def main() -> None:
    bench_path = ROOT / "data" / "eval" / "citevault_benchmark.json"
    benchmark = json.loads(bench_path.read_text(encoding="utf-8"))

    with tempfile.TemporaryDirectory(dir=ROOT / ".cache" / "tmp") as tmp:
        tmp_path = Path(tmp)
        engine = get_engine("sqlite://")
        create_db_and_tables(engine)
        coll = chromadb.EphemeralClient().create_collection("citevault_eval_bench")
        backend = RAGBackend(engine=engine, collection=coll, workspaces_dir=tmp_path / "ws")

        ws_id = backend.create_workspace("Eval")["id"]
        for doc in benchmark["documents"]:
            p = tmp_path / doc["filename"]
            p.write_text(doc["content"], encoding="utf-8")
            backend.ingest_file(p, workspace_id=ws_id)

        repo_dir = tmp_path / "eval_repo"
        repo_dir.mkdir()
        for cf in benchmark["code_files"]:
            fp = repo_dir / cf["relative_path"]
            fp.parent.mkdir(parents=True, exist_ok=True)
            fp.write_text(cf["content"], encoding="utf-8")
        backend.ingest_repository(source_type="local", source=str(repo_dir), workspace_id=ws_id)

        recalls: list[float] = []
        mrrs: list[float] = []
        citations_ok: list[bool] = []
        per_case: list[dict[str, object]] = []

        for case in benchmark["cases"]:
            res = backend.query(case["question"], top_k=5, workspace_id=ws_id, source_mode=case["source_mode"])
            sources = res["sources"]
            names = [s.get("file_path") or s.get("filename") for s in sources]
            top_score = max((s["score"] for s in sources), default=0.0)

            if case["expected_insufficient"]:
                per_case.append({
                    "id": case["id"],
                    "mode": case["source_mode"],
                    "expected_insufficient": True,
                    "top_score": round(top_score, 4),
                    "confidence": res["confidence"],
                })
                continue

            expected = set(case["expected_sources"])
            hit = any(n in expected for n in names[:5])
            rr = next((1.0 / i for i, n in enumerate(names[:10], start=1) if n in expected), 0.0)
            recalls.append(1.0 if hit else 0.0)
            mrrs.append(rr)

            search_objs = [
                SearchResult(
                    content=s["excerpt"],
                    metadata={k: s[k] for k in ("filename", "file_path") if s.get(k)},
                    score=s["score"],
                    doc_id=s["doc_id"],
                    chunk_id=s["chunk_id"],
                )
                for s in sources
            ]
            cite_report = validate_answer_citations(f"[{names[0]}]" if names else "", search_objs)
            citations_ok.append(bool(cite_report["all_verified"]))
            per_case.append({
                "id": case["id"],
                "mode": case["source_mode"],
                "hit_at_5": hit,
                "rr": round(rr, 4),
                "top_source": names[0] if names else None,
                "confidence": res["confidence"],
            })

        summary = {
            "dataset": benchmark["dataset_name"],
            "answerable_cases": len(recalls),
            "recall_at_5": round(sum(recalls) / len(recalls), 4),
            "mrr_at_10": round(sum(mrrs) / len(mrrs), 4),
            "citation_verification_rate": round(sum(1 for ok in citations_ok if ok) / len(citations_ok), 4),
            "cases": per_case,
        }
        print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
