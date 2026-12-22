"""Browser IDs are root-relative. Revalidate each use, including symlinks."""
from base64 import b64decode, urlsafe_b64encode
from pathlib import Path

MOVIES = {".mkv", ".mp4", ".mov", ".avi", ".webm", ".m4v", ".ts"}


def _encode(relative: Path) -> str:
    return urlsafe_b64encode(str(relative).encode()).decode()


def kind(path: Path) -> str | None:
    if path.is_dir():
        return "folder"
    if path.is_file():
        extension = path.suffix.lower()
        if extension in MOVIES:
            return "movie"
        if extension == ".srt":
            return "srt"
    return None


def resolve_file(root: Path, token: str, expected: str | None = None) -> Path:
    root = root.resolve()
    try:
        relative = Path(b64decode(token, altchars=b"-_", validate=True).decode())
        if relative.is_absolute() or ".." in relative.parts or _encode(relative) != token:
            raise ValueError
        target = (root / relative).resolve(strict=True)
        if target.is_relative_to(root) and (category := kind(target)):
            if expected is None or category == expected:
                return target
    except (ValueError, RuntimeError, OSError):
        pass
    raise ValueError("Invalid or unavailable file ID")


def list_files(root: Path, token: str) -> dict:
    root = root.resolve()
    folder = resolve_file(root, token, "folder") if token else root
    entries = []
    for path in folder.iterdir():
        try:
            target = path.resolve(strict=True)
            if target.is_relative_to(root) and (category := kind(target)):
                entries.append(dict(id=_encode(path.relative_to(root)), name=path.name, kind=category))
        except (RuntimeError, OSError, UnicodeError):
            continue
    entries.sort(key=lambda e: (e["kind"] != "folder", e["name"].casefold()))
    hint = str(folder)
    if len(folder.parts) >= 3 and folder.parts[1] == "mnt" and len(folder.parts[2]) == 1:
        hint = folder.parts[2].upper() + ":\\" + "\\".join(folder.parts[3:])
    return dict(entries=entries, hint=hint)
