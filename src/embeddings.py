"""Local embedding cache verification utilities for offline mode."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from src.config import EMBEDDING_MODEL, EMBEDDING_PROVIDER


def embedding_cache_status() -> dict[str, Any]:
    """Check whether the configured local embedding model cache is present on disk."""
    cache_roots = [
        Path(os.getenv("CHROMA_CACHE_DIR", "")) if os.getenv("CHROMA_CACHE_DIR") else None,
        Path.home() / ".cache" / "chroma" / "onnx_models" / EMBEDDING_MODEL,
        Path(os.getenv("HF_HOME", str(Path.home() / ".cache" / "huggingface"))) / "hub",
    ]
    found_paths: list[str] = []
    for candidate in cache_roots:
        if candidate is not None and candidate.exists():
            if any(candidate.iterdir()):
                found_paths.append(str(candidate))
    return {
        "provider": EMBEDDING_PROVIDER,
        "model": EMBEDDING_MODEL,
        "cache_ready": len(found_paths) > 0,
    }
