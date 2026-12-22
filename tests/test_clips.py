from pathlib import Path
import tempfile
import unittest
import wave

from backend.jobs.clips import clip_key, duration_ms, synthesize


class ToneSpeech:
    revision = "1"
    seed = 0

    def __init__(self):
        self.calls = 0
        self.settings = {}

    def voices(self) -> list[dict]:
        return [dict(id="tone", label="Test tone", accent="test", gender="test")]

    def speak(self, text: str, voice: str, destination: Path) -> None:
        self.calls += 1
        with wave.open(str(destination), "wb") as stream:
            stream.setparams((1, 2, 16000, 0, "NONE", "PCM"))
            stream.writeframes((b"\x00\x10" * 20 + b"\x00\xf0" * 20) * 200)


class ClipTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.cache = Path(directory.name)
        self.provider = ToneSpeech()

    def render(self, text="Đi", voice="tone"):
        return synthesize(self.provider, text, voice, self.cache)

    def test_contract(self):
        self.assertNotEqual(clip_key({"text": "Đi", "voice": "a"}),
                            clip_key({"text": "Đi", "voice": "b"}))
        with self.assertRaises(ValueError):
            clip_key({"seed": float("nan")})

    def test_reuse_and_invalidation(self):
        first = self.render()
        self.assertEqual(duration_ms(first), 500)
        self.assertEqual(self.render(" Đi "), first)
        self.assertEqual(self.provider.calls, 1)
        paths = {first, self.render("Đì")}
        self.provider.revision = "2"
        paths.add(self.render())
        self.provider.seed = 1
        paths.add(self.render())
        self.provider.settings["pitch"] = 2
        paths.add(self.render())
        self.assertEqual(len(paths), 5)

    def test_repair(self):
        path = self.render()
        original = path.read_bytes()
        for bad in (b"", original[:-1], original[:24] + bytes(4) + original[28:]):
            path.write_bytes(bad)
            self.assertEqual(self.render().read_bytes(), original)

    def test_missing_voice_even_on_hit(self):
        self.render()
        self.provider.voices = lambda: []
        with self.assertRaisesRegex(ValueError, "tone"):
            self.render()

    def test_invalid_result_never_published(self):
        self.provider.speak = lambda text, voice, destination: destination.write_bytes(b"bad")
        with self.assertRaisesRegex(ValueError, "WAV"):
            self.render()
        self.assertEqual(list(self.cache.iterdir()), [])
