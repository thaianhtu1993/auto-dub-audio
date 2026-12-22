"""Validated, content-addressed raw narration clips."""

import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unicodedata
import wave

from backend.adapters.speech import Speech


def clip_key(settings: dict) -> str:
    payload = json.dumps(settings, sort_keys=True, ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(payload.encode()).hexdigest()


def duration_ms(path: Path) -> int:
    """Check PCM payload length and round up to avoid underestimating speech."""
    try:
        with wave.open(str(path), "rb") as stream:
            frames = stream.getnframes()
            rate = stream.getframerate()
            if frames <= 0 or rate <= 0:
                raise ValueError(f"Empty or invalid WAV {path.name}")
            # Check the final frame without loading the complete clip into RAM.
            stream.setpos(frames - 1)
            if len(stream.readframes(1)) != stream.getsampwidth() * stream.getnchannels():
                raise ValueError(f"Truncated WAV {path.name}")
            return (frames * 1000 + rate - 1) // rate
    except (wave.Error, EOFError, struct.error) as error:
        raise ValueError(f"Invalid WAV {path.name}") from error


def synthesize(provider: Speech, text: str, voice: str, cache: Path) -> Path:
    text = unicodedata.normalize("NFC", " ".join(text.split()))
    if not text:
        raise ValueError("Synthesis requires spoken text")
    if not voice or not any(row["id"] == voice for row in provider.voices()):
        raise ValueError(f"Synthesis voice unavailable: {voice!r}")
    key = clip_key({
        "provider": f"{type(provider).__module__}.{type(provider).__qualname__}",
        "revision": provider.revision,
        "voice": voice,
        "text": text,
        "seed": getattr(provider, "seed", None),
        "settings": getattr(provider, "settings", {}),
    })
    path = cache / f"{key}.wav"
    try:
        duration_ms(path)
    except (FileNotFoundError, ValueError):
        cache.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=cache) as scratch:
            candidate = Path(scratch) / path.name
            provider.speak(text, voice, candidate)
            duration_ms(candidate)
            candidate.replace(path)
    return path
