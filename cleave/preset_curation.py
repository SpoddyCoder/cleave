"""Back up and restore preset curation (favourites, tags, blacklist, roles) as JSON.

Format 3 adds each blacklist mark's reason and detail and the presets checks
skip; format 2 backups still restore, with every mark as the user's own.

Curation is keyed by each preset's content hash, so a backup works on another
machine, another OS, and before the matching presets are installed. The file
index (machine paths) is not included; a fresh install rebuilds it.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from cleave import __version__
from cleave.cue_roles import CUE_ROLES
from cleave.preset_library import (
    BLACKLIST_REASON_LABEL,
    BlacklistReason,
    CurationEntry,
    PresetLibrary,
    clean_tag_name,
)

FORMAT = "cleave-preset-curation"
FORMAT_VERSION = 3
BACKUP_SUFFIX = ".json"
_FILENAME_PREFIX = "cleave-curation"
_HASH_RE = re.compile(r"^[0-9a-f]{32}$")


class CurationBackupError(ValueError):
    """A curation backup cannot be read or written."""


@dataclass(frozen=True)
class Curation:
    """Curated presets plus every tag name (a tag may have no presets yet)."""

    entries: tuple[CurationEntry, ...]
    tags: tuple[str, ...] = ()

    @property
    def empty(self) -> bool:
        return not self.entries and not self.tags


def library_curation(library: PresetLibrary) -> Curation:
    return Curation(entries=library.curation_entries(), tags=library.tags())


@dataclass(frozen=True)
class CurationCounts:
    """How many presets a curation covers, by kind, and how many tags it has."""

    presets: int
    favourites: int
    roles: int
    blacklisted_manual: int
    blacklisted_by_screening: int = 0
    tags: int = 0

    @property
    def blacklisted(self) -> int:
        return self.blacklisted_manual + self.blacklisted_by_screening

    def summary(self) -> str:
        """Such as ``312 presets: 40 favourites, 242 roles, 30 blacklisted, 4 tags``.

        With marks from screening the blacklist splits, as in ``30 blacklisted by
        you, 12 by screening``. The tag count is left out when there are no tags.
        """
        if self.blacklisted_by_screening:
            blacklisted = (
                f"{self.blacklisted_manual:,} blacklisted by you, "
                f"{self.blacklisted_by_screening:,} by screening"
            )
        else:
            blacklisted = f"{self.blacklisted_manual:,} blacklisted"
        text = (
            f"{_plural(self.presets, 'preset')}: "
            f"{_plural(self.favourites, 'favourite')}, "
            f"{_plural(self.roles, 'role')}, "
            f"{blacklisted}"
        )
        if self.tags:
            text += f", {_plural(self.tags, 'tag')}"
        return text


def _plural(count: int, noun: str) -> str:
    return f"{count:,} {noun}" if count == 1 else f"{count:,} {noun}s"


def count_curation(curation: Curation) -> CurationCounts:
    entries = curation.entries
    return CurationCounts(
        presets=len(entries),
        favourites=sum(entry.favourite for entry in entries),
        roles=sum(entry.role is not None for entry in entries),
        blacklisted_manual=sum(
            entry.blacklisted and entry.blacklist_reason == "manual" for entry in entries
        ),
        blacklisted_by_screening=sum(
            entry.blacklisted and entry.blacklist_reason != "manual" for entry in entries
        ),
        tags=len(curation.tags),
    )


@dataclass(frozen=True)
class RestorePreview:
    """What restoring a backup into a library would do, before it runs."""

    counts: CurationCounts
    installed: int
    """Entries whose preset is in the library's current index."""
    role_changes: int
    """Presets whose current role a merge would replace with a different one."""
    current: CurationCounts
    """The library's curation now (what Replace clears)."""


def backup_filename(now: datetime) -> str:
    return f"{_FILENAME_PREFIX}-{now:%Y-%m-%d-%H%M%S}{BACKUP_SUFFIX}"


def is_backup_candidate(path: Path) -> bool:
    """True when *path* is a file that may be a curation backup (by suffix)."""
    try:
        return path.suffix.lower() == BACKUP_SUFFIX and path.is_file()
    except OSError:
        return False


def _entry_json(entry: CurationEntry) -> dict[str, object]:
    return {
        "hash": entry.hash,
        "name": entry.name,
        "favourite": entry.favourite,
        "blacklisted": entry.blacklisted,
        "role": entry.role,
        "tags": list(entry.tags),
        "blacklist_reason": entry.blacklist_reason,
        "blacklist_detail": entry.blacklist_detail,
        "check_exempt": entry.check_exempt,
    }


def write_backup(
    curation: Curation,
    dest: Path,
    *,
    now: datetime | None = None,
) -> Path:
    """Write *curation* to *dest* and return the file written.

    *dest* is a ``.json`` file path, or a folder that gets a dated file name.
    An existing file is never overwritten. Raises :class:`CurationBackupError`.
    """
    stamp = now or datetime.now()
    if dest.suffix.lower() == BACKUP_SUFFIX:
        path = dest
        if path.exists():
            raise CurationBackupError(f"{path} already exists")
    else:
        path = dest / backup_filename(stamp)
        n = 2
        while path.exists():
            path = dest / f"{path.stem.split('~')[0]}~{n}{BACKUP_SUFFIX}"
            n += 1
    payload = {
        "format": FORMAT,
        "version": FORMAT_VERSION,
        "created": stamp.isoformat(timespec="seconds"),
        "cleave_version": __version__,
        "tags": list(curation.tags),
        "presets": [_entry_json(entry) for entry in curation.entries],
    }
    tmp = path.with_name(f".{path.name}.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(payload, indent=1) + "\n", encoding="utf-8")
        os.replace(tmp, path)
    except OSError as exc:
        tmp.unlink(missing_ok=True)
        raise CurationBackupError(f"could not write {path}: {exc}") from exc
    return path


def back_up_library(
    library: PresetLibrary, dest: Path, *, now: datetime | None = None
) -> tuple[Path, CurationCounts]:
    """Write *library*'s curation to *dest* (see :func:`write_backup`)."""
    curation = library_curation(library)
    return write_backup(curation, dest, now=now), count_curation(curation)


def _parse_entry(index: int, raw: object, version: int) -> CurationEntry:
    where = f"preset {index + 1}"
    if not isinstance(raw, dict):
        raise CurationBackupError(f"{where} is not an object")
    digest = raw.get("hash")
    if not isinstance(digest, str) or not _HASH_RE.match(digest):
        raise CurationBackupError(f"{where} has no valid hash")
    name = raw.get("name", "")
    if not isinstance(name, str):
        raise CurationBackupError(f"{where} has a name that is not text")
    favourite = raw.get("favourite", False)
    blacklisted = raw.get("blacklisted", False)
    if not isinstance(favourite, bool) or not isinstance(blacklisted, bool):
        raise CurationBackupError(f"{where} has a favourite or blacklisted value that is not true/false")
    role = raw.get("role")
    if role is not None and role not in CUE_ROLES:
        raise CurationBackupError(f"{where} has an unknown role {role!r}")
    tags = _parse_tags(raw.get("tags", []), where)
    if tags and not favourite:
        raise CurationBackupError(f"{where} has tags but is not a favourite")
    reason, detail, exempt = "manual", "", False
    if version >= 3:
        reason = raw.get("blacklist_reason", "manual")
        if reason not in BLACKLIST_REASON_LABEL:
            raise CurationBackupError(f"{where} has an unknown blacklist reason {reason!r}")
        detail = raw.get("blacklist_detail", "")
        if not isinstance(detail, str):
            raise CurationBackupError(f"{where} has a blacklist detail that is not text")
        exempt = raw.get("check_exempt", False)
        if not isinstance(exempt, bool):
            raise CurationBackupError(f"{where} has a check_exempt value that is not true/false")
    return CurationEntry(
        hash=digest,
        name=name or digest,
        favourite=favourite,
        blacklisted=blacklisted,
        role=role,
        tags=tags,
        blacklist_reason=reason if blacklisted else "manual",
        blacklist_detail=detail if blacklisted else "",
        check_exempt=exempt,
    )


def _parse_tags(raw: object, where: str) -> tuple[str, ...]:
    """Cleaned tag names, first spelling kept, duplicates (ignoring case) dropped."""
    if not isinstance(raw, list):
        raise CurationBackupError(f"{where} has a tag list that is not a list")
    out: dict[str, str] = {}
    for item in raw:
        if not isinstance(item, str):
            raise CurationBackupError(f"{where} has a tag that is not text")
        try:
            name = clean_tag_name(item)
        except ValueError as exc:
            raise CurationBackupError(f"{where} has a bad tag {item!r}: {exc}") from exc
        out.setdefault(name.casefold(), name)
    return tuple(out.values())


def read_backup(path: Path) -> Curation:
    """Read and validate a backup. Raises :class:`CurationBackupError`."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise CurationBackupError(f"could not read {path.name}: {exc}") from exc
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise CurationBackupError(f"{path.name} is not a preset curation backup") from exc
    if not isinstance(payload, dict) or payload.get("format") != FORMAT:
        raise CurationBackupError(f"{path.name} is not a preset curation backup")
    version = payload.get("version")
    if not isinstance(version, int) or version < 1:
        raise CurationBackupError(f"{path.name} has no valid version")
    if version > FORMAT_VERSION:
        raise CurationBackupError(
            f"{path.name} was made by a newer Cleave; update Cleave to restore it"
        )
    presets = payload.get("presets")
    if not isinstance(presets, list):
        raise CurationBackupError(f"{path.name} has no preset list")
    tags = {
        name.casefold(): name
        for name in _parse_tags(payload.get("tags", []), "the tag list")
    }
    by_hash: dict[str, CurationEntry] = {}
    for index, raw in enumerate(presets):
        entry = _parse_entry(index, raw, version)
        by_hash[entry.hash] = entry
        for name in entry.tags:
            tags.setdefault(name.casefold(), name)
    return Curation(
        entries=tuple(by_hash.values()),
        tags=tuple(sorted(tags.values(), key=str.casefold)),
    )


def preview_restore(library: PresetLibrary, curation: Curation) -> RestorePreview:
    entries = curation.entries
    installed = library.indexed_hashes()
    current = library_curation(library)
    current_roles = {entry.hash: entry.role for entry in current.entries if entry.role}
    return RestorePreview(
        counts=count_curation(curation),
        installed=sum(entry.hash in installed for entry in entries),
        role_changes=sum(
            entry.role is not None
            and current_roles.get(entry.hash) not in (None, entry.role)
            for entry in entries
        ),
        current=count_curation(current),
    )


def restore_into(
    library: PresetLibrary,
    curation: Curation,
    *,
    replace: bool,
    safety_dir: Path,
    now: datetime | None = None,
) -> Path | None:
    """Save the library's current curation to *safety_dir*, then apply *curation*.

    Returns the safety backup, or None when there was nothing to save. Raises
    :class:`CurationBackupError` when the safety backup fails; nothing is
    applied then.
    """
    safety: Path | None = None
    current = library_curation(library)
    if not current.empty:
        safety = write_backup(current, safety_dir, now=now)
    library.apply_curation(curation.entries, tags=curation.tags, replace=replace)
    return safety


@dataclass(frozen=True)
class BlacklistResetResult:
    """What :func:`reset_blacklists` cleared, and the safety backup it saved."""

    presets: int
    """Presets taken off the blacklist."""
    exemptions: int
    """Presets screening no longer skips."""
    safety: Path | None

    def summary(self) -> str:
        """Such as ``12 presets taken off the blacklist, 3 exemptions cleared``."""
        text = f"{_plural(self.presets, 'preset')} taken off the blacklist"
        if self.exemptions:
            text += f", {_plural(self.exemptions, 'exemption')} cleared"
        return text


def reset_blacklists(
    library: PresetLibrary,
    reasons: Iterable[BlacklistReason],
    *,
    exemptions: bool,
    safety_dir: Path,
    now: datetime | None = None,
) -> BlacklistResetResult:
    """Save the library's curation to *safety_dir*, then clear the chosen marks.

    See :meth:`PresetLibrary.clear_blacklists`. Raises
    :class:`CurationBackupError` when the safety backup fails; nothing is
    cleared then.
    """
    safety: Path | None = None
    current = library_curation(library)
    if not current.empty:
        safety = write_backup(current, safety_dir, now=now)
    presets, cleared = library.clear_blacklists(reasons, exemptions=exemptions)
    return BlacklistResetResult(presets=presets, exemptions=cleared, safety=safety)
