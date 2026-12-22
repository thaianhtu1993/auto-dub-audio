from array import array
import math
from pathlib import Path
import subprocess
import tempfile
import unittest

from backend.adapters.mix import gain, mix


class MixTests(unittest.TestCase):
    def test_gain(self):
        self.assertEqual([round(gain(t, [(200, 500)], .2), 2)
                          for t in (0, 100, 200, 750, 1000)], [1, .6, .2, .6, 1])
        self.assertAlmostEqual(gain(550, [(200, 500), (600, 800)], .2), .28)

    def test_offset_track_ducking_and_recovery(self):
        with tempfile.TemporaryDirectory() as folder:
            movie = Path(folder) / "movie.mkv"
            speech = movie.with_suffix(".wav")
            output = movie.with_suffix(".m4a")
            subprocess.run([
                "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anullsrc,atrim=duration=30.1",
                "-itsoffset", "0.3", "-f", "lavfi", "-i", "sine=f=500:d=1.6",
                "-map", "0:a", "-map", "1:a", "-c:a", "pcm_s16le",
                "-output_ts_offset", "1", movie
            ], check=True)
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            "sine=f=1000:d=0.4:r=48000", speech], check=True)
            mix(movie, 1, 1000, 100, 30100, [(800, speech)] * 6, .2, output)
            samples = array("f", subprocess.check_output([
                "ffmpeg", "-v", "error", "-i", output, "-af", "pan=mono|c0=c0", "-f", "f32le", "-"
            ]))
            self.assertAlmostEqual(len(samples) / 48000, 30, delta=.1)
            self.assertLess(max(map(abs, samples)), 1)

            def tone(ms, hz=500):
                data = samples[48*ms:48*(ms+50)]
                return abs(sum(x * math.sin(math.tau*hz*i/48000)
                               for i, x in enumerate(data))) * 2 / len(data)

            before = tone(300)
            self.assertGreater(before, .04)
            self.assertLess(tone(50), .002)
            self.assertLess(tone(1900), .002)
            self.assertAlmostEqual(tone(1650), before, delta=.01)
            self.assertGreater(tone(850, 1000), .5)
            self.assertLess(tone(850), before * .3)
