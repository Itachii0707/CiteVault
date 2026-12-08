"""
Document management routes:
    GET    /api/documents
    DELETE /api/documents/{doc_id}
    GET    /api/documents/{doc_id}/chunks

Uses the shared RAGBackend (app.state.backend) for all storage operations.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Query, status

from src.api.dependencies import BackendDep
from src.api.models import DocumentInfo, DocumentReindexRequest

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["documents"])


@router.get(
    "/documents",
    response_model=list[DocumentInfo],
    summary="List all indexed documents",
)
async def list_documents(
    backend: BackendDep,
    workspace_id: str | None = Query(default=None),
) -> list[DocumentInfo]:
    """Return metadata for every document currently indexed in the vector store."""
    entries = backend.list_documents(workspace_id=workspace_id)

    # BUG FIX: Backend returns "id" and "chunks_count" (matching DocumentRecord
    #          field names), not "doc_id" and "chunks" (the old in-memory format).
    return [
        DocumentInfo(
            doc_id=entry["id"],
            filename=entry["filename"],
            chunks=entry["chunks_count"],
            upload_date=datetime.fromisoformat(entry["upload_date"]),
            file_type=entry.get("file_type"),
            file_size_bytes=entry.get("file_size_bytes"),
            workspace_id=entry.get("workspace_id", "default"),
        )
        for entry in entries
    ]


@router.delete(
    "/documents/{doc_id}",
    summary="Delete a document and all its chunks",
    status_code=status.HTTP_200_OK,
)
async def delete_document(doc_id: str, backend: BackendDep) -> dict[str, Any]:
    """Delete a document (and all its indexed chunks) by doc_id.

    Returns a JSON object with 'doc_id', 'chunks_deleted', and 'status'.
    """

    # Check existence
    docs = {d["id"]: d for d in backend.list_documents()}
    if doc_id not in docs:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{doc_id}' not found.",
        )

    try:
        chunks_deleted = backend.delete_document(doc_id)
    except Exception as exc:
        logger.error("Failed to delete document %s: %s", doc_id, exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Deletion failed: {exc}",
        ) from exc

    logger.info("Deleted doc_id=%s (%d chunks)", doc_id, chunks_deleted)
    return {"doc_id": doc_id, "chunks_deleted": chunks_deleted, "status": "deleted"}


@router.get(
    "/documents/{doc_id}/chunks",
    summary="List all chunks for a document",
)
async def get_document_chunks(
    doc_id: str,
    backend: BackendDep,
    full: bool = Query(default=False),
) -> dict[str, Any]:
    """Return all indexed chunks for a specific document."""
    docs = {d["id"]: d for d in backend.list_documents()}
    if doc_id not in docs:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{doc_id}' not found.",
        )

    raw_chunks = backend.get_document_chunks(doc_id)

    chunks = []
    for c in raw_chunks:
        item: dict[str, Any] = {
            "chunk_id": c["chunk_id"],
            "excerpt": c["content"][:300],
            "metadata": c["metadata"],
        }
        if full:
            item["content"] = c["content"]
        chunks.append(item)

    return {
        "doc_id": doc_id,
        "filename": docs[doc_id]["filename"],
        "chunk_count": len(chunks),
        "chunks": chunks,
    }


@router.post(
    "/documents/{doc_id}/reindex",
    summary="Re-parse and re-index a document",
)
async def reindex_document(
    doc_id: str,
    backend: BackendDep,
    body: DocumentReindexRequest | None = None,
) -> dict[str, Any]:
    """Re-chunk and re-index a stored document, replacing stale vectors."""
    req = body or DocumentReindexRequest()
    try:
        res = backend.reindex_document(
            doc_id,
            chunk_size=req.chunk_size,
            chunk_overlap=req.chunk_overlap,
            strategy=req.strategy,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    if res is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Document '{doc_id}' not found.")
    return res
