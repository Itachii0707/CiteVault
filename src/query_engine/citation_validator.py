"""Post-generation citation validation against retrieved source chunks."""

from __future__ import annotations

import re
from typing import Any

from src.domain import SearchResult

# Match bracketed citations such as [auth.py:L1-L10], [manual.pdf p.3], or [doc.txt]
_BRACKET_CITE_RE = re.compile(r"\[([A-Za-z0-9_./-]+\.[A-Za-z0-9]{1,8})(?:[^\]]*)\]")


def validate_answer_citations(answer: str, retrieved: list[SearchResult]) -> dict[str, Any]:
    """Verify any explicit file/source references in ``answer`` against ``retrieved`` chunks."""
    if not retrieved:
        return {
            "has_retrieved_context": False,
            "cited_names": [],
            "verified_names": [],
            "unverified_names": _extract_cited_names(answer),
            "all_verified": len(_extract_cited_names(answer)) == 0,
        }

    known_names: set[str] = set()
    for r in retrieved:
        for key in ("filename", "file_path"):
            val = r.metadata.get(key)
            if isinstance(val, str) and val:
                known_names.add(val)
                known_names.add(val.rsplit("/", 1)[-1])

    cited = _extract_cited_names(answer)
    verified = [c for c in cited if c in known_names or c.rsplit("/", 1)[-1] in known_names]
    unverified = [c for c in cited if c not in verified]
    return {
        "has_retrieved_context": True,
        "cited_names": cited,
        "verified_names": verified,
        "unverified_names": unverified,
        "all_verified": len(unverified) == 0,
    }


def _extract_cited_names(text: str) -> list[str]:
    seen: list[str] = []
    for match in _BRACKET_CITE_RE.finditer(text):
        name = match.group(1)
        if name not in seen:
            seen.append(name)
    return seen
