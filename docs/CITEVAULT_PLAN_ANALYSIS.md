# CiteVault — Plan Analysis, Resume Naming & Architecture Deltas

## 1. Resume Naming Recommendation

While `VaultMind` is a clear improvement over `DocuMind AI`, **`*Mind` suffixes are heavily overused** on AI resumes and often read like generic LLM-wrapper projects. For a software/AI engineering resume, **CiteVault** is recommended as the primary title:

- **Recommended Name:** **CiteVault** (`d:\Projects\citevault`)
  - **Resume Title:** `CiteVault — Offline-First Document & Codebase RAG Engine with Verifiable Citations`
  - **Why it works:** Highlights the two concrete technical differentiators in two syllables — **verifiable page/line citations** (grounded retrieval) and a **private local vault** (offline-first execution) — without generic "AI/Mind" buzzwords.
- **Strong Alternatives:**
  1. **TraceVault** — Emphasizes end-to-end chunk -> page/line -> answer traceability.
  2. **CiteBase** — Clean, infrastructure-oriented name for a citation-first knowledge base.
  3. **SourceLens** — Clear for code + document inspection (slightly more common in OSS).
  4. **VaultMind** — Viable fallback if preferred.

---

## 2. Analysis of Master Plan vs. Audited Base Repository (`rag-document-qa`)

Inspecting the actual upstream checkout (`db403fc`) revealed critical discrepancies against the original master plan:

| Plan Assumption | Actual Base Repo State | Required Change |
|---|---|---|
| Phase 7 (BM25 + RRF + Cross-Encoder) is greenfield | Already implemented and wired behind `RETRIEVER_STRATEGY` (`dense`, `hybrid`, `reranked`, `multi_query`) in `src/retrieval/composition.py` | **Preserve & extend** the existing `Retriever` seam for workspace/source scoping; do not build a second RAG engine |
| Evaluation harness needs to be built from scratch | `src/eval/` (offline harness + CLI) and `src/evaluation/` (per-message judges) + `frontend/src/pages/eval-page.tsx` already exist | Keep and connect to CiteVault benchmarks; do not duplicate |
| Ollama adapter means local-first | `src/config.py` defaults to `gpt-5-mini`, `src/llm_handler/providers.py` routes cloud prefixes, and `OllamaAdapter` silently falls back to `DummyAdapter` | Add `APP_OFFLINE_MODE=true`, block cloud providers at the provider boundary (`OfflinePolicyError`), default to local Ollama models, add `/api/system/status` & `/api/models`, and remove cloud options from UI |
| PDFs support page citations | `parse_pdf()` joins all pages with `"\n\n"` and discards per-page boundaries | Preserve 1-based `page_number` metadata per chunk during PDF extraction |
| Single global workspace is fine initially | Single `documents` Chroma collection and no `workspace_id` on `DocumentRecord` | Add `Workspace` entity, SQLite schema migration, metadata scoping in `ChromaVectorStore` and `BM25HybridRetriever` |
| Codebase Q&A missing | Absent | Add `src/codebase/` with safe GitHub HTTPS cloning, read-only local folders, ignore/secret filters, Python `ast` symbol/line-range chunking, incremental hash indexing, and `/api/repositories` + Code Explorer UI |
| Frontend needs 12 separate screens + Monaco immediately | React 19 + Vite 7 + Tailwind 4 + shadcn/@base-ui + `react-syntax-highlighter` already installed; `index.css` loads Google Fonts CDN and has light colors under `.dark` | Remove external Google Fonts CDN (use local `@fontsource-variable/geist`), implement real dark-first theme tokens, consolidate into focused screens, and use `react-syntax-highlighter` with line numbers & citation highlighting |
| MIT license assumed | Upstream README has MIT badge, but no `LICENSE` file exists | Preserve attribution in `NOTICE.md`; do not fabricate a `LICENSE` file |

---

## 3. Changes Implemented in `d:\Projects\citevault`

1. **Offline-First Enforcement & Diagnostics (`src/config.py`, `src/llm_handler/`, `src/api/routes/system.py`)**
2. **Page-Aware PDF Metadata & Extended Citations (`src/ingestion/parsers.py`, `src/ingestion/chunking.py`, `src/api/models.py`)**
3. **Workspace Isolation (`src/models/workspace.py`, `src/database.py`, `src/vector_store.py`, `src/retrieval/`, `src/api/routes/workspaces.py`)**
4. **Codebase Intelligence & Incremental Indexing (`src/codebase/`, `src/models/repository.py`, `src/api/routes/repositories.py`)**
5. **CiteVault Frontend Workspace, Code Explorer & Dark-First Theme (`frontend/src/`)**
