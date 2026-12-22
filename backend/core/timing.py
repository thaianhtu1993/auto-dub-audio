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


def require_resolved(clips: list[ScheduledClip]) -> None:
    """Gate finalization while allowing conflicted schedules to be reviewed."""
    conflicts = [
        f"cues {item.segment.ids} at {item.segment.start_ms} ms require {item.required_speed}x"
        for item in clips if item.conflict
    ]
    if conflicts:
        raise ValueError("Timing conflicts: " + "; ".join(conflicts))
