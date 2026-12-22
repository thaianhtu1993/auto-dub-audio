"""Inspect local media and publish validated temporary exports exclusively."""

import json
import math
import os
from pathlib import Path
import shutil
import subprocess

from backend.adapters.process import FLAGS


def probe(path: Path) -> dict:
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-protocol_whitelist", "file",
             "-show_streams", "-show_format", "-of", "json", path.absolute()],
            creationflags=FLAGS, capture_output=True, check=True,
        )
        return json.loads(result.stdout)
    except subprocess.CalledProcessError as error:
        detail = error.stderr.decode(errors="replace").strip()
        raise ValueError(f"probe {path.name} failed: {detail}") from error
    except (OSError, ValueError) as error:
        raise ValueError(f"probe {path.name} failed: {error}") from error


def check_space(folder: Path, required_bytes: int) -> None:
    try:
        free = shutil.disk_usage(folder).free
    except OSError as error:
        raise ValueError(f"Cannot check space at {folder}: {error}") from error
    if free < required_bytes:
        raise ValueError(f"Insufficient space at {folder}: need {required_bytes} bytes, have {free}")


def publish(source: Path, destination: Path) -> Path:
    """Consume a completed sibling temporary file. The caller owns failed temps."""
    if (source.parent.resolve() != destination.parent.resolve()
            or source.resolve() == destination.resolve()
            or source.is_symlink() or not source.is_file()):
        raise ValueError("publish requires a separate regular sibling temporary file")
    data = probe(source)
    duration = float(data.get("format", {}).get("duration", 0))
    if not math.isfinite(duration) or duration <= 0 or not data.get("streams"):
        raise ValueError(f"publish {source.name}: missing streams or invalid duration")

    candidate = destination
    suffix = 1
    while True:
        try:
            os.link(source, candidate)
            break
        except FileExistsError:
            candidate = destination.with_name(f"{destination.stem} ({suffix}){destination.suffix}")
            suffix += 1
        except OSError as error:
            raise ValueError(f"Cannot publish {candidate} with a hard link: {error}") from error
    source.unlink()
    return candidate
