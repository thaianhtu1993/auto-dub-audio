from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from backend.core.expression import expression_speed
from backend.core.segments import Segment
from backend.jobs.clips import duration_ms
from backend.jobs.pipeline import render, speech_track
from tests.test_clips import ToneSpeech


class ExpressionTest(TestCase):
    def test_punctuation_gap_and_limits(self):
        def speed(text, mode="cinematic", boundary=2000, cap=1.25):
            return expression_speed(mode, Segment((1,), 0, 900, text, "tone"), boundary, 500, cap)

        self.assertEqual(speed("Chạy!", "standard"), 1)
        self.assertLess(speed("“Thật à?”", "natural"), speed("“Thật à?”"))
        self.assertEqual(speed("Chạy!", cap=1.02), 1.02)
        self.assertEqual(speed("Đợi đã…", boundary=510), 1)
        self.assertLess(speed("Xin chào."), speed("Xin chào.", boundary=950))

    def test_audition_and_mix_reuse_speech(self):
        with TemporaryDirectory() as folder:
            provider = ToneSpeech()
            segment = Segment((1,), 0, 900, "Đợi đã…", "tone")
            job = dict(cache=folder, output=folder, movie="movie.mkv", voice="tone",
                       mode="audition", start_ms=0, duration_ms=2000, cap=1.25,
                       segments=[vars(segment)])
            original = render(job, provider, lambda *_: None)
            job["expression"] = "cinematic"
            sample = Path(render(job, provider, lambda *_: None)["audio_path"])
            self.assertGreater(duration_ms(sample), duration_ms(Path(original["audio_path"])))
            clips = speech_track(job, [segment], provider, lambda *_: None, 0, 2000)
            self.assertEqual(clips, [(0, sample)])
            self.assertEqual(provider.calls, 1)
