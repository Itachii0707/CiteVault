<div align="center">

<br />

# CiteVault

**Offline-First RAG Engine for Documents & Codebases with Verifiable Citations.**

A local-first Retrieval-Augmented Generation workspace featuring workspace isolation,
hybrid dense + BM25 + RRF retrieval, Python AST & compiled Tree-sitter codebase indexing,
page/section/line-level citations, real-time WebSocket streaming, and local Ollama inference.

<br />

[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?style=flat-square&logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.100+-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/React-19-61DAFB?style=flat-square&logo=react&logoColor=black)](https://react.dev)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.9-3178C6?style=flat-square&logo=typescript&logoColor=white)](https://typescriptlang.org)
[![Vite](https://img.shields.io/badge/Vite-7-646CFF?style=flat-square&logo=vite&logoColor=white)](https://vite.dev)
[![ChromaDB](https://img.shields.io/badge/ChromaDB-1.0-FF6F61?style=flat-square)](https://www.trychroma.com)
[![Notice](https://img.shields.io/badge/Attribution-NOTICE.md-2fbb4f?style=flat-square)](NOTICE.md)

<br />

</div>

---

## Live Demo

Recorded locally from our running CiteVault workspace (`Vite` + `FastAPI` + `ChromaDB` + local `Ollama qwen2.5-coder:3b`):

<p align="center">
  <img src="docs/assets/citevault-demo.gif" alt="CiteVault Live Local Walkthrough — Overview, AST Code Explorer, and Streaming Cited Chat" width="100%" />
</p>

<p align="center">
  <a href="docs/assets/citevault-demo.mp4">Watch / Download 15s HD MP4 Walkthrough (1280×800, 0.57 MB)</a>
</p>

| Workspace Overview | Codebases & AST / Import Explorer | Grounded Streaming Chat & Citations |
| :---: | :---: | :---: |
| ![Overview Dark](docs/assets/overview-dark.png) | ![Code Explorer](docs/assets/code-explorer.png) | ![Chat Citations](docs/assets/chat-citations.png) |

---

## Highlights

- **Offline-First Local AI Guardrails** — `APP_OFFLINE_MODE=true` blocks cloud LLM model prefixes at the provider boundary (`OfflinePolicyError` HTTP `403`), enforces loopback Ollama endpoints, and keeps runtime telemetry local unless `OTLP_ENDPOINT` is set.
- **Polyglot Codebase Intelligence & Explorer** — indexes GitHub HTTPS repos (with ephemeral `GIT_ASKPASS` tokens never stored in DB/logs) or local folders using Python `ast` and compiled `tree-sitter` binary wheels (`.js`, `.jsx`, `.ts`, `.tsx`, `.java`, `.c`, `.cpp`, `.h`, `.hpp`), extracts cross-file Python & JS/TS import-dependency edges (`/api/repositories/{repo_id}/dependencies`), performs SHA-256 incremental refresh, and links clickable `file_path:L<start>-<end>` citations into the 3-pane explorer.
- **Page- & Section-Aware Document RAG** — ingests PDF, DOCX (with tables), Markdown, HTML, TXT, CSV, and JSON with PDF `page_number`, heading `section` provenance, corrupt/encrypted upload error handling (`422`), full-chunk inspection, and document re-indexing.
- **Workspace-Scoped Hybrid Retrieval** — ChromaDB dense vectors + BM25 fused with Reciprocal Rank Fusion (`RETRIEVER_STRATEGY=hybrid`), intent scope routing (`All` / `Docs` / `Code` / `Auto`), deduplicated context budgeting, and post-generation citation validation.
- **Minimal Modern AI-Native UI** — top workspace bar (workspace switcher, local model selector, Top-K, offline status, Light/Dark toggle), centered `48rem` streaming chat with clickable inline citation pills & Sources inspector, `/overview`, `/upload`, `/documents`, `/repositories` (modal ingestion + AST Symbols & Outgoing Imports), `/eval`, `/settings`, and `Ctrl+K` Command Palette.

---

## Quick Start (Windows / D:-Isolated Local Setup)

Copy [.env.example](.env.example) to `.env` if you wish to override defaults.

### 1. Local Ollama (Isolated on Project Drive)

```powershell
# Start portable Ollama on 127.0.0.1:11434 (models & caches kept inside .cache\ollama)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_ollama.ps1

# Pull default local model into project cache (once)
.\tools\ollama\ollama.exe pull qwen2.5-coder:3b
```

### 2. Backend & Frontend

```powershell
# Backend (.venv on Python 3.12)
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 127.0.0.1 --port 8001

# Frontend (separate terminal)
cd frontend
npm.cmd run dev -- --host 127.0.0.1 --port 3000
```

| Service | URL |
|---|---|
| Web UI | [http://127.0.0.1:3000](http://127.0.0.1:3000) |
| FastAPI API | [http://127.0.0.1:8001](http://127.0.0.1:8001) |
| OpenAPI Docs | [http://127.0.0.1:8001/docs](http://127.0.0.1:8001/docs) |

---

## Documentation & Reports

- [System Architecture](docs/SYSTEM_ARCHITECTURE.md)
- [API Contracts](docs/API_CONTRACTS.md)
- [Database Schema](docs/DATABASE_SCHEMA.md)
- [Offline Architecture](docs/OFFLINE_ARCHITECTURE.md)
- [Design System](docs/DESIGN_SYSTEM.md)
- [Evaluation Report](docs/EVALUATION_REPORT.md) (`recall_at_5: 1.0`, `mrr_at_10: 1.0`, `citation_verification_rate: 1.0` on curated benchmark)
- [Performance Report](docs/PERFORMANCE_REPORT.md) (measured on 24-core i7 / 16 GB RAM / RTX 4050 6 GB + live `qwen2.5-coder:3b`)
- [Security Report](docs/SECURITY_REPORT.md)
- [Plan vs. Upstream Delta Analysis](docs/CITEVAULT_PLAN_ANALYSIS.md)

---

## Verification Commands

```powershell
# Backend security, feature, retrieval, and API tests
.\.venv\Scripts\python.exe -m pytest tests/test_citevault_features.py tests/test_phase11_security_and_eval.py -v

# Headless Chrome E2E browser suite
.\.venv\Scripts\python.exe -m pytest tests/test_phase11_browser_e2e.py -v

# Curated benchmark & stage latency runner
.\.venv\Scripts\python.exe scripts/run_citevault_eval.py
.\.venv\Scripts\python.exe scripts/benchmark_phase12.py

# Frontend checks
cd frontend
npm.cmd run typecheck
npm.cmd run lint
npm.cmd run build
```

---

## Attribution & Licensing

See [NOTICE.md](NOTICE.md). Derived from `elkaix/rag-document-qa` (`db403fc`) by Mohamed Elkholy; upstream has no declared `LICENSE` file in that commit, so attribution is preserved in `NOTICE.md` without asserting an upstream license grant on the author's behalf.
