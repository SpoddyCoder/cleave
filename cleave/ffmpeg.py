"""Locate the FFmpeg executable for offline render and stem split, and list its encoders."""

from __future__ import annotations

import functools
import shutil
import subprocess
import sys

from cleave.paths import install_dir, is_frozen


def ffmpeg_executable() -> str:
    """Return the FFmpeg binary path.

    Frozen: ``ffmpeg.exe`` (Windows) or ``ffmpeg`` beside the executable.
    Missing sidecar raises ``FileNotFoundError`` naming that path (no PATH
    fallback). Checkout: ``shutil.which("ffmpeg")``, else "not on PATH".
    """
    if is_frozen():
        name = "ffmpeg.exe" if sys.platform == "win32" else "ffmpeg"
        path = install_dir() / name
        if not path.is_file():
            raise FileNotFoundError(f"ffmpeg not found: {path}")
        return str(path)
    found = shutil.which("ffmpeg")
    if found is None:
        raise FileNotFoundError("ffmpeg not found on PATH")
    return found


def parse_encoder_names(listing: str) -> frozenset[str]:
    """Encoder names from ``ffmpeg -encoders`` output (rows after the ``------`` rule)."""
    names: set[str] = set()
    past_rule = False
    for line in listing.splitlines():
        stripped = line.strip()
        if not past_rule:
            past_rule = stripped.startswith("------")
            continue
        parts = stripped.split()
        if len(parts) >= 2:
            names.add(parts[1])
    return frozenset(names)


@functools.cache
def available_encoders() -> frozenset[str]:
    """Encoders the FFmpeg binary offers, read once per process.

    Empty when FFmpeg is missing or cannot be run; callers treat that as
    unknown rather than as a build with no encoders.
    """
    kwargs: dict[str, object] = {}
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    try:
        result = subprocess.run(  # type: ignore[call-overload]
            [ffmpeg_executable(), "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
            **kwargs,
        )
    except (FileNotFoundError, OSError, subprocess.SubprocessError):
        return frozenset()
    if result.returncode != 0:
        return frozenset()
    return parse_encoder_names(result.stdout)
