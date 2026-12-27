"""Tests for the shipped Cleave favourites: the list, importing it, building it."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from cleave.default_blacklist import default_blacklist
from cleave.preset_curation import (
    Curation,
    CurationBackupError,
    back_up_library,
    read_backup,
    restore_into,
    write_backup,
)
from cleave.preset_library import CurationEntry, PresetLibrary, preset_hash
from cleave.shipped_favourites import (
    SHIPPED_FAVOURITES_NAME,
    import_favourites,
    load_shipped_favourites,
    plan_favourites_import,
    shipped_fingerprint,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import build_shipped_favourites as build  # noqa: E402


class _Lib:
    def __init__(self, tmp_path: Path, names: str = "abcd") -> None:
        self.root = tmp_path / "presets"
        self.backups = tmp_path / "backups"
        self.paths: dict[str, Path] = {}
        for name in names:
            path = self.root / "presets-en-d" / f"{name}.milk"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(name, encoding="utf-8")
            self.paths[name] = path
        self.library = PresetLibrary.in_memory()
        self.library.index(self.root)

    def ship(self, names: str, tag: str = "a-tier") -> Curation:
        return Curation(
            tuple(
                CurationEntry(
                    preset_hash(self.paths[n]), f"{n}.milk", favourite=True, tags=(tag,)
                )
                for n in names
            ),
            tags=(tag,),
        )

    def do_import(self, shipped: Curation, *, tags: bool = True) -> Path | None:
        plan = plan_favourites_import(self.library, shipped)
        return import_favourites(self.library, plan, tags=tags, safety_dir=self.backups)

    def new(self, shipped: Curation) -> list[str]:
        return [e.name[0] for e in plan_favourites_import(self.library, shipped).entries]


def test_shipped_list_holds_only_usable_tagged_favourites() -> None:
    shipped = load_shipped_favourites()
    assert shipped.entries and not shipped.results and not shipped.imported_favourites
    assert all(e.favourite and not e.blacklisted for e in shipped.entries)
    assert not {e.hash for e in shipped.entries} & default_blacklist()
    assert build.IMPORT_TAG not in shipped.tags


def test_windows_build_bundles_the_list() -> None:
    spec = Path(__file__).resolve().parents[2] / "packaging" / "cleave.spec"
    assert SHIPPED_FAVOURITES_NAME in spec.read_text(encoding="utf-8")


def test_missing_list_is_empty(tmp_path: Path) -> None:
    assert load_shipped_favourites(tmp_path / "none.json").entries == ()


def test_import_adds_favourites_with_their_shipped_tags(tmp_path: Path) -> None:
    lib = _Lib(tmp_path)
    assert lib.do_import(lib.ship("ab")) is None  # nothing to back up
    assert lib.library.tags_of(lib.paths["a"]) == ("a-tier",)
    assert not lib.library.is_favourite(lib.paths["c"])


def test_import_without_tags_adds_none(tmp_path: Path) -> None:
    lib = _Lib(tmp_path)
    lib.do_import(lib.ship("a"), tags=False)
    assert lib.library.is_favourite(lib.paths["a"])
    assert lib.library.tags() == ()


def test_the_users_curation_wins(tmp_path: Path) -> None:
    lib = _Lib(tmp_path)
    lib.library.set_favourite(lib.paths["a"], True)
    lib.library.set_blacklisted(lib.paths["b"], True)
    shipped = lib.ship("abc")
    plan = plan_favourites_import(lib.library, shipped)
    assert (len(plan.entries), plan.installed, plan.blacklisted) == (1, 1, 1)
    safety = lib.do_import(shipped)
    assert safety is not None and safety.is_file()
    assert lib.library.tags_of(lib.paths["a"]) == ()
    assert not lib.library.is_favourite(lib.paths["b"])
    # Off the blacklist later, it is on offer again.
    lib.library.set_blacklisted(lib.paths["b"], False)
    assert lib.new(shipped) == ["b"]


def test_a_later_list_offers_only_what_is_new(tmp_path: Path) -> None:
    lib = _Lib(tmp_path)
    lib.library.set_favourite(lib.paths["b"], True)  # theirs before the import
    lib.do_import(lib.ship("ab"))
    lib.library.set_favourite(lib.paths["a"], False)
    lib.library.set_favourite(lib.paths["b"], False)
    assert lib.new(lib.ship("abc")) == ["c"]
    lib.do_import(lib.ship("abc"))
    assert not lib.library.is_favourite(lib.paths["a"])
    assert lib.library.is_favourite(lib.paths["c"])


def test_import_record_survives_reopening_and_restoring(tmp_path: Path) -> None:
    lib = _Lib(tmp_path)
    shipped = lib.ship("a")
    lib.library = PresetLibrary.open(tmp_path / "cleave.db")
    lib.library.index(lib.root)
    lib.do_import(shipped)
    lib.library.set_favourite(lib.paths["a"], False)
    lib.library.set_favourite(lib.paths["b"], True)
    lib.library.close()
    lib.library = PresetLibrary.open(tmp_path / "cleave.db")
    assert lib.new(shipped) == []
    backup, _counts = back_up_library(lib.library, lib.backups)
    fresh = PresetLibrary.in_memory()
    restore_into(fresh, read_backup(backup), replace=False, safety_dir=lib.backups)
    assert plan_favourites_import(fresh, shipped).entries == ()
    lib.library.close()


def test_failed_backup_imports_nothing(tmp_path: Path) -> None:
    lib = _Lib(tmp_path)
    lib.library.set_favourite(lib.paths["d"], True)
    failing = patch(
        "cleave.shipped_favourites.write_backup", side_effect=CurationBackupError("full")
    )
    with failing, pytest.raises(CurationBackupError):
        lib.do_import(lib.ship("a"))
    assert lib.new(lib.ship("a")) == ["a"]


def test_fingerprint_follows_the_presets_not_the_tags(tmp_path: Path) -> None:
    lib = _Lib(tmp_path)
    assert shipped_fingerprint(lib.ship("ab")) == shipped_fingerprint(lib.ship("ba", "x"))
    assert shipped_fingerprint(lib.ship("ab")) != shipped_fingerprint(lib.ship("a"))


def test_build_ships_pack_favourites_and_reports_changes(tmp_path: Path) -> None:
    lib = _Lib(tmp_path)
    db = tmp_path / "cleave.db"
    library = PresetLibrary.open(db)
    loose = lib.root / "mine" / "own.milk"
    loose.parent.mkdir()
    loose.write_text("own", encoding="utf-8")
    library.index(lib.root)
    for name in "abc":
        library.set_favourite(lib.paths[name], True)
    library.set_favourite(loose, True)
    library.add_tag("top")
    library.set_tagged(lib.paths["a"], "top", True)
    library.add_tag(build.IMPORT_TAG)
    library.set_tagged(lib.paths["a"], build.IMPORT_TAG, True)
    library.set_blacklisted(lib.paths["b"], True)
    library.close()

    known_bad = frozenset({preset_hash(lib.paths["c"])})
    found = build.library_favourites(db, known_bad)
    assert [(e.name, e.tags) for e in found.curation.entries] == [("a.milk", ("top",))]
    assert found.blacklisted == ("b.milk", "c.milk")
    assert found.not_in_a_pack == ("own.milk",)

    text, changed = build.report(lib.ship("ad"), found)
    assert changed
    assert "Added: 0" in text and "Removed: 1\n  d.milk [a-tier]" in text
    assert "Retagged: 1\n  a.milk: a-tier -> top" in text
    saved = write_backup(found.curation, tmp_path / "list.json")
    assert build.report(read_backup(saved), found)[1] is False
