"""The desktop app starts even when a service can't: it says why instead of hanging."""

from __future__ import annotations

import logging

import pytest

from tests.clock_fakes import own_clock

ultron_desktop = pytest.importorskip("ultron.ultron_desktop")


class FakeProc:
    def __init__(self, cmd, exit_code=None):
        self.cmd, self.pid, self.returncode = cmd, 1, exit_code

    def poll(self):
        return self.returncode


@pytest.fixture
def services(monkeypatch, tmp_path):
    """Fake ports and processes: a started server's port opens unless told not to."""
    state = {"spawned": [], "server_exit": None, "server_opens": True, "omni_up": False}

    def popen(cmd, **kw):
        if state.get("fail") and state["fail"] in " ".join(cmd):
            raise FileNotFoundError(2, "The system cannot find the file specified")
        is_server = "serve" in cmd
        proc = FakeProc(cmd, state["server_exit"] if is_server else None)
        state["spawned"].append(cmd)
        return proc

    def port_open(port):
        if port == 20128:  # OmniRoute: up once launched, or already running
            return state["omni_up"] or any("--no-open" in c for c in state["spawned"])
        server_started = any("serve" in c for c in state["spawned"])
        return port == 8000 and server_started and state["server_opens"]

    monkeypatch.setattr(ultron_desktop, "HOME_DIR", tmp_path)
    monkeypatch.setattr(ultron_desktop.subprocess, "Popen", popen)
    monkeypatch.setattr(ultron_desktop, "_port_open", port_open)
    monkeypatch.setattr(ultron_desktop, "_is_hud", lambda port: False)
    monkeypatch.setattr(ultron_desktop, "_pick_port", lambda first, ours, env: first)
    own_clock(monkeypatch, ultron_desktop, sleep=lambda s: None)
    monkeypatch.setattr(ultron_desktop, "_uses_local_omniroute", lambda: True)
    monkeypatch.setattr(ultron_desktop, "_CHILDREN", [])
    return state


def _spawned(state, word):
    return [c for c in state["spawned"] if any(word in part for part in c)]


def test_missing_omniroute_is_a_warning_not_a_crash(services, monkeypatch, caplog):
    monkeypatch.setattr(ultron_desktop, "_omniroute_cmd", lambda: None)
    with caplog.at_level(logging.WARNING, logger="ultron.desktop"):
        problems = ultron_desktop.ensure_services()
    assert problems == ["No cloud brain set up: answering from the local model"]
    assert "OmniRoute isn't installed" in caplog.text
    assert not _spawned(services, "omniroute")
    assert _spawned(services, "serve") and _spawned(services, "gui")


def test_installed_omniroute_is_started(services, monkeypatch):
    monkeypatch.setattr(ultron_desktop, "_omniroute_cmd", lambda: "omniroute.cmd")
    assert ultron_desktop.ensure_services() == []
    assert services["spawned"][0] == ["omniroute.cmd", "--no-open"]


def test_running_omniroute_is_not_started_again(services, monkeypatch):
    monkeypatch.setattr(ultron_desktop, "_omniroute_cmd", lambda: "omniroute.cmd")
    services["omni_up"] = True
    assert ultron_desktop.ensure_services() == []
    assert not _spawned(services, "omniroute")


def test_omniroute_that_wont_launch_is_skipped(services, monkeypatch):
    monkeypatch.setattr(ultron_desktop, "_omniroute_cmd", lambda: "omniroute.cmd")
    services["fail"] = "omniroute"
    problems = ultron_desktop.ensure_services()
    assert problems == ["OmniRoute didn't start: answering from the local model"]
    assert _spawned(services, "serve")  # the rest still starts


def test_server_that_wont_launch_is_reported(services, monkeypatch, caplog):
    monkeypatch.setattr(ultron_desktop, "_uses_local_omniroute", lambda: False)
    services["fail"] = "ultron.cli"
    with caplog.at_level(logging.ERROR, logger="ultron.desktop"):
        problems = ultron_desktop.ensure_services()
    assert problems == ["The Ultron server didn't start"]
    assert "Could not start the Ultron server" in caplog.text


def test_server_that_exits_is_reported_at_once(services, monkeypatch):
    monkeypatch.setattr(ultron_desktop, "_uses_local_omniroute", lambda: False)
    services.update(server_exit=1, server_opens=False)
    problems = ultron_desktop.ensure_services()
    assert problems == ["The Ultron server stopped while starting"]


def test_every_state_has_a_colour_tip_and_orb_look():
    app = ultron_desktop.UltronApp
    assert set(app.COLORS) == set(app.TIPS) == set(ultron_desktop.Widget.ALPHA)


def test_omniroute_cmd_is_npms_launcher_or_on_path(tmp_path, monkeypatch):
    (tmp_path / "npm").mkdir()
    launcher_path = tmp_path / "npm" / "omniroute.cmd"
    launcher_path.write_text("")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert ultron_desktop._omniroute_cmd() == str(launcher_path)
    monkeypatch.delenv("APPDATA")
    monkeypatch.setattr(ultron_desktop.shutil, "which", lambda name: None)
    assert ultron_desktop._omniroute_cmd() is None


def test_window_that_wont_launch_is_reported(services, monkeypatch):
    monkeypatch.setattr(ultron_desktop, "_uses_local_omniroute", lambda: False)
    services["fail"] = " gui"
    assert ultron_desktop.ensure_services() == ["The Ultron window (HUD) didn't start"]


def test_server_that_never_opens_its_port_is_reported(services, monkeypatch):
    monkeypatch.setattr(ultron_desktop, "_uses_local_omniroute", lambda: False)
    services["server_opens"] = False
    problems = ultron_desktop.ensure_services()
    assert problems == ["The Ultron server didn't come up within 3 minutes"]


def test_omniroute_that_never_opens_its_port_is_reported(services, monkeypatch):
    monkeypatch.setattr(ultron_desktop, "_omniroute_cmd", lambda: "omniroute.cmd")
    real_port_open = ultron_desktop._port_open
    monkeypatch.setattr(
        ultron_desktop,
        "_port_open",
        lambda port: port != 20128 and real_port_open(port),
    )
    problems = ultron_desktop.ensure_services()
    assert problems == ["OmniRoute didn't come up within 3 minutes"]


class FakeApp:
    """What UltronApp._boot uses: its state, notifications, ears and mouth."""

    def __init__(self):
        self.states, self.notes, self.spoken = [], [], []
        self.ears = type("Ears", (), {"run": lambda self: None})()
        self.mouth = type(
            "Mouth", (), {"say": lambda _, text: self.spoken.append(text)}
        )()

    def set_state(self, state):
        self.states.append(state)

    def notify(self, text):
        self.notes.append(text)

    def _events(self):
        pass


@pytest.fixture
def boot(monkeypatch):
    """UltronApp._boot on a FakeApp, with services and threads faked."""
    state = {"problems": [], "server_up": True, "started_threads": []}

    def ensure_services():
        if isinstance(state["problems"], Exception):
            raise state["problems"]
        return state["problems"]

    class FakeThread:
        def __init__(self, target, daemon, name):
            self.name = name

        def start(self):
            state["started_threads"].append(self.name)

    monkeypatch.setattr(ultron_desktop, "API", "http://127.0.0.1:8000")
    monkeypatch.setattr(ultron_desktop, "ensure_services", ensure_services)
    monkeypatch.setattr(ultron_desktop, "_port_open", lambda port: state["server_up"])
    monkeypatch.setattr(ultron_desktop.threading, "Thread", FakeThread)
    app = FakeApp()
    state["run"] = lambda: ultron_desktop.UltronApp._boot(app)
    state["app"] = app
    return state


def test_boot_goes_online_when_the_server_is_up(boot):
    boot["run"]()
    app = boot["app"]
    assert app.states == ["starting", "idle"] and app.notes == []
    assert boot["started_threads"] == ["ultron-events", "ultron-ears"]
    assert app.spoken == ["Ultron online."]


def test_boot_goes_online_and_says_what_is_missing(boot):
    boot["problems"] = ["No cloud brain set up: answering from the local model"]
    boot["run"]()
    assert boot["app"].states[-1] == "idle"
    assert boot["app"].notes == [
        "No cloud brain set up: answering from the local model."
    ]


def test_boot_without_a_server_stays_in_the_tray_and_says_why(boot, caplog):
    boot.update(problems=["The Ultron server didn't start"], server_up=False)
    with caplog.at_level(logging.ERROR, logger="ultron.desktop"):
        boot["run"]()
    app = boot["app"]
    assert app.states == ["starting", "failed"]
    assert app.notes == ["The Ultron server didn't start. Details are in desktop.log."]
    assert boot["started_threads"] == [] and app.spoken == []  # not listening
    assert "Ultron isn't running: The Ultron server didn't start" in caplog.text


def test_boot_survives_an_error_while_starting_services(boot):
    boot.update(problems=RuntimeError("boom"), server_up=False)
    boot["run"]()
    assert boot["app"].states[-1] == "failed"
    assert boot["app"].notes == [
        "Ultron couldn't start its services. Details are in desktop.log."
    ]


def test_boot_without_a_server_or_a_reason(boot):
    boot["server_up"] = False
    boot["run"]()
    assert boot["app"].notes == [
        "The Ultron server isn't running. Details are in desktop.log."
    ]


def test_a_failed_notification_is_only_logged():
    class BrokenIcon:
        def notify(self, text, title):
            raise OSError("no notification area")

    app = type("App", (), {"icon": BrokenIcon()})()
    ultron_desktop.UltronApp.notify(app, "hello")  # no error


def test_the_failed_orb_uses_the_error_look():
    pytest.importorskip("PIL")
    frames = ultron_desktop.orb_frames("failed", 16)
    assert frames and frames[0].size == (16, 16)
