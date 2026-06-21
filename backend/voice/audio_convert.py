"""Normalize browser mic blobs to 16 kHz mono WAV for Sarvam STT."""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import tempfile

log = logging.getLogger("prahari.voice.audio_convert")

_WAV_MAGIC = b"RIFF"


def _suffix_for(mime: str | None, filename: str | None) -> str:
    if filename and "." in filename:
        ext = filename.rsplit(".", 1)[-1].lower()
        if ext in {"webm", "ogg", "mp4", "m4a", "wav", "mp3", "opus"}:
            return f".{ext}"
    if mime:
        base = mime.split(";")[0].strip().lower()
        mapping = {
            "audio/webm": ".webm",
            "audio/ogg": ".ogg",
            "audio/mp4": ".mp4",
            "audio/m4a": ".m4a",
            "audio/wav": ".wav",
            "audio/x-wav": ".wav",
            "audio/mpeg": ".mp3",
            "audio/mp3": ".mp3",
        }
        if base in mapping:
            return mapping[base]
    return ".webm"


def _ffmpeg_path() -> str | None:
    return shutil.which("ffmpeg")


def to_wav_16k_mono(
    raw: bytes,
    *,
    mime_type: str | None = None,
    filename: str | None = None,
) -> tuple[bytes, str, str]:
    """Return (wav_bytes, mime, filename) at 16 kHz mono.

    Browser MediaRecorder output (webm/opus) is re-encoded because Sarvam's
    REST STT rejects most raw webm containers.
    """
    if len(raw) < 256:
        raise ValueError("Audio too short — hold the mic longer and speak clearly")

    # Already a small WAV — pass through (Sarvam accepts wav at 16 kHz best).
    if raw[:4] == _WAV_MAGIC and len(raw) >= 44:
        return raw, "audio/wav", "recording.wav"

    ffmpeg = _ffmpeg_path()
    if not ffmpeg:
        log.warning("ffmpeg not found — sending raw audio to Sarvam (may fail for webm)")
        return raw, mime_type or "audio/webm", filename or "recording.webm"

    suffix = _suffix_for(mime_type, filename)
    with tempfile.TemporaryDirectory(prefix="prahari-voice-") as td:
        src = os.path.join(td, f"input{suffix}")
        dst = os.path.join(td, "output.wav")
        with open(src, "wb") as fh:
            fh.write(raw)

        cmd = [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            src,
            "-ac",
            "1",
            "-ar",
            "16000",
            "-f",
            "wav",
            dst,
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, timeout=25, check=False)
        except subprocess.TimeoutExpired as exc:
            raise ValueError("Audio conversion timed out — try a shorter recording") from exc

        if proc.returncode != 0 or not os.path.isfile(dst):
            err = (proc.stderr or b"").decode("utf-8", errors="replace")[:300]
            log.warning("ffmpeg convert failed (%s): %s", proc.returncode, err)
            raise ValueError(
                "Could not read microphone audio — hold the mic, speak clearly, and try again"
            )

        with open(dst, "rb") as fh:
            wav = fh.read()

    if len(wav) < 256:
        raise ValueError("Recording was empty — hold the mic longer")

    return wav, "audio/wav", "recording.wav"