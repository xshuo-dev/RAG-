"""数据库会话管理：SQLAlchemy 2.x + SQLite（写法兼容 PostgreSQL）。"""
from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, event, inspect
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings

Path(settings.sqlite_abs).parent.mkdir(parents=True, exist_ok=True)

engine = create_engine(
    f"sqlite:///{settings.sqlite_abs}",
    connect_args={"check_same_thread": False, "timeout": 30},
    pool_pre_ping=True,
    # 高并发（压测 100 用户）下的兜底容量：短事务为主，正常远用不满
    pool_size=20,
    max_overflow=30,
    pool_timeout=15,
)


@event.listens_for(engine, "connect")
def _configure_sqlite(dbapi_connection, _connection_record) -> None:
    """启用外键、WAL 与忙等待，兼顾本地吞吐和数据一致性。"""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA busy_timeout=30000")
    cursor.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    """FastAPI 依赖：为每个请求提供一个数据库会话，用完自动关闭。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def run_migrations() -> None:
    """Upgrade the database with Alembic, stamping the recovered legacy schema once."""
    from alembic import command
    from alembic.config import Config

    from app.core.config import BASE_DIR
    from app.core.migrations import prepare_config

    config: Config = prepare_config(BASE_DIR)
    tables = set(inspect(engine).get_table_names())
    if "alembic_version" not in tables and "users" in tables:
        command.stamp(config, "0001_legacy_baseline")
    command.upgrade(config, "head")


def init_db() -> None:
    """Migrate schema, bootstrap security, and establish the default knowledge scope."""
    import app.models  # noqa: F401 确保模型注册

    run_migrations()

    from app.core.bootstrap import ensure_admin
    from app.core.knowledge_scope import ensure_default_scope

    with SessionLocal() as db:
        ensure_admin(db)
        ensure_default_scope(db)
        _apply_persisted_overrides(db)


def _apply_persisted_overrides(db) -> None:
    """Re-apply runtime settings saved by the settings/provider admin APIs.

    Without this the API reports an override as effective (``source="override"``)
    while the live process keeps the ``.env`` value after a restart.
    """
    from sqlalchemy import select

    from app.models.settings import AppSetting
    from app.services.settings_service import apply_provider_overrides, apply_runtime_overrides

    rows = list(db.scalars(select(AppSetting)).all())
    runtime_rows = [row for row in rows if row.namespace in {"retrieval", "chunk", "model", "graph"}]
    apply_runtime_overrides(runtime_rows)
    apply_provider_overrides([row for row in rows if row.namespace == "provider"])
