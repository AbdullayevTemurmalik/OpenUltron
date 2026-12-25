import numpy as np

from ultron import voice_id


def test_features_and_pass_through_when_off(tmp_path, monkeypatch):
    one_second = np.random.default_rng(0).normal(0, 0.1, 16000).astype(np.float32)
    assert voice_id.fbank(one_second).shape == (98, 80)
    monkeypatch.setattr(voice_id, "PRINT", tmp_path / "none.npy")
    voice_id._owner.cache_clear()
    assert voice_id.is_owner(one_second)  # nobody enrolled: everyone gets through
    voice_id._owner.cache_clear()


def test_model_download_rejects_wrong_file(tmp_path, monkeypatch):
    monkeypatch.setattr(voice_id, "DIR", tmp_path)
    monkeypatch.setattr(voice_id, "MODEL", tmp_path / "m.onnx")
    junk = type("R", (), {"content": b"junk", "raise_for_status": lambda self: None})
    monkeypatch.setattr("httpx.get", lambda *a, **k: junk())
    assert not voice_id.ensure_model()
    assert not voice_id.MODEL.exists() and not list(tmp_path.iterdir())


def test_voice_routes_and_forget_command(tmp_path, monkeypatch):
    import pytest

    pytest.importorskip("faster_whisper")  # the voice extra; CI's base install lacks it
    import io
    import wave

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from ultron.server import ultron_brain

    monkeypatch.setattr(voice_id, "PRINT", tmp_path / "owner.npy")
    monkeypatch.setattr(voice_id, "ensure_model", lambda: True)
    monkeypatch.setattr(
        voice_id, "enroll", lambda clips: np.save(voice_id.PRINT, [1.0])
    )
    app = FastAPI()
    app.include_router(ultron_brain.ultron_router)
    c = TestClient(app, base_url="http://127.0.0.1")
    assert c.get("/v1/ultron/voice").json() == {
        "enrolled": False,
        "lines": voice_id.LINES,
    }

    def wav(secs):
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000)
            w.writeframes(b"\0\0" * int(16000 * secs))
        return buf.getvalue()

    short = {f"clip{i}": (f"{i}.wav", wav(0.5)) for i in range(3)}
    assert c.post("/v1/ultron/voice", files=short).status_code == 400
    good = {f"clip{i}": (f"{i}.wav", wav(2)) for i in range(3)}
    assert c.post("/v1/ultron/voice", files=good).json() == {"enrolled": True}
    assert (
        c.post(
            "/v1/ultron/voice", files=good, headers={"Origin": "http://evil.com"}
        ).status_code
        == 403
    )
    assert "answer any voice" in ultron_brain._instant("t", "Ultron, forget my voice.")
    assert not voice_id.PRINT.exists()
    assert "nothing to forget" in ultron_brain._instant("t", "forget my voice")
    assert "voice setup" in ultron_brain._instant("t", "Ultron, learn my voice.")


def test_voice_check_takes_raw_pcm(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from ultron.server import ultron_brain

    monkeypatch.setattr(voice_id, "PRINT", tmp_path / "owner.npy")
    voice_id._owner.cache_clear()
    app = FastAPI()
    app.include_router(ultron_brain.ultron_router)
    c = TestClient(app, base_url="http://127.0.0.1")
    pcm = np.zeros(48000 * 2, np.int16).tobytes()  # 2 s at 48 kHz
    url = "/v1/ultron/voice/check?rate=48000"
    assert c.post(url, content=pcm).json() == {"owner": True, "score": None}
    monkeypatch.setattr(voice_id, "active", lambda: True)
    got = []
    monkeypatch.setattr(voice_id, "score", lambda clip: got.append(len(clip)) or 0.1)
    assert c.post(url, content=pcm).json()["owner"] is False
    assert got == [32000]  # resampled to 16 kHz
    voice_id._owner.cache_clear()


def test_short_clip_cannot_answer_a_pending_yes(monkeypatch):
    # #81: a "yes" too short to judge passes normally, but not while a send/post/PC
    # action waits for one: then a stranger's "yes" would run it.
    import time

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from ultron.server import ultron_brain

    monkeypatch.setattr(voice_id, "active", lambda: True)
    monkeypatch.setattr(voice_id, "score", lambda clip: None)  # too short to judge
    monkeypatch.setattr(ultron_brain, "_DRAFTS", {})
    app = FastAPI()
    app.include_router(ultron_brain.ultron_router)
    c = TestClient(app, base_url="http://127.0.0.1")
    url = "/v1/ultron/voice/check?rate=16000"
    yes = np.zeros(16000 // 2, np.int16).tobytes()  # half a second

    assert c.post(url, content=yes).json() == {"owner": True, "score": None}
    ultron_brain._DRAFTS["voice"] = {"ts": time.time(), "kind": "pc", "say": "?"}
    got = c.post(url, content=yes).json()
    assert got == {"owner": False, "score": None, "too_short": True}
    # Only the asking conversation's action counts: a short yes in the desktop app
    # can't answer the window's question, so it isn't held back by it.
    assert c.post(url + "&conv=desktop", content=yes).json()["owner"] is True
    assert c.post(url + "&conv=voice", content=yes).json()["owner"] is False
    assert c.post(url, content=b"").json()["owner"] is False  # nothing to judge at all
    # An expired question no longer holds anything back.
    ultron_brain._DRAFTS["voice"]["ts"] = time.time() - ultron_brain.PENDING_SECONDS - 1
    assert c.post(url, content=yes).json()["owner"] is True
    # A voice the model can judge still decides on its score.
    ultron_brain._DRAFTS["voice"]["ts"] = time.time()
    monkeypatch.setattr(voice_id, "score", lambda clip: 0.5)
    assert c.post(url, content=yes).json()["owner"] is True


def test_voice_check_stops_reading_when_upload_exceeds_limit(monkeypatch):
    import asyncio

    import pytest
    from fastapi import HTTPException

    from ultron.server import ultron_brain

    monkeypatch.setattr(voice_id, "active", lambda: True)

    class OversizedRequest:
        headers = {"host": "127.0.0.1"}

        async def stream(self):
            # One chunk already exceeds the 30-second limit at 8 kHz.
            yield b"\\0" * (8000 * 2 * 30 + 1)
            raise AssertionError("The endpoint continued reading an oversized body")

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(ultron_brain.ultron_voice_check(OversizedRequest(), rate=8000))

    assert exc_info.value.status_code == 413


def test_cached_model_is_replaced_when_checksum_is_invalid(tmp_path, monkeypatch):
    import hashlib

    payload = b"valid model bytes"
    monkeypatch.setattr(voice_id, "DIR", tmp_path)
    monkeypatch.setattr(voice_id, "MODEL", tmp_path / "model.onnx")
    monkeypatch.setattr(voice_id, "SHA256", hashlib.sha256(payload).hexdigest())
    voice_id.MODEL.write_bytes(b"corrupt cached model")

    response = type(
        "R",
        (),
        {"content": payload, "raise_for_status": lambda self: None},
    )()
    calls = []
    monkeypatch.setattr("httpx.get", lambda *a, **k: calls.append((a, k)) or response)

    assert voice_id.ensure_model()
    assert voice_id.MODEL.read_bytes() == payload
    assert len(calls) == 1
    assert not voice_id.MODEL.with_suffix(".part").exists()


def test_cached_model_with_valid_checksum_is_reused(tmp_path, monkeypatch):
    import hashlib

    payload = b"already verified model"
    monkeypatch.setattr(voice_id, "DIR", tmp_path)
    monkeypatch.setattr(voice_id, "MODEL", tmp_path / "model.onnx")
    monkeypatch.setattr(voice_id, "SHA256", hashlib.sha256(payload).hexdigest())
    voice_id.MODEL.write_bytes(payload)

    def unexpected_download(*args, **kwargs):
        raise AssertionError("A valid cached model should not be downloaded again")

    monkeypatch.setattr("httpx.get", unexpected_download)

    assert voice_id.ensure_model()
    assert voice_id.MODEL.read_bytes() == payload


def test_desktop_asks_the_server_so_a_short_yes_cant_answer_a_pending_action(
    monkeypatch,
):
    # #81: the desktop's local is_owner passes every short clip; the server knows
    # when a send/post/PC action waits for a yes and refuses it then.
    import time

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from ultron import ultron_desktop
    from ultron.server import ultron_brain

    monkeypatch.setattr(voice_id, "active", lambda: True)
    monkeypatch.setattr(voice_id, "score", lambda clip: None)  # too short to judge
    monkeypatch.setattr(ultron_brain, "_DRAFTS", {})
    app = FastAPI()
    app.include_router(ultron_brain.ultron_router)
    c = TestClient(app, base_url="http://127.0.0.1")
    monkeypatch.setattr(
        ultron_desktop.httpx,
        "post",
        lambda url, **k: c.post(url[len(ultron_desktop.API) :], **k),
    )
    yes = np.full(8000, 0.2, np.float32)  # half a second

    assert ultron_desktop.owner_voice(yes)
    ultron_brain._DRAFTS["desktop"] = {"ts": time.time(), "kind": "email", "say": "?"}
    assert not ultron_desktop.owner_voice(yes)

    # Server down: fall back to the local check rather than going deaf.
    def down(*_a, **_k):
        raise OSError("connection refused")

    monkeypatch.setattr(ultron_desktop.httpx, "post", down)
    assert ultron_desktop.owner_voice(yes)


def test_server_wont_run_a_spoken_yes_without_a_matching_owner_check(monkeypatch):
    # #81: the window's voice check only advises. A spoken yes runs a pending action
    # only right after an owner match for that conversation and that action, once.
    import itertools
    import time

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from ultron.server import ultron_brain

    monkeypatch.setattr(voice_id, "active", lambda: True)
    monkeypatch.setattr(voice_id, "score", lambda clip: 0.5)  # judged: the owner
    monkeypatch.setattr(ultron_brain, "_DRAFTS", {})
    monkeypatch.setattr(ultron_brain, "_OWNER_MATCH", {})
    app = FastAPI()
    app.include_router(ultron_brain.ultron_router)
    c = TestClient(app, base_url="http://127.0.0.1")
    stamps = itertools.count(time.time())
    refused = "couldn't confirm that was your voice"

    def draft(conv="voice"):  # an unknown module, so an accepted yes runs nothing
        ultron_brain._DRAFTS[conv] = {
            "ts": next(stamps),
            "kind": "pc",
            "mod": "nope",
            "say": "?",
            "action": "x",
            "args": {},
        }

    def owner_heard(conv="voice"):
        pcm = np.zeros(16000, np.int16).tobytes()
        url = f"/v1/ultron/voice/check?rate=16000&conv={conv}"
        assert c.post(url, content=pcm).json()["owner"]

    def say(text, **extra):
        body = {"messages": [{"role": "user", "content": text}], **extra}
        return c.post("/v1/ultron/reply/stream", json=body).text

    draft()
    assert refused in say("yes", spoken=True)  # no check at all
    assert "voice" in ultron_brain._DRAFTS  # still waiting for the owner
    plain = c.post(
        "/v1/ultron/reply",
        json={"messages": [{"role": "user", "content": "yes"}], "spoken": True},
    ).json()
    assert (
        refused in plain["text"] and plain["draft_pending"]
    )  # the non-stream route too
    assert "voice" in ultron_brain._DRAFTS
    assert say("yes") == "That action is disabled."  # typed: no voice to check

    # A match for this conversation's pending action vouches for one answer.
    draft()
    owner_heard()
    same = dict(ultron_brain._DRAFTS["voice"])
    assert say("yes", spoken=True) == "That action is disabled."

    # ...only once: with the very same action pending again, the used match is gone.
    ultron_brain._DRAFTS["voice"] = same
    assert refused in say("yes", spoken=True)

    # A match from another conversation doesn't count.
    draft()
    draft("desktop")
    owner_heard("desktop")
    assert refused in say("yes", spoken=True)

    # Nor one for an older draft that was replaced since.
    draft()
    owner_heard()
    draft()
    assert refused in say("yes", spoken=True)

    # Declining always goes through, voice confirmed or not.
    draft()
    assert say("no", spoken=True) == "Okay, cancelled."
    draft()
    assert say("cancel that", spoken=True) == "Okay, cancelled."

    # Voice ID off: nothing to check.
    draft()
    monkeypatch.setattr(voice_id, "active", lambda: False)
    assert say("yes", spoken=True) == "That action is disabled."


def test_desktop_drops_a_heard_command_that_is_not_the_owners(monkeypatch):
    # #81: _hear stops at the owner check, so a stranger's words never reach the brain.
    import threading
    from types import SimpleNamespace

    from ultron import ultron_desktop

    asked = threading.Event()
    app = SimpleNamespace(
        s={"pause_s": -1},  # stop listening after one quiet chunk
        set_state=lambda _state: None,
        mouth=SimpleNamespace(echo=lambda _t: False, say=lambda _t: None),
        brain=SimpleNamespace(ask=lambda _t: asked.set()),
        conversing=False,
    )
    stream = SimpleNamespace(read=lambda n: (np.zeros((n, 1), np.int16), False))
    stt = SimpleNamespace(
        transcribe=lambda *_a, **_k: ([SimpleNamespace(text="send it")], None)
    )
    ears = ultron_desktop.Ears(app)

    def hear(owner):
        monkeypatch.setattr(ultron_desktop, "owner_voice", lambda _audio: owner)
        ears._hear(stream, stt, [np.zeros(1600, np.int16)], 0.0, False)

    hear(False)
    assert not asked.wait(0.2) and not app.conversing
    hear(True)  # the same words in the owner's voice do go through
    assert asked.wait(2) and app.conversing
