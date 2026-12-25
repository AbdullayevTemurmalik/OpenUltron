"""The orb's "ULTRON" label keeps its size relative to the orb at any display scale."""

from __future__ import annotations

import pytest

ultron_desktop = pytest.importorskip("ultron.ultron_desktop")

DPIS = [96, 120, 144, 168, 192]  # 100%, 125%, 150%, 175%, 200%


def _orb_size(dpi: int) -> int:
    # Same as Widget.__init__: the 96 px orb scaled to real pixels.
    return round(96 * dpi / 96)


@pytest.mark.parametrize("dpi", DPIS)
def test_label_font_is_in_pixels(dpi):
    _, size, weight = ultron_desktop.widget_label_font(_orb_size(dpi))
    # Tk scales a positive (point) size by the DPI, which would scale the
    # already DPI-scaled label a second time. A negative size is pixels.
    assert size < 0
    assert weight == "bold"


def test_label_matches_original_look_at_100_percent():
    assert ultron_desktop.widget_label_font(96) == ("Segoe UI", -20, "bold")


@pytest.mark.parametrize("dpi", DPIS)
def test_label_scales_once_with_the_orb(dpi):
    orb = _orb_size(dpi)
    px = -ultron_desktop.widget_label_font(orb)[1]
    base = -ultron_desktop.widget_label_font(96)[1]
    # The label grows with the orb, not with the orb times the DPI again.
    assert px == pytest.approx(base * orb / 96, abs=1)
    # ...and fits the label strip under the orb (0.3 of the orb height).
    assert px < round(orb * 0.3)


def test_old_point_size_would_have_grown_twice():
    # Documents the bug: the old point size at 200% was 31 pt, which Tk draws
    # at 31 * 192/72 = 83 px, far wider than the 192 px orb can hold.
    orb = _orb_size(192)
    old_points = max(10, round(orb * 0.16))
    assert old_points * 192 / 72 > 2 * -ultron_desktop.widget_label_font(orb)[1]
