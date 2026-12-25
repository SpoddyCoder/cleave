"""Cleave favourites: the author's favourite presets, shipped for users to import.

``assets/preset-screening/cleave-favourites.json`` is a curation backup holding
favourites and their tags, written by ``scripts/build_shipped_favourites.py``.
Presets > Import Cleave favourites adds them to the user's own favourites
(:func:`plan_favourites_import`, :func:`import_favourites`).

The library records which shipped favourites it has imported, so a later Cleave
that ships more offers only the new ones, and one the user has since
unfavourited does not come back.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from cleave.default_blacklist import default_lists_dir
from cleave.preset_curation import (
    Curation,
    CurationBackupError,
    library_curation,
    read_backup,
    write_backup,
)
from cleave.preset_library import CurationEntry, PresetLibrary

SHIPPED_FAVOURITES_NAME = "cleave-favourites.json"
PICKS_TAG = "Cleave picks"
"""The tag every imported favourite gets, so the set can be used on its own."""


def shipped_favourites_path() -> Path:
    return default_lists_dir() / SHIPPED_FAVOURITES_NAME


def load_shipped_favourites(path: Path | None = None) -> Curation:
    """The shipped list; empty when the file is missing or does not read."""
    try:
        return read_backup(path or shipped_favourites_path())
    except CurationBackupError:
        return Curation(entries=())


def shipped_fingerprint(shipped: Curation) -> str:
    """Names the set of presets *shipped* holds; tags do not change it."""
    text = "\n".join(sorted(entry.hash for entry in shipped.entries))
    return hashlib.blake2b(text.encode("ascii"), digest_size=8).hexdigest()


@dataclass(frozen=True)
class FavouritesImportPlan:
    """What importing the shipped favourites would write."""

    entries: tuple[CurationEntry, ...]
    """Shipped favourites the user has neither got nor imported before."""
    held: tuple[str, ...]
    """Hashes the user already has as favourites: recorded as imported, so
    unfavouriting one later sticks."""
    installed: int
    """How many of ``entries`` are in the user's preset folder."""
    blacklisted: int
    """New ones left out because the user has blacklisted them."""


def plan_favourites_import(
    library: PresetLibrary, shipped: Curation
) -> FavouritesImportPlan:
    """What importing *shipped* into *library* would do. The user's own
    favourites, tags, and blacklist always win."""
    current = {entry.hash: entry for entry in library.curation_entries()}
    imported = library.imported_favourites()
    entries: list[CurationEntry] = []
    held: list[str] = []
    blacklisted = 0
    for entry in shipped.entries:
        mine = current.get(entry.hash)
        if mine is not None and mine.favourite:
            held.append(entry.hash)
        elif entry.hash in imported:
            continue
        elif mine is not None and mine.blacklisted:
            blacklisted += 1
        else:
            entries.append(entry)
    indexed = library.indexed_hashes()
    return FavouritesImportPlan(
        entries=tuple(entries),
        held=tuple(held),
        installed=sum(entry.hash in indexed for entry in entries),
        blacklisted=blacklisted,
    )


def import_favourites(
    library: PresetLibrary,
    plan: FavouritesImportPlan,
    *,
    tags: bool,
    safety_dir: Path,
    now: datetime | None = None,
) -> Path | None:
    """Save the library's curation to *safety_dir*, then apply *plan*.

    Every new favourite gets :data:`PICKS_TAG`, plus its shipped tags with
    *tags*. Returns the safety backup, or None when there was nothing to save.
    Raises :class:`CurationBackupError` when the backup fails; nothing changes
    then.
    """
    safety: Path | None = None
    current = library_curation(library)
    if plan.entries and not current.empty:
        safety = write_backup(current, safety_dir, now=now)
    library.apply_curation(
        tuple(
            replace(entry, tags=(PICKS_TAG, *(entry.tags if tags else ())))
            for entry in plan.entries
        ),
        imported_favourites=(*(entry.hash for entry in plan.entries), *plan.held),
        replace=False,
    )
    return safety
