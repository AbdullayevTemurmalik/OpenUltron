"""Reasoning a model streams as <think>...</think> is neither shown nor spoken."""

from __future__ import annotations

import pytest

pytest.importorskip("fastapi")

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from ultron.server import assistant_tools  # noqa: E402
from ultron.server import ultron_brain as b  # noqa: E402

MSGS = [{"role": "user", "content": "What's the capital of France?"}]


def stream(*pieces, content=None):
    """A fake _chat_stream: yields the pieces, returns the final message."""

    def gen(*_a, **_k):
        yield from pieces
        return {"content": "".join(pieces) if content is None else content}

    return gen


def drop(*pieces):
    gen = b._without_thinking(stream(*pieces)())
    out = []
    while True:
        try:
            out.append(next(gen))
        except StopIteration as stop:
            return "".join(out), stop.value


def test_reasoning_is_dropped_even_when_tags_are_split():
    text, msg = drop(
        "<thi", "nk>I should call startupapps", ". Yes.</th", "ink>Here", " they are."
    )
    assert text == "Here they are."
    assert msg["content"].startswith("<think>")  # the final message is handed back


def test_text_around_it_stays():
    assert drop("Sure. <think>x</think>ok")[0] == "Sure. ok"
    assert drop("Done <b>", "now</b>.")[0] == "Done <b>now</b>."
    assert drop("3 <", "4 is true <")[0] == "3 <4 is true <"
    assert drop("<think>still thinking when it stopped")[0] == ""


def test_the_kept_reply_has_no_reasoning():
    assert b._thought_out("<think>plan</think>\nParis.") == "Paris."
    assert b._thought_out("I should say Paris.</think>Paris.") == "Paris."
    assert b._thought_out("Paris.") == "Paris."


@pytest.fixture
def brain(monkeypatch):
    monkeypatch.setattr(b, "_instant", lambda *a, **k: None)
    monkeypatch.setattr(b, "_prefetch", lambda *a, **k: None)
    monkeypatch.setattr(assistant_tools, "memory_facts", lambda: [])
    b._DRAFTS.clear()
    return b


@pytest.mark.parametrize(
    "pieces",
    [
        ("<think>plan</think>", "Paris is the capital."),  # starts with "<": was lost
        ("Sure. <thi", "nk>hmm</think>", "Paris is the capital."),
    ],
)
def test_both_reply_routes_drop_it(brain, monkeypatch, pieces):
    monkeypatch.setattr(brain, "_chat_stream", stream(*pieces))
    assert (
        "".join(brain.reply_stream("t", MSGS)).strip().endswith("Paris is the capital.")
    )
    assert "think" not in "".join(brain.reply_stream("t", MSGS))

    app = FastAPI()
    app.include_router(brain.ultron_router)
    res = TestClient(app, base_url="http://127.0.0.1").post(
        "/v1/ultron/reply/stream", json={"messages": MSGS}
    )
    assert res.text.strip().endswith("Paris is the capital.")
    assert "think" not in res.text
