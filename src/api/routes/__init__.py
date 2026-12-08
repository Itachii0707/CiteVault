# Routes package
from .conversations import router as conversations_router
from .documents import router as documents_router
from .evaluation import router as evaluation_router
from .query import router as query_router
from .repositories import router as repositories_router
from .system import router as system_router
from .upload import router as upload_router
from .workspaces import router as workspaces_router

__all__ = [
    "conversations_router",
    "documents_router",
    "evaluation_router",
    "query_router",
    "repositories_router",
    "system_router",
    "upload_router",
    "workspaces_router",
]
