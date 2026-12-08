# CiteVault API Contracts (Phases 0–8)

All routes share the `/api` prefix. HTTP errors raised via `HTTPException` serialize as `{"error": "http_<status>", "detail": ...}` while keeping FastAPI's `detail` field intact.

## System & Workspaces
- `GET /api/system/status`: Returns `app_name`, `offline_mode`, `strict_local_llm`, `default_model`, `ollama_base_url`, `ollama_reachable`, `installed_models`, `ollama_error`, `recommended_models`, `embedding_provider`, `embedding_model`, `retriever_strategy`, `embedding_cache_ready`, and `setup_instructions`.
- `GET /api/workspaces`: Lists `WorkspaceInfo` objects.
- `POST /api/workspaces`: Creates a workspace (`201 Created`).
- `DELETE /api/workspaces/{workspace_id}`: Deletes a non-default workspace and purges owned records/vectors.

## Documents
- `POST /api/upload`: Multipart upload (`.pdf`, `.docx`, `.txt`, `.md`, `.html`, `.htm`) with optional `workspace_id`, `chunk_size`, `chunk_overlap`, `strategy`. Returns `422` on corrupt/encrypted/empty parse errors.
- `GET /api/documents?workspace_id=...`: Lists indexed `DocumentInfo` entries.
- `GET /api/documents/{doc_id}/chunks?full=false`: Returns chunk metadata and excerpts (or full `content` when `full=true`).
- `POST /api/documents/{doc_id}/reindex`: Re-parses and re-chunks the stored upload copy with optional `chunk_size`, `chunk_overlap`, `strategy`.
- `DELETE /api/documents/{doc_id}`: Deletes document vectors and SQLite metadata.

## Repositories & Background Jobs
- `GET /api/repositories?workspace_id=...`: Lists `RepositoryInfo` records.
- `POST /api/repositories?background=false`: Ingests a `github` HTTPS URL or `local` directory (`201 Created`, or `202 Accepted` returning an `IndexJobRecord` dict when `background=true`). Transient `github_token` is never persisted.
- `POST /api/repositories/{repo_id}/refresh?background=false`: Incrementally re-indexes modified/removed files.
- `GET /api/repositories/{repo_id}/files`: Lists indexed repository files.
- `GET /api/repositories/{repo_id}/symbols?q=...&limit=200`: Searches extracted AST symbols.
- `GET /api/repositories/{repo_id}/stats`: Returns language, parser-kind, symbol, and chunk statistics.
- `GET /api/repositories/{repo_id}/file?path=...`: Returns raw source file contents and file symbols for Code Explorer.
- `DELETE /api/repositories/{repo_id}`: Deletes repository vectors, metadata, and managed clones.
- `GET /api/jobs/{job_id}`: Returns background job status (`pending`, `running`, `completed`, `failed`) and serialized result.

## Query & Conversations
- `POST /api/query`: Runs scoped RAG (`workspace_id`, `source_mode`: `all` | `document` | `repository` | `auto`) returning `answer`, `sources` (with `page_number`, `section`, `file_path`, `symbol_name`, `start_line`, `end_line`), `confidence`, and `telemetry`.
- `WebSocket /api/chat`: Accepts `{"query", "top_k", "model", "conversation_id", "workspace_id", "source_mode"}` and streams `status`, `reasoning`, `token`, `done`, and `telemetry` JSON events.
- `GET/POST/PATCH/DELETE /api/conversations`: Manages persisted multi-turn chats and shared read-only conversation links.
