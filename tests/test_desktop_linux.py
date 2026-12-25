"""Linux paths of the desktop app: login autostart, one copy only, offline voice."""

from __future__ import annotations

import os
import sys
import types

import pytest

ultron_desktop = pytest.importorskip("ultron.ultron_desktop")
pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Linux-only paths")


def test_autostart_writes_and_removes_desktop_entry(monkeypatch, tmp_path):
    entry = tmp_path / "autostart" / "ultron.desktop"
    monkeypatch.setattr(ultron_desktop, "AUTOSTART", entry)
    assert not ultron_desktop.autostart_on()
    ultron_desktop.set_autostart(True)
    assert ultron_desktop.autostart_on()
    text = entry.read_text()
    assert text.startswith("[Desktop Entry]")
    assert f'Exec="{sys.executable}" -m ultron.ultron_desktop' in text
    ultron_desktop.set_autostart(False)
    assert not ultron_desktop.autostart_on()
    ultron_desktop.set_autostart(False)  # already off: no error


def test_second_copy_sees_the_lock(monkeypatch, tmp_path):
    monkeypatch.setattr(ultron_desktop, "HOME_DIR", tmp_path)
    monkeypatch.setattr(ultron_desktop, "_LOCK", [])
    assert ultron_desktop.already_running() is False
    assert ultron_desktop.already_running() is True  # flock is per open file
    ultron_desktop._LOCK.pop().close()
    assert ultron_desktop.already_running() is False
    ultron_desktop._LOCK.pop().close()


def test_offline_voice_sends_text_on_stdin(monkeypatch, tmp_path):
    out = tmp_path / "said.txt"
    fake = tmp_path / "espeak-ng"
    fake.write_text(f"#!/bin/sh\ncat > {out}\n")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    mouth = ultron_desktop.Mouth.__new__(ultron_desktop.Mouth)
    mouth.gen = 0
    mouth._local("-v evil, hello", 0)
    assert out.read_text() == "-v evil, hello"


def _fake_bin(dir_, name):
    exe = dir_ / name
    exe.write_text("#!/bin/sh\n")
    exe.chmod(0o755)
    return exe


def test_finds_omniroute_on_path(monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.delenv("APPDATA", raising=False)
    assert ultron_desktop._omniroute_cmd() is None
    exe = _fake_bin(tmp_path, "omniroute")
    assert ultron_desktop._omniroute_cmd() == str(exe)


def test_finds_a_chromium_family_browser(monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))
    assert ultron_desktop._find_browser() is None
    _fake_bin(tmp_path, "brave")
    chromium = _fake_bin(tmp_path, "chromium")
    assert ultron_desktop._find_browser() == chromium  # earlier in the list wins


def test_tk_opens_before_the_tray_starts(monkeypatch):
    """The other way round, Tk and pystray can deadlock and freeze the X display."""
    order = []

    class Icon:
        def __init__(self, *_a):
            pass

        def run_detached(self):
            order.append("tray")

    class Widget:
        def __init__(self, _app):
            order.append("tk")

        def run(self):
            order.append("loop")

    monkeypatch.setitem(sys.modules, "pystray", types.SimpleNamespace(Icon=Icon))
    monkeypatch.setattr(ultron_desktop, "Widget", Widget)
    app = ultron_desktop.UltronApp.__new__(ultron_desktop.UltronApp)
    app.done = False
    app._boot = app.menu = lambda: None
    app._image = lambda _color: None
    app.run()
    assert order == ["tk", "tray", "loop"]
