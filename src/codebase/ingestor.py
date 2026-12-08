"""Repository acquisition and incremental content-hash indexing."""

from __future__ import annotations

import logging
import os
import stat
import subprocess
import tempfile
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlmodel import Session, select

from src.codebase.filter import iter_source_files
from src.codebase.parser import extract_file_imports, parse_code_file, resolve_import_target
from src.domain import content_hash
from src.models.repository import (
    RepositoryDependencyRecord,
    RepositoryFileRecord,
    RepositoryRecord,
    RepositorySymbolRecord,
)
from src.vector_store import ChromaVectorStore

logger = logging.getLogger(__name__)


@contextmanager
def _git_env_with_token(github_token: str | None = None):
    """Build git subprocess env; pass optional token ephemerally via GIT_ASKPASS."""
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    askpass_path: Path | None = None
    try:
        if github_token:
            suffix = ".bat" if os.name == "nt" else ".sh"
            fd, raw_path = tempfile.mkstemp(prefix="cv_askpass_", suffix=suffix)
            os.close(fd)
            askpass_path = Path(raw_path)
            # Read token from env var rather than embedding it in the script body
            env["CITEVAULT_GIT_TOKEN"] = github_token
            if os.name == "nt":
                askpass_path.write_text(
                    '@echo off\r\necho %CITEVAULT_GIT_TOKEN%\r\n',
                    encoding="utf-8",
                )
            else:
                askpass_path.write_text(
                    '#!/bin/sh\nprintf "%s\\n" "$CITEVAULT_GIT_TOKEN"\n',
                    encoding="utf-8",
                )
                os.chmod(askpass_path, stat.S_IRUSR | stat.S_IXUSR)
            env["GIT_ASKPASS"] = str(askpass_path)
            env["GIT_USERNAME"] = "x-access-token"
        yield env
    finally:
        if askpass_path is not None:
            askpass_path.unlink(missing_ok=True)


def _git_metadata(repo_dir: Path) -> tuple[str, str]:
    """Read current branch and HEAD commit SHA from a git working tree, if present."""
    if not (repo_dir / ".git").exists():
        return "", ""
    try:
        branch = subprocess.check_output(
            ["git", "-C", str(repo_dir), "rev-parse", "--abbrev-ref", "HEAD"],
            text=True,
            timeout=10,
            stderr=subprocess.DEVNULL,
        ).strip()
        sha = subprocess.check_output(
            ["git", "-C", str(repo_dir), "rev-parse", "--short", "HEAD"],
            text=True,
            timeout=10,
            stderr=subprocess.DEVNULL,
        ).strip()
        return branch, sha
    except Exception:
        return "", ""


def clone_or_pull_github_repo(
    url: str,
    dest_dir: Path,
    *,
    refresh: bool = False,
    github_token: str | None = None,
) -> tuple[str, str]:
    """Clone a validated GitHub HTTPS repository (or pull updates on refresh).

    Never logs or persists ``github_token`` to disk, database, or git config.
    """
    with _git_env_with_token(github_token) as env:
        if refresh and (dest_dir / ".git").exists():
            result = subprocess.run(
                ["git", "-C", str(dest_dir), "pull", "--ff-only"],
                env=env,
                capture_output=True,
                text=True,
                timeout=120,
            )
            if result.returncode != 0:
                err = result.stderr.strip() or result.stdout.strip()
                if github_token:
                    err = err.replace(github_token, "***")
                raise RuntimeError(f"git pull failed: {err}")
        elif not (dest_dir / ".git").exists():
            dest_dir.parent.mkdir(parents=True, exist_ok=True)
            result = subprocess.run(
                ["git", "clone", "--depth", "1", url, str(dest_dir)],
                env=env,
                capture_output=True,
                text=True,
                timeout=120,
            )
            if result.returncode != 0:
                err = result.stderr.strip() or result.stdout.strip()
                if github_token:
                    err = err.replace(github_token, "***")
                raise RuntimeError(f"git clone failed: {err}")
    return _git_metadata(dest_dir)


def _replace_file_symbols(
    session: Session,
    repo: RepositoryRecord,
    rel_path: str,
    language: str,
    code_chunks: list[Any],
) -> None:
    """Replace indexed symbol records for one file cleanly."""
    existing = session.exec(
        select(RepositorySymbolRecord)
        .where(RepositorySymbolRecord.repo_id == repo.id)
        .where(RepositorySymbolRecord.file_path == rel_path)
    ).all()
    for row in existing:
        session.delete(row)

    seen_ids: set[str] = set()
    for chunk in code_chunks:
        if chunk.symbol_type == "block":
            continue
        sym_id = f"{repo.id}:{rel_path}:{chunk.symbol_name}:{chunk.start_line}"
        if sym_id in seen_ids:
            continue
        seen_ids.add(sym_id)
        session.merge(
            RepositorySymbolRecord(
                id=sym_id,
                repo_id=repo.id,
                workspace_id=repo.workspace_id,
                file_path=rel_path,
                language=language,
                symbol_name=chunk.symbol_name,
                symbol_type=chunk.symbol_type,
                start_line=chunk.start_line,
                end_line=chunk.end_line,
                parser_kind=chunk.parser_kind,
            )
        )


def _replace_file_dependencies(
    session: Session,
    repo: RepositoryRecord,
    rel_path: str,
    language: str,
    imports: list[str],
) -> None:
    """Replace indexed import/dependency records for one file cleanly."""
    existing = session.exec(
        select(RepositoryDependencyRecord)
        .where(RepositoryDependencyRecord.repo_id == repo.id)
        .where(RepositoryDependencyRecord.source_file == rel_path)
    ).all()
    for row in existing:
        session.delete(row)

    for target_module in imports:
        dep_id = f"{repo.id}:{rel_path}:{target_module}"
        session.merge(
            RepositoryDependencyRecord(
                id=dep_id,
                repo_id=repo.id,
                workspace_id=repo.workspace_id,
                source_file=rel_path,
                target_module=target_module,
                resolved_file=None,
                language=language,
            )
        )


def _resolve_repo_dependencies(
    session: Session,
    repo_id: str,
    indexed_paths: set[str],
) -> None:
    """Resolve import specifiers across all indexed files in a repository."""
    deps = session.exec(
        select(RepositoryDependencyRecord).where(RepositoryDependencyRecord.repo_id == repo_id)
    ).all()
    for dep in deps:
        resolved = resolve_import_target(
            source_file=dep.source_file,
            target_module=dep.target_module,
            language=dep.language,
            indexed_paths=indexed_paths,
        )
        if dep.resolved_file != resolved:
            dep.resolved_file = resolved
            session.add(dep)


def index_repository_tree(
    *,
    session: Session,
    vector_store: ChromaVectorStore,
    repo: RepositoryRecord,
    root_dir: Path,
) -> dict[str, Any]:
    """Incrementally index all filtered source files under ``root_dir``.

    Compares each file's SHA-256 against ``RepositoryFileRecord``:
      - unchanged files keep their existing vectors untouched;
      - added or modified files replace only their own chunks and symbols;
      - deleted files have their chunks, symbols, and file records removed.
    """
    existing_records = {
        rec.file_path: rec
        for rec in session.exec(
            select(RepositoryFileRecord).where(RepositoryFileRecord.repo_id == repo.id)
        ).all()
    }
    existing_dep_sources = {
        row.source_file
        for row in session.exec(
            select(RepositoryDependencyRecord).where(RepositoryDependencyRecord.repo_id == repo.id)
        ).all()
    }

    seen_paths: set[str] = set()
    files_indexed = 0
    files_skipped = 0
    files_deleted = 0
    deps_backfilled = False
    total_chunks = 0

    upsert_batch_size = 64
    pending_ids: list[str] = []
    pending_docs: list[str] = []
    pending_metas: list[dict[str, Any]] = []

    def _flush_pending_chunks() -> None:
        if not pending_ids:
            return
        vector_store.upsert(ids=pending_ids, documents=pending_docs, metadatas=pending_metas)
        pending_ids.clear()
        pending_docs.clear()
        pending_metas.clear()

    for abs_path, rel_path, language in iter_source_files(root_dir):
        seen_paths.add(rel_path)
        try:
            source_text = abs_path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            logger.warning("Skipping unreadable file %s: %s", rel_path, exc)
            continue

        file_hash = content_hash(source_text)
        prev = existing_records.get(rel_path)
        if prev is not None and prev.content_hash == file_hash:
            if rel_path not in existing_dep_sources:
                _replace_file_dependencies(
                    session,
                    repo,
                    rel_path,
                    language,
                    extract_file_imports(source_text, file_path=rel_path, language=language),
                )
                deps_backfilled = True
            files_skipped += 1
            total_chunks += prev.chunks_count
            continue

        doc_id = f"repo:{repo.id}:{rel_path}"
        if prev is not None:
            vector_store.delete_by_doc_id(doc_id)

        code_chunks = parse_code_file(source_text, file_path=rel_path, language=language)
        if code_chunks:
            for idx, chunk in enumerate(code_chunks):
                chunk_id = content_hash(
                    f"{repo.workspace_id}:{doc_id}:{chunk.start_line}:{chunk.end_line}:{chunk.content}"
                )
                pending_ids.append(chunk_id)
                pending_docs.append(chunk.content)
                pending_metas.append(
                    {
                        "doc_id": doc_id,
                        "workspace_id": repo.workspace_id,
                        "source_kind": "repository",
                        "repo_id": repo.id,
                        "filename": rel_path,
                        "file_path": rel_path,
                        "language": language,
                        "symbol_name": chunk.symbol_name,
                        "symbol_type": chunk.symbol_type,
                        "start_line": chunk.start_line,
                        "end_line": chunk.end_line,
                        "parser_kind": chunk.parser_kind,
                        "chunk_index": idx,
                    }
                )
                if len(pending_ids) >= upsert_batch_size:
                    _flush_pending_chunks()

        _replace_file_symbols(session, repo, rel_path, language, code_chunks)
        _replace_file_dependencies(
            session,
            repo,
            rel_path,
            language,
            extract_file_imports(source_text, file_path=rel_path, language=language),
        )

        rec = RepositoryFileRecord(
            id=f"{repo.id}:{rel_path}",
            repo_id=repo.id,
            workspace_id=repo.workspace_id,
            file_path=rel_path,
            language=language,
            content_hash=file_hash,
            chunks_count=len(code_chunks),
            updated_at=datetime.now(UTC),
        )
        session.merge(rec)
        files_indexed += 1
        total_chunks += len(code_chunks)

    _flush_pending_chunks()

    for rel_path, stale_rec in existing_records.items():
        if rel_path not in seen_paths:
            vector_store.delete_by_doc_id(f"repo:{repo.id}:{rel_path}")
            for sym in session.exec(
                select(RepositorySymbolRecord)
                .where(RepositorySymbolRecord.repo_id == repo.id)
                .where(RepositorySymbolRecord.file_path == rel_path)
            ).all():
                session.delete(sym)
            for dep in session.exec(
                select(RepositoryDependencyRecord)
                .where(RepositoryDependencyRecord.repo_id == repo.id)
                .where(RepositoryDependencyRecord.source_file == rel_path)
            ).all():
                session.delete(dep)
            session.delete(stale_rec)
            files_deleted += 1

    if files_indexed > 0 or files_deleted > 0 or deps_backfilled:
        session.flush()
        _resolve_repo_dependencies(session, repo.id, seen_paths)

    branch, commit_sha = _git_metadata(root_dir)
    if branch:
        repo.branch = branch
    if commit_sha:
        repo.commit_sha = commit_sha
    repo.files_count = len(seen_paths)
    repo.chunks_count = total_chunks
    repo.status = "indexed"
    repo.last_indexed_at = datetime.now(UTC)
    session.add(repo)
    session.commit()

    return {
        "repo_id": repo.id,
        "workspace_id": repo.workspace_id,
        "name": repo.name,
        "files_count": len(seen_paths),
        "chunks_count": total_chunks,
        "files_indexed": files_indexed,
        "files_skipped": files_skipped,
        "files_deleted": files_deleted,
        "branch": repo.branch,
        "commit_sha": repo.commit_sha,
        "status": repo.status,
    }


def make_repo_id() -> str:
    """Return a compact opaque repository identifier."""
    return f"repo_{uuid.uuid4().hex[:12]}"
