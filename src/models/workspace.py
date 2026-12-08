"""Workspace SQLModel table — isolation boundary for documents, repos, and chats."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlmodel import Field, SQLModel

DEFAULT_WORKSPACE_ID = "default"


class Workspace(SQLModel, table=True):
    """Logical workspace isolating ingested documents, repositories, and retrieval."""

    __tablename__ = "workspaces"

    id: str = Field(primary_key=True)
    name: str
    description: str = Field(default="")
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
