"""First-time setup for the Ultron desktop app, asked in the console.

Asks which AI Ultron should think with, its key, which Ollama and local models to
use (an Ollama already running here or on another PC works), and the optional
extras, then writes ~/.openjarvis/cloud-keys.env. Every question can be left
empty, and the whole setup can be skipped: the file is then written with empty
values, ready to fill in by hand. `Start Ultron.cmd --setup` asks again, keeping
what is already there as the defaults.

Keys are typed hidden, only ever shown masked, and never logged.
"""

from __future__ import annotations

import getpass
import json
import os
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import httpx

from ultron.core.paths import get_config_dir

Ask = Callable[[str], str]
Say = Callable[[str], None]

DEFAULT_LOCAL_MODEL = "qwen3.5:2b"  # small, runs on CPU, and can read images
DEFAULT_OLLAMA = "http://localhost:11434"
# Ollama's address, the model that answers locally, the model that reads the screen.
LOCAL_KEYS = ("OLLAMA_HOST", "OMNIROUTE_LOCAL_FALLBACK", "ULTRON_VISION_MODEL")
SETUP_HINT = "Start Ultron.cmd --setup"


def keys_file() -> Path:
    return get_config_dir() / "cloud-keys.env"


def config_file() -> Path:
    return get_config_dir() / "config.toml"


@dataclass(frozen=True)
class Choice:
    label: str
    provider: str = ""  # ULTRON_PROVIDER; "" = OmniRoute or local only
    url: str = ""  # where to get a key
    check: bool = True  # GET <base>/models with the key tells a bad key from a good one
    omniroute: bool = False


# Base URLs, key names and default models come from the brain (one source of truth).
CHOICES: tuple[Choice, ...] = (
    Choice("NVIDIA Nemotron (free, recommended)", "nvidia", "https://build.nvidia.com"),
    Choice("OpenRouter free models", "openrouter", "https://openrouter.ai/keys"),
    Choice("Google Gemini (free tier)", "gemini", "https://aistudio.google.com/apikey"),
    Choice("Z.ai GLM", "glm", "https://z.ai"),
    Choice("OpenAI (paid)", "openai", "https://platform.openai.com/api-keys"),
    Choice(
        "Anthropic Claude (paid)",
        "claude",
        "https://console.anthropic.com",
        check=False,  # its /models wants x-api-key, not the Bearer the brain sends
    ),
    Choice("DeepSeek (paid)", "deepseek", "https://platform.deepseek.com"),
    Choice("Another OpenAI-compatible service (Groq, Mistral, LM Studio...)", "custom"),
    Choice("OmniRoute: a local router across free models", omniroute=True),
    Choice("Local only: Ollama on this PC, no cloud"),
)

# What the file holds, in order: (key, question, secret). The provider block is
# filled from the AI choice; the rest are the optional extras.
PROVIDER_KEYS = ("ULTRON_PROVIDER", "ULTRON_API_BASE", "ULTRON_BRAIN_MODEL")
EXTRAS: tuple[tuple[str, str, bool], ...] = (
    ("ULTRON_CREATOR", "Your name (swapped in on this PC only, never sent out)", False),
    ("ULTRON_HOME_CITY", "Your city, for weather and the morning brief", False),
    ("TELEGRAM_BOT_TOKEN", "Telegram bot token, from @BotFather", True),
    ("GMAIL_ADDRESS", "Gmail address, to read mail and draft replies", False),
    ("GMAIL_APP_PASSWORD", "Gmail App password (not your real password)", True),
    ("GOOGLE_CALENDAR_ICS", 'Google Calendar "secret address in iCal format"', True),
)


def providers() -> dict[str, tuple[str, str, str]]:
    """The brain's table: name -> (base URL, key name, default model)."""
    from ultron.server.ultron_brain import PROVIDERS

    return PROVIDERS


def key_names() -> list[str]:
    return list(dict.fromkeys(k for _, k, _ in providers().values()))


# -- the keys file ------------------------------------------------------------------


def read_keys(path: Path | None = None) -> dict[str, str]:
    """KEY=value lines of the keys file ({} when it doesn't exist)."""
    path = path or keys_file()
    values: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError:
        return values
    for raw in text.splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            v = v.strip()
            if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
                v = v[1:-1]
            values[k.strip()] = v
    return values


def render(values: dict[str, str]) -> str:
    """The keys file: every known setting, empty ones included, so it can be edited
    by hand later. Settings this setup doesn't know about are kept at the end."""
    v = dict(values)
    lines = [
        "# Ultron's keys and settings. Read when Ultron starts: after editing, quit",
        "# Ultron (right-click the orb or tray icon > Quit) and start it again.",
        f"# Empty lines are ignored. To be asked again: {SETUP_HINT}",
        "",
        "# Which AI Ultron thinks with: nvidia, openrouter, gemini, glm, openai,",
        "# claude, deepseek or custom. Empty = OmniRoute if installed, else local.",
    ]
    lines += [f"{k}={v.pop(k, '')}" for k in PROVIDER_KEYS]
    lines += ["", "# Provider keys (only the one for your provider is needed)"]
    lines += [f"{k}={v.pop(k, '')}" for k in key_names()]
    lines += ["", "# Optional extras"]
    lines += [f"{k}={v.pop(k, '')}" for k, _, _ in EXTRAS]
    lines += [
        "",
        "# Local AI (Ollama): its address, the model that answers when the cloud",
        "# can't be reached (or always, with no provider), and the model that reads",
        "# your screen. Empty = http://localhost:11434 and qwen3.5:2b.",
    ]
    lines += [f"{k}={v.pop(k, '')}" for k in LOCAL_KEYS]
    if v:
        lines += ["", "# Other settings"] + [f"{k}={val}" for k, val in v.items()]
    return "\n".join(lines) + "\n"


def write_keys(values: dict[str, str], path: Path | None = None) -> Path:
    path = path or keys_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(render(values), encoding="utf-8")
    os.replace(tmp, path)  # never a half-written keys file
    return path


def mask(value: str, is_password: bool = False) -> str:
    """A secret as it may be shown, also in a screenshot of the setup window. Nothing
    of a password, token or private address; only the last 4 characters of a long key
    (enough to tell two keys apart), and nothing of a short one."""
    if not value:
        return "(not set)"
    if is_password or len(value) < 16:
        return "*" * 8
    return f"...{value[-4:]}"


def is_password_setting(name: str) -> bool:
    """Settings shown as nothing at all: everything secret except an API key."""
    return name.endswith(("_TOKEN", "_PASSWORD", "_ICS"))


# -- checks -------------------------------------------------------------------------


def check_key(base: str, key: str) -> bool | None:
    """True: the provider accepts the key. False: it refuses it. None: can't tell
    (offline, or the provider has no models list)."""
    try:
        r = httpx.get(
            f"{base.rstrip('/')}/models",
            headers={"Authorization": f"Bearer {key}"},
            timeout=8,
        )
    except httpx.HTTPError:
        return None
    if r.status_code in (401, 403):
        return False
    return True if r.is_success else None


@dataclass(frozen=True)
class LocalModel:
    name: str
    size_gb: float
    vision: bool | None  # can it read images? None: this Ollama doesn't say


def ollama_url(text: str | None = None) -> str:
    """A full Ollama address from what people type, or from OLLAMA_HOST when text is
    None: 'localhost', '192.168.1.20', ':11435' and '0.0.0.0:11434' (a server bind
    address, reached as localhost) all become http://host:port."""
    if text is None:
        text = os.environ.get("OLLAMA_HOST", "")
    raw = text.strip() or DEFAULT_OLLAMA
    if raw.startswith(":"):
        raw = "localhost" + raw
    if "://" not in raw:
        raw = f"http://{raw}"
    u = urlparse(raw)
    host = u.hostname or "localhost"
    if host in ("0.0.0.0", "::"):
        host = "localhost"
    if ":" in host:  # IPv6
        host = f"[{host}]"
    try:
        port = u.port or 11434
    except ValueError:
        port = 11434
    return f"{u.scheme}://{host}:{port}"


def ollama_host(text: str | None = None) -> str:
    """OLLAMA_HOST as an address to call. A full one (https, its own port or path) stays
    as it is; Ollama's short form ('0.0.0.0', 'localhost:11434') is completed.

    With *text* None the value comes from the OLLAMA_HOST environment variable;
    passing *text* resolves an explicit value (e.g. one saved in config.toml or
    cloud-keys.env) the same way."""
    raw = (os.environ.get("OLLAMA_HOST", "") if text is None else text or "").strip()
    raw = raw.rstrip("/")
    if "://" in raw and urlparse(raw).hostname not in ("0.0.0.0", "::"):
        return raw
    return ollama_url(raw)


def ollama_list(url: str | None = None) -> list[LocalModel] | None:
    """The models in an Ollama, or None when nothing answers there."""
    try:
        r = httpx.get(f"{ollama_url(url)}/api/tags", timeout=3)
        r.raise_for_status()
        found = []
        for m in r.json().get("models", []):
            caps = m.get("capabilities")
            found.append(
                LocalModel(
                    m.get("name", ""),
                    round((m.get("size") or 0) / 1e9, 1),
                    None if caps is None else "vision" in caps,
                )
            )
        return found
    except (httpx.HTTPError, ValueError, AttributeError, TypeError):
        return None


def ollama_models(url: str | None = None) -> list[str] | None:
    """Model names in an Ollama, or None when nothing answers there."""
    models = ollama_list(url)
    return None if models is None else [m.name for m in models]


def has_model(models: list[str], wanted: str) -> bool:
    wanted = wanted if ":" in wanted else f"{wanted}:latest"
    return wanted in models


def pull(url: str, model: str, say: Say) -> bool:
    """Download a model into the Ollama at url, showing progress. True when done.
    Through Ollama's API, so it works for an Ollama on another PC too."""
    shown = None
    try:
        with httpx.stream(
            "POST",
            f"{url}/api/pull",
            json={"model": model},
            timeout=httpx.Timeout(30, read=None),
        ) as r:
            r.raise_for_status()
            for raw in r.iter_lines():
                if not raw.strip():
                    continue
                d = json.loads(raw)
                if d.get("error"):
                    say(f"  [X] {d['error']}")
                    return False
                status = d.get("status", "")
                pct = (
                    (100 * d.get("completed", 0) // d["total"])
                    if d.get("total")
                    else -1
                )
                if (status, pct // 10) != shown:  # a line per status and each 10%
                    shown = (status, pct // 10)
                    say(f"  {status}" + (f" {pct}%" if pct >= 0 else ""))
                if status == "success":
                    return True
    except (httpx.HTTPError, ValueError) as e:
        say(f"  [X] The download failed: {e}")
    return False


def omniroute_installed() -> bool:
    appdata = os.environ.get("APPDATA")
    if appdata and (Path(appdata) / "npm" / "omniroute.cmd").exists():
        return True
    return shutil.which("omniroute") is not None


# -- the questions ------------------------------------------------------------------


class Skip(Exception):
    """The user chose to skip the setup."""


def _yes(ask: Ask, question: str, default: bool) -> bool:
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        a = ask(f"{question} {hint}: ").strip().lower()
        if not a:
            return default
        if a in ("y", "yes"):
            return True
        if a in ("n", "no"):
            return False


def _value(
    ask: Ask,
    secret: Ask,
    question: str,
    current: str,
    hidden: bool,
    is_password: bool = False,
) -> str:
    """One setting. Enter keeps the current value; '-' clears it. A hidden one is
    typed hidden and shown masked (as nothing at all when it is a password)."""
    if current:
        shown = mask(current, is_password) if hidden else current
        question += f" [Enter keeps {shown}, - clears]"
    else:
        question += " [Enter to skip]"
    a = (secret if hidden else ask)(f"{question}: ").strip()
    if a == "-":
        return ""
    return a or current


def _pick(ask: Ask, say: Say, current: str) -> Choice:
    say("")
    say("Which AI should Ultron think with?")
    for i, c in enumerate(CHOICES, 1):
        say(f"  {i:>2}) {c.label}")
    default = next(
        (i for i, c in enumerate(CHOICES, 1) if current and c.provider == current), 1
    )
    while True:
        a = ask(f"Choose 1-{len(CHOICES)} [{default}], or S to skip setup: ").strip()
        if a.lower() in ("s", "skip"):
            raise Skip
        n = int(a) if a.isdigit() else (default if not a else 0)
        if 1 <= n <= len(CHOICES):
            return CHOICES[n - 1]
        say(f"Please type a number from 1 to {len(CHOICES)}.")


def _ask_key(
    ask: Ask,
    secret: Ask,
    say: Say,
    choice: Choice,
    base: str,
    key_name: str,
    current: str,
) -> str:
    if choice.url:
        say(f"Get a key at {choice.url}")
    say("Typing is hidden. Paste with right-click or Ctrl+V, then press Enter.")
    while True:
        key = _value(ask, secret, f"{key_name}", current, hidden=True)
        if not key or key == current or not choice.check or not base:
            return key
        say("Checking the key...")
        ok = check_key(base, key)
        if ok:
            say("  [OK] The key works.")
            return key
        if ok is None:
            say("  [!] Couldn't check it (no internet, or the service didn't say).")
            say("      Saving it anyway.")
            return key
        say("  [X] The service refused this key.")
        if not _yes(ask, "Type it again?", True):
            return key


def _ai(ask: Ask, secret: Ask, say: Say, v: dict[str, str]) -> Choice:
    choice = _pick(ask, say, v.get("ULTRON_PROVIDER", ""))
    if not choice.provider:  # OmniRoute or local only: no provider settings
        for k in PROVIDER_KEYS:
            v[k] = ""
        if choice.omniroute:
            _omniroute(say)
        else:
            say("Ultron will think with a model in Ollama only: chosen next.")
        return choice
    base, key_name, default_model = providers()[choice.provider]
    v["ULTRON_PROVIDER"] = choice.provider
    if choice.provider == "custom":
        while True:
            base = _value(
                ask,
                secret,
                "Service URL, ending in /v1 (e.g. https://api.groq.com/openai/v1)",
                v.get("ULTRON_API_BASE", ""),
                hidden=False,
            )
            if base.startswith(("http://", "https://")) or not base:
                break
            say("It must start with http:// or https://")
        v["ULTRON_API_BASE"] = base
    else:
        v["ULTRON_API_BASE"] = ""
    v[key_name] = _ask_key(
        ask, secret, say, choice, base, key_name, v.get(key_name, "")
    )
    model_q = "Model to use"
    if default_model:
        model_q += f" (empty = {default_model})"
    # "ok" right after "[OK] The key works." is a reply, not a model (issue #302)
    replies = ("ok", "okay", "y", "yes")
    current = v.get("ULTRON_BRAIN_MODEL", "")
    if current == default_model or current.lower() in replies:
        current = ""
    model = _value(ask, secret, model_q, current, hidden=False)
    v["ULTRON_BRAIN_MODEL"] = "" if model.lower() in replies else model
    return choice


def _omniroute(say: Say) -> None:
    if omniroute_installed():
        say("OmniRoute is installed. Ultron starts it for you.")
    else:
        say("OmniRoute isn't installed yet. Until it is, Ultron answers locally.")
        say("  Install it:  npm install -g omniroute")
    say("  Then open http://127.0.0.1:20128, add your provider keys, and make a")
    say('  combo named exactly "ultron-free" (README, step 4).')
    cfg = config_file()
    if not cfg.exists():
        cfg.parent.mkdir(parents=True, exist_ok=True)
        cfg.write_text(
            '[intelligence]\ndefault_model = "ultron-free"\n', encoding="utf-8"
        )
        say(f"  Wrote {cfg}")


def _extras(ask: Ask, secret: Ask, say: Say, v: dict[str, str]) -> None:
    say("")
    if not _yes(
        ask, "Add optional extras now (name, city, Telegram, Gmail, Calendar)?", False
    ):
        return
    for key, question, hidden in EXTRAS:
        v[key] = _value(
            ask, secret, question, v.get(key, ""), hidden, is_password_setting(key)
        )


def _ollama_address(ask: Ask, say: Say, current: str) -> tuple[str, list | None]:
    """Ask where Ollama runs until one answers, or the user leaves it.
    ('', None) when skipped; (url, None) when kept although nothing answered."""
    say("Where does your Ollama run? E.g. localhost:11434, :11435 for another port,")
    say("or 192.168.1.20:11434 for another PC.")
    while True:
        a = ask("Ollama address [Enter to skip]: ").strip()
        if not a:
            return "", None
        url = ollama_url(a)
        models = ollama_list(url)
        if models is not None:
            say(f"  [OK] Found Ollama at {url} with {len(models)} model(s).")
            return url, models
        say(f"  [X] Nothing answered at {url}.")
        if not _yes(ask, "Try another address?", True):
            if _yes(ask, f"Save {url} anyway (for when it is running)?", False):
                return url, None
            return "", None


def _pick_model(
    ask: Ask,
    say: Say,
    url: str,
    models: list[LocalModel],
    current: str,
    vision: bool = False,
) -> str:
    """One model from this Ollama, by number; or a name to download. '' = none."""
    names = [m.name for m in models]
    shown = [m for m in models if m.vision is not False] if vision else list(models)
    for i, m in enumerate(shown, 1):
        tag = "  (can read images)" if m.vision else ""
        say(f"  {i:>2}) {m.name}  {m.size_gb} GB{tag}")
    if not has_model(names, DEFAULT_LOCAL_MODEL):
        say(
            f"   d) Download {DEFAULT_LOCAL_MODEL} (about 2 GB; small, can read images)"
        )
    say("   Or type another model's name to download it (see ollama.com/library).")
    default = next(
        (str(i) for i, m in enumerate(shown, 1) if current and m.name == current),
        "",
    ) or next(
        (
            str(i)
            for i, m in enumerate(shown, 1)
            if has_model([m.name], DEFAULT_LOCAL_MODEL)
        ),
        "",
    )
    if not default:
        default = "1" if shown else "d"
    while True:
        a = ask(f"Choose [{default}], or - for none: ").strip() or default
        if a == "-":
            return ""
        if a.isdigit() and 1 <= int(a) <= len(shown):
            return shown[int(a) - 1].name
        name = DEFAULT_LOCAL_MODEL if a.lower() == "d" else a
        if a.isdigit() or " " in name:
            say("Please type a number from the list, d, a model name, or -.")
            continue
        if has_model(names, name):
            return name
        if _yes(ask, f"Download {name} into the Ollama at {url} now?", True):
            say(f"Downloading {name}...")
            if pull(url, name, say):
                say(f"  [OK] {name} is ready.")
                return name
            say("  The download didn't finish. Pick again, or - for none.")
            continue
        return name  # saved by name; download it later with: ollama pull <name>


def _ollama(ask: Ask, say: Say, v: dict[str, str], local_only: bool) -> None:
    """Which Ollama (one already running here, another port, another PC) and which of
    its models answer and read the screen."""
    say("")
    say("-- Local AI (Ollama) --")
    if local_only:
        say("Ultron thinks with a model in Ollama, on your own hardware.")
    else:
        say("Used when the cloud can't be reached, and to read your screen privately.")
    url = ollama_url(v.get("OLLAMA_HOST") or None)
    models = ollama_list(url)
    if models is not None:
        say(f"Found Ollama at {url} with {len(models)} model(s).")
        if not _yes(ask, "Use this Ollama?", True):
            url, models = _ollama_address(ask, say, url)
    else:
        say(f"No Ollama answered at {url}.")
        say("(Not installed? Get it at https://ollama.com/download)")
        url, models = _ollama_address(ask, say, url)
    if not url:
        if local_only:
            say("[!] With no Ollama and no cloud AI, Ultron can only run instant")
            say("    commands (time, volume, apps). Run setup again to add one.")
        return
    v["OLLAMA_HOST"] = url
    if models is None:  # saved for later: its models can't be listed now
        say("Its models can't be listed now; run setup again once it is running.")
        return
    say("")
    say("Which model should answer" + (":" if local_only else " when offline:"))
    chat = _pick_model(
        ask, say, url, models, v.get("OMNIROUTE_LOCAL_FALLBACK") or DEFAULT_LOCAL_MODEL
    )
    v["OMNIROUTE_LOCAL_FALLBACK"] = chat
    models = ollama_list(url) or models  # a download added one
    picked = next((m for m in models if m.name == chat), None)
    if picked is not None and picked.vision:
        say(f"{chat} can read images, so it also reads your screen.")
        v["ULTRON_VISION_MODEL"] = chat
        return
    say("")
    say('Which model should read your screen ("what\'s on my screen")?')
    if not any(m.vision for m in models):
        say("None of your models can read images yet.")
    v["ULTRON_VISION_MODEL"] = _pick_model(
        ask,
        say,
        url,
        models,
        v.get("ULTRON_VISION_MODEL") or DEFAULT_LOCAL_MODEL,
        vision=True,
    )


def run(
    ask: Ask = input,
    secret: Ask = getpass.getpass,
    say: Say = print,
    first_time: bool = True,
) -> dict[str, str] | None:
    """Ask the setup questions. The settings to save, or None when skipped."""
    v = read_keys()
    say("")
    say("=" * 64)
    say("  Ultron setup" + ("" if not first_time else ": first start"))
    say("=" * 64)
    say("Ultron needs an AI to think with (most choices below are free), and can")
    say("use a few optional extras. Every question can be left empty.")
    say(f"You can come back to this any time with: {SETUP_HINT}")
    try:
        choice = _ai(ask, secret, say, v)
        _ollama(ask, say, v, local_only=not choice.provider and not choice.omniroute)
        _extras(ask, secret, say, v)
    except (Skip, KeyboardInterrupt, EOFError):
        say("")
        say("Setup skipped.")
        return None
    say("")
    say("Your settings:")
    for k in (*PROVIDER_KEYS, *key_names(), *LOCAL_KEYS, *(k for k, _, _ in EXTRAS)):
        if v.get(k):
            hidden = k.endswith("_KEY") or is_password_setting(k)
            say(f"  {k} = {mask(v[k], is_password_setting(k)) if hidden else v[k]}")
    try:
        if not _yes(ask, f"Save them to {keys_file()}?", True):
            say("Not saved.")
            return None
    except (KeyboardInterrupt, EOFError):
        return None
    return v


def ensure(force: bool = False, interactive: bool = True, say: Say = print) -> Path:
    """First start (no keys file), or force: ask the setup questions and save. Skipped
    on a first start, the file is still made, with empty values to fill in later."""
    path = keys_file()
    if path.exists() and not force:
        return path
    first = not path.exists()
    values = run(say=say, first_time=first) if interactive else None
    if values is not None:
        write_keys(values, path)
        say(f"[OK] Saved {path}")
    elif first:
        write_keys({}, path)
        say(f"Made {path} with empty values: fill it in, or run {SETUP_HINT}")
    return path
