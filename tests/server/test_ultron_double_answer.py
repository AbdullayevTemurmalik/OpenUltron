"""One question, one answer: only one mic answers it (#227)."""

from __future__ import annotations

import time

import pytest

pytest.importorskip("fastapi")

from ultron.server import assistant_tools, ultron_brain  # noqa: E402

MSGS = [{"role": "user", "content": "what's the weather in Toronto?"}]


@pytest.fixture
def model(monkeypatch):
    """A fake brain that records whether it was asked anything at all."""
    hits: list[str] = []

    def chat_stream(*_a, **_k):
        hits.append("asked")
        yield "It's sunny, sir."
        return {"content": "It's sunny, sir."}

    monkeypatch.setattr(ultron_brain, "_chat_stream", chat_stream)
    monkeypatch.setattr(ultron_brain, "_instant", lambda *a, **k: None)
    monkeypatch.setattr(ultron_brain, "_prefetch", lambda *a, **k: None)
    monkeypatch.setattr(assistant_tools, "memory_facts", lambda: [])
    ultron_brain._DRAFTS.clear()
    ultron_brain._FINAL.clear()
    return hits


def test_the_desktop_mic_stays_quiet_while_the_hud_page_listens(
    monkeypatch, model
) -> None:
    monkeypatch.setitem(assistant_tools._HUD_LISTENING, "at", time.time())

    assert list(ultron_brain.reply_stream("desktop", MSGS)) == []
    assert model == []  # the brain was never asked, so nothing is spoken twice


def test_the_hud_page_still_answers_while_it_listens(monkeypatch, model) -> None:
    monkeypatch.setitem(assistant_tools._HUD_LISTENING, "at", time.time())

    assert "".join(ultron_brain.reply_stream("voice", MSGS)) == "It's sunny, sir."


def test_the_desktop_mic_answers_again_once_the_stamp_is_old(
    monkeypatch, model
) -> None:
    monkeypatch.setitem(
        assistant_tools._HUD_LISTENING, "at", time.time() - ultron_brain.HUD_LISTENING_S
    )

    assert "".join(ultron_brain.reply_stream("desktop", MSGS)) == "It's sunny, sir."


def test_listening_outlives_one_missed_poll(monkeypatch) -> None:
    # The page says so every 4 s; two missed polls in a row means it stopped.
    monkeypatch.setitem(assistant_tools._HUD_LISTENING, "at", time.time() - 6.0)
    assert ultron_brain.hud_listening() is True

    monkeypatch.setitem(assistant_tools._HUD_LISTENING, "at", time.time() - 20.0)
    assert ultron_brain.hud_listening() is False
