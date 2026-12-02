"""FastAPI 应用入口。"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import (
    agent_router,
    auth_router,
    backup_router,
    chat_router,
    chunk_router,
    document_router,
    documents_router,
    embedding_migration_router,
    evaluation_router,
    kb_router,
    models_router,
    observability_router,
    retrieval_router,
    settings_router,
    stats_router,
)
from app.core.config import settings
from app.core.database import init_db
from app.core.errors import validation_error_detail
from app.core.milvus import init_collections
from app.core.security_headers import add_security_headers
from app.observability.logs import configure_logging
from app.observability.middleware import RequestContextMiddleware
from app.observability.persistence import (
    restore_metrics,
    start_metrics_persistence,
    stop_metrics_persistence,
)
from app.services.llm import active_llm_model, llm_credential_configured

configure_logging()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    # Alembic's fileConfig resets root logging during init_db; re-apply JSON logging.
    configure_logging(force=True)
    init_collections()
    restore_metrics()
    start_metrics_persistence()
    try:
        yield
    finally:
        stop_metrics_persistence()


app = FastAPI(
    title=f"{settings.app_name} API",
    description="基于 LangChain + Milvus + 阿里云百炼的电商商品知识库问答服务",
    version=settings.app_version,
    lifespan=lifespan,
)

app.add_middleware(RequestContextMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID", "X-Trace-ID"],
)
add_security_headers(app)


@app.exception_handler(RequestValidationError)
async def _validation_handler(_: Request, exc: RequestValidationError):
    return JSONResponse(status_code=422, content={"detail": validation_error_detail(exc)})


app.include_router(auth_router)
app.include_router(agent_router)
app.include_router(documents_router)
app.include_router(chat_router)
app.include_router(retrieval_router)
app.include_router(stats_router)
app.include_router(observability_router)
app.include_router(kb_router)
app.include_router(models_router)
app.include_router(settings_router)
app.include_router(backup_router)
app.include_router(embedding_migration_router)
app.include_router(chunk_router)
app.include_router(document_router)
app.include_router(evaluation_router)


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "app": "rag-studio",
        "version": settings.app_version,
        "environment": settings.app_env,
        "providers": {
            "embedding": {
                "provider": settings.embedding_provider,
                "real_external_configured": bool(
                    settings.embedding_provider == "dashscope" and settings.dashscope_api_key
                ),
            },
            "llm": {
                "provider": settings.llm_provider,
                "model": active_llm_model(),
                "real_external_configured": llm_credential_configured(),
            },
            "rerank": {
                "provider": settings.rerank_provider,
                "real_external_configured": bool(
                    settings.rerank_provider == "dashscope" and settings.dashscope_api_key
                ),
            },
        },
    }
