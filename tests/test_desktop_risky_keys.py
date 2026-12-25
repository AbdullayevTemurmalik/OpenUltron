"""desktop_keys asks for a yes for every spelling of a risky combo."""

import ctypes
import importlib.util
import sys
import types
from unittest.mock import MagicMock

import pytest

_MISSING = object()
_saved_modules = {
    k: sys.modules.get(k, _MISSING) for k in ("ctypes.wintypes", "uiautomation")
}
_saved_wintypes = getattr(ctypes, "wintypes", _MISSING)

if sys.platform != "win32":  # desktop_control binds user32 at import
    ctypes.windll = types.SimpleNamespace(user32=MagicMock(), kernel32=MagicMock())
    try:
        import ctypes.wintypes  # noqa: F401
    except (ImportError, ValueError):
        wintypes = types.ModuleType("ctypes.wintypes")
        for name in "WORD DWORD ULONG LONG UINT INT BOOL BYTE".split():
            setattr(wintypes, name, ctypes.c_uint)
        sys.modules["ctypes.wintypes"] = wintypes
        ctypes.wintypes = wintypes
    sys.modules.setdefault("uiautomation", MagicMock())

# Load desktop_control privately instead of importing it: other tests rely on it
# not being importable off Windows (pc_control._showing treats that as
# "not showing"), so it must not be left in sys.modules.
_spec = importlib.util.find_spec("ultron.server.desktop_control")
d = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(d)

if sys.platform != "win32":
    # Undo the stubs so later tests see a normal non-Windows ctypes.
    sys.modules.pop("ultron.server.desktop_control", None)
    del ctypes.windll
    for _k, _v in _saved_modules.items():
        if _v is _MISSING:
            sys.modules.pop(_k, None)
        else:
            sys.modules[_k] = _v
    if _saved_wintypes is _MISSING:
        if hasattr(ctypes, "wintypes"):
            del ctypes.wintypes
    else:
        ctypes.wintypes = _saved_wintypes

RISKY = [
    "alt+f4",
    "f4+alt",
    "control+w",
    "del",
    "shift+del",
    "delete+shift",
    "ctrl+delete+shift",
    "alt+f4+",
    "ctrl + shift + w",
    "l+win",
]
SAFE = ["enter", "ctrl+c", "tab", "pagedown", "ctrl+shift+tab"]


@pytest.mark.parametrize("combo", RISKY)
def test_risky_spellings_need_confirmation(combo):
    assert d._risky_combo(combo.strip().lower().replace(" ", ""))


@pytest.mark.parametrize("combo", SAFE)
def test_harmless_combos_run_directly(combo):
    assert not d._risky_combo(combo)


def test_every_listed_risky_key_is_still_risky():
    assert all(d._risky_combo(k) for k in d._RISKY_KEYS)
