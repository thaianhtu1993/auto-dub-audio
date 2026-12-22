"""Manual check with actual installed weights."""
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.adapters.vieneu import create_provider
from backend.jobs.clips import duration_ms

if __name__ == "__main__":
    provider = create_provider()
    if not provider.voices():
        sys.exit("No prepared VieNeu voices. See docs/voices.md")
    voice = provider.voices()[0]["id"]
    path = Path(tempfile.mkdtemp()) / "check.wav"
    provider.speak("Chuyến phà cuối cùng sắp rời bến.", voice, path)
    print(provider.revision, "requested device", provider.device, voice, duration_ms(path), "ms", path)
