"""Settings -> Accessibility: ADHD mode shapes every reply, and is off by default."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from ultron.server import ultron_brain as b


def test_the_switch_is_off_until_turned_on_and_is_remembered(tmp_path, monkeypatch):
    monkeypatch.setattr(b, "_accessibility_file", lambda: tmp_path / "a" / "x.json")
    monkeypatch.setattr(b, "_check", lambda *a, **k: None)
    app = FastAPI()
    app.include_router(b.ultron_router)
    web = TestClient(app)
    assert web.get("/v1/ultron/accessibility").json() == {"adhd": False}
    web.post("/v1/ultron/accessibility", json={"adhd": True})
    assert web.get("/v1/ultron/accessibility").json() == {"adhd": True}
    (tmp_path / "a" / "x.json").write_text("[1]", encoding="utf-8")
    assert not b._adhd_on()


def test_the_style_reaches_the_brain_only_when_on(monkeypatch):
    seen = []

    def stream(messages, *args, **kwargs):
        seen.append(messages[0]["content"])
        yield "ok"
        return {"role": "assistant", "content": "ok", "tool_calls": None}

    monkeypatch.setattr(b, "_chat_stream", stream)
    monkeypatch.setattr(b, "_prefetch", lambda *a: None)
    for on in (False, True):
        monkeypatch.setattr(b, "_adhd_on", lambda: on)
        b.reply("adhd-test", [{"role": "user", "content": "tell me about moons"}])
    assert b._ADHD_STYLE not in seen[0] and b._ADHD_STYLE in seen[1]


def test_the_switch_lives_in_the_settings_folder():
    assert b._accessibility_file().name == "accessibility.json"
