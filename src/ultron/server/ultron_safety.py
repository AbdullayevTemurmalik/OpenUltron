"""Ultron data-leak guard and action log.

redact() runs on every tool result before it reaches the cloud model, and on
everything written to the action log. It hides API keys, tokens, private keys,
card numbers, OTP / verification codes and "password: ..." style values, plus
the exact values of this PC's own secret environment variables (OWASP LLM02
sensitive information disclosure). ponytail: pattern-based, so an unusual
secret format can slip through; the fixed value list covers our own keys.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
import time
from typing import Any

from ultron.core.paths import get_config_dir

HIDDEN = "[hidden]"

_PATTERNS = [
    re.compile(
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(-----END [A-Z ]*PRIVATE KEY-----|$)",
        re.S,
    ),
    re.compile(
        r"\b(?:sk|rk|pk)-[A-Za-z0-9_-]{16,}"
    ),  # OpenAI / OpenRouter / Stripe style
    re.compile(r"\bnvapi-[A-Za-z0-9_-]{20,}"),
    re.compile(r"\brm-[A-Za-z0-9_-]{16,}"),
    re.compile(r"\b(?:ghp|gho|ghu|ghs|github_pat)_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    re.compile(r"\bxox[abpr]-[A-Za-z0-9-]{10,}"),
    re.compile(r"\b\d{8,10}:AA[A-Za-z0-9_-]{30,}"),  # Telegram bot token
    re.compile(
        r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"
    ),  # JWT
]
# "password: hunter2", "PIN is 4821", "api key = abc..."
_LABELLED = re.compile(
    r"(?i)\b(password|passcode|passwd|pwd|pin|cvv|cvc|secret|api[ _-]?key|access[ _-]?token|auth[ _-]?token)"
    r"(\s*(?:is|:|=|-)\s*)([^\s&]+)"
)
# "Your OTP is 482913", "verification code: 5521"
_OTP = re.compile(
    r"(?i)\b(otp|one[- ]time|verification|security|login|sign[- ]?in|auth\w*|confirmation)\b"
    r"([^.\n\d]{0,40}?)\b(\d{4,8})\b"
)
_CARD = re.compile(r"\b(?:\d[ -]?){12,18}\d\b")


def _luhn(digits: str) -> bool:
    total, alt = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if alt:
            d = d * 2 - 9 if d > 4 else d * 2
        total, alt = total + d, not alt
    return total % 10 == 0


# A name part (env var, env-file line, JSON field, query param) that makes its value
# secret. These are matched as whole parts, never as substrings: "monkey", "author",
# "keyboard" and "primary_key" contain KEY, AUTH or KEY but name no secret.
_STRONG_PARTS = frozenset(
    {
        "PASSWORD",
        "PASSWD",
        "PASSPHRASE",
        "PASSCODE",
        "SECRET",
        "SECRETS",
        "TOKEN",
        "CREDENTIAL",
        "CREDENTIALS",
        "AUTHORIZATION",
        "BEARER",
        "ICS",  # a calendar's private address
        "APIKEY",
    }
)
# "KEY" alone is too weak (primary_key, sort_key); with one of these in front it is
# not (API_KEY, SECRET_KEY, ACCESS_KEY).
_KEY_QUALIFIERS = frozenset(
    {
        "API",
        "SECRET",
        "PRIVATE",
        "ACCESS",
        "CLIENT",
        "SIGNING",
        "ENCRYPTION",
        "MASTER",
        "AUTH",
        "ACCOUNT",
    }
)
_NAME_SPLIT = re.compile(r"[^A-Za-z0-9]+|(?<=[a-z])(?=[A-Z])")


def _name_parts(name: str) -> list[str]:
    """OPENAI_API_KEY -> [OPENAI, API, KEY]; connect.sid -> [CONNECT, SID]."""
    return [p.upper() for p in _NAME_SPLIT.split(name or "") if p]


def _name_is_secret(name: str) -> bool:
    """Whether *name* names a secret, by whole parts only."""
    parts = _name_parts(name)
    if any(p in _STRONG_PARTS for p in parts):
        return True
    for i, part in enumerate(parts):
        if part == "KEY" and i and parts[i - 1] in _KEY_QUALIFIERS:
            return True
        if part in ("ID", "COOKIE", "SESSION") and i and parts[i - 1] == "SESSION":
            return True  # SESSION_ID, SESSION_COOKIE
    return False


# Environment variables and cloud-keys.env lines are matched on their exact value, so a
# wide word list hides almost nothing by accident: OPENAI_KEY, HF_KEY and PGPASSWORD
# name a secret even though KEY and PASSWORD are not the whole of a part. Text keeps
# the strict whole-part rule above, where "monkey" and "author" appear.
_WIDE_WORDS = ("KEY", "TOKEN", "PASSWORD", "SECRET", "_ICS")  # _ICS: calendar address


def _name_names_a_secret(name: str) -> bool:
    """Whether an env-var or env-file *name* names a secret, main's wide rule."""
    upper = (name or "").upper()
    return any(word in upper for word in _WIDE_WORDS)


# JSON / env-file / query names that are secret when their value looks like one.
_JSON_SECRET = re.compile(
    r"(?i)(\"[A-Za-z0-9_.-]*(?:api[_-]?key|access[_-]?token|refresh[_-]?token|"
    r"auth[_-]?token|id[_-]?token|launch[_-]?token|session[_-]?id|sessionid|"
    r"session[_-]?token|secret|password|passwd|cookie|set-cookie|bearer|token|"
    r"authorization)\"\s*:\s*\")((?:\\.|[^\"\\]){4,})(\")"
)
# KEY=value lines (env files, logs). Parsed, not matched: the pattern that did this
# had an open-ended ``[A-Za-z0-9_.-]*`` on both sides of the word, so a line of
# "KEYa" repeated made it try every split (a 40 KB line took 7.4 s, 4x per doubling).
_ENV_LINE = re.compile(r"^([ \t]*(?:export[ \t]+)?)([A-Za-z0-9_.-]+)([ \t]*=)(.*)$")
# Cookie / Set-Cookie headers and common session cookie pairs.
_COOKIE_HEADER = re.compile(r"(?im)^([ \t]*(?:set-)?cookie[ \t]*:[ \t]*).*$")
# Session cookie pairs outside a Cookie: header. The names stay (xs and sid are real
# Google cookies and a test pins xs=abc123def456), but the value must look like a
# cookie, not a number or a literal: "s = 5" and "xs = [1,2,3]" keep their values.
_COOKIE_PAIR = re.compile(
    r"(?i)\b(sessionid|session_id|sid|hsid|ssid|apisid|sapisid|__secure-[a-z0-9_-]+|"
    r"xs|s|nid|launch_token|connect\.sid|csrf_token|csrftoken|_gh_sess|"
    r"__requestverificationtoken)(\s*=\s*)([^;&\s\"']+)"
)
_COOKIE_TOKEN = re.compile(r"^[A-Za-z0-9._~+/=-]+$")


def _is_cookie_value(value: str) -> bool:
    """A cookie's value is a token with letters and digits, or long and opaque.

    "5", "-1", "[1,2,3]" and "US" are values of variables, not of cookies; without
    this, "s = 5" and "xs = [1,2,3]" lost their values to a short cookie name.
    """
    if not _COOKIE_TOKEN.match(value):
        return False
    has_digit = any(ch.isdigit() for ch in value)
    has_alpha = any(ch.isalpha() for ch in value)
    return (has_digit and has_alpha) or len(value) >= 16


# "Bearer <token>" and Authorization headers. "bearer certificates are bonds" must
# stay readable, so the value has to look like a credential, not just be long.
_BEARER = re.compile(r"(?i)\b(bearer[ \t]+)([A-Za-z0-9._~+/=-]{8,})")
_AUTH_HEADER = re.compile(r"(?im)^([ \t]*authorization[ \t]*:[ \t]*)(.+)$")
# URL query params that are secret.
_QUERY_PARAM = re.compile(
    r"(?i)([?&](?:access_token|refresh_token|id_token|api_key|apikey|key|token|"
    r"password|passwd|secret|session|sessionid|auth|authorization|cookie)=)([^&#\s]+)"
)


def _env_secrets() -> list[str]:
    return sorted(
        {
            v.strip()
            for k, v in os.environ.items()
            if _name_names_a_secret(k) and len(v.strip()) >= 8
        },
        key=len,
        reverse=True,
    )


_FILE_SECRETS_CACHE: dict[str, Any] = {"path": None, "stamp": None, "values": []}


def _file_secrets() -> list[str]:
    """Secret values stored in Ultron's keys file (cloud-keys.env).

    Values in that file are NOT necessarily in os.environ (e.g. a HUD read of the
    file, or a key saved for a provider that isn't active), so they must be hidden
    explicitly. Cached by (path, mtime) so redact() stays cheap.
    """
    try:
        from ultron.core.paths import get_config_dir as _cfg

        path = _cfg() / "cloud-keys.env"
        try:
            mtime = path.stat().st_mtime
        except OSError:
            return []
        if (
            _FILE_SECRETS_CACHE["path"] == path
            and _FILE_SECRETS_CACHE["stamp"] == mtime
        ):
            return list(_FILE_SECRETS_CACHE["values"])
        values: list[str] = []
        try:
            text = path.read_text(encoding="utf-8-sig")
        except OSError:
            text = ""
        for raw in text.splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            v = v.strip().strip("\"'")
            if _name_names_a_secret(k) and len(v) >= 8:
                values.append(v)
        values = sorted(set(values), key=len, reverse=True)
        _FILE_SECRETS_CACHE.update(path=path, stamp=mtime, values=values)
        return list(values)
    except Exception:
        return []


def _redact_lines(text: str) -> str:
    """Per-line KEY=value redaction: keep the key, hide the value, when the key
    names a secret. One pass with no backtracking, so a long line is linear."""
    if "=" not in text:
        return text
    out: list[str] = []
    for line in text.split("\n"):
        m = _ENV_LINE.match(line)
        if m and _name_is_secret(m.group(2)):
            out.append(f"{m.group(1)}{m.group(2)}{m.group(3)}{HIDDEN}")
        else:
            out.append(line)
    return "\n".join(out)


def _looks_like_credential(value: str) -> bool:
    """A token, not a word: a digit, mixed case, or long enough to be nothing else.

    "certificates" and "abcdefghijkl" are words; "abc123def456ghi" and "sk-live-..."
    are not. Used where the name cannot give the answer away.
    """
    if any(ch.isdigit() for ch in value):
        return True
    if value != value.lower() and value != value.upper():
        return True
    return len(value) >= 32


def redact(text: str) -> str:
    if not text:
        return text
    for value in (*_env_secrets(), *_file_secrets()):
        text = text.replace(value, HIDDEN)
    for pat in _PATTERNS:
        text = pat.sub(HIDDEN, text)
    text = _JSON_SECRET.sub(lambda m: f"{m.group(1)}{HIDDEN}{m.group(3)}", text)
    text = _redact_lines(text)
    text = _COOKIE_HEADER.sub(lambda m: f"{m.group(1)}{HIDDEN}", text)
    text = _COOKIE_PAIR.sub(
        lambda m: (
            f"{m.group(1)}{m.group(2)}{HIDDEN}"
            if _is_cookie_value(m.group(3))
            else m.group(0)
        ),
        text,
    )
    text = _BEARER.sub(
        lambda m: (
            f"{m.group(1)}{HIDDEN}"
            if _looks_like_credential(m.group(2))
            else m.group(0)
        ),
        text,
    )
    text = _LABELLED.sub(lambda m: f"{m.group(1)}{m.group(2)}{HIDDEN}", text)
    text = _OTP.sub(lambda m: f"{m.group(1)}{m.group(2)}{HIDDEN}", text)
    # Authorization headers and URL query params run last: the labelled pattern
    # would otherwise eat "access_token=[hidden]" and everything after it.
    text = _AUTH_HEADER.sub(lambda m: f"{m.group(1)}{HIDDEN}", text)
    text = _QUERY_PARAM.sub(lambda m: f"{m.group(1)}{HIDDEN}", text)

    def card(m: re.Match[str]) -> str:
        digits = re.sub(r"\D", "", m.group(0))
        return HIDDEN if 13 <= len(digits) <= 19 and _luhn(digits) else m.group(0)

    return _CARD.sub(card, text)


def looks_secret(text: str) -> bool:
    return redact(text) != text


# -- action log ----------------------------------------------------------------

DB_PATH = get_config_dir() / "ultron.db"
_lock = threading.Lock()


def db() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS actions (ts REAL, channel TEXT, tool TEXT, args TEXT, result TEXT);
        CREATE TABLE IF NOT EXISTS memory (id INTEGER PRIMARY KEY, fact TEXT UNIQUE, ts REAL);
        CREATE TABLE IF NOT EXISTS reminders (id INTEGER PRIMARY KEY, due REAL, text TEXT, done INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT);
        """
    )
    return con


def log_action(channel: str, tool: str, args: Any, result: str) -> None:
    row = (
        time.time(),
        channel,
        tool,
        redact(json.dumps(args, ensure_ascii=False))[:500],
        redact(str(result))[:500],
    )
    with _lock, db() as con:
        con.execute("INSERT INTO actions VALUES (?,?,?,?,?)", row)
        # ponytail: keep the last 5000 rows; older ones are dropped.
        con.execute(
            "DELETE FROM actions WHERE rowid <= (SELECT MAX(rowid) - 5000 FROM actions)"
        )


def recent_actions(limit: int = 100) -> list[dict[str, Any]]:
    with _lock, db() as con:
        rows = con.execute(
            "SELECT ts, channel, tool, args, result FROM actions ORDER BY rowid DESC LIMIT ?",
            (max(1, min(limit, 500)),),
        ).fetchall()
    return [dict(zip(("ts", "channel", "tool", "args", "result"), r)) for r in rows]


if __name__ == "__main__":
    os.environ["DEMO_API_KEY"] = "zzzz-my-own-key-value-123"
    cases = {
        "key sk-or-v1-abcdefghijklmnopqrstuvwx end": "sk-or",
        "nvapi-AbCdEfGhIjKlMnOpQrStUvWx12": "nvapi",
        "bot 1234567890:AAHabcdefghijklmnopqrstuvwxyz0123456": "AAH",
        "Your OTP is 482913, valid 10 minutes": "482913",
        "verification code: 5521": "5521",
        "my password: hunter2!": "hunter2",
        "card 4111 1111 1111 1111 exp": "4111",
        "env zzzz-my-own-key-value-123 here": "zzzz",
    }
    for raw, gone in cases.items():
        out = redact(raw)
        assert gone not in out and HIDDEN in out, (raw, out)
    for safe in (
        "Meeting at 10:30 on 12 March 2026",
        "Order 1234567812345678 shipped",
        "It's 24 degrees in Pune",
    ):
        assert redact(safe) == safe, (safe, redact(safe))
    print("redaction ok")
