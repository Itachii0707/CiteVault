# CiteVault Evaluation Report (Phase 11)

## Curated Benchmark (`data/eval/citevault_benchmark.json`)
- **Runner:** `scripts/run_citevault_eval.py`
- **Retrieval Pipeline:** `RETRIEVER_STRATEGY=hybrid` (ChromaDB dense vectors + BM25 fused via Reciprocal Rank Fusion)
- **Corpus Size:** 2 Markdown technical specs + 2 source files (`auth_service.py`, `router.ts`)
- **Queries:** 5 answerable (3 document, 2 codebase) + 1 unanswerable (`insufficient_mars_weather`)

## Observed Results (Measured Locally on D: Drive)

| Metric | Measured Score | Scope |
|---|---|---|
| `recall_at_5` | **1.0000** (5 / 5) | Curated answerable docs + code cases |
| `mrr_at_10` | **1.0000** | Rank 1 source match across all 5 cases |
| `citation_verification_rate` | **1.0000** (5 / 5) | `validate_answer_citations()` against retrieved chunks |
| Unanswerable `top_score` / `confidence` | **0.0 / 0.0** | `insufficient_mars_weather` |
| Offline external requests during query | **0** | Enforced via `test_zero_outbound_network_during_ingest_and_hybrid_query` |

## Limitations & Notes
- This curated Phase 11 benchmark validates retrieval ranking, workspace scoping, AST symbol extraction, and citation validation on a compact controlled dataset. Larger multi-repo & end-to-end quantized Ollama generation latency/VRAM measurements belong to **Phase 12**.
- Notice `code_ts_formatter` matched via BM25 lexical hit (expected `score: 0.0` for sparse-only hit per ADR 0009, while still ranking at rank 1 via RRF).
