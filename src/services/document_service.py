"""Document ingestion, deletion, re-indexing, and metadata queries."""

from __future__ import annotations

import hashlib
import logging
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from sqlmodel import Session, col, select

from src.ingestion import DocumentLoader, TextChunker
from src.models.document import DocumentRecord
from src.models.workspace import DEFAULT_WORKSPACE_ID
from src.vector_store import ChromaVectorStore

logger = logging.getLogger(__name__)


class DocumentService:
    """Coordinates file loading, chunking, vector upsert, and SQLite document metadata."""

    def __init__(
        self,
        *,
        session_factory: Callable[[], Session],
        vector_store: ChromaVectorStore,
        loader: DocumentLoader,
        chunker: TextChunker,
        workspaces_dir: Path,
    ) -> None:
        self._session = session_factory
        self._vector_store = vector_store
        self._loader = loader
        self._chunker = chunker
        self._workspaces_dir = workspaces_dir

    def ingest_file(
        self,
        file_path: str | Path,
        original_filename: str | None = None,
        workspace_id: str = DEFAULT_WORKSPACE_ID,
        *,
        chunker: TextChunker | None = None,
        persist_copy: bool = True,
    ) -> dict[str, Any]:
        """Load a file from disk, chunk it, and persist to both stores."""
        path = Path(file_path)
        document = self._loader.load(path)
        if original_filename:
            document.metadata["filename"] = original_filename

        raw_bytes = path.read_bytes()
        file_hash = hashlib.sha256(raw_bytes).hexdigest()
        document.doc_id = (
            file_hash
            if workspace_id == DEFAULT_WORKSPACE_ID
            else f"{workspace_id}:{file_hash}"
        )

        active_chunker = chunker or self._chunker
        chunks = active_chunker.chunk(document)

        if not chunks:
            logger.warning("No chunks produced from '%s'", path.name)
            return {
                "doc_id": document.doc_id,
                "workspace_id": workspace_id,
                "filename": document.metadata.get("filename", path.name),
                "chunks_count": 0,
                "status": "empty",
            }

        metadatas: list[dict[str, Any]] = []
        for c in chunks:
            meta: dict[str, Any] = {
                "doc_id": c.doc_id,
                "workspace_id": workspace_id,
                "source_kind": "document",
                "filename": c.metadata.get("filename", ""),
                "chunk_index": c.metadata.get("chunk_index", 0),
            }
            if c.metadata.get("page_number") is not None:
                meta["page_number"] = int(c.metadata["page_number"])
            if c.metadata.get("section"):
                meta["section"] = str(c.metadata["section"])[:200]
            metadatas.append(meta)

        self._vector_store.upsert(
            ids=[c.chunk_id for c in chunks],
            documents=[c.content for c in chunks],
            metadatas=metadatas,
        )

        stored_path_str = ""
        if persist_copy:
            docs_dir = self._workspaces_dir / workspace_id / "docs"
            docs_dir.mkdir(parents=True, exist_ok=True)
            safe_ext = path.suffix.lower() or ".bin"
            dest = docs_dir / f"{file_hash}{safe_ext}"
            if dest.resolve() != path.resolve():
                dest.write_bytes(raw_bytes)
            stored_path_str = str(dest)

        filename = document.metadata.get("filename", path.name)
        file_type = document.metadata.get("file_type", path.suffix.lstrip("."))
        file_size = document.metadata.get("file_size_bytes", 0)

        record = DocumentRecord(
            id=document.doc_id,
            workspace_id=workspace_id,
            source_kind="document",
            filename=filename,
            file_type=file_type,
            file_size_bytes=file_size,
            chunks_count=len(chunks),
            stored_path=stored_path_str,
        )

        with self._session() as session:
            session.merge(record)
            session.commit()

        logger.info(
            "Ingested '%s' -> doc_id=%s workspace=%s (%d chunks)",
            filename,
            document.doc_id,
            workspace_id,
            len(chunks),
        )
        return {
            "doc_id": document.doc_id,
            "workspace_id": workspace_id,
            "filename": filename,
            "chunks_count": len(chunks),
            "status": "success",
        }

    def ingest_bytes(
        self,
        filename: str,
        data: bytes,
        workspace_id: str = DEFAULT_WORKSPACE_ID,
    ) -> dict[str, Any]:
        """Ingest raw file bytes (e.g. from an upload endpoint)."""
        suffix = Path(filename).suffix
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            tmp.write(data)
            tmp_path = Path(tmp.name)
        try:
            return self.ingest_file(
                tmp_path,
                original_filename=filename,
                workspace_id=workspace_id,
            )
        finally:
            tmp_path.unlink(missing_ok=True)

    def delete_document(self, doc_id: str) -> int:
        """Remove a document from both ChromaDB and SQLite."""
        chunks_deleted = self._vector_store.delete_by_doc_id(doc_id)

        with self._session() as session:
            record = session.get(DocumentRecord, doc_id)
            if record is None:
                return 0
            stored = record.stored_path
            session.delete(record)
            session.commit()
        if stored:
            Path(stored).unlink(missing_ok=True)

        logger.info("Deleted document doc_id=%s (%d chunks)", doc_id, chunks_deleted)
        return chunks_deleted

    def reindex_document(
        self,
        doc_id: str,
        *,
        chunk_size: int | None = None,
        chunk_overlap: int | None = None,
        strategy: str | None = None,
    ) -> dict[str, Any] | None:
        """Re-parse and re-chunk a previously stored document, replacing stale vectors."""
        with self._session() as session:
            record = session.get(DocumentRecord, doc_id)
            if record is None:
                return None
            stored_path = Path(record.stored_path) if record.stored_path else None
            workspace_id = record.workspace_id
            filename = record.filename

        if stored_path is None or not stored_path.is_file():
            raise ValueError("Stored source file is unavailable for re-indexing.")

        custom_chunker = TextChunker(
            chunk_size=chunk_size or self._chunker.chunk_size,
            chunk_overlap=(
                chunk_overlap if chunk_overlap is not None else self._chunker.chunk_overlap
            ),
            strategy=strategy or self._chunker.strategy,
        )
        self._vector_store.delete_by_doc_id(doc_id)
        return self.ingest_file(
            stored_path,
            original_filename=filename,
            workspace_id=workspace_id,
            chunker=custom_chunker,
            persist_copy=True,
        )

    def list_documents(self, workspace_id: str | None = None) -> list[dict[str, Any]]:
        """Return metadata for ingested documents, optionally scoped to a workspace."""
        with self._session() as session:
            stmt = select(DocumentRecord)
            if workspace_id:
                stmt = stmt.where(DocumentRecord.workspace_id == workspace_id)
            records = session.exec(stmt.order_by(col(DocumentRecord.upload_date).desc())).all()
            return [
                {
                    "id": r.id,
                    "workspace_id": r.workspace_id,
                    "filename": r.filename,
                    "file_type": r.file_type,
                    "file_size_bytes": r.file_size_bytes,
                    "chunks_count": r.chunks_count,
                    "upload_date": r.upload_date.isoformat(),
                }
                for r in records
            ]

    def get_document_chunks(self, doc_id: str) -> list[dict[str, Any]]:
        """Return all chunks for a specific document from ChromaDB."""
        return self._vector_store.get_by_doc_id(doc_id)

    def get_stats(self) -> dict[str, Any]:
        """Return combined statistics from both stores."""
        store_stats = self._vector_store.get_stats()
        with self._session() as session:
            doc_count = len(session.exec(select(DocumentRecord)).all())
        return {
            "total_docs": doc_count,
            **store_stats,
        }
