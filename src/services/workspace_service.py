"""Workspace CRUD and cascading deletion service."""

from __future__ import annotations

import shutil
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from sqlmodel import Session, col, select

from src.models.document import DocumentRecord
from src.models.repository import (
    RepositoryDependencyRecord,
    RepositoryFileRecord,
    RepositoryRecord,
    RepositorySymbolRecord,
)
from src.models.workspace import DEFAULT_WORKSPACE_ID, Workspace
from src.vector_store import ChromaVectorStore


class WorkspaceService:
    """Manages isolated workspaces and cascading vector/metadata cleanup."""

    def __init__(
        self,
        *,
        session_factory: Callable[[], Session],
        vector_store: ChromaVectorStore,
    ) -> None:
        self._session = session_factory
        self._vector_store = vector_store

    def list_workspaces(self) -> list[dict[str, Any]]:
        """Return all configured workspaces."""
        with self._session() as session:
            rows = session.exec(select(Workspace).order_by(col(Workspace.created_at).asc())).all()
            return [
                {
                    "id": w.id,
                    "name": w.name,
                    "description": w.description,
                    "created_at": w.created_at.isoformat(),
                }
                for w in rows
            ]

    def create_workspace(self, name: str, description: str = "") -> dict[str, Any]:
        """Create a new isolated workspace."""
        cleaned = name.strip()
        if not cleaned:
            raise ValueError("Workspace name must not be empty.")
        ws_id = f"ws_{uuid.uuid4().hex[:10]}"
        ws = Workspace(id=ws_id, name=cleaned, description=description.strip())
        with self._session() as session:
            session.add(ws)
            session.commit()
            session.refresh(ws)
            return {
                "id": ws.id,
                "name": ws.name,
                "description": ws.description,
                "created_at": ws.created_at.isoformat(),
            }

    def delete_workspace(self, workspace_id: str) -> bool:
        """Delete a non-default workspace and purge all owned documents, repos, and vectors."""
        if workspace_id == DEFAULT_WORKSPACE_ID:
            raise ValueError("Cannot delete the default workspace.")
        with self._session() as session:
            ws = session.get(Workspace, workspace_id)
            if ws is None:
                return False
            self._vector_store.delete_by_where({"workspace_id": workspace_id})
            for doc in session.exec(
                select(DocumentRecord).where(DocumentRecord.workspace_id == workspace_id)
            ).all():
                if doc.stored_path:
                    Path(doc.stored_path).unlink(missing_ok=True)
                session.delete(doc)
            for model in (
                RepositoryFileRecord,
                RepositorySymbolRecord,
                RepositoryDependencyRecord,
            ):
                for row in session.exec(select(model).where(model.workspace_id == workspace_id)).all():
                    session.delete(row)
            for repo in session.exec(
                select(RepositoryRecord).where(RepositoryRecord.workspace_id == workspace_id)
            ).all():
                if repo.source_type == "github" and repo.local_path:
                    shutil.rmtree(repo.local_path, ignore_errors=True)
                session.delete(repo)
            session.delete(ws)
            session.commit()
            return True
