import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from backend.desktop import Desktop


class DesktopTest(unittest.TestCase):
    def test_only_selected_file_of_requested_type(self):
        with TemporaryDirectory() as work:
            folder = Path(work)
            movie = folder/"Phim Việt.mkv"
            movie.touch()
            bridge = Desktop(folder, lambda kind: movie)
            item = bridge.pick("movie")
            self.assertEqual(item["name"],movie.name)
            self.assertEqual(bridge.resolve(item["id"], "movie"), movie.resolve(strict=True))
            for key, kind in [(item["id"],"srt"),(str(movie),"movie")]:
                with self.assertRaises(ValueError):
                    bridge.resolve(key,kind)
            with self.assertRaises(ValueError):
                bridge.pick("srt")
            movie.unlink()
            with self.assertRaises(ValueError):
                bridge.resolve(item["id"],"movie")

    def test_cancel(self):
        self.assertIsNone(Desktop(Path("."),lambda _:None).pick("srt"))

    def test_failed_download_keeps_previous_catalog(self):
        import os
        from unittest.mock import patch
        from subprocess import CompletedProcess

        with TemporaryDirectory() as work:
            folder = Path(work)
            catalog = folder/"voices.json"
            catalog.write_text("previous")
            def download(command, **kwargs):
                Path(kwargs["env"]["DUB_VOICES"]).write_text("candidate")
                return CompletedProcess(command, int(command[-1]=="backend.voice_check"))

            with patch.dict(os.environ, {"DUB_VOICES":str(catalog)}), patch(
                "backend.desktop.subprocess.run", side_effect=download
            ), self.assertRaises(ValueError):
                Desktop(folder,None).prepare()
            self.assertEqual(catalog.read_text(),"previous")
