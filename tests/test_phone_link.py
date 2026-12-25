"""Phone link: only the paired phone gets in from off the PC; shared history."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ultron import phone_link

LOCAL = {"origin": "http://localhost:5173", "host": "localhost"}
PHONE = {"origin": "http://tauri.localhost", "host": "pc.tail1234.ts.net"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    from ultron.server import ultron_brain

    monkeypatch.setattr(phone_link, "KEY", tmp_path / "phone.key")
    monkeypatch.setenv("OPENJARVIS_HOME", str(tmp_path))
    monkeypatch.setattr(ultron_brain, "_tailnet_address", lambda: None)
    app = FastAPI()
    app.include_router(ultron_brain.ultron_router)

    @app.get("/v1/models")  # stands in for every non-Ultron route
    def models():
        return {"ok": True}

    app.add_middleware(phone_link.guard_middleware)
    return TestClient(app)


def test_phone_needs_key_everywhere(client):
    # Not paired: the phone host is refused, on Ultron and non-Ultron routes.
    assert client.get("/v1/ultron/history", headers=PHONE).status_code == 403
    assert client.get("/v1/models", headers=PHONE).status_code == 403
    # Relayed by tailscale serve with a local Host: still remote.
    relayed = {**LOCAL, "x-forwarded-for": "100.64.0.7"}
    assert client.get("/v1/models", headers=relayed).status_code == 403
    # The phone cannot pair itself; only this PC can.
    assert client.post("/v1/ultron/phone", headers=PHONE).status_code == 403

    key = client.post("/v1/ultron/phone", headers=LOCAL).json()["key"]
    good = {**PHONE, "x-ultron-phone": key}
    assert client.get("/v1/ultron/history", headers=good).status_code == 200
    assert client.get("/v1/models", headers=good).status_code == 200
    wrong = {**PHONE, "x-ultron-phone": "x"}
    assert client.get("/v1/models", headers=wrong).status_code == 403
    # Still can't pair or unpair from the phone, even with the key.
    assert client.delete("/v1/ultron/phone", headers=good).status_code == 403

    client.delete("/v1/ultron/phone", headers=LOCAL)
    # Unpairing locks the phone out.
    assert client.get("/v1/models", headers=good).status_code == 403


def test_history_dedups_by_id(client):
    e = [
        {"id": "a1", "role": "user", "text": "hi", "from": "phone", "ts": 1},
        {"id": "a2", "role": "ultron", "text": "Hello sir.", "from": "phone", "ts": 2},
        {"id": "bad", "role": "system", "text": "nope"},
    ]

    def add():
        r = client.post("/v1/ultron/history", json={"entries": e}, headers=LOCAL)
        return r.json()["added"]

    assert add() == 2
    assert add() == 0  # same ids again: nothing stored twice
    got = client.get("/v1/ultron/history", headers=LOCAL).json()["entries"]
    assert [x["text"] for x in got] == ["hi", "Hello sir."]
    assert got[0]["from"] == "phone"


def test_ai_keys_go_only_to_the_paired_phone(client, tmp_path, monkeypatch):
    from ultron.server import cloud_router

    env = tmp_path / "cloud-keys.env"
    env.write_text(
        "NVIDIA_API_KEY=nv-1\nOPENROUTER_API_KEY=or-1\nGEMINI_API_KEY=gem-1\n"
        "ANTHROPIC_API_KEY=cl-1\n"
        "TELEGRAM_BOT_TOKEN=tg-secret\nGMAIL_APP_PASSWORD=mail-secret\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(cloud_router, "_CLOUD_ENV_FILE", env)
    for ai in ("NVIDIA", "OPENROUTER", "GEMINI", "ANTHROPIC", "OPENAI"):
        monkeypatch.delenv(f"{ai}_API_KEY", raising=False)
    for name in ("ULTRON_PROVIDER", "ULTRON_API_BASE"):
        monkeypatch.delenv(name, raising=False)
    url = "/v1/ultron/phone/keys"

    assert client.get(url, headers=PHONE).status_code == 403  # not paired
    key = client.post("/v1/ultron/phone", headers=LOCAL).json()["key"]
    assert client.get(url, headers=LOCAL).status_code == 403  # a page on this PC
    good = {**PHONE, "x-ultron-phone": key}
    assert client.get(url, headers={**good, "x-ultron-phone": "x"}).status_code == 403
    evil = {**good, "origin": "https://evil.example"}
    assert client.get(url, headers=evil).status_code == 403

    r = client.get(url, headers=good)
    free = {"nvidia": "nv-1", "openrouter": "or-1", "google": "gem-1"}
    # Paid keys stay off the phone by default until requested with paid=1.
    assert r.json() == {**free, "paid_available": ["claude"]}
    assert r.headers["cache-control"] == "no-store"
    assert "secret" not in r.text
    assert "cl-1" not in r.text

    r_paid = client.get(f"{url}?paid=1", headers=good)
    assert r_paid.json() == {
        **free,
        "claude": "cl-1",
        "openai": "",
        "paid_available": ["claude"],
    }

    # Custom providers need paid=1 too; local-only servers never leave.
    monkeypatch.setenv("ULTRON_PROVIDER", "deepseek")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "ds-1")
    default_other = client.get(url, headers=good).json()
    assert "other" not in default_other
    assert default_other["paid_available"] == ["claude", "other"]
    other = client.get(f"{url}?paid=1", headers=good).json()["other"]
    assert other["key"] == "ds-1" and other["base"].startswith("https://")
    assert other["model"]
    monkeypatch.setenv("ULTRON_API_BASE", "http://localhost:1234/v1")
    local_res = client.get(f"{url}?paid=1", headers=good).json()
    assert "other" not in local_res
    assert "other" not in local_res["paid_available"]

    client.delete("/v1/ultron/phone", headers=LOCAL)
    assert client.get(url, headers=good).status_code == 403  # unpaired
