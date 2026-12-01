from app.api.agent import router as agent_router
from app.api.auth import router as auth_router
from app.api.backup import router as backup_router
from app.api.chat import router as chat_router
from app.api.documents import router as documents_router
from app.api.embedding_migration import router as embedding_migration_router
from app.api.evaluation import router as evaluation_router
from app.api.kb_document import chunk_router, document_router
from app.api.kb_document import router as kb_router
from app.api.models import router as models_router
from app.api.observability import router as observability_router
from app.api.retrieval import router as retrieval_router
from app.api.settings import router as settings_router
from app.api.stats import router as stats_router

__all__ = [
    "auth_router",
    "agent_router",
    "chat_router",
    "documents_router",
    "kb_router",
    "chunk_router",
    "document_router",
    "evaluation_router",
    "embedding_migration_router",
    "observability_router",
    "retrieval_router",
    "stats_router",
    "models_router",
    "settings_router",
    "backup_router",
]
