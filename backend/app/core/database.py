"""数据库会话管理：SQLAlchemy 2.x + SQLite（写法兼容 PostgreSQL）。"""
from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, event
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


def init_db() -> None:
    """建表并执行安全的管理员引导（绝不创建固定弱口令）。"""
    import app.models  # noqa: F401 确保模型注册

    Base.metadata.create_all(engine)

    from app.core.bootstrap import ensure_admin

    with SessionLocal() as db:
        ensure_admin(db)
