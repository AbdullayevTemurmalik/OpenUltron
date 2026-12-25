"""Tests for CPU/Ollama local latency fixes and OmniRoute connect cooldown."""

from __future__ import annotations

import contextlib
import json
import time
from typing import Any

import httpx
import pytest

from ultron.server import ultron_brain as b


@pytest.fixture(autouse=True)
def _reset_brain_state(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(b._BRAIN, "model", "")
    monkeypatch.setitem(b._BRAIN, "ms", 0)
    monkeypatch.delitem(b._BRAIN, "t", raising=False)


def test_omniroute_cooldown_is_reset_between_tests() -> None:
    assert b._OMNIROUTE_DOWN_UNTIL == 0.0
    b._OMNIROUTE_DOWN_UNTIL = time.monotonic() + 30.0


def test_omniroute_cooldown_starts_clear_after_prior_leak() -> None:
    assert b._OMNIROUTE_DOWN_UNTIL == 0.0


def _exhaust(gen) -> tuple[list[str], dict[str, Any]]:
    chunks: list[str] = []
    while True:
        try:
            chunks.append(next(gen))
        except StopIteration as stop:
            return chunks, stop.value


def test_local_payload_disables_thinking_sets_cpu_bounds_and_strips_tools(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("ULTRON_NUM_CTX", raising=False)
    monkeypatch.delenv("ULTRON_LOCAL_MAX_TOKENS", raising=False)

    messages = [
        {"role": "system", "content": "Be concise."},
        {
            "role": "assistant",
            "content": "Checking status.",
            "tool_calls": [{"id": "call_1", "function": {"name": "status"}}],
        },
        {"role": "tool", "content": '{"ok": true}'},
        {"role": "user", "content": "hi"},
    ]
    payload = b._local_payload(messages, stream=True)

    assert payload["model"] == b.LOCAL_MODEL
    assert payload["stream"] is True
    assert payload["think"] is False
    assert payload["options"] == {"num_ctx": 8192, "num_predict": 300}
    assert payload["messages"] == [
        {"role": "system", "content": "Be concise."},
        {"role": "assistant", "content": "Checking status."},
        {"role": "user", "content": "hi"},
    ]

    monkeypatch.setenv("ULTRON_NUM_CTX", "4096")
    monkeypatch.setenv("ULTRON_LOCAL_MAX_TOKENS", "180")
    custom = b._local_payload([{"role": "user", "content": "hi"}], stream=False)
    assert custom["stream"] is False
    assert custom["options"] == {"num_ctx": 4096, "num_predict": 180}

    monkeypatch.setenv("ULTRON_NUM_CTX", "not-an-int")
    assert b._int_env("ULTRON_NUM_CTX", 8192) == 8192


def test_local_uses_ollama_api_chat_and_normalizes_message(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[tuple[str, dict[str, Any]]] = []

    class _FakeResp:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return {"message": {"role": "assistant", "content": "Fast local reply."}}

    def fake_post(
        url: str, *, json: dict[str, Any], timeout: Any, **_: Any
    ) -> _FakeResp:
        seen.append((url, json))
        return _FakeResp()

    monkeypatch.setattr(b.httpx, "post", fake_post)
    out = b._local([{"role": "user", "content": "hi"}])

    assert len(seen) == 1
    assert seen[0][0] == f"{b.LOCAL_URL}/api/chat"
    assert seen[0][1]["stream"] is False
    assert seen[0][1]["think"] is False
    assert out == {"role": "assistant", "content": "Fast local reply."}
    assert b._BRAIN["model"] == b.LOCAL_MODEL


def test_chat_stream_streams_local_tokens_when_omniroute_unreachable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(
        b,
        "_endpoint",
        lambda model: (f"{b.OMNIROUTE}/v1/chat/completions", {}, model),
    )

    class _FakeStreamResp:
        def raise_for_status(self) -> None:
            return None

        def iter_lines(self):
            yield json.dumps({"message": {"content": "Hello "}, "done": False})
            yield ""
            yield "not-valid-json"
            yield json.dumps({"message": {"content": "world!"}, "done": True})

    @contextlib.contextmanager
    def fake_stream(
        method: str,
        url: str,
        *,
        json: dict[str, Any],
        timeout: Any,
        headers: dict[str, str] | None = None,
    ):
        seen.append((url, json))
        if url == f"{b.LOCAL_URL}/api/chat":
            yield _FakeStreamResp()
            return
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr(b.httpx, "stream", fake_stream)
    chunks, reply = _exhaust(b._chat_stream([{"role": "user", "content": "hi"}]))

    assert seen[0][0] == f"{b.OMNIROUTE}/v1/chat/completions"
    assert seen[1][0] == f"{b.LOCAL_URL}/api/chat"
    assert seen[1][1]["stream"] is True
    assert seen[1][1]["think"] is False
    assert chunks == ["Hello ", "world!"]
    assert reply == {"role": "assistant", "content": "Hello world!"}
    assert b._BRAIN["model"] == b.LOCAL_MODEL


def test_local_stream_updates_brain_when_stream_ends_without_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _EmptyStreamResp:
        def raise_for_status(self) -> None:
            return None

        def iter_lines(self):
            yield json.dumps({"done": True})

    @contextlib.contextmanager
    def fake_stream(
        method: str,
        url: str,
        *,
        json: dict[str, Any],
        timeout: Any,
        headers: dict[str, str] | None = None,
    ):
        assert url == f"{b.LOCAL_URL}/api/chat"
        yield _EmptyStreamResp()

    monkeypatch.setattr(b.httpx, "stream", fake_stream)
    chunks, reply = _exhaust(b._local_stream([{"role": "user", "content": "hi"}]))

    assert chunks == []
    assert reply == {"role": "assistant", "content": ""}
    assert b._BRAIN["model"] == b.LOCAL_MODEL
    assert isinstance(b._BRAIN["ms"], int)


def test_omniroute_cooldown_skips_repeat_connect_waits_and_clears_on_recovery(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen_urls: list[str] = []
    omniroute_healthy = False
    monkeypatch.setattr(
        b,
        "_endpoint",
        lambda model: (f"{b.OMNIROUTE}/v1/chat/completions", {}, model),
    )

    class _FakeLocalStreamResp:
        def raise_for_status(self) -> None:
            return None

        def iter_lines(self):
            yield json.dumps({"message": {"content": "Local"}, "done": True})

    class _FakeCloudStreamResp:
        def raise_for_status(self) -> None:
            return None

        def iter_lines(self):
            yield "data: " + json.dumps({"choices": [{"delta": {"content": "Cloud"}}]})
            yield "data: [DONE]"

    @contextlib.contextmanager
    def fake_stream(
        method: str,
        url: str,
        *,
        json: dict[str, Any],
        timeout: Any,
        headers: dict[str, str] | None = None,
    ):
        seen_urls.append(url)
        if url == f"{b.LOCAL_URL}/api/chat":
            yield _FakeLocalStreamResp()
            return
        if not omniroute_healthy:
            raise httpx.ConnectError("connection refused")
        yield _FakeCloudStreamResp()

    monkeypatch.setattr(b.httpx, "stream", fake_stream)

    # First call hits OmniRoute, fails to connect, arms cooldown, and falls back.
    chunks1, reply1 = _exhaust(b._chat_stream([{"role": "user", "content": "one"}]))
    assert chunks1 == ["Local"]
    assert reply1 == {"role": "assistant", "content": "Local"}
    assert seen_urls == [
        f"{b.OMNIROUTE}/v1/chat/completions",
        f"{b.LOCAL_URL}/api/chat",
    ]
    assert b._OMNIROUTE_DOWN_UNTIL > 0.0

    # Second call within cooldown skips OmniRoute completely (zero 2s connect wait).
    seen_urls.clear()
    chunks2, reply2 = _exhaust(b._chat_stream([{"role": "user", "content": "two"}]))
    assert chunks2 == ["Local"]
    assert reply2 == {"role": "assistant", "content": "Local"}
    assert seen_urls == [f"{b.LOCAL_URL}/api/chat"]

    # Simulate cooldown expiration once OmniRoute comes back online:
    # the next request uses OmniRoute and clears _OMNIROUTE_DOWN_UNTIL.
    seen_urls.clear()
    omniroute_healthy = True
    monkeypatch.setattr(b, "_OMNIROUTE_DOWN_UNTIL", time.monotonic() - 1.0)
    chunks3, reply3 = _exhaust(b._chat_stream([{"role": "user", "content": "three"}]))
    assert seen_urls == [f"{b.OMNIROUTE}/v1/chat/completions"]
    assert chunks3 == ["Cloud"]
    assert reply3["content"] == "Cloud"
    assert b._OMNIROUTE_DOWN_UNTIL == 0.0

    # Non-default model failure must not arm the cooldown before CLOUD_MODEL.
    monkeypatch.setattr(b, "_OMNIROUTE_DOWN_UNTIL", 0.0)

    @contextlib.contextmanager
    def fake_stream_fallback(
        method: str,
        url: str,
        *,
        json: dict[str, Any],
        timeout: Any,
        headers: dict[str, str] | None = None,
    ):
        seen_urls.append(json["model"])
        if json["model"] == "some/other-model":
            raise httpx.ConnectError("refused")
        if url == f"{b.LOCAL_URL}/api/chat":
            yield _FakeLocalStreamResp()
            return
        yield _FakeCloudStreamResp()

    seen_urls.clear()
    monkeypatch.setattr(b.httpx, "stream", fake_stream_fallback)
    chunks4, reply4 = _exhaust(
        b._chat_stream([{"role": "user", "content": "four"}], model="some/other-model")
    )
    assert seen_urls == ["some/other-model", b.CLOUD_MODEL]
    assert chunks4 == ["Cloud"]
    assert reply4["content"] == "Cloud"
    assert b._OMNIROUTE_DOWN_UNTIL == 0.0


def test_chat_fallback_respects_omniroute_cooldown_and_resets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen_urls: list[str] = []
    omniroute_healthy = False
    monkeypatch.setattr(
        b,
        "_endpoint",
        lambda model: (f"{b.OMNIROUTE}/v1/chat/completions", {}, model),
    )

    class _FakeLocalPostResp:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return {"message": {"role": "assistant", "content": "Local non-stream"}}

    class _FakeCloudPostResp:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return {
                "model": b.CLOUD_MODEL,
                "choices": [
                    {"message": {"role": "assistant", "content": "Cloud non-stream"}}
                ],
            }

    def fake_post(url: str, *, json: dict[str, Any], timeout: Any, **_: Any):
        seen_urls.append(url)
        if url == f"{b.LOCAL_URL}/api/chat":
            return _FakeLocalPostResp()
        if not omniroute_healthy:
            raise httpx.ConnectError("connection refused")
        return _FakeCloudPostResp()

    monkeypatch.setattr(b.httpx, "post", fake_post)

    assert b._chat([{"role": "user", "content": "one"}], False) == {
        "role": "assistant",
        "content": "Local non-stream",
    }
    assert seen_urls == [
        f"{b.OMNIROUTE}/v1/chat/completions",
        f"{b.LOCAL_URL}/api/chat",
    ]
    assert b._OMNIROUTE_DOWN_UNTIL > 0.0

    seen_urls.clear()
    assert b._chat([{"role": "user", "content": "two"}], False) == {
        "role": "assistant",
        "content": "Local non-stream",
    }
    assert seen_urls == [f"{b.LOCAL_URL}/api/chat"]

    seen_urls.clear()
    omniroute_healthy = True
    monkeypatch.setattr(b, "_OMNIROUTE_DOWN_UNTIL", time.monotonic() - 1.0)
    assert b._chat([{"role": "user", "content": "three"}], False) == {
        "role": "assistant",
        "content": "Cloud non-stream",
    }
    assert seen_urls == [f"{b.OMNIROUTE}/v1/chat/completions"]
    assert b._OMNIROUTE_DOWN_UNTIL == 0.0
