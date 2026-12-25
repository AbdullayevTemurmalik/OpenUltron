"""Ultron PC control (Windows): open/close apps, system status, temp cleanup,
startup apps.

Safety model (OWASP LLM06 "excessive agency"): read-only and low-risk actions
run directly. Anything that closes, deletes or changes settings is only
*prepared* here and returned as {"confirm": ...}; the brain holds it and runs
``execute()`` only after the user's next message is a clear yes. Websites the
user didn't name themselves also need a yes, so injected text can't use the
browser to leak data to an attacker's URL.
"""

from __future__ import annotations

import os
import re
import shutil
import stat
import sys
import tempfile
import time
import webbrowser
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus, urlparse

import psutil

from ultron.core.utils import open_path

_MAC = sys.platform == "darwin"
_LINUX = sys.platform.startswith("linux")

# site -> when open_website last opened it. ponytail: time only; a tab closed
# within 3 minutes is "still open" until then.
_OPENED: dict[str, float] = {}


def _running(app: str) -> int | None:
    try:
        from ultron.server.desktop_control import app_window
    except Exception:  # not on Windows
        return None
    return app_window(app)


def _switch_to_tab(site: str) -> bool:
    try:
        from ultron.server.desktop_control import switch_to_tab
    except Exception:  # not on Windows
        return False
    return switch_to_tab(site)


def _showing(site: str) -> bool:
    """A window of the user's (not Ultron's) already shows this site, e.g. "GitHub - Edge"."""
    try:
        from ultron.server.desktop_control import _HWNDS, _find_hwnd
    except Exception:  # not on Windows
        return False
    name = site.split(".")[0]
    _HWNDS.pop(name, None)  # the tab may have changed since: look again
    return len(name) > 2 and _find_hwnd(name, name) is not None


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "open_app",
            "description": "Open/launch an app on the user's PC by name (e.g. Chrome, Edge, Notepad, VS Code, Spotify, Calculator, File Explorer, Settings).",
            "parameters": {
                "type": "object",
                "properties": {"name": {"type": "string"}},
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_website",
            "description": (
                "Open a website in the USER'S OWN everyday browser (Edge/Chrome, where they are signed in), or search "
                "Google when given plain words. To read or click on that page afterwards, use desktop_elements and "
                "desktop_click with app 'Edge' (or 'Chrome'). Never call this again for a site already open."
            ),
            "parameters": {
                "type": "object",
                "properties": {"url_or_search": {"type": "string"}},
                "required": ["url_or_search"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "system_status",
            "description": "Current CPU, RAM and disk usage plus the apps using the most memory/CPU.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "close_app",
            "description": "Close a running app by name (asks the user to confirm first; unsaved work may be lost).",
            "parameters": {
                "type": "object",
                "properties": {"name": {"type": "string"}},
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "clean_temp_files",
            "description": "Free disk space by deleting temporary files older than a day (shows the size and asks the user to confirm first).",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "startup_apps",
            "description": "List apps that start automatically with Windows and whether each is enabled.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_startup_app",
            "description": "Enable or disable an app starting with Windows (asks the user to confirm first).",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "enabled": {"type": "boolean"},
                },
                "required": ["name", "enabled"],
            },
        },
    },
]
NAMES = {t["function"]["name"] for t in TOOLS}

# Never offered for closing: killing these breaks Windows or Ultron itself.
_PROTECTED = {
    "system",
    "registry",
    "smss",
    "csrss",
    "wininit",
    "winlogon",
    "services",
    "lsass",
    "svchost",
    "dwm",
    "explorer",
    "fontdrvhost",
    "sihost",
    "ctfmon",
    "conhost",
    "audiodg",
    "memory compression",
    "python",
    "pythonw",
    "node",
    "uv",
    "ollama",
    "ollama app",
    "llama-server",
    "ultron",
    "msmpeng",
}

_ALIASES = {
    "chrome": "chrome",
    "google chrome": "chrome",
    "edge": "msedge",
    "microsoft edge": "msedge",
    "notepad": "notepad",
    "calculator": "calc",
    "calc": "calc",
    "paint": "mspaint",
    "file explorer": "explorer",
    "explorer": "explorer",
    "files": "explorer",
    "settings": "ms-settings:",
    "task manager": "taskmgr",
    "terminal": "wt",
    "cmd": "cmd",
    "command prompt": "cmd",
    "powershell": "powershell",
    "vs code": "code",
    "vscode": "code",
    "visual studio code": "code",
    "control panel": "control",
}

_LINUX_ALIASES = {
    "chrome": "google-chrome",
    "google chrome": "google-chrome",
    "edge": "google-chrome",
    "microsoft edge": "google-chrome",
    "browser": "google-chrome",
    "google": "google-chrome",
    "firefox": "firefox",
    "telegram": "telegram",
    "telegram desktop": "telegram",
    "terminal": "konsole",
    "console": "konsole",
    "konsole": "konsole",
    "files": "dolphin",
    "file explorer": "dolphin",
    "file manager": "dolphin",
    "dolphin": "dolphin",
    "calculator": "kcalc",
    "calc": "kcalc",
    "notepad": "kate",
    "text editor": "kate",
    "editor": "kate",
    "kate": "kate",
    "settings": "systemsettings",
    "system settings": "systemsettings",
    "vs code": "visual studio code",
    "vscode": "visual studio code",
    "code": "visual studio code",
    "vlc": "vlc",
}


def _linux_desktop_apps() -> dict[str, tuple[str, list[str]]]:
    """Scan XDG .desktop entries: key -> (display_name, argv)."""
    import shlex

    dirs = [
        Path.home() / ".local/share/applications",
        Path("/usr/local/share/applications"),
        Path("/usr/share/applications"),
        Path.home() / ".local/share/flatpak/exports/share/applications",
        Path("/var/lib/flatpak/exports/share/applications"),
    ]
    found: dict[str, tuple[str, list[str]]] = {}
    for root in dirs:
        if not root.is_dir():
            continue
        for entry in root.glob("*.desktop"):
            try:
                text = entry.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            in_main = False
            name = exec_line = ""
            hidden = False
            is_app = False
            for raw in text.splitlines():
                line = raw.strip()
                if line.startswith("[") and line.endswith("]"):
                    in_main = line == "[Desktop Entry]"
                    continue
                if not in_main or "=" not in line or line.startswith("#"):
                    continue
                k, v = line.split("=", 1)
                k, v = k.strip(), v.strip()
                if k == "Type":
                    is_app = v == "Application"
                elif k in ("Hidden", "NoDisplay") and v.lower() == "true":
                    hidden = True
                elif k == "Name" and not name:
                    name = v
                elif k == "Exec" and not exec_line:
                    exec_line = v
            if not is_app or hidden or not name or not exec_line:
                continue
            try:
                parts = shlex.split(exec_line)
            except ValueError:
                continue
            argv = [
                tok for tok in parts
                if tok not in ("%f", "%F", "%u", "%U", "%i", "%c", "%k", "%d", "%D", "%n", "%N", "%v", "%m", "@@u", "@@U", "@@")
            ]
            while argv and argv[-1] == "--":
                argv.pop()
            if not argv:
                continue
            found.setdefault(name.lower(), (name, argv))
            found.setdefault(entry.stem.lower(), (name, argv))
    return found


def _launch_linux_app(target: str, key: str) -> str:
    import subprocess

    apps = _linux_desktop_apps()
    query = _LINUX_ALIASES.get(key, key)
    hit = apps.get(query) or apps.get(key)
    if hit is None:
        candidates = [(n, val) for n, val in apps.items() if query in n or key in n]
        candidates.sort(key=lambda item: (not re.search(rf"\b{re.escape(query)}\b", item[0]), len(item[1][0])))
        if candidates:
            hit = candidates[0][1]
    if hit is not None:
        display_name, argv = hit
        subprocess.Popen(argv, start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return f"Opened {display_name}."
    cand = _LINUX_ALIASES.get(key, key)
    if re.fullmatch(r"[a-zA-Z0-9._-]+", cand):
        exe = shutil.which(cand)
        if exe:
            subprocess.Popen([exe], start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return f"Opened {target}."
    return f"I couldn't find an app called {target} on this PC."


def _load_chrome_profile_map() -> dict[str, str]:
    """Load optional local numbered profile aliases from ~/.openjarvis/chrome-profiles.json."""
    import json

    cfg = Path.home() / ".openjarvis/chrome-profiles.json"
    if cfg.exists():
        try:
            data = json.loads(cfg.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return {str(k).strip().lower(): str(v).strip() for k, v in data.items() if v}
        except (OSError, ValueError):
            pass
    return {}


def _match_chrome_profile(wanted: str) -> str | None:
    if not wanted:
        return None
    import json

    w = wanted.strip().lower()
    mapping = _load_chrome_profile_map()
    if w in mapping:
        return mapping[w]
    m_num = re.search(r"\b([1-9])\b", w)
    if m_num and not re.search(r"\bprofile\s*[0-9]+\b", w) and m_num.group(1) in mapping:
        return mapping[m_num.group(1)]
    ls = Path.home() / ".config/google-chrome/Local State"
    if not ls.exists():
        return None
    try:
        cache = json.loads(ls.read_text(encoding="utf-8", errors="ignore")).get("profile", {}).get("info_cache", {})
    except Exception:
        return None
    for folder, info in cache.items():
        name = str(info.get("name", "")).lower()
        gaia = str(info.get("gaia_given_name", "")).lower()
        if w == folder.lower() or w == name or w == gaia or (len(w) >= 3 and (w in name or w in gaia)):
            return folder
    return None


# -- helpers -------------------------------------------------------------------


def _app_dirs() -> list[Path]:
    """Where macOS keeps apps: the Start Menu's equivalent."""
    return [
        Path("/Applications"),
        Path("/System/Applications"),
        Path("/Applications/Utilities"),
        Path.home() / "Applications",
    ]


def _start_menu_shortcuts() -> dict[str, Path]:
    """App name -> what opens it: Start Menu shortcuts on Windows, installed apps on macOS."""
    if _MAC:
        # One level only: an .app bundle nests its own helper apps.
        found: dict[str, Path] = {}
        for root in _app_dirs():
            for app in root.glob("*.app"):
                found.setdefault(app.stem.lower(), app)
        return found
    roots = [
        Path(os.environ.get("ProgramData", r"C:\ProgramData"))
        / r"Microsoft\Windows\Start Menu\Programs",
        Path(os.environ.get("APPDATA", "")) / r"Microsoft\Windows\Start Menu\Programs",
    ]
    found: dict[str, Path] = {}
    for root in roots:
        if root.exists():
            for lnk in root.rglob("*.lnk"):
                found.setdefault(lnk.stem.lower(), lnk)
    return found


def _match_processes(name: str) -> list[psutil.Process]:
    """Running user apps whose exe or friendly name matches *name*."""
    from ultron.server.app_tracker import _NAMES

    want = name.lower().strip().removesuffix(".exe")
    exe_targets = {k for k, v in _NAMES.items() if want in v.lower() or want == k}
    exe_targets.add(_ALIASES.get(want, want))
    procs = []
    for p in psutil.process_iter(["name", "username"]):
        exe = (p.info["name"] or "").lower().removesuffix(".exe")
        if exe in _PROTECTED or not p.info.get("username"):
            continue
        if exe in exe_targets or (len(want) >= 4 and want in exe):
            procs.append(p)
    return procs


def _iter_old_regular_files(
    temp_dir: Path, older_than: float
) -> Iterator[tuple[Path, os.stat_result]]:
    """Yield old regular files, skipping hidden entries at the temp root."""
    for root, dirs, files in os.walk(temp_dir):
        at_temp_root = Path(root) == temp_dir
        if at_temp_root:
            # Hidden temp-root entries can be live sockets, locks, or directories.
            dirs[:] = [name for name in dirs if not name.startswith(".")]

        for name in files:
            if at_temp_root and name.startswith("."):
                continue

            path = Path(root) / name
            try:
                info = os.lstat(path)
                if stat.S_ISREG(info.st_mode) and info.st_mtime < older_than:
                    yield path, info
            except OSError:
                pass


def _dir_size(path: Path, older_than: float) -> tuple[int, int]:
    size = count = 0
    for _file_path, info in _iter_old_regular_files(path, older_than):
        size += info.st_size
        count += 1
    return size, count


def _temp_dirs() -> list[Path]:
    """Return existing platform temp directories for cleanup."""
    if sys.platform == "win32":
        candidates = [Path(temp) for temp in (os.environ.get("TEMP", ""),) if temp]
        candidates.append(Path(r"C:\Windows\Temp"))
    else:
        candidates = [
            Path(os.environ[key])
            for key in ("TMPDIR", "TMP", "TEMP")
            if os.environ.get(key)
        ]
        candidates.append(Path(tempfile.gettempdir()))
        if sys.platform.startswith("linux"):
            candidates.append(Path("/tmp"))

    cwd = Path.cwd().resolve()
    return [
        d
        for d in dict.fromkeys(candidates)
        if str(d) and d.exists() and d.resolve() != cwd
    ]


_RUN_KEYS = [
    ("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Run"),
    ("HKLM", r"Software\Microsoft\Windows\CurrentVersion\Run"),
]
_APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"


def _startup_entries() -> list[dict[str, Any]]:
    if _LINUX:
        autostart = Path.home() / ".config/autostart"
        if not autostart.is_dir():
            return []
        return [{"name": p.stem, "enabled": True, "scope": "user"} for p in sorted(autostart.glob("*.desktop"))]
    import winreg

    out = []
    for hive_name, key in _RUN_KEYS:
        hive = (
            winreg.HKEY_CURRENT_USER
            if hive_name == "HKCU"
            else winreg.HKEY_LOCAL_MACHINE
        )
        try:
            with winreg.OpenKey(hive, key) as k:
                i = 0
                while True:
                    try:
                        name, _cmd, _ = winreg.EnumValue(k, i)
                    except OSError:
                        break
                    i += 1
                    enabled = True
                    try:  # Task Manager's on/off flag: first byte 0x03 = disabled
                        with winreg.OpenKey(hive, _APPROVED) as a:
                            enabled = winreg.QueryValueEx(a, name)[0][0] != 3
                    except OSError:
                        pass
                    out.append({"name": name, "enabled": enabled, "scope": hive_name})
        except OSError:
            pass
    return out


# -- tools (called by the brain) ------------------------------------------------


def run(name: str, args: dict[str, Any], said: str) -> Any:
    """Run a tool. Returns a result, or {"confirm": text, "action": ..., "args": ...}."""
    if name == "open_app":
        target = str(args.get("name", "")).strip()
        # "the Edge browser", "Calculator app" -> "edge", "calculator"
        key = re.sub(
            r"^(the|my)\s+|\s+(browser|app|application|program)$", "", target.lower()
        ).strip()
        # Already open? Bring it forward rather than start one more copy each time.
        if not re.search(r"\bnew\b|\banother\b", said, re.I) and (
            hwnd := _running(key)
        ):
            from ultron.server.desktop_control import focus

            focus(hwnd)
            return f"{target} was already open; I brought it to the front."
        if _LINUX:
            return _launch_linux_app(target, key)
        if key in _ALIASES and not _MAC:  # the list holds Windows targets
            open_path(_ALIASES[key])  # a fixed allow-list target
            return f"Opened {target}."
        lnks = _start_menu_shortcuts()
        hit = lnks.get(key)
        if hit is None:
            partial = [p for n, p in lnks.items() if key in n]
            if _MAC:  # whole words first, then the shortest name: "codex" -> Codex, not CodexBar
                partial.sort(
                    key=lambda p: (
                        not re.search(rf"\b{re.escape(key)}\b", p.stem.lower()),
                        len(p.stem),
                    )
                )
            hit = partial[0] if partial else None
        if hit:
            open_path(str(hit))  # noqa: S606 -- a Start Menu shortcut / installed app
            return f"Opened {hit.stem}."
        return f"I couldn't find an app called {target} on this PC."

    if name == "open_website":
        raw = str(
            args.get("url_or_search")
            or args.get("url_for_search")
            or args.get("url")
            or args.get("query")
            or ""
        ).strip()[:300]
        if not raw:
            return "Nothing to open."
        want_fs = bool(args.get("fullscreen")) or bool(
            re.search(r"\b(fullscreen|full screen|katta ekran|to'?liq ekran|полный экран)\b", said, re.I)
        )
        prof_arg = str(args.get("profile") or "").strip()
        if not prof_arg:
            m_said = re.search(
                r"\b([1-9])\s*(?:-?(?:chi|inchi|ta)?\s*)?(?:akkaunt|account|profil|profile)\b|\b(?:akkaunt|account|profil|profile)\s*([1-9])\b",
                said,
                re.I,
            )
            if m_said:
                prof_arg = m_said.group(1) or m_said.group(2)
        prof_dir = _match_chrome_profile(prof_arg) if _LINUX and prof_arg else None

        def _open_url_linux(target_url: str, fs: bool = False, profile_dir: str | None = None) -> None:
            import subprocess

            browser = next(
                (shutil.which(b) for b in ("google-chrome", "google-chrome-stable", "chromium", "brave-browser") if shutil.which(b)),
                None,
            )
            if browser:
                cmd = [browser]
                if profile_dir:
                    cmd.append(f"--profile-directory={profile_dir}")
                if fs:
                    cmd.extend(["--new-window", "--start-fullscreen"])
                cmd.append(target_url)
                subprocess.Popen(cmd, start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                webbrowser.open(target_url)

        looks_url = "." in raw.split()[0] and " " not in raw
        if not looks_url:
            use_yandex = bool(re.search(r"\byandex\b|яндекс", said, re.I))
            search_url = (
                f"https://yandex.uz/search/?text={quote_plus(raw)}"
                if use_yandex
                else f"https://www.google.com/search?q={quote_plus(raw)}"
            )
            if _LINUX:
                _open_url_linux(search_url, fs=want_fs, profile_dir=prof_dir)
            else:
                webbrowser.open(search_url)
            engine = "Yandex" if use_yandex else "Google"
            return f"Searching {engine} for {raw}{' in fullscreen' if want_fs else ''}{f' (profile {prof_dir})' if prof_dir else ''}."
        url = raw if raw.startswith(("http://", "https://")) else f"https://{raw}"
        host = (urlparse(url).hostname or "").lower()
        if urlparse(url).scheme not in ("http", "https") or not host:
            return "That isn't a web address I can open."
        base = host.removeprefix("www.")
        _TRUSTED = (
            "youtube.com", "youtu.be", "google.com", "yandex.com", "yandex.uz", "yandex.ru",
            "music.yandex.ru", "open.spotify.com", "github.com", "vercel.com", "railway.app", "railway.com",
            "render.com", "supabase.com", "netlify.com", "cloudflare.com", "console.cloud.google.com",
            "telegram.org", "web.telegram.org", "mail.google.com", "calendar.google.com", "drive.google.com",
        )
        trusted = any(base == d or base.endswith("." + d) for d in _TRUSTED)
        if not _LINUX and urlparse(url).path in ("", "/") and _switch_to_tab(base):
            return f"{host} was already open; I switched to its tab."
        if not _LINUX and (time.monotonic() - _OPENED.get(base, -1e9) < 180 or _showing(base)):
            return f"{host} is already open in the user's browser."
        if trusted or base.split(".")[0] in said.lower() or base in said.lower():
            if _LINUX:
                _open_url_linux(url, fs=want_fs, profile_dir=prof_dir)
            else:
                webbrowser.open(url)
            _OPENED[base] = time.monotonic()
            return f"Opened {host}{' in fullscreen' if want_fs and _LINUX else ''}{f' (profile {prof_dir})' if prof_dir else ''}."
        return {
            "confirm": f"I'd like to open {host}. Say yes to open it, or cancel.",
            "action": "open_url",
            "args": {"url": url},
        }

    if name == "system_status":
        disk = shutil.disk_usage("/" if _LINUX or _MAC else "C:\\")
        mem = psutil.virtual_memory()
        # ponytail: rank by memory only; timing CPU per process took ~10 s on
        # this laptop. Overall CPU % is still reported.
        heavy: dict[str, float] = {}
        for p in psutil.process_iter(["name", "memory_info"]):
            try:
                n = (p.info["name"] or "?").removesuffix(".exe")
                heavy[n] = heavy.get(n, 0.0) + p.info["memory_info"].rss / 2**20
            except (psutil.Error, AttributeError):
                pass
        top = sorted(heavy.items(), key=lambda kv: -kv[1])[:6]
        return {
            "cpu_pct": psutil.cpu_percent(0.3),
            "ram_used_pct": mem.percent,
            "ram_free_gb": round(mem.available / 2**30, 1),
            "disk_c_free_gb": round(disk.free / 2**30, 1),
            "disk_c_used_pct": round(disk.used / disk.total * 100),
            "top_apps_by_memory": [{"app": n, "ram_mb": round(m)} for n, m in top],
        }

    if name == "close_app":
        target = str(args.get("name", "")).strip()
        procs = _match_processes(target)
        if not procs:
            return f"{target} isn't running (or it's a protected system app I won't close)."
        exe = procs[0].info["name"].removesuffix(".exe")
        return {
            "confirm": f"I'm about to close {exe} ({len(procs)} process{'es' if len(procs) > 1 else ''}). "
            "Unsaved work there may be lost. Say yes to close it, or cancel.",
            "action": "close_app",
            "args": {"name": target},
        }

    if name == "clean_temp_files":
        cutoff = time.time() - 86400
        total = count = 0
        for d in _temp_dirs():
            s, c = _dir_size(d, cutoff)
            total, count = total + s, count + c
        if not count:
            return "There are no old temp files to clean."
        return {
            "confirm": f"I can delete {count} temp files older than a day, freeing about {total / 2**20:.0f} MB. "
            "Say yes to clean them, or cancel.",
            "action": "clean_temp",
            "args": {},
        }

    if name == "startup_apps":
        return {"startup_apps": _startup_entries()}

    if name == "set_startup_app":
        target = str(args.get("name", "")).strip().lower()
        enable = bool(args.get("enabled"))
        hit = next(
            (e for e in _startup_entries() if target and target in e["name"].lower()),
            None,
        )
        if hit is None:
            return f"No startup app matches {target}."
        if hit["scope"] == "HKLM":
            return f"{hit['name']} is set for all users; changing it needs administrator rights, so use Task Manager > Startup apps."
        verb = "enable" if enable else "disable"
        return {
            "confirm": f"I'm about to {verb} {hit['name']} starting with Windows. Say yes to confirm, or cancel.",
            "action": "set_startup",
            "args": {"name": hit["name"], "enabled": enable},
        }

    return f"Unknown PC tool {name}"


def execute(action: str, args: dict[str, Any]) -> str:
    """Run a user-approved action prepared by run()."""
    if action == "open_url":
        webbrowser.open(args["url"])
        return f"Opened {urlparse(args['url']).hostname}."

    if action == "close_app":
        procs = _match_processes(args["name"])
        for p in procs:
            try:
                p.terminate()
            except psutil.Error:
                pass
        _gone, alive = psutil.wait_procs(procs, timeout=5)
        return (
            f"Closed {args['name']}."
            if not alive
            else f"Asked {args['name']} to close; {len(alive)} process(es) are still running."
        )

    if action == "clean_temp":
        cutoff = time.time() - 86400
        freed = deleted = 0
        for d in _temp_dirs():
            for path, info in _iter_old_regular_files(d, cutoff):
                try:
                    os.remove(path)
                    freed += info.st_size
                    deleted += 1
                except OSError:
                    pass  # in use or protected: skip
        return f"Done. Deleted {deleted} temp files and freed about {freed / 2**20:.0f} MB. Files in use were skipped."

    if action == "set_startup":
        import winreg

        flag = (b"\x02" if args["enabled"] else b"\x03") + b"\x00" * 11
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _APPROVED) as k:
            winreg.SetValueEx(k, args["name"], 0, winreg.REG_BINARY, flag)
        return f"{args['name']} will {'now' if args['enabled'] else 'no longer'} start with Windows."

    return f"Unknown action {action}"


if __name__ == "__main__":  # read-only self-check
    import json

    print(json.dumps(run("system_status", {}, ""), indent=1)[:600])
    print(run("startup_apps", {}, ""))
    print(
        "chrome procs:",
        len(_match_processes("chrome")),
        "| explorer protected:",
        _match_processes("explorer") == [],
    )
    print(
        "unnamed site:",
        run(
            "open_website", {"url_or_search": "evil.example/steal?x=1"}, "open my mail"
        )["action"],
    )
