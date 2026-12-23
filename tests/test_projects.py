from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from tempfile import TemporaryDirectory
from backend.projects import Projects


class Catalog:
    def voices(self):
        return [dict(id="lan",label="Lan",accent="",gender="")]


class ProjectsTest(TestCase):
    def test_edit_snapshot(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            movie=root/"sample.mkv"
            movie.touch()
            srt=root/"sample.srt"
            srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nChào.")
            info={"streams":[{"codec_type":"video"},{"index":1,"codec_type":"audio"}],
                  "format":{"duration":"10"}}
            with patch("backend.projects.probe",return_value=info):
                service=Projects(root/"db",root/"cache",root,Catalog())
                p=service.create(movie,srt)
                job=service.snapshot(dict(project_id=p["id"],mode="full"))
                self.assertEqual(job["expression"], "standard")
                service.update(p["id"], dict(expression="natural"))
                self.assertEqual(service.snapshot(dict(project_id=p["id"], mode="audio"))["expression"], "natural")
                with self.assertRaises(ValueError):
                    service.update(p["id"], dict(expression="unknown"))
                updated=service.update(p["id"],dict(edits={"1":"Xin chào."},offset_ms=30))
                self.assertEqual(updated["segments"][0]["start_ms"],30)
                self.assertEqual(job["segments"][0]["text"],"Chào.")
                with self.assertRaises(ValueError):
                    service.update(p["id"],dict(track=0))
                srt.write_text("changed")
                with self.assertRaises(ValueError):
                    service.snapshot(dict(project_id=p["id"],mode="full"))

    def test_matroska_absolute_end(self):
        from backend.projects import picture_duration
        data = {"format":{"duration":"32","format_name":"matroska,webm"}}
        self.assertEqual(picture_duration({"start_time":"1"},data),31000)
        self.assertEqual(picture_duration({"start_time":"1","duration":"30"},data),30000)
