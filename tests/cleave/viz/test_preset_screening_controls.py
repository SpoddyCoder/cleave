"""Tests for Screen presets (dialog and its scopes, scan under a progress dialog, summary)."""

from __future__ import annotations

import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from cleave.choice import ChoiceKind
from cleave.config_schema.preset_screening import ScreeningSettings
from cleave.preset_screening.checks import CHECK_LABEL
from cleave.preset_screening.scan import CheckRunResult
from cleave.preset_library import CheckVerdict, PresetLibrary, preset_hash
from cleave.preset_list_entry import PresetListEntry
from cleave.preset_playlist import playlist_at_dir
from cleave.viz import preset_screening_controls
from cleave.viz.modal import ModalHost, ModalKind
from cleave.viz.preset_screening_controls import (
    DONE_TITLE,
    PROGRESS_TITLE,
    REVIEW_LABEL,
    PresetScreeningController,
    summary_text,
)
from cleave.viz.preset_screening_scope import (
    collection_scope,
    dialog_scope_groups,
    folder_scope,
    layer_folder_scope,
    layer_list_scope,
)

FAKE = [
    sys.executable,
    str(Path(__file__).parents[1] / "preset_screening" / "fake_worker.py"),
]


def _write(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path.resolve()


def _session(library: PresetLibrary, layers: dict[str, tuple[Path, list[Path]]]):
    """A session stand-in: each slot browses a folder and holds a preset list."""
    return SimpleNamespace(
        layer_z_order=list(layers),
        layers={
            slot: SimpleNamespace(
                stem=stem,
                playlist=playlist_at_dir(folder, catalog=library),
                preset_list=[PresetListEntry(str(path)) for path in presets],
            )
            for (slot, (folder, presets)), stem in zip(
                layers.items(), ("drums", "bass", "vocals", "other")
            )
        },
    )


class _Harness:
    def __init__(self, library: PresetLibrary, session=None, root: Path = Path("/")) -> None:
        self.modal = ModalHost()
        self.settings = ScreeningSettings()
        self.reviews = 0
        self.holds = 0
        self.resumes = 0
        self.controller = PresetScreeningController(
            library,
            self.modal,
            scopes=lambda: dialog_scope_groups(
                session or _session(library, {}), library, root
            ),
            texture_paths=(),
            load_settings=lambda: self.settings,
            save_settings=self._save,
            hold_playback=self._hold,
            on_review=self._review,
            command=FAKE,
        )

    def _save(self, settings: ScreeningSettings) -> None:
        self.settings = settings

    def _review(self) -> None:
        self.reviews += 1

    def _hold(self):
        self.holds += 1

        def resume() -> None:
            self.resumes += 1

        return resume

    def run_until_idle(self, timeout: float = 10.0) -> None:
        deadline = time.monotonic() + timeout
        while self.controller.busy:
            assert time.monotonic() < deadline, "check did not finish"
            self.controller.tick()
            time.sleep(0.005)


@pytest.fixture(autouse=True)
def _fixed_keys(monkeypatch) -> None:
    monkeypatch.setattr(
        preset_screening_controls,
        "current_cache_keys",
        lambda checks, _settings, _textures=(): {check: "k" for check in checks},
    )


def test_scan_blacklists_failures_and_offers_review(tmp_path: Path) -> None:
    root = tmp_path / "presets"
    good = _write(root / "a" / "good.milk", "good")
    bad = _write(root / "a" / "bad.milk", "bad")
    library = PresetLibrary.in_memory()
    library.index(root)
    harness = _Harness(library)

    harness.controller.prompt()
    view = harness.modal.view_state()
    assert view is not None and view.kind == ModalKind.FORM
    assert view.form_info is None
    assert view.form_table is not None
    assert view.form_table.row("To screen") == ("2 presets",)
    assert view.form_table.row("Load errors") == ("under a minute",)
    harness.modal.activate_option(0)
    view = harness.modal.view_state()
    assert view is not None and view.message == PROGRESS_TITLE
    assert harness.holds == 1
    harness.run_until_idle()

    assert harness.resumes == 1
    assert library.blacklist_reason(bad) == ("load_error", "parse error")
    assert not library.is_blacklisted(good)
    view = harness.modal.view_state()
    assert view is not None and view.message == DONE_TITLE
    assert "Blacklisted 1 (1 new): 1 load error." in (view.body or "")
    assert view.options[0] == REVIEW_LABEL
    harness.modal.activate_option(0)
    assert harness.reviews == 1

    # Everything is checked now, so a second scan has nothing to do.
    harness.controller.prompt()
    info = harness.modal.view_state().form_info or ""
    assert "screened before" in info

    # A re-check finds the same failure, which an earlier check blacklisted.
    harness.modal.set_form_value(1, 1)
    harness.modal.activate_option(0)
    harness.run_until_idle()
    assert "Blacklisted 1 (0 new): 1 load error." in (harness.modal.view_state().body or "")


def _to_screen(harness: _Harness) -> str:
    """How many presets the dialog says it will screen, or its info line
    when there is nothing to screen."""
    view = harness.modal.view_state()
    if view.form_table is not None:
        (count,) = view.form_table.row("To screen") or ("",)
        return count
    return view.form_info or ""


def _two_layer_library(tmp_path: Path):
    root = tmp_path / "presets"
    one = _write(root / "a" / "one.milk", "one")
    two = _write(root / "b" / "two.milk", "two")
    _write(root / "c" / "three.milk", "three")
    _write(root / "c" / "four.milk", "four")
    library = PresetLibrary.in_memory()
    library.index(root)
    # Layer 1 browses a/ and lists two.milk; layer 2 browses b/ with an empty list.
    session = _session(library, {"layer_1": (root / "a", [two]), "layer_2": (root / "b", [])})
    return library, session, one, two


def _harness(tmp_path: Path):
    library, session, one, two = _two_layer_library(tmp_path)
    return _Harness(library, session, tmp_path / "presets"), library, session


def test_dialog_offers_scope_kinds_then_a_choice_within_one(tmp_path: Path) -> None:
    harness, _library, _session_ = _harness(tmp_path)

    harness.controller.prompt()
    rows = harness.modal.view_state().form_rows
    assert [(row.label, row.heading) for row in rows[:2]] == [
        ("Presets", "Scope"),
        ("Re-screen presets screened before", None),
    ]
    assert rows[0].options == ("All presets", "Layers", "Pack", "Favourites", "Role")
    assert rows[0].kind is ChoiceKind.COMBO
    assert not rows[0].locked
    assert rows[2].heading == "Error screening"
    tests = [(row.label, row.heading) for row in rows[2:]]
    assert tests == [
        ("Load errors", "Error screening"),
        ("Shader errors", None),
        ("Missing textures", None),
        ("Compile errors", None),
        ("Too dark", "Visual screening"),
        ("Whiteout", None),
        ("Faded", None),
    ]
    assert _to_screen(harness) == "4 presets"

    harness.modal.set_form_value(0, 1)
    rows = harness.modal.view_state().form_rows
    assert rows[1].label == "Layer"
    assert rows[1].options == ("All layers", "Layer 1 (drums)", "Layer 2 (bass)")
    assert rows[2].label == "Re-screen presets screened before"
    assert _to_screen(harness) == "2 presets"
    harness.modal.set_form_value(1, 1)
    assert _to_screen(harness) == "2 presets"
    harness.modal.set_form_value(1, 2)
    assert _to_screen(harness) == "1 preset"


def test_pack_scope_screens_one_top_level_folder(tmp_path: Path) -> None:
    harness, _library, _session_ = _harness(tmp_path)

    harness.controller.prompt()
    harness.modal.set_form_value(0, 2)
    row = harness.modal.view_state().form_rows[1]
    assert (row.label, row.options) == ("Pack", ("a", "b", "c"))
    harness.modal.set_form_value(1, 2)
    assert _to_screen(harness) == "2 presets"


def test_favourites_and_role_scopes_list_empty_choices(tmp_path: Path) -> None:
    harness, library, _session_ = _harness(tmp_path)
    one = (tmp_path / "presets" / "a" / "one.milk").resolve()
    library.set_favourite(one, True)

    harness.controller.prompt()
    harness.modal.set_form_value(0, 3)
    row = harness.modal.view_state().form_rows[1]
    assert (row.label, row.options[0]) == ("Favourites", "All favourites")
    assert _to_screen(harness) == "1 preset"

    harness.modal.set_form_value(0, 4)
    row = harness.modal.view_state().form_rows[1]
    assert (row.label, row.options) == ("Role", ("bed", "pulse", "lead", "accent"))
    assert _to_screen(harness) == "No presets here"


def test_dialog_remembers_both_scope_fields(tmp_path: Path) -> None:
    harness, _library, _session_ = _harness(tmp_path)

    harness.controller.prompt()
    harness.modal.set_form_value(0, 2)
    harness.modal.set_form_value(1, 1)
    harness.modal.activate_option(0)
    harness.run_until_idle()
    harness.modal.dismiss()

    harness.controller.prompt()
    rows = harness.modal.view_state().form_rows
    assert (rows[0].value, rows[1].value) == (2, 1)
    assert "screened before" in _to_screen(harness)


def test_without_layers_the_dialog_leaves_out_layers(tmp_path: Path) -> None:
    root = tmp_path / "presets"
    _write(root / "a.milk", "a")
    library = PresetLibrary.in_memory()
    library.index(root)
    harness = _Harness(library, root=root)

    harness.controller.prompt()
    assert harness.modal.view_state().form_rows[0].options == (
        "All presets",
        "Favourites",
        "Role",
    )


def test_a_given_scope_is_shown_locked(tmp_path: Path) -> None:
    library, session, _one, _two = _two_layer_library(tmp_path)
    harness = _Harness(library, session)

    harness.controller.prompt(layer_folder_scope(session, library, "layer_1"))
    row = harness.modal.view_state().form_rows[0]
    assert row.locked
    assert row.options == ("Layer 1 (drums) folder: a",)
    assert _to_screen(harness) == "1 preset"


def test_list_scope_checks_the_list_and_empty_says_so(tmp_path: Path) -> None:
    library, session, _one, _two = _two_layer_library(tmp_path)
    harness = _Harness(library, session)

    harness.controller.prompt(layer_list_scope(session, "layer_1"))
    assert harness.modal.view_state().form_rows[0].options == ("Layer 1 (drums) preset list",)
    assert _to_screen(harness) == "1 preset"
    harness.modal.dismiss()

    harness.controller.prompt(layer_list_scope(session, "layer_2"))
    assert _to_screen(harness) == "No presets here"


def test_a_given_scope_leaves_the_remembered_choice_alone(tmp_path: Path) -> None:
    library, session, _one, _two = _two_layer_library(tmp_path)
    harness = _Harness(library, session)

    harness.controller.prompt()
    harness.modal.set_form_value(0, 2)
    harness.modal.activate_option(0)
    harness.run_until_idle()
    harness.modal.dismiss()

    harness.controller.prompt(layer_list_scope(session, "layer_1"))
    harness.modal.activate_option(0)
    harness.modal.dismiss()

    harness.controller.prompt()
    assert harness.modal.view_state().form_rows[0].value == 2


def test_folder_and_collection_scopes_open_locked(tmp_path: Path) -> None:
    library, session, one, _two = _two_layer_library(tmp_path)
    library.set_favourite(one, True)
    harness = _Harness(library, session)

    harness.controller.prompt(folder_scope(library, tmp_path / "presets" / "c", "c"))
    row = harness.modal.view_state().form_rows[0]
    assert row.locked and row.options == ("c",)
    assert harness.modal.view_state().form_rows[1].label == "Re-screen presets screened before"
    assert _to_screen(harness) == "2 presets"
    harness.modal.dismiss()

    harness.controller.prompt(collection_scope(library, "all_favourites"))
    assert _to_screen(harness) == "1 preset"


def test_summary_text() -> None:
    result = CheckRunResult(checked=9812, failed={"load_error": 120}, elapsed=41 * 60)
    assert summary_text(result, 9812, 95) == (
        "Screened 9,812 presets in 41 min. Blacklisted 120 (95 new): 120 load errors."
    )
    assert summary_text(CheckRunResult(checked=5, elapsed=3), 5, 0) == (
        "Screened 5 presets in under a minute. No problems found."
    )


def test_progress_keeps_a_fixed_line_count() -> None:
    from cleave.viz.preset_screening_controls import progress_lines

    start = progress_lines(0, 10, "", "about 2 min")
    later = progress_lines(3, 10, "x" * 300 + ".milk", "under a minute")
    assert len(start) == len(later) == 4
    assert [line.label for line in later] == ["Screened", "Preset", "Blacklisted", "Time left"]
    assert start[2].value == "none yet"


def test_blacklisted_line_counts_failures_by_reason() -> None:
    from cleave.preset_screening.checks import DETAIL_CRASHED, DETAIL_TIMED_OUT
    from cleave.viz.preset_screening_controls import blacklisted_text, failure_reason

    def fail(detail: str) -> CheckVerdict:
        return CheckVerdict("h", "load_error", "k", False, detail)

    reasons: dict[str, int] = {}
    for detail in ("parse error", "bad shader", DETAIL_TIMED_OUT, DETAIL_CRASHED, "x"):
        key = failure_reason(fail(detail))
        reasons[key] = reasons.get(key, 0) + 1
    assert blacklisted_text(reasons) == "5: 3 load errors, 1 timed out, 1 crashed"
    assert blacklisted_text({"load_error": 1}) == "1: 1 load error"


def test_a_test_with_fewer_presets_left_says_how_many(tmp_path: Path) -> None:
    root = tmp_path / "presets"
    a = _write(root / "a.milk", "a")
    _write(root / "b.milk", "b")
    library = PresetLibrary.in_memory()
    library.index(root)
    library.apply_verdicts([(CheckVerdict(preset_hash(a), "load_error", "k", True), "a.milk")])
    harness = _Harness(library)
    harness.controller.prompt()
    table = harness.modal.view_state().form_table
    assert table is not None
    assert table.row("To screen") == ("2 presets",)
    assert table.row("Load errors") == ("under a minute for 1 preset",)
    assert table.row("Total") is not None
    assert table.emphasis == ("To screen", "Total")


def test_dialog_starts_on_the_recommended_tests(tmp_path: Path) -> None:
    harness, _library, _session_ = _harness(tmp_path)

    harness.controller.prompt()
    rows = harness.modal.view_state().form_rows
    ticked = {row.label: row.value for row in rows if row.label in CHECK_LABEL.values()}
    assert ticked == {
        "Load errors": 1,
        "Shader errors": 1,
        "Missing textures": 1,
        "Compile errors": 0,
        "Too dark": 1,
        "Whiteout": 1,
        "Faded": 1,
    }
