"""
Pydantic v2 request/response models for the RAG API.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from src.api.schemas.telemetry import StageTelemetry
from src.config import DEFAULT_MODEL
from src.models.workspace import DEFAULT_WORKSPACE_ID


class QueryRequest(BaseModel):
    """Request body for the query endpoint.

    BUG FIX: The `model` default used to be a hard-coded "gpt-4" which
    drifted from the app-wide DEFAULT_MODEL ("gpt-5-mini") in src/config.py,
    so /api/query and the WebSocket path answered with different models
    for the same user. Now both read from the same constant.

    BUG FIX: Removed the `strategy` field — it was declared but never read
    anywhere in the routes or backend, so accepting it was a lie about API
    capabilities. Add it back once hybrid/rerank is actually wired up.
    """

    query: str = Field(..., min_length=1, max_length=4096, description="The user question.")
    top_k: int = Field(default=5, ge=1, le=50, description="Number of chunks to retrieve.")
    model: str = Field(
        default=DEFAULT_MODEL,
        description="LLM model name to use for answer generation.",
    )
    workspace_id: str = Field(
        default=DEFAULT_WORKSPACE_ID,
        min_length=1,
        max_length=128,
        description="Workspace isolation scope.",
    )
    source_mode: Literal["all", "auto", "document", "repository"] = Field(
        default="all",
        description="Restrict retrieval to documents, repositories, auto-routed scope, or both.",
    )

    model_config = {
        "json_schema_extra": {
            "examples": [{"query": "What is RAG?", "top_k": 5, "model": DEFAULT_MODEL}]
        }
    }


class SourceInfo(BaseModel):
    """Metadata about a single retrieved source chunk."""

    doc_id: str
    chunk_id: str
    filename: str | None = None
    score: float
    excerpt: str = Field(description="Short excerpt from the source chunk.")
    workspace_id: str | None = None
    source_kind: str | None = None
    page_number: int | None = None
    section: str | None = None
    file_path: str | None = None
    repo_id: str | None = None
    symbol_name: str | None = None
    start_line: int | None = None
    end_line: int | None = None


class QueryResponse(BaseModel):
    """Response body for the query endpoint.

    ADDITIVE: `telemetry` was added in Task 5 (Sub-plan 1D). All other fields
    are unchanged. Clients that ignore unknown fields are unaffected.
    """

    answer: str = Field(description="Generated answer.")
    sources: list[SourceInfo] = Field(default_factory=list, description="Retrieved source chunks.")
    confidence: float = Field(ge=0.0, le=1.0, description="Estimated answer confidence (0–1).")
    latency_ms: float = Field(description="Total request latency in milliseconds.")
    # WHY: StageTelemetry carries per-stage timing and token-cost numbers.
    #      Optional with None default so existing callers that construct
    #      QueryResponse without telemetry (e.g., older tests) still validate.
    telemetry: StageTelemetry | None = Field(
        default=None,
        description="Per-stage timing, token counts, and cost for this request.",
    )


class UploadResponse(BaseModel):
    """Response body for the file upload endpoint."""

    document_id: str = Field(description="Unique identifier assigned to the uploaded document.")
    filename: str = Field(description="Original filename.")
    chunks_count: int = Field(ge=0, description="Number of chunks indexed.")
    status: str = Field(description="Processing status: 'success' or 'error'.")
    message: str | None = Field(default=None, description="Optional detail message.")


class DocumentInfo(BaseModel):
    """Metadata for a single indexed document."""

    doc_id: str
    filename: str
    chunks: int = Field(ge=0, description="Number of indexed chunks.")
    upload_date: datetime
    file_type: str | None = None
    file_size_bytes: int | None = None
    workspace_id: str = DEFAULT_WORKSPACE_ID


class DocumentReindexRequest(BaseModel):
    """Optional overrides when re-indexing a stored document."""

    chunk_size: int | None = Field(default=None, ge=100, le=4000)
    chunk_overlap: int | None = Field(default=None, ge=0, le=1000)
    strategy: Literal["fixed", "recursive", "semantic"] | None = None


class WorkspaceCreate(BaseModel):
    """Request body for creating an isolated workspace."""

    name: str = Field(..., min_length=1, max_length=120)
    description: str = Field(default="", max_length=500)


class WorkspaceInfo(BaseModel):
    """Metadata for a workspace."""

    id: str
    name: str
    description: str
    created_at: str


class RepositoryCreate(BaseModel):
    """Request body for registering and indexing a GitHub or local repository."""

    source_type: Literal["github", "local"]
    source: str = Field(..., min_length=1, max_length=1000)
    workspace_id: str = Field(default=DEFAULT_WORKSPACE_ID, min_length=1, max_length=128)
    name: str | None = Field(default=None, max_length=120)
    github_token: str | None = Field(default=None, max_length=500, repr=False)


class RepositoryRefreshRequest(BaseModel):
    """Optional request body for refreshing a private repository without query-string tokens."""

    github_token: str | None = Field(default=None, max_length=500, repr=False)


class RepositoryInfo(BaseModel):
    """Sanitized metadata for a registered repository (never exposes raw local paths)."""

    id: str
    workspace_id: str
    name: str
    source_type: str
    source_label: str
    branch: str
    commit_sha: str
    status: str
    files_count: int
    chunks_count: int
    last_indexed_at: str
    created_at: str
    files_indexed: int | None = None
    files_skipped: int | None = None
    files_deleted: int | None = None


class ErrorResponse(BaseModel):
    """Standard error response body."""

    error: str = Field(description="Short error code or type.")
    detail: str | None = Field(default=None, description="Detailed error message.")
    request_id: str | None = Field(default=None, description="Optional request trace ID.")


# --------------------------------------------------------------------------- #
# Conversation models                                                          #
# --------------------------------------------------------------------------- #

# WHY: Separate Create/Update models from Summary/Detail models.
#      Create/Update carry user input (validated, constrained).
#      Summary/Detail carry server output (includes generated fields like id, timestamps).
#      This is the standard Pydantic "schema separation" pattern.


class ConversationCreate(BaseModel):
    """Request body for creating a new conversation."""

    title: str = Field(default="New Chat", max_length=200, description="Conversation title.")


class ConversationUpdate(BaseModel):
    """Request body for updating a conversation (partial update via PATCH).

    Both fields are optional — only provided fields are applied.
    This is the standard "partial update" pattern for PATCH endpoints.
    """

    title: str | None = Field(default=None, max_length=200, description="New title.")
    pinned: bool | None = Field(default=None, description="Pin/unpin the conversation.")


class ConversationSummary(BaseModel):
    """Lightweight conversation metadata returned in list endpoints.

    WHY separate from ConversationDetail: List endpoints return many conversations.
    Including full message history in each would be wasteful. Summary has just
    enough for a sidebar listing; Detail adds the messages array.
    """

    id: str
    title: str
    pinned: bool
    created_at: str = Field(description="ISO-8601 UTC timestamp.")
    updated_at: str = Field(description="ISO-8601 UTC timestamp.")
    share_token: str | None = Field(
        default=None,
        description="Opaque share token for read-only public access.",
    )


class MessageInfo(BaseModel):
    """A single message within a conversation detail response.

    Mirrors the Message SQLModel table but as a plain Pydantic model —
    decoupling the API response shape from the database schema.
    """

    id: str
    role: str = Field(description="'user' or 'assistant'.")
    content: str
    model: str | None = Field(default=None, description="LLM model (assistant messages only).")
    created_at: str = Field(description="ISO-8601 UTC timestamp.")
    sources: list[SourceInfo] = Field(
        default_factory=list,
        description="Document chunks cited by this message.",
    )


class ConversationDetail(BaseModel):
    """Full conversation with messages — returned by the detail endpoint.

    Extends ConversationSummary conceptually, but uses composition rather than
    inheritance to keep the Pydantic JSON schema clean and explicit.
    """

    id: str
    title: str
    pinned: bool
    created_at: str
    updated_at: str
    share_token: str | None = None
    messages: list[MessageInfo] = Field(
        default_factory=list,
        description="Chronologically ordered messages in this conversation.",
    )
