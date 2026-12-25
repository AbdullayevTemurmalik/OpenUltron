"""Pilot's red cursor must survive any window handle Windows hands out."""

import ctypes
import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows drawing")


@pytest.mark.parametrize("handle", [0x7FFF_FFFF, 0xFFFF_FFFF, 0x7FFF_1234_5678])
def test_big_handles_do_not_stop_the_cursor(handle):
    from ultron.pilot_cursor import _windows

    u32, g32 = _windows()
    # Not real handles, so Windows refuses them; before the fix ctypes raised instead.
    assert not g32.SelectObject(handle, handle)
    assert not g32.CreateDIBSection(handle, None, 0, None, None, 0)
    assert not u32.UpdateLayeredWindow(
        handle, handle, None, None, handle, None, 0, None, 2
    )
    assert not u32.ShowWindow(handle, 0)


def test_the_window_is_really_drawn(monkeypatch):
    """The whole loop on real Windows calls: one frame, no exception."""
    from ultron import pilot_cursor as pc

    frames = iter([True, False])

    class Stop(Exception):
        pass

    def visible():
        try:
            return next(frames)
        except StopIteration:
            raise Stop from None

    drawn = []
    real = pc._windows

    def spy():
        u32, g32 = real()
        update = u32.UpdateLayeredWindow

        class U32:
            def __getattr__(self, name):
                return getattr(u32, name)

            def UpdateLayeredWindow(self, *args):  # noqa: N802
                drawn.append(update(*args))
                return drawn[-1]

        return U32(), g32

    monkeypatch.setattr(pc, "_windows", spy)
    monkeypatch.setattr(pc, "_visible", visible)
    with pytest.raises(Stop):
        pc._loop()
    assert drawn and drawn[0], ctypes.WinError()
