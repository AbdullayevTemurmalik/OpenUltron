"""ultron doctor: the cloud brain and the microphone, without printing a key."""

import sys
import types

import httpx

from ultron.cli import doctor_cmd as d
from ultron.server import ultron_brain as b


def test_a_provider_with_and_without_its_key(monkeypatch):
    monkeypatch.setenv("ULTRON_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "made-up-key")
    got = d._check_cloud_brain()
    assert got.status == "ok" and "made-up-key" not in got.message
    monkeypatch.delenv("GEMINI_API_KEY")
    monkeypatch.setattr("ultron.server.cloud_router._load_keys", lambda: {})
    got = d._check_cloud_brain()
    assert got.status == "warn" and got.message == "gemini: GEMINI_API_KEY is not set"


def test_a_provider_saved_only_in_the_key_file(monkeypatch):
    for name in ("ULTRON_PROVIDER", "ULTRON_BRAIN_MODEL", "NVIDIA_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    saved = {"ULTRON_PROVIDER": "nvidia", "NVIDIA_API_KEY": "made-up-key"}
    monkeypatch.setattr("ultron.server.cloud_router._load_keys", lambda: saved)
    got = d._check_cloud_brain()
    assert got.status == "ok" and got.message.startswith("nvidia (")
    assert "made-up-key" not in got.message
    saved["ULTRON_BRAIN_MODEL"] = "some/model"
    assert d._check_cloud_brain().message == "nvidia (some/model), key set"
    monkeypatch.setenv("NVIDIA_API_KEY", "")  # an empty one hides nothing
    assert d._check_cloud_brain().status == "ok"
    monkeypatch.delenv("NVIDIA_API_KEY")
    del saved["NVIDIA_API_KEY"]
    assert d._check_cloud_brain().message == "nvidia: NVIDIA_API_KEY is not set"


def test_omniroute_up_and_down(monkeypatch):
    monkeypatch.delenv("ULTRON_PROVIDER", raising=False)
    monkeypatch.delenv("OMNIROUTE_URL", raising=False)
    monkeypatch.delenv("OMNIROUTE_API_KEY", raising=False)
    monkeypatch.setattr(b, "OMNIROUTE", "http://127.0.0.1:20128")
    monkeypatch.setattr("ultron.server.cloud_router._load_keys", lambda: {})

    def answer(status):
        return lambda url, headers, timeout: types.SimpleNamespace(status_code=status)

    monkeypatch.setattr(httpx, "get", answer(200))
    assert d._check_cloud_brain().status == "ok"
    monkeypatch.setattr(httpx, "get", answer(401))
    assert d._check_cloud_brain().message == "OmniRoute answers 401"
    monkeypatch.setenv("OMNIROUTE_URL", "https://router.example.com/v1")
    assert "not contacted" in d._check_cloud_brain().message
    assert d._check_cloud_brain(probe_remote=True).message == "OmniRoute answers 401"
    monkeypatch.delenv("OMNIROUTE_URL")

    def down(url, headers, timeout):
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(httpx, "get", down)
    assert d._check_cloud_brain().message == "OmniRoute does not answer"
    monkeypatch.setattr(b, "PROVIDERS", None)
    monkeypatch.setenv("ULTRON_PROVIDER", "gemini")
    assert d._check_cloud_brain().message.startswith("Could not check")


def test_the_microphone(monkeypatch):
    fake = types.SimpleNamespace(query_devices=lambda kind: {"name": "Desk mic"})
    monkeypatch.setitem(sys.modules, "sounddevice", fake)
    assert d._check_microphone().message == "Desk mic"
    fake.query_devices = lambda kind: 1 / 0
    assert d._check_microphone().status == "warn"
