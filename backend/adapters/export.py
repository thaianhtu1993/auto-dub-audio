"""Package an existing AAC mix. The caller publishes completed MKVs."""

from pathlib import Path
import subprocess

from backend.adapters.process import FLAGS

from backend.adapters.media import probe


def _input(path: Path) -> list[str]:
    return ["-protocol_whitelist", "file", "-i", str(path.absolute())]


def _mux(args: list[str], destination: Path) -> dict:
    process = subprocess.run(
        ["ffmpeg", "-nostdin", "-n", "-v", "error", "-xerror", *args,
         "-f", "matroska", destination.absolute()], creationflags=FLAGS, capture_output=True,
    )
    if process.returncode:
        raise ValueError("MKV export failed " + process.stderr.decode(errors="replace").strip())
    return probe(destination)


def _origin(data: dict) -> tuple[dict, float]:
    video = next(s for s in data["streams"] if s["codec_type"] == "video"
                 and not s["disposition"]["attached_pic"])
    # FFmpeg subtracts the container start from each input independently.
    offset = float(video.get("start_time", 0)) - float(data["format"].get("start_time", 0))
    return video, offset


def export_full(movie: Path, audio: Path, srt: Path, destination: Path) -> None:
    data = probe(movie)
    _, offset = _origin(data)
    streams = data["streams"]
    for stream in streams:
        if (stream["codec_type"] not in ("video", "audio", "subtitle", "attachment")
                or stream.get("codec_name") in (None, "mov_text", "eia_608")):
            raise ValueError(f"Incompatible MKV stream {stream['index']} {stream.get('codec_name')}")
    tracks = sum(s["codec_type"] == "audio" for s in streams)
    subs = sum(s["codec_type"] == "subtitle" for s in streams)
    args = [*_input(movie), "-itsoffset", str(offset), *_input(srt),
            "-itsoffset", str(offset), *_input(audio),
            "-map", "0", "-map", "1:s:0", "-map", "2:a:0", "-c", "copy",
            f"-metadata:s:s:{subs}", "language=vie",
            f"-metadata:s:a:{tracks}", "language=vie",
            f"-metadata:s:a:{tracks}", "title=Thuyết minh"]
    for index in range(tracks):
        args.extend([f"-disposition:a:{index}", "-default"])
    args.extend([f"-disposition:a:{tracks}", "default"])
    # Sparse subtitles can trigger FFmpeg's timed queue flush before the
    # separate AAC input catches up. Wait for packets from every stream.
    args.extend(["-max_interleave_delta", "0"])
    result = _mux(args, destination)
    if len(result["streams"]) != len(streams) + 2:
        raise ValueError("MKV export missing streams")


def _keyframe(movie: Path, pts: float) -> bool:
    result = subprocess.run([
        "ffprobe", "-v", "error", "-protocol_whitelist", "file", "-select_streams", "V:0",
        "-read_intervals", f"{pts}%+#1", "-show_entries", "packet=pts_time,flags",
        "-of", "csv=p=0", movie.absolute(),
    ], creationflags=FLAGS, capture_output=True, text=True)
    time, _, flags = result.stdout.partition(",")
    return "K" in flags and time != "N/A" and abs(float(time) - pts) < .0005


def export_clip(movie: Path, audio: Path, start_ms: int, end_ms: int, destination: Path) -> None:
    video, offset = _origin(probe(movie))
    seek = offset + start_ms / 1000
    duration = (end_ms - start_ms) / 1000
    # Reordered frames may depend on pictures outside the selected interval.
    clean = not video.get("has_b_frames") and _keyframe(
        movie, float(video.get("start_time", 0)) + start_ms / 1000)
    if clean:
        encoding = ["-c:v", "copy"]
    else:
        encoding = ["-c:v", "libx264", "-preset", "veryfast", "-bf", "0",
                    "-vf", "setpts=PTS-STARTPTS,scale=w=min(1280\\,iw):h=min(720\\,ih):"
                    "force_original_aspect_ratio=decrease,pad=ceil(iw/2)*2:ceil(ih/2)*2"]
    result = _mux(["-ss", str(seek), "-t", str(duration), *_input(movie), *_input(audio),
                   "-map", f"0:{video['index']}", "-map", "1:a:0", "-map_chapters", "-1",
                   *encoding, "-c:a", "copy", "-metadata:s:a:0", "language=vie"], destination)
    if (len(result["streams"]) != 2 or
            abs(float(result["format"]["duration"]) - duration) > .1):
        raise ValueError("Invalid preview streams or duration")
