"""DeepSeek Provider 隔离、SSE 解析、错误分类与成本估算测试。

全部使用受控桩或纯函数，不发起任何真实付费调用。
"""
import httpx
import pytest

from app.core.config import settings
from app.services import llm as llm_mod
from app.services.embedding import ProviderBlocked
from app.services.llm import (
    LLMCallStats,
    estimate_cost,
    resolve_dashscope_provider,
    resolve_llm_provider,
    stream_chat,
)
from app.services.provider_errors import classify_status, redact_secrets


def _deepseek(monkeypatch, *, key: str = "deepseek-test-key", model: str = "deepseek-chat") -> None:
    monkeypatch.setattr(settings, "llm_provider", "deepseek", raising=False)
    monkeypatch.setattr(settings, "deepseek_api_key", key, raising=False)
    monkeypatch.setattr(settings, "deepseek_model", model, raising=False)
    monkeypatch.setattr(settings, "deepseek_base_url", "https://api.deepseek.com", raising=False)


def test_deepseek_provider_uses_official_base_url_and_model(monkeypatch):
    _deepseek(monkeypatch)
    config = resolve_llm_provider()
    assert config.name == "deepseek"
    assert config.base_url == "https://api.deepseek.com"
    assert config.model == "deepseek-chat"
    # DeepSeek 不接受 DashScope 的 enable_thinking 扩展字段
    assert config.extra_body == {}


def test_deepseek_rejects_dashscope_model_names(monkeypatch):
    _deepseek(monkeypatch, model="qwen-plus")
    with pytest.raises(ProviderBlocked) as exc:
        resolve_llm_provider()
    assert "DashScope" in str(exc.value)


def test_deepseek_never_falls_back_to_dashscope_key(monkeypatch):
    _deepseek(monkeypatch, key="")
    monkeypatch.setattr(settings, "dashscope_api_key", "dashscope-test-key", raising=False)
    with pytest.raises(ProviderBlocked) as exc:
        resolve_llm_provider()
    assert "DEEPSEEK_API_KEY" in str(exc.value)


def test_dashscope_never_uses_deepseek_key(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "dashscope", raising=False)
    monkeypatch.setattr(settings, "dashscope_api_key", "", raising=False)
    monkeypatch.setattr(settings, "deepseek_api_key", "deepseek-test-key", raising=False)
    with pytest.raises(ProviderBlocked) as exc:
        resolve_dashscope_provider()
    assert "DASHSCOPE_API_KEY" in str(exc.value)


def test_error_classification_separates_auth_and_quota():
    assert classify_status(401, {"error": {"message": "invalid api key"}}) == "provider_auth"
    assert classify_status(402, {"error": {"message": "Insufficient Balance"}}) == "provider_quota"
    # DeepSeek 余额不足可能返回 400 + invalid_request_error，额度优先判定
    assert (
        classify_status(400, {"error": {"code": "invalid_request_error", "message": "Insufficient Balance"}})
        == "provider_quota"
    )
    assert classify_status(429, {"error": {"message": "rate limit"}}) == "provider_rate_limited"


def test_redact_secrets_hides_keys_and_bearer_tokens():
    text = "Authorization: Bearer abcdef123456 api_key=secretvalue"
    redacted = redact_secrets(text)
    assert "abcdef123456" not in redacted
    assert "secretvalue" not in redacted


class _FakeResponse:
    def __init__(self, lines: list[str]) -> None:
        self._lines = lines

    def raise_for_status(self) -> None:
        return None

    def iter_lines(self):
        return iter(self._lines)


class _FakeStream:
    def __init__(self, response: _FakeResponse) -> None:
        self._response = response

    def __enter__(self) -> _FakeResponse:
        return self._response

    def __exit__(self, *_exc) -> bool:
        return False


def test_stream_chat_parses_sse_and_usage(monkeypatch):
    _deepseek(monkeypatch)
    captured: dict = {}

    def fake_stream(method, url, json=None, headers=None, timeout=None):
        captured["url"] = url
        captured["json"] = json
        captured["headers"] = headers
        lines = [
            'data: {"choices":[{"delta":{"content":"你好"}}]}',
            'data: {"choices":[],"usage":{"prompt_tokens":7,"completion_tokens":3,"total_tokens":10}}',
            "data: [DONE]",
        ]
        return _FakeStream(_FakeResponse(lines))

    monkeypatch.setattr(llm_mod.httpx, "stream", fake_stream)
    stats = LLMCallStats()
    answer = "".join(stream_chat([{"role": "user", "content": "hi"}], stats=stats))

    assert answer == "你好"
    assert stats.provider == "deepseek"
    assert stats.model == "deepseek-chat"
    assert stats.total_tokens == 10
    assert captured["url"] == "https://api.deepseek.com/chat/completions"
    assert captured["json"]["model"] == "deepseek-chat"
    assert captured["json"]["stream_options"] == {"include_usage": True}
    assert captured["headers"]["Authorization"].startswith("Bearer ")


def test_http_401_is_normalized_to_provider_auth(monkeypatch):
    _deepseek(monkeypatch)

    def fake_stream(method, url, json=None, headers=None, timeout=None):
        request = httpx.Request("POST", url)
        response = httpx.Response(401, text="unauthorized", request=request)
        return _FakeStream(response)

    monkeypatch.setattr(llm_mod.httpx, "stream", fake_stream)
    with pytest.raises(Exception) as exc:
        list(stream_chat([{"role": "user", "content": "hi"}]))
    assert getattr(exc.value, "message", "") == "provider_auth"


def test_cost_is_unknown_without_price_config(monkeypatch):
    monkeypatch.setattr(settings, "llm_price_input_per_1k", "", raising=False)
    monkeypatch.setattr(settings, "llm_price_output_per_1k", "", raising=False)
    stats = LLMCallStats(prompt_tokens=1000, completion_tokens=1000)
    cost, status = estimate_cost(stats)
    assert cost is None
    assert status == "UNKNOWN"


def test_cost_is_estimated_from_configured_prices(monkeypatch):
    monkeypatch.setattr(settings, "llm_price_input_per_1k", "0.001", raising=False)
    monkeypatch.setattr(settings, "llm_price_output_per_1k", "0.002", raising=False)
    stats = LLMCallStats(prompt_tokens=1000, completion_tokens=500)
    cost, status = estimate_cost(stats)
    assert status == "KNOWN"
    assert cost == pytest.approx(0.002)


def test_agent_answer_mode_uses_active_provider_credentials(monkeypatch):
    from app.agent.answer import resolve_answer_mode

    monkeypatch.setattr(settings, "agent_answer_provider", "auto", raising=False)
    monkeypatch.setattr(settings, "llm_provider", "deepseek", raising=False)
    monkeypatch.setattr(settings, "deepseek_api_key", "", raising=False)
    monkeypatch.setattr(settings, "dashscope_api_key", "dashscope-test-key", raising=False)
    assert resolve_answer_mode() == "extractive"

    monkeypatch.setattr(settings, "deepseek_api_key", "deepseek-test-key", raising=False)
    assert resolve_answer_mode() == "llm"


def test_provider_status_separates_quota_and_auth(monkeypatch):
    from app.services import provider_gateway as gw

    monkeypatch.setattr(settings, "llm_provider", "deepseek", raising=False)
    monkeypatch.setattr(settings, "deepseek_api_key", "deepseek-test-key", raising=False)
    status = gw.llm_status()
    assert status.state == "CONFIGURED"

    status._set_error("provider_quota")
    assert status.state == "QUOTA_EXHAUSTED"
    status._set_error("provider_auth")
    assert status.state == "AUTH_ERROR"
    status._set_error("provider_endpoint")
    assert status.state == "DISABLED"


def test_provider_status_blocked_when_only_other_provider_key_exists(monkeypatch):
    from app.services import provider_gateway as gw

    monkeypatch.setattr(settings, "llm_provider", "deepseek", raising=False)
    monkeypatch.setattr(settings, "deepseek_api_key", "", raising=False)
    monkeypatch.setattr(settings, "dashscope_api_key", "dashscope-test-key", raising=False)
    status = gw.llm_status()
    assert status.state == "BLOCKED"
    assert "DEEPSEEK_API_KEY" in status.detail
