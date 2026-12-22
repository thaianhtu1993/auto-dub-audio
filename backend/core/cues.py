"""Decode and validate translated subtitles on the movie timeline."""

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Cue:
    id: int
    start_ms: int
    end_ms: int
    display: str
    spoken: str


_TIMESTAMP = re.compile(r"([0-9]{2,}):([0-5][0-9]):([0-5][0-9]),([0-9]{3})")
_FORMATTING = re.compile(r"</?(?:i|b|u|s|font)(?:\s+[^>]*)?>", re.IGNORECASE)


def _timestamp_ms(value: str) -> int:
    match = _TIMESTAMP.fullmatch(value.strip())
    if not match:
        raise ValueError("Invalid SRT timestamp")
    hours, minutes, seconds, millis = map(int, match.groups())
    return ((hours * 60 + minutes) * 60 + seconds) * 1000 + millis


def parse_srt(raw: bytes, offset_ms: int, movie_ms: int) -> list[Cue]:
    try:
        text = raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeDecodeError as error:
        raise ValueError(f"SRT must be UTF-8 (invalid byte at {error.start})") from error
    if not text.strip():
        raise ValueError("SRT is empty")

    cues: list[Cue] = []
    first_ordinal: dict[str, int] = {}
    invalid: set[int] = set()
    blocks = re.split(r"\n(?:[ \t]*\n)+", re.sub(r"\n\s*\Z", "", text.lstrip()))
    for ordinal, block in enumerate(blocks, 1):
        try:
            number, timing, display = block.split("\n", 2)
            if not re.fullmatch(r"[0-9]+", number.strip()):
                raise ValueError("Invalid number")
            previous = first_ordinal.setdefault(number.strip().lstrip("0"), ordinal)
            if previous != ordinal:
                invalid.update((previous, ordinal))
            start, end = timing.split("-->")
            start_ms = _timestamp_ms(start) + offset_ms
            end_ms = _timestamp_ms(end) + offset_ms
        except ValueError:
            invalid.add(ordinal)
            continue

        spoken = " ".join(_FORMATTING.sub("", display).split())
        if not spoken or not 0 <= start_ms < end_ms <= movie_ms:
            invalid.add(ordinal)
            continue
        cues.append(Cue(ordinal, start_ms, end_ms, display, spoken))

    if invalid:
        raise ValueError("Invalid SRT cue ordinals " + ", ".join(map(str, sorted(invalid))))
    return cues
