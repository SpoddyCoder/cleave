"""Tests for the SQLite preset library (content hashes and curation state)."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

import pytest

from cleave import preset_library
from cleave.preset_library import (
    CHECK_REASONS,
    CheckVerdict,
    CurationEntry,
    FavouriteTag,
    PresetLibrary,
    PresetLibraryError,
    marker_tooltip,
    preset_hash,
)
from cleave.preset_playlist import playlist_at_collection, playlist_at_dir


def _write(path: Path, content: str | bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")
    return path


def test_hash_ignores_line_endings(tmp_path: Path) -> None:
    lf = _write(tmp_path / "lf.milk", b"a=1\nb=2\n")
    crlf = _write(tmp_path / "crlf.milk", b"a=1\r\nb=2\r\n")
    assert preset_hash(lf) == preset_hash(crlf)


def test_reindex_rehashes_only_changed_files(tmp_path: Path, monkeypatch) -> None:
    root = tmp_path / "presets"
    a = _write(root / "pack" / "a.milk", "a")
    b = _write(root / "pack" / "b.milk", "b")
    db = tmp_path / "cleave.db"
    calls: list[Path] = []
    real = preset_library.preset_hash

    def counting(path: Path) -> str:
        calls.append(path)
        return real(path)

    monkeypatch.setattr(preset_library, "preset_hash", counting)
    library = PresetLibrary.open(db)
    library.index(root)
    assert len(calls) == 2
    library.close()

    calls.clear()
    _write(b, "b changed")
    os.utime(b, ns=(b.stat().st_atime_ns, b.stat().st_mtime_ns + 1_000_000))
    a.unlink()
    library = PresetLibrary.open(db)
    library.index(root)
    assert calls == [b.resolve()]
    conn = sqlite3.connect(db)
    paths = [row[0] for row in conn.execute("SELECT path FROM files")]
    conn.close()
    assert paths == [str(b.resolve())]


def test_flags_persist_and_follow_a_moved_preset(tmp_path: Path) -> None:
    root = tmp_path / "presets"
    src = _write(root / "pack" / "demo.milk", "demo")
    db = tmp_path / "cleave.db"
    library = PresetLibrary.open(db)
    library.index(root)
    library.set_favourite(src, True)
    library.set_role(src, "pulse")
    library.close()

    moved = root / "other" / "renamed.milk"
    moved.parent.mkdir()
    src.rename(moved)
    library = PresetLibrary.open(db)
    library.index(root)
    assert library.is_favourite(moved)
    assert library.role_of(moved) == "pulse"
    assert library.collection_paths("all_favourites") == (moved.resolve(),)
    assert library.marker(moved) == " [F] [R:P]"


def test_collection_dedupes_by_hash_and_stays_under_root(tmp_path: Path) -> None:
    root = tmp_path / "presets"
    first = _write(root / "a" / "same.milk", "same")
    _write(root / "b" / "same.milk", "same")
    outside = _write(tmp_path / "project" / "user_presets" / "same.milk", "same")
    library = PresetLibrary.in_memory()
    library.index(root)
    library.set_favourite(outside, True)

    assert library.collection_paths("all_favourites") == (first.resolve(),)
    assert library.marker(outside, in_preset_list=True) == " [F] [L]"


def test_visible_drops_blacklisted(tmp_path: Path) -> None:
    root = tmp_path / "presets"
    keep = _write(root / "pack" / "keep.milk", "keep")
    hide = _write(root / "pack" / "hide.milk", "hide")
    library = PresetLibrary.in_memory()
    library.index(root)
    library.set_blacklisted(hide, True)

    assert library.visible([keep.resolve(), hide.resolve()]) == (keep.resolve(),)
    assert playlist_at_dir(root / "pack", catalog=library).paths == (keep.resolve(),)
    assert library.collection_paths("blacklisted") == (hide.resolve(),)
    assert library.marker(hide) == " [B]"


def test_schema_version_mismatch_raises(tmp_path: Path) -> None:
    db = tmp_path / "cleave.db"
    PresetLibrary.open(db).close()
    conn = sqlite3.connect(db)
    conn.execute("PRAGMA user_version = 99")
    conn.commit()
    conn.close()
    with pytest.raises(PresetLibraryError):
        PresetLibrary.open(db)


def test_index_cancel_returns_false(tmp_path: Path) -> None:
    _write(tmp_path / "presets" / "a.milk", "a")
    library = PresetLibrary.in_memory()
    assert library.index(tmp_path / "presets", lambda done, total: False) is False


def test_top_level_browse_steps_through_collections(tmp_path: Path) -> None:
    root = tmp_path / "presets"
    fav = _write(root / "alpha" / "fav.milk", "fav")
    _write(root / "beta" / "b.milk", "b")
    library = PresetLibrary.in_memory()
    library.index(root)
    library.set_favourite(fav, True)
    playlist = playlist_at_dir(root / "alpha", catalog=library)

    display = playlist.directory_display(root)
    assert (display.path, display.position) == ("alpha/", "7/8")

    assert playlist.step_sibling(-1, preset_root=root)
    assert playlist.collection == "blacklisted"
    assert playlist.paths == ()
    assert playlist.config_preset_path(root) == "alpha/"

    for _ in range(5):
        playlist.step_sibling(-1, preset_root=root)
    # Favourites is a folder: it holds All favourites and the tags, no presets.
    assert playlist.collection == "favourites"
    assert playlist.paths == ()
    display = playlist.directory_display(root)
    assert (display.path, display.position) == ("Favourites", "1/8")
    assert (display.can_go_up, display.can_go_down) == (False, True)
    assert not playlist.go_parent(root)
    assert playlist.enter_child(root)
    assert playlist.collection == "all_favourites"
    assert playlist.current == fav.resolve()
    display = playlist.directory_display(root)
    assert (display.path, display.position) == ("Favourites / All favourites", "1/1")
    assert playlist.config_preset_path(root) == "alpha/fav.milk"
    assert playlist.go_parent(root)
    assert playlist.collection == "favourites"

    assert playlist.step_sibling(-1, preset_root=root)
    assert playlist.collection is None
    assert playlist.current_dir == (root / "beta").resolve()


def test_collection_playlist_from_unfiltered_catalog_is_empty(tmp_path: Path) -> None:
    playlist = playlist_at_collection(
        "favourites", current_dir=tmp_path, catalog=PresetLibrary.in_memory()
    )
    assert playlist.paths == ()


def test_enter_collection_jumps_from_a_nested_folder(tmp_path: Path) -> None:
    root = tmp_path / "presets"
    fav = _write(root / "alpha" / "deep" / "fav.milk", "fav")
    library = PresetLibrary.in_memory()
    library.index(root)
    library.set_favourite(fav, True)
    playlist = playlist_at_dir(root / "alpha" / "deep", catalog=library)

    assert playlist.enter_collection("all_favourites")
    assert playlist.collection == "all_favourites"
    assert playlist.current == fav.resolve()
    assert playlist.current_dir == (root / "alpha" / "deep").resolve()
    assert not playlist.enter_collection("all_favourites")

    assert playlist.enter_collection("bed")
    assert playlist.collection == "bed"
    assert playlist.paths == ()


def test_marker_tooltip_names_flags_and_roles() -> None:
    assert marker_tooltip("[F]") == "Favourite"
    assert marker_tooltip("[B]") == "Blacklisted"
    assert marker_tooltip("[L]") == "In the preset list"
    assert marker_tooltip("[FB]") is None
    assert marker_tooltip("[R:B]") == "Role: bed (calm, dark background)"
    assert marker_tooltip("[R:Z]") is None
    assert marker_tooltip("[X]") is None
    assert marker_tooltip("F") is None


def test_scan_follows_symlinked_folders_once_under_real_paths(tmp_path: Path) -> None:
    root = tmp_path / "presets"
    real = _write(tmp_path / "elsewhere" / "pack" / "a.milk", "a")
    _write(root / "local" / "b.milk", "b")
    _write(root / "local" / "notes.txt", "x")
    (root / "linked").symlink_to(tmp_path / "elsewhere" / "pack", target_is_directory=True)
    (root / "local" / "loop").symlink_to(root, target_is_directory=True)

    found = sorted(path for path, _, _ in preset_library.scan_milk_files(root))

    assert found == sorted([str(real.resolve()), str((root / "local" / "b.milk").resolve())])


def test_favourite_through_symlinked_folder_matches_index(tmp_path: Path) -> None:
    root = tmp_path / "presets"
    _write(tmp_path / "elsewhere" / "a.milk", "a")
    (root).mkdir()
    (root / "linked").symlink_to(tmp_path / "elsewhere", target_is_directory=True)
    library = PresetLibrary.in_memory()
    library.index(root)

    library.set_favourite(root / "linked" / "a.milk", True)

    assert library.is_favourite((tmp_path / "elsewhere" / "a.milk").resolve())


def _bump_mtime(path: Path) -> None:
    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))


def test_load_index_reuses_stored_index_without_hashing(
    tmp_path: Path, monkeypatch
) -> None:
    root = tmp_path / "presets"
    fav = _write(root / "pack" / "fav.milk", "fav")
    db = tmp_path / "cleave.db"
    library = PresetLibrary.open(db)
    library.index(root)
    library.set_favourite(fav, True)
    library.close()

    monkeypatch.setattr(preset_library, "scan_milk_files", None)
    monkeypatch.setattr(preset_library, "preset_hash", None)
    library = PresetLibrary.open(db)

    assert library.load_index(root)
    assert library.root == root.resolve()
    assert library.collection_paths("all_favourites") == (fav.resolve(),)
    library.close()


def test_load_index_refuses_when_a_pack_is_added_or_removed(tmp_path: Path) -> None:
    root = tmp_path / "presets"
    _write(root / "pack" / "a.milk", "a")
    library = PresetLibrary.in_memory()
    library.index(root)
    revision = library.revision

    _write(root / "new pack" / "b.milk", "b")
    _bump_mtime(root)
    assert not library.load_index(root)
    assert library.revision == revision

    library.index(root)
    assert library.load_index(root)


def test_load_index_refuses_when_a_top_level_folder_changes(tmp_path: Path) -> None:
    root = tmp_path / "presets"
    _write(root / "pack" / "a.milk", "a")
    library = PresetLibrary.in_memory()
    library.index(root)

    _write(root / "pack" / "b.milk", "b")
    _bump_mtime(root / "pack")

    assert not library.load_index(root)


def test_load_index_refuses_a_root_never_indexed(tmp_path: Path) -> None:
    _write(tmp_path / "one" / "a.milk", "a")
    _write(tmp_path / "two" / "b.milk", "b")
    library = PresetLibrary.in_memory()
    library.index(tmp_path / "one")

    assert not library.load_index(tmp_path / "two")
    assert library.load_index(tmp_path / "one")


def test_cancelled_index_leaves_no_fingerprint(tmp_path: Path) -> None:
    root = tmp_path / "presets"
    _write(root / "a.milk", "a")
    library = PresetLibrary.in_memory()

    assert library.index(root, lambda done, total: False) is False
    assert not library.load_index(root)


def test_open_upgrades_version_1_and_keeps_curation(tmp_path: Path) -> None:
    db = tmp_path / "cleave.db"
    conn = sqlite3.connect(db)
    conn.executescript(
        """
        CREATE TABLE files (path TEXT PRIMARY KEY, size INTEGER NOT NULL,
            mtime_ns INTEGER NOT NULL, hash TEXT NOT NULL);
        CREATE INDEX files_hash ON files(hash);
        CREATE TABLE favourites (hash TEXT PRIMARY KEY, name TEXT NOT NULL);
        CREATE TABLE blacklist (hash TEXT PRIMARY KEY, name TEXT NOT NULL);
        CREATE TABLE roles (hash TEXT PRIMARY KEY, role TEXT NOT NULL
            CHECK (role IN ('bed', 'pulse', 'lead', 'accent')), name TEXT NOT NULL);
        PRAGMA user_version = 1;
        """
    )
    fav = _write(tmp_path / "presets" / "fav.milk", "fav")
    conn.execute(
        "INSERT INTO favourites (hash, name) VALUES (?, ?)", (preset_hash(fav), "fav.milk")
    )
    conn.commit()
    conn.close()

    library = PresetLibrary.open(db)
    assert library.is_favourite(fav)
    assert not library.load_index(tmp_path / "presets")
    library.index(tmp_path / "presets")
    assert library.load_index(tmp_path / "presets")
    library.close()

    conn = sqlite3.connect(db)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == preset_library.SCHEMA_VERSION
    conn.close()


def test_indexed_paths_sorted_and_follow_reindex(tmp_path: Path) -> None:
    root = tmp_path / "presets"
    b = _write(root / "b" / "two.milk", "two")
    a = _write(root / "a" / "one.milk", "one")
    library = PresetLibrary.in_memory()
    assert library.indexed_paths() == ()
    library.index(root)
    assert library.indexed_paths() == (a.resolve(), b.resolve())

    c = _write(root / "a" / "deep" / "three.milk", "three")
    library.index(root)
    assert c.resolve() in library.indexed_paths()


def test_preset_counts_by_dir_counts_below_and_drop_blacklisted(tmp_path: Path) -> None:
    root = tmp_path / "presets"
    _write(root / "pack" / "one.milk", "one")
    hide = _write(root / "pack" / "deep" / "two.milk", "two")
    _write(root / "pack" / "deep" / "three.milk", "three")
    library = PresetLibrary.in_memory()
    library.index(root)
    resolved = root.resolve()

    counts = library.preset_counts_by_dir()
    assert counts[resolved] == 3
    assert counts[resolved / "pack"] == 3
    assert counts[resolved / "pack" / "deep"] == 2

    library.set_blacklisted(hide, True)
    counts = library.preset_counts_by_dir()
    assert counts[resolved / "pack"] == 2
    assert counts[resolved / "pack" / "deep"] == 1


def test_tags_favourite_the_preset_and_go_when_it_is_unfavourited(tmp_path: Path) -> None:
    root = tmp_path / "presets"
    a = _write(root / "pack" / "a.milk", "a")
    b = _write(root / "pack" / "b.milk", "b")
    db = tmp_path / "cleave.db"
    library = PresetLibrary.open(db)
    library.index(root)

    assert library.add_tag("  lots  of black ") == "lots of black"
    assert library.add_tag("A-tier") == "A-tier"
    assert library.tags() == ("A-tier", "lots of black")
    for bad, message in (
        ("", "Enter a name"),
        ("a-TIER", "already a tag named a-TIER"),
        ("x/y", "cannot contain"),
        ("x" * 41, "at most 40"),
    ):
        with pytest.raises(ValueError, match=message):
            library.add_tag(bad)

    library.set_tagged(a, "A-tier", True)
    library.set_tagged(a, "lots of black", True)
    library.set_tagged(b, "lots of black", True)
    assert library.is_favourite(a) and library.is_favourite(b)
    assert library.tags_of(a) == ("A-tier", "lots of black")
    assert library.collection_paths(FavouriteTag("lots of black")) == (
        a.resolve(),
        b.resolve(),
    )
    assert library.favourite_collections() == (
        "all_favourites",
        FavouriteTag("A-tier"),
        FavouriteTag("lots of black"),
    )
    entry = next(e for e in library.curation_entries() if e.hash == preset_hash(a))
    assert entry.tags == ("A-tier", "lots of black")
    library.close()

    library = PresetLibrary.open(db)
    library.index(root)
    assert library.tags_of(a) == ("A-tier", "lots of black")
    library.set_tagged(b, "lots of black", False)
    assert library.is_favourite(b) and library.tags_of(b) == ()
    assert library.set_favourite(a, False) == 2
    assert library.tags_of(a) == ()
    assert library.tags() == ("A-tier", "lots of black")
    assert library.collection_paths(FavouriteTag("A-tier")) == ()
    library.close()


def test_apply_curation_merges_tags_by_name_and_replace_clears_them(tmp_path: Path) -> None:
    root = tmp_path / "presets"
    a = _write(root / "pack" / "a.milk", "a")
    b = _write(root / "pack" / "b.milk", "b")
    library = PresetLibrary.in_memory()
    library.index(root)
    library.add_tag("A-tier")
    library.set_tagged(a, "A-tier", True)

    library.apply_curation(
        (CurationEntry(hash=preset_hash(b), name="b.milk", favourite=True, tags=("a-tier",)),),
        tags=("a-tier", "empty"),
        replace=False,
    )
    assert library.tags() == ("A-tier", "empty")
    assert library.collection_paths(FavouriteTag("A-tier")) == (a.resolve(), b.resolve())

    library.apply_curation(
        (CurationEntry(hash=preset_hash(b), name="b.milk", favourite=True),),
        replace=True,
    )
    assert library.tags() == ()
    assert library.tags_of(b) == ()
    assert not library.is_favourite(a)


def test_tag_playlist_steps_through_tags_and_goes_up_to_favourites(tmp_path: Path) -> None:
    root = tmp_path / "presets"
    a = _write(root / "pack" / "a.milk", "a")
    b = _write(root / "pack" / "b.milk", "b")
    library = PresetLibrary.in_memory()
    library.index(root)
    for tag, path in (("a-tier", a), ("b-tier", b)):
        library.add_tag(tag)
        library.set_tagged(path, tag, True)
    playlist = playlist_at_collection("favourites", current_dir=root / "pack", catalog=library)

    display = playlist.directory_display(root)
    assert (display.can_go_up, display.can_go_down) == (False, True)
    assert playlist.enter_child(root)
    assert playlist.collection == "all_favourites"
    assert playlist.paths == (a.resolve(), b.resolve())
    assert playlist.step_sibling(1, preset_root=root)
    assert playlist.collection == FavouriteTag("a-tier")
    assert playlist.paths == (a.resolve(),)
    display = playlist.directory_display(root)
    assert (display.path, display.position) == ("Favourites / a-tier", "2/3")
    assert (display.can_go_up, display.can_go_down) == (True, False)

    assert playlist.step_sibling(1, preset_root=root)
    assert playlist.collection == FavouriteTag("b-tier")
    assert playlist.step_sibling(1, preset_root=root)
    assert playlist.collection == "all_favourites"

    assert playlist.go_parent(root)
    assert playlist.collection == "favourites"
    # Like a folder holding only subfolders, Favourites has no preset to play.
    assert playlist.paths == ()
    assert playlist.config_preset_path(root) == "pack/"


def test_marker_tooltip_lists_tags_on_the_favourite_marker() -> None:
    assert marker_tooltip("[F]", tags=("a-tier", "dark")) == "Favourite. Tags: a-tier, dark"
    assert marker_tooltip("[B]", tags=("a-tier",)) == "Blacklisted"


def test_rename_and_delete_tag_keep_the_favourites(tmp_path: Path) -> None:
    root = tmp_path / "presets"
    a = _write(root / "pack" / "a.milk", "a")
    db = tmp_path / "cleave.db"
    library = PresetLibrary.open(db)
    library.index(root)
    library.add_tag("dark")
    library.add_tag("bright")
    library.set_tagged(a, "dark", True)

    with pytest.raises(ValueError, match="already a tag named Bright"):
        library.rename_tag("dark", "Bright")
    assert library.rename_tag("dark", "Dark") == "Dark"
    assert library.rename_tag("Dark", "deep") == "deep"
    assert library.tags() == ("bright", "deep")
    assert library.tags_of(a) == ("deep",)
    library.close()

    library = PresetLibrary.open(db)
    library.index(root)
    assert library.tags_of(a) == ("deep",)
    assert library.delete_tag("deep") == 1
    assert library.delete_tag("deep") == 0
    assert library.tags() == ("bright",)
    assert library.tags_of(a) == () and library.is_favourite(a)
    library.close()


def test_open_upgrades_version_3_and_keeps_blacklist_as_manual(tmp_path: Path) -> None:
    db = tmp_path / "cleave.db"
    conn = sqlite3.connect(db)
    conn.executescript(
        """
        CREATE TABLE files (path TEXT PRIMARY KEY, size INTEGER NOT NULL,
            mtime_ns INTEGER NOT NULL, hash TEXT NOT NULL);
        CREATE INDEX files_hash ON files(hash);
        CREATE TABLE favourites (hash TEXT PRIMARY KEY, name TEXT NOT NULL);
        CREATE TABLE blacklist (hash TEXT PRIMARY KEY, name TEXT NOT NULL);
        CREATE TABLE roles (hash TEXT PRIMARY KEY, role TEXT NOT NULL
            CHECK (role IN ('bed', 'pulse', 'lead', 'accent')), name TEXT NOT NULL);
        CREATE TABLE index_state (root TEXT PRIMARY KEY, fingerprint TEXT NOT NULL);
        CREATE TABLE tags (name TEXT PRIMARY KEY COLLATE NOCASE);
        CREATE TABLE favourite_tags (hash TEXT NOT NULL,
            tag TEXT NOT NULL COLLATE NOCASE, PRIMARY KEY (hash, tag));
        PRAGMA user_version = 3;
        """
    )
    bad = _write(tmp_path / "presets" / "bad.milk", "bad")
    conn.execute(
        "INSERT INTO blacklist (hash, name) VALUES (?, ?)", (preset_hash(bad), "bad.milk")
    )
    conn.commit()
    conn.close()

    library = PresetLibrary.open(db)
    assert library.blacklist_reason(bad) == ("manual", "")
    library.set_blacklisted(bad, False)
    assert not library.is_check_exempt(bad)
    library.close()


def _checked_library(tmp_path: Path) -> tuple[PresetLibrary, Path, Path]:
    root = tmp_path / "presets"
    a = _write(root / "a.milk", "a")
    b = _write(root / "b.milk", "b")
    library = PresetLibrary.in_memory()
    library.index(root)
    return library, a, b


def test_restoring_a_check_mark_exempts_and_a_manual_mark_clears_it(
    tmp_path: Path,
) -> None:
    library, a, _ = _checked_library(tmp_path)
    library.set_blacklisted(a, True, reason="load_error", detail="parse error")
    assert library.blacklist_reason(a) == ("load_error", "parse error")

    library.set_blacklisted(a, False)
    assert library.is_check_exempt(a)
    assert not library.is_blacklisted(a)

    library.set_blacklisted(a, True)
    assert library.blacklist_reason(a) == ("manual", "")
    assert not library.is_check_exempt(a)
    library.set_blacklisted(a, False)
    assert not library.is_check_exempt(a)


def test_verdicts_blacklist_failures_and_stale_keys_count_as_unchecked(
    tmp_path: Path,
) -> None:
    library, a, b = _checked_library(tmp_path)
    ha, hb = preset_hash(a), preset_hash(b)
    added = library.apply_verdicts(
        [
            (CheckVerdict(ha, "load_error", "k1", False, "parse error"), "a.milk"),
            (CheckVerdict(hb, "load_error", "k1", True), "b.milk"),
        ]
    )
    assert [v.hash for v in added] == [ha]
    assert library.blacklist_reason(a) == ("load_error", "parse error")
    assert not library.is_blacklisted(b)
    assert set(library.stored_verdicts("load_error", "k1")) == {ha, hb}
    assert library.stored_verdicts("load_error", "k2") == {}

    # A later pass for the same check lifts its mark without an exemption.
    library.apply_verdicts([(CheckVerdict(ha, "load_error", "k2", True), "a.milk")])
    assert not library.is_blacklisted(a)
    assert not library.is_check_exempt(a)


def _blacklist_by_every_reason(tmp_path: Path):
    library, a, b = _checked_library(tmp_path)
    ha, hb = preset_hash(a), preset_hash(b)
    library.set_favourite(a, True)
    library.apply_verdicts(
        [
            (CheckVerdict(ha, "load_error", "k1", False, "parse error"), "a.milk"),
            (CheckVerdict(hb, "load_error", "k1", False, "parse error"), "b.milk"),
        ]
    )
    library.set_blacklisted(a, False)  # a: exempt from checks
    library.set_blacklisted(b, True)  # b: blacklisted by you
    return library, a, b


def test_blacklist_counts_by_reason(tmp_path: Path) -> None:
    library, _, _ = _blacklist_by_every_reason(tmp_path)
    assert library.blacklist_counts() == {
        "manual": 1,
        "load_error": 0,
        "compile_error": 0,
        "shader_error": 0,
        "missing_texture": 0,
        "too_dark": 0,
        "whiteout": 0,
        "faded": 0,
    }
    assert library.check_exempt_count() == 1


def test_clear_blacklists_by_reason_keeps_the_rest(tmp_path: Path) -> None:
    library, a, b = _blacklist_by_every_reason(tmp_path)
    assert library.clear_blacklists(["load_error"], exemptions=False) == (0, 0)
    assert library.is_blacklisted(b) and library.is_check_exempt(a)
    assert library.stored_verdicts("load_error", "k1") == {}

    assert library.clear_blacklists(["manual"], exemptions=False) == (1, 0)
    assert not library.is_blacklisted(b) and library.is_check_exempt(a)


def test_clear_exemptions_forgets_their_verdicts(tmp_path: Path) -> None:
    library, a, b = _blacklist_by_every_reason(tmp_path)
    assert library.clear_blacklists([], exemptions=True) == (0, 1)
    assert not library.is_check_exempt(a)
    assert set(library.stored_verdicts("load_error", "k1")) == {preset_hash(b)}
    assert library.is_blacklisted(b) and library.is_favourite(a)


def test_verdicts_leave_exempt_and_manual_presets_alone(tmp_path: Path) -> None:
    library, a, b = _checked_library(tmp_path)
    library.set_blacklisted(a, True, reason="load_error")
    library.set_blacklisted(a, False)
    library.set_blacklisted(b, True)
    added = library.apply_verdicts(
        [
            (CheckVerdict(preset_hash(a), "load_error", "k", False), "a.milk"),
            (CheckVerdict(preset_hash(b), "load_error", "k", False), "b.milk"),
        ]
    )
    assert added == []
    assert not library.is_blacklisted(a)
    assert library.blacklist_reason(b) == ("manual", "")


def test_reason_collections_split_the_blacklist(tmp_path: Path) -> None:
    library, a, b = _checked_library(tmp_path)
    library.set_blacklisted(a, True, reason="load_error")
    library.set_blacklisted(b, True)
    assert library.blacklist_collections() == (
        "all_blacklisted",
        "blacklisted_manual",
        "blacklisted_load_error",
        "blacklisted_compile_error",
        "blacklisted_shader_error",
        "blacklisted_missing_texture",
        "blacklisted_too_dark",
        "blacklisted_whiteout",
        "blacklisted_faded",
    )
    assert library.collection_paths("blacklisted") == (a.resolve(), b.resolve())
    assert library.collection_paths("all_blacklisted") == (a.resolve(), b.resolve())
    assert library.collection_paths("blacklisted_manual") == (b.resolve(),)
    assert library.collection_paths("blacklisted_load_error") == (a.resolve(),)
    assert preset_library.collection_label("blacklisted_load_error", full=True) == (
        "Blacklisted / Load errors"
    )


def test_marker_tooltip_names_a_check_reason() -> None:
    assert marker_tooltip("[B]", blacklist=("load_error", "parse error")) == (
        "Blacklisted: load error (parse error)"
    )
    assert marker_tooltip("[B]", blacklist=("manual", "")) == "Blacklisted"


def test_overview_counts_indexed_presets_once_each(tmp_path: Path) -> None:
    root = tmp_path / "presets"
    a = _write(root / "a" / "same.milk", "same")
    _write(root / "b" / "same.milk", "same")
    b = _write(root / "a" / "two.milk", "two")
    c = _write(root / "a" / "three.milk", "three")
    outside = _write(tmp_path / "elsewhere" / "other.milk", "other")
    library = PresetLibrary.in_memory()
    library.index(root)
    library.set_favourite(a, True)
    library.set_favourite(outside, True)
    library.add_tag("a-tier")
    library.set_role(b, "pulse")
    library.set_blacklisted(b, True)
    library.set_blacklisted(c, True, reason="load_error")

    overview = library.overview()
    assert overview.presets == 3
    assert overview.favourites == 1
    assert overview.tags == 1
    assert overview.with_role == 1
    assert overview.blacklisted == {
        "manual": 1,
        "load_error": 1,
        "compile_error": 0,
        "shader_error": 0,
        "missing_texture": 0,
        "too_dark": 0,
        "whiteout": 0,
        "faded": 0,
    }
    assert overview.blacklisted_total == 2

    library.set_blacklisted(c, False)
    assert library.overview().blacklisted == {
        "manual": 1,
        "load_error": 0,
        "compile_error": 0,
        "shader_error": 0,
        "missing_texture": 0,
        "too_dark": 0,
        "whiteout": 0,
        "faded": 0,
    }


def test_whiteout_names_the_mark_when_faded_fails_too(tmp_path: Path) -> None:
    library, a, b = _checked_library(tmp_path)
    ha, hb = preset_hash(a), preset_hash(b)
    assert CHECK_REASONS.index("whiteout") < CHECK_REASONS.index("faded")
    library.apply_verdicts(
        [
            (CheckVerdict(ha, "whiteout", "k", False, "white from 5 s, 100%"), "a.milk"),
            (CheckVerdict(ha, "faded", "k", False, "faded"), "a.milk"),
            (CheckVerdict(hb, "whiteout", "k", True), "b.milk"),
            (CheckVerdict(hb, "faded", "k", False, "faded"), "b.milk"),
        ]
    )
    assert library.blacklist_reason(a) == ("whiteout", "white from 5 s, 100%")
    assert library.blacklist_reason(b) == ("faded", "faded")
    assert library.collection_paths("blacklisted_faded") == (b.resolve(),)

    # A faded pass lifts only a faded mark.
    library.apply_verdicts(
        [
            (CheckVerdict(ha, "faded", "k2", True), "a.milk"),
            (CheckVerdict(hb, "faded", "k2", True), "b.milk"),
        ]
    )
    assert library.blacklist_reason(a)[0] == "whiteout"
    assert not library.is_blacklisted(b)
