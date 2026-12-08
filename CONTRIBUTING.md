# Contributing to CiteVault

## Development Environment Rules
- Keep Python `.venv`, package caches (`UV_CACHE_DIR`, `PIP_CACHE_DIR`, `HF_HOME`, `TORCH_HOME`, `OLLAMA_MODELS`), and temp directories isolated inside project folders on `D:`.
- Do not commit runtime databases (`data/`), local caches (`.cache/`), virtual environments (`.venv/`), or local model binaries (`tools/`).
- Treat `src/retrieval/base.py` (`Retriever`) and `src/llm_handler/adapters/base.py` as single architectural seams—extend rather than duplicating RAG pipelines.

## Before Opening a PR
1. Run backend regression, security, and feature suites:
   ```powershell
   .\.venv\Scripts\python.exe -m pytest tests/test_citevault_features.py tests/test_phase11_security_and_eval.py tests/test_phase11_browser_e2e.py -q
   ```
2. Run frontend checks inside `frontend/`:
   ```powershell
   npm.cmd run typecheck
   npm.cmd run lint
   npm.cmd run build
   ```
3. Verify offline zero-egress and workspace isolation tests remain passing.
