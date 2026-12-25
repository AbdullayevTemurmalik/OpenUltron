"""The Local / Cloud / Hybrid chip: which brain answers right now.

The chip is a statement about privacy, so each shape is asserted from the two things
that decide it — can a cloud answer, and is the local model installed — never from a
string that merely looks right in one setup. "local" says who answers, not that nothing
leaves: a vision question still posts its frame to a cloud key when one is set.
"""

import base64
import logging

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ultron.server import ultron_brain, vision_mode


@pytest.fixture
def app(monkeypatch):
    """A bare app with the Ultron routes, so _check() sees a same-origin request."""
    monkeypatch.setattr(ultron_brain, "_check", lambda *a, **k: None)
    monkeypatch.setattr(ultron_brain, "_load_keys", None, raising=False)
    api = FastAPI()
    api.include_router(ultron_brain.ultron_router)
    return TestClient(api)


def _setup(monkeypatch, *, omni, local, direct):
    """omni: model ids OmniRoute serves, or None when it is down. local: model names
    Ollama has, or None when it is down. direct: ULTRON_PROVIDER names a provider that
    answers with the key it has, so OmniRoute is never asked."""

    def models(*a, **kw):
        if omni is None:
            raise httpx.ConnectError("nothing on the port")
        body = {"data": [{"id": m} for m in omni]}
        return httpx.Response(200, json=body, request=httpx.Request("GET", url))

    # _omniroute_models uses module-level httpx.get; local discovery goes through
    # ollama_models, which is patched directly.
    url = "http://127.0.0.1:20128/models"
    monkeypatch.setattr(ultron_brain.httpx, "get", models)
    monkeypatch.setattr(ultron_brain, "ollama_models", lambda url=None: local)
    monkeypatch.setattr(
        ultron_brain, "_uses_direct_cloud_router_for_brain", lambda: direct
    )
    if direct:
        monkeypatch.setattr(ultron_brain, "_provider_name", lambda: "Nvidia")


def test_local_only_when_nothing_cloud_answers(app, monkeypatch):
    _setup(monkeypatch, omni=None, local=["qwen3.5:2b"], direct=False)
    assert app.get("/v1/ultron/brain").json() == {
        "mode": "local",
        "provider": "Ollama",
        "local_model": ultron_brain.LOCAL_MODEL,
    }


def test_hybrid_when_omniroute_and_a_local_model_both_answer(app, monkeypatch):
    _setup(monkeypatch, omni=["ultron-free"], local=["qwen3.5:2b"], direct=False)
    assert app.get("/v1/ultron/brain").json()["mode"] == "hybrid"
    assert app.get("/v1/ultron/brain").json()["provider"] == "OmniRoute"


def test_cloud_without_a_local_fallback_is_not_called_hybrid(app, monkeypatch):
    """OmniRoute up, no local model: nothing falls back, so the honest word is cloud."""
    _setup(monkeypatch, omni=["ultron-free"], local=None, direct=False)
    body = app.get("/v1/ultron/brain").json()
    assert body["mode"] == "cloud"
    assert body["local_model"] is None


def _probe(monkeypatch, *, omni, local):
    """Only OmniRoute and Ollama are answered by hand: whether a provider key answers
    without OmniRoute is decided by the real code, as it is on a PC."""

    def models(url, **kw):
        if omni is None:
            raise httpx.ConnectError("nothing on the port")
        body = {"data": [{"id": m} for m in omni]}
        return httpx.Response(200, json=body, request=httpx.Request("GET", url))

    monkeypatch.setattr(ultron_brain.httpx, "get", models)
    monkeypatch.setattr(ultron_brain, "ollama_models", lambda url=None: local)


# -- what the reviewer found ---------------------------------------------------------
#
# Three setups where the chip promised something that was not true. Each test names the
# setup, the words the user reads, and why the old words were wrong.

_JPEG = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8" + b"\0" * 16).decode()


def test_an_nvidia_key_alone_makes_no_cloud_brain(app, monkeypatch):
    """OmniRoute down, NVIDIA_API_KEY set, no ULTRON_PROVIDER: the brain asks OmniRoute,
    so the answer comes from this PC and the chip says local. But a vision question
    still posts its picture to integrate.api.nvidia.com, so "local" may not promise
    that nothing leaves the PC — only that this PC is what answers."""
    monkeypatch.delenv("ULTRON_PROVIDER", raising=False)
    monkeypatch.setenv("NVIDIA_API_KEY", "k")
    monkeypatch.setattr(vision_mode, "_DOWN", {})
    _probe(monkeypatch, omni=None, local=["qwen3.5:2b"])

    assert app.get("/v1/ultron/brain").json() == {
        "mode": "local",
        "provider": "Ollama",
        "local_model": ultron_brain.LOCAL_MODEL,
    }

    posted = []

    def post(url, **kw):
        posted.append(url)
        answer = {"choices": [{"message": {"content": "A red mug."}}]}
        return httpx.Response(200, json=answer, request=httpx.Request("POST", url))

    monkeypatch.setattr(vision_mode.httpx, "post", post)
    assert vision_mode.look(_JPEG, "what is this?") == "A red mug."
    assert any("integrate.api.nvidia.com" in url for url in posted)


@pytest.mark.parametrize(
    "local, mode, local_model",
    [
        (["qwen3.5:2b"], "hybrid", "qwen3.5:2b"),
        (["nomic-embed-text:latest"], "cloud", None),
        (None, "cloud", None),
    ],
)
def test_a_direct_provider_is_hybrid_only_with_the_local_model_installed(
    app, monkeypatch, local, mode, local_model
):
    """ULTRON_PROVIDER=nvidia answering on its own: with the local model installed the
    brain still falls back to it, so the word is hybrid; without it the word is cloud
    and the local model is not named, because naming one promises an answer that
    cannot come — and only nomic-embed-text is pulled, so qwen3.5:2b cannot answer."""
    monkeypatch.setenv("ULTRON_PROVIDER", "nvidia")
    monkeypatch.setenv("NVIDIA_API_KEY", "k")
    _probe(monkeypatch, omni=None, local=local)

    assert app.get("/v1/ultron/brain").json() == {
        "mode": mode,
        "provider": "Nvidia",
        "local_model": local_model,
    }


@pytest.mark.parametrize("omni", [None, ["ultron-free"]])
def test_an_embedding_model_is_not_a_local_brain(app, monkeypatch, omni):
    """With only nomic-embed-text pulled the chip used to say local and name qwen3.5:2b,
    which is not there: nothing could answer. has_model is what makes it say so."""
    _setup(monkeypatch, omni=omni, local=["nomic-embed-text:latest"], direct=False)

    body = app.get("/v1/ultron/brain").json()
    assert body["local_model"] is None
    assert body["mode"] == ("cloud" if omni else "none")


def test_no_brain_at_all_is_reported_rather_than_guessed(app, monkeypatch):
    _setup(monkeypatch, omni=None, local=None, direct=False)
    assert app.get("/v1/ultron/brain").json()["mode"] == "none"


def test_omniroute_that_answers_garbage_counts_as_down(monkeypatch):
    """A 200 with no data array is not a cloud brain; it must not read as hybrid."""
    monkeypatch.setattr(
        ultron_brain.httpx,
        "get",
        lambda url, **kw: httpx.Response(
            200, json={}, request=httpx.Request("GET", url)
        ),
    )
    assert ultron_brain._omniroute_models() is None


def test_the_probe_never_hangs_the_hud(monkeypatch):
    """The HUD polls this: a dead port must fail fast, not hold the stats card."""
    seen = {}

    def get(url, **kw):
        seen.update(kw)
        raise httpx.ConnectTimeout("slow")

    monkeypatch.setattr(ultron_brain.httpx, "get", get)
    assert ultron_brain._omniroute_models() is None
    assert seen["timeout"].connect == 0.6


# -- /v1/ultron/health ------------------------------------------------------------
#
# One endpoint for the line under the orb: "Brain: qwen3.5:2b ✓ · OmniRoute: not
# installed · Mode: local-only · Mic: ok". The three failures it exists for all look
# like "Ultron isn't working" from outside, and each one has a different fix, so each
# gets its own field instead of one boolean.


@pytest.fixture
def presence(monkeypatch):
    """The desktop app's last report, as sentinel_mode remembers it."""
    from ultron.server import sentinel_mode

    state = {"state": "idle", "at": 0.0}
    monkeypatch.setattr(sentinel_mode, "last_presence", lambda: {**state, "age": 1.0})
    return state


def _health(app, monkeypatch, *, omni, local, direct, age=1.0, mic="idle"):
    _setup(monkeypatch, omni=omni, local=local, direct=direct)
    from ultron.server import sentinel_mode

    monkeypatch.setattr(
        sentinel_mode,
        "last_presence",
        lambda: {"state": mic, "at": 0.0, "age": age},
    )
    return app.get("/v1/ultron/health").json()


def test_health_names_every_dependency_in_the_local_setup(app, monkeypatch):
    body = _health(app, monkeypatch, omni=None, local=["qwen3.5:2b"], direct=False)

    assert body["ok"] is True and body["mode"] == "local"
    assert body["provider"] == "Ollama" and body["local_model"] == "qwen3.5:2b"
    assert body["ollama"] == {"status": "ok", "models": 1, "text": "ok"}
    assert body["omniroute"]["status"] == "down"
    assert body["omniroute"]["text"] == "not answering"
    assert body["mic"]["status"] == "ok"


def test_ollama_up_with_nothing_pulled_is_not_ollama_down(app, monkeypatch):
    """One is a pull, the other is a start: a single "not working" would name the wrong
    fix for whichever it is."""
    body = _health(app, monkeypatch, omni=["ultron-free"], local=[], direct=False)

    assert body["ollama"] == {"status": "empty", "models": 0, "text": "no models"}
    assert body["mode"] == "cloud"


def test_omniroute_is_not_used_rather_than_down_when_a_key_answers(app, monkeypatch):
    body = _health(app, monkeypatch, omni=None, local=["qwen3.5:2b"], direct=True)

    assert body["omniroute"] == {"status": "unused", "models": 0, "text": "not used"}
    assert body["provider"] == "Nvidia"


def test_no_brain_at_all_is_not_ok(app, monkeypatch):
    body = _health(app, monkeypatch, omni=None, local=None, direct=False)

    assert body["ok"] is False and body["mode"] == "none"
    assert body["ollama"]["text"] == "not running"


def test_the_microphone_is_unknown_until_the_desktop_app_reports(app, monkeypatch):
    body = _health(app, monkeypatch, omni=None, local=["q"], direct=False, age=600)

    assert body["mic"] == {"status": "unknown"}


def test_a_microphone_problem_is_its_own_field(app, monkeypatch):
    body = _health(app, monkeypatch, omni=None, local=["q"], direct=False, mic="error")

    assert body["mic"]["status"] == "problem"


# -- route transitions in the log ------------------------------------------------
#
# A mode that moves on its own is the hardest thing to see from a bug report: the user
# set up cloud, they are silently on the local model, and nothing said so. Each switch
# is written once, when it happens, at a level that shows in the console too.


@pytest.fixture(autouse=True)
def _fresh_route(monkeypatch, caplog):
    monkeypatch.setattr(ultron_brain, "_ROUTE", {"mode": "", "why": ""})
    # The module logger inherits the root's WARNING, and the cloud switch is an INFO
    # line: without this the test would only ever see the warnings.
    caplog.set_level(logging.INFO, logger=ultron_brain.__name__)


def test_the_first_switch_into_the_cloud_is_worth_one_line(caplog):
    ultron_brain._say_route("cloud")
    ultron_brain._say_route("cloud")

    lines = [r for r in caplog.records if "Brain route" in r.message]
    assert len(lines) == 1
    assert lines[0].levelname == "INFO"


def test_leaving_the_cloud_is_a_warning_with_the_reason(caplog):
    ultron_brain._say_route("cloud")
    ultron_brain._say_route("local", "cloud failed (401); qwen3.5:2b without tools")
    ultron_brain._say_route("local", "cloud failed (401); qwen3.5:2b without tools")

    lines = [r for r in caplog.records if "Brain route" in r.message]
    assert len(lines) == 2
    assert lines[-1].levelname == "WARNING"
    assert "401" in lines[-1].message and "local" in lines[-1].message


def test_a_different_reason_is_a_different_line(caplog):
    """Two different failures in a row are two different things to fix, so the second
    one must not be swallowed as "still local"."""
    ultron_brain._say_route("local", "cloud refused a moment ago")
    ultron_brain._say_route("local", "cloud failed (429); qwen3.5:2b without tools")

    lines = [r for r in caplog.records if "Brain route" in r.message]
    assert len(lines) == 2
    assert "429" in lines[-1].message


def test_no_brain_at_all_says_so(caplog):
    ultron_brain._say_route("none", "cloud failed (401) and qwen3.5:2b isn't pulled")

    line = next(r for r in caplog.records if "Brain route" in r.message)
    assert line.levelname == "WARNING"
    assert "isn't pulled" in line.message


def test_a_cloud_reply_that_then_falls_back_is_one_line_each_way(caplog):
    ultron_brain._say_route("cloud")
    ultron_brain._say_route("local", "cloud failed (502); qwen3.5:2b without tools")
    ultron_brain._say_route("cloud")

    lines = [r.message for r in caplog.records if "Brain route" in r.message]
    assert len(lines) == 3
    assert lines[0].startswith("Brain route: cloud")
    assert lines[-1].startswith("Brain route: cloud")
