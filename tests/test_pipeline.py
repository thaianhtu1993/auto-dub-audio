from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backend.jobs.pipeline import pace, validate
from backend.jobs.clips import duration_ms
from tests.test_clips import ToneSpeech


class PipelineTest(unittest.TestCase):
    def test_pace(self):
        with tempfile.TemporaryDirectory() as folder:
            audio = Path(folder)/"cue.wav"
            ToneSpeech().speak("Xin chào", "tone", audio)
            fast = pace(audio, 1.2)
            self.assertLess(duration_ms(fast), duration_ms(audio))
            with patch("backend.jobs.pipeline.subprocess.run") as run:
                self.assertEqual(pace(audio,1.2),fast)
                run.assert_not_called()

    def test_reject_short_render(self):
        with patch("backend.jobs.pipeline.probe",return_value={
                "format":{"duration":"1.0"},"streams":[{"codec_type":"audio"}]}):
            with self.assertRaises(ValueError):
                validate(Path("bad.m4a"), 2000)

    def test_subtitle_offset(self):
        from backend.jobs.pipeline import shifted_srt
        with tempfile.TemporaryDirectory() as folder:
            srt = Path(folder)/"original.srt"
            source = "1\n00:00:00,800 --> 00:00:01,300\n<i>Chào</i>."
            srt.write_text(source)
            with shifted_srt(srt, 500, 3000, Path(folder)) as path:
                self.assertIn("00:00:01,300 --> 00:00:01,800", path.read_text())
                self.assertIn("<i>Chào</i>.", path.read_text())
            self.assertEqual(srt.read_text(), source)

    def test_selected_audition_when_timestamps_match(self):
        from backend.jobs.pipeline import render
        with tempfile.TemporaryDirectory() as folder:
            job = dict(cache=folder, output=folder, movie="movie.mkv", voice="tone",
                       mode="audition", start_ms=1000, segment_id=2,
                       segments=[dict(ids=[i],start_ms=1000,end_ms=2000,text=str(i))
                                 for i in (1,2)])
            with patch("backend.jobs.pipeline.synthesize") as synth:
                render(job, ToneSpeech(), lambda *_:None)
                self.assertEqual(synth.call_args.args[1],"2")

    def test_previous_cue_conflict_does_not_block_selected_preview(self):
        from backend.jobs.pipeline import speech_track
        from backend.core.segments import Segment
        with tempfile.TemporaryDirectory() as folder:
            job = dict(cache=folder,duration_ms=5000,cap=1.25)
            segments = [Segment((1,),900,1000,"Một","tone"),
                        Segment((2,),1000,2000,"Hai","tone")]
            clips = speech_track(job, segments, ToneSpeech(), lambda *_:None, 1000, 4000)
            self.assertEqual([at for at,_ in clips], [1000])

    def test_review_all_conflicts_and_reuse_voice_on_retry(self):
        from backend.jobs.pipeline import render
        with tempfile.TemporaryDirectory() as folder:
            provider = ToneSpeech()
            job = dict(id="p", cache=folder, output=folder, movie="movie.mkv", voice="tone",
                       mode="full", duration_ms=1200, cap=1, include_mkv=False,
                       segments=[dict(ids=[i], start_ms=t, end_ms=t+100, text=text)
                                 for i, t, text in [(427, 0, "Chào"), (428, 100, "Bạn"),
                                                    (429, 200, "Khỏe không?")]])
            stages = []
            result = render(job, provider, lambda stage, *_: stages.append(stage))
            self.assertFalse(result["audio"])
            self.assertEqual([item["ids"][0] for item in result["issues"]], [427, 428])
            self.assertTrue(any("over limit" in stage for stage in stages))
            self.assertEqual(provider.calls, 3)
            job["segments"][0]["text"] = "A lô"
            render(job, provider, lambda *_: None)
            self.assertEqual(provider.calls, 4)
