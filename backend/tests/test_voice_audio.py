"""Audio normalization for Sarvam STT."""
from __future__ import annotations

import base64
import io
import math
import struct
import wave

import pytest

from backend.voice.audio_convert import to_wav_16k_mono


def _sine_wav(seconds: float = 0.5, sr: int = 16000) -> bytes:
    n = int(seconds * sr)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        for i in range(n):
            val = int(8000 * math.sin(2 * math.pi * 440 * i / sr))
            w.writeframes(struct.pack("<h", val))
    return buf.getvalue()


def test_wav_passthrough():
    raw = _sine_wav()
    out, mime, name = to_wav_16k_mono(raw, mime_type="audio/wav", filename="a.wav")
    assert mime == "audio/wav"
    assert name == "recording.wav"
    assert out[:4] == b"RIFF"


def test_webm_converts_with_ffmpeg():
    pytest.importorskip("shutil")
    import shutil
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not installed")

    # Build a tiny webm via ffmpeg from wav
    import subprocess
    import tempfile
    import os

    wav = _sine_wav(0.4)
    with tempfile.TemporaryDirectory() as td:
        wpath = os.path.join(td, "in.wav")
        webm = os.path.join(td, "out.webm")
        with open(wpath, "wb") as fh:
            fh.write(wav)
        subprocess.run(
            ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", wpath, webm],
            check=True,
            capture_output=True,
        )
        raw = open(webm, "rb").read()

    out, mime, name = to_wav_16k_mono(raw, mime_type="audio/webm", filename="recording.webm")
    assert mime == "audio/wav"
    assert name == "recording.wav"
    assert len(out) > 1000
    assert out[:4] == b"RIFF"


def test_too_short_raises():
    with pytest.raises(ValueError, match="too short"):
        to_wav_16k_mono(b"\x00" * 100)