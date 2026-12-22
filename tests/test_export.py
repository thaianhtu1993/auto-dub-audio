from pathlib import Path
import subprocess
import tempfile
import unittest

from backend.adapters.export import export_clip, export_full
from backend.adapters.media import probe
from backend.jobs.render import window


class ExportTests(unittest.TestCase):
    def test_window(self):
        self.assertEqual(window(1250, 30, 31000), (1250, 31000))
        self.assertEqual(window(1250, 300, 400000), (1250, 301250))
        for start, seconds in [(-1, 30), (1000, 300), (0, 60)]:
            with self.assertRaises(ValueError):
                window(start, seconds, 1000)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        self.movie = folder / "input.mkv"
        self.audio = folder / "mix.m4a"
        self.output = folder / "output.mkv"
        self.srt = folder / "translation.srt"
        self.srt.write_text("1\n00:00:00,200 --> 00:00:01,300\nChào bạn!\n", encoding="utf8")
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        "testsrc2=size=160x90:rate=25:d=2", "-f", "lavfi", "-i",
                        "sine=d=2", "-i", self.srt, "-map", "0", "-map", "1",
                        "-map", "1", "-map", "2", "-c:v", "mpeg4", "-g", "25",
                        "-c:s", "copy", "-c:a", "pcm_s16le", "-output_ts_offset", "1", self.movie], check=True)

    def make_audio(self, duration):
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        f"sine=f=900:d={duration}", "-c:a", "aac", self.audio], check=True)

    def test_full(self):
        self.make_audio(2)
        export_full(self.movie, self.audio, self.srt, self.output)
        def packets(path, track):
            return subprocess.check_output([
                "ffmpeg", "-v", "error", "-i", path, "-map", track,
                "-c", "copy", "-f", "data", "-"
            ])

        self.assertEqual(packets(self.movie, "0:v"), packets(self.output, "0:v"))
        self.assertEqual(packets(self.audio, "0:a"), packets(self.output, "0:a:2"))
        streams = probe(self.output)["streams"]
        self.assertEqual([s["codec_name"] for s in streams],
                         ["mpeg4", "pcm_s16le", "pcm_s16le", "subrip", "subrip", "aac"])
        self.assertEqual([s["disposition"]["default"] for s in streams if s["codec_type"] == "audio"],
                         [0, 0, 1])
        self.assertAlmostEqual(float(streams[0]["start_time"]), float(streams[-1]["start_time"]), delta=.04)

    def test_sparse_subtitles_keep_mix_interleaved(self):
        self.srt.write_text("1\n00:00:25,000 --> 00:00:26,000\nChào!\n", encoding="utf8")
        movie = self.movie.with_name("long.mkv")
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        "color=size=160x90:rate=10:d=30", "-i", self.srt,
                        "-c:v", "mpeg4", "-c:s", "copy", movie], check=True)
        self.make_audio(30)
        export_full(movie, self.audio, self.srt, self.output)
        packets = subprocess.check_output([
            "ffprobe", "-v", "error", "-show_entries", "packet=stream_index,pts_time",
            "-of", "csv=p=0", self.output
        ], text=True)
        latest = {0: 0., 3: 0.}
        for row in packets.splitlines():
            index, pts = row.split(",")[:2]
            if int(index) in latest:
                latest[int(index)] = float(pts)
                self.assertLess(abs(latest[0] - latest[3]), 1.)
        self.assertGreater(min(latest.values()), 29.)

    def check_clip(self, start, codec):
        self.make_audio((2000-start)/1000)
        export_clip(self.movie, self.audio, start, 2000, self.output)
        data = probe(self.output)
        self.assertEqual([s["codec_name"] for s in data["streams"]], [codec, "aac"])
        self.assertAlmostEqual(float(data["format"]["duration"]), (2000-start)/1000, delta=.1)
        for stream in data["streams"]:
            self.assertLessEqual(abs(float(stream["start_time"])), .04)

    def test_accurate_cut(self):
        self.check_clip(1250, "h264")

    def test_clean_cut(self):
        self.check_clip(1000, "mpeg4")
