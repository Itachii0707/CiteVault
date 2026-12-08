"""Repository, symbol, stats, job, and Code Explorer routes for codebase intelligence."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query, Response, status

from src.api.dependencies import BackendDep
from src.api.models import RepositoryCreate, RepositoryInfo, RepositoryRefreshRequest

router = APIRouter(prefix="/api", tags=["repositories"])


@router.get("/repositories", response_model=list[RepositoryInfo])
async def list_repositories(
    backend: BackendDep,
    workspace_id: str | None = Query(default=None),
) -> list[RepositoryInfo]:
    """List indexed repositories, optionally scoped to a workspace."""
    return [RepositoryInfo(**r) for r in backend.list_repositories(workspace_id=workspace_id)]


@router.post("/repositories")
def ingest_repository(
    body: RepositoryCreate,
    backend: BackendDep,
    response: Response,
    background: bool = Query(default=False),
) -> Any:
    """Acquire and index a public GitHub HTTPS repository or local source directory."""
    if background:
        response.status_code = status.HTTP_202_ACCEPTED
        return backend.start_repository_job(
            job_type="repository_ingest",
            workspace_id=body.workspace_id,
            work_fn=lambda: backend.ingest_repository(
                source_type=body.source_type,
                source=body.source,
                workspace_id=body.workspace_id,
                name=body.name,
                github_token=body.github_token,
            ),
        )

    try:
        repo = backend.ingest_repository(
            source_type=body.source_type,
            source=body.source,
            workspace_id=body.workspace_id,
            name=body.name,
            github_token=body.github_token,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    response.status_code = status.HTTP_201_CREATED
    return RepositoryInfo(**repo)


@router.post("/repositories/{repo_id}/refresh")
def refresh_repository(
    repo_id: str,
    backend: BackendDep,
    response: Response,
    background: bool = Query(default=False),
    body: RepositoryRefreshRequest | None = None,
) -> Any:
    """Incrementally re-index a registered repository."""
    token = body.github_token if body else None
    if background:
        response.status_code = status.HTTP_202_ACCEPTED
        return backend.start_repository_job(
            job_type="repository_refresh",
            workspace_id="default",
            target_id=repo_id,
            work_fn=lambda: backend.refresh_repository(repo_id, github_token=token),
        )

    try:
        repo = backend.refresh_repository(repo_id, github_token=token)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    if repo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found.")
    return RepositoryInfo(**repo)


@router.get("/repositories/{repo_id}/files")
async def list_repository_files(repo_id: str, backend: BackendDep) -> dict[str, Any]:
    """Return all indexed source files for a repository."""
    files = backend.get_repository_files(repo_id)
    if files is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found.")
    return {"repo_id": repo_id, "file_count": len(files), "files": files}


@router.get("/repositories/{repo_id}/symbols")
async def list_repository_symbols(
    repo_id: str,
    backend: BackendDep,
    q: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
) -> dict[str, Any]:
    """Return extracted Python/Tree-sitter AST symbols for a repository."""
    symbols = backend.get_repository_symbols(repo_id, query=q, limit=limit)
    if symbols is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found.")
    return {"repo_id": repo_id, "symbol_count": len(symbols), "symbols": symbols}


@router.get("/repositories/{repo_id}/stats")
async def repository_stats(repo_id: str, backend: BackendDep) -> dict[str, Any]:
    """Return language, parser, symbol, and chunk stats for a repository."""
    stats = backend.get_repository_stats(repo_id)
    if stats is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found.")
    return stats


@router.get("/repositories/{repo_id}/dependencies")
async def list_repository_dependencies(
    repo_id: str,
    backend: BackendDep,
    file_path: str | None = Query(default=None),
) -> dict[str, Any]:
    """Return cross-file import/dependency edges for a repository."""
    deps = backend.get_repository_dependencies(repo_id, file_path=file_path)
    if deps is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found.")
    return {
        "repo_id": repo_id,
        "dependency_count": len(deps),
        "dependencies": deps,
    }


@router.get("/repositories/{repo_id}/file")
async def get_repository_file(
    repo_id: str,
    backend: BackendDep,
    path: str = Query(..., min_length=1),
) -> dict[str, Any]:
    """Read an indexed source file and its extracted symbols for Code Explorer."""
    payload = backend.get_repository_file_content(repo_id, path)
    if payload is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source file not found.")
    return payload


@router.delete("/repositories/{repo_id}")
async def delete_repository(repo_id: str, backend: BackendDep) -> dict[str, Any]:
    """Remove a repository's vectors, metadata, and managed clone."""
    deleted = backend.delete_repository(repo_id)
    if deleted is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found.")
    return {"repo_id": repo_id, "chunks_deleted": deleted, "status": "deleted"}


@router.get("/jobs/{job_id}")
async def get_job_status(job_id: str, backend: BackendDep) -> dict[str, Any]:
    """Poll status and result for a background indexing job."""
    job = backend.get_index_job(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    return job
