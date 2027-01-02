"""Decide whether a filesystem path is something Cleave can open.

Shared by the in-window file picker, dropped files, and the CLI.
No viz import: this must stay usable from headless tests.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING

from cleave.project import PROJECT_FILENAME

if TYPE_CHECKING:
    from cleave.stems import StemCount, StemSource

AUDIO_SUFFIXES = frozenset(
    {
        ".wav",
        ".mp3",
        ".flac",
        ".m4a",
        ".aac",
        ".ogg",
        ".aiff",
        ".aif",
    }
)
UNSUPPORTED_AUDIO_FORMAT = "unsupported audio format"

PROJECT_ARCHIVE_SUFFIX = ".cleave-tar.gz"
"""The name ending Cleave gives a project backup."""
PROJECT_ARCHIVE_SUFFIXES = (PROJECT_ARCHIVE_SUFFIX, ".tar.gz")

_WINDOWS_ABSOLUTE = re.compile(r"^[A-Za-z]:[\\/]")


class OpenTargetKind(Enum):
    """What kind of thing a path turned out to be."""

    AUDIO = "audio"
    PROJECT = "project"
    # Re-split an existing project's stems, then open it.
    RESEPARATE = "reseparate"
    # A preset curation backup (Presets > Restore preset curation).
    CURATION_BACKUP = "curation-backup"
    # A project backup to unpack, then open (Project > Restore).
    PROJECT_ARCHIVE = "project-archive"


@dataclass(frozen=True)
class OpenTarget:
    """An accepted path plus how the rest of the pipeline should read it.

    ``path`` is suitable for :func:`cleave.separate.resolve_separate_target`.
    ``stem_count`` is the split to make: set for ``RESEPARATE``, and for
    ``AUDIO`` once chosen (None asks in the window).
    ``stem_pick`` is the visualizer a ``RESEPARATE`` is for, and the stem to
    drive it from once the project has it.
    ``restore_slug`` names the project a ``PROJECT_ARCHIVE`` unpacks to; None
    keeps the backup's own name, replacing a project already there.
    """

    path: Path
    kind: OpenTargetKind
    stem_count: StemCount | None = None
    stem_pick: tuple[str, StemSource] | None = None
    restore_slug: str | None = None


def is_audio_target(path: Path) -> bool:
    """True when *path* is an audio file Cleave can open."""
    try:
        return path.suffix.lower() in AUDIO_SUFFIXES and path.is_file()
    except OSError:
        return False


def is_project_target(path: Path) -> bool:
    """True when *path* is a directory holding a project config.

    Stricter than :func:`cleave.paths.resolve_project`, which accepts any
    existing directory. Opening ``Documents`` must not try to play it.
    """
    try:
        return path.is_dir() and (path / PROJECT_FILENAME).is_file()
    except OSError:
        return False


def is_project_archive_name(path: Path) -> bool:
    """True when *path* is named like a project backup."""
    name = path.name.lower()
    return any(name.endswith(suffix) for suffix in PROJECT_ARCHIVE_SUFFIXES)


def is_project_archive_candidate(path: Path) -> bool:
    """True when *path* is a file named like a project backup."""
    try:
        return is_project_archive_name(path) and path.is_file()
    except OSError:
        return False


def classify_open_target(path: Path) -> OpenTarget | None:
    """Return the :class:`OpenTarget` for *path*, or None when unusable.

    Never raises. A Windows-style path on POSIX is simply not accepted.
    """
    if is_audio_target(path):
        return OpenTarget(path=path, kind=OpenTargetKind.AUDIO)
    if is_project_target(path):
        return OpenTarget(path=path, kind=OpenTargetKind.PROJECT)
    return None


def looks_like_windows_path(text: str) -> bool:
    """True when *text* is a drive-letter path such as ``C:\\Users``."""
    return bool(_WINDOWS_ABSOLUTE.match(text.strip()))


def open_target_rejection(path: Path) -> str:
    """Return a short message explaining why *path* cannot be opened."""
    try:
        exists = path.exists()
    except OSError:
        exists = False

    if not exists:
        if looks_like_windows_path(str(path)):
            return "Windows path. Use /mnt/c/... or the Drives shortcut"
        return "not found"
    if path.is_dir():
        return f"no {PROJECT_FILENAME} here"
    return UNSUPPORTED_AUDIO_FORMAT
