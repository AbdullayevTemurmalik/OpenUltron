from __future__ import annotations

import pytest

ultron_desktop = pytest.importorskip("ultron.ultron_desktop")


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, "en"),
        ("", "en"),
        ("   ", "en"),
        ("pt", "pt"),
        (" PT ", "pt"),
        ("es", "es"),
    ],
)
def test_stt_language(monkeypatch, value, expected):
    if value is None:
        monkeypatch.delenv("ULTRON_STT_LANGUAGE", raising=False)
    else:
        monkeypatch.setenv("ULTRON_STT_LANGUAGE", value)
    assert ultron_desktop._stt_language() == expected


def test_system_prompt_without_reply_language(monkeypatch):
    monkeypatch.delenv("ULTRON_REPLY_LANGUAGE", raising=False)
    assert ultron_desktop.Brain.system_prompt() == ultron_desktop.Brain.SYSTEM


def test_system_prompt_with_reply_language(monkeypatch):
    monkeypatch.setenv("ULTRON_REPLY_LANGUAGE", "Brazilian Portuguese")
    prompt = ultron_desktop.Brain.system_prompt()
    assert prompt.startswith(ultron_desktop.Brain.SYSTEM)
    expected_suffix = (
        "Always reply in Brazilian Portuguese, whatever language the request is in."
    )
    assert prompt.endswith(expected_suffix)


@pytest.mark.parametrize(
    ("text", "spoken"),
    [
        ("Hello, sir.", True),
        ("Привет, сэр.", True),  # Russian
        ("नमस्ते सर।", True),  # Hindi, Devanagari
        ("42.", True),
        ("...", False),  # punctuation only: nothing to say
        ("___ ", False),
    ],
)
def test_mouth_speaks_sentences_in_any_script(text, spoken):
    mouth = ultron_desktop.Mouth.__new__(ultron_desktop.Mouth)  # no voice threads
    mouth.q, mouth.gen = ultron_desktop.queue.Queue(), 0
    mouth.say(text)
    assert (not mouth.q.empty()) == spoken
