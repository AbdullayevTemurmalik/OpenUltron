"""Clicking by written words, scrolling and dragging (#48). No real input is sent."""

from __future__ import annotations

import json
import subprocess
import sys
from types import SimpleNamespace as NS

import pytest

from tests.clock_fakes import own_clock
from ultron.server import screen_text

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")

if sys.platform == "win32":
    from ultron.server import desktop_control as d


def _line(*words, y=10):
    return [[t, i * 50, y, 40, 10] for i, t in enumerate(words)]


def test_find_matches_whole_words_and_ignores_the_kind_of_thing():
    lines = [_line("Save", "As"), _line("Saved", y=40)]
    assert screen_text.find(lines, "the Save As button") == [(45, 15, "Save As")]
    assert screen_text.find(lines, "'save'") == [(20, 15, "Save As")]
    assert screen_text.find(lines, "open") == []
    assert screen_text.find(lines, "!!") == []


def test_asks_for_secret():
    assert screen_text.asks_for_secret([_line("Enter", "PIN")])
    assert not screen_text.asks_for_secret([_line("Spinning")])


def test_ocr_scales_boxes_back_and_survives_failure(monkeypatch):
    from PIL import Image

    out = "noise\n" + json.dumps([["Hi", 20, 40, 10, 8]]) + "\n"
    out += json.dumps(["Yo", 2, 4, 6, 8])
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: NS(stdout=out, returncode=0))
    img = Image.new("RGB", (100, 50))
    assert screen_text.ocr(img) == [
        [["Hi", 10, 20, 5, 4]],
        [["Yo", 1, 2, 3, 4]],
    ]

    def gone(*a, **k):
        raise FileNotFoundError

    monkeypatch.setattr(subprocess, "run", gone)
    assert screen_text.ocr(img) is None
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: NS(stdout="", returncode=1))
    assert screen_text.ocr(img) is None


class Screen:
    def __init__(self, monkeypatch):
        self.items, self.lines, self.done = [], [], []
        self.win = NS(
            NativeWindowHandle=1,
            Name="Canvas",
            BoundingRectangle=NS(left=-800, top=0, right=0, bottom=600),
        )
        monkeypatch.setattr(d, "_snapshot", lambda *a, **k: self.items)
        monkeypatch.setattr(d, "_read", lambda win: (self.lines, -800, 0))
        monkeypatch.setattr(d, "_locate", lambda win, t: None)
        monkeypatch.setattr(d, "_window", lambda app: self.win)
        monkeypatch.setattr(d, "focus", lambda h: True)
        monkeypatch.setattr(d, "click_at", lambda x, y, **k: self.done.append((x, y)))
        monkeypatch.setattr(d, "drag", lambda a, b: self.done.append((a, b)))
        monkeypatch.setattr(d, "scroll", lambda *a: self.done.append(a))
        monkeypatch.setattr(d, "GLIDE", True)


@pytest.fixture
def screen(monkeypatch):
    return Screen(monkeypatch)


def test_written_words_are_clicked_on_a_monitor_left_of_the_main_one(screen):
    screen.lines = [_line("Play")]
    d.run("desktop_point", {"target": "Play"}, "")
    assert screen.done == [(-780, 15)]


def test_twice_written_asks_which(screen):
    screen.lines = [_line("Play"), _line("Play", y=100)]
    got = d.run("desktop_point", {"target": "Play"}, "")
    assert got["untrusted"] and "2 times" in got["data"]["problem"]
    d.run("desktop_point", {"target": "Play", "nth": 2}, "")
    assert screen.done == [(-780, 105)]


def test_a_risky_word_asks_and_is_looked_for_again_after_the_yes(screen):
    screen.lines = [_line("Delete", "all")]
    got = d.run("desktop_point", {"target": "all"}, "")
    assert "confirm" in got and "at" not in got["args"] and not screen.done
    screen.lines = [_line("Delete", "all", y=200)]  # the window moved
    d.execute(got["action"], got["args"])
    assert screen.done == [(-730, 205)]
    screen.lines = []
    assert "changed" in d.execute(got["action"], got["args"])


def test_the_question_shows_what_is_there_and_a_different_thing_is_left(screen):
    screen.lines = [_line("Delete", "draft")]
    got = d.run("desktop_point", {"target": "draft"}, "")
    assert "it reads “Delete draft”" in got["confirm"]
    screen.lines = [_line("Delete", "draft", "forever")]
    assert "changed" in d.execute(got["action"], got["args"])
    assert not screen.done


def test_repeated_words_in_a_drag_or_scroll_can_be_picked(screen):
    screen.lines = [_line("File"), _line("File", y=100), _line("Box", y=200)]
    args = {"source": "File", "target": "Box"}
    assert "source_nth" in d.run("desktop_drag", args, "")["data"]["problem"]
    d.run("desktop_drag", {**args, "source_nth": 2}, "")
    assert screen.done == [((-780, 105), (-780, 205))]
    d.run("desktop_scroll", {"direction": "up", "over": "File", "nth": 2}, "")
    assert screen.done[-1] == (-780, 105, "up", 3)


@pytest.mark.parametrize("label", ["Parola", "Şifre", "Sifreniz", "Senha", "पासवर्ड"])
def test_password_labels_in_other_languages(label):
    assert screen_text.asks_for_secret([_line(label)])


def test_nothing_is_typed_when_the_window_cannot_be_read(screen):
    screen.lines = None
    assert "won't" in d.run("desktop_type", {"text": "x"}, "")


def test_no_picture_is_sent_when_a_password_is_asked_for(screen, monkeypatch):
    monkeypatch.setattr(d, "_locate", lambda *a: pytest.fail("sent a picture"))
    screen.lines = [_line("Password")]
    assert "password" in d.run("desktop_point", {"target": "the logo"}, "")


def test_nothing_is_typed_where_a_password_label_is_read(screen):
    screen.lines = [_line("Enter", "password")]
    assert "password" in d.run("desktop_type", {"text": "x"}, "")


def test_drag_and_a_drop_on_the_bin_asks(screen):
    screen.lines = [_line("Report"), _line("Archive", y=100), _line("Bin", y=200)]
    d.run("desktop_drag", {"source": "Report", "target": "Archive"}, "")
    assert screen.done == [((-780, 15), (-780, 105))]
    got = d.run("desktop_drag", {"source": "Report", "target": "Bin"}, "")
    assert "confirm" in got and len(screen.done) == 1
    d.execute(got["action"], got["args"])
    assert screen.done[-1] == ((-780, 15), (-780, 205))
    screen.lines = []
    assert "changed" in d.execute(got["action"], got["args"])
    assert "couldn't see" in d.run("desktop_drag", {"source": "a", "target": "b"}, "")
    assert "where to drop" in d.run("desktop_drag", {"source": "a"}, "")
    screen.win = None
    assert d.execute("drag", got["args"]) == "That window is gone."


def test_scroll(screen):
    screen.lines = [_line("Files")]
    d.run("desktop_scroll", {"direction": "down"}, "")
    d.run("desktop_scroll", {"direction": "up", "steps": 99, "over": "Files"}, "")
    d.run("desktop_scroll", {"direction": "left", "steps": "many"}, "")
    assert screen.done == [
        (-400, 300, "down", 3),
        (-780, 15, "up", 20),
        (-400, 300, "left", 3),
    ]
    assert "which way" in d.run("desktop_scroll", {"direction": "in"}, "")
    assert "couldn't see" in d.run(
        "desktop_scroll", {"direction": "up", "over": "x"}, ""
    )


def test_the_real_wheel_and_drag_let_go_of_the_button(monkeypatch):
    events = []
    monkeypatch.setattr(
        d,
        "_user32",
        NS(
            SetCursorPos=lambda x, y: events.append((x, y)),
            mouse_event=lambda *a: events.append(a),
        ),
    )
    own_clock(monkeypatch, d, sleep=lambda s: None)
    d.scroll(1, 2, "down", 2)
    assert events.count((0x0800, 0, 0, -120, 0)) == 2
    events.clear()
    d.scroll(1, 2, "right", 1)
    assert events[-1] == (0x1000, 0, 0, 120, 0)
    events.clear()
    d.drag((0, 0), (100, 200))
    assert events[-2:] == [(100, 200), (0x0004, 0, 0, 0, 0)]
    events.clear()
    monkeypatch.setattr(d, "HALT", lambda: True)  # Esc: no further, button released
    d.drag((0, 0), (100, 200))
    d.scroll(1, 2, "up", 3)
    assert (100, 200) not in events and events[2] == (0x0004, 0, 0, 0, 0)


def test_picture_covers_other_monitors_and_needs_the_window_in_front(monkeypatch):
    from PIL import ImageGrab

    asked = {}
    monkeypatch.setattr(
        ImageGrab, "grab", lambda **k: asked.update(k) or NS(convert=lambda m: "img")
    )
    own_clock(monkeypatch, d, sleep=lambda s: None)
    virtual = {76: -1920, 77: 0, 78: 4480, 79: 1440}
    monkeypatch.setattr(d, "_user32", NS(GetSystemMetrics=virtual.get))
    monkeypatch.setattr(d, "focus", lambda h: True)
    win = NS(
        NativeWindowHandle=1,
        BoundingRectangle=NS(left=-2000, top=10, right=-100, bottom=500),
    )
    assert d._picture(win) == ("img", (-1920, 10, -100, 500))
    assert asked["all_screens"] is True
    monkeypatch.setattr(screen_text, "ocr", lambda img: [["x"]])
    assert d._read(win) == ([["x"]], -1920, 10)
    monkeypatch.setattr(d, "focus", lambda h: False)
    assert d._picture(win) is None and d._read(win) == (None, 0, 0)
    monkeypatch.setattr(
        d, "_snapshot", lambda *a, **k: [d._El("", "Button", 1, 1, False)]
    )
    assert d._locate(win, "x") is None
    monkeypatch.setattr(d, "_snapshot", lambda *a, **k: [])
    assert d._locate(win, "x") is None


def test_scroll_needs_the_window_in_front(screen, monkeypatch):
    monkeypatch.setattr(d, "focus", lambda h: False)
    assert "focus" in d.run("desktop_scroll", {"direction": "up"}, "")
    assert not screen.done


def test_nothing_is_typed_beside_a_password_control(screen):
    screen.items = [d._El("Password", "Edit", 5, 5, True)]
    assert "password" in d.run("desktop_type", {"text": "x"}, "")


def test_a_drag_reads_the_window_once_and_once_more_after_a_yes(screen, monkeypatch):
    reads = []

    def read(win):
        reads.append(1)
        return screen.lines, -800, 0

    monkeypatch.setattr(d, "_read", read)
    screen.lines = [_line("Report"), _line("Bin", y=200)]
    got = d.run("desktop_drag", {"source": "Report", "target": "Bin"}, "")
    assert len(reads) == 1
    d.execute(got["action"], got["args"])
    assert len(reads) == 2 and screen.done
