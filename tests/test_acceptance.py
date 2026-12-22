"""Offline acceptance through the persisted project and render worker."""
from array import array
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from backend.adapters.media import probe
from backend.projects import Projects
from tests.test_clips import ToneSpeech


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def packets(path: Path, stream: str) -> bytes:
    return subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", stream, "-show_packets",
        "-show_data_hash", "sha256", "-show_entries", "packet=data_hash",
        "-of", "csv=p=0", path,
    ])


class AcceptanceTests(unittest.TestCase):
    def test_short_movie(self):
        self.exercise(31, 30)

    @unittest.skipUnless(os.environ.get("DUB_LONG_TEST") == "1", "set DUB_LONG_TEST=1")
    def test_five_minutes(self):
        self.exercise(310, 300)

    def exercise(self, duration: int, seconds: int):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        movie, translation = root/"movie.mkv", root/"vi.srt"
        original = root/"en.srt"
        original.write_text("1\n00:00:01,250 --> 00:00:04,000\nGood morning.\n")
        translation.write_text(
            "1\n00:00:01,250 --> 00:00:04,000\nChào buổi sáng.\n\n"
            "2\n00:00:28,000 --> 00:00:30,000\nMình đi thôi.\n", encoding="utf8")
        subprocess.run([
            "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25",
            "-f", "lavfi", "-i", "sine=frequency=440", "-f", "lavfi", "-i", "sine=frequency=880",
            "-i", original, "-map", "0:v", "-map", "1:a", "-map", "2:a", "-map", "3:s",
            "-metadata:s:s:0", "language=eng", "-t", str(duration), "-c:v", "libx264",
            "-g", "100", "-c:a", "aac", "-c:s", "copy", movie,
        ], check=True)
        before = digest(movie), digest(translation)
        provider = ToneSpeech()
        args = root/"db", root/"cache", root/"output", provider
        projects = Projects(*args)
        project = projects.create(movie, translation)
        key = project["id"]
        projects.update(key, {"track": project["tracks"][1]["index"]})

        def render(mode, progress=lambda *_: None, start_ms=1250, **options):
            payload = projects.snapshot(dict(project_id=key, mode=mode, start_ms=start_ms,
                                             seconds=seconds, **options))
            return projects.run(payload, progress)

        def interrupt(stage, completed, total):
            if completed == 1 and total == 2:
                raise InterruptedError

        with self.assertRaises(InterruptedError):
            render("audio", interrupt)
        self.assertEqual(provider.calls, 1)
        projects = Projects(*args)
        preview = Path(render("audio")["audio_path"])
        self.assertEqual(provider.calls, 2)
        expected = min(seconds, duration - 1.25)
        self.check_media(preview, expected, ["audio"])
        # Count rising zero crossings over one second of unattenuated background.
        samples = array("h", subprocess.check_output([
            "ffmpeg", "-v", "error", "-ss", "3", "-i", preview, "-t", "1",
            "-ac", "1", "-f", "s16le", "-",
        ]))
        crossings = sum(a <= 0 < b for a, b in zip(samples, samples[1:]))
        self.assertAlmostEqual(crossings, 880, delta=5)
        clip = Path(render("clip")["paths"][0])
        streams = self.check_media(clip, expected, ["video", "audio"])
        self.assertEqual(streams[1]["tags"]["language"], "vie")
        if duration == 31:
            tail = Path(render("clip", start_ms=28000)["paths"][0])
            self.check_media(tail, 3, ["video", "audio"])
        projects.update(key, {"floor": .4})
        mix = Path(render("full")["audio_path"])
        self.check_media(mix, duration, ["audio"])
        with patch("backend.adapters.mix.mix", side_effect=AssertionError("remixed")):
            saved, packaged = map(Path, render("full", include_mkv=True)["paths"])
        self.assertEqual(digest(saved), digest(mix))
        streams = self.check_media(packaged, duration,
                                   ["video", "audio", "audio", "subtitle", "subtitle", "audio"])
        self.assertEqual([s["tags"]["language"] for s in streams[3:]], ["eng", "vie", "vie"])
        self.assertEqual([s["disposition"]["default"] for s in streams if s["codec_type"] == "audio"],
                         [0, 0, 1])
        for stream in ("v:0", "a:0", "a:1", "s:0"):
            hashes = packets(movie, stream)
            self.assertTrue(hashes)
            self.assertTrue(hashes == packets(packaged, stream), stream)
        self.assertEqual(provider.calls, 2)
        self.assertEqual(before, (digest(movie), digest(translation)))

    def check_media(self, path: Path, duration: float, kinds: list[str]) -> list[dict]:
        info = probe(path)
        streams = info["streams"]
        self.assertEqual([s["codec_type"] for s in streams], kinds)
        self.assertAlmostEqual(float(info["format"]["duration"]), duration, delta=.1)
        for stream in streams:
            if stream["codec_type"] != "subtitle":
                self.assertAlmostEqual(float(stream["start_time"]), 0, delta=.04)
        return streams
