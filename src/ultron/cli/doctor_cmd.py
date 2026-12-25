"""``ultron doctor`` — run diagnostic checks on the Ultron installation."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import click
import httpx
from rich.console import Console
from rich.table import Table

from ultron.core._network import endpoint_is_loopback
from ultron.core.config import DEFAULT_CONFIG_PATH, load_config


@dataclass
class CheckResult:
    """Result of a single diagnostic check."""

    name: str
    status: str  # "ok", "warn", "fail"
    message: str
    details: Optional[str] = None
    fix: Optional[str] = None  # concrete command or action to fix it


@dataclass
class _EngineProbe:
    """One engine instance and the result of its single health probe."""

    engine: Any | None
    healthy: bool
    error: str | None = None
    skipped: bool = False


# -- Individual checks -------------------------------------------------------


def _check_python_version() -> CheckResult:
    """Check the supported Python 3.11–3.13 range."""
    ver = sys.version_info
    version_str = f"{ver.major}.{ver.minor}.{ver.micro}"
    if (3, 11) <= (ver.major, ver.minor) < (3, 14):
        return CheckResult("Python version", "ok", version_str)
    return CheckResult(
        "Python version", "fail", f"{version_str} (requires Python 3.11–3.13)"
    )


def _check_config_exists() -> CheckResult:
    """Check that the config file exists."""
    if DEFAULT_CONFIG_PATH.exists():
        return CheckResult("Config file", "ok", str(DEFAULT_CONFIG_PATH))
    return CheckResult(
        "Config file",
        "warn",
        f"Not found at {DEFAULT_CONFIG_PATH}",
        details="Run `ultron init` to generate a config file.",
    )


def _check_config_parses() -> CheckResult:
    """Check that the config file parses successfully."""
    if not DEFAULT_CONFIG_PATH.exists():
        return CheckResult("Config parsing", "warn", "Skipped (no config file)")
    try:
        load_config()
        return CheckResult("Config parsing", "ok", "Config loaded successfully")
    except Exception as exc:
        return CheckResult("Config parsing", "fail", f"Parse error: {exc}")


def _ensure_engines_imported() -> None:
    """Import engine modules to trigger registration decorators."""
    try:
        import ultron.engine  # noqa: F401
    except Exception:
        pass


def _get_config() -> Any:
    """Load config or return a default if parsing fails."""
    try:
        return load_config()
    except Exception:
        from ultron.core.config import UltronConfig

        return UltronConfig()


def _is_local_endpoint(engine: Any) -> bool:
    """Recognize on-device endpoints without DNS or network requests."""
    try:
        host = getattr(engine, "_host", None) or getattr(engine, "host", None)
        if host is not None:
            return endpoint_is_loopback(host)
        # Hostless in-process engines are local; cloud SDK engines are not.
        return not bool(getattr(engine, "is_cloud", True))
    except Exception:
        return False


def _configured_endpoint_is_local(key: str, config: Any) -> bool:
    """Check factory configuration before constructing a remote client."""
    from ultron.core.registry import EngineRegistry
    from ultron.engine._discovery import _HOST_MAP

    cls = EngineRegistry.get(key)
    host_attr = _HOST_MAP.get(key)
    host = getattr(config.engine, host_attr, None) if host_attr else None
    if not host:
        prefix = getattr(cls, "engine_id", key).upper().replace("-", "_")
        host = os.environ.get(f"{prefix}_HOST") or getattr(
            cls, "_default_host", getattr(cls, "_DEFAULT_HOST", None)
        )
    if host is not None:
        return endpoint_is_loopback(host)
    return not bool(getattr(cls, "is_cloud", True))


def _probe_engines(
    config: Any | None = None, *, probe_remote: bool = False
) -> Dict[str, _EngineProbe]:
    """Instantiate and health-check every engine once, concurrently.

    Remote endpoints are skipped unless *probe_remote* is set.
    """
    _ensure_engines_imported()

    from ultron.core.registry import EngineRegistry
    from ultron.engine import _discovery

    resolved_config = config or _get_config()
    keys = sorted(EngineRegistry.keys())

    def probe(key: str) -> tuple[str, _EngineProbe]:
        engine = None
        try:
            if not probe_remote and not _configured_endpoint_is_local(
                key, resolved_config
            ):
                return key, _EngineProbe(engine=None, healthy=False, skipped=True)
            engine = _discovery._make_engine(key, resolved_config)
            if not probe_remote and not _is_local_endpoint(engine):
                return key, _EngineProbe(engine=engine, healthy=False, skipped=True)
            return key, _EngineProbe(engine=engine, healthy=bool(engine.health()))
        except Exception as exc:
            return key, _EngineProbe(
                engine=engine, healthy=False, error=type(exc).__name__
            )

    if not keys:
        return {}
    with ThreadPoolExecutor(max_workers=min(8, len(keys))) as pool:
        return dict(pool.map(probe, keys))


def _check_engines(
    probes: Optional[Dict[str, _EngineProbe]] = None,
) -> List[CheckResult]:
    """Probe each registered engine for health."""
    results: List[CheckResult] = []

    resolved_probes = probes if probes is not None else _probe_engines()

    for key, probe in resolved_probes.items():
        if probe.skipped:
            results.append(
                CheckResult(
                    f"Engine: {key}",
                    "info",
                    "Remote or unknown endpoint — not probed (use --probe-remote)",
                )
            )
        elif probe.healthy:
            results.append(CheckResult(f"Engine: {key}", "ok", "Reachable"))
        elif probe.error:
            results.append(
                CheckResult(f"Engine: {key}", "warn", f"Unreachable ({probe.error})")
            )
        else:
            results.append(CheckResult(f"Engine: {key}", "warn", "Unreachable"))

    if not results:
        results.append(CheckResult("Engines", "warn", "No engines registered"))

    return results


def _check_models(
    probes: Optional[Dict[str, _EngineProbe]] = None,
) -> List[CheckResult]:
    """List models from healthy engines."""
    results: List[CheckResult] = []

    resolved_probes = probes if probes is not None else _probe_engines()

    for key, probe in resolved_probes.items():
        try:
            if probe.healthy and probe.engine is not None:
                models = probe.engine.list_models()
                if models:
                    model_list = ", ".join(models[:5])
                    suffix = f" (+{len(models) - 5} more)" if len(models) > 5 else ""
                    results.append(
                        CheckResult(
                            f"Models: {key}",
                            "ok",
                            f"{model_list}{suffix}",
                        )
                    )
                else:
                    results.append(
                        CheckResult(
                            f"Models: {key}",
                            "warn",
                            "No models available",
                            details="Pull a model (e.g. `ollama pull qwen3.5:2b`).",
                        )
                    )
        except Exception:
            continue

    return results


def _check_default_model(
    probes: Optional[Dict[str, _EngineProbe]] = None,
) -> CheckResult:
    """Check whether the configured default model is available."""
    try:
        config = load_config()
    except Exception:
        return CheckResult("Default model", "warn", "Skipped (config unavailable)")

    default_model = config.intelligence.default_model
    if not default_model:
        return CheckResult(
            "Default model",
            "ok",
            "Not configured (auto-routing enabled)",
            details="Router will select a model dynamically.",
        )

    from ultron.intelligence.model_catalog import resolve_model_id_for_engine

    preferred = config.intelligence.preferred_engine or config.engine.default
    resolved_probes = probes if probes is not None else _probe_engines(config)
    preferred_probe = resolved_probes.get(preferred)
    if preferred_probe is not None and preferred_probe.skipped:
        return CheckResult(
            "Default model",
            "info",
            f"{default_model} not checked (use --probe-remote)",
        )
    check_order = []
    if preferred:
        check_order.append(preferred)
    check_order += [k for k in resolved_probes if k != preferred]

    for key in check_order:
        try:
            probe = resolved_probes.get(key)
            if probe is not None and probe.healthy and probe.engine is not None:
                models = probe.engine.list_models()
                resolved_model = resolve_model_id_for_engine(default_model, key)
                if resolved_model in models:
                    return CheckResult(
                        "Default model",
                        "ok",
                        f"{default_model} (on {key})",
                    )
        except Exception:
            continue

    return CheckResult(
        "Default model",
        "warn",
        f"{default_model} not found on probed engines",
    )


def _check_optional_deps() -> List[CheckResult]:
    """Check availability of optional dependency packages."""
    results: List[CheckResult] = []
    optional_packages = [
        ("fastapi", "openjarvis[server]", "REST API server"),
        ("torch", "pip install torch", "SFT/GRPO training"),
        ("pynvml", "openjarvis[gpu-metrics]", "NVIDIA energy monitoring"),
        ("amdsmi", "openjarvis[energy-amd]", "AMD energy monitoring"),
        ("colbert", "openjarvis[memory-colbert]", "ColBERT memory backend"),
        (
            "zeus_apple_silicon",
            "openjarvis[energy-apple]",
            "Apple Silicon energy monitoring",
        ),
        ("apple_fm_sdk", "openjarvis[afm]", "Apple Foundation Models (AFM 3)"),
    ]
    for pkg, install_hint, description in optional_packages:
        try:
            __import__(pkg)
            results.append(CheckResult(f"Optional: {description}", "ok", "Installed"))
        except Exception:
            results.append(
                CheckResult(
                    f"Optional: {description}",
                    "warn",
                    f"Not installed ({install_hint})",
                )
            )
    return results


def _check_speech_backend() -> CheckResult:
    """Check whether the configured speech backend can load."""
    try:
        from ultron.speech._discovery import get_speech_backend

        config = _get_config()
        backend = get_speech_backend(config)
        if backend is None:
            return CheckResult(
                "Speech backend",
                "warn",
                "Not configured",
                details="Install desktop dependencies with `uv sync --extra desktop`.",
            )

        if backend.health():
            return CheckResult(
                "Speech backend",
                "ok",
                f"{backend.backend_id} ready",
            )

        details = None
        last_error = getattr(backend, "last_error", None)
        if callable(last_error):
            details = last_error()
        return CheckResult(
            "Speech backend",
            "warn",
            f"{backend.backend_id} unavailable",
            details=details
            or "Install desktop dependencies with `uv sync --extra desktop`.",
        )
    except Exception as exc:
        return CheckResult(
            "Speech backend",
            "warn",
            f"Could not check: {exc}",
        )


def _check_cloud_brain(*, probe_remote: bool = False) -> CheckResult:
    """Can Ultron's cloud brain be reached the way this shell is set up?

    Says only whether a key is there, never the key.
    """
    import httpx

    try:
        from ultron.server import ultron_brain
        from ultron.server.cloud_router import _load_keys

        # "Start Ultron.cmd" loads cloud-keys.env; a plain shell has not.
        env = {**_load_keys(), **{k: v for k, v in os.environ.items() if v}}
        name = env.get("ULTRON_PROVIDER", "").strip().lower()
        if name in ultron_brain.PROVIDERS:
            _, key_name, model = ultron_brain.PROVIDERS[name]
            if not env.get(key_name, "").strip():
                return CheckResult(
                    "Cloud brain", "warn", f"{name}: {key_name} is not set"
                )
            model = env.get("ULTRON_BRAIN_MODEL", "").strip() or model
            return CheckResult("Cloud brain", "ok", f"{name} ({model}), key set")
        url = env.get("OMNIROUTE_URL", "").strip().rstrip("/").removesuffix("/v1")
        url = url or ultron_brain.OMNIROUTE
        if not probe_remote and not endpoint_is_loopback(url):
            return CheckResult(
                "Cloud brain",
                "warn",
                "OmniRoute is on another device, not contacted",
                details="Use --probe-remote to check it.",
            )
        key = env.get("OMNIROUTE_API_KEY", "").strip()
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        reply = httpx.get(f"{url}/v1/models", headers=headers, timeout=3)
        if reply.status_code >= 400:
            return CheckResult(
                "Cloud brain", "warn", f"OmniRoute answers {reply.status_code}"
            )
        return CheckResult("Cloud brain", "ok", "OmniRoute answers")
    except httpx.HTTPError:
        return CheckResult(
            "Cloud brain",
            "warn",
            "OmniRoute does not answer",
            details="Start OmniRoute, or set ULTRON_PROVIDER and its key.",
        )
    except Exception as exc:
        return CheckResult("Cloud brain", "warn", f"Could not check: {exc}")


def _check_microphone() -> CheckResult:
    """Is there a microphone to hear the wake word with?"""
    try:
        import sounddevice as sd

        return CheckResult("Microphone", "ok", sd.query_devices(kind="input")["name"])
    except Exception as exc:
        return CheckResult(
            "Microphone",
            "warn",
            "No input device found",
            details=str(exc) or None,
        )


def _keys_env() -> Dict[str, str]:
    """cloud-keys.env values, with the process environment winning."""
    try:
        from ultron import first_run

        merged = dict(first_run.read_keys())
    except Exception:
        merged = {}
    for k, v in os.environ.items():
        if v:
            merged[k] = v
    return merged


def _check_provider_keys() -> CheckResult:
    """Is the configured cloud provider usable (provider known, key present)?"""
    from ultron.server.ultron_brain import PROVIDERS

    keys = _keys_env()
    provider = keys.get("ULTRON_PROVIDER", "").strip().lower()
    setup = "Start Ultron.cmd --setup"
    if not provider:
        return CheckResult(
            "Cloud provider",
            "ok",
            "Not set (local-only / OmniRoute auto)",
            fix=None,
        )
    if provider not in PROVIDERS:
        known = ", ".join(sorted(PROVIDERS))
        return CheckResult(
            "Cloud provider",
            "fail",
            f"Unknown ULTRON_PROVIDER '{provider}'",
            details=f"Known providers: {known}",
            fix=f"{setup} (choose a provider), or set ULTRON_PROVIDER= in "
            "~/.openjarvis/cloud-keys.env for local-only",
        )
    _, key_name, default_model = PROVIDERS[provider]
    key = keys.get(key_name, "").strip()
    if not key:
        return CheckResult(
            "Cloud provider",
            "fail",
            f"{provider} selected but {key_name} is empty",
            fix=f"Add {key_name}=... to ~/.openjarvis/cloud-keys.env, or clear "
            "ULTRON_PROVIDER for local-only",
        )
    if provider == "custom" and not keys.get("ULTRON_API_BASE", "").strip():
        return CheckResult(
            "Cloud provider",
            "fail",
            "custom provider selected but ULTRON_API_BASE is empty",
            fix=f"{setup} (enter the service URL ending in /v1), or clear "
            "ULTRON_PROVIDER for local-only",
        )
    model = os.environ.get("ULTRON_BRAIN_MODEL", "").strip() or default_model
    return CheckResult(
        "Cloud provider",
        "ok",
        f"{provider} ({model}) with {key_name} set",
    )


def _check_local_model_problems() -> List[CheckResult]:
    """Detect OLLAMA_HOST problems and local model resolution problems, with fixes."""
    from ultron import first_run

    results: List[CheckResult] = []
    raw_env = os.environ.get("OLLAMA_HOST")
    saved_host = first_run.read_keys().get("OLLAMA_HOST", "").strip()
    setup = first_run.SETUP_HINT

    # 1. Raw OLLAMA_HOST in the Windows/user environment (or cloud-keys.env) is not
    #    a client URL.
    for label, raw, source in (
        ("OLLAMA_HOST env", raw_env, "the Windows user environment"),
        ("OLLAMA_HOST in cloud-keys.env", saved_host, "cloud-keys.env"),
    ):
        if raw is None or raw == "":
            continue
        resolved = _resolve_ollama_host(raw)
        if raw.strip().rstrip("/") != resolved:
            if label.endswith("cloud-keys.env"):
                fix = (
                    f"ultron doctor --fix  (sets OLLAMA_HOST={resolved} in "
                    "~/.openjarvis/cloud-keys.env)"
                )
            else:
                # OLLAMA_HOST=0.0.0.0 in the Windows user environment is how a
                # machine shares Ollama with its network, so the fix is not to
                # rewrite it: Ultron normalizes the value itself, and the saved
                # client form is enough for every other key reader.
                fix = (
                    "ultron doctor --fix  (saves the client form in "
                    "~/.openjarvis/cloud-keys.env; the Windows variable is left as "
                    "it is)"
                )
            results.append(
                CheckResult(
                    label,
                    "warn",
                    f"'{raw}' is not a client address; Ultron uses {resolved}",
                    details="Ollama's own listen form (0.0.0.0) breaks clients on "
                    f"Windows. Set in {source}; Ultron normalizes it, but other tools "
                    "may not.",
                    fix=fix,
                )
            )
        else:
            results.append(CheckResult(label, "ok", raw))

    # 2. Ollama reachable at the resolved address.
    url = first_run.ollama_url(raw_env or saved_host or None)
    models = first_run.ollama_models(url)
    if models is None:
        results.append(
            CheckResult(
                "Local Ollama",
                "warn",
                f"Unreachable at {url}",
                details="No local answers / screen reading until Ollama is running.",
                fix=f"start Ollama (https://ollama.com/download), or set "
                "OLLAMA_HOST=http://<host>:11434 in "
                f"~/.openjarvis/cloud-keys.env; then: {setup}",
            )
        )
        return results
    results.append(
        CheckResult(
            "Local Ollama", "ok", f"Reachable at {url} ({len(models)} model(s))"
        )
    )
    if not models:
        results.append(
            CheckResult(
                "Local Ollama models",
                "warn",
                "No models installed",
                fix=f"ollama pull {first_run.DEFAULT_LOCAL_MODEL}",
            )
        )
        return results

    # 3. Selected local model(s) are actually installed.
    keys = _keys_env()
    chat = keys.get("OMNIROUTE_LOCAL_FALLBACK", "").strip()
    vision = keys.get("ULTRON_VISION_MODEL", "").strip()
    for label, wanted in (("Local chat model", chat), ("Vision model", vision)):
        if not wanted:
            continue
        if first_run.has_model(models, wanted):
            results.append(CheckResult(label, "ok", wanted))
        else:
            results.append(
                CheckResult(
                    label,
                    "warn",
                    f"'{wanted}' is not installed in Ollama at {url}",
                    details="Installed: " + ", ".join(models[:10]),
                    fix=f"ultron doctor --try  (or: ollama pull {wanted}, or set "
                    "OMNIROUTE_LOCAL_FALLBACK=<installed model> in "
                    "~/.openjarvis/cloud-keys.env)",
                )
            )
    return results


def _check_security_profile() -> CheckResult:
    """Check if a security profile is configured."""
    try:
        from ultron.core.config import load_config

        config = load_config()
        if config.security.profile:
            return CheckResult(
                name="Security profile",
                status="ok",
                message=f"Profile '{config.security.profile}' active",
            )
        return CheckResult(
            name="Security profile",
            status="warn",
            message="No security profile set",
            details="Recommended: add security.profile = 'personal' to config.toml",
        )
    except Exception as exc:
        return CheckResult(
            name="Security profile",
            status="fail",
            message=f"Could not check: {exc}",
        )


def _check_nodejs() -> CheckResult:
    """Check Node.js version for Node-backed integrations."""
    node_path = shutil.which("node")
    if not node_path:
        return CheckResult(
            "Node.js",
            "warn",
            "Not found",
            details=(
                "Node.js 22+ is required for ClaudeCodeAgent and the "
                "WhatsApp Baileys channel bridge."
            ),
        )
    try:
        result = subprocess.run(
            ["node", "--version"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        version_str = result.stdout.strip()
        # Parse "v22.1.0" -> (22, 1, 0)
        parts = version_str.lstrip("v").split(".")
        major = int(parts[0])
        if major >= 22:
            return CheckResult("Node.js", "ok", version_str)
        return CheckResult(
            "Node.js",
            "warn",
            f"{version_str} (requires >= v22)",
            details=(
                "Upgrade Node.js for ClaudeCodeAgent and WhatsApp Baileys support."
            ),
        )
    except Exception as exc:
        return CheckResult("Node.js", "warn", f"Error checking version: {exc}")


# -- Main command -------------------------------------------------------------

_STATUS_ICONS = {
    "ok": "[green]\u2713[/green]",
    "info": "[blue]i[/blue]",
    "warn": "[yellow]![/yellow]",
    "fail": "[red]\u2717[/red]",
}


def _run_all_checks(*, probe_remote: bool = False) -> List[CheckResult]:
    """Run all diagnostic checks and return results."""
    checks: List[CheckResult] = []
    checks.append(_check_python_version())
    checks.append(_check_config_exists())
    checks.append(_check_config_parses())
    engine_probes = _probe_engines(probe_remote=probe_remote)
    try:
        checks.extend(_check_engines(engine_probes))
        checks.extend(_check_models(engine_probes))
        checks.append(_check_default_model(engine_probes))
    finally:
        for probe in engine_probes.values():
            if probe.engine is not None:
                try:
                    probe.engine.close()
                except Exception:
                    pass
    checks.extend(_check_optional_deps())
    checks.append(_check_speech_backend())
    checks.append(_check_microphone())
    checks.append(_check_cloud_brain(probe_remote=probe_remote))
    checks.append(_check_nodejs())
    checks.append(_check_security_profile())
    checks.append(_check_provider_keys())
    checks.extend(_check_local_model_problems())
    return checks


def _resolved_local_model(config: Any) -> str:
    """The local model Ultron would use right now (installed Ollama preferred)."""
    from ultron import first_run

    keys = _keys_env()
    url = first_run.ollama_url(keys.get("OLLAMA_HOST") or None)
    models = first_run.ollama_models(url) or []
    preferred = keys.get("OMNIROUTE_LOCAL_FALLBACK", "").strip()
    if preferred and first_run.has_model(models, preferred):
        return preferred
    vision = keys.get("ULTRON_VISION_MODEL", "").strip()
    if vision and first_run.has_model(models, vision):
        return vision
    if not models:
        return preferred or first_run.DEFAULT_LOCAL_MODEL
    chat = _chat_models(models, _model_capabilities(url))
    # Nothing can hold a conversation here, so the first model is the least bad guess:
    # the checks above report the gap either way.
    return (chat or models)[0]


def _try_local(
    model: str, prompt: str = "Say OK in one word.", url: Optional[str] = None
) -> tuple[bool, str]:
    """Send a tiny prompt to the local Ollama model; (ok, answer or error)."""
    from ultron import first_run

    url = url or first_run.ollama_url(_keys_env().get("OLLAMA_HOST") or None)
    try:
        r = httpx.post(
            f"{url}/api/chat",
            json={
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "think": False,
                "options": {"num_ctx": 2048, "num_predict": 40},
            },
            timeout=httpx.Timeout(90, connect=3.0),
        )
        r.raise_for_status()
        content = (r.json().get("message") or {}).get("content") or ""
        return True, content.strip()
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


def _try_cloud(prompt: str = "Say OK in one word.") -> tuple[bool, str]:
    """Send a tiny prompt to the configured cloud brain; (ok, answer or error)."""
    try:
        from ultron.server import ultron_brain as brain

        url, headers, model = brain._endpoint(brain.CLOUD_MODEL)
        body: Dict[str, Any] = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 40,
            "stream": False,
        }
        if headers:
            body.pop("reasoning_effort", None)
        else:
            body["reasoning_effort"] = "none"
        r = httpx.post(
            url, json=body, headers=headers, timeout=httpx.Timeout(60, connect=3.0)
        )
        r.raise_for_status()
        data = r.json()
        content = ((data.get("choices") or [{}])[0].get("message") or {}).get(
            "content"
        ) or ""
        return True, content.strip()
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


def _save_local_chat_model(model: str) -> None:
    """Persist OMNIROUTE_LOCAL_FALLBACK in cloud-keys.env (keeping every other key)."""
    from ultron import first_run

    keys = first_run.read_keys()
    keys["OMNIROUTE_LOCAL_FALLBACK"] = model
    first_run.write_keys(keys)


def _try_section(
    ask=None,
    *,
    auto_fix: bool = False,
    console: Optional[Console] = None,
) -> List[CheckResult]:
    """Interactive 'try it out': prompt the resolved local/cloud model, show the
    answer, and on failure offer to switch the local model to an installed one.

    With *auto_fix* the first installed model is switched to without asking.
    """
    from ultron import first_run

    results: List[CheckResult] = []
    url = first_run.ollama_url(_keys_env().get("OLLAMA_HOST") or None)
    installed = _chat_models(
        first_run.ollama_models(url) or [], _model_capabilities(url)
    )
    chat = _resolved_local_model(_get_config())
    out = console or Console()
    say = out.print

    say("")
    say("[bold]Try it out[/bold]")
    say(f"  Local model: {chat} (installed: {', '.join(installed) or 'none'})")

    ok, answer = _try_local(chat)
    if ok:
        results.append(
            CheckResult("Local model test", "ok", answer[:120] or "(empty answer)")
        )
        say(f"  [green]✓[/green] {chat} answered: {answer[:120]}")
    else:
        results.append(CheckResult("Local model test", "fail", answer[:160]))
        say(f"  [red]✗[/red] {chat} failed: {answer[:160]}")
        if installed:
            say("  Installed models you can switch to:")
            for i, m in enumerate(installed, 1):
                say(f"    {i}) {m}")
            choice = ""
            if auto_fix:
                choice = "1"
            elif ask is not None:
                choice = ask("  Pick a model number to switch to (Enter to skip): ")
            choice = (choice or "").strip()
            if choice.isdigit() and 1 <= int(choice) <= len(installed):
                new_model = installed[int(choice) - 1]
                _save_local_chat_model(new_model)
                ok2, answer2 = _try_local(new_model)
                if ok2:
                    results.append(
                        CheckResult(
                            "Local model test",
                            "ok",
                            f"Switched OMNIROUTE_LOCAL_FALLBACK to {new_model}: "
                            f"{answer2[:120]}",
                        )
                    )
                    say(
                        f"  [green]✓[/green] Switched to {new_model}; answered: "
                        f"{answer2[:120]}"
                    )
                    say("  Restart Ultron to use it: Start Ultron.cmd")
                else:
                    results.append(
                        CheckResult(
                            "Local model test", "fail", f"{new_model}: {answer2[:160]}"
                        )
                    )
                    say(f"  [red]✗[/red] {new_model} failed: {answer2[:160]}")

    provider = os.environ.get("ULTRON_PROVIDER", "").strip().lower()
    if provider:
        say(f"  Cloud model: ULTRON_PROVIDER={provider}")
        ok_c, answer_c = _try_cloud()
        if ok_c:
            results.append(
                CheckResult(
                    "Cloud model test", "ok", answer_c[:120] or "(empty answer)"
                )
            )
            say(f"  [green]✓[/green] Cloud answered: {answer_c[:120]}")
        else:
            results.append(CheckResult("Cloud model test", "warn", answer_c[:160]))
            say(f"  [yellow]![/yellow] Cloud failed: {answer_c[:160]}")
            say(
                "    Ultron falls back to the local model automatically when cloud "
                "fails."
            )
    return results


def _model_capabilities(url: str) -> Dict[str, List[str]]:
    """What each model in this Ollama can do ('completion', 'embedding', 'vision'), as
    far as this Ollama reports it: {} when it says nothing or nothing answers."""
    try:
        r = httpx.get(f"{url}/api/tags", timeout=3)
        r.raise_for_status()
        return {
            m.get("name", ""): list(m.get("capabilities") or [])
            for m in r.json().get("models", [])
        }
    except (httpx.HTTPError, ValueError, AttributeError, TypeError):
        return {}


def _chat_models(models: List[str], caps: Dict[str, List[str]]) -> List[str]:
    """The installed models that can hold a conversation: every model whose reported
    capabilities allow 'completion', or whose capabilities are not reported at all.

    An empty list counts as not reported: ``_model_capabilities`` yields ``[]`` for a
    model whose entry carries no ``capabilities`` key (an older Ollama does not send
    one at all), and treating that as "reports nothing" left every such model out."""
    return [name for name in models if not caps.get(name) or "completion" in caps[name]]


def _resolve_ollama_host(raw: str) -> str:
    """The address to call for a configured OLLAMA_HOST: a full one (with its own
    scheme, port or path) keeps its path, a bind address or short form ('0.0.0.0',
    'localhost:11434') becomes a client URL."""
    from ultron import first_run

    text = raw.strip().rstrip("/")
    if "://" in text and urlparse(text).hostname not in ("0.0.0.0", "::"):
        return text
    return first_run.ollama_url(text)


def _apply_fixes(checks: List[CheckResult]) -> List[CheckResult]:
    """Apply the concrete fixes doctor can do safely, and say what changed.

    Only touches:
      - OLLAMA_HOST with a non-client value (e.g. 0.0.0.0): saved as the
        resolved URL in ~/.openjarvis/cloud-keys.env. The Windows user
        environment keeps whatever it had.
      - A configured local chat model that isn't installed: switch
        OMNIROUTE_LOCAL_FALLBACK to an installed model.
    """
    from ultron import first_run

    applied: List[CheckResult] = []
    raw_env = os.environ.get("OLLAMA_HOST")
    names = {c.name for c in checks}
    keys = first_run.read_keys()
    saved_host = keys.get("OLLAMA_HOST", "").strip()
    if saved_host:
        resolved_saved = _resolve_ollama_host(saved_host)
        if saved_host.strip().rstrip("/") != resolved_saved:
            keys["OLLAMA_HOST"] = resolved_saved
            first_run.write_keys(keys)
            applied.append(
                CheckResult(
                    "OLLAMA_HOST in cloud-keys.env",
                    "ok",
                    f"Set to {resolved_saved} in cloud-keys.env",
                )
            )
    if raw_env is not None and "OLLAMA_HOST env" in names:
        resolved = _resolve_ollama_host(raw_env)
        if raw_env.strip().rstrip("/") != resolved:
            keys = first_run.read_keys()
            if keys.get("OLLAMA_HOST", "").strip().rstrip("/") != resolved:
                keys["OLLAMA_HOST"] = resolved
                first_run.write_keys(keys)
            # The process's own environment, not the Windows one: a bind address
            # there is a deliberate choice (it shares Ollama with the network) and
            # rewriting it from a diagnostic command would silently stop that.
            os.environ["OLLAMA_HOST"] = resolved
            applied.append(
                CheckResult(
                    "OLLAMA_HOST env",
                    "ok",
                    f"Saved {resolved} in cloud-keys.env; the Windows variable is "
                    "unchanged",
                )
            )

    keys = first_run.read_keys()
    url = first_run.ollama_url(keys.get("OLLAMA_HOST") or raw_env)
    models = _chat_models(first_run.ollama_models(url) or [], _model_capabilities(url))
    chat = keys.get("OMNIROUTE_LOCAL_FALLBACK", "").strip()
    if models and chat and not first_run.has_model(models, chat):
        new_model = models[0]
        keys["OMNIROUTE_LOCAL_FALLBACK"] = new_model
        first_run.write_keys(keys)
        os.environ["OMNIROUTE_LOCAL_FALLBACK"] = new_model
        applied.append(
            CheckResult(
                "Local chat model",
                "ok",
                f"Switched from '{chat}' to installed '{new_model}' "
                "(OMNIROUTE_LOCAL_FALLBACK)",
            )
        )
    return applied


def _results_to_dicts(checks: List[CheckResult]) -> List[Dict[str, Any]]:
    """Convert CheckResult list to JSON-serializable dicts."""
    return [asdict(c) for c in checks]


@click.command()
@click.option("--json", "as_json", is_flag=True, help="Output results as JSON.")
@click.option(
    "--probe-remote",
    is_flag=True,
    help="Also probe engines outside this device (including LAN endpoints).",
)
@click.option(
    "--try",
    "try_out",
    is_flag=True,
    help="Send a tiny prompt to the resolved local/cloud model and show the answer; "
    "on failure offer to switch to an installed local model.",
)
@click.option(
    "--fix",
    "fix_yes",
    is_flag=True,
    help="Apply the fixes doctor can do safely (OLLAMA_HOST, a local model that "
    "isn't installed) without asking; with --try, also switch the local model "
    "without asking.",
)
def doctor(as_json: bool, probe_remote: bool, try_out: bool, fix_yes: bool) -> None:
    """Run diagnostic checks on your Ultron installation."""
    checks = _run_all_checks(probe_remote=probe_remote)

    # --json is for a program reading the result: it prints the checks and nothing
    # else, so it never writes to a terminal (`console` is the silent one). A fix
    # still runs first, or the checks would describe a state already replaced.
    console = Console(stderr=True) if as_json else Console()

    if fix_yes:
        applied = _apply_fixes(checks)
        for fixed in applied:
            icon = _STATUS_ICONS.get(fixed.status, "?")
            console.print(f"  {icon} {fixed.name}: {fixed.message}")
        if applied:
            console.print("  Re-checking after fixes...")
            console.print()
            checks = _run_all_checks(probe_remote=probe_remote)

    if as_json and not try_out:
        click.echo(json.dumps(_results_to_dicts(checks), indent=2))
        return

    console.print()
    console.print("[bold]Ultron Doctor[/bold]")
    console.print()

    table = Table(show_header=True, header_style="bold")
    table.add_column("Status", width=3, justify="center")
    table.add_column("Check")
    table.add_column("Result")

    for check in checks:
        icon = _STATUS_ICONS.get(check.status, "?")
        message = check.message
        if check.details:
            message += f"\n  [dim]{check.details}[/dim]"
        if check.fix:
            message += f"\n  [cyan]Fix:[/cyan] {check.fix}"
        table.add_row(icon, check.name, message)

    console.print(table)

    if try_out:
        interactive = (
            sys.stdin is not None and getattr(sys.stdin, "isatty", lambda: False)()
        )
        try_checks = _try_section(
            ask=input if interactive and not fix_yes else None,
            auto_fix=fix_yes,
            console=console,
        )
        if as_json:
            click.echo(json.dumps(_results_to_dicts(checks + try_checks), indent=2))
            return

    ok_count = sum(1 for c in checks if c.status == "ok")
    warn_count = sum(1 for c in checks if c.status == "warn")
    fail_count = sum(1 for c in checks if c.status == "fail")
    console.print()
    console.print(f"  {ok_count} passed, {warn_count} warnings, {fail_count} failures")
    console.print()

    # Background tasks section
    from ultron.cli._bg_state import get_status
    from ultron.core.paths import get_config_dir

    scripts_dir = get_config_dir() / ".scripts"
    console.print("[bold]Background tasks[/bold]")
    bg = get_status()
    bg_failed = False

    if bg.rust_extension == "ready":
        console.print("  [green]✓[/green] Rust extension: ready")
    elif bg.rust_extension == "failed":
        console.print(f"  [red]✗[/red] Rust extension: failed — {bg.rust_error[:80]}")
        console.print(
            f"    retry: {scripts_dir}/install-rust.sh && "
            f"{scripts_dir}/build-extension.sh"
        )
        bg_failed = True
    else:
        console.print(
            "  [yellow]…[/yellow] Rust extension: building (run in background)"
        )

    if not bg.models:
        console.print("  [dim]no model downloads tracked[/dim]")
    for model_id, state in bg.models.items():
        if state == "ready":
            console.print(f"  [green]✓[/green] {model_id}: ready")
        elif state == "failed":
            console.print(f"  [red]✗[/red] {model_id}: failed")
            console.print(f"    retry: {scripts_dir}/pull-model.sh {model_id}")
            bg_failed = True
        else:
            console.print(f"  [yellow]…[/yellow] {model_id}: downloading")

    if bg_failed:
        raise click.exceptions.Exit(code=1)
