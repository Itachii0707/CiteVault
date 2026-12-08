"""File filtering rules for repository ingestion — excludes build artifacts, binaries, and secrets."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

IGNORED_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        "node_modules",
        ".venv",
        "venv",
        "env",
        "__pycache__",
        "dist",
        "build",
        "coverage",
        ".cache",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".next",
        ".turbo",
        "target",
        "out",
    }
)

EXTENSION_LANGUAGE: dict[str, str] = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".java": "java",
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".hpp": "cpp",
    ".cc": "cpp",
    ".html": "html",
    ".htm": "html",
    ".css": "css",
    ".md": "markdown",
    ".txt": "text",
    ".json": "json",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".toml": "toml",
}

_SECRET_FILENAMES: frozenset[str] = frozenset(
    {
        ".env",
        ".npmrc",
        ".pypirc",
        ".netrc",
        "id_rsa",
        "id_ed25519",
        "id_ecdsa",
    }
)

_SECRET_EXTENSIONS: frozenset[str] = frozenset({".pem", ".key", ".p12", ".pfx", ".keystore"})

MAX_SOURCE_FILE_BYTES = 512 * 1024  # 512 KB cap per source file


def is_secret_file(path: Path) -> bool:
    """Return True for credential files, dotenv files, and private keys."""
    name = path.name.lower()
    if name in _SECRET_FILENAMES or name.startswith(".env."):
        return True
    if path.suffix.lower() in _SECRET_EXTENSIONS:
        return True
    if name.startswith("id_rsa") or name.startswith("id_ed25519"):
        return True
    return False


def detect_language(path: Path) -> str | None:
    """Return the normalized language name for supported source/doc extensions, else None."""
    return EXTENSION_LANGUAGE.get(path.suffix.lower())


def iter_source_files(root: Path, max_bytes: int = MAX_SOURCE_FILE_BYTES) -> Iterator[tuple[Path, str, str]]:
    """Yield ``(absolute_path, posix_relative_path, language)`` for indexable repository files."""
    resolved_root = root.resolve()
    for dirpath, dirnames, filenames in os.walk(resolved_root, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS and not d.startswith(".git"))
        current_dir = Path(dirpath)
        for fname in sorted(filenames):
            file_path = current_dir / fname
            if file_path.is_symlink():
                continue
            if is_secret_file(file_path):
                continue
            lang = detect_language(file_path)
            if lang is None:
                continue
            try:
                size = file_path.stat().st_size
            except OSError:
                continue
            if size == 0 or size > max_bytes:
                continue
            rel = file_path.relative_to(resolved_root).as_posix()
            yield file_path, rel, lang
