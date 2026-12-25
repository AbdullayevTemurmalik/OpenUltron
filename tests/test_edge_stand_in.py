"""On a PC without Edge, "Edge" means the browser Ultron would use instead."""

import pytest

pytest.importorskip("uiautomation")

from ultron.server import browser_control, desktop_control  # noqa: E402


@pytest.mark.parametrize(
    "binary, want",
    [
        ({"channel": "msedge"}, "edge"),
        ({"executable_path": r"C:\x\Brave-Browser\Application\brave.exe"}, "brave"),
    ],
)
def test_edge_stand_in(monkeypatch, binary, want):
    monkeypatch.setattr(browser_control, "_browser_binary", lambda: binary)
    assert desktop_control._edge_or_stand_in() == want


def test_window_lookup_for_edge_looks_for_brave(monkeypatch):
    looked: list[tuple[str, str]] = []
    monkeypatch.setattr(desktop_control, "_edge_or_stand_in", lambda: "brave")
    monkeypatch.setattr(
        desktop_control, "_find_hwnd", lambda want, alias: looked.append((want, alias))
    )
    desktop_control._window("Edge")
    assert looked == [("brave", "brave")]
