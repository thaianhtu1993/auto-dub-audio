"""Fit measured speech to fixed movie timestamps."""

import math
from dataclasses import dataclass

from .segments import Segment


def fit(start_ms: int, stop_ms: int, clip_ms: int, cap: float) -> tuple[float, bool]:
    """Return playback speed and whether speech still overruns its window."""
    if not math.isfinite(cap) or cap < 1:
        raise ValueError("Timing requires a finite speed cap of at least 1")
    if clip_ms <= 0:
        raise ValueError("Timing requires a positive clip duration")
    available = stop_ms - start_ms
    if available <= 0:
        return cap, True
    required = max(1.0, clip_ms / available)
    return min(required, cap), required > cap


@dataclass(frozen=True)
class ScheduledClip:
    segment: Segment
    clip_ms: int
    speed: float
    required_speed: float
    source_overlap: bool

    @property
    def conflict(self) -> bool:
        return self.required_speed > self.speed


def schedule(
    segments: list[Segment], durations_ms: list[int], movie_ms: int, cap: float
) -> list[ScheduledClip]:
    """Use silence up to the following start, independent of subtitle end."""
    if len(segments) != len(durations_ms):
        raise ValueError("Timing requires one measured duration per segment")
    result = []
    for index, (segment, clip_ms) in enumerate(zip(segments, durations_ms)):
        following = segments[index + 1] if index + 1 < len(segments) else None
        stop_ms = min(movie_ms, following.start_ms) if following else movie_ms
        try:
            speed, conflict = fit(segment.start_ms, stop_ms, clip_ms, cap)
        except ValueError as error:
            raise ValueError(f"{error} for cues {segment.ids}") from error
        required = speed
        if conflict:
            available = stop_ms - segment.start_ms
            required = clip_ms / available if available > 0 else math.inf
        overlap = following is not None and segment.end_ms > following.start_ms
        result.append(ScheduledClip(segment, clip_ms, speed, required, overlap))
    return result


MAX_SHIFT_MS = 250


@dataclass(frozen=True)
class Placement:
    start_ms: int
    excess_ms: int


def place(segments: list[Segment], paced_ms: list[int], stop_ms: int,
          preview_start_ms: int = 0, preview_end_ms: int | None = None) -> list[Placement]:
    """Use measured silence only. Never propagate a delay past one neighbor."""
    if len(segments) != len(paced_ms) or any(ms <= 0 for ms in paced_ms):
        raise ValueError("Timing requires one positive paced duration per segment")
    boundaries = [s.start_ms for s in segments[1:]] + [stop_ms]
    previous_end = 0
    result = []
    for i, segment in enumerate(segments):
        start = segment.start_ms
        boundary = boundaries[i]
        earliest = max(previous_end, start - MAX_SHIFT_MS)
        if preview_end_ms is not None and start >= preview_end_ms:
            earliest = start
        if start >= preview_start_ms:
            earliest = max(earliest, preview_start_ms)
        # A delayed neighbor must still finish inside its own original window.
        # Keep context outside a preview from pushing the selected line later.
        spare = 0
        if (i + 1 < len(segments) and preview_start_ms <= start < boundary
                and (preview_end_ms is None or boundary < preview_end_ms)):
            spare = max(0, boundaries[i + 1] - boundary - paced_ms[i + 1])
        at = max(earliest, min(start, boundary - paced_ms[i]))
        excess = max(0, at + paced_ms[i] - boundary - min(MAX_SHIFT_MS, spare))
        result.append(Placement(at, excess))
        # A line awaiting edits cannot force unrelated lines into review.
        previous_end = boundary if excess else at + paced_ms[i]
    return result
