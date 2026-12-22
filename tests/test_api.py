from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import Mock, patch

from backend.api.files import list_files, resolve_file
from backend.jobs.store import Store


class ApiTest(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.root = self.home / "Movies"
        self.root.mkdir()
        self.movie = self.root / "Việt.mkv"
        self.movie.touch()

    def test_browser_rechecks_symlinks(self):
        token = list_files(self.root, "")["entries"][0]["id"]
        self.assertEqual(resolve_file(self.root, token, "movie"), self.movie.resolve(strict=True))
        with self.assertRaises(ValueError):
            resolve_file(self.root, "../secret")
        self.movie.unlink()
        outside = self.home / "secret.mkv"
        outside.touch()
        self.movie.symlink_to(outside)
        self.assertFalse(list_files(self.root, "")["entries"])
        with self.assertRaises(ValueError):
            resolve_file(self.root, token)

    @skipUnless(find_spec("fastapi") and find_spec("httpx"), "requires FastAPI and httpx")
    def test_local_jobs_and_range(self):
        from fastapi.testclient import TestClient
        from backend.api.app import create_app

        (self.root / "film.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nChào.")
        info = {"streams": [{"codec_type": "video"}, {"index": 1, "codec_type": "audio"}],
                "format": {"duration": "10"}}
        provider = Mock()
        provider.voices.return_value = [{"id": "lan"}]
        api = create_app(self.root, self.home / "out", self.home, provider)
        with (patch("backend.api.app.Worker"), patch("backend.projects.probe", return_value=info),
              TestClient(api, base_url="http://localhost") as client):
            for headers in [{"Host": "outside"}, {"Origin": "http://outside"}]:
                self.assertEqual(client.get("/files", headers=headers).status_code, 403)
            files = client.get("/files").json()["entries"]
            project = client.post("/projects", json={f["kind"]: f["id"] for f in files}).json()
            body = dict(project_id=project["id"], mode="audio")
            response = client.post("/jobs", json=body)
            self.assertEqual(response.status_code, 202)
            job = response.json()["id"]
            self.assertEqual(client.post("/jobs", json=body).status_code, 409)
            self.assertEqual(client.delete(f"/projects/{project['id']}/cache").status_code, 409)
            store = Store(self.home / "studio.sqlite3")
            self.assertEqual(store.claim(), job)
            path = self.home / "cache" / "sample.wav"
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b"012345")
            store.finish(job, dict(paths=[], audio=True, audio_path=str(path)))
            response = client.get(f"/audio/{job}", headers={"Range": "bytes=1-3"})
            self.assertEqual((response.status_code, response.content), (206, b"123"))
            events = client.get(f"/jobs/{job}/events", headers={"Last-Event-ID": "1"}).text
            self.assertIn("completed", events)
            self.assertNotIn("audio_path", events)
            self.assertNotIn("payload", events)
            self.assertNotIn("id: 1\n", events)
            review = store.submit({})
            self.assertEqual(store.claim(), review)
            store.finish(review, dict(paths=[], audio=False, issues=[dict(ids=[427], excess_ms=8)]))
            events = client.get(f"/jobs/{review}/events").text
            self.assertIn("review", events)
            self.assertIn("427", events)

    @skipUnless(find_spec("fastapi") and find_spec("httpx"), "requires FastAPI and httpx")
    def test_desktop_session(self):
        from fastapi.testclient import TestClient
        from backend.api.app import create_app
        from backend.desktop import Desktop

        desktop = Desktop(self.home, lambda _: self.movie)
        app = create_app(self.root,self.home/"out",self.home,Mock(),desktop)
        with TestClient(app,base_url="http://127.0.0.1:18763") as client:
            self.assertEqual(client.post("/desktop/pick/movie").status_code,403)
            client.get("/launch/"+desktop.token,follow_redirects=False)
            self.assertEqual(client.get("/files").status_code,403)
            movie = client.post("/desktop/pick/movie").json()
            self.assertEqual(desktop.resolve(movie["id"], "movie"), self.movie.resolve(strict=True))
