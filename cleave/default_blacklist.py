"""The default blacklists: presets Cleave ships as known to fail.

``assets/preset-screening/default-blacklist.txt`` applies to every project's
first preset fill, to the new presets Generate timeline picks, and to the
splash, on top of the user's own blacklist, so a first run before any
screening still avoids them. A preset the user has
exempted from the checks is not skipped.

``assets/preset-screening/default-<test>.json`` are one curation backup per
screening test, with every result that test gave, from screening the four preset
packs projectM hosts. ``default-picked-by-hand.json`` holds the presets from those
packs the author blacklisted by hand. ``default-blacklist.txt`` holds
every preset on any of these lists, except those only in an
:data:`IMPORT_ONLY_CHECKS` list. Presets > Import default blacklists imports the ones the user picks (:func:`plan_default_import`,
:func:`import_default_blacklists`).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

from cleave.paths import resource_dir
from cleave.preset_curation import (
    Curation,
    CurationBackupError,
    library_curation,
    read_backup,
    write_backup,
)
from cleave.preset_library import (
    BLACKLIST_REASON_LABEL,
    CheckVerdict,
    CurationEntry,
    PresetCatalog,
    PresetLibrary,
)
from cleave.preset_screening.checks import CHECK_LABEL, SCREENING_ORDER, CheckId

BLACKLIST_NAME = "default-blacklist.txt"

HAND_PICKED: Literal["manual"] = "manual"
"""The list of presets the author blacklisted by hand, named for the blacklist
reason its presets carry."""

DefaultList = CheckId | Literal["manual"]
"""A shipped list: one screening test's, or the hand-picked one."""

DEFAULT_LISTS: tuple[DefaultList, ...] = (*SCREENING_ORDER, HAND_PICKED)
"""Every shipped list, in the order the editor lists them."""

IMPORT_ONLY_CHECKS: tuple[DefaultList, ...] = ("missing_texture",)
"""Tests whose shipped list is there to import but is left out of
``default-blacklist.txt``: most presets with a missing texture look fine, and
one that also fails another test is still in it."""


def default_lists_dir() -> Path:
    return resource_dir() / "assets" / "preset-screening"


def default_list_name(which: DefaultList) -> str:
    """Such as ``default-missing-textures.json`` for ``missing_texture``."""
    if which == HAND_PICKED:
        return "default-picked-by-hand.json"
    return f"default-{CHECK_LABEL[which].lower().replace(' ', '-')}.json"


def default_blacklist(path: Path | None = None) -> frozenset[str]:
    """Hashes in the default blacklist; empty when the file is missing."""
    source = path or default_lists_dir() / BLACKLIST_NAME
    try:
        text = source.read_text(encoding="utf-8")
    except OSError:
        return frozenset()
    return frozenset(
        line.strip()
        for line in text.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    )


def is_blocked(
    digest: str, library: PresetLibrary | None, defaults: frozenset[str]
) -> bool:
    """True when the user's blacklist or *defaults* holds *digest*, unless exempt."""
    if library is None:
        return digest in defaults
    if library.blacklist_reason_of_hash(digest) is not None:
        return True
    return digest in defaults and not library.is_check_exempt_hash(digest)


def without_default_blacklisted(
    paths: Iterable[Path], catalog: PresetCatalog
) -> tuple[Path, ...]:
    """*paths* minus the default blacklist, keeping presets exempt from checks."""
    defaults = default_blacklist()

    def blocked(path: Path) -> bool:
        digest = catalog.hash_of(path)
        return digest in defaults and not catalog.is_check_exempt_hash(digest)

    return tuple(path for path in paths if not blocked(path))


def load_default_lists(folder: Path | None = None) -> dict[DefaultList, Curation]:
    """Each shipped list that reads, in :data:`DEFAULT_LISTS` order."""
    source = folder or default_lists_dir()
    lists: dict[DefaultList, Curation] = {}
    for which in DEFAULT_LISTS:
        try:
            lists[which] = read_backup(source / default_list_name(which))
        except CurationBackupError:
            continue
    return lists


@dataclass(frozen=True)
class DefaultImportPlan:
    """What importing the chosen default lists would write."""

    entries: tuple[CurationEntry, ...]
    """New blacklist marks, one per preset (the first chosen list in
    :data:`DEFAULT_LISTS` order wins when several hold it)."""
    verdicts: tuple[CheckVerdict, ...]
    """Screening results to store."""
    cleared: int
    """Presets taken off the blacklist first (clearing only)."""
    clear: bool

    @property
    def empty(self) -> bool:
        return not self.entries and not self.verdicts and not self.cleared


def plan_default_import(
    library: PresetLibrary,
    lists: Mapping[DefaultList, Curation],
    names: Iterable[DefaultList],
    *,
    clear: bool,
) -> DefaultImportPlan:
    """What importing the lists *names* from *lists* into *library* would do.

    With *clear* every blacklist mark (the user's own too), exemption, and
    screening result goes first, so the lists land on a clean slate. Without,
    the user's curation wins: a preset already blacklisted keeps its reason, a
    preset restored from screening stays off the blacklist, and a result
    already stored for a preset and test is kept.
    """
    chosen = [which for which in DEFAULT_LISTS if which in set(names) and which in lists]
    if clear:
        blacklisted: frozenset[str] = frozenset()
        exempt: frozenset[str] = frozenset()
        stored: frozenset[tuple[str, str]] = frozenset()
        cleared = sum(library.blacklist_counts().values())
    else:
        current = library_curation(library)
        blacklisted = frozenset(e.hash for e in current.entries if e.blacklisted)
        exempt = frozenset(e.hash for e in current.entries if e.check_exempt)
        stored = frozenset((v.hash, v.check_id) for v in current.results)
        cleared = 0
    entries: dict[str, CurationEntry] = {}
    verdicts: list[CheckVerdict] = []
    for which in chosen:
        for entry in lists[which].entries:
            if (
                entry.blacklisted
                and entry.hash not in blacklisted
                and entry.hash not in exempt
            ):
                entries.setdefault(entry.hash, entry)
        verdicts.extend(
            verdict
            for verdict in lists[which].results
            if verdict.check_id == which
            and verdict.hash not in exempt
            and (verdict.hash, which) not in stored
        )
    return DefaultImportPlan(
        entries=tuple(entries.values()),
        verdicts=tuple(verdicts),
        cleared=cleared,
        clear=clear,
    )


@dataclass(frozen=True)
class DefaultImportResult:
    blacklisted: int
    cleared: int
    safety: Path | None

    def summary(self) -> str:
        """Such as ``812 presets blacklisted`` or ``…, 830 cleared first``."""
        noun = "preset" if self.blacklisted == 1 else "presets"
        text = f"{self.blacklisted:,} {noun} blacklisted"
        if self.cleared:
            text += f", {self.cleared:,} cleared first"
        return text


def import_default_blacklists(
    library: PresetLibrary,
    plan: DefaultImportPlan,
    *,
    safety_dir: Path,
    now: datetime | None = None,
) -> DefaultImportResult:
    """Save the library's curation to *safety_dir*, then apply *plan*.

    Raises :class:`CurationBackupError` when the safety backup fails; nothing
    changes then.
    """
    safety: Path | None = None
    current = library_curation(library)
    if not current.empty:
        safety = write_backup(current, safety_dir, now=now)
    if plan.clear:
        library.clear_blacklists(BLACKLIST_REASON_LABEL, exemptions=True)
    library.apply_curation(plan.entries, verdicts=plan.verdicts, replace=False)
    return DefaultImportResult(
        blacklisted=len(plan.entries), cleared=plan.cleared, safety=safety
    )
