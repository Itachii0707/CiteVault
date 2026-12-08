# CiteVault Offline-First Architecture (Phases 0–8)

## Local AI & Zero-Exfiltration Guardrails

1. **Offline Policy Enforcement (`src/config.py`, `src/llm_handler/providers.py`, `src/llm_handler/adapters/base.py`):**
   - `APP_OFFLINE_MODE` defaults to `"true"`, and `STRICT_LOCAL_LLM` defaults to `"true"`.
   - `validate_local_ollama_url()` rejects non-loopback hosts when strict local policy is enabled unless explicitly relaxed via `STRICT_LOCAL_LLM=false`.
   - Non-local cloud adapters (`openai`, `anthropic`) raise `OfflinePolicyError` (HTTP `403`) whenever `is_offline_mode()` is true.
   - `OllamaAdapter` communicates exclusively over HTTP to `OLLAMA_BASE_URL` (default `http://127.0.0.1:11434`). When Ollama is unreachable and `ALLOW_DUMMY_FALLBACK=false`, `ProviderUnavailableError` (HTTP `503`) is returned clearly.
2. **Offline Parsing & AST Indexing:**
   - Python files use Python's stdlib `ast` module.
   - JavaScript, TypeScript, TSX, Java, C, and C++ use compiled `tree-sitter-*` wheels installed in `.venv`, requiring zero runtime grammar downloads.
   - Frontend typography (`@fontsource-variable/geist`) is bundled in `frontend/package.json` rather than fetched from external CDNs.
3. **Observability & Diagnostics:**
   - OpenTelemetry OTLP export in `src/observability.py` initializes only when `OTLP_ENDPOINT` is explicitly set.
   - `GET /api/system/status` exposes live offline flags, Ollama model availability, and `embedding_cache_ready` status from `src/embeddings.py`.
   - Optional private GitHub repository cloning uses a transient in-memory `github_token` written to a temporary `GIT_ASKPASS` script deleted immediately in a `finally` block and masked from logs/errors.
