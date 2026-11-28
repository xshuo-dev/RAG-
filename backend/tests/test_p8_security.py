"""P8 tests: security headers and endpoint rate limits."""

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.database import Base, get_db
from app.core.rate_limit import SlidingWindowLimiter
from app.core.security import hash_password
from app.main import app
from app.models.user import User


def _make_user(db, username="admin_user", role="admin"):
    user = User(username=username, password_hash=hash_password("StrongPass#2026"), role=role)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture()
def client(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'p8.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    with factory() as db:
        user = _make_user(db)
        token = jwt.encode(
            {"sub": str(user.id), "role": "admin"},
            settings.jwt_secret,
            algorithm="HS256",
        )

    app.dependency_overrides[get_db] = override_db

    with TestClient(app) as test_client:
        yield test_client, token

    app.dependency_overrides.clear()


def test_security_headers_present(client):
    test_client, token = client
    response = test_client.get("/api/health", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    headers = response.headers
    assert headers.get("x-content-type-options") == "nosniff"
    assert headers.get("x-frame-options") == "DENY"
    assert headers.get("referrer-policy") == "no-referrer"


def test_rate_limiter_blocks_after_limit():
    limiter = SlidingWindowLimiter(limit=2, window=60)
    assert limiter.allow("u1") is True
    assert limiter.allow("u1") is True
    assert limiter.allow("u1") is False


def test_agent_endpoint_rate_limited(client, monkeypatch):
    test_client, token = client
    from app.agent.orchestrator import AgentResult
    from app.api import agent as agent_module

    monkeypatch.setattr(
        agent_module,
        "agent_limiter",
        SlidingWindowLimiter(limit=1, window=60),
    )

    def fake_run(db, scope, question, **kwargs):
        return AgentResult(
            answer="ok",
            sources=[],
            citations={"valid": True, "total": 0},
            plan=[],
            steps=[],
            evidence={"coverage": 0.0, "sufficient": False},
            stop_reason="insufficient_evidence",
            status="PASS",
            answer_mode="extractive",
            evidence_level="EV-S",
            trace={"tool_calls": 0},
        )

    monkeypatch.setattr(agent_module, "run_agent", fake_run)
    body = {"question": "test", "max_steps": 1}
    first = test_client.post("/api/agent/answer", json=body, headers={"Authorization": f"Bearer {token}"})
    assert first.status_code == 200
    second = test_client.post("/api/agent/answer", json=body, headers={"Authorization": f"Bearer {token}"})
    assert second.status_code == 429
