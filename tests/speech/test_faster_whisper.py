"""Tests for Faster-Whisper speech backend."""

from unittest.mock import MagicMock, patch

import pytest

from ultron.core.registry import SpeechRegistry
from ultron.speech.faster_whisper import FasterWhisperBackend


@pytest.fixture(autouse=True)
def _register_faster_whisper():
    """Re-register after any registry clear."""
    if not SpeechRegistry.contains("faster-whisper"):
        SpeechRegistry.register_value("faster-whisper", FasterWhisperBackend)


def test_faster_whisper_backend_registers():
    """Backend registers itself in SpeechRegistry."""
    assert SpeechRegistry.contains("faster-whisper")


def test_faster_whisper_transcribe():
    """Transcribe returns a TranscriptionResult."""
    from ultron.speech._stubs import TranscriptionResult

    mock_model = MagicMock()
    mock_segment = MagicMock()
    mock_segment.text = " Hello world"
    mock_segment.start = 0.0
    mock_segment.end = 1.2
    mock_segment.avg_logprob = -0.3

    mock_info = MagicMock()
    mock_info.language = "en"
    mock_info.language_probability = 0.95
    mock_info.duration = 1.5

    mock_model.transcribe.return_value = ([mock_segment], mock_info)

    with patch(
        "ultron.speech.faster_whisper.WhisperModel",
        return_value=mock_model,
    ):
        from ultron.speech.faster_whisper import FasterWhisperBackend

        backend = FasterWhisperBackend(model_size="base", device="cpu")
        result = backend.transcribe(b"fake audio bytes")

        assert isinstance(result, TranscriptionResult)
        assert result.text == "Hello world"
        assert result.language == "en"
        assert result.duration_seconds == 1.5


def test_faster_whisper_transcribe_temp_file_reopenable_and_removed():
    """The temp file must be closed before the model reads it, and gone after.

    On Windows, an open NamedTemporaryFile holds an exclusive handle, so
    PyAV's reopen of the path inside model.transcribe() fails with EACCES
    unless the file is closed first. Opening the path inside the mocked
    transcribe reproduces that failure mode on Windows.
    """
    import os

    mock_info = MagicMock()
    mock_info.language = "en"
    mock_info.language_probability = 0.95
    mock_info.duration = 1.5

    seen = {}

    def fake_transcribe(path, **kwargs):
        seen["path"] = path
        with open(path, "rb") as fh:
            seen["content"] = fh.read()
        return iter(()), mock_info

    mock_model = MagicMock()
    mock_model.transcribe.side_effect = fake_transcribe

    with patch(
        "ultron.speech.faster_whisper.WhisperModel",
        return_value=mock_model,
    ):
        backend = FasterWhisperBackend(model_size="base", device="cpu")
        backend.transcribe(b"fake audio bytes")

    assert seen["content"] == b"fake audio bytes"
    assert not os.path.exists(seen["path"])


def test_faster_whisper_transcribe_removes_temp_file_on_error():
    """The temp file is cleaned up even when transcription fails."""
    import os

    seen = {}

    def fake_transcribe(path, **kwargs):
        seen["path"] = path
        raise RuntimeError("decode failed")

    mock_model = MagicMock()
    mock_model.transcribe.side_effect = fake_transcribe

    with patch(
        "ultron.speech.faster_whisper.WhisperModel",
        return_value=mock_model,
    ):
        backend = FasterWhisperBackend(model_size="base", device="cpu")
        with pytest.raises(RuntimeError, match="decode failed"):
            backend.transcribe(b"fake audio bytes")

    assert "path" in seen
    assert not os.path.exists(seen["path"])
    assert "decode failed" in (backend.last_error() or "")


def test_faster_whisper_falls_back_from_unsupported_float16():
    mock_model = MagicMock()

    with (
        patch(
            "ultron.speech.faster_whisper.WhisperModel",
            return_value=mock_model,
        ) as mock_whisper,
        patch(
            "ultron.speech.faster_whisper.ctranslate2",
            MagicMock(
                get_supported_compute_types=MagicMock(return_value={"float32", "int8"})
            ),
        ),
    ):
        backend = FasterWhisperBackend(
            model_size="base",
            device="cpu",
            compute_type="float16",
        )
        assert backend._ensure_model() is mock_model

    mock_whisper.assert_called_once_with("base", device="cpu", compute_type="int8")


def test_faster_whisper_missing_dependency_hint_uses_desktop_extra():
    with patch("ultron.speech.faster_whisper.WhisperModel", new=None):
        backend = FasterWhisperBackend()

        with pytest.raises(ImportError) as excinfo:
            backend._ensure_model()

    assert "uv sync --extra desktop" in str(excinfo.value)
    assert "uv sync --extra speech" not in str(excinfo.value)


def test_faster_whisper_health_no_model():
    """Health returns False before model is loaded."""
    with patch(
        "ultron.speech.faster_whisper.WhisperModel",
        new=None,
    ):
        backend = FasterWhisperBackend()
        assert backend.health() is False
        assert "uv sync --extra desktop" in (backend.last_error() or "")


def test_faster_whisper_health_captures_load_error():
    with patch(
        "ultron.speech.faster_whisper.WhisperModel",
        side_effect=RuntimeError("missing cublas64_12.dll"),
    ):
        backend = FasterWhisperBackend()
        assert backend.health() is False
        assert "missing cublas64_12.dll" in (backend.last_error() or "")


def test_faster_whisper_supported_formats():
    """Backend supports standard audio formats."""
    with patch("ultron.speech.faster_whisper.WhisperModel"):
        from ultron.speech.faster_whisper import FasterWhisperBackend

        backend = FasterWhisperBackend.__new__(FasterWhisperBackend)
        formats = backend.supported_formats()
        assert "wav" in formats
        assert "mp3" in formats
        assert "webm" in formats


def test_hotwords_reach_the_model_only_when_set(monkeypatch):
    """ULTRON_STT_HOTWORDS is passed as hotwords; unset keeps today's call."""
    mock_info = MagicMock(language="en", language_probability=0.9, duration=1.0)
    mock_model = MagicMock()
    mock_model.transcribe.return_value = ([], mock_info)
    with patch("ultron.speech.faster_whisper.WhisperModel", return_value=mock_model):
        from ultron.speech.faster_whisper import FasterWhisperBackend

        backend = FasterWhisperBackend(model_size="base", device="cpu")
        monkeypatch.delenv("ULTRON_STT_HOTWORDS", raising=False)
        backend.transcribe(b"x")
        assert "hotwords" not in mock_model.transcribe.call_args.kwargs
        monkeypatch.setenv("ULTRON_STT_HOTWORDS", " OpenUltron, OmniRoute ")
        backend.transcribe(b"x")
        assert (
            mock_model.transcribe.call_args.kwargs["hotwords"]
            == "OpenUltron, OmniRoute"
        )


def test_faster_whisper_falls_back_to_cpu_when_gpu_load_fails():
    """A CUDA device that fails to load (no cublas64_12.dll) retries on CPU."""
    mock_model = MagicMock()
    calls = []

    def fake_whisper(model_size, device=None, compute_type=None):
        calls.append((device, compute_type))
        if device != "cpu":
            raise RuntimeError(
                "Library cublas64_12.dll is not found or cannot be loaded"
            )
        return mock_model

    with patch("ultron.speech.faster_whisper.WhisperModel", side_effect=fake_whisper):
        backend = FasterWhisperBackend(model_size="base", device="cuda")
        assert backend._ensure_model() is mock_model

    assert calls[0][0] == "cuda"
    assert calls[-1][0] == "cpu"
    assert backend._device == "cpu"


def test_faster_whisper_falls_back_to_cpu_when_transcribe_fails_on_gpu():
    """CUDA libraries often fail at transcribe time; retry the same audio on CPU."""
    mock_info = MagicMock(language="en", language_probability=0.9, duration=1.0)
    seg = MagicMock(text=" hello", start=0.0, end=0.5)
    gpu_model = MagicMock()
    gpu_model.transcribe.side_effect = RuntimeError(
        "Library cublas64_12.dll is not found or cannot be loaded"
    )
    cpu_model = MagicMock()
    cpu_model.transcribe.return_value = ([seg], mock_info)

    with patch(
        "ultron.speech.faster_whisper.WhisperModel",
        side_effect=lambda *a, **k: (
            gpu_model if k.get("device") != "cpu" else cpu_model
        ),
    ):
        backend = FasterWhisperBackend(model_size="base", device="cuda")
        result = backend.transcribe(b"fake audio bytes")

    assert result.text == "hello"
    assert backend._device == "cpu"


def test_a_broken_clip_keeps_the_gpu():
    """Only a CUDA error moves the session to the CPU.

    A clip CTranslate2 cannot decode fails the same way on either device, so
    falling back for it would leave a working graphics card unused until Ultron
    restarts.
    """
    gpu_model = MagicMock()
    gpu_model.transcribe.side_effect = RuntimeError(
        "Failed to read audio file: Invalid data found when processing input"
    )

    with patch("ultron.speech.faster_whisper.WhisperModel", return_value=gpu_model):
        backend = FasterWhisperBackend(model_size="base", device="cuda")
        with pytest.raises(RuntimeError, match="Invalid data"):
            backend.transcribe(b"fake audio bytes")

    assert gpu_model.transcribe.call_count == 1
    assert backend._device == "cuda"


def test_a_gpu_transcribe_error_still_reports_if_the_cpu_retry_fails():
    """The CPU retry's own error surfaces, not the CUDA one it replaced."""
    gpu_model = MagicMock()
    gpu_model.transcribe.side_effect = RuntimeError("CUDA failed with error 209")
    cpu_model = MagicMock()
    cpu_model.transcribe.side_effect = RuntimeError("CPU decode also failed")

    with patch(
        "ultron.speech.faster_whisper.WhisperModel",
        side_effect=lambda *a, **k: (
            gpu_model if k.get("device") != "cpu" else cpu_model
        ),
    ):
        backend = FasterWhisperBackend(model_size="base", device="cuda")
        with pytest.raises(RuntimeError, match="CPU decode also failed"):
            backend.transcribe(b"fake audio bytes")


def test_faster_whisper_does_not_retry_on_cpu_when_already_on_cpu():
    mock_model = MagicMock()
    mock_model.transcribe.side_effect = RuntimeError("decode failed")

    with patch("ultron.speech.faster_whisper.WhisperModel", return_value=mock_model):
        backend = FasterWhisperBackend(model_size="base", device="cpu")
        with pytest.raises(RuntimeError, match="decode failed"):
            backend.transcribe(b"fake audio bytes")

    assert mock_model.transcribe.call_count == 1
