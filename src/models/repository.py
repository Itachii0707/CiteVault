"""Repository and RepositoryFile SQLModel tables for codebase intelligence."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlmodel import Field, SQLModel


class RepositoryRecord(SQLModel, table=True):
    """Metadata for an indexed GitHub or local source-code repository."""

    __tablename__ = "repositories"

    id: str = Field(primary_key=True)
    workspace_id: str = Field(default="default", index=True)
    name: str
    source_type: str  # "github" | "local"
    source_url: str = Field(default="")  # GitHub HTTPS URL (empty for local folders)
    local_path: str = Field(default="")  # Internal read-only or managed clone path; never expose raw
    branch: str = Field(default="")
    commit_sha: str = Field(default="")
    status: str = Field(default="indexed")  # "indexed" | "error"
    files_count: int = Field(default=0)
    chunks_count: int = Field(default=0)
    last_indexed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class RepositoryFileRecord(SQLModel, table=True):
    """Per-file content-hash tracking for incremental repository re-indexing."""

    __tablename__ = "repository_files"

    id: str = Field(primary_key=True)  # "{repo_id}:{relative_path}"
    repo_id: str = Field(index=True)
    workspace_id: str = Field(default="default", index=True)
    file_path: str
    language: str = Field(default="text")
    content_hash: str
    chunks_count: int = Field(default=0)
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class RepositorySymbolRecord(SQLModel, table=True):
    """Extracted AST symbol index for fast symbol browsing and lookup."""

    __tablename__ = "repository_symbols"

    id: str = Field(primary_key=True)  # "{repo_id}:{file_path}:{symbol_name}:{start_line}"
    repo_id: str = Field(index=True)
    workspace_id: str = Field(default="default", index=True)
    file_path: str
    language: str
    symbol_name: str = Field(index=True)
    symbol_type: str
    start_line: int
    end_line: int
    parser_kind: str


class RepositoryDependencyRecord(SQLModel, table=True):
    """Extracted cross-file import/dependency edges for indexed source files."""

    __tablename__ = "repository_dependencies"

    id: str = Field(primary_key=True)  # "{repo_id}:{source_file}:{target_module}"
    repo_id: str = Field(index=True)
    workspace_id: str = Field(default="default", index=True)
    source_file: str = Field(index=True)
    target_module: str
    resolved_file: str | None = Field(default=None)
    language: str


class IndexJobRecord(SQLModel, table=True):
    """Observable background indexing job status."""

    __tablename__ = "index_jobs"

    id: str = Field(primary_key=True)
    workspace_id: str = Field(default="default", index=True)
    target_id: str = Field(default="")
    job_type: str  # "repository_ingest" | "repository_refresh" | "document_reindex"
    status: str = Field(default="pending")  # "pending" | "running" | "completed" | "failed"
    detail: str = Field(default="")
    result_json: str = Field(default="")
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
