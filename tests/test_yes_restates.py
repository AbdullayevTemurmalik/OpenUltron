"""A longer yes may only repeat the action, in any language: "ok, não" is a no."""

from __future__ import annotations

import unicodedata

import pytest

from ultron.server import ultron_brain as brain

DELETE = 'I\'m about to click "Delete" in Photos. Say yes to go ahead.'
NAO_SALVAR = 'I\'m about to click "Não salvar" in Notepad. Say yes to go ahead.'
NAO_PLAIN = 'I\'m about to click "Nao salvar" in Notepad. Say yes to go ahead.'


def approves(said: str, asked: str) -> bool:
    return bool(brain._YES.match(said)) or brain._restates(said, asked)


@pytest.mark.parametrize(
    ("said", "asked"),
    [
        ("yes नहीं", DELETE),
        ("ok не надо", DELETE),
        ("ok 不要", DELETE),
        ("yes, don’t", DELETE),
        ("ok, nahi", DELETE),
        ("ok, não", NAO_SALVAR),
        (unicodedata.normalize("NFD", "ok, não"), NAO_SALVAR),
        ("ok, nao", NAO_PLAIN),
    ],
)
def test_a_yes_with_a_no_in_any_language_approves_nothing(said, asked):
    assert not approves(said, asked)


@pytest.mark.parametrize("said", ["yes", "Yes, delete it", "okay, click delete"])
def test_a_plain_yes_still_works(said):
    assert approves(said, DELETE)
