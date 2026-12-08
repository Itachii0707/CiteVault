"""Workspace management routes: list, create, delete."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from src.api.dependencies import BackendDep
from src.api.models import WorkspaceCreate, WorkspaceInfo

router = APIRouter(prefix="/api", tags=["workspaces"])


@router.get("/workspaces", response_model=list[WorkspaceInfo])
async def list_workspaces(backend: BackendDep) -> list[WorkspaceInfo]:
    """Return all configured workspaces."""
    return [WorkspaceInfo(**w) for w in backend.list_workspaces()]


@router.post(
    "/workspaces",
    response_model=WorkspaceInfo,
    status_code=status.HTTP_201_CREATED,
)
async def create_workspace(body: WorkspaceCreate, backend: BackendDep) -> WorkspaceInfo:
    """Create a new isolated workspace."""
    try:
        ws = backend.create_workspace(body.name, body.description)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return WorkspaceInfo(**ws)


@router.delete("/workspaces/{workspace_id}")
async def delete_workspace(workspace_id: str, backend: BackendDep) -> dict[str, str]:
    """Delete a non-default workspace and purge all owned data."""
    try:
        deleted = backend.delete_workspace(workspace_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found.")
    return {"workspace_id": workspace_id, "status": "deleted"}
