"""One render path for audition, mixed preview, video excerpt and full export."""
from contextlib import contextmanager
from pathlib import Path
import shutil
import subprocess

from backend.adapters.process import FLAGS
from uuid import uuid4

from backend.adapters.media import check_space, probe, publish
from backend.core.cues import parse_srt
from backend.core.segments import Segment
from backend.core.timing import schedule, require_resolved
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
            if speed > 1:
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


def speech_track(job, segments, provider, progress, start, end):
    selected = [s for s in segments if start <= s.start_ms < end+200]
    # Include the preceding segment for its release envelope and the next
    # timestamp as a boundary without synthesizing the rest of the film.
    before = [s for s in segments if s.start_ms < start]
    selected = before[-1:] + selected
    stop = next((s.start_ms for s in segments if s.start_ms >= end+200),job["duration_ms"])
    raw = []
    for i, segment in enumerate(selected):
        progress(f"Voice · cue {segment.ids[0]}",i,len(selected))
        try:
            raw.append(synthesize(provider,segment.text,segment.voice,Path(job["cache"])))
        except Exception as exc:
            raise ValueError(f"Speech failed at cue {segment.ids[0]}: {exc}") from exc
    progress("Timing",len(raw),len(raw))
    plan = schedule(selected,[duration_ms(p) for p in raw],stop,job["cap"])
    # Out-of-window neighbors contribute only ducking context. An unresolved
    # neighbor has no valid envelope and must not prevent reviewing this range.
    require_resolved([item for item in plan if start <= item.segment.start_ms < end])
    clips = []
    for index,(item,path) in enumerate(zip(plan,raw)):
        if item.conflict:
            continue
        progress("Pacing",index,len(raw))
        boundary = selected[index+1].start_ms if index+1<len(selected) else stop
        room = boundary-item.segment.start_ms
        speed = item.speed
        paced = pace(path,speed)
        # atempo rounds to sample windows. Recheck real duration before mixing.
        for _ in range(2):
            length = duration_ms(paced)
            if length <= room or speed >= job["cap"]:
                break
            speed = min(job["cap"],speed*(length+10)/room)
            paced = pace(path,speed)
        if duration_ms(paced) > room:
            if not start <= item.segment.start_ms < end:
                continue
            raise ValueError(f"Cue {item.segment.ids[0]} overruns at {item.segment.start_ms} ms. Shorten the spoken text.")
        clips.append((item.segment.start_ms,paced))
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
        return dict(paths=[],audio=True,audio_path=str(path))

    full = mode == "full"
    start,end = (0,job["duration_ms"]) if full else window(job["start_ms"],job["seconds"],job["duration_ms"])
    size = end-start
    check_space(cache, size*300)
    clips = speech_track(job,segments,provider,progress,start,end)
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
