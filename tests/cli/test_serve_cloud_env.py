"""`ultron serve` reads cloud-keys.env, as the launchers do."""

import importlib
import os

from ultron.core import paths


def test_serve_reads_the_key_file(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "get_config_dir", lambda: tmp_path)
    (tmp_path / "cloud-keys.env").write_text(
        "# c\nZZ_NEW=a=b\nZZ_SET=file\nZZ_EMPTY=\nZZ_DOUBLE=\"abc\"\nZZ_SINGLE='d e'\n"
    )
    monkeypatch.setenv("ZZ_SET", "shell")
    monkeypatch.setenv("ZZ_NEW", "")
    monkeypatch.delenv("ZZ_NEW")
    importlib.import_module("ultron.cli.serve")._load_cloud_env()
    assert os.environ["ZZ_NEW"] == "a=b" and os.environ["ZZ_SET"] == "shell"
    assert "ZZ_EMPTY" not in os.environ
    assert os.environ["ZZ_DOUBLE"] == "abc" and os.environ["ZZ_SINGLE"] == "d e"
    monkeypatch.delenv("ZZ_DOUBLE")
    monkeypatch.delenv("ZZ_SINGLE")
    monkeypatch.delenv("ZZ_NEW")
