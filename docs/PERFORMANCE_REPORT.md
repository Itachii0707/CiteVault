# CiteVault Hardware & Pipeline Performance Report (Phase 12)

Measured locally via [benchmark_phase12.py](file:///d:/Projects/citevault/scripts/benchmark_phase12.py) against live `Ollama qwen2.5-coder:3b` (`v0.40.21`) isolated on `D:`.

## Test Environment
- **CPU / RAM:** 24 logical CPU cores, `15.73 GB` system RAM
- **GPU:** `NVIDIA GeForce RTX 4050 Laptop GPU` (`6141 MiB` VRAM total)
- **Backend RSS Memory:** `153.23 MB` initial → `216.36 MB` end-of-benchmark (`+63.13 MB`)
- **GPU VRAM Usage:** `212 MiB` idle → `2374 MiB` with `qwen2.5-coder:3b` active (`+2162 MiB`)

## Optimizations Applied
- **Batched Repository Vector Upserts (`src/codebase/ingestor.py`):** Replaced per-file `vector_store.upsert()` micro-calls in `index_repository_tree()` with `64`-chunk batching, reducing ChromaDB ONNX embedding calls and HNSW/BM25 revision bumps across multi-file repositories.
- **Incremental Content-Hash Diffing:** Unchanged repository files skip parsing and re-embedding on refresh via SHA-256 comparisons.
- **Revision-Cached BM25 Corpus (`ChunkCorpus`):** Rebuilds lexical tokenization only when `ChromaVectorStore.revision` advances.

## Measured Stage Latencies

| Stage / Workload | Measured Time | Notes |
|---|---|---|
| Parse & chunk 12 Markdown docs (`60` chunks) | `67.61 ms` | `DocumentLoader` + `TextChunker` |
| Full ingest + embed 12 docs (`60` chunks) | `2013.99 ms` | ChromaDB local ONNX `all-MiniLM-L6-v2` |
| Parse 25 polyglot code files (`15` Python `ast` + `10` TS `tree-sitter`) | `158.79 ms` | `25` AST symbol chunks |
| Full batched ingest 25 code files (`batch_size=64`) | `538.26 ms` | Single batched ChromaDB upsert |
| Unchanged incremental refresh (`25` files skipped) | `5.22 ms` | SHA-256 skip check |
| `DenseRetriever.retrieve()` avg (`85` chunks, `top_k=5`) | `130.19 ms` | Local query embedding + HNSW lookup |
| `BM25HybridRetriever.retrieve()` cold corpus build | `133.18 ms` | Initial `ChunkCorpus` build + RRF |
| `BM25HybridRetriever.retrieve()` warm avg (`top_k=5`) | `128.02 ms` | Reuses cached BM25 corpus |
| End-to-End Hybrid RAG (`qwen2.5-coder:3b`, **cold model**) | `4757.55 ms` | `128.56 ms` retrieve + `4628.78 ms` generate (`29` tokens) |
| End-to-End Hybrid RAG (`qwen2.5-coder:3b`, **warm VRAM**) | `2521.37 ms` | `152.77 ms` retrieve + `2368.43 ms` generate (`20` tokens) |

## Caveats
- Timings reflect a local `85`-chunk test corpus on an otherwise lightly loaded Windows 11 host; larger repositories and multi-model concurrent workloads will scale with total chunks and quantized model size.
