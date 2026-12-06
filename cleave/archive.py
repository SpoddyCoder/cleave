"""Backup and restore Cleave project directories as gzip tar archives.

The editor runs both on a worker thread: each takes an optional
:data:`ArchiveProgress` that gets a step and a fraction, and returns False to
cancel. A cancelled or failed backup leaves no partial archive, and a cancelled
restore leaves the projects folder untouched.
"""

from __future__ import annotations

import os
import shutil
import sys
import tarfile
import tempfile
from collections.abc import Callable
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import BinaryIO

from cleave.open_target import PROJECT_ARCHIVE_SUFFIX, is_project_archive_name
from cleave.paths import project_dir, projects_dir, validate_project_slug
from cleave.project import load_manifest, rewrite_manifest_slug

ArchiveProgress = Callable[[str | None, float | None], bool]
"""Called with a step and a fraction (None when unknown); False cancels."""

BACKUP_STEP = "Compressing project files…"
READ_STEP = "Reading backup…"
UNPACK_STEP = "Unpacking project files…"


class ArchiveCancelled(Exception):
    """The progress callback asked a backup or restore to stop."""


def backup_file_name(slug: str, now: datetime) -> str:
    """A dated archive name, so backups made in the editor never overwrite."""
    return f"{slug}-{now:%Y-%m-%d-%H%M%S}{PROJECT_ARCHIVE_SUFFIX}"


def free_project_slug(slug: str) -> str:
    """Return *slug* with the first ``-2``, ``-3``, ... no project uses yet."""
    n = 2
    while project_dir(f"{slug}-{n}").exists():
        n += 1
    return f"{slug}-{n}"


def project_size_bytes(folder: Path) -> int:
    """Total size of the files under *folder*."""
    return sum(path.stat().st_size for path in folder.rglob("*") if path.is_file())


def resolve_backup_output(dest: Path, slug: str) -> Path:
    """Resolve a backup destination to the output archive path."""
    dest = Path(dest)
    if dest.is_dir():
        return dest / f"{slug}{PROJECT_ARCHIVE_SUFFIX}"
    if is_project_archive_name(dest):
        return dest
    dest.mkdir(parents=True, exist_ok=True)
    return dest / f"{slug}{PROJECT_ARCHIVE_SUFFIX}"


def confirm_overwrite(message: str, *, force: bool) -> bool:
    """Prompt ``[y/N]`` on a TTY; auto-yes with *force*, auto-no when not a TTY."""
    if force:
        return True
    if not sys.stdin.isatty():
        return False
    try:
        answer = input(f"{message} [y/N] ").strip().lower()
    except EOFError:
        return False
    return answer in ("y", "yes")


def _archive_top_level_dir(members: list[tarfile.TarInfo]) -> str:
    top_levels: set[str] = set()
    for member in members:
        parts = PurePosixPath(member.name).parts
        if not parts or parts[0] in ("", "."):
            continue
        top_levels.add(parts[0])
    if len(top_levels) != 1:
        names = ", ".join(sorted(top_levels)) or "(none)"
        raise ValueError(
            f"archive must contain exactly one top-level directory, found: {names}"
        )
    return next(iter(top_levels))


def _check_member_paths(destination: Path, members: list[tarfile.TarInfo]) -> None:
    dest = destination.resolve()
    dest_prefix = os.fspath(dest)
    if not dest_prefix.endswith(os.sep):
        dest_prefix = f"{dest_prefix}{os.sep}"
    for member in members:
        member_path = (dest / member.name).resolve()
        member_prefix = os.fspath(member_path)
        if member_path != dest and not member_prefix.startswith(dest_prefix):
            raise ValueError(f"unsafe path in archive: {member.name!r}")


def read_archive_slug(archive: Path) -> str:
    """Return the project slug a backup holds, from its first entry only.

    Quick enough to call before asking the user anything; :func:`restore_project`
    checks the whole archive when it unpacks.
    """
    archive = Path(archive)
    if not archive.is_file():
        raise FileNotFoundError(f"archive not found: {archive}")
    try:
        with tarfile.open(archive, "r:gz") as tar:
            first = tar.next()
    except (tarfile.TarError, EOFError, OSError) as exc:
        raise ValueError(f"not a Cleave project backup: {archive.name}") from exc
    if first is None:
        raise ValueError(f"backup is empty: {archive.name}")
    parts = PurePosixPath(first.name).parts
    if not parts or parts[0] in ("", ".", ".."):
        raise ValueError(f"not a Cleave project backup: {archive.name}")
    validate_project_slug(parts[0])
    return parts[0]


class _CountingReader:
    """File wrapper that reports how many bytes each read returned."""

    def __init__(self, handle: BinaryIO, on_read: Callable[[int], None]) -> None:
        self._handle = handle
        self._on_read = on_read

    def read(self, size: int = -1) -> bytes:
        data = self._handle.read(size)
        self._on_read(len(data))
        return data


def _report(
    progress: ArchiveProgress | None, step: str, fraction: float | None
) -> None:
    if progress is not None and not progress(step, fraction):
        raise ArchiveCancelled


def _write_archive(
    folder: Path,
    arcname: str,
    output: Path,
    progress: ArchiveProgress | None,
) -> None:
    paths = [folder, *sorted(folder.rglob("*"))]
    total = sum(path.stat().st_size for path in paths if path.is_file()) or 1
    done = 0

    def on_read(count: int) -> None:
        nonlocal done
        done += count
        _report(progress, BACKUP_STEP, min(done / total, 1.0))

    _report(progress, BACKUP_STEP, 0.0)
    with tarfile.open(output, "w:gz") as tar:
        for path in paths:
            name = PurePosixPath(arcname, *path.relative_to(folder).parts)
            info = tar.gettarinfo(path, arcname=str(name))
            if info.isreg():
                with path.open("rb") as handle:
                    tar.addfile(info, _CountingReader(handle, on_read))
            else:
                tar.addfile(info)
    _report(progress, BACKUP_STEP, 1.0)


def backup_project(
    project_dir: Path,
    dest: Path,
    *,
    force: bool,
    on_progress: ArchiveProgress | None = None,
) -> Path:
    """Write *project_dir* to a ``.cleave-tar.gz`` archive at *dest*.

    Raises :class:`ArchiveCancelled` when *on_progress* returns False. A
    cancelled or failed backup removes the partial archive.
    """
    project_dir = Path(project_dir).resolve()
    manifest = load_manifest(project_dir)
    output = resolve_backup_output(dest, manifest.slug)

    if output.is_file():
        if not confirm_overwrite(f"overwrite {output}?", force=force):
            raise FileExistsError(f"backup already exists: {output}")

    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        _write_archive(project_dir, manifest.slug, output, on_progress)
    except BaseException:
        output.unlink(missing_ok=True)
        raise
    return output.resolve()


def _extract(
    tar: tarfile.TarFile,
    destination: Path,
    members: list[tarfile.TarInfo],
    progress: ArchiveProgress | None,
) -> None:
    _check_member_paths(destination, members)
    total = sum(member.size for member in members if member.isreg()) or 1
    done = 0
    _report(progress, UNPACK_STEP, 0.0)
    for member in members:
        tar.extract(member, destination)
        if member.isreg():
            done += member.size
        _report(progress, UNPACK_STEP, min(done / total, 1.0))


def restore_project(
    archive: Path,
    *,
    as_slug: str | None = None,
    force: bool = False,
    on_progress: ArchiveProgress | None = None,
) -> Path:
    """Extract a project archive into :func:`~cleave.paths.projects_dir`.

    Raises :class:`ArchiveCancelled` when *on_progress* returns False; the
    projects folder is only touched after every file has unpacked.
    """
    archive = Path(archive).resolve()
    if not archive.is_file():
        raise FileNotFoundError(f"archive not found: {archive}")

    _report(on_progress, READ_STEP, None)
    with tarfile.open(archive, "r:gz") as tar:
        members = tar.getmembers()
        top_level = _archive_top_level_dir(members)

        with tempfile.TemporaryDirectory(prefix="cleave-restore-") as tmp:
            extract_root = Path(tmp)
            _extract(tar, extract_root, members, on_progress)
            extracted = extract_root / top_level
            if not extracted.is_dir():
                raise ValueError(
                    f"archive top-level entry is not a directory: {top_level!r}"
                )

            manifest = load_manifest(extracted)
            if manifest.slug != top_level:
                raise ValueError(
                    "archive top-level directory "
                    f"{top_level!r} does not match manifest slug {manifest.slug!r}"
                )

            target_slug = manifest.slug
            if as_slug is not None:
                validate_project_slug(as_slug)
                rewrite_manifest_slug(
                    extracted,
                    as_slug,
                    restored_from=manifest.slug,
                )
                target_slug = as_slug

            target = project_dir(target_slug).resolve()
            projects_dir().mkdir(parents=True, exist_ok=True)

            if target.exists():
                if not confirm_overwrite(f"replace existing project {target}?", force=force):
                    raise FileExistsError(f"project already exists: {target}")
                shutil.rmtree(target)

            shutil.move(os.fspath(extracted), os.fspath(target))

    return target
