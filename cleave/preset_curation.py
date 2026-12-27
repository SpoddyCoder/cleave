"""Back up and restore preset curation as JSON: favourites, tags, blacklist,
and stored screening results.

Format 4 adds every stored screening result; format 3 added each blacklist
mark's reason and detail and the presets checks skip. Older backups still
restore, format 2 with every mark as the user's own.

A screening result counts only while the settings it was made with (test
version, libprojectM build, thresholds) match the current ones. Restoring can
adopt results made with other settings as current, after the editor warns
(see :func:`result_mismatches` and :func:`adopt_results`).

Curation is keyed by each preset's content hash, so a backup works on another
machine, another OS, and before the matching presets are installed. The file
index (machine paths) is not included; a fresh install rebuilds it.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterable, Mapping
import dataclasses
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from cleave import __version__
from cleave.preset_library import (
    BLACKLIST_REASON_LABEL,
    CHECK_REASONS,
    BlacklistReason,
    CheckReason,
    CheckVerdict,
    CurationEntry,
    PresetLibrary,
    clean_tag_name,
)
from cleave.preset_screening.checks import CHECK_LABEL, comparable_key, key_differences

FORMAT = "cleave-preset-curation"
FORMAT_VERSION = 4
BACKUP_SUFFIX = ".json"
_FILENAME_PREFIX = "cleave-curation"
_HASH_RE = re.compile(r"^[0-9a-f]{32}$")


class CurationBackupError(ValueError):
    """A curation backup cannot be read or written."""


@dataclass(frozen=True)
class Curation:
    """Curated presets, every tag name (a tag may have no presets yet), and
    stored screening results. ``imported_favourites`` records the Cleave
    favourites already imported, so a restored library is not offered them
    again."""

    entries: tuple[CurationEntry, ...]
    tags: tuple[str, ...] = ()
    results: tuple[CheckVerdict, ...] = ()
    imported_favourites: tuple[str, ...] = ()

    @property
    def empty(self) -> bool:
        return not self.entries and not self.tags and not self.results


def library_curation(library: PresetLibrary) -> Curation:
    return Curation(
        entries=library.curation_entries(),
        tags=library.tags(),
        results=library.check_verdicts(),
        imported_favourites=tuple(sorted(library.imported_favourites())),
    )


@dataclass(frozen=True)
class CurationCounts:
    """How many presets a curation covers, by kind, and how many tags it has."""

    presets: int
    favourites: int
    blacklisted_manual: int
    blacklisted_by_screening: int = 0
    tags: int = 0
    results: int = 0
    """Stored screening results (one per preset per test)."""

    @property
    def blacklisted(self) -> int:
        return self.blacklisted_manual + self.blacklisted_by_screening

    def summary(self) -> str:
        """Such as ``312 presets: 40 favourites, 30 blacklisted, 4 tags``.

        With marks from screening the blacklist splits, as in ``30 blacklisted by
        you, 12 by screening``. Tags and screening results are left out when
        there are none, as in ``…, 50,820 screening results``.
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
            f"{blacklisted}"
        )
        if self.tags:
            text += f", {_plural(self.tags, 'tag')}"
        if self.results:
            text += f", {_plural(self.results, 'screening result')}"
        return text


def _plural(count: int, noun: str) -> str:
    return f"{count:,} {noun}" if count == 1 else f"{count:,} {noun}s"


def count_curation(curation: Curation) -> CurationCounts:
    entries = curation.entries
    return CurationCounts(
        presets=len(entries),
        favourites=sum(entry.favourite for entry in entries),
        blacklisted_manual=sum(
            entry.blacklisted and entry.blacklist_reason == "manual" for entry in entries
        ),
        blacklisted_by_screening=sum(
            entry.blacklisted and entry.blacklist_reason != "manual" for entry in entries
        ),
        tags=len(curation.tags),
        results=len(curation.results),
    )


@dataclass(frozen=True)
class RestorePreview:
    """What restoring a backup into a library would do, before it runs."""

    counts: CurationCounts
    installed: int
    """Entries whose preset is in the library's current index."""
    current: CurationCounts
    """The library's curation now (what Replace clears)."""
    mismatches: tuple[ResultMismatch, ...] = ()
    """Tests whose results in the backup were made with other settings."""


@dataclass(frozen=True)
class ResultMismatch:
    """A test whose results in a backup were made with other settings than now."""

    check: CheckReason
    results: int
    """How many of the backup's results for this test differ."""
    differences: tuple[str, ...]
    """Such as ``threshold 90% in the backup, 80% here``."""

    def line(self) -> str:
        """Such as ``147 results: threshold 90% in the backup, 80% here``."""
        return f"{_plural(self.results, 'result')}: {'; '.join(self.differences)}"

    @property
    def label(self) -> str:
        return CHECK_LABEL[self.check]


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
        "tags": list(entry.tags),
        "blacklist_reason": entry.blacklist_reason,
        "blacklist_detail": entry.blacklist_detail,
        "check_exempt": entry.check_exempt,
    }


def _results_json(results: Iterable[CheckVerdict]) -> str:
    """The ``check_results`` member: one group per test and settings, one line
    per result (``[hash, passed, detail]``), so 50,000 results stay a few MB."""
    groups: dict[tuple[str, str], list[CheckVerdict]] = {}
    for verdict in results:
        groups.setdefault((verdict.check_id, verdict.cache_key), []).append(verdict)
    parts = []
    for (check, key), verdicts in sorted(groups.items()):
        head = json.dumps({"check": check, "key": key})[:-1]
        rows = ",\n   ".join(
            json.dumps([v.hash, v.passed, v.detail]) for v in verdicts
        )
        parts.append(f'  {head}, "results": [\n   {rows}\n  ]}}')
    return ' "check_results": [\n' + ",\n".join(parts) + "\n ]"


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
    if curation.imported_favourites:
        payload["imported_favourites"] = list(curation.imported_favourites)
    text = json.dumps(payload, indent=1)
    if curation.results:
        text = text[: text.rindex("}")].rstrip() + ",\n" + _results_json(curation.results) + "\n}"
    tmp = path.with_name(f".{path.name}.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(text + "\n", encoding="utf-8")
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


def _parse_results(raw: object) -> tuple[CheckVerdict, ...]:
    """Format 4 ``check_results``; a later result for a preset and test wins."""
    if not isinstance(raw, list):
        raise CurationBackupError("the screening results are not a list")
    out: dict[tuple[str, str], CheckVerdict] = {}
    for index, group in enumerate(raw):
        where = f"screening result group {index + 1}"
        if not isinstance(group, dict):
            raise CurationBackupError(f"{where} is not an object")
        check, key, rows = group.get("check"), group.get("key"), group.get("results")
        if check not in CHECK_REASONS:
            raise CurationBackupError(f"{where} names an unknown test {check!r}")
        if not isinstance(key, str):
            raise CurationBackupError(f"{where} has no valid settings key")
        if not isinstance(rows, list):
            raise CurationBackupError(f"{where} has no result list")
        for row in rows:
            if (
                not isinstance(row, list)
                or len(row) != 3
                or not isinstance(row[0], str)
                or not _HASH_RE.match(row[0])
                or not isinstance(row[1], bool)
                or not isinstance(row[2], str)
            ):
                raise CurationBackupError(f"{where} has a result that is not [hash, passed, detail]")
            out[(row[0], check)] = CheckVerdict(row[0], check, key, row[1], row[2])
    return tuple(out.values())


def _parse_imported_favourites(raw: object) -> tuple[str, ...]:
    if not isinstance(raw, list) or not all(
        isinstance(item, str) and _HASH_RE.match(item) for item in raw
    ):
        raise CurationBackupError("the imported favourites are not a list of hashes")
    return tuple(dict.fromkeys(raw))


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
        if not (entry.favourite or entry.blacklisted or entry.check_exempt):
            continue  # Nothing to restore.
        by_hash[entry.hash] = entry
        for name in entry.tags:
            tags.setdefault(name.casefold(), name)
    results = _parse_results(payload.get("check_results", [])) if version >= 4 else ()
    return Curation(
        entries=tuple(by_hash.values()),
        tags=tuple(sorted(tags.values(), key=str.casefold)),
        results=results,
        imported_favourites=_parse_imported_favourites(
            payload.get("imported_favourites", [])
        ),
    )


def result_mismatches(
    curation: Curation, check_keys: Mapping[str, str]
) -> tuple[ResultMismatch, ...]:
    """Tests whose results in *curation* were made with settings other than
    *check_keys* (the current cache key per test), in test order.

    The texture folders are not compared (see
    :func:`cleave.preset_screening.checks.comparable_key`).
    """
    counts: dict[str, int] = {}
    keys: dict[str, dict[str, None]] = {}
    for verdict in curation.results:
        current = check_keys.get(verdict.check_id)
        if current is None or comparable_key(verdict.cache_key) == comparable_key(current):
            continue
        counts[verdict.check_id] = counts.get(verdict.check_id, 0) + 1
        keys.setdefault(verdict.check_id, {})[verdict.cache_key] = None
    out = []
    for check in CHECK_REASONS:
        if check not in counts:
            continue
        differences: dict[str, None] = {}
        for key in keys[check]:
            for text in key_differences(key, check_keys[check]):
                differences[text] = None
        out.append(ResultMismatch(check, counts[check], tuple(differences)))
    return tuple(out)


def adopt_results(curation: Curation, check_keys: Mapping[str, str]) -> Curation:
    """*curation* with every result relabelled to *check_keys*, so screening
    treats it as current whatever settings made it."""
    if not curation.results:
        return curation
    return dataclasses.replace(
        curation,
        results=tuple(
            dataclasses.replace(verdict, cache_key=check_keys[verdict.check_id])
            if verdict.check_id in check_keys
            else verdict
            for verdict in curation.results
        ),
    )


def preview_restore(
    library: PresetLibrary,
    curation: Curation,
    check_keys: Mapping[str, str] | None = None,
) -> RestorePreview:
    """What restoring *curation* would do. With *check_keys* (the current
    cache key per test) it also lists tests whose results differ."""
    entries = curation.entries
    installed = library.indexed_hashes()
    current = library_curation(library)
    return RestorePreview(
        counts=count_curation(curation),
        installed=sum(entry.hash in installed for entry in entries),
        current=count_curation(current),
        mismatches=result_mismatches(curation, check_keys) if check_keys else (),
    )


def restore_into(
    library: PresetLibrary,
    curation: Curation,
    *,
    replace: bool,
    safety_dir: Path,
    check_keys: Mapping[str, str] | None = None,
    now: datetime | None = None,
) -> Path | None:
    """Save the library's current curation to *safety_dir*, then apply *curation*.

    With *check_keys* (the current cache key per test) the backup's screening
    results are adopted as current (see :func:`adopt_results`); without, they
    keep the settings they were made with.

    Returns the safety backup, or None when there was nothing to save. Raises
    :class:`CurationBackupError` when the safety backup fails; nothing is
    applied then.
    """
    safety: Path | None = None
    current = library_curation(library)
    if not current.empty:
        safety = write_backup(current, safety_dir, now=now)
    if check_keys:
        curation = adopt_results(curation, check_keys)
    library.apply_curation(
        curation.entries,
        tags=curation.tags,
        verdicts=curation.results,
        imported_favourites=curation.imported_favourites,
        replace=replace,
    )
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


@dataclass(frozen=True)
class FavouritesResetResult:
    """What :func:`reset_favourites` cleared, and the safety backup it saved."""

    presets: int
    """Presets that are no longer favourites."""
    tags: tuple[str, ...]
    """Tags deleted."""
    safety: Path | None

    def summary(self) -> str:
        """Such as ``291 favourites cleared, 6 tags deleted``."""
        text = f"{_plural(self.presets, 'favourite')} cleared"
        if self.tags:
            text += f", {_plural(len(self.tags), 'tag')} deleted"
        return text


def reset_favourites(
    library: PresetLibrary,
    *,
    tag: str | None = None,
    delete_tags: bool,
    safety_dir: Path,
    now: datetime | None = None,
) -> FavouritesResetResult:
    """Save the library's curation to *safety_dir*, then clear every favourite,
    or the ones with *tag*.

    See :meth:`PresetLibrary.clear_favourites`. Raises
    :class:`CurationBackupError` when the safety backup fails; nothing is
    cleared then.
    """
    safety: Path | None = None
    current = library_curation(library)
    if not current.empty:
        safety = write_backup(current, safety_dir, now=now)
    presets, tags = library.clear_favourites(tag, delete_tags=delete_tags)
    return FavouritesResetResult(presets=presets, tags=tags, safety=safety)
