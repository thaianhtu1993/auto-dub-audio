"""Persistent project settings and immutable worker inputs."""
import json
from contextlib import closing
import shutil
import sqlite3
from dataclasses import asdict
from pathlib import Path
from uuid import uuid4

from backend.adapters.media import probe
from backend.core.expression import DEFAULT_EXPRESSION, EXPRESSIONS
from backend.core.cues import parse_srt
from backend.core.segments import group


def fingerprint(path):
    stat = Path(path).stat()
    return [stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns]


def verify_sources(data):
    for key in ("movie", "srt"):
        path = Path(data[key])
        if path.resolve() != path or fingerprint(path) != data[key + "_stamp"]:
            raise ValueError(f"{key} changed. Open the project again.")


def picture_duration(video: dict, info: dict) -> int:
    """Matroska Segment Duration includes the lead-in before first picture."""
    container = info["format"]
    if video.get("duration"):
        length = float(video["duration"])
    else:
        length = float(container.get("duration", 0))
        if "matroska" in container.get("format_name", ""):
            length -= float(video.get("start_time", 0))
    if length <= 0:
        raise ValueError("Movie has no measurable picture duration")
    return round(length * 1000)


class Projects:
    def __init__(self, db, cache, output, provider):
        self.db, self.cache, self.output, self.provider = db, cache, output, provider
        with closing(sqlite3.connect(db)) as con, con:
            con.execute("CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY, data TEXT)")

    def voices(self):
        return self.provider.voices()

    def create(self, movie, srt, offset_ms=0):
        movie, srt = movie.resolve(), srt.resolve()
        info = probe(movie)
        video = next((s for s in info["streams"] if s["codec_type"] == "video"
                      and not s.get("disposition", {}).get("attached_pic")), None)
        tracks = [{"index": s["index"], "label": f"#{s['index']} · {s.get('tags', {}).get('language', 'Audio')} · {s.get('codec_name','')}"}
                  for s in info["streams"] if s["codec_type"] == "audio"]
        if not video or not tracks:
            raise ValueError("Select a movie with both picture and audio")
        origin = float(video.get("start_time", 0))
        voices = self.voices()
        data = dict(id=uuid4().hex, movie=str(movie), srt=str(srt), title=movie.name,
                    movie_stamp=fingerprint(movie), srt_stamp=fingerprint(srt),
                    duration_ms=picture_duration(video,info), origin_ms=round(origin*1000),
                    tracks=tracks, track=tracks[0]["index"], offset_ms=offset_ms,
                    voice=voices[0]["id"] if voices else "", floor=.2, cap=1.25, edits={})
        return self._save(data)

    def _save(self, data):
        verify_sources(data)
        if data["track"] not in [t["index"] for t in data["tracks"]]:
            raise ValueError("Select an available audio track")
        if not 0 <= data["floor"] <= 1 or not 1 <= data["cap"] <= 1.5:
            raise ValueError("Volume or speed out of range")
        if data.setdefault("expression", DEFAULT_EXPRESSION) not in EXPRESSIONS:
            raise ValueError("Unknown voice expression")
        subtitle = Path(data["srt"])
        if subtitle.stat().st_size > 16*1024*1024:
            raise ValueError("SRT exceeds 16 MiB")
        cues = sorted(parse_srt(subtitle.read_bytes(), data["offset_ms"], data["duration_ms"]),
                      key=lambda c: c.start_ms)
        display = {c.id: c.display for c in cues}
        edits = {int(k):v for k,v in data["edits"].items()}
        segments = group(cues, data["voice"], edits)
        if edits.keys() - {s.ids[0] for s in segments}:
            raise ValueError("Unknown segment edit")
        data["segments"] = []
        for i, segment in enumerate(segments):
            row = asdict(segment)
            row["display"] = " ".join(display[n] for n in segment.ids)
            if i and segment.start_ms < segments[i-1].end_ms:
                row["warnings"] += ("Source timestamps overlap",)
            data["segments"].append(row)
        with closing(sqlite3.connect(self.db)) as con, con:
            con.execute("INSERT OR REPLACE INTO projects VALUES (?,?)", (data["id"],json.dumps(data)))
        return self.get(data["id"])

    def _load(self, project_id):
        with closing(sqlite3.connect(self.db)) as con, con:
            row = con.execute("SELECT data FROM projects WHERE id=?", (project_id,)).fetchone()
        if not row:
            raise ValueError("Unknown project")
        return {"expression": DEFAULT_EXPRESSION, **json.loads(row[0])}

    def get(self, project_id):
        hidden = {"movie","srt","movie_stamp","srt_stamp","origin_ms"}
        return {k:v for k,v in self._load(project_id).items() if k not in hidden}

    def update(self, project_id, patch):
        if patch.keys() - {"track","offset_ms","edits","floor","cap","voice","expression"}:
            raise ValueError("Unexpected project setting")
        return self._save(self._load(project_id) | patch)

    def snapshot(self, request):
        data = self._load(request["project_id"])
        verify_sources(data)
        if data["voice"] not in [v["id"] for v in self.voices()]:
            raise ValueError("Select an installed narrator")
        mode = request["mode"]
        start = request.get("start_ms",0)
        if mode not in ("full","audio","clip","audition"):
            raise ValueError("Unknown render mode")
        if mode != "full" and start not in {s["start_ms"] for s in data["segments"]}:
            raise ValueError("Choose a segment first")
        segment_id = request.get("segment_id")
        if mode == "audition" and segment_id is not None and not any(
            row["start_ms"] == start and row["ids"][0] == segment_id for row in data["segments"]
        ):
            raise ValueError("Selected segment changed. Refresh the project.")
        return dict(data,mode=mode,start_ms=start,segment_id=segment_id,seconds=request.get("seconds",30),
                    include_mkv=request.get("include_mkv",False),
                    cache=str(self.cache/data["id"]),output=str(self.output))

    def clear(self, project_id):
        folder = self.cache/self._load(project_id)["id"]
        if folder.exists():
            shutil.rmtree(folder)

    def run(self, payload, progress):
        from backend.jobs.pipeline import render
        verify_sources(payload)
        return render(payload, self.provider, progress)
