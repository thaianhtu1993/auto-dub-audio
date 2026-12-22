from pathlib import Path
import tempfile
import threading
import time
import unittest

from backend.jobs.store import Store
from backend.jobs.worker import Worker
from backend.jobs.clips import synthesize
from tests.test_clips import ToneSpeech


class StoreTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.db = Store(self.root / "jobs.db")

    def wait(self, job, state):
        limit = time.monotonic() + 3
        while time.monotonic() < limit:
            row = self.db.get(job)
            if row["state"] == state:
                return row
            time.sleep(.01)
        self.fail(str(row))

    def test_contract(self):
        job = self.db.submit({"mode": "audio"})
        self.assertEqual(self.db.claim(), job)
        self.assertIsNone(self.db.claim())
        with self.assertRaisesRegex(ValueError, job):
            self.db.submit({})

    def test_restart(self):
        settings = {"floor": .2}
        job = self.db.submit(settings)
        settings["floor"] = .5
        self.db.claim()
        worker = Worker(Store(self.db.path), lambda payload, progress: payload)
        worker.start()
        self.addCleanup(worker.stop)
        self.wait(job, "interrupted")
        with self.assertRaises(ValueError):
            Worker(self.db, lambda *_: {}).start()
        self.db.command(job, "resume")
        self.assertEqual(self.wait(job, "completed")["result"], {"floor": .2})

    def test_resume_and_gain_change(self):
        provider = ToneSpeech()
        ready = threading.Event()
        release = threading.Event()

        def run(payload, progress):
            path = synthesize(provider, "Đi", "tone", self.root)
            ready.set()
            release.wait(2)
            progress("speech", 1, 1)
            return {"paths": [str(path)]}

        worker = Worker(self.db, run)
        worker.start()
        self.addCleanup(worker.stop)
        job = self.db.submit({"floor": .2})
        self.assertTrue(ready.wait(2))
        self.db.command(job, "pause")
        release.set()
        paused = self.wait(job, "paused")
        self.assertEqual(paused["done"], 1)
        next(self.root.glob("*.wav")).write_bytes(b"bad")
        self.db.command(job, "resume")
        self.assertGreater(self.wait(job, "completed")["seq"], paused["seq"])
        self.wait(self.db.submit({"floor": .5}), "completed")
        self.assertEqual(provider.calls, 2)

    def test_cancel_and_failure(self):
        job = self.db.submit({})
        self.db.command(job, "cancel")
        self.assertIsNone(self.db.active())
        with self.assertRaises(ValueError):
            self.db.command(job, "resume")

        def run(payload, progress):
            progress("speech", 0, 1)
            raise ValueError("cue 3")

        worker = Worker(self.db, run)
        worker.start()
        self.addCleanup(worker.stop)
        failed = self.wait(self.db.submit({}), "failed")
        self.assertIn("cue 3", failed["error"])
        self.assertEqual(failed["stage"], "speech")

    def test_running_cancel_waits_for_checkpoint(self):
        started = threading.Event()
        release = threading.Event()

        def run(payload, progress):
            started.set()
            release.wait(2)
            progress("mix", 1, 1)
            return {"paths": ["unexpected"]}

        worker = Worker(self.db, run)
        worker.start()
        self.addCleanup(worker.stop)
        job = self.db.submit({})
        self.assertTrue(started.wait(2))
        self.db.command(job, "cancel")
        self.assertEqual(self.db.active(), job)
        release.set()
        self.assertIsNone(self.wait(job, "cancelled")["result"])
        self.assertIsNone(self.db.active())

    def test_timing_review_releases_job_and_keeps_issues(self):
        job = self.db.submit({})
        self.db.claim()
        result = dict(audio=False, paths=[], issues=[dict(ids=[427], excess_ms=120)])
        self.db.finish(job, result)
        row = self.db.get(job)
        self.assertEqual(row["state"], "review")
        self.assertEqual(row["result"], result)
        self.assertIsNone(row["error"])
        self.assertIsNone(self.db.active())
        self.db.submit({})
