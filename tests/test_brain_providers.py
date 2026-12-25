"""ULTRON_PROVIDER sends the voice brain straight to a provider instead of OmniRoute."""

from ultron.server import ultron_brain as b


def test_default_is_omniroute(monkeypatch):
    monkeypatch.delenv("ULTRON_PROVIDER", raising=False)
    url, headers, model = b._endpoint(b.CLOUD_MODEL)
    assert url == f"{b.OMNIROUTE}/v1/chat/completions"
    assert headers == {} and model == b.CLOUD_MODEL


def test_each_provider_gets_its_url_key_and_model(monkeypatch):
    for name, (base, key_name, default) in b.PROVIDERS.items():
        if name == "custom":
            continue
        monkeypatch.setenv("ULTRON_PROVIDER", name.upper())
        monkeypatch.setenv(key_name, "test-key")
        url, headers, model = b._endpoint(b.CLOUD_MODEL)
        assert url == f"{base}/chat/completions"
        assert headers == {"Authorization": "Bearer test-key"}
        assert model == default
        assert b._endpoint("my-model")[2] == "my-model"  # ULTRON_BRAIN_MODEL wins


def test_custom_provider_uses_its_base(monkeypatch):
    monkeypatch.setenv("ULTRON_PROVIDER", "custom")
    monkeypatch.setenv("ULTRON_API_BASE", "https://llm.example/v1/")
    monkeypatch.setenv("ULTRON_API_KEY", "k")
    assert b._endpoint("m")[0] == "https://llm.example/v1/chat/completions"


def test_nvidia_endpoint_maps_omniroute_alias_and_prefix(monkeypatch):
    monkeypatch.setenv("ULTRON_PROVIDER", "nvidia")
    monkeypatch.setenv("NVIDIA_API_KEY", "test-key")
    # (a) "ultron-free" maps to provider default even when CLOUD_MODEL is overridden.
    monkeypatch.setattr(b, "CLOUD_MODEL", "custom-combo")
    assert b._endpoint("ultron-free")[2] == b.PROVIDERS["nvidia"][2]
    # (b) 2+ slash OmniRoute-prefixed NIM id drops leading "nvidia/".
    assert b._endpoint("nvidia/qwen/qwen4-35b-a3b")[2] == "qwen/qwen4-35b-a3b"
    # (c) 1-slash NVIDIA id stays unchanged.
    assert (
        b._endpoint("nvidia/nemotron-3.5-lightning-30b-a3b")[2]
        == "nvidia/nemotron-3.5-lightning-30b-a3b"
    )
    # (d) With ULTRON_PROVIDER unset (OmniRoute), pass model through untouched.
    monkeypatch.delenv("ULTRON_PROVIDER", raising=False)
    assert b._endpoint("ultron-free")[2] == "ultron-free"
    assert b._endpoint("nvidia/qwen/qwen4-35b-a3b")[2] == "nvidia/qwen/qwen4-35b-a3b"
    # (e) Another provider (openrouter) does NOT strip leading "nvidia/".
    monkeypatch.setenv("ULTRON_PROVIDER", "openrouter")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    assert b._endpoint("nvidia/x/y")[2] == "nvidia/x/y"


def test_paid_providers_that_refuse_a_temperature_never_get_one(monkeypatch):
    sent = {}

    def fake_stream(method, url, **kw):
        sent.update(kw["json"])
        raise b.httpx.ConnectError("stop here")

    monkeypatch.setattr(b.httpx, "stream", fake_stream)
    monkeypatch.setattr(b, "_local", lambda *a, **k: {"content": ""}, raising=False)
    for name, key in (("openai", "OPENAI_API_KEY"), ("claude", "ANTHROPIC_API_KEY")):
        sent.clear()
        monkeypatch.setenv("ULTRON_PROVIDER", name)
        monkeypatch.setenv(key, "test-key")
        try:
            list(b._chat_stream([{"role": "user", "content": "hi"}], own_browser=False))
        except b.httpx.ConnectError:
            pass
        assert sent["model"] and "temperature" not in sent


def _direct_env(monkeypatch, provider: str, key_name: str) -> None:
    monkeypatch.setenv("ULTRON_PROVIDER", provider)
    monkeypatch.setenv(key_name, "test-key")
    monkeypatch.delenv("ULTRON_API_BASE", raising=False)
    monkeypatch.delenv("ULTRON_BRAIN_MODEL", raising=False)


class _Resp:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


class _StreamResp:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def raise_for_status(self):
        pass

    def iter_lines(self):
        yield 'data: {"model": "m", "choices": [{"delta": {"content": "ok"}}]}'
        yield "data: [DONE]"


def test_chat_keeps_reasoning_effort_for_nvidia(monkeypatch):
    _direct_env(monkeypatch, "nvidia", "NVIDIA_API_KEY")
    seen = {}

    def fake_post(url, json, headers, timeout):
        seen["url"] = url
        seen["body"] = json
        return _Resp({"model": "m", "choices": [{"message": {"content": "ok"}}]})

    monkeypatch.setattr(b.httpx, "post", fake_post)
    out = b._chat([{"role": "user", "content": "hi"}], tools=False)
    assert out["content"] == "ok"
    assert seen["url"].startswith("https://integrate.api.nvidia.com/")
    assert seen["body"]["reasoning_effort"] == "none"


def test_chat_omits_reasoning_effort_for_other_direct_providers(monkeypatch):
    _direct_env(monkeypatch, "gemini", "GEMINI_API_KEY")
    seen = {}

    def fake_post(url, json, headers, timeout):
        seen["body"] = json
        return _Resp({"model": "m", "choices": [{"message": {"content": "ok"}}]})

    monkeypatch.setattr(b.httpx, "post", fake_post)
    b._chat([{"role": "user", "content": "hi"}], tools=False)
    assert "reasoning_effort" not in seen["body"]


def test_chat_stream_keeps_reasoning_effort_for_nvidia(monkeypatch):
    _direct_env(monkeypatch, "nvidia", "NVIDIA_API_KEY")
    seen = {}

    def fake_stream(method, url, **kwargs):
        seen["body"] = kwargs["json"]
        return _StreamResp()

    monkeypatch.setattr(b.httpx, "stream", fake_stream)
    gen = b._chat_stream([{"role": "user", "content": "hi"}], own_browser=False)
    chunks = []
    try:
        while True:
            chunks.append(next(gen))
    except StopIteration as stop:
        final = stop.value
    assert chunks == ["ok"]
    assert final["content"] == "ok"
    assert seen["body"]["reasoning_effort"] == "none"


def test_chat_stream_omits_temperature_for_openai(monkeypatch):
    _direct_env(monkeypatch, "openai", "OPENAI_API_KEY")
    seen = {}

    def fake_stream(method, url, **kwargs):
        seen["body"] = kwargs["json"]
        return _StreamResp()

    monkeypatch.setattr(b.httpx, "stream", fake_stream)
    list(b._chat_stream([{"role": "user", "content": "hi"}], own_browser=False))
    assert "temperature" not in seen["body"]
    assert "reasoning_effort" not in seen["body"]
