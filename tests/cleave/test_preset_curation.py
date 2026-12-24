"""Tests for preset curation backup and restore (JSON keyed by content hash)."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest

from cleave.preset_curation import (
    FORMAT,
    FORMAT_VERSION,
    Curation,
    CurationBackupError,
    back_up_library,
    backup_filename,
    preview_restore,
    read_backup,
    restore_into,
    result_mismatches,
    write_backup,
)
from cleave.preset_library import CheckVerdict, CurationEntry, PresetLibrary, preset_hash

_NOW = datetime(2026, 11, 28, 14, 5, 12)


def _write(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _library(tmp_path: Path) -> tuple[PresetLibrary, Path, Path, Path]:
    root = tmp_path / "presets"
    a = _write(root / "pack" / "a.milk", "a")
    b = _write(root / "pack" / "b.milk", "b")
    c = _write(root / "pack" / "c.milk", "c")
    library = PresetLibrary.in_memory()
    library.index(root)
    return library, a, b, c


def test_backup_round_trip_keeps_every_kind(tmp_path: Path) -> None:
    library, a, b, c = _library(tmp_path)
    library.set_favourite(a, True)
    library.set_blacklisted(b, True)
    library.set_favourite(c, True)

    path, counts = back_up_library(library, tmp_path / "backups", now=_NOW)

    assert path.name == backup_filename(_NOW) == "cleave-curation-2026-11-28-140512.json"
    assert counts.summary() == "3 presets: 2 favourites, 1 blacklisted"
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["format"] == FORMAT
    assert all("path" not in entry for entry in payload["presets"])
    assert set(read_backup(path).entries) == set(library.curation_entries())


def test_fresh_library_restores_before_presets_exist(tmp_path: Path) -> None:
    library, a, _, _ = _library(tmp_path)
    library.set_favourite(a, True)
    path, _ = back_up_library(library, tmp_path / "backups", now=_NOW)

    fresh = PresetLibrary.in_memory()
    entries = read_backup(path)
    assert preview_restore(fresh, entries).installed == 0
    assert restore_into(fresh, entries, replace=False, safety_dir=tmp_path / "s") is None

    fresh_root = tmp_path / "fresh"
    copy = _write(fresh_root / "renamed.milk", "a")
    fresh.index(fresh_root)
    assert fresh.collection_paths("all_favourites") == (copy.resolve(),)
    assert fresh.marker(copy) == " [F]"


def test_merge_adds_flags(tmp_path: Path) -> None:
    library, a, b, c = _library(tmp_path)
    library.set_favourite(a, True)
    library.set_favourite(c, True)
    entries = Curation(
        (
            CurationEntry(hash=preset_hash(b), name="b.milk", favourite=True),
            CurationEntry(hash=preset_hash(c), name="c.milk", blacklisted=True),
        )
    )

    preview = preview_restore(library, entries)
    assert preview.installed == 2
    safety = restore_into(library, entries, replace=False, safety_dir=tmp_path / "s", now=_NOW)

    assert library.is_favourite(a)
    assert library.is_favourite(b)
    assert library.is_blacklisted(c) and library.is_favourite(c)
    assert safety is not None
    saved = {entry.hash: entry for entry in read_backup(safety).entries}
    assert preset_hash(b) not in saved
    assert saved[preset_hash(a)].favourite


def test_older_backup_restores_without_its_roles(tmp_path: Path) -> None:
    library, a, b, _ = _library(tmp_path)
    presets = [
        {"hash": preset_hash(a), "name": "a.milk", "favourite": True, "role": "lead"},
        {"hash": preset_hash(b), "name": "b.milk", "role": "bed"},
    ]
    path = _write(
        tmp_path / "old.json",
        json.dumps({"format": FORMAT, "version": 4, "presets": presets}),
    )

    curation = read_backup(path)
    # A preset that had only a role has nothing left to restore.
    assert preview_restore(library, curation).counts.presets == 1
    restore_into(library, curation, replace=False, safety_dir=tmp_path / "s")
    assert library.is_favourite(a)
    assert [entry.hash for entry in library.curation_entries()] == [preset_hash(a)]


def test_replace_clears_current_curation(tmp_path: Path) -> None:
    library, a, b, _ = _library(tmp_path)
    library.set_favourite(a, True)
    library.set_blacklisted(a, True)
    entries = Curation((CurationEntry(hash=preset_hash(b), name="b.milk", favourite=True),))

    restore_into(library, entries, replace=True, safety_dir=tmp_path / "s")

    assert not library.is_favourite(a)
    assert not library.is_blacklisted(a)
    assert library.is_favourite(b)
    assert library.collection_paths("all_favourites") == (b.resolve(),)


def test_backup_never_overwrites(tmp_path: Path) -> None:
    entry = Curation((CurationEntry(hash="0" * 32, name="x.milk", favourite=True),))
    first = write_backup(entry, tmp_path, now=_NOW)
    second = write_backup(entry, tmp_path, now=_NOW)
    assert first != second and second.exists()
    with pytest.raises(CurationBackupError, match="already exists"):
        write_backup(entry, first)


@pytest.mark.parametrize(
    ("payload", "match"),
    [
        ("not json", "not a preset curation backup"),
        (json.dumps({"format": "other", "version": 1, "presets": []}), "not a preset"),
        (json.dumps({"format": FORMAT, "version": 99, "presets": []}), "newer Cleave"),
        (json.dumps({"format": FORMAT, "version": 1, "presets": [{"hash": "zz"}]}), "valid hash"),
        (
            json.dumps(
                {
                    "format": FORMAT,
                    "version": 2,
                    "presets": [{"hash": "a" * 32, "tags": ["a-tier"]}],
                }
            ),
            "tags but is not a favourite",
        ),
        (
            json.dumps(
                {
                    "format": FORMAT,
                    "version": 2,
                    "presets": [{"hash": "a" * 32, "favourite": True, "tags": ["x/y"]}],
                }
            ),
            "bad tag",
        ),
    ],
)
def test_read_rejects_bad_files(tmp_path: Path, payload: str, match: str) -> None:
    path = _write(tmp_path / "bad.json", payload)
    with pytest.raises(CurationBackupError, match=match):
        read_backup(path)


def test_backup_round_trip_keeps_tags(tmp_path: Path) -> None:
    library, a, b, _ = _library(tmp_path)
    library.add_tag("a-tier")
    library.add_tag("unused")
    library.set_tagged(a, "a-tier", True)
    library.set_favourite(b, True)

    path, counts = back_up_library(library, tmp_path / "backups", now=_NOW)

    assert counts.summary() == "2 presets: 2 favourites, 0 blacklisted, 2 tags"
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["version"] == FORMAT_VERSION
    assert payload["tags"] == ["a-tier", "unused"]
    curation = read_backup(path)
    assert curation.tags == ("a-tier", "unused")

    fresh = PresetLibrary.in_memory()
    fresh.index(tmp_path / "presets")
    restore_into(fresh, curation, replace=False, safety_dir=tmp_path / "s")
    assert fresh.tags() == ("a-tier", "unused")
    assert fresh.tags_of(a) == ("a-tier",)
    assert fresh.is_favourite(b) and fresh.tags_of(b) == ()


def test_version_1_backup_restores_without_tags(tmp_path: Path) -> None:
    library, a, _, _ = _library(tmp_path)
    path = _write(
        tmp_path / "old.json",
        json.dumps(
            {
                "format": FORMAT,
                "version": 1,
                "presets": [{"hash": preset_hash(a), "name": "a.milk", "favourite": True}],
            }
        ),
    )
    curation = read_backup(path)
    assert curation.tags == ()
    restore_into(library, curation, replace=False, safety_dir=tmp_path / "s")
    assert library.is_favourite(a)


def test_preset_tags_join_the_tag_list(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "tags.json",
        json.dumps(
            {
                "format": FORMAT,
                "version": 2,
                "tags": ["B-tier"],
                "presets": [
                    {"hash": "a" * 32, "favourite": True, "tags": [" a-tier ", "b-TIER"]}
                ],
            }
        ),
    )
    curation = read_backup(path)
    assert curation.tags == ("a-tier", "B-tier")
    assert curation.entries[0].tags == ("a-tier", "b-TIER")


def test_format_3_keeps_reasons_and_exemptions(tmp_path: Path) -> None:
    library, a, b, c = _library(tmp_path)
    library.set_blacklisted(a, True, reason="load_error", detail="parse error")
    library.set_blacklisted(b, True, reason="load_error")
    library.set_blacklisted(b, False)
    library.set_blacklisted(c, True)

    path, counts = back_up_library(library, tmp_path / "backups", now=_NOW)
    assert counts.summary() == (
        "3 presets: 0 favourites, 1 blacklisted by you, 1 by screening"
    )
    restored = read_backup(path)
    assert set(restored.entries) == set(library.curation_entries())

    fresh = PresetLibrary.in_memory()
    fresh.index(tmp_path / "presets")
    restore_into(fresh, restored, replace=True, safety_dir=tmp_path / "s")
    assert fresh.blacklist_reason(a) == ("load_error", "parse error")
    assert fresh.is_check_exempt(b) and not fresh.is_blacklisted(b)
    assert fresh.blacklist_reason(c) == ("manual", "")


def test_format_2_restores_every_mark_as_manual(tmp_path: Path) -> None:
    library, a, _, _ = _library(tmp_path)
    path = tmp_path / "old.json"
    path.write_text(
        json.dumps(
            {
                "format": FORMAT,
                "version": 2,
                "presets": [
                    {
                        "hash": preset_hash(a),
                        "name": "a.milk",
                        "blacklisted": True,
                        "blacklist_reason": "load_error",
                        "check_exempt": True,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    restore_into(library, read_backup(path), replace=False, safety_dir=tmp_path / "s")
    assert library.blacklist_reason(a) == ("manual", "")
    assert not library.is_check_exempt(a)


_DARK = "too_dark:v2:pm4.2.0+abc:vis0.15:dark0.9"
_TEX = "missing_texture:v1:pm4.2.0+abc:tex111111111111"


def _verdict(library: PresetLibrary, path: Path, check: str, key: str, passed: bool) -> None:
    digest = library.hash_of(path)
    assert digest is not None
    library.apply_verdicts([(CheckVerdict(digest, check, key, passed, "detail"), path.name)])


def test_backup_round_trip_keeps_screening_results(tmp_path: Path) -> None:
    library, a, b, c = _library(tmp_path)
    _verdict(library, a, "too_dark", _DARK, True)
    _verdict(library, b, "too_dark", _DARK, False)
    _verdict(library, c, "missing_texture", _TEX, True)

    path, counts = back_up_library(library, tmp_path / "backups", now=_NOW)

    assert counts.results == 3
    assert counts.summary().endswith(", 3 screening results")
    curation = read_backup(path)
    assert set(curation.results) == set(library.check_verdicts())

    fresh = PresetLibrary.in_memory()
    fresh.index(tmp_path / "presets")
    restore_into(fresh, curation, replace=False, safety_dir=tmp_path / "s")
    assert set(fresh.check_verdicts()) == set(library.check_verdicts())
    assert fresh.blacklist_reason(b) == ("too_dark", "detail")


def test_merge_backup_result_wins_and_replace_clears_results(tmp_path: Path) -> None:
    library, a, b, _ = _library(tmp_path)
    _verdict(library, a, "too_dark", _DARK, True)
    backup = Curation(entries=(), results=library.check_verdicts())
    library.clear_blacklists(["too_dark"], exemptions=False)
    _verdict(library, a, "too_dark", "too_dark:v1:old", True)
    _verdict(library, b, "too_dark", "too_dark:v1:old", True)

    restore_into(library, backup, replace=False, safety_dir=tmp_path / "s")
    keys = {(v.hash, v.cache_key) for v in library.check_verdicts()}
    assert keys == {(library.hash_of(a), _DARK), (library.hash_of(b), "too_dark:v1:old")}

    restore_into(library, backup, replace=True, safety_dir=tmp_path / "s")
    assert [v.hash for v in library.check_verdicts()] == [library.hash_of(a)]


def test_result_mismatches_name_each_test_and_ignore_texture_folders(tmp_path: Path) -> None:
    library, a, b, c = _library(tmp_path)
    _verdict(library, a, "too_dark", _DARK, True)
    _verdict(library, b, "too_dark", _DARK, True)
    _verdict(library, c, "missing_texture", _TEX, True)
    curation = Curation(entries=(), results=library.check_verdicts())
    current = {
        "too_dark": "too_dark:v2:pm4.2.0+abc:vis0.25:dark0.9",
        "missing_texture": "missing_texture:v1:pm4.2.0+abc:tex222222222222",
    }

    (mismatch,) = result_mismatches(curation, current)

    assert mismatch.check == "too_dark" and mismatch.results == 2
    assert mismatch.line() == "2 results: level very dim in the backup, dim here"
    assert result_mismatches(curation, {**current, "too_dark": _DARK}) == ()


def test_restore_with_check_keys_adopts_results_as_current(tmp_path: Path) -> None:
    library, a, _, c = _library(tmp_path)
    _verdict(library, a, "too_dark", "too_dark:v1:pm4.1.0+old:vis0.15:dark0.8", True)
    _verdict(library, c, "missing_texture", _TEX, True)
    curation = Curation(entries=(), results=library.check_verdicts())
    current = {"too_dark": _DARK, "missing_texture": "missing_texture:v1:pm4.2.0+abc:texmine"}

    fresh = PresetLibrary.in_memory()
    fresh.index(tmp_path / "presets")
    restore_into(fresh, curation, replace=False, safety_dir=tmp_path / "s", check_keys=current)

    assert set(fresh.stored_verdicts("too_dark", _DARK)) == {fresh.hash_of(a)}
    assert set(fresh.stored_verdicts("missing_texture", current["missing_texture"])) == {
        fresh.hash_of(c)
    }


def test_bad_screening_result_is_refused(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "bad.json",
        json.dumps(
            {
                "format": FORMAT,
                "version": 4,
                "presets": [],
                "check_results": [{"check": "too_dark", "key": _DARK, "results": [["x", True, ""]]}],
            }
        ),
    )
    with pytest.raises(CurationBackupError, match="not \\[hash, passed, detail\\]"):
        read_backup(path)
