"""System status and local model discovery endpoints for CiteVault."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from src.config import (
    APP_NAME,
    DEFAULT_MODEL,
    EMBEDDING_MODEL,
    EMBEDDING_PROVIDER,
    RETRIEVER_STRATEGY,
    is_offline_mode,
    ollama_base_url,
    strict_local_llm,
)
from src.embeddings import embedding_cache_status
from src.llm_handler.providers import (
    ANTHROPIC_MODELS,
    OLLAMA_DEFAULT_MODELS,
    OPENAI_MODELS,
    check_ollama_status,
)

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/system/status", summary="Get local AI and offline policy diagnostics")
async def system_status() -> dict[str, Any]:
    """Return offline policy flags, Ollama reachability, and runtime defaults."""
    offline = is_offline_mode()
    base_url = ollama_base_url()
    ollama = check_ollama_status(base_url)

    setup_instructions: list[str] = []
    if not ollama["reachable"]:
        setup_instructions.append(
            f"Ollama is not reachable at {base_url}. Start the local Ollama service."
        )
        setup_instructions.append(f"Pull the default local model: ollama pull {DEFAULT_MODEL}")
    elif DEFAULT_MODEL not in ollama["models"]:
        setup_instructions.append(
            f"Default model '{DEFAULT_MODEL}' is not pulled yet. Run: ollama pull {DEFAULT_MODEL}"
        )

    return {
        "app_name": APP_NAME,
        "offline_mode": offline,
        "strict_local_llm": strict_local_llm(),
        "default_model": DEFAULT_MODEL,
        "ollama_base_url": base_url,
        "ollama_reachable": ollama["reachable"],
        "installed_models": ollama["models"],
        "ollama_error": ollama["error"],
        "recommended_models": OLLAMA_DEFAULT_MODELS,
        "embedding_provider": EMBEDDING_PROVIDER,
        "embedding_model": EMBEDDING_MODEL,
        "retriever_strategy": RETRIEVER_STRATEGY,
        "embedding_cache_ready": embedding_cache_status()["cache_ready"],
        "setup_instructions": setup_instructions,
    }


@router.get("/models", summary="List available models respecting offline mode")
async def list_available_models() -> dict[str, Any]:
    """Return installed Ollama models plus recommended local tags (no cloud models when offline)."""
    offline = is_offline_mode()
    base_url = ollama_base_url()
    ollama = check_ollama_status(base_url)
    installed = set(ollama["models"])

    options: list[dict[str, Any]] = []
    seen: set[str] = set()
    for tag in [*ollama["models"], *OLLAMA_DEFAULT_MODELS]:
        if tag in seen:
            continue
        seen.add(tag)
        options.append(
            {
                "value": tag,
                "label": tag,
                "provider": "ollama",
                "installed": tag in installed,
                "hint": "installed" if tag in installed else "pull via ollama",
            }
        )

    if not offline:
        for tag in [*OPENAI_MODELS[:2], *ANTHROPIC_MODELS[:1]]:
            provider = "openai" if tag.startswith("gpt") else "anthropic"
            options.append(
                {
                    "value": tag,
                    "label": tag,
                    "provider": provider,
                    "installed": True,
                    "hint": "cloud",
                }
            )

    return {
        "offline_mode": offline,
        "ollama_reachable": ollama["reachable"],
        "default_model": DEFAULT_MODEL,
        "models": options,
    }
