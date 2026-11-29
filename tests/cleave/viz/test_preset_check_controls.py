"""Tests for Check presets (dialog and its scopes, scan under a progress dialog, summary)."""

from __future__ import annotations

import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from cleave.choice import ChoiceKind
from cleave.config_schema.preset_checks import PresetCheckSettings
from cleave.preset_checks.scan import CheckRunResult
from cleave.preset_library import CheckVerdict, PresetLibrary
from cleave.preset_list_entry import PresetListEntry
from cleave.preset_playlist import playlist_at_dir
from cleave.viz import preset_check_controls
from cleave.viz.modal import ModalHost, ModalKind
from cleave.viz.preset_check_controls import (
    DONE_TITLE,
    PROGRESS_TITLE,
    REVIEW_LABEL,
    PresetCheckController,
    blacklist_live_failure,
    summary_text,
)
from cleave.viz.preset_check_scope import (
    dialog_scopes,
    layer_folder_scope,
    layer_list_scope,
)

FAKE = [
    sys.executable,
    str(Path(__file__).parents[1] / "preset_checks" / "fake_worker.py"),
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
    def __init__(self, library: PresetLibrary, session=None) -> None:
        self.modal = ModalHost()
        self.settings = PresetCheckSettings()
        self.reviews = 0
        self.holds = 0
        self.resumes = 0
        self.controller = PresetCheckController(
            library,
            self.modal,
            scopes=lambda: dialog_scopes(
                session or _session(library, {}), library
            ),
            texture_paths=(),
            load_settings=lambda: self.settings,
            save_settings=self._save,
            hold_playback=self._hold,
            on_review=self._review,
            command=FAKE,
        )

    def _save(self, settings: PresetCheckSettings) -> None:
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
        preset_check_controls,
        "current_cache_keys",
        lambda checks: {check: "k" for check in checks},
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
    assert view.form_info is not None and "Load errors: 2 presets" in view.form_info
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
    assert "checked before" in info

    # A re-check finds the same failure, which an earlier check blacklisted.
    harness.modal.set_form_value(1, 1)
    harness.modal.activate_option(0)
    harness.run_until_idle()
    assert "Blacklisted 1 (0 new): 1 load error." in (harness.modal.view_state().body or "")


def _total(harness: _Harness) -> str:
    return harness.modal.view_state().form_info or ""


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


def test_dialog_offers_all_presets_all_layers_then_each_layer(tmp_path: Path) -> None:
    library, session, _one, _two = _two_layer_library(tmp_path)
    harness = _Harness(library, session)

    harness.controller.prompt()
    rows = harness.modal.view_state().form_rows
    assert [(row.label, row.heading) for row in rows[:2]] == [
        ("Presets", "Scope"),
        ("Re-check presets checked before", None),
    ]
    assert rows[0].options == (
        "All presets",
        "All layers: folders and preset lists",
        "Layer 1 (drums): folder and preset list",
        "Layer 2 (bass): folder and preset list",
    )
    assert rows[0].kind is ChoiceKind.COMBO
    assert not rows[0].locked
    assert rows[2].heading == "Checks"
    assert "Total: 4 presets" in _total(harness)
    harness.modal.set_form_value(0, 1)
    assert "Total: 2 presets" in _total(harness)
    harness.modal.set_form_value(0, 2)
    assert "Total: 2 presets" in _total(harness)
    harness.modal.set_form_value(0, 3)
    assert "Total: 1 presets" in _total(harness)


def test_dialog_remembers_the_confirmed_scope(tmp_path: Path) -> None:
    library, session, _one, _two = _two_layer_library(tmp_path)
    harness = _Harness(library, session)

    harness.controller.prompt()
    harness.modal.set_form_value(0, 3)
    harness.modal.activate_option(0)
    harness.run_until_idle()
    harness.modal.dismiss()

    harness.controller.prompt()
    assert harness.modal.view_state().form_rows[0].value == 3


def test_without_layers_the_dialog_offers_only_all_presets(tmp_path: Path) -> None:
    root = tmp_path / "presets"
    _write(root / "a.milk", "a")
    library = PresetLibrary.in_memory()
    library.index(root)
    harness = _Harness(library)

    harness.controller.prompt()
    assert harness.modal.view_state().form_rows[0].options == ("All presets",)


def test_a_given_scope_is_shown_locked(tmp_path: Path) -> None:
    library, session, _one, _two = _two_layer_library(tmp_path)
    harness = _Harness(library, session)

    harness.controller.prompt(layer_folder_scope(session, library, "layer_1"))
    row = harness.modal.view_state().form_rows[0]
    assert row.locked
    assert row.options == ("Layer 1 (drums) folder: a",)
    assert "Total: 1 presets" in _total(harness)


def test_list_scope_checks_the_list_and_empty_says_so(tmp_path: Path) -> None:
    library, session, _one, _two = _two_layer_library(tmp_path)
    harness = _Harness(library, session)

    harness.controller.prompt(layer_list_scope(session, "layer_1"))
    assert harness.modal.view_state().form_rows[0].options == ("Layer 1 (drums) preset list",)
    assert "Total: 1 presets" in _total(harness)
    harness.modal.dismiss()

    harness.controller.prompt(layer_list_scope(session, "layer_2"))
    assert "No presets here" in _total(harness)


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


def test_summary_text() -> None:
    result = CheckRunResult(checked=9812, failed={"load_error": 120}, elapsed=41 * 60)
    assert summary_text(result, 9812, 95) == (
        "Checked 9,812 presets in 41 min. Blacklisted 120 (95 new): 120 load errors."
    )
    assert summary_text(CheckRunResult(checked=5, elapsed=3), 5, 0) == (
        "Checked 5 presets in under a minute. No problems found."
    )


def test_live_failure_blacklists_only_with_the_setting_on(tmp_path: Path) -> None:
    root = tmp_path / "presets"
    path = _write(root / "x.milk", "x")
    library = PresetLibrary.in_memory()
    library.index(root)
    assert not blacklist_live_failure(library, PresetCheckSettings(), path, "parse error")
    assert not library.is_blacklisted(path)
    on = PresetCheckSettings(vet_load_errors=True)
    assert blacklist_live_failure(library, on, path, "parse error")
    assert library.blacklist_reason(path) == ("load_error", "parse error")
    library.set_blacklisted(path, False)
    assert not blacklist_live_failure(library, on, path, "parse error")


def test_progress_keeps_a_fixed_line_count() -> None:
    from cleave.viz.preset_check_controls import progress_lines

    start = progress_lines(0, 10, "", "about 2 min")
    later = progress_lines(3, 10, "x" * 300 + ".milk", "under a minute")
    assert len(start) == len(later) == 4
    assert [line.label for line in later] == ["Checked", "Preset", "Blacklisted", "Time left"]
    assert start[2].value == "none yet"


def test_blacklisted_line_counts_failures_by_reason() -> None:
    from cleave.preset_checks.checks import DETAIL_CRASHED, DETAIL_TIMED_OUT
    from cleave.viz.preset_check_controls import blacklisted_text, failure_reason

    def fail(detail: str) -> CheckVerdict:
        return CheckVerdict("h", "load_error", "k", False, detail)

    reasons: dict[str, int] = {}
    for detail in ("parse error", "bad shader", DETAIL_TIMED_OUT, DETAIL_CRASHED, "x"):
        key = failure_reason(fail(detail))
        reasons[key] = reasons.get(key, 0) + 1
    assert blacklisted_text(reasons) == "5: 3 load errors, 1 timed out, 1 crashed"
    assert blacklisted_text({"load_error": 1}) == "1: 1 load error"
