"""What `Start Ultron.cmd` runs: start the Ultron desktop app from a console window,
and say plainly what is wrong when something is.

1. First start (no cloud-keys.env yet), or --setup: the setup questions (skippable).
2. Checks: which AI is set up, Ollama and the offline model, the window's packages.
   They only warn: Ultron can still start without each of them.
3. A copy already running: open its window; a stuck one: offer to stop it.
4. Start the desktop app (tray icon, orb, window) hidden, and follow desktop.log
   until Ultron is up, reports an error, or takes too long.

Exit code 0: Ultron is running. 1: it isn't (the console stays open to read why).
"""

from __future__ import annotations

import argparse
import ctypes
import ntpath
import os
import re
import select
import shutil
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import httpx

from ultron import first_run
from ultron.core.paths import get_config_dir

ROOT = Path(__file__).resolve().parents[2]
START_TIMEOUT_S = 240  # first start loads the server, the HUD and the voice models
EARS_GRACE_S = 45  # after the server is up, how long to wait for the microphone

# desktop.log lines worth showing while starting, as plain progress.
_PROGRESS = {
    "Starting OmniRoute": "Starting OmniRoute (model router)...",
    "Starting Ultron server": "Starting the Ultron server...",
    "Starting Ultron HUD": "Starting the Ultron window...",
    "Ears ready": "Microphone ready.",
}
_LINE = re.compile(r"^\S+ \S+ (?P<level>[A-Z]+) (?P<name>[\w.]+): (?P<msg>.*)$")
_PORTS = re.compile(r"Ultron uses API (\d+), HUD (\d+)")
_FAILED = ("Ultron isn't running", "keeps crashing", "Ultron desktop crashed")


# The shortcut Windows users look for, and the console script it starts. The console is
# deliberate: on a first start it is what shows the setup questions and, if Ultron can't
# start, the reason — a shortcut that opens nothing and says nothing is worse than none.
SHORTCUT_NAME = "Ultron"
TARGET_NAME = "Start Ultron.cmd"

# Windows' .lnk format is undocumented and pywin32 is not one of this app's extras, so
# the shortcut is written by asking Windows to write it: CLSID_ShellLink's IShellLinkW
# plus IPersistFile, the interfaces Explorer itself uses, called through ctypes (always
# there) so no extra has to be installed. Paths and names are handed over as UTF-16, so
# a profile called José or नितीश or Łukasz keeps its name: VBScript's cscript read the
# script as ANSI and could not.
SHORTCUT_DESCRIPTION = (
    "Start Ultron: the tray icon, the floating orb and the Ultron window"
)
_CLSID_SHELL_LINK = "00021401-0000-0000-C000-000000000046"
_IID_SHELL_LINK_W = "000214F9-0000-0000-C000-000000000046"
_IID_PERSIST_FILE = "0000010B-0000-0000-C000-000000000046"

# A COM call is the stdcall convention on Windows and a plain cdecl pointer elsewhere,
# where these shortcuts are never written but this module still imports.
_WINFUNCTYPE = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)
_COINIT_APARTMENTTHREADED = 0x2
_CLSCTX_INPROC_SERVER = 0x1

# Vtable slots, counted from IUnknown's three (QueryInterface, AddRef, Release).
_QI = 0
_RELEASE = 2
# IShellLinkW, after IUnknown: GetPath, GetIDList, SetIDList, GetDescription,
# SetDescription, GetWorkingDirectory, SetWorkingDirectory, ... , SetPath.
_SL_SET_DESCRIPTION = 7
_SL_SET_WORKING_DIRECTORY = 9
_SL_SET_PATH = 20
# IPersistFile, after IUnknown and GetClassID: IsDirty, Load, Save.
_IPF_SAVE = 6

# The two folders a user finds Ultron in, by the names both SHGetKnownFolderPath and the
# registry's "User Shell Folders" know them by, and their GUIDs (FOLDERID_Programs,
# FOLDERID_Desktop).
_FOLDER_IDS = {
    "Programs": "A77F5D77-2E2B-44C3-A6A2-ABA601054A51",
    "Desktop": "B4BFCC3A-DB2C-424C-B029-7FE99A87C641",
}
_SHELL_FOLDERS_KEY = (
    r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
)


class _GUID(ctypes.Structure):
    """A COM GUID, in the shape Windows reads it from memory."""

    _fields_ = [
        ("Data1", ctypes.c_uint32),
        ("Data2", ctypes.c_uint16),
        ("Data3", ctypes.c_uint16),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def parse(cls, text: str) -> _GUID:
        one, two, three, four, five = text.strip("{}").split("-")
        tail = bytes.fromhex(four + five)
        return cls(
            int(one, 16), int(two, 16), int(three, 16), (ctypes.c_ubyte * 8)(*tail)
        )


@dataclass
class Check:
    ok: bool
    text: str
    fix: str = ""


def say(text: str = "") -> None:
    print(text, flush=True)


# -- checks -------------------------------------------------------------------------


def check_ai(keys: dict[str, str]) -> list[Check]:
    """Is there an AI to answer with?"""
    provider = keys.get("ULTRON_PROVIDER", "").strip().lower()
    table = first_run.providers()
    setup = f"run: {first_run.SETUP_HINT}"
    if provider:
        if provider not in table:
            return [Check(False, f"Unknown ULTRON_PROVIDER '{provider}'", setup)]
        _, key_name, _ = table[provider]
        found = [Check(True, f"AI: {provider}")]
        if not keys.get(key_name):
            found.append(
                Check(False, f"{key_name} is empty: cloud answers will fail", setup)
            )
        if provider == "custom" and not keys.get("ULTRON_API_BASE"):
            found.append(Check(False, "ULTRON_API_BASE is empty for 'custom'", setup))
        return found
    if first_run.omniroute_installed():
        return [Check(True, "AI: OmniRoute (model router)")]
    return [
        Check(
            False,
            "No cloud AI set up, and OmniRoute isn't installed: local model only",
            setup,
        )
    ]


def check_local(keys: dict[str, str]) -> list[Check]:
    """The Ollama Ultron will use (the keys file's OLLAMA_HOST wins, as in the app)
    and its two models: the one that answers, and the one that reads the screen."""
    setup = f"run: {first_run.SETUP_HINT}"
    found = []
    saved = keys.get("OLLAMA_HOST", "")
    url = first_run.ollama_url(saved or None)
    models = first_run.ollama_models(url)
    if models is None:
        found.append(
            Check(
                False,
                f"No Ollama at {url}: no local answers, no screen reading",
                "start Ollama (https://ollama.com/download), or set its address: "
                + setup,
            )
        )
        return found
    found.append(Check(True, f"Ollama at {url}"))
    chat = keys.get("OMNIROUTE_LOCAL_FALLBACK") or first_run.DEFAULT_LOCAL_MODEL
    vision = keys.get("ULTRON_VISION_MODEL") or first_run.DEFAULT_LOCAL_MODEL
    for what, model in (("Local model", chat), ("Screen-reading model", vision)):
        if what != "Local model" and model == chat:
            continue  # one model does both: checked once
        if first_run.has_model(models, model):
            found.append(Check(True, f"{what}: {model}"))
        else:
            found.append(
                Check(
                    False,
                    f"{what} {model} isn't in this Ollama",
                    f"{setup} to pick or download one, or: ollama pull {model}",
                )
            )
    return found


def check_install() -> list[Check]:
    found = []
    if not (ROOT / "frontend" / "node_modules").is_dir():
        found.append(
            Check(
                False,
                "The Ultron window's packages aren't installed",
                "cd frontend && npm install",
            )
        )
    if not shutil.which("node"):
        found.append(
            Check(
                False,
                "Node.js isn't on PATH: the Ultron window can't open",
                "install Node.js 22+ from https://nodejs.org, then open a new window",
            )
        )
    return found


def report(checks: list[Check]) -> None:
    for c in checks:
        say(f"  [{'OK' if c.ok else '!'}] {c.text}")
        if c.fix:
            say(f"       Fix: {c.fix}")


# -- a copy already running ---------------------------------------------------------


def desktop_processes() -> list:
    """Running Ultron desktop apps (the watchdog and its child), not this launcher."""
    import psutil

    found = []
    # No attributes: process_iter() reads them while it yields, so a process
    # Windows will not describe (OSError [WinError 299]) raised from the ``for``
    # line, outside any except. Asking for the command line here keeps the read
    # inside the try.
    for p in psutil.process_iter():
        try:
            cmd = " ".join(p.cmdline() or [])
            pid = p.pid
        except (psutil.Error, OSError):
            continue
        if "ultron.ultron_desktop" in cmd and pid != os.getpid():
            found.append(p)
    return found


def listening_ports(ports: list[int], wait_s: float = 0.25) -> list[int]:
    """Which of these local ports something listens on. All are tried at once, and
    within wait_s: on Windows a closed port is refused only after about 2 seconds, so
    one by one 10 closed ports took over 20 seconds."""
    pending: dict[socket.socket, int] = {}
    found: list[int] = []
    try:
        for port in ports:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.setblocking(False)
            pending[sock] = port
            sock.connect_ex(("127.0.0.1", port))
        deadline = time.monotonic() + wait_s
        while pending and (left_s := deadline - time.monotonic()) > 0:
            _, writable, failed = select.select(
                [], list(pending), list(pending), left_s
            )
            for sock in set(writable) | set(failed):
                if sock.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR) == 0:
                    found.append(pending[sock])
                del pending[sock]
                sock.close()
    finally:
        for sock in pending:
            sock.close()
    return sorted(found)


def server_up(port: int = 8000) -> bool:
    # The app moves to the next port when one is taken; only listening ones are asked.
    for p in listening_ports(list(range(port, port + 10))):
        try:
            r = httpx.get(f"http://127.0.0.1:{p}/v1/speech/health", timeout=2)
            if "available" in r.json():
                return True
        except (httpx.HTTPError, ValueError, TypeError):
            continue
    return False


def wait_for_start(procs: list) -> bool:
    """A copy that is still starting: wait until its server answers (True), until it
    exits, or until it has had START_TIMEOUT_S since it started (False). A second
    double-click must never stop a start that is going well."""
    import psutil

    try:
        started = min(p.create_time() for p in procs)
    except (psutil.Error, ValueError):
        return False
    if time.time() - started < START_TIMEOUT_S:
        say("An Ultron copy is still starting: waiting for it...")
    while time.time() - started < START_TIMEOUT_S:
        if server_up():
            return True
        if not any(p.is_running() for p in procs):
            return False
        time.sleep(1)
    return server_up()


def stop(procs: list) -> None:
    import psutil

    for p in procs:
        try:
            for c in p.children(recursive=True):
                c.terminate()
            p.terminate()
        except psutil.Error:
            pass
    psutil.wait_procs(procs, timeout=10)


# -- start and follow ---------------------------------------------------------------


def start_app() -> subprocess.Popen:
    exe = Path(sys.executable).with_name("pythonw.exe")
    if not exe.exists():
        exe = Path(sys.executable)
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
        subprocess, "CREATE_NEW_PROCESS_GROUP", 0
    )
    return subprocess.Popen(
        [str(exe), "-m", "ultron.ultron_desktop", "--open"],
        cwd=ROOT,
        creationflags=flags,
        close_fds=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def new_lines(log: Path, offset: int) -> tuple[list[str], int]:
    try:
        with log.open("rb") as f:
            f.seek(offset)
            data = f.read()
    except OSError:
        return [], offset
    end = data.rfind(b"\n") + 1  # only whole lines; the rest is read next time
    text = data[:end].decode("utf-8", "replace")
    return text.splitlines(), offset + end


def follow(proc: subprocess.Popen, log: Path, offset: int) -> bool:
    """Show the app's progress until it is up (True) or has failed (False)."""
    port, up_at, start, ears = 8000, 0.0, time.time(), False
    while True:
        lines, offset = new_lines(log, offset)
        for line in lines:
            m = _LINE.match(line)
            if not m:
                continue
            level, msg = m["level"], m["msg"]
            if ports := _PORTS.search(msg):
                port = int(ports[1])
                say(f"  Ports taken by another app: using {port} and {ports[2]}")
            elif msg in _PROGRESS:
                say(f"  {_PROGRESS[msg]}")
            elif level in ("WARNING", "ERROR", "CRITICAL"):
                say(f"  [{'!' if level == 'WARNING' else 'X'}] {msg}")
            ears = ears or msg == "Ears ready"
            if level in ("ERROR", "CRITICAL") and msg.startswith(_FAILED):
                return False
        if proc.poll() is not None:
            say(f"  [X] Ultron stopped (exit code {proc.returncode}).")
            return False
        now = time.time()
        if not up_at and server_up(port):
            up_at = now
            say("  The Ultron server is up.")
        if up_at and ears:
            return True
        if up_at and now - up_at > EARS_GRACE_S:
            say("  [!] The microphone is still loading; Ultron is running anyway.")
            return True
        if now - start > START_TIMEOUT_S:
            say(f"  [X] Ultron didn't come up within {START_TIMEOUT_S // 60} minutes.")
            return False
        time.sleep(0.5)


def show_log_tail(log: Path, offset: int) -> None:
    lines, _ = new_lines(log, offset)
    if lines:
        say("")
        say(f"Last lines of {log}:")
        for line in lines[-15:]:
            say(f"  {line}")


# -- shortcuts ------------------------------------------------------------------------


def shortcut_dirs() -> list[Path]:
    """Where a user goes looking for Ultron: Start Menu first, then the Desktop.

    Both come from Windows, so a Desktop that OneDrive backs up (or that a policy moved)
    is the one written to. A folder Windows can't name, or that isn't there, is left
    out: a "Desktop" Ultron invented is one the user never sees, and the caller prints
    the paths it really used.
    """
    found = (_shell_folder("Programs"), _shell_folder("Desktop"))
    return [folder for folder in found if folder and folder.is_dir()]


def _shell_folder(name: str) -> Path | None:
    """Ask Windows where one of its folders really is; None when it can't say.

    The API is the answer Explorer itself uses. The registry value is the same answer
    stored as text for a Windows that won't give it up (it needs a loaded profile).
    """
    return _known_folder(name) or _shell_folders_value(name)


def _known_folder(name: str) -> Path | None:
    """SHGetKnownFolderPath(FOLDERID_<name>): the path as Windows resolves it now.

    None on a Windows too old to have the call, so the registry answer is used instead.
    """
    folder_id = _FOLDER_IDS.get(name)
    if not folder_id or sys.platform != "win32":
        return None
    try:
        shell32 = ctypes.WinDLL("shell32", use_last_error=True)
        shell32.SHGetKnownFolderPath.argtypes = [
            ctypes.POINTER(_GUID),
            ctypes.c_uint32,
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_wchar_p),
        ]
        shell32.SHGetKnownFolderPath.restype = ctypes.c_long
        known = _GUID.parse(folder_id)
        path = ctypes.c_wchar_p()
        hr = shell32.SHGetKnownFolderPath(
            ctypes.byref(known), 0, None, ctypes.byref(path)
        )
    except (AttributeError, OSError):
        return None
    text = path.value
    if text:
        _co_task_mem_free(path)
    if _failed(hr) or not text:
        return None
    return Path(text)


def _shell_folders_value(name: str) -> Path | None:
    """The `User Shell Folders` value for `name`, with its %VAR%s expanded.

    It holds e.g. %USERPROFILE%\\OneDrive\\Desktop, so the expansion is the part that
    matters: the literal text names a folder that only exists on an unbacked-up profile.
    """
    if sys.platform != "win32":
        return None
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _SHELL_FOLDERS_KEY) as key:
            value, _ = winreg.QueryValueEx(key, name)
    except OSError:
        return None
    text = ntpath.expandvars(str(value))
    return Path(text) if text else None


def _co_task_mem_free(text: ctypes.c_wchar_p) -> None:
    """SHGetKnownFolderPath answers on the COM heap: that memory has to go back."""
    ole32 = ctypes.WinDLL("ole32", use_last_error=True)
    ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    ole32.CoTaskMemFree.restype = None
    ole32.CoTaskMemFree(ctypes.cast(text, ctypes.c_void_p))


def _failed(hr: int) -> bool:
    """A COM HRESULT's sign bit: FAILED() from the Windows headers."""
    return bool(int(hr) & 0x80000000)


def _refused(hr: int, what: str) -> OSError:
    return OSError(f"{what} failed: Windows said 0x{int(hr) & 0xFFFFFFFF:08X}")


def _method(ptr: ctypes.c_void_p, index: int, *argtypes: object):
    """The callable at slot `index` of the COM interface `ptr`'s vtable."""
    table = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    if not table:
        raise OSError("Windows returned no COM interface")
    return _WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *argtypes)(table[index])


def _call(
    ptr: ctypes.c_void_p, index: int, what: str, *args: tuple[object, object]
) -> None:
    """Call a vtable slot with (ctype, value) pairs, reporting what Windows refuses."""
    call = _method(ptr, index, *[kind for kind, _ in args])
    hr = call(ptr, *[value for _, value in args])
    if _failed(hr):
        raise _refused(hr, what)


def _release(ptr: ctypes.c_void_p) -> None:
    """One Release per interface that was handed over: the count is Windows' own."""
    if ptr:
        _method(ptr, _RELEASE)(ptr)


def _ole32():
    """ole32 with this module's calls typed, so a 64-bit interface pointer fits."""
    if sys.platform != "win32":
        raise OSError("shortcuts need Windows")
    dll = ctypes.WinDLL("ole32", use_last_error=True)
    dll.CoInitializeEx.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    dll.CoInitializeEx.restype = ctypes.c_long
    dll.CoUninitialize.argtypes = []
    dll.CoUninitialize.restype = None
    dll.CoCreateInstance.argtypes = [
        ctypes.POINTER(_GUID),
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.POINTER(_GUID),
        ctypes.POINTER(ctypes.c_void_p),
    ]
    dll.CoCreateInstance.restype = ctypes.c_long
    return dll


@contextmanager
def _apartment():
    """A COM apartment for the write: Windows needs one before CoCreateInstance."""
    ole32 = _ole32()
    hr = ole32.CoInitializeEx(None, _COINIT_APARTMENTTHREADED)
    try:
        yield ole32
    finally:
        if not _failed(hr):
            ole32.CoUninitialize()


def _create_shell_link(ole32) -> ctypes.c_void_p:
    """CLSID_ShellLink's IShellLinkW: the object Explorer writes shortcuts with."""
    link = ctypes.c_void_p()
    clsid = _GUID.parse(_CLSID_SHELL_LINK)
    iid = _GUID.parse(_IID_SHELL_LINK_W)
    hr = ole32.CoCreateInstance(
        ctypes.byref(clsid),
        None,
        _CLSCTX_INPROC_SERVER,
        ctypes.byref(iid),
        ctypes.byref(link),
    )
    if _failed(hr):
        raise _refused(hr, "CoCreateInstance(ShellLink)")
    return link


def _query(ptr: ctypes.c_void_p, iid: str) -> ctypes.c_void_p:
    """Ask a COM object for another one of its interfaces."""
    out = ctypes.c_void_p()
    wanted = _GUID.parse(iid)
    _call(
        ptr,
        _QI,
        "QueryInterface",
        (ctypes.POINTER(_GUID), ctypes.byref(wanted)),
        (ctypes.POINTER(ctypes.c_void_p), ctypes.byref(out)),
    )
    return out


def _com_save_link(lnk: Path, target: Path, workdir: Path) -> None:
    """Write `lnk` through IShellLinkW + IPersistFile, the way Explorer does.

    Every string goes over as UTF-16, which is why a profile called José, नितीश or
    Łukasz lands in the shortcut exactly as Windows spells it: the VBScript this
    replaces went through cscript's ANSI reading of its own file and lost those names.
    """
    with _apartment() as ole32:
        link = _create_shell_link(ole32)
        try:
            _call(
                link,
                _SL_SET_PATH,
                "IShellLinkW::SetPath",
                (ctypes.c_wchar_p, str(target)),
            )
            _call(
                link,
                _SL_SET_WORKING_DIRECTORY,
                "IShellLinkW::SetWorkingDirectory",
                (ctypes.c_wchar_p, str(workdir)),
            )
            _call(
                link,
                _SL_SET_DESCRIPTION,
                "IShellLinkW::SetDescription",
                (ctypes.c_wchar_p, SHORTCUT_DESCRIPTION),
            )
            persist = _query(link, _IID_PERSIST_FILE)
            try:
                _call(
                    persist,
                    _IPF_SAVE,
                    "IPersistFile::Save",
                    (ctypes.c_wchar_p, str(lnk)),
                    (ctypes.c_int, 1),  # fRemember
                )
            finally:
                _release(persist)
        finally:
            _release(link)


def write_shortcut(lnk: Path) -> Path:
    """Write one .lnk that starts ROOT's console script, and return it.

    Raises OSError with what Windows said, because the caller has a console to print it
    on and "couldn't create the shortcut" alone would send the user looking in the wrong
    place. The folder has to be there already: this never makes one, because a Desktop
    the user doesn't have is a shortcut the user never finds.
    """
    target = ROOT / TARGET_NAME
    if not target.exists():
        raise OSError(f"{target} is missing: Ultron isn't installed in {ROOT}")
    if not lnk.parent.is_dir():
        raise OSError(f"{lnk.parent} isn't a folder: nowhere to put the shortcut")
    _com_save_link(lnk, target, ROOT)
    if not lnk.exists():
        raise OSError(f"Windows said it wrote {lnk}, but it isn't there")
    return lnk


def install_shortcuts() -> list[Path]:
    """Put Ultron on the Desktop and in the Start Menu, replacing earlier shortcuts.

    Both carry the same name, so a user who moves or deletes one is not surprised by a
    second Ultron entry appearing somewhere else later; writing again is harmless.
    """
    return [write_shortcut(d / f"{SHORTCUT_NAME}.lnk") for d in shortcut_dirs()]


# -- main ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="Start Ultron.cmd")
    ap.add_argument(
        "--setup", action="store_true", help="ask the setup questions again"
    )
    ap.add_argument("--no-start", action="store_true", help="setup and checks only")
    ap.add_argument(
        "--shortcut",
        action="store_true",
        help="add Ultron to the Desktop and the Start Menu, then exit",
    )
    args = ap.parse_args(argv)

    say("Ultron")
    say("------")
    if args.shortcut:
        return create_shortcuts()
    interactive = sys.stdin is not None and sys.stdin.isatty()
    try:
        first_run.ensure(force=args.setup, interactive=interactive, say=say)
    except OSError as e:
        say(f"[X] Couldn't write the settings file: {e}")
        return 1

    keys = first_run.read_keys()
    say("")
    say("Checking...")
    report(check_ai(keys) + check_local(keys) + check_install())
    if args.no_start:
        return 0

    say("")
    running = desktop_processes()
    if running and (server_up() or wait_for_start(running)):
        say("Ultron is already running: opening its window.")
        start_app()  # a second copy only brings the window to the front
        return 0
    running = desktop_processes()  # one that was starting may have exited meanwhile
    if running:
        say("[!] An Ultron copy is running but isn't working (no server).")
        say("    It has to stop before Ultron can start again.")
        if not interactive or not first_run._yes(input, "Stop it now?", False):
            say(
                "    Quit it from the tray icon (right-click > Quit), then start again."
            )
            return 1
        stop(running)
        if desktop_processes():
            say(
                "[X] It didn't stop. End pythonw.exe in Task Manager, then start again."
            )
            return 1
        say("  Stopped.")

    log = get_config_dir() / "desktop.log"
    offset = log.stat().st_size if log.exists() else 0
    say("Starting Ultron (the first start can take a minute)...")
    try:
        proc = start_app()
    except OSError as e:
        say(f"[X] Couldn't start Ultron: {e}")
        return 1
    if not follow(proc, log, offset):
        show_log_tail(log, offset)
        say("")
        say("Ultron didn't start. The lines above say why; desktop.log and")
        say(f"desktop-services.log in {get_config_dir()} have the details.")
        return 1
    say("")
    say('[OK] Ultron is running. Say "Ultron", or click the orb.')
    say("     The tray icon (near the clock) has Quit and other options.")
    return 0


def create_shortcuts() -> int:
    """The --shortcut action: say where each shortcut went, or why none did."""
    try:
        made = install_shortcuts()
    except OSError as e:
        say(f"[X] Couldn't create the shortcuts: {e}")
        return 1
    if not made:
        say("[!] Windows named no Start Menu or Desktop folder to put a shortcut in.")
        return 1
    for link in made:
        say(f"  [OK] {link}")
    say("")
    say(
        f'Double-click {SHORTCUT_NAME} to start it, or say "Ultron" once it is running.'
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
