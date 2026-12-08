# CiteVault SQLite Database Schema (Phases 0–8)

SQLite runs with `PRAGMA foreign_keys=ON` and SQLModel table initialization plus idempotent column migrations (`_migrate_legacy_columns` in `src/database.py`).

## Tables

### `workspaces` (`src/models/workspace.py`)
- `id` (TEXT PK, `"default"` seeded on startup)
- `name` (TEXT)
- `description` (TEXT)
- `created_at` (DATETIME)

### `documents` (`src/models/document.py`)
- `id` (TEXT PK, SHA-256 content hash)
- `workspace_id` (TEXT indexed, default `"default"`)
- `source_kind` (TEXT, default `"document"`)
- `filename`, `file_type`, `stored_path` (TEXT)
- `file_size_bytes`, `chunks_count` (INTEGER)
- `upload_date` (DATETIME)

### `repositories` (`src/models/repository.py`)
- `id` (TEXT PK)
- `workspace_id` (TEXT indexed)
- `name`, `source_type` (`"github"` | `"local"`), `source_url`, `local_path`, `branch`, `commit_sha`, `status` (TEXT)
- `files_count`, `chunks_count` (INTEGER)
- `last_indexed_at`, `created_at` (DATETIME)

### `repository_files` (`src/models/repository.py`)
- `id` (TEXT PK, `"{repo_id}:{relative_path}"`)
- `repo_id` (TEXT indexed), `workspace_id` (TEXT indexed)
- `file_path`, `language`, `content_hash` (TEXT)
- `chunks_count` (INTEGER), `updated_at` (DATETIME)

### `repository_symbols` (`src/models/repository.py`)
- `id` (TEXT PK, `"{repo_id}:{file_path}:{symbol_name}:{start_line}"`)
- `repo_id` (TEXT indexed), `workspace_id` (TEXT indexed)
- `file_path`, `language`, `symbol_name` (indexed), `symbol_type`, `parser_kind` (TEXT)
- `start_line`, `end_line` (INTEGER)

### `index_jobs` (`src/models/repository.py`)
- `id` (TEXT PK), `workspace_id` (TEXT indexed), `target_id` (TEXT)
- `job_type`, `status`, `detail`, `result_json` (TEXT)
- `created_at`, `updated_at` (DATETIME)

### `conversations`, `messages`, `message_sources` (`src/models/conversation.py`, `src/models/message.py`)
- `conversations`: `id` (UUID PK), `title`, `pinned`, `created_at`, `updated_at`, `share_token` (indexed).
- `messages`: `id` (UUID PK), `conversation_id` (FK -> `conversations.id` `ON DELETE CASCADE`), `role`, `content`, `model`, `created_at`, `token_count`.
- `message_sources`: `id` (INTEGER PK), `message_id` (FK -> `messages.id` `ON DELETE CASCADE`), `doc_id`, `chunk_id`, `filename`, `score`, `excerpt`, `workspace_id`, `source_kind`, `page_number`, `section`, `file_path`, `symbol_name`, `start_line`, `end_line`.
