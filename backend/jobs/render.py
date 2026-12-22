"""Movie-relative preview bounds in milliseconds."""


def window(start_ms: int, seconds: int, movie_ms: int) -> tuple[int, int]:
    if seconds not in (30, 300) or not 0 <= start_ms < movie_ms:
        raise ValueError(f"Invalid preview at {start_ms} ms for {seconds} s")
    return start_ms, min(movie_ms, start_ms + seconds * 1000)
