# CiteVault System Architecture (Phases 0–8)

## Overview

CiteVault is a local-first Workspace RAG & Codebase Intelligence platform combining multi-format document ingestion, AST-aware source repository indexing, workspace-scoped hybrid retrieval, and cited streaming Q&A backed by local Ollama models.

## Layered Architecture

```
React + Vite UI (frontend/)
        | REST (/api/*) & WebSocket (/api/chat)
FastAPI Entry Point (src/api/main.py)
  |-- Routers: workspaces, upload, documents, repositories, query,
  |            conversations, evaluation, system
  '-- Uniform HTTPException handler -> {"error", "detail"}
        |
RAGBackend Facade (src/backend.py)
  |-- Document Pipeline: src/ingestion/parsers.py -> chunking.py
  |-- Codebase Pipeline: src/codebase/{validator,filter,parser,ingestor}.py
  |-- Retrieval & Routing: src/retrieval/{router,dense,hybrid,reranker,query_rewriter}.py
  |-- Prompt & Grounding: src/query_engine/{prompt,engine,citation_validator}.py
  '-- LLM Providers: src/llm_handler/{providers.py,adapters/ollama.py}
        |
Persistence Layer
  |-- Vector Store: ChromaVectorStore (src/vector_store.py) with workspace/source filtering
  '-- Metadata Store: SQLite + SQLModel (src/database.py, src/models/)
```

## Retrieval & Grounding Flow

1. `route_query_scope(question, explicit_mode)` resolves `"auto"` to `"repository"`, `"document"`, or `"all"` (explicit `"document"` / `"repository"` / `"all"` choices always pass through unchanged).
2. `RAGBackend._scope_where(workspace_id, source_mode)` builds metadata constraints (`workspace_id`, optional `source_kind`).
3. The configured retriever (`RETRIEVER_STRATEGY=hybrid` by default: `BM25HybridRetriever` over `ChunkCorpus` + `DenseRetriever` fused via Reciprocal Rank Fusion) returns candidate `SearchResult` chunks.
4. `build_context(results, max_chars=MAX_CONTEXT_CHARS)` deduplicates repeated `(doc_id, content)` spans, formats citations (`[filename p.<page>]`, `[file_path:L<start>-<end>]`, or `[filename]`), and bounds total context size.
5. `validate_answer_citations(answer, results)` checks cited tokens against retrieved chunks and reports grounding diagnostics on `/api/query`.

## Codebase Intelligence Flow

1. `validate_github_url()` / `validate_local_directory()` enforce scheme/path safety before acquisition.
2. `clone_or_pull_github_repo()` runs shallow git operations inside managed `WORKSPACES_DIR` storage, using an ephemeral `GIT_ASKPASS` helper only when a transient `github_token` is supplied and deleting it in `finally`.
3. `iter_source_files()` skips binaries, lockfiles, vendored/build dirs, and oversized files.
4. `parse_code_file()` extracts AST symbol chunks using Python `ast` for `.py`, offline `tree-sitter` binary grammars for `.js/.jsx/.ts/.tsx/.java/.c/.cpp/.h/.hpp`, and `line_window` chunking otherwise.
5. `index_repository_tree()` performs SHA-256 incremental diffing per file and updates `repository_files`, `repository_symbols`, and Chroma chunks.
