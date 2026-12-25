"""Tests for plain-language brain error explanations and the diagnostics endpoint."""

from __future__ import annotations

import json

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ultron.server import ultron_brain as b


@pytest.fixture(autouse=True)
def _reset_brain_state(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(b._BRAIN, "model", "")
    monkeypatch.setitem(b._BRAIN, "ms", 0)
    monkeypatch.delitem(b._BRAIN, "t", raising=False)
    monkeypatch.delenv("ULTRON_PROVIDER", raising=False)
    monkeypatch.delenv("ULTRON_API_BASE", raising=False)


def _status_error(code: int, text: str) -> httpx.HTTPStatusError:
    request = httpx.Request("POST", "https://provider.invalid/v1/chat/completions")
    return httpx.HTTPStatusError(
        text, request=request, response=httpx.Response(code, request=request)
    )


def test_explain_auth_error_from_the_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ULTRON_PROVIDER", "custom")
    detail = b._explain_brain_error(_status_error(401, "Unauthorized"))
    assert detail["cause"] == "auth"
    assert "didn't accept the key" in detail["message"]
    assert "cloud-keys.env" in detail["message"]
    assert "ultron doctor" in detail["steps"]
    assert detail["provider"] == "custom"


def test_explain_rate_limit_error_without_claiming_a_fallback() -> None:
    """Item 4: a 429 is about the limit, not about a local fallback that never ran."""
    detail = b._explain_brain_error(_status_error(429, "Too Many Requests"))
    assert detail["cause"] == "rate-limit"
    assert "usage limit" in detail["message"]
    assert "fallback" not in detail["message"].lower()
    assert "local model" not in detail["message"].lower()


def test_explain_not_found_error_names_the_configured_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(b, "BRAIN_MODEL", "some-model")
    detail = b._explain_brain_error(_status_error(404, "Not Found"))
    assert detail["cause"] == "not-found"
    assert "some-model" in detail["message"]
    assert "ULTRON_BRAIN_MODEL" in detail["message"]


def test_explain_overloaded_provider() -> None:
    detail = b._explain_brain_error(_status_error(503, "Service Unavailable"))
    assert detail["cause"] == "overloaded"
    assert "overloaded" in detail["message"]


def test_explain_connection_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """The provider's name, never its address: the sentence is spoken."""
    monkeypatch.setenv("ULTRON_PROVIDER", "custom")
    monkeypatch.setenv("ULTRON_API_BASE", "https://user:hunter2@api.moonshot.ai/v1")
    detail = b._explain_brain_error(httpx.ConnectError("connect timeout"))
    assert detail["cause"] == "connection"
    assert "can't reach" in detail["message"]
    assert "custom" in detail["message"]
    assert "api.moonshot.ai" not in detail["message"]
    assert "hunter2" not in detail["message"]
    assert "url" not in detail


def test_explain_bad_url_error() -> None:
    exc = httpx.InvalidURL("Invalid URL '0.0.0.0:11434': missing an 'http://'")
    detail = b._explain_brain_error(exc)
    assert detail["cause"] == "bad-url"
    assert "not a valid address" in detail["message"]


def test_explain_nobrain_keeps_its_message() -> None:
    exc = b._NoBrain("No cloud brain: ULTRON_API_KEY is not set.")
    detail = b._explain_brain_error(exc)
    assert detail["cause"] == "no-brain"
    assert detail["message"] == "No cloud brain: ULTRON_API_KEY is not set."


def test_a_wrapped_status_error_is_read_through_its_cause() -> None:
    """A 401 re-raised as another exception still reports as a key problem."""
    outer = RuntimeError("brain unavailable")
    outer.__cause__ = _status_error(403, "Forbidden")
    assert b._error_status(outer) == 403
    assert b._explain_brain_error(outer)["cause"] == "auth"


def test_an_unexpected_error_is_not_shown_or_spoken() -> None:
    """Item 3: the user hears a plain apology; the raw text goes in the report only."""
    detail = b._explain_brain_error(RuntimeError("bad thing C:/Users/me/x.py"))
    assert detail["cause"] == "error"
    assert "C:/Users/me" not in detail["message"]
    assert "Sorry, something went wrong there" in detail["message"]
    assert "bad thing C:/Users/me/x.py" in detail["error"]


def test_diagnostics_endpoint_reports_local_and_cloud_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ULTRON_PROVIDER", "custom")
    monkeypatch.setenv("ULTRON_API_BASE", "https://example.invalid/v1")
    monkeypatch.setenv("ULTRON_API_KEY", "sk-test-1234567890")
    monkeypatch.setenv("OLLAMA_HOST", "http://127.0.0.1:11434")
    monkeypatch.setattr(b, "LOCAL_MODEL", "qwen3:4b")
    monkeypatch.setattr(b, "LOCAL_URL", "http://127.0.0.1:11434")

    app = FastAPI()
    app.include_router(b.ultron_router)
    client = TestClient(app)
    r = client.get("/v1/ultron/diagnostics")
    assert r.status_code == 200
    data = r.json()
    assert data["provider"] == "custom"
    assert data["cloud_url"].startswith("https://example.invalid/v1")
    assert data["cloud_auth_set"] is True
    assert data["local_model"] == "qwen3:4b"
    assert data["local_url"] == "http://127.0.0.1:11434"
    assert data["ollama_host_env"] == "http://127.0.0.1:11434"
    # never leaks the key itself
    assert "sk-test-1234567890" not in r.text


def test_reply_stream_error_frame_carries_detail(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ULTRON_PROVIDER", "custom")

    def boom(*_args, **_kwargs):
        raise _status_error(401, "Unauthorized: invalid api key")

    monkeypatch.setattr(b, "reply_events", boom)
    app = FastAPI()
    app.include_router(b.ultron_router)
    client = TestClient(app)
    r = client.post(
        "/v1/ultron/reply/stream",
        json={
            "conversation_id": "t-err",
            "messages": [{"role": "user", "content": "hello"}],
            "events": True,
        },
    )
    assert r.status_code == 200
    frames = [
        json.loads(line[1:])
        for line in r.text.split("\n")
        if line.startswith(b.EVENT_MARK)
    ]
    errors = [f for f in frames if f.get("type") == "error"]
    assert len(errors) == 1
    detail = errors[0]["detail"]
    assert detail["cause"] == "auth"
    assert "Invalid api key" not in r.text
    assert "HTTPStatusError" in detail["error"]


def test_the_old_window_route_is_gone() -> None:
    """Item 1: any site could open the window through a plain GET; the reader is
    already in Ultron, so the route and its link are not needed."""
    app = FastAPI()
    app.include_router(b.ultron_router)
    client = TestClient(app)
    assert client.get("/v1/ultron/ui").status_code == 404
    assert not hasattr(b, "_ui_url")
    assert "v1/ultron/ui" not in client.get("/openapi.json").text
