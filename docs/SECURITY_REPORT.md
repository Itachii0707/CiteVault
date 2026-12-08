# CiteVault Security Audit & Verification Report

## Verified Controls (`tests/test_phase11_security_and_eval.py`)

| Control | Verification | Outcome |
|---|---|---|
| Upload Filename Path Traversal | Uploaded `../../etc/passwd.txt` via `POST /api/upload` (`src/api/routes/upload.py` sanitizes via `Path(raw_name).name`) | **Passed** — stored as `passwd.txt` |
| Unsafe File Type Rejection | Uploaded `.exe` via `POST /api/upload` | **Passed** — rejected with HTTP `415` |
| Upload Size Cap Enforcement | Exceeded `MAX_FILE_SIZE_BYTES` streaming limit via `POST /api/upload` | **Passed** — rejected with HTTP `413` |
| Repository Secret & Artifact Filtering | Indexed mock repo containing `.env`, `.env.local`, `id_rsa`, `cert.pem`, `.git/`, `node_modules/`, and >512 KB files via `iter_source_files()` | **Passed** — only `src/app.py` indexed |
| Unsafe Git URL & Local Path Blocking | Tested `file://`, `ssh://`, `http://`, embedded credential URLs, and non-existent local folders | **Passed** — rejected with `ValueError` / HTTP `400` |
| No Query-String Token Leakage (CWE-598) | Verified `/api/repositories/{repo_id}/refresh` OpenAPI schema accepts `github_token` only in JSON body `RepositoryRefreshRequest` | **Passed** — absent from query parameters |
| HTTP Defense Headers | Verified `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy` middleware in `src/api/main.py` | **Passed** |
| Prompt Injection & Workspace Isolation | Verified `ANSWER_SYSTEM_PROMPT` untrusted-data framing + cross-workspace query separation (`workspace A` vs `workspace B`) | **Passed** — zero cross-workspace leakage |
| Container & Production Compose Hardening | Added non-root `appuser` in `Dockerfile` and `APP_OFFLINE_MODE=true` / `RETRIEVER_STRATEGY=hybrid` defaults in `docker-compose.prod.yml` | **Verified in source** |
| Offline Zero-Egress Enforcement | Patched `socket.create_connection` in `tests/test_citevault_features.py` during document ingestion & hybrid query | **Passed** — 0 outbound non-loopback sockets opened |
