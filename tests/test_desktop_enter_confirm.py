"""Enter that would send, post or submit needs the user's yes, like a click on Send."""

import contextlib
from types import SimpleNamespace as NS

import pytest

pytest.importorskip("uiautomation")

import uiautomation as auto  # noqa: E402

from ultron.server import desktop_control as d  # noqa: E402

BROWSER = "Chrome_WidgetWin_1"


def _el(name, kind="Button"):
    return d._El(name, kind, 0, 0, False)


@pytest.fixture
def screen(monkeypatch):
    """Set the window, its controls and the focused control; record what runs."""
    ran = {"keys": [], "typed": []}

    def set_screen(win_name, cls, focused, controls=()):
        win = NS(Name=win_name, ClassName=cls, NativeWindowHandle=1)
        monkeypatch.setattr(d, "_window", lambda app: win)
        monkeypatch.setattr(d, "_snapshot", lambda w, fresh=False: list(controls))
        monkeypatch.setattr(auto, "GetFocusedControl", lambda: focused)

    monkeypatch.setattr(auto, "UIAutomationInitializerInThread", contextlib.nullcontext)
    monkeypatch.setattr(
        d, "execute", lambda action, a: ran["keys"].append(a["keys"]) or "Pressed"
    )
    monkeypatch.setattr(d, "focus", lambda h: True)
    monkeypatch.setattr(d, "_read", lambda win: ([], 0, 0))
    monkeypatch.setattr(
        d, "type_text", lambda text, newline="enter": ran["typed"].append(newline)
    )
    return set_screen, ran


def _field(name, kind="EditControl"):
    return NS(ControlTypeName=kind, Name=name, IsPassword=False)


def test_enter_in_a_browser_post_box_waits_for_yes(screen):
    set_screen, ran = screen
    set_screen("Home / X - Microsoft Edge", BROWSER, _field("Post text"))
    out = d.run("desktop_keys", {"keys": "ctrl+enter", "app": "Edge"}, "")
    assert "confirm" in out and "Post text" in out["confirm"]
    assert out["action"] == "keys" and out["args"]["keys"] == "ctrl+enter"
    assert ran["keys"] == []  # nothing pressed yet


def test_enter_in_a_chat_app_with_a_send_button_waits_for_yes(screen):
    set_screen, ran = screen
    set_screen(
        "WhatsApp",
        "ApplicationFrameWindow",
        _field("Type a message"),
        [_el("Type a message", "Edit"), _el("Send")],
    )
    out = d.run("desktop_keys", {"keys": "enter", "app": "WhatsApp"}, "")
    assert "confirm" in out and "Send" in out["confirm"]
    assert ran["keys"] == []


@pytest.mark.parametrize(
    ("win_name", "cls", "focused", "controls"),
    [
        # Calculator: the focus is a button, not a text box
        ("Calculator", "ApplicationFrameWindow", _field("Equals", "ButtonControl"), []),
        # a web search box and the address bar only search or open a page
        ("Google - Microsoft Edge", BROWSER, _field("Search"), []),
        ("New tab - Microsoft Edge", BROWSER, _field("Address and search bar"), []),
        # the page body has focus, not a field
        (
            "Flights - Microsoft Edge",
            BROWSER,
            _field("Flights", "DocumentControl"),
            [],
        ),
        # Notepad: a text box, but nothing to send
        (
            "notes.txt - Notepad",
            "Notepad",
            _field("Text editor", "DocumentControl"),
            [_el("File", "MenuItem")],
        ),
    ],
)
def test_enter_that_sends_nothing_just_runs(screen, win_name, cls, focused, controls):
    set_screen, ran = screen
    set_screen(win_name, cls, focused, controls)
    out = d.run("desktop_keys", {"keys": "enter", "app": ""}, "")
    assert out == "Pressed" and ran["keys"] == ["enter"]


def test_a_line_break_in_a_send_box_becomes_shift_enter(screen):
    set_screen, ran = screen
    set_screen("Messages - Microsoft Edge", BROWSER, _field("Write a message"))
    d.run("desktop_type", {"text": "line one\nline two", "app": "Edge"}, "")
    assert ran["typed"] == ["shift+enter"]


def test_a_line_break_in_notepad_stays_enter(screen):
    set_screen, ran = screen
    set_screen(
        "notes.txt - Notepad", "Notepad", _field("Text editor", "DocumentControl")
    )
    d.run("desktop_type", {"text": "line one\nline two", "app": "Notepad"}, "")
    assert ran["typed"] == ["enter"]


def test_other_keys_are_unchanged(screen):
    set_screen, ran = screen
    set_screen("Home / X - Microsoft Edge", BROWSER, _field("Post text"))
    assert d.run("desktop_keys", {"keys": "ctrl+t", "app": ""}, "") == "Pressed"
    assert "confirm" in d.run("desktop_keys", {"keys": "alt+f4", "app": ""}, "")
