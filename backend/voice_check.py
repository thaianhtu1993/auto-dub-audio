"""Validate the newly downloaded model with the same offline flags as the app."""
from pathlib import Path
import tempfile

from backend.adapters.vieneu import create_provider
from backend.jobs.clips import duration_ms

if __name__ == "__main__":
    provider = create_provider()
    with tempfile.TemporaryDirectory() as folder:
        wav = Path(folder)/"check.wav"
        provider.speak("Xin chào.", provider.voices()[0]["id"], wav)
        print(duration_ms(wav))
