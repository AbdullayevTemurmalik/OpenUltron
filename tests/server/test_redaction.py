"""Secret redaction tests: ultron_safety.redact() hides secrets from tool output."""

from __future__ import annotations

from pathlib import Path

import pytest

from ultron.server import ultron_safety
from ultron.server.ultron_safety import HIDDEN, looks_secret, redact


@pytest.fixture(autouse=True)
def _clear_cache() -> None:
    ultron_safety._FILE_SECRETS_CACHE.update(path=None, stamp=None, values=[])


class TestBasics:
    def test_empty_and_normal_text_unchanged(self) -> None:
        assert redact("") == ""
        assert redact("    ") == "    "
        assert (
            redact("Meeting at 10:30 on 12 March 2026")
            == "Meeting at 10:30 on 12 March 2026"
        )
        assert (
            redact("Order 1234567812345678 shipped") == "Order 1234567812345678 shipped"
        )
        assert looks_secret("Hello world") is False
        assert looks_secret("Bearer abcdefgh123") is True


class TestPatterns:
    def test_api_key_patterns(self) -> None:
        for raw, gone in [
            (
                "key sk-or-v1-abcdefghijklmnopqrstuvwx end",
                "sk-or-v1-abcdefghijklmnopqrstuvwx",
            ),
            ("nvapi-AbCdEfGhIjKlMnOpQrStUvWx12", "nvapi-AbCdEfGhIjKlMnOpQrStUvWx12"),
            (
                "bot 1234567890:AAHabcdefghijklmnopqrstuvwxyz0123456",
                "AAHabcdefghijklmnopqrstuvwxyz",
            ),
            (
                "ghp_abcdefghijklmnopqrstuvwxyz0123",
                "ghp_abcdefghijklmnopqrstuvwxyz0123",
            ),
            ("AKIAABCDEFGHIJKLMNOP", "AKIAABCDEFGHIJKLMNOP"),
        ]:
            out = redact(raw)
            assert gone not in out, out
            assert HIDDEN in out, out

    def test_labelled_and_otp(self) -> None:
        assert "hunter2" not in redact("my password: hunter2!")
        assert "482913" not in redact("Your OTP is 482913, valid 10 minutes")
        assert "5521" not in redact("verification code: 5521")


class TestBearer:
    def test_bearer_tokens(self) -> None:
        out = redact("Authorization: Bearer abc123def456ghi")
        assert "abc123def456ghi" not in out
        assert HIDDEN in out
        out2 = redact("Bearer abc123def456ghi")
        assert "abc123def456ghi" not in out2
        assert out2 == f"Bearer {HIDDEN}"

    def test_short_bearer_left_alone(self) -> None:
        assert redact("Bearer abc") == "Bearer abc"


class TestCookies:
    def test_cookie_headers_and_pairs(self) -> None:
        out = redact("Cookie: a=b; sessionid=abc123def456; c=d")
        assert "abc123def456" not in out
        assert out.startswith("Cookie: ")
        out2 = redact("Set-Cookie: SID=xyz789abc; Path=/; HttpOnly")
        assert "xyz789abc" not in out2
        out3 = redact("SAPISID=AbCdEfGh1234; HSID=Qwerty9876")
        assert "AbCdEfGh1234" not in out3
        assert "Qwerty9876" not in out3
        out4 = redact("xs=abc123def456")
        assert "abc123def456" not in out4


class TestJson:
    def test_json_secret_fields_redacted(self) -> None:
        text = (
            '{"api_key": "secret-val-123", "username": "admin", '
            '"launch_token": "token-12345"}'
        )
        out = redact(text)
        assert "secret-val-123" not in out
        assert "token-12345" not in out
        assert '"username": "admin"' in out
        assert HIDDEN in out

    def test_json_short_value_not_redacted(self) -> None:
        assert redact('{"api_key": "123"}') == '{"api_key": "123"}'

    def test_json_nested_and_escaped(self) -> None:
        text = '{"a": {"session": {"launch_token": "abc12345"}}, "password": "p\\"ass"}'
        out = redact(text)
        assert "abc12345" not in out
        assert 'p\\"ass' not in out


class TestEnvFileAndCloudKeys:
    def test_env_file_lines(self) -> None:
        out = redact(
            "OPENAI_API_KEY=sk-123456789\nULTRON_PROVIDER=custom\nTELEGRAM_BOT_TOKEN=abcde"
        )
        assert "sk-123456789" not in out
        assert "abcde" not in out
        assert "ULTRON_PROVIDER=custom" in out
        assert f"OPENAI_API_KEY={HIDDEN}" in out
        assert f"TELEGRAM_BOT_TOKEN={HIDDEN}" in out

    def test_cloud_keys_file_values_redacted_without_env(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        (tmp_path / "cloud-keys.env").write_text(
            "NVIDIA_API_KEY=nv-secret-123456789\n"
            "ULTRON_API_KEY=ul-secret-987654321\n"
            "ULTRON_PROVIDER=custom\n",
            encoding="utf-8",
        )
        import ultron.core.paths as paths

        monkeypatch.setattr(paths, "get_config_dir", lambda: tmp_path)
        monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
        monkeypatch.delenv("ULTRON_API_KEY", raising=False)
        out = redact(
            "My NVIDIA key is nv-secret-123456789 and ultron key ul-secret-987654321"
        )
        assert "nv-secret-123456789" not in out
        assert "ul-secret-987654321" not in out
        assert out.count(HIDDEN) == 2

    def test_env_file_values_updates_when_file_changes(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        p = tmp_path / "cloud-keys.env"
        p.write_text("OPENAI_API_KEY=first-secret-value\n", encoding="utf-8")
        import ultron.core.paths as paths

        monkeypatch.setattr(paths, "get_config_dir", lambda: tmp_path)
        assert "first-secret-value" not in redact("see first-secret-value")
        p.write_text("OPENAI_API_KEY=second-secret-value\n", encoding="utf-8")
        import os

        os.utime(p, (p.stat().st_atime, p.stat().st_mtime + 5))
        assert "second-secret-value" not in redact("see second-secret-value")
        # the old value no longer leaks either way (it is a labelled secret now)
        assert "first-secret-value" not in redact("see first-secret-value")


class TestEnvNamesUseTheWideRule:
    """Env vars and cloud-keys.env lines are matched on their exact value, so the
    wide word list costs nothing there; text keeps the strict whole-part rule."""

    @pytest.mark.parametrize(
        "name", ["OPENAI_KEY", "NVIDIA_KEY", "OPENROUTER_KEY", "HF_KEY", "PGPASSWORD"]
    )
    def test_a_wide_name_still_hides_its_env_value(
        self, name: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv(name, "wide-name-zqx8jqp")

        assert "wide-name-zqx8jqp" not in redact("the value is wide-name-zqx8jqp")

    def test_a_wide_name_still_hides_its_cloud_keys_value(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        (tmp_path / "cloud-keys.env").write_text(
            "MYSQLPASSWORD=mysql-zqx8jqp\n", encoding="utf-8"
        )
        import ultron.core.paths as paths

        monkeypatch.setattr(paths, "get_config_dir", lambda: tmp_path)
        monkeypatch.delenv("MYSQLPASSWORD", raising=False)

        assert "mysql-zqx8jqp" not in redact("pw mysql-zqx8jqp")

    def test_text_keeps_the_strict_rule(self, monkeypatch: pytest.MonkeyPatch) -> None:
        # An env value is hidden by its own wide name; the word list does not leak
        # into text, where "monkey" and "author" are ordinary.
        monkeypatch.setenv("OPENAI_KEY", "wide-name-zqx8jqp")

        assert redact("monkey=3 bananas") == "monkey=3 bananas"


class TestUrlParams:
    def test_query_params(self) -> None:
        url = "https://api.example.com/data?access_token=secret123&key=abc456&user=bob"
        out = redact(url)
        assert "secret123" not in out
        assert "abc456" not in out
        assert "user=bob" in out
        assert f"access_token={HIDDEN}" in out


class TestOrdinaryTextIsLeftAlone:
    """Point 1: redact() runs on every tool result, so a value hidden by mistake is
    text the AI never sees."""

    @pytest.mark.parametrize(
        "text",
        [
            "s = 5",
            "xs = [1,2,3]",
            "keyboard=US layout",
            "author=Jane Austen",
            "monkey=3 bananas",
            "primary_key=order_id",
            "sort_key=name",
            "sid: 7",
            "nid = 2",
            "bearer certificates are bonds",
            "The author of the keynote wrote a monkey story",
        ],
    )
    def test_ordinary_text_is_unchanged(self, text: str) -> None:
        assert redact(text) == text

    def test_a_secret_word_inside_a_word_does_not_count(self) -> None:
        # monKEY, authOR, KEYboard: the words match inside other words.
        for word in ("monkey", "author", "keyboard"):
            assert redact(f"{word} = value") == f"{word} = value"

    def test_the_short_cookie_names_still_catch_a_token_outside_a_header(self) -> None:
        # `s`/`xs`/`sid` stay in the pattern: a value that looks like a cookie is
        # still hidden, only a plain number or a literal is not.
        assert "abc123def456" not in redact("xs=abc123def456")
        assert "AbCdEfGh1234" not in redact("SAPISID=AbCdEfGh1234")


class TestLongLineIsFast:
    """Point 3: _ENV_LINE had an open-ended match on both sides of the word, so a
    line of "KEYa" repeated backtracked quadratically (7.4 s for 40 KB)."""

    def test_a_long_line_of_secret_words_is_linear(self) -> None:
        import time

        for size in (20_000, 40_000):
            line = "KEYa" * (size // 4)
            began = time.monotonic()
            redact(line)
            took = time.monotonic() - began
            # 7.4 s before the fix at 40 KB; generous enough for a slow CI box.
            assert took < 1.0, f"{size} chars took {took:.2f}s"

    def test_a_long_line_still_redacts_a_real_secret(self) -> None:
        line = "x" * 20_000 + "\nAPI_KEY=abcd1234efgh5678\n" + "y" * 20_000
        out = redact(line)
        assert "abcd1234efgh5678" not in out
        assert f"API_KEY={HIDDEN}" in out


class TestLooksSecretAgreesWithRedact:
    """Point 2: looks_secret() shares the matcher, so a false positive there also
    stopped Ultron from remembering an ordinary fact."""

    def test_ordinary_facts_are_not_secrets(self) -> None:
        assert looks_secret("s = 5") is False
        assert looks_secret("Remember: keyboard=US layout") is False
        assert looks_secret("author=Jane Austen") is False

    def test_real_secrets_are(self) -> None:
        assert looks_secret("API_KEY=abcd1234efgh5678") is True
        assert looks_secret("OPENAI_API_KEY=sk-123456789") is True
