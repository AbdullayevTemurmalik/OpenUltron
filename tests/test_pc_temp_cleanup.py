"""Platform temp-directory discovery for PC temp cleanup."""

import os
import socket
import time

from ultron.server import pc_control


def test_linux_temp_dirs_include_tmpdir(monkeypatch, tmp_path):
    """TMPDIR is used as the primary Linux temp directory."""
    tmpdir = tmp_path / "linux-tmp"
    tmpdir.mkdir()

    monkeypatch.setattr(pc_control.sys, "platform", "linux")
    monkeypatch.setenv("TMPDIR", str(tmpdir))
    monkeypatch.delenv("TMP", raising=False)
    monkeypatch.delenv("TEMP", raising=False)
    monkeypatch.setattr(pc_control.tempfile, "gettempdir", lambda: str(tmpdir))

    assert tmpdir in pc_control._temp_dirs()


def test_linux_temp_dirs_fall_back_to_tmp(monkeypatch, tmp_path):
    """A portable temp fallback is included on Linux."""
    monkeypatch.setattr(pc_control.sys, "platform", "linux")
    monkeypatch.delenv("TMPDIR", raising=False)
    monkeypatch.delenv("TMP", raising=False)
    monkeypatch.delenv("TEMP", raising=False)

    system_tmp = tmp_path / "tmp"
    system_tmp.mkdir()
    monkeypatch.setattr(pc_control.tempfile, "gettempdir", lambda: str(system_tmp))

    assert system_tmp in pc_control._temp_dirs()


def test_windows_empty_temp_skips_current_directory(monkeypatch):
    """An unset Windows TEMP must not become the current directory."""
    monkeypatch.setattr(pc_control.sys, "platform", "win32")
    monkeypatch.delenv("TEMP", raising=False)

    cwd = pc_control.Path.cwd().resolve()

    assert all(path.resolve() != cwd for path in pc_control._temp_dirs())


def test_tempfile_fallback_to_cwd_is_skipped(monkeypatch):
    """A tempfile fallback to cwd is never returned as a cleanup directory."""
    cwd = pc_control.Path.cwd()
    monkeypatch.setattr(pc_control.sys, "platform", "linux")
    monkeypatch.delenv("TMPDIR", raising=False)
    monkeypatch.delenv("TMP", raising=False)
    monkeypatch.delenv("TEMP", raising=False)
    monkeypatch.setattr(pc_control.tempfile, "gettempdir", lambda: str(cwd))

    assert cwd not in pc_control._temp_dirs()


def test_clean_temp_only_deletes_old_regular_files_and_skips_hidden(
    monkeypatch, tmp_path
):
    """Cleanup leaves sockets and hidden temp-root entries untouched."""
    old_time = time.time() - 2 * 86400
    normal_file = tmp_path / "old.log"
    normal_file.write_text("old log")
    os.utime(normal_file, (old_time, old_time))

    hidden_lock = tmp_path / ".X0-lock"
    hidden_lock.write_text("lock")
    os.utime(hidden_lock, (old_time, old_time))

    hidden_socket_dir = tmp_path / ".X11-unix"
    hidden_socket_dir.mkdir()
    hidden_file = hidden_socket_dir / "old-entry"
    hidden_file.write_text("hidden entry")
    os.utime(hidden_file, (old_time, old_time))

    socket_path = tmp_path / "live-agent.sock"
    socket_handle = None
    if os.name != "nt" and hasattr(socket, "AF_UNIX"):
        socket_handle = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        socket_handle.bind(str(socket_path))
        os.utime(socket_path, (old_time, old_time))

    monkeypatch.setattr(pc_control, "_temp_dirs", lambda: [tmp_path])
    try:
        confirmation = pc_control.run("clean_temp_files", {}, "")
        assert "1 temp file" in confirmation["confirm"]

        result = pc_control.execute("clean_temp", {})

        assert "Deleted 1 temp files" in result
        assert not normal_file.exists()
        assert hidden_lock.exists()
        assert hidden_file.exists()
        if socket_handle is not None:
            assert socket_path.exists()
    finally:
        if socket_handle is not None:
            socket_handle.close()
