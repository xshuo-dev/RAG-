"""Rerank 熔断测试：失败开闸、冷却期跳过外部请求、强制探测与手动恢复。

全部使用受控 HTTP 桩，不产生真实外部调用。
"""
import httpx
import pytest

from app.core.config import settings
from app.services import rerank as rerank_mod
from app.services.rerank import rerank_circuit_status, rerank_reset, rerank_with_status


@pytest.fixture(autouse=True)
def _isolate_circuit():
    rerank_reset()
    yield
    rerank_reset()


def _configure(monkeypatch, *, threshold: int = 2, cooldown: float = 60.0) -> None:
    monkeypatch.setattr(settings, "rerank_provider", "dashscope", raising=False)
    monkeypatch.setattr(settings, "dashscope_api_key", "dashscope-test-key", raising=False)
    monkeypatch.setattr(settings, "dashscope_base_url", "https://dashscope.example", raising=False)
    monkeypatch.setattr(settings, "rerank_circuit_failure_threshold", threshold, raising=False)
    monkeypatch.setattr(settings, "rerank_circuit_cooldown_seconds", cooldown, raising=False)


def _failing_post(url, json, headers, timeout):
    request = httpx.Request("POST", url)
    return httpx.Response(401, text="unauthorized", request=request)


class _OkResponse:
    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict:
        return {"output": {"results": [{"index": 1}, {"index": 0}]}}


def test_failures_open_circuit_and_skip_external_requests(monkeypatch):
    _configure(monkeypatch, threshold=2)
    calls = {"count": 0}

    def fake_post(url, json, headers, timeout):
        calls["count"] += 1
        return _failing_post(url, json, headers, timeout)

    monkeypatch.setattr(rerank_mod.httpx, "post", fake_post)

    first = rerank_with_status("退货", ["文本一", "文本二"])
    second = rerank_with_status("退货", ["文本一", "文本二"])
    assert first.status == "fallback_lexical"
    assert first.error_code == "provider_auth"
    assert second.status == "fallback_lexical"
    assert calls["count"] == 2
    assert rerank_circuit_status()["state"] == "open"

    third = rerank_with_status("退货", ["文本一", "文本二"])
    assert third.status == "fallback_lexical_circuit_open"
    assert third.circuit_open is True
    assert third.degraded is True
    # 冷却期内不得再次请求外部服务
    assert calls["count"] == 2


def test_force_probe_bypasses_open_circuit(monkeypatch):
    _configure(monkeypatch, threshold=1)
    calls = {"count": 0}

    def fake_post(url, json, headers, timeout):
        calls["count"] += 1
        return _failing_post(url, json, headers, timeout)

    monkeypatch.setattr(rerank_mod.httpx, "post", fake_post)
    assert rerank_with_status("q", ["a", "b"]).status == "fallback_lexical"
    assert rerank_circuit_status()["state"] == "open"

    probe = rerank_with_status("q", ["a", "b"], force=True)
    assert probe.status == "fallback_lexical"
    assert calls["count"] == 2


def test_successful_force_probe_closes_circuit(monkeypatch):
    _configure(monkeypatch, threshold=1)
    monkeypatch.setattr(rerank_mod.httpx, "post", _failing_post)
    assert rerank_with_status("q", ["a", "b"]).status == "fallback_lexical"
    assert rerank_circuit_status()["state"] == "open"

    monkeypatch.setattr(rerank_mod.httpx, "post", lambda *a, **k: _OkResponse())
    outcome = rerank_with_status("q", ["a", "b"], force=True)
    assert outcome.status == "dashscope"
    assert outcome.ranked == [(1, "b"), (0, "a")]
    assert rerank_circuit_status()["state"] == "closed"


def test_reset_reopens_manual_probe(monkeypatch):
    _configure(monkeypatch, threshold=1)
    monkeypatch.setattr(rerank_mod.httpx, "post", _failing_post)
    rerank_with_status("q", ["a", "b"])
    assert rerank_circuit_status()["state"] == "open"

    state = rerank_reset()
    assert state["state"] == "closed"
    assert state["failures"] == 0


def test_cooldown_expiry_allows_half_open_attempt(monkeypatch):
    _configure(monkeypatch, threshold=1, cooldown=0.0)
    calls = {"count": 0}

    def fake_post(url, json, headers, timeout):
        calls["count"] += 1
        return _failing_post(url, json, headers, timeout)

    monkeypatch.setattr(rerank_mod.httpx, "post", fake_post)
    rerank_with_status("q", ["a", "b"])
    assert rerank_circuit_status()["state"] == "half_open"

    rerank_with_status("q", ["a", "b"])
    assert calls["count"] == 2
