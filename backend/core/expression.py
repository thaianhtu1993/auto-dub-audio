"""Choose a pitch-preserving pace from subtitle punctuation and dialogue gaps."""

from typing import Literal, get_args

from .segments import Segment

Expression = Literal["standard", "natural", "cinematic"]
DEFAULT_EXPRESSION: Expression = "standard"
EXPRESSIONS = get_args(Expression)


def expression_speed(mode: Expression, segment: Segment, boundary_ms: int,
                     duration_ms: int, cap: float) -> float:
    """Suggest a tempo before auto timing enforces the next line's start."""
    if mode == "standard":
        return 1.0
    ending = segment.text.rstrip(' ”’"»')
    cinematic = mode == "cinematic"
    gap_ms = boundary_ms - segment.end_ms
    if ending.endswith(("…", "...")):
        speed = 0.90 if cinematic else 0.95
    elif ending.endswith(("!", "！")):
        speed = 1.08 if cinematic else 1.04
    elif ending.endswith(("?", "？")):
        speed = 1.05 if cinematic else 1.02
    elif cinematic and gap_ms <= 150:
        speed = 1.04
    elif cinematic and gap_ms >= 1000:
        speed = 0.95
    else:
        return 1.0

    # Leave room for atempo window rounding. Never borrow time for a dramatic pause.
    if speed < 1 and duration_ms / speed + 50 > boundary_ms - segment.start_ms:
        return 1.0
    return min(speed, cap)
