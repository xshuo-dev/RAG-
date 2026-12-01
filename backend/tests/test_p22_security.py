"""P22 security regressions: user isolation, upload allowlist, JWT strength."""
import jwt
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings, settings
from app.core.database import Base, get_db
from app.core.security import hash_password
from app.main import app
from app.models.chat import Conversation, Message
from app.models.user import User


@pytest.fixture()
def isolation_client(tmp_path, monkeypatch):
    milvus_path = str(tmp_path / "p22_milvus.db")
    monkeypatch.setattr(settings, "milvus_db_path", milvus_path, raising=False)
    from app.core import milvus as milvus_mod

    milvus_mod.reset_milvus_client(milvus_path)
    engine = create_engine(
        f"sqlite:///{tmp_path / 'p22.db'}", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    with factory() as db:
        owner = User(username="owner", password_hash=hash_password("StrongPass#2026"), role="user")
        intruder = User(
            username="intruder", password_hash=hash_password("StrongPass#2026"), role="admin"
        )
        db.add_all([owner, intruder])
        db.commit()
        conv = Conversation(user_id=owner.id, title="owner private")
        db.add(conv)
        db.commit()
        db.refresh(conv)
        db.add(Message(conversation_id=conv.id, role="user", content="secret question"))
        db.commit()
        ids = {"owner": owner.id, "intruder": intruder.id, "conv": conv.id}

    def _token(user_id: int, role: str) -> str:
        return jwt.encode(
            {"sub": str(user_id), "role": role},
            settings.jwt_secret,
            algorithm="HS256",
        )

    tokens = {
        "owner": _token(ids["owner"], "user"),
        "intruder": _token(ids["intruder"], "admin"),
    }
    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as test_client:
        yield test_client, ids, tokens
    app.dependency_overrides.clear()
    milvus_mod.reset_milvus_client(milvus_path)


def test_conversation_isolation_blocks_cross_user_read(isolation_client):
    client, ids, tokens = isolation_client
    response = client.get(
        f"/api/conversations/{ids['conv']}/messages",
        headers={"Authorization": f"Bearer {tokens['intruder']}"},
    )
    assert response.status_code == 404

    own = client.get(
        f"/api/conversations/{ids['conv']}/messages",
        headers={"Authorization": f"Bearer {tokens['owner']}"},
    )
    assert own.status_code == 200
    assert own.json()[0]["content"] == "secret question"


def test_conversation_isolation_blocks_cross_user_delete(isolation_client):
    client, ids, tokens = isolation_client
    response = client.delete(
        f"/api/conversations/{ids['conv']}",
        headers={"Authorization": f"Bearer {tokens['intruder']}"},
    )
    assert response.status_code == 404


def test_conversation_list_is_scoped_to_user(isolation_client):
    client, _ids, tokens = isolation_client
    listing = client.get(
        "/api/conversations",
        headers={"Authorization": f"Bearer {tokens['intruder']}"},
    )
    assert listing.status_code == 200
    assert listing.json() == []


def test_upload_rejects_disallowed_extension(isolation_client):
    client, _ids, tokens = isolation_client
    response = client.post(
        "/api/documents",
        headers={"Authorization": f"Bearer {tokens['intruder']}"},
        files={"file": ("payload.exe", b"MZ\x90\x00", "application/octet-stream")},
    )
    assert response.status_code == 400
    assert "仅支持上传" in response.json()["detail"]


def test_production_rejects_weak_jwt_secret():
    with pytest.raises(ValidationError):
        Settings(app_env="production", jwt_secret="short")


def test_test_env_allows_empty_jwt_secret():
    configured = Settings(app_env="test", jwt_secret="")
    assert configured.jwt_secret == ""
