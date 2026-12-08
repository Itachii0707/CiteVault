"""Security validators for GitHub repository URLs and local source directories."""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlparse

_GITHUB_PATH_RE = re.compile(r"^/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")


def validate_github_url(raw_url: str) -> tuple[str, str]:
    """Validate and normalize a public GitHub HTTPS URL.

    Blocks non-HTTPS schemes (``file://``, ``ssh://``, ``git://``), embedded
    credentials, non-GitHub hosts, and path-traversal segments.

    Returns:
        ``(normalized_https_url, repo_name)``
    """
    cleaned = raw_url.strip()
    parsed = urlparse(cleaned)
    if parsed.scheme != "https":
        raise ValueError("Only HTTPS GitHub URLs are allowed (https://github.com/owner/repo).")
    if parsed.username or parsed.password:
        raise ValueError("Embedded credentials in repository URLs are not allowed.")
    if (parsed.hostname or "").lower() != "github.com":
        raise ValueError("Only github.com repositories are supported.")
    if parsed.query or parsed.fragment:
        raise ValueError("Repository URL must not contain query parameters or fragments.")

    match = _GITHUB_PATH_RE.match(parsed.path)
    if not match:
        raise ValueError("Expected a repository path of the form https://github.com/<owner>/<repo>.")

    owner, repo = match.group(1), match.group(2)
    if owner in (".", "..") or repo in (".", "..") or ".." in owner or ".." in repo:
        raise ValueError("Invalid repository owner or name.")

    return f"https://github.com/{owner}/{repo}.git", repo


def validate_local_directory(raw_path: str) -> Path:
    """Validate a user-supplied local folder for read-only indexing.

    Rejects missing paths, non-directories, and filesystem roots.
    """
    cleaned = raw_path.strip()
    if not cleaned:
        raise ValueError("Local folder path must not be empty.")
    candidate = Path(cleaned).expanduser()
    try:
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        raise ValueError(f"Local folder does not exist or is inaccessible: {cleaned}") from exc
    if not resolved.is_dir():
        raise ValueError("Path must point to a directory.")
    # Guard against indexing an entire drive root or "/"
    if resolved == resolved.parent:
        raise ValueError("Refusing to index a filesystem root directory.")
    return resolved
