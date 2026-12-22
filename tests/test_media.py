from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from backend.adapters.media import check_space, probe, publish


class MediaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.movie = Path(folder.name) / "Thử phim.mkv"
        subprocess.run([
            "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25",
            "-f", "lavfi", "-i", "sine=frequency=440", "-f", "lavfi", "-i", "sine=frequency=880",
            "-map", "0:v", "-map", "1:a", "-map", "2:a", "-t", "31", "-c:v", "libx264",
            "-g", "100", "-c:a", "aac", "-output_ts_offset", "1", cls.movie,
        ], check=True)

    def test_probe(self):
        data = probe(self.movie)
        audio = [s for s in data["streams"] if s["codec_type"] == "audio"]
        self.assertEqual([s["index"] for s in audio], [1, 2])
        self.assertEqual(data["streams"][0]["time_base"], "1/1000")
        self.assertEqual(data["streams"][0]["start_pts"], 1000)
        self.assertAlmostEqual(float(data["format"]["duration"]), 32, delta=.05)

    def test_low_space(self):
        with patch("shutil.disk_usage") as usage:
            usage.return_value.free = 20
            check_space(self.movie.parent, 20)
            with self.assertRaisesRegex(ValueError, "space"):
                check_space(self.movie.parent, 21)

    def test_collision(self):
        temp = self.movie.with_name("temp.mkv")
        temp.write_bytes(self.movie.read_bytes())
        out = publish(temp, self.movie)
        self.assertNotEqual(out, self.movie)
        self.assertEqual(out.read_bytes(), self.movie.read_bytes())
        self.assertFalse(temp.exists())

    def test_invalid_or_unsupported_leaves_no_output(self):
        temp = self.movie.with_name("invalid.mkv")
        temp.write_bytes(b"partial")
        out = self.movie.with_name("final.mkv")
        with self.assertRaisesRegex(ValueError, "probe"):
            publish(temp, out)
        self.assertFalse(out.exists())
        with patch("os.link", side_effect=OSError("unsupported")):
            with self.assertRaisesRegex(ValueError, "unsupported"):
                publish(self.movie, out)
        self.assertFalse(out.exists())
        self.assertTrue(self.movie.exists())
