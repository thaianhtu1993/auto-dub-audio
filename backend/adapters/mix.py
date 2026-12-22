"""Stream narration and its gain envelope into an audio-only FFmpeg graph."""

from array import array
import math
from pathlib import Path
import subprocess

from backend.adapters.process import FLAGS
from typing import Iterator
import wave

SAMPLES_PER_MS = 48


def gain(ms: int, spans: list[tuple[int, int]], floor: float) -> float:
    weight = max((min(1, (ms-a+200)/200, (b+500-ms)/500)
                  for a, b in spans), default=0)
    return 1 - (1-floor) * max(0, weight)


def _speech(path: Path) -> array:
    with wave.open(str(path)) as wav:
        if (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) == (48000, 1, 2):
            raw = wav.readframes(wav.getnframes())
            if len(raw) != 2 * wav.getnframes():
                raise ValueError(f"Mix received truncated speech {path.name}")
        else:
            raw = subprocess.check_output([
                "ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", "48000",
                "-f", "s16le", "-"
            ], creationflags=FLAGS)
    samples = array("h", raw)
    rms = math.sqrt(sum(x*x for x in samples) / max(1, len(samples)))
    if rms < 1:
        raise ValueError(f"Mix received silent speech {path.name}")
    return array("f", (x * (.125 / rms) for x in samples))


def _blocks(start_ms: int, end_ms: int, clips: list[tuple[int, Path]],
            floor: float) -> Iterator[array]:
    pending = sorted(clips, reverse=True)
    active: list[tuple[int, array]] = []
    for left in range(start_ms, end_ms, 1000):
        right = min(left + 1000, end_ms)
        while pending and pending[-1][0] < right + 200:
            at, path = pending.pop()
            active.append((at, _speech(path)))
        active = [(at, data) for at, data in active
                  if (left-at-500)*SAMPLES_PER_MS < len(data)]
        spans = [(at, at + math.ceil(len(data)/SAMPLES_PER_MS)) for at, data in active]
        # Interleave two independent mono signals on stdin. Keep absolute
        # coordinates so a preview can begin mid-line or during recovery.
        frames = (right-left)*SAMPLES_PER_MS
        block = array("f", [1, 0]) * frames
        if spans:
            for ms in range(left, right):
                i = 2*(ms-left)*SAMPLES_PER_MS
                block[i:i+2*SAMPLES_PER_MS:2] = array("f", [gain(ms, spans, floor)]) * SAMPLES_PER_MS
            for at, data in active:
                offset = (at-left)*SAMPLES_PER_MS
                for i in range(max(0, offset), min(frames, offset+len(data))):
                    block[2*i+1] += data[i-offset]
        yield block


def mix(movie: Path, track: int, origin_ms: int, start_ms: int, end_ms: int,
        clips: list[tuple[int, Path]], floor: float, destination: Path) -> None:
    if start_ms < 0 or end_ms <= start_ms or not 0 <= floor <= 1 or track < 0:
        raise ValueError("Invalid mix bounds, gain or track")
    frames = (end_ms-start_ms)*SAMPLES_PER_MS
    # Keep input timestamps through seeking. first_pts inserts leading silence
    # or trims early audio. Both amix inputs last exactly the same duration,
    # so undo its default averaging before limiting with 5 ms lookahead.
    graph = (
        f"[0:{track}]asetpts=PTS-({origin_ms+start_ms})/1000/TB,"
        "aresample=48000:async=1:first_pts=0,aformat=channel_layouts=stereo,"
        f"apad,atrim=end_sample={frames}[bg];"
        "[1:a]asplit[g][s];[g]pan=stereo|c0=c0|c1=c0[env];"
        "[s]pan=stereo|c0=c1|c1=c1[voice];"
        "[bg][env]amultiply[duck];[duck][voice]amix=duration=shortest,"
        "volume=2,apad=pad_len=240,alimiter=limit=0.8:level=0:attack=5,"
        "atrim=start_sample=240,asetpts=PTS-STARTPTS[out]"
    )
    seek = ["-noaccurate_seek", "-seek_timestamp", "1", "-ss", str((origin_ms+start_ms)/1000)] if start_ms else []
    command = [
        "ffmpeg", "-v", "error", "-xerror", "-copyts", *seek, "-vn", "-i", movie,
        "-f", "f32le", "-ar", "48000", "-ac", "2", "-i", "pipe:0",
        "-filter_complex", graph, "-map", "[out]", "-c:a", "aac", "-b:a", "192k",
        "-f", "ipod", "-n", destination,
    ]
    with subprocess.Popen(command, creationflags=FLAGS, stdin=subprocess.PIPE) as process:
        assert process.stdin is not None
        with process.stdin:
            for block in _blocks(start_ms, end_ms, clips, floor):
                process.stdin.write(block)
        if process.wait():
            raise ValueError(f"Mix failed on track {track}")
