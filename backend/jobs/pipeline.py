"""One render path for audition, mixed preview, video excerpt and full export."""
from contextlib import contextmanager
from pathlib import Path
import shutil
import subprocess

from backend.adapters.process import FLAGS
from uuid import uuid4

from backend.adapters.media import check_space, probe, publish
from backend.core.cues import parse_srt
from backend.core.expression import DEFAULT_EXPRESSION, expression_speed
from backend.core.segments import Segment
from backend.core.timing import fit, place, schedule
from backend.jobs.clips import clip_key, duration_ms, synthesize


@contextmanager
def temporary(target: Path):
    path = target.with_name(f".{uuid4().hex}{target.suffix}")
    try:
        yield path
    finally:
        path.unlink(missing_ok=True)


def srt_time(ms: int) -> str:
    return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}"


@contextmanager
def shifted_srt(source: Path, offset: int, duration: int, cache: Path):
    if offset == 0:
        yield source
        return
    cues = parse_srt(source.read_bytes(), offset, duration)
    with temporary(cache / "adjusted.srt") as adjusted:
        adjusted.write_text("\n\n".join(
            f"{c.id}\n{srt_time(c.start_ms)} --> {srt_time(c.end_ms)}\n{c.display}"
            for c in cues), encoding="utf-8")
        yield adjusted


def pace(audio: Path, speed: float) -> Path:
    key = clip_key(dict(source=audio.name, speed=speed, rate=48000))
    target = audio.with_name(f"paced-{key}.wav")
    try:
        duration_ms(target)
    except (ValueError, FileNotFoundError):
        with temporary(target) as part:
            command = ["ffmpeg","-nostdin","-v","error","-i",audio]
            if speed != 1:
                command.extend(["-af", f"atempo={speed}"])
            subprocess.run([*command,"-ac","1","-ar","48000","-c:a","pcm_s16le",part],creationflags=FLAGS,check=True)
            duration_ms(part)
            part.replace(target)
    return target


def validate(path: Path, expected_ms: int, audio_count=1, video=False):
    info = probe(path)
    kinds = [s["codec_type"] for s in info["streams"]]
    if kinds.count("audio") != audio_count or ("video" in kinds) != video:
        raise ValueError(f"Unexpected tracks in {path.name}")
    actual = float(info["format"].get("duration",0))*1000
    if not abs(actual-expected_ms) <= 100:
        raise ValueError(f"Expected {expected_ms} ms but got {actual:.0f} ms")


class TimingReview(Exception):
    def __init__(self, issues: list[dict]):
        super().__init__("Timing needs review")
        self.issues = issues


def speech_track(job, segments, provider, progress, start, end):
    selected = [s for s in segments if start <= s.start_ms < end+200]
    # Include the preceding segment for its release envelope and the next
    # timestamp as a boundary without synthesizing the rest of the film.
    before = [s for s in segments if s.start_ms < start]
    selected = before[-1:] + selected
    stop = next((s.start_ms for s in segments if s.start_ms >= end+200),job["duration_ms"])
    raw = []
    durations = []
    tight = 0
    boundaries = [s.start_ms for s in selected[1:]] + [stop]
    for i, segment in enumerate(selected):
        notice = f" · {tight} over limit before auto timing" if tight else ""
        progress(f"Voice · cue {segment.ids[0]}{notice}", i, len(selected))
        try:
            path = synthesize(provider, segment.text, segment.voice, Path(job["cache"]))
            raw.append(path)
            durations.append(duration_ms(path))
            if start <= segment.start_ms < end:
                tight += int(fit(segment.start_ms, boundaries[i], durations[-1], job["cap"])[1])
        except Exception as exc:
            raise ValueError(f"Speech failed at cue {segment.ids[0]}: {exc}") from exc

    plan = schedule(selected, durations, stop, job["cap"])
    paced_paths = []
    lengths = []
    for i, (item, path) in enumerate(zip(plan, raw)):
        progress("Auto timing", i, len(raw))
        room = boundaries[i] - item.segment.start_ms
        preferred = expression_speed(job.get("expression", DEFAULT_EXPRESSION), item.segment,
                                     boundaries[i], item.clip_ms, job["cap"])
        speed = max(item.speed, preferred) if item.speed > 1 else preferred
        try:
            paced = pace(path, speed)
            # atempo rounds to sample windows. Measure before borrowing silence.
            for _ in range(2):
                length = duration_ms(paced)
                if length <= room or speed >= job["cap"]:
                    break
                speed = 1.0 if speed < 1 else min(job["cap"], speed * (length + 10) / room)
                paced = pace(path, speed)
            lengths.append(duration_ms(paced))
            paced_paths.append(paced)
        except Exception as exc:
            raise ValueError(f"Timing failed at cue {item.segment.ids[0]}: {exc}") from exc

    placements = place(selected, lengths, stop, start, end)
    clips = []
    issues = []
    for segment, placement, path in zip(selected, placements, paced_paths):
        if placement.excess_ms:
            if start <= segment.start_ms < end:
                issues.append(dict(ids=segment.ids, start_ms=segment.start_ms,
                                   excess_ms=placement.excess_ms))
            continue
        clips.append((placement.start_ms, path))
    if issues:
        raise TimingReview(issues)
    return clips


def cached_mix(job, clips, start, end):
    from backend.adapters.mix import mix
    key = clip_key(dict(source=job["movie_stamp"],track=job["track"],origin=job["origin_ms"],
                        start=start,end=end,volume=job["floor"],clips=[(t,p.name) for t,p in clips]))
    audio = Path(job["cache"])/f"{key}.m4a"
    if audio.exists():
        try:
            validate(audio,end-start)
            return audio
        except ValueError:
            audio.unlink()
    with temporary(audio) as part:
        mix(Path(job["movie"]),job["track"],job["origin_ms"],start,end,clips,job["floor"],part)
        validate(part,end-start)
        part.replace(audio)
    return audio


def render(job, provider, progress):
    from backend.adapters.export import export_clip, export_full
    from backend.jobs.render import window
    cache, output = Path(job["cache"]), Path(job["output"])
    cache.mkdir(parents=True,exist_ok=True)
    movie = Path(job["movie"])
    segments = [Segment(tuple(s["ids"]),s["start_ms"],s["end_ms"],s["text"],job["voice"])
                for s in job["segments"]]
    mode = job["mode"]
    if mode == "audition":
        segment = next(s for s in segments if s.start_ms == job["start_ms"]
                       and job.get("segment_id") in (None, s.ids[0]))
        progress("Voice sample",0,1)
        path = synthesize(provider,segment.text,segment.voice,cache)
        mode_setting = job.get("expression", DEFAULT_EXPRESSION)
        if mode_setting != "standard":
            index = segments.index(segment)
            boundary = (segments[index + 1].start_ms if index + 1 < len(segments)
                        else job["duration_ms"])
            speed = expression_speed(mode_setting, segment, boundary, duration_ms(path), job["cap"])
            if speed != 1:
                path = pace(path, speed)
        return dict(paths=[],audio=True,audio_path=str(path))

    full = mode == "full"
    start,end = (0,job["duration_ms"]) if full else window(job["start_ms"],job["seconds"],job["duration_ms"])
    size = end-start
    check_space(cache, size*300)
    try:
        clips = speech_track(job,segments,provider,progress,start,end)
    except TimingReview as review:
        progress("Timing review", len(review.issues), len(review.issues))
        return dict(paths=[], audio=False, issues=review.issues, project_id=job["id"])
    progress("Mixing",len(clips),len(clips))
    audio = cached_mix(job,clips,start,end)
    result = dict(paths=[],audio=True,audio_path=str(audio))
    progress("Preparing export",len(clips),len(clips))
    if mode == "audio":
        return result
    output.mkdir(parents=True,exist_ok=True)
    base = movie.stem
    audio_dest = output/f"{base}.vi.m4a"

    def save_audio():
        check_space(output,audio.stat().st_size)
        with temporary(audio_dest) as part:
            shutil.copyfile(audio,part)
            saved = publish(part,audio_dest)
        result["paths"].append(str(saved))
        result["audio_path"] = str(saved)

    if full and not job["include_mkv"]:
        save_audio()
        return result

    if full:
        dest = output/f"{base}.ThuyetMinh.mkv"
    else:
        stamp = srt_time(start).split(",")[0].replace(":","-")
        dest = output/f"{base}.preview.{stamp}.{job['seconds']}s.mkv"
    progress("Packaging video",len(clips),len(clips))
    with temporary(dest) as part:
        try:
            check_space(output, int(movie.stat().st_size*size/job["duration_ms"])+2*audio.stat().st_size)
            if full:
                with shifted_srt(Path(job["srt"]),job["offset_ms"],end,cache) as subtitle:
                    export_full(movie,audio,subtitle,part)
            else:
                export_clip(movie,audio,start,end,part)
            validate(part,size,len(job["tracks"])+1 if full else 1,True)
        except Exception as exc:
            part.unlink(missing_ok=True)
            progress("Recovering mix",len(clips),len(clips))
            if full:
                save_audio()
            raise ValueError(f"MKV failed. Mix retained at {result['audio_path']}. {exc}") from exc
        progress("Publishing",len(clips),len(clips))
        if full:
            save_audio()
        result["paths"].append(str(publish(part,dest)))
    return result
