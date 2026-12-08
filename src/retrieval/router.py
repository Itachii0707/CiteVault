"""Deterministic query router for Document vs. Codebase vs. Combined retrieval."""

from __future__ import annotations

import re

_CODE_EXT_RE = re.compile(r"\b[\w./-]+\.(py|js|jsx|ts|tsx|java|c|cpp|h|hpp|json|toml|yaml|yml)\b", re.I)
_IDENT_RE = re.compile(r"\b[a-z]+_[a-z0-9_]+\b|\b[A-Z][a-zA-Z0-9]+\.[a-zA-Z_]+\b|\b\w+\(\)")
_CODE_KEYWORDS = frozenset(
    {
        "function",
        "method",
        "class",
        "endpoint",
        "route",
        "router",
        "import",
        "module",
        "ast",
        "symbol",
        "stack trace",
        "implementation",
        "codebase",
        "repository",
        "repo",
        "caller",
        "callers",
    }
)
_DOC_KEYWORDS = frozenset(
    {
        "pdf",
        "docx",
        "page",
        "document",
        "report",
        "manual",
        "policy",
        "paper",
        "whitepaper",
        "spreadsheet",
        "csv",
    }
)


def route_query_scope(question: str, explicit_mode: str = "all") -> str:
    """Resolve effective retrieval scope (``all`` | ``document`` | ``repository``)."""
    if explicit_mode in ("document", "repository", "all"):
        return explicit_mode

    # explicit_mode == "auto"
    q_lower = question.lower()
    code_score = 0
    doc_score = 0

    if _CODE_EXT_RE.search(question) or _IDENT_RE.search(question):
        code_score += 2
    for kw in _CODE_KEYWORDS:
        if kw in q_lower:
            code_score += 1
    for kw in _DOC_KEYWORDS:
        if kw in q_lower:
            doc_score += 1

    if code_score > doc_score and code_score > 0:
        return "repository"
    if doc_score > code_score and doc_score > 0:
        return "document"
    return "all"
