"""Group adjacent subtitle fragments before applying per-segment spoken edits."""

import re
from dataclasses import dataclass

from backend.core.cues import Cue


@dataclass(frozen=True)
class Segment:
    ids: tuple[int, ...]
    start_ms: int
    end_ms: int
    text: str
    voice: str
    speaker: str | None = None
    warnings: tuple[str, ...] = ()


_DIRECTION = re.compile(r"\[[^\]]+\]|\([^)]+\)")


def _continues(left: Cue, right: Cue) -> bool:
    gap_ms = right.start_ms - left.end_ms
    return (
        0 <= gap_ms <= 150
        and not left.spoken.rstrip(' ”’"»').endswith((".", "!", "?", "…", "]", ")"))
        and not right.spoken.lstrip().startswith(("-", "—", "–", "[", "("))
    )


def group(cues: list[Cue], voice: str, edits: dict[int, str]) -> list[Segment]:
    # Group from source text so an edit cannot change the IDs it applies to.
    segments: list[Segment] = []
    first = 0
    for index, cue in enumerate(cues):
        if index + 1 < len(cues) and _continues(cue, cues[index + 1]):
            continue
        members = cues[first:index + 1]
        ids = tuple(member.id for member in members)
        text = edits.get(ids[0], " ".join(member.spoken for member in members)).strip()
        if not text:
            raise ValueError(f"Grouping segment {ids[0]} produced empty speech")
        warnings = ()
        if _DIRECTION.search(text):
            warnings = (f"Review possible stage direction in segment {ids[0]}",)
        segments.append(Segment(ids, members[0].start_ms, cue.end_ms, text, voice, warnings=warnings))
        first = index + 1
    return segments
