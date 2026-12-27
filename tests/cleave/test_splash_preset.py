"""Random splash preset: favourites first, both blacklists skipped."""

from __future__ import annotations

import random
from pathlib import Path

from cleave.default_blacklist import default_blacklist
from cleave.preset_library import PresetLibrary, preset_hash
from cleave.splash_preset import SplashPick, pick_splash_preset


def _write(root: Path, name: str, body: str) -> Path:
    path = root / "pack" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return path


def _indexed(tmp_path: Path, root: Path) -> tuple[PresetLibrary, Path]:
    db = tmp_path / "cleave.db"
    library = PresetLibrary.open(db)
    assert library.index(root)
    return library, db


def _picks(root: Path, db: Path | None, blacklist: frozenset[str]) -> set[Path]:
    return {
        pick_splash_preset(
            root,
            db or root.parent / "missing.db",
            blacklist=blacklist,
            rng=random.Random(seed),
        )
        for seed in range(40)
    }


def test_no_preset_folder_gives_none(tmp_path: Path) -> None:
    assert pick_splash_preset(tmp_path / "nope", tmp_path / "x.db", blacklist=frozenset()) is None


def test_skips_the_default_blacklist_without_a_library(tmp_path: Path) -> None:
    root = tmp_path / "presets"
    good = _write(root, "good.milk", "good")
    bad = _write(root, "bad.milk", "bad")
    assert _picks(root, None, frozenset({preset_hash(bad)})) == {good}


def test_favourites_win_and_both_blacklists_apply(tmp_path: Path) -> None:
    root = tmp_path / "presets"
    plain = _write(root, "plain.milk", "plain")
    fav = _write(root, "fav.milk", "fav")
    fav_bad = _write(root, "fav-bad.milk", "fav-bad")
    library, db = _indexed(tmp_path, root)
    library.set_favourite(fav, True)
    library.set_favourite(fav_bad, True)
    library.set_blacklisted(fav_bad, True)
    library.close()

    assert _picks(root, db, frozenset()) == {fav}
    assert _picks(root, db, frozenset({preset_hash(fav)})) == {plain}


def test_utility_presets_never_play(tmp_path: Path) -> None:
    root = tmp_path / "presets"
    plain = _write(root, "plain.milk", "plain")
    scope = _write(root, "scope.milk", "scope")
    library, db = _indexed(tmp_path, root)
    library.set_tagged(scope, library.add_tag("Utility"), True)
    assert _picks(root, db, frozenset()) == {plain}

    fav = _write(root, "fav.milk", "fav")
    # The new file makes the index stale, so this takes the unindexed path.
    assert _picks(root, db, frozenset()) == {plain, fav}
    assert library.index(root)
    library.set_favourite(fav, True)
    library.close()
    assert _picks(root, db, frozenset()) == {fav}
    assert _picks(root, db, frozenset({preset_hash(plain), preset_hash(fav)})) == {None}


def test_check_exempt_overrides_the_default_blacklist(tmp_path: Path) -> None:
    root = tmp_path / "presets"
    only = _write(root, "only.milk", "only")
    library, db = _indexed(tmp_path, root)
    library.set_blacklisted(only, True, reason="shader_error")
    library.set_blacklisted(only, False)
    library.close()
    assert _picks(root, db, frozenset({preset_hash(only)})) == {only}


def test_everything_blacklisted_gives_none(tmp_path: Path) -> None:
    root = tmp_path / "presets"
    only = _write(root, "only.milk", "only")
    assert _picks(root, None, frozenset({preset_hash(only)})) == {None}


def test_default_blacklist_reads_hashes_and_skips_comments(tmp_path: Path) -> None:
    source = tmp_path / "list.txt"
    source.write_text("# note\nabc\n\n def \n", encoding="utf-8")
    assert default_blacklist(source) == frozenset({"abc", "def"})
    assert default_blacklist(tmp_path / "missing.txt") == frozenset()


def test_shipped_blacklist_is_hashes() -> None:
    hashes = default_blacklist()
    assert hashes
    assert all(len(h) == 32 and int(h, 16) >= 0 for h in hashes)


def test_splash_pick_runs_on_a_worker() -> None:
    pick = SplashPick(lambda: Path("/p.milk"))
    pick._done.wait(5)
    assert pick.ready
    assert pick.preset == Path("/p.milk")
