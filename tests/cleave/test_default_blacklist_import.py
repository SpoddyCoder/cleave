"""Tests for the shipped per-test default blacklists and importing them."""

from __future__ import annotations

from pathlib import Path

from cleave.default_blacklist import (
    DEFAULT_LISTS,
    HAND_PICKED,
    IMPORT_ONLY_CHECKS,
    default_blacklist,
    default_list_name,
    import_default_blacklists,
    load_default_lists,
    plan_default_import,
)
from cleave.preset_curation import Curation, read_backup
from cleave.preset_library import CheckVerdict, CurationEntry, PresetLibrary, preset_hash


def _write(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _entry(digest: str, check: str, name: str) -> CurationEntry:
    return CurationEntry(
        hash=digest,
        name=name,
        favourite=False,
        blacklisted=True,
        tags=(),
        blacklist_reason=check,
        blacklist_detail=f"{check} detail",
        check_exempt=False,
    )


def _lists(hashes: dict[str, str]) -> dict[str, Curation]:
    """a fails load and too dark; b fails too dark; c passes both."""
    a, b, c = hashes["a"], hashes["b"], hashes["c"]
    return {
        "load_error": Curation(
            entries=(_entry(a, "load_error", "a.milk"),),
            results=(
                CheckVerdict(a, "load_error", "k", False, "bad"),
                CheckVerdict(b, "load_error", "k", True, ""),
                CheckVerdict(c, "load_error", "k", True, ""),
            ),
        ),
        "too_dark": Curation(
            entries=(_entry(a, "too_dark", "a.milk"), _entry(b, "too_dark", "b.milk")),
            results=(
                CheckVerdict(a, "too_dark", "k", False, "dim"),
                CheckVerdict(b, "too_dark", "k", False, "dim"),
                CheckVerdict(c, "too_dark", "k", True, ""),
            ),
        ),
    }


def _library(tmp_path: Path) -> tuple[PresetLibrary, dict[str, Path]]:
    root = tmp_path / "presets"
    paths = {name: _write(root / f"{name}.milk", name) for name in "abcd"}
    library = PresetLibrary.in_memory()
    library.index(root)
    return library, paths


def test_merge_keeps_the_users_marks_exemptions_and_results(tmp_path: Path) -> None:
    library, paths = _library(tmp_path)
    hashes = {name: preset_hash(path) for name, path in paths.items()}
    library.set_blacklisted(paths["b"], True)  # by hand
    library.apply_verdicts(
        [(CheckVerdict(hashes["c"], "too_dark", "mine", True, ""), "c.milk")]
    )
    plan = plan_default_import(library, _lists(hashes), ("load_error", "too_dark"), clear=False)
    # a once (load error wins), b kept as the user's own mark.
    assert [(e.hash, e.blacklist_reason) for e in plan.entries] == [(hashes["a"], "load_error")]
    assert (hashes["c"], "too_dark") not in {(v.hash, v.check_id) for v in plan.verdicts}
    assert plan.cleared == 0

    import_default_blacklists(library, plan, safety_dir=tmp_path / "backups")
    assert library.blacklist_reason(paths["a"]) == ("load_error", "load_error detail")
    assert library.blacklist_reason(paths["b"]) == ("manual", "")
    verdicts = {(v.hash, v.check_id): v for v in library.check_verdicts()}
    assert verdicts[(hashes["c"], "too_dark")].cache_key == "mine"
    assert verdicts[(hashes["c"], "load_error")].passed


def test_merge_skips_presets_restored_from_screening(tmp_path: Path) -> None:
    library, paths = _library(tmp_path)
    hashes = {name: preset_hash(path) for name, path in paths.items()}
    library.apply_verdicts(
        [(CheckVerdict(hashes["b"], "too_dark", "mine", False, "dim"), "b.milk")]
    )
    library.set_blacklisted(paths["b"], False)  # restored: exempt from checks
    assert library.is_check_exempt(paths["b"])
    plan = plan_default_import(library, _lists(hashes), ("too_dark",), clear=False)
    assert [e.hash for e in plan.entries] == [hashes["a"]]
    assert hashes["b"] not in {v.hash for v in plan.verdicts}


def test_clear_first_takes_everything_off_then_imports(tmp_path: Path) -> None:
    library, paths = _library(tmp_path)
    hashes = {name: preset_hash(path) for name, path in paths.items()}
    library.set_blacklisted(paths["d"], True)
    library.set_favourite(paths["d"], True)
    backups = tmp_path / "backups"
    plan = plan_default_import(library, _lists(hashes), ("too_dark",), clear=True)
    assert plan.cleared == 1
    result = import_default_blacklists(library, plan, safety_dir=backups)

    assert not library.is_blacklisted(paths["d"])
    assert library.is_favourite(paths["d"])
    assert library.blacklist_reason(paths["a"])[0] == "too_dark"
    assert library.blacklist_reason(paths["b"])[0] == "too_dark"
    assert {v.check_id for v in library.check_verdicts()} == {"too_dark"}
    assert result.summary() == "2 presets blacklisted, 1 cleared first"
    assert result.safety is not None
    assert read_backup(result.safety).entries


def test_no_lists_chosen_plans_nothing(tmp_path: Path) -> None:
    library, paths = _library(tmp_path)
    hashes = {name: preset_hash(path) for name, path in paths.items()}
    assert plan_default_import(library, _lists(hashes), (), clear=False).empty


def test_hand_picked_list_adds_marks_after_the_tests(tmp_path: Path) -> None:
    library, paths = _library(tmp_path)
    hashes = {name: preset_hash(path) for name, path in paths.items()}
    lists = _lists(hashes) | {
        HAND_PICKED: Curation(
            entries=(
                _entry(hashes["b"], HAND_PICKED, "b.milk"),
                _entry(hashes["d"], HAND_PICKED, "d.milk"),
            )
        )
    }
    plan = plan_default_import(library, lists, (HAND_PICKED, "too_dark"), clear=False)
    # b keeps the test's reason, d is only picked by hand.
    assert {e.hash: e.blacklist_reason for e in plan.entries} == {
        hashes["a"]: "too_dark",
        hashes["b"]: "too_dark",
        hashes["d"]: "manual",
    }
    import_default_blacklists(library, plan, safety_dir=tmp_path / "backups")
    assert library.blacklist_reason(paths["d"])[0] == "manual"
    assert plan_default_import(library, lists, (HAND_PICKED,), clear=False).empty


def test_shipped_lists_cover_every_test_and_the_hand_picked() -> None:
    lists = load_default_lists()
    assert tuple(lists) == DEFAULT_LISTS
    picked = lists.pop(HAND_PICKED)
    assert picked.entries and not picked.results
    assert all(e.blacklisted and e.blacklist_reason == "manual" for e in picked.entries)
    for check, curation in lists.items():
        assert all(e.blacklist_reason == check for e in curation.entries)
        assert {v.check_id for v in curation.results} == {check}


def test_shipped_text_blacklist_combines_every_list_but_import_only_ones() -> None:
    """``scripts/build_default_blacklists.py`` keeps them in step."""
    hashes = {
        entry.hash
        for check, curation in load_default_lists().items()
        if check not in IMPORT_ONLY_CHECKS
        for entry in curation.entries
        if entry.blacklisted
    }
    assert IMPORT_ONLY_CHECKS == ("missing_texture",)
    assert default_blacklist() == hashes


def test_list_names() -> None:
    assert default_list_name("missing_texture") == "default-missing-textures.json"
    assert default_list_name(HAND_PICKED) == "default-picked-by-hand.json"
    assert default_list_name("too_dark") == "default-too-dark.json"
