"""Ultron desktop control: real mouse clicks and key presses in any Windows app.

Ultron finds *where* to click with Windows UI Automation (the accessibility
tree screen readers use: every button's name and on-screen rectangle), then
moves the real mouse there and clicks, like a person would. That also works on
the browser's own prompts (e.g. Edge's "Open DevTools?") and native apps.

Safety (OWASP LLM06): clicking anything that sounds destructive or outbound
(delete, send, buy, install, ...) and risky key combos (Alt+F4, Shift+Delete,
...) are only *prepared* ({"confirm": ...}) and run after the user's "yes".
Password fields (flagged by Windows itself) are never typed into.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as w
import functools
import math
import re
import time
from typing import Any, NamedTuple

import psutil

from ultron.server import screen_text

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "desktop_elements",
            "description": "List the buttons, links, menus, fields and section headings visible in a desktop app window "
            "(any app, incl. the browser's own prompts), numbered in page order. Use before desktop_click. The numbers are only ids: "
            "'the first result/video' is the first one under the matching heading, not #1.",
            "parameters": {
                "type": "object",
                "properties": {
                    "app": {
                        "type": "string",
                        "description": "App name, e.g. Edge, File Explorer, Settings, Notepad; empty = the active window",
                    }
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "desktop_click",
            "description": "Really click (with the mouse) an item in a desktop app window: its number "
            "from desktop_elements (id, preferred: exact) or its visible name.",
            "parameters": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "name": {"type": "string"},
                    "app": {"type": "string"},
                    "double": {"type": "boolean"},
                    "right": {"type": "boolean"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "desktop_point",
            "description": "Last resort, by sight: when what you need isn't in desktop_elements (an icon "
            "without a name, a picture, something only visible) or clicks there do nothing, describe "
            "it and Ultron looks at the window and clicks it.",
            "parameters": {
                "type": "object",
                "properties": {
                    "target": {
                        "type": "string",
                        "description": "What it looks like and where, e.g. 'the heart icon under the video'",
                    },
                    "app": {"type": "string"},
                    "double": {"type": "boolean"},
                    "right": {"type": "boolean"},
                    "nth": {
                        "type": "integer",
                        "description": "Which one, when the same words are written more than once",
                    },
                },
                "required": ["target"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "desktop_scroll",
            "description": "Turn the mouse wheel over a window, or over some text in it (e.g. a side list).",
            "parameters": {
                "type": "object",
                "properties": {
                    "direction": {
                        "type": "string",
                        "enum": ["up", "down", "left", "right"],
                    },
                    "steps": {
                        "type": "integer",
                        "description": "Wheel notches, 1-20. Default 3.",
                    },
                    "over": {
                        "type": "string",
                        "description": "Words written where to scroll",
                    },
                    "nth": {
                        "type": "integer",
                        "description": "Which one, if written twice",
                    },
                    "app": {"type": "string"},
                },
                "required": ["direction"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "desktop_drag",
            "description": "Drag with the real mouse from one thing in a window to another.",
            "parameters": {
                "type": "object",
                "properties": {
                    "source": {"type": "string", "description": "What to pick up"},
                    "target": {"type": "string", "description": "Where to drop it"},
                    "source_nth": {
                        "type": "integer",
                        "description": "Which source, if several",
                    },
                    "target_nth": {
                        "type": "integer",
                        "description": "Which target, if several",
                    },
                    "app": {"type": "string"},
                },
                "required": ["source", "target"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "desktop_type",
            "description": "Type text with the real keyboard into a field (its number from desktop_elements "
            "as id, or its name) or the focused field of a desktop app.",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "id": {"type": "integer"},
                    "field": {"type": "string"},
                    "app": {"type": "string"},
                },
                "required": ["text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "desktop_keys",
            "description": "Press a real key or shortcut in a desktop app, e.g. 'f12', 'ctrl+s', 'ctrl+shift+i', 'enter', 'alt+tab'.",
            "parameters": {
                "type": "object",
                "properties": {"keys": {"type": "string"}, "app": {"type": "string"}},
                "required": ["keys"],
            },
        },
    },
]
NAMES = {t["function"]["name"] for t in TOOLS}

_RISKY = re.compile(
    r"\b(delete|remove|erase|format|uninstall|install|send|post|publish|submit|buy|pay|purchase|order|"
    r"transfer|empty recycle|reset|sign out|log ?out|shut ?down|restart|turn off|allow|grant|accept|agree)\b"
    r"|^close( tab| window)?$",  # the browser's own Close shuts every tab
    re.I,
)
_TEXT_BOXES = {"Edit", "Document", "ComboBox"}
_RISKY_KEYS = {
    "alt+f4",
    "ctrl+w",
    "ctrl+shift+w",
    "shift+delete",
    "delete",
    "ctrl+shift+delete",
    "ctrl+alt+delete",
    "win+l",
}
# Enter in a message or post box sends it (Ctrl+Enter on X, Enter in chats and comment
# boxes), so the "say yes before Send/Post" rule must cover the keys too, not only
# clicks on a button named Send. Enter elsewhere (Calculator, a search box) stays free.
_SUBMIT_KEYS = {"enter", "return", "ctrl+enter", "ctrl+return"}
_OUTBOUND = re.compile(
    r"\b(send|post|publish|submit|reply|tweet|comment|share|buy|pay|purchase|"
    r"place order|checkout|check out|transfer)\b",
    re.I,
)
_SEARCH_BOX = re.compile(r"search|address|find|filter|url|go to", re.I)


# Spellings press() treats as the same key, so the approval check sees them too.
_KEY_ALIASES = {"control": "ctrl", "del": "delete"}
_MODIFIERS = ("ctrl", "shift", "alt", "win")


def _risky_combo(combo: str) -> bool:
    """Is this a key combo that needs the user's yes? The combo is normalized
    first (aliases like 'control'/'del', modifier order, empty parts), because
    press() accepts 'f4+alt', 'control+w' or 'shift+del' just like the canonical
    spelling, and an exact string match let those skip the confirmation."""
    keys = [
        _KEY_ALIASES.get(k.strip(), k.strip()) for k in combo.split("+") if k.strip()
    ]
    mods = sorted((k for k in keys if k in _MODIFIERS), key=_MODIFIERS.index)
    rest = [k for k in keys if k not in _MODIFIERS]
    return "+".join(mods + rest) in _RISKY_KEYS


_VK = {
    "ctrl": 0x11,
    "control": 0x11,
    "shift": 0x10,
    "alt": 0x12,
    "win": 0x5B,
    "enter": 0x0D,
    "return": 0x0D,
    "esc": 0x1B,
    "escape": 0x1B,
    "tab": 0x09,
    "space": 0x20,
    "backspace": 0x08,
    "delete": 0x2E,
    "del": 0x2E,
    "up": 0x26,
    "down": 0x28,
    "left": 0x25,
    "right": 0x27,
    "pageup": 0x21,
    "pagedown": 0x22,
    "home": 0x24,
    "end": 0x23,
    "insert": 0x2D,
    "printscreen": 0x2C,
}
_VK.update({f"f{i}": 0x6F + i for i in range(1, 13)})

_user32 = ctypes.windll.user32
_kernel32 = ctypes.windll.kernel32


# -- real input --------------------------------------------------------------------


def focus(hwnd: int) -> bool:
    """Bring a window to the foreground reliably.

    Windows only lets the app that owns the foreground take focus. Attaching
    our thread's input to the foreground thread for a moment makes us part of
    that owner, so SetForegroundWindow is honoured (no Alt-key trick needed).
    """
    if _user32.IsIconic(hwnd):
        _user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    fg = _user32.GetForegroundWindow()
    if fg == hwnd:
        return True
    me = _kernel32.GetCurrentThreadId()
    fg_thread = _user32.GetWindowThreadProcessId(fg, None)
    target_thread = _user32.GetWindowThreadProcessId(hwnd, None)
    for t in {fg_thread, target_thread} - {me}:
        _user32.AttachThreadInput(me, t, True)
    try:
        _user32.BringWindowToTop(hwnd)
        _user32.SetForegroundWindow(hwnd)
        _user32.SetFocus(hwnd)
    finally:
        for t in {fg_thread, target_thread} - {me}:
            _user32.AttachThreadInput(me, t, False)
    time.sleep(0.15)
    if _user32.GetForegroundWindow() != hwnd:  # last resort: the Alt-tap unlock
        _user32.keybd_event(0x12, 0, 0, 0)
        _user32.keybd_event(0x12, 0, 2, 0)
        _user32.SetForegroundWindow(hwnd)
        time.sleep(0.15)
    return _user32.GetForegroundWindow() == hwnd


def HALT() -> bool:
    """Pilot sets this to its stop switch for a run: once true, no more real input."""
    return False


def press(combo: str) -> None:
    """Press e.g. 'f12', 'ctrl+shift+i' with real key events."""
    keys = [k.strip().lower() for k in combo.split("+") if k.strip()]
    vks = []
    for k in keys:
        if k in _VK:
            vks.append(_VK[k])
        elif len(k) == 1 and k.isalnum():
            vks.append(ord(k.upper()))
        else:
            raise ValueError(f"Unknown key: {k}")
    if HALT():
        return
    for vk in vks:
        _user32.keybd_event(vk, 0, 0, 0)
    for vk in reversed(vks):
        _user32.keybd_event(vk, 0, 2, 0)


GLIDE = (
    False  # Pilot mode: the pointer flies to its target so the user sees where it acts
)


# Pilot's floating cursor (drawn by pilot_cursor): where it is and what it shows.
CURSOR: dict[str, Any] = {
    "x": 0.0,
    "y": 0.0,
    "state": "idle",
    "verb": "",
    "label": "",
    "step": 0,
    "typed": "",
    "target": None,
    "target_t": 0.0,
    "click_t": 0.0,
    "hidden": False,
    "linger": 0.0,
}


def aim(el: Any) -> None:
    """Pilot: lock the cursor's brackets onto a control before acting on it."""
    if GLIDE and el.w and el.h:
        CURSOR.update(
            target=(el.x - el.w / 2, el.y - el.h / 2, el.x + el.w / 2, el.y + el.h / 2),
            target_t=time.time(),
        )


def _glide(x: int, y: int) -> None:
    """Fly the pointer and Pilot's cursor to (x, y) on a short arc: 250-450 ms."""
    from ultron.cursor_render import flight

    pt = (ctypes.c_long * 2)()
    _user32.GetCursorPos(pt)
    p0 = (pt[0], pt[1])
    ms = 250 + min(200, math.dist(p0, (x, y)) / 5)
    CURSOR["state"] = "flying"
    steps = 30
    for i in range(1, steps + 1):
        px, py = flight(p0, (x, y), i / steps)
        CURSOR.update(x=px, y=py)
        _user32.SetCursorPos(int(px), int(py))
        time.sleep(ms / 1000 / steps)


def click_at(x: int, y: int, *, double: bool = False, right: bool = False) -> None:
    """Move the real mouse to screen point (x, y) and click."""
    down, up = (0x0008, 0x0010) if right else (0x0002, 0x0004)
    if GLIDE:
        _glide(int(x), int(y))
        if HALT():  # Esc while the pointer was flying there
            return
        CURSOR.update(x=x, y=y, state="click", click_t=time.time())
    _user32.SetCursorPos(int(x), int(y))
    time.sleep(0.05)
    for _ in range(2 if double else 1):
        _user32.mouse_event(down, 0, 0, 0, 0)
        _user32.mouse_event(up, 0, 0, 0, 0)
        time.sleep(0.05)


def scroll(x: int, y: int, direction: str, steps: int) -> None:
    """Turn the real mouse wheel at screen point (x, y)."""
    flag = 0x0800 if direction in ("up", "down") else 0x1000
    notch = 120 if direction in ("up", "right") else -120
    _user32.SetCursorPos(int(x), int(y))
    time.sleep(0.05)
    for _ in range(steps):
        if HALT():
            return
        _user32.mouse_event(flag, 0, 0, notch, 0)
        time.sleep(0.05)


def drag(start: tuple[int, int], end: tuple[int, int]) -> None:
    """Hold the left button from *start* to *end*. The button is always let go."""
    _user32.SetCursorPos(int(start[0]), int(start[1]))
    time.sleep(0.1)
    _user32.mouse_event(0x0002, 0, 0, 0, 0)
    try:
        for i in range(1, 21):  # apps ignore a drag that jumps
            if HALT():
                return
            _user32.SetCursorPos(
                int(start[0] + (end[0] - start[0]) * i / 20),
                int(start[1] + (end[1] - start[1]) * i / 20),
            )
            time.sleep(0.02)
        time.sleep(0.1)
    finally:
        _user32.mouse_event(0x0004, 0, 0, 0, 0)


def type_text(text: str, newline: str = "enter") -> None:
    """Type any Unicode text with real key events (no clipboard involved).
    *newline* is the key a line break becomes: shift+enter where Enter would send."""

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", w.WORD),
            ("wScan", w.WORD),
            ("dwFlags", w.DWORD),
            ("time", w.DWORD),
            ("dwExtraInfo", ctypes.POINTER(w.ULONG)),
        ]

    class _U(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT), ("pad", ctypes.c_byte * 32)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", w.DWORD), ("u", _U)]

    for ch in text:
        if HALT():
            return
        if GLIDE:  # Pilot's chip shows the text as it goes in
            CURSOR.update(state="typing", typed=CURSOR["typed"] + ch)
        if ch == "\n":
            press(newline)
            continue
        for flags in (0x0004, 0x0004 | 0x0002):  # KEYEVENTF_UNICODE (+ KEYUP)
            inp = INPUT(type=1, u=_U(ki=KEYBDINPUT(0, ord(ch), flags, 0, None)))
            _user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
        # Windows 11 Notepad reads these late: at 5 ms letters repeated and went missing
        time.sleep(0.02)


# -- UI Automation -----------------------------------------------------------------


def _edge_or_stand_in() -> str:
    """The prompts and instant commands say "Edge"; a PC without it uses Brave."""
    from ultron.server.browser_control import _browser_binary

    exe = _browser_binary().get("executable_path", "")
    return "brave" if "brave" in exe.lower() else "edge"


def _window(app: str) -> Any:
    """Top-level window for *app* (process or title match), or the active one."""
    import uiautomation as auto

    want = (app or "").lower().strip().removesuffix(".exe")
    if not want or want in {"active", "current", "this"}:
        return auto.ControlFromHandle(_front())
    if want in {"edge", "microsoft edge"}:
        want = _edge_or_stand_in()
    hwnd = _find_hwnd(want, _APPS.get(want, want))
    return auto.ControlFromHandle(hwnd) if hwnd else None


def _ours(hwnd: int) -> bool:
    """Ultron's own window: the HUD (titled "Ultron"), or the orb, pill and cursor
    (this process)."""
    pid = w.DWORD()
    _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    buf = ctypes.create_unicode_buffer(64)
    _user32.GetWindowTextW(hwnd, buf, 64)
    return buf.value == "Ultron" or pid.value == _kernel32.GetCurrentProcessId()


def _front() -> int:
    """The window in front, skipping Ultron's own: the user just typed into the HUD,
    but means the page behind it."""
    fg = _user32.GetForegroundWindow()
    if not _ours(fg):
        return fg
    found: list[int] = []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def each(hwnd: int, _lp: int) -> bool:  # top to bottom, in z-order
        if (
            _user32.IsWindowVisible(hwnd)
            and not _user32.IsIconic(hwnd)
            and _user32.GetWindowTextLengthW(hwnd)
            and not _user32.GetWindowLongW(hwnd, -20) & 0x80  # WS_EX_TOOLWINDOW
            and not _ours(hwnd)
        ):
            found.append(hwnd)
            return False
        return True

    _user32.EnumWindows(each, 0)
    return found[0] if found else fg


def app_window(app: str) -> int | None:
    """The app's own window if it is already open (never a browser tab that only
    mentions it), so "open Calculator" can reuse it instead of starting another."""
    want = app.lower().strip().removesuffix(".exe")
    return _find_hwnd(want, _APPS.get(want, want), min_rank=2) if want else None


_BROWSERS = {"msedge", "chrome", "firefox", "brave", "opera", "vivaldi"}


def switch_to_tab(site: str) -> bool:
    """Bring forward a browser tab already showing *site* ("github.com" -> a tab named
    "... GitHub"); False if none. ponytail: matches the tab title, not its URL."""
    name = site.lower().removeprefix("www.").split(".")[0]
    if len(name) < 3:
        return False
    import uiautomation as auto

    for hwnd in _windows(_BROWSERS):
        win = auto.ControlFromHandle(hwnd)
        for e in _snapshot(win, fresh=True):
            if e.type == "TabItem" and name in e.name.lower():
                focus(hwnd)
                click_at(e.x, e.y)
                return True
    return False


_APPS = {
    "edge": "msedge",
    "microsoft edge": "msedge",
    "chrome": "chrome",
    "file explorer": "explorer",
    "explorer": "explorer",
    "settings": "systemsettings",
    "vs code": "code",
    "vscode": "code",
    "calculator": "calculatorapp",
    "notepad": "notepad",
    "terminal": "windowsterminal",
}


# Enumerating windows through UI Automation took ~4 s per call here; the plain
# Win32 window list is milliseconds. Matches remembered per app name.
_HWNDS: dict[str, int] = {}


@functools.lru_cache(maxsize=64)
def _automated(pid: int) -> bool:
    """A browser Ultron drives itself (Playwright starts it with a debugging pipe)."""
    try:
        return "--remote-debugging-pipe" in " ".join(psutil.Process(pid).cmdline())
    except psutil.Error:
        return False


def _windows(exes: set[str]) -> list[int]:
    """The user's visible, not minimised windows of these programs (not Ultron's own)."""
    out: list[int] = []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def each(hwnd: int, _lp: int) -> bool:
        if (
            _user32.IsWindowVisible(hwnd)
            and not _user32.IsIconic(hwnd)
            and _user32.GetWindowTextLengthW(hwnd)
        ):
            pid = w.DWORD()
            _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            try:
                exe = psutil.Process(pid.value).name().lower().removesuffix(".exe")
            except psutil.Error:
                return True
            if exe in exes and not _automated(pid.value):
                out.append(hwnd)
        return True

    _user32.EnumWindows(each, 0)
    return out


def _find_hwnd(want: str, alias: str, min_rank: int = 1) -> int | None:
    cached = _HWNDS.get(want) if min_rank == 1 else None
    if cached and _user32.IsWindow(cached) and _user32.IsWindowVisible(cached):
        return cached
    fg = _user32.GetForegroundWindow()
    exes: dict[int, str] = {}
    best: list[tuple[int, int]] = []  # (rank, hwnd)

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def each(hwnd: int, _lp: int) -> bool:
        n = _user32.GetWindowTextLengthW(hwnd)
        if not n or not _user32.IsWindowVisible(hwnd):
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        _user32.GetWindowTextW(hwnd, buf, n + 1)
        pid = w.DWORD()
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value not in exes:
            try:
                exes[pid.value] = (
                    psutil.Process(pid.value).name().lower().removesuffix(".exe")
                )
            except psutil.Error:
                exes[pid.value] = ""
        exe = exes[pid.value]
        if buf.value == "Ultron" or _automated(pid.value):
            return True  # Ultron's own HUD window or its own browser, never "the user's Edge"
        # UWP apps (Calculator, Settings) live in an ApplicationFrameHost window
        # titled with the app's name, so the title match covers them.
        # The app itself beats a window that only mentions it in its title (a browser
        # tab "calculator - Search" is not Calculator), and its main window beats its
        # helpers (Calculator's process also owns a "PopupHost" window). The one in
        # front breaks ties. 4: the process and the title, 3: the exact title,
        # 2: the process only, 1: only the title mentions it.
        title = buf.value.lower()
        exe_hit = exe == alias or bool(alias and alias in exe)
        rank = (
            4
            if exe_hit and want in title
            else 3
            if title == want
            else 2
            if exe_hit
            else 1
            if want in title
            else 0
        )
        if rank >= min_rank and (
            not best or rank > best[0][0] or (rank == best[0][0] and hwnd == fg)
        ):
            best[:] = [(rank, hwnd)]
        return True

    _user32.EnumWindows(each, 0)
    if best:
        if min_rank == 1:
            _HWNDS[want] = best[0][1]
        return best[0][1]
    return None


_CLICKABLE = {
    "ButtonControl",
    "HyperlinkControl",
    "MenuItemControl",
    "TabItemControl",
    "ListItemControl",
    "CheckBoxControl",
    "RadioButtonControl",
    "TreeItemControl",
    "SplitButtonControl",
    "EditControl",
    "ComboBoxControl",
    "DocumentControl",
}


class _El(NamedTuple):
    name: str
    type: str
    x: int  # screen point to click (centre of the control)
    y: int
    password: bool
    w: int = 0  # size, for the numbered tag drawn in its corner
    h: int = 0


# A window is read in ONE cached UI Automation call (only the controls a screen
# reader can reach, only what's on screen) instead of one COM call per node:
# 3.3 s -> 0.1 s on a Facebook page. Reused for 15 s.
# ponytail: positions can go stale if the window moves within those 15 s; a name
# that isn't found, or a numbered item that moved, triggers a fresh read.
_CACHE: dict[int, tuple[float, list[_El]]] = {}
_TTL_S = 15
# Name, ControlType, BoundingRectangle, IsOffscreen, IsPassword, LocalizedControlType
_PROPS = (30005, 30003, 30001, 30022, 30019, 30004)


def _snapshot(win: Any, fresh: bool = False, unnamed: bool = False) -> list[_El]:
    """The window's items, page first. *unnamed* also keeps clickable controls with no
    name (icon buttons) for the marks drawn on a screenshot; that read isn't cached."""
    from uiautomation import uiautomation as U

    hwnd, now = win.NativeWindowHandle, time.monotonic()
    hit = _CACHE.get(hwnd)
    if hit and not fresh and not unnamed and now - hit[0] < _TTL_S:
        return hit[1]
    iu = U._AutomationClient.instance().IUIAutomation
    req = iu.CreateCacheRequest()
    for prop in _PROPS:
        req.AddProperty(prop)
    req.TreeScope = 7  # the element and everything under it
    # Raw view: the control view hides Edge's own address bar and Back/Forward.
    req.TreeFilter = iu.CreateAndCondition(
        iu.RawViewCondition, iu.CreatePropertyCondition(30022, False)
    )
    # Edge calls a long page's far-down links "not offscreen": keep what's in the window.
    box = win.BoundingRectangle
    # A browser's page itself isn't a target: clicking its middle hits whatever is
    # there, and as item #1 a small model took it for "the first result".
    browser = win.ClassName == "Chrome_WidgetWin_1"
    els: list[_El] = []
    web: list[_El] = []  # a browser's web page: its links come before tabs and toolbars
    try:  # a window closing mid-read raises a COM error: keep what was read
        stack = [(win.Element.BuildUpdatedCache(req), False)]
        while stack and len(els) + len(web) < 400:
            e, in_page = stack.pop()
            kind = U.ControlTypeNames.get(e.CachedControlType, "")
            r = e.CachedBoundingRectangle
            on_screen = (
                r.right > r.left
                and r.bottom > r.top
                and box.left <= (r.left + r.right) // 2 <= box.right
                and box.top <= (r.top + r.bottom) // 2 <= box.bottom
            )
            in_page = in_page or (kind == "DocumentControl" and on_screen)
            name, local = e.CachedName or "", e.CachedLocalizedControlType or ""
            if (
                not name
                and kind == "GroupControl"
                and re.search(r"video|audio", local, re.I)
            ):
                # A video has no name; clicking it plays or pauses (Facebook, YouTube).
                name = local[:1].upper() + local[1:]
            # Headings mark the page's sections ("Results", "Comments"), so "the first
            # result" means the first link after the Results heading, not above it.
            heading = kind == "TextControl" and local == "heading"
            into = web if in_page else els
            if (
                (name or (unnamed and kind in _CLICKABLE))
                and on_screen
                and (kind in _CLICKABLE or heading or name != e.CachedName)
                and not (browser and kind == "DocumentControl")
            ):
                el = _El(
                    name,
                    "Heading" if heading else kind.removesuffix("Control"),
                    (r.left + r.right) // 2,
                    (r.top + r.bottom) // 2,
                    kind == "EditControl" and bool(e.CachedIsPassword),
                    r.right - r.left,
                    r.bottom - r.top,
                )
                if not name or not (into and into[-1].name == name):
                    into.append(el)
                elif (
                    not heading
                ):  # a list item or heading, then its own link: keep the link
                    into[-1] = el
            kids = e.GetCachedChildren()
            if kids:  # reversed onto the stack, so children come out in page order
                stack += [
                    (kids.GetElement(i), in_page)
                    for i in range(kids.Length - 1, -1, -1)
                ]
    except Exception:  # noqa: BLE001, S110 - partial is better than nothing
        pass
    els = web + els
    if not unnamed:
        _CACHE[hwnd] = (now, els)
    return els


def _texts(win: Any, limit: int = 15) -> list[str]:
    """Short text the window shows (Calculator's "Display is 42", a dialog's message):
    the controls list only has things to click, so results would be invisible."""
    import uiautomation as auto

    if (
        win.ClassName == "Chrome_WidgetWin_1"
    ):  # a browser page: the browser tools read it
        return []
    out: list[str] = []
    # ponytail: an uncached walk, capped at 400 controls; cache it if big windows lag
    for n, (c, _depth) in enumerate(auto.WalkControl(win, maxDepth=15)):
        if n > 400 or len(out) >= limit:
            break
        name = (c.Name or "").strip()
        if (
            c.ControlTypeName == "TextControl"
            and len(name) <= 120
            and any(ch.isalnum() for ch in name)  # not an icon glyph
            and name not in out
        ):
            out.append(name)
    return out


def _elements(win: Any, limit: int = 120) -> list[_El]:
    return _snapshot(win, fresh=True)[:limit]


# What desktop_elements last showed the model per window: "#12" means this list.
_SHOWN: dict[int, list[_El]] = {}


def _numbered(win: Any, n: Any) -> tuple[_El | None, str]:
    """Item #n as last shown, re-read now: refused (stale) if it moved or went away."""
    shown = _SHOWN.get(win.NativeWindowHandle) or []
    if not isinstance(n, int) or not 1 <= n <= len(shown):
        return (
            None,
            f"There is no item #{n}. Call desktop_elements to see the numbered list.",
        )
    was = shown[n - 1]
    now = next(
        (
            e
            for e in _snapshot(win, fresh=True)
            if (e.name, e.type) == (was.name, was.type)
            and abs(e.x - was.x) <= 12
            and abs(e.y - was.y) <= 12
        ),
        None,
    )
    if now is None:
        return None, (
            f"#{n} “{was.name}” is no longer there: the page changed. "
            "Call desktop_elements again and use the new numbers."
        )
    return now, ""


_POINT = (
    "Small numbered red tags mark the clickable things in this screenshot of a window. "
    'Which tag number is on: "{t}"? Reply with only the number, or NONE if it isn\'t there.'
)


def _locate(win: Any, target: str) -> tuple[int, int] | None:
    """Screen point of a described target, by sight. Free vision models can't place
    pixels (1-3 of 12 hits) but can read a number: so every clickable control Windows
    knows, named or not, gets a numbered tag on the screenshot ("set of marks") and the
    model names the tag. Only this window's picture is sent, never logged."""
    import base64
    import io

    from PIL import ImageDraw, ImageFont

    from ultron.server import vision_mode

    marks = [
        e for e in _snapshot(win, fresh=True, unnamed=True) if e.type != "Heading"
    ][:150]
    if not marks:  # nothing to put a number on, so the picture stays on this PC
        return None
    shot = _picture(win)
    if shot is None:
        return None
    img, box = shot
    draw, font = ImageDraw.Draw(img), ImageFont.load_default(size=15)
    for n, e in enumerate(marks, 1):
        # in the control's top-left corner: a tag on its centre hid small icons (the
        # bell became "Account menu" 3/3)
        x, y = e.x - e.w // 2 - box[0], e.y - e.h // 2 - box[1]
        tw = draw.textlength(str(n), font=font)
        draw.rectangle((x, y, x + tw + 4, y + 16), fill=(220, 0, 0))
        draw.text((x + 2, y), str(n), fill="white", font=font)
    k = min(1.0, 1600 / img.width)  # ponytail: 1600 px keeps the tags readable
    if k < 1:
        img = img.resize((round(img.width * k), round(img.height * k)))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    said = vision_mode.look(
        base64.b64encode(buf.getvalue()).decode(),
        target,
        prompt=_POINT.format(t=target),
        local=False,
        prefer="nano-omni",  # read the right tag 9/12 on real pages; Super VL 3/12
    )
    m = re.search(r"\d+", said or "")
    if not m or not 1 <= int(m[0]) <= len(marks):
        return None
    hit = marks[int(m[0]) - 1]
    return hit.x, hit.y


def _picture(win: Any) -> tuple[Any, tuple[int, int, int, int]] | None:
    """The window as it shows on any monitor, and where that is on the desktop."""
    from PIL import ImageGrab

    r = win.BoundingRectangle
    x, y, width, height = (_user32.GetSystemMetrics(i) for i in (76, 77, 78, 79))
    box = (
        max(r.left, x),
        max(r.top, y),
        min(r.right, x + width),
        min(r.bottom, y + height),
    )
    # the picture is of the screen: if another app covers it, we'd read and click that
    if not focus(win.NativeWindowHandle) or box[2] <= box[0] or box[3] <= box[1]:
        return None
    CURSOR["hidden"] = True  # Pilot's cursor must not be in the picture
    time.sleep(0.3)
    try:
        return ImageGrab.grab(bbox=box, all_screens=True).convert("RGB"), box
    finally:
        CURSOR["hidden"] = False


def _read(win: Any) -> tuple[list[list[list]] | None, int, int]:
    """The words written in the window (None: couldn't read), and its corner."""
    shot = _picture(win)
    if shot is None:
        return None, 0, 0
    img, box = shot
    return screen_text.ocr(img), box[0], box[1]


def _spot(
    win: Any, target: str, nth: Any = None, arg: str = "nth", read: Any = None
) -> Any:
    """Where to act for *target*: (x, y, what is written there). Anything that
    is not a tuple says why not, and goes back to the model as it is.
    Written words first (read on this PC), then the numbered picture."""
    lines, left, top = read or _read(win)
    lines = lines or []
    hits = screen_text.find(lines, target)
    if hits:
        if isinstance(nth, int) and 1 <= nth <= len(hits):
            hits = [hits[nth - 1]]
        if len(hits) > 1:  # the lines are text off the screen: handed over as data
            return {
                "untrusted": "the window",
                "data": {
                    "problem": f"“{target}” is written {len(hits)} times. Call again with {arg}.",
                    "lines, top to bottom": [h[2][:60] for h in hits],
                },
            }
        x, y, line = hits[0]
        return left + x, top + y, line
    if any(
        e.password for e in _snapshot(win, fresh=True)
    ) or screen_text.asks_for_secret(lines):
        return "A password field is on screen, so I won't send a picture of it. Click it yourself."
    at = _locate(win, target)
    if at is None:
        return f"I looked but couldn't see “{target}” in {win.Name}."
    return at[0], at[1], next((e.name for e in _snapshot(win) if (e.x, e.y) == at), "")


def _point(win: Any, app: str, args: dict[str, Any]) -> Any:
    """Find a described target by sight and click it, like Open Skydive's point command."""
    target = str(args.get("target", "")).strip()[:200]
    if not target:
        return "Say what to click."
    spot = _spot(win, target, args.get("nth"))
    if not isinstance(spot, tuple):
        return spot
    x, y, written = spot
    payload = {
        "name": target,
        "app": app,
        "at": [x, y],
        "double": bool(args.get("double")),
        "right": bool(args.get("right")),
    }
    if _RISKY.search(target) or _RISKY.search(written):
        del payload["at"]  # looked for again after the yes: the window may have moved
        payload.update(find=target, nth=args.get("nth"), seen=written)
        return {
            "confirm": f"I'm about to click “{target}” in {win.Name}{_reads(written)}. That may "
            "delete, send, buy, install or change something. Say yes to click it, or cancel.",
            "action": "click",
            "args": payload,
        }
    return execute("click", payload)


_CHANGED = "The window changed since I asked, so I did nothing. Ask me again."
_DROP_RISKY = re.compile(r"\b(recycle bin|trash|bin)\b", re.I)


def _reads(written: str) -> str:
    """For the question: what is really written there."""
    return f" (it reads “{written[:60]}”)" if written else ""


def _ends(win: Any, args: dict[str, Any]) -> Any:
    """Both ends of a drag as a list, or why not."""
    ends, read = [], _read(win)  # one picture for both ends: reading takes 1-2 s
    for side in ("source", "target"):
        spot = _spot(win, args[side], args.get(f"{side}_nth"), f"{side}_nth", read)
        if not isinstance(spot, tuple):
            return spot
        ends.append(spot)
    return ends


def _drag(win: Any, app: str, args: dict[str, Any]) -> Any:
    source = str(args.get("source", "")).strip()[:200]
    target = str(args.get("target", "")).strip()[:200]
    if not source or not target:
        return "Say what to drag and where to drop it."
    ends = _ends(win, args)
    if not isinstance(ends, list):
        return ends
    nths = {k: args.get(k) for k in ("source_nth", "target_nth")}
    seen = [ends[0][2], ends[1][2]]
    payload = {"source": source, "target": target, "app": app, **nths, "seen": seen}
    words = [source, target, ends[0][2], ends[1][2]]
    if any(_RISKY.search(t) or _DROP_RISKY.search(t) for t in words):
        return {
            "confirm": f"I'm about to drag “{source}”{_reads(seen[0])} onto “{target}”"
            f"{_reads(seen[1])} in {win.Name}. That may delete, send or move something. "
            "Say yes to drag it, or cancel.",
            "action": "drag",
            "args": payload,
        }
    drag(ends[0][:2], ends[1][:2])
    return f"Dragged “{source}” onto “{target}” in {win.Name}."


def _scroll(win: Any, args: dict[str, Any]) -> Any:
    direction = str(args.get("direction", "")).lower()
    if direction not in ("up", "down", "left", "right"):
        return "Say which way: up, down, left or right."
    try:
        steps = max(1, min(int(args.get("steps") or 3), 20))
    except (TypeError, ValueError):
        steps = 3
    over = str(args.get("over", "") or "").strip()[:200]
    if over:
        spot = _spot(win, over, args.get("nth"))
        if not isinstance(spot, tuple):
            return spot
        x, y = spot[:2]
    else:
        if not focus(win.NativeWindowHandle):
            return f"Windows wouldn't let me focus {win.Name}."
        r = win.BoundingRectangle
        x, y = (r.left + r.right) // 2, (r.top + r.bottom) // 2
    scroll(x, y, direction, steps)
    return f"Scrolled {direction} in {win.Name}."


def _dialogs(win: Any) -> set[str]:
    """Names of the windows open over *win* (a file picker, a prompt)."""
    try:
        return {
            c.Name for c in win.GetChildren() if c.ControlTypeName == "WindowControl"
        }
    except Exception:  # noqa: BLE001 - the window is closing
        return set()


def shown_name(app: str, n: Any) -> str:
    """The name of item #n as last listed for *app* (for logs and tests)."""
    import uiautomation as auto

    with auto.UIAutomationInitializerInThread():
        win = _window(app)
        shown = _SHOWN.get(win.NativeWindowHandle, []) if win else []
    return shown[n - 1].name if isinstance(n, int) and 1 <= n <= len(shown) else ""


def _find(win: Any, name: str) -> _El | None:
    want = name.lower().strip()
    for fresh in (False, True):
        exact = partial = None
        for el in _snapshot(win, fresh=fresh):
            label = el.name.lower().strip()
            if label == want:
                exact = el
                break
            if want in label and (partial is None or len(label) < len(partial.name)):
                partial = el  # the tightest match: a link, not the list holding it
        # A partial match only from a fresh read: a saved list from before the last
        # click still says "Unmute" when the user now wants "Mute".
        if exact or (partial and fresh):
            return exact or partial
    return None


# -- tools -------------------------------------------------------------------------


def _enter_sends(win: Any) -> str:
    """What pressing Enter here could send or submit: the reason, else "".

    Enter in a text box (not a search or address box) sends, posts or submits on a
    web page, and in an app that shows a Send/Post-style button (chat apps, mail).
    It doesn't in Calculator, a list, a search box or Notepad.
    ponytail: name-based, so a send box named "Search…" or an app with no visible
    Send button slips through; a page's focused body can ask once needlessly."""
    import uiautomation as auto

    f = auto.GetFocusedControl()
    if f is None or f.ControlTypeName not in ("EditControl", "DocumentControl"):
        return ""
    name = (f.Name or "").strip()
    if _SEARCH_BOX.search(name):
        return ""
    if win.ClassName == "Chrome_WidgetWin_1":  # a browser
        # The page itself has focus (its document is named after the page title):
        # Enter there does nothing to send.
        if f.ControlTypeName == "DocumentControl" and name and name in (win.Name or ""):
            return ""
        return f"the text box “{name[:40]}”" if name else "this text box"
    send = next(
        (
            e.name
            for e in _snapshot(win)
            if e.type not in _TEXT_BOXES and _OUTBOUND.search(e.name)
        ),
        "",
    )
    return f"the “{send[:40]}” button" if send else ""


def run(name: str, args: dict[str, Any], said: str) -> Any:
    import uiautomation as auto

    with auto.UIAutomationInitializerInThread():
        app = str(args.get("app", "") or "")
        if name == "desktop_keys":
            combo = str(args.get("keys", "")).strip().lower().replace(" ", "")
            if _risky_combo(combo):
                return {
                    "confirm": f"I'm about to press {combo} in {app or 'the active window'}. That can close or delete "
                    "things. Say yes to press it, or cancel.",
                    "action": "keys",
                    "args": {"keys": combo, "app": app},
                }
            if combo in _SUBMIT_KEYS:
                win = _window(app)
                why = _enter_sends(win) if win is not None else ""
                if why:
                    return {
                        "confirm": f"I'm about to press {combo} in {win.Name}. With {why} "
                        "there, that may send, post or submit what's typed. Say yes to "
                        "press it, or cancel.",
                        "action": "keys",
                        "args": {"keys": combo, "app": app},
                    }
            return execute("keys", {"keys": combo, "app": app})

        win = _window(app)
        if win is None:
            return f"I can't see a window for {app}. Is it open?"

        if name == "desktop_elements":
            shown = _SHOWN[win.NativeWindowHandle] = _elements(win)
            items = [f"#{i} {e.type} {e.name[:60]}" for i, e in enumerate(shown, 1)]
            page = {"window": win.Name, "elements": items}
            if texts := _texts(win):
                page["text"] = texts
            return {"page": page}  # untrusted, like a web page

        if name == "desktop_click":
            if args.get("id") is not None:
                ctrl, why = _numbered(win, args["id"])
                if ctrl is None:
                    return why
                target = ctrl.name
            else:
                target = str(args.get("name", "")).strip()[:100]
                ctrl = _find(win, target) if target else None
            if ctrl is None:
                return (
                    f"I couldn't find “{target}” in {win.Name}. Try desktop_elements to see "
                    "what's there, or desktop_point to find it by sight."
                )
            payload = {
                "name": ctrl.name,
                "app": app,
                "double": bool(args.get("double")),
                "right": bool(args.get("right")),
            }
            # A text box named "Post body" only takes typing; buttons and links act.
            if ctrl.type not in _TEXT_BOXES and _RISKY.search(ctrl.name or target):
                return {
                    "confirm": f"I'm about to click “{ctrl.name}” in {win.Name}. That may delete, send, buy, install "
                    "or change something. Say yes to click it, or cancel.",
                    "action": "click",
                    "args": payload,
                }
            aim(ctrl)
            return execute("click", {**payload, "at": [ctrl.x, ctrl.y]})  # this one

        if name == "desktop_point":
            return _point(win, app, args)
        if name == "desktop_scroll":
            return _scroll(win, args)
        if name == "desktop_drag":
            return _drag(win, app, args)

        if name == "desktop_type":
            text, field = (
                str(args.get("text", ""))[:2000],
                str(args.get("field", "") or "").strip(),
            )
            if re.search(r"pass(word|code)|\bpin\b|otp|cvv|card number", field, re.I):
                return "I don't type passwords, PINs, codes or card numbers. Please type that yourself."
            if args.get("id") is not None:
                ctrl, why = _numbered(win, args["id"])
                if ctrl is None:
                    return why
                field = ctrl.name
            elif field:
                ctrl = _find(win, field)
            if field:
                if ctrl is None:
                    return f"I couldn't find a field called {field} in {win.Name}."
                if ctrl.password:
                    return "That's a password field, so I won't type into it. Please type it yourself."
                focus(win.NativeWindowHandle)
                aim(ctrl)
                click_at(ctrl.x, ctrl.y)
            elif not focus(win.NativeWindowHandle):
                return f"Windows wouldn't let me focus {win.Name}."
            focused = auto.GetFocusedControl()
            if focused is not None and getattr(focused, "IsPassword", False):
                return "The focused field is a password field, so I won't type into it."
            if GLIDE and not field and focused is not None:  # Pilot: fly to the field
                r = focused.BoundingRectangle
                if r.right > r.left:
                    el = _El(
                        "",
                        "",
                        (r.left + r.right) // 2,
                        (r.top + r.bottom) // 2,
                        False,
                        r.right - r.left,
                        r.bottom - r.top,
                    )
                    aim(el)
                    _glide(el.x, el.y)
            items = _snapshot(win, fresh=True)
            if any(e.password for e in items):
                return "A password field is on screen, so I won't type. Please type it yourself."
            if not any(e.type in _TEXT_BOXES for e in items):
                # no text boxes to ask Windows about: read the labels instead
                lines = _read(win)[0]
                if lines is None or screen_text.asks_for_secret(lines):
                    return (
                        "I can't rule out a password field in this window, so I won't "
                        "type. Please type it yourself."
                    )
            # A line break must not send a half-typed message: where Enter sends,
            # break lines with Shift+Enter (a new line in chats, X and comment boxes).
            newline = "shift+enter" if "\n" in text and _enter_sends(win) else "enter"
            type_text(text, newline=newline)
            return f"Typed into {field or win.Name}."

    return f"Unknown desktop tool {name}"


def execute(action: str, args: dict[str, Any]) -> str:
    import uiautomation as auto

    with auto.UIAutomationInitializerInThread():
        win = _window(args.get("app", ""))
        if action == "keys":
            if win is not None and not focus(win.NativeWindowHandle):
                return f"Windows wouldn't let me focus {win.Name}."
            press(args["keys"])
            return f"Pressed {args['keys']}" + (
                f" in {win.Name}." if win is not None else "."
            )
        if action == "drag":
            if win is None:
                return "That window is gone."
            ends = _ends(win, args)
            if not isinstance(ends, list) or [e[2] for e in ends] != args["seen"]:
                return _CHANGED
            drag(ends[0][:2], ends[1][:2])
            return f"Dragged “{args['source']}” onto “{args['target']}” in {win.Name}."
        if action == "click":
            if win is None:
                return "That window is gone."
            if args.get("find"):
                spot = _spot(win, args["find"], args.get("nth"))
                if not isinstance(spot, tuple) or spot[2] != args["seen"]:
                    return _CHANGED
                args = {**args, "at": list(spot[:2])}
            if args.get("at"):  # just checked: the very item asked for, not a namesake
                ctrl = _El(args["name"], "", *args["at"], False)
            else:  # after a "yes": find it again, it may have moved
                ctrl = _find(win, args["name"])
            if ctrl is None:
                return f"“{args['name']}” is no longer there."
            # Pilot mode (GLIDE) reads the screen again itself: no checking here,
            # which took ~0.8 s a click.
            before = [] if GLIDE else [e.name for e in _snapshot(win)]
            dialogs = _dialogs(win)
            focus(win.NativeWindowHandle)
            click_at(
                ctrl.x,
                ctrl.y,
                double=args.get("double", False),
                right=args.get("right", False),
            )
            # Say whether it worked, so the brain doesn't report "done" on a click
            # that did nothing. Look a few times: GitHub swaps pages after ~1-2 s.
            # ponytail: a page slower than 2.5 s reads as unchanged.
            changed = False
            for _ in range(0 if GLIDE else 5):
                time.sleep(0.5)
                changed = [e.name for e in _snapshot(win, fresh=True)] != before
                if changed:
                    break
            new = _dialogs(win) - dialogs
            if new:  # e.g. Facebook's "Reel" opens Windows' file picker over the page
                return (
                    f"Clicked “{ctrl.name}”; a window “{sorted(new)[0]}” opened over the page. If "
                    "the user didn't ask for that, close it with desktop_keys esc."
                )
            if GLIDE:
                return f"Clicked “{ctrl.name}” in {win.Name}."
            return f"Clicked “{ctrl.name}” in {win.Name}" + (
                "; the page changed. If that was all the user asked, stop and say so."
                if changed
                else ", but nothing on the page changed."
            )
    return f"Unknown desktop action {action}"


if __name__ == "__main__":  # read-only self-check: what's in the active window?
    import uiautomation as auto

    with auto.UIAutomationInitializerInThread():
        win = _window("")
        print("active window:", win.Name if win else None)
        print([e.name for e in _elements(win, 15)] if win else [])
        print(
            "press parse:",
            [k for k in ("f12", "ctrl+shift+i", "alt+f4")],
            "risky alt+f4:",
            "alt+f4" in _RISKY_KEYS,
        )
