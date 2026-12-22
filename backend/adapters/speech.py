"""Offline speech provider boundary."""

from pathlib import Path
from typing import Protocol


class Speech(Protocol):
    revision: str

    def voices(self) -> list[dict]:
        """Return rows containing stable id, label, accent and gender."""
        ...

    def speak(self, text: str, voice: str, destination: Path) -> None:
        """Write PCM WAV. Expose variable synthesis options as settings and seed."""
        ...
