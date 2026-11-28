"""Tests for Settings > Check presets (dialog, scan under a progress dialog, summary)."""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest

from cleave.choice import ChoiceKind
from cleave.config_schema.preset_checks import PresetCheckSettings
from cleave.preset_checks.scan import CheckRunResult
from cleave.preset_library import PresetLibrary
from cleave.preset_playlist import playlist_at_dir
from cleave.viz import preset_check_controls
from cleave.viz.modal import ModalHost, ModalKind
from cleave.viz.preset_check_controls import (
    SCOPE_ALL,
    SCOPE_LAYER,
    DONE_TITLE,
    PROGRESS_TITLE,
    REVIEW_LABEL,
    PresetCheckController,
    blacklist_live_failure,
    summary_text,
)

FAKE = [
    sys.executable,
    str(Path(__file__).parents[1] / "preset_checks" / "fake_worker.py"),
]


def _write(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path.resolve()


class _Harness:
    def __init__(self, library: PresetLibrary, playlist=None) -> None:
        self.modal = ModalHost()
        self.settings = PresetCheckSettings()
        self.reviews = 0
        self.holds = 0
        self.resumes = 0
        self.controller = PresetCheckController(
            library,
            self.modal,
            layer_playlist=lambda: playlist,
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
    assert "Blacklisted 1: 1 load error." in (view.body or "")
    assert view.options[0] == REVIEW_LABEL
    harness.modal.activate_option(0)
    assert harness.reviews == 1

    # Everything is checked now, so a second scan has nothing to do.
    harness.controller.prompt()
    info = harness.modal.view_state().form_info or ""
    assert "checked before" in info


def test_layer_scope_checks_only_the_layer_folder(tmp_path: Path) -> None:
    root = tmp_path / "presets"
    _write(root / "a" / "one.milk", "one")
    _write(root / "b" / "two.milk", "two")
    library = PresetLibrary.in_memory()
    library.index(root)
    harness = _Harness(library, playlist_at_dir(root / "b", catalog=library))

    harness.controller.prompt()
    assert "Total: 2 presets" in (harness.modal.view_state().form_info or "")
    harness.modal.press_form_step(0, 1)
    assert "Total: 1 presets" in (harness.modal.view_state().form_info or "")


def test_scope_is_one_segmented_row_with_recheck_under_it(tmp_path: Path) -> None:
    root = tmp_path / "presets"
    _write(root / "b" / "two.milk", "two")
    library = PresetLibrary.in_memory()
    library.index(root)
    harness = _Harness(library, playlist_at_dir(root / "b", catalog=library))

    harness.controller.prompt()
    rows = harness.modal.view_state().form_rows
    assert [(row.label, row.heading) for row in rows[:2]] == [
        ("Presets", "Scope"),
        ("Re-check presets checked before", None),
    ]
    assert rows[0].options == (SCOPE_ALL, SCOPE_LAYER)
    assert rows[0].kind is ChoiceKind.SEGMENT
    assert not rows[0].vertical and not rows[0].locked
    assert rows[2].heading == "Checks"


def test_scope_is_locked_to_all_presets_without_a_layer(tmp_path: Path) -> None:
    root = tmp_path / "presets"
    _write(root / "a.milk", "a")
    library = PresetLibrary.in_memory()
    library.index(root)
    harness = _Harness(library, None)

    harness.controller.prompt()
    row = harness.modal.view_state().form_rows[0]
    assert row.locked
    assert row.options == (SCOPE_ALL,)


def test_summary_text() -> None:
    result = CheckRunResult(checked=9812, failed={"load_error": 120}, elapsed=41 * 60)
    assert summary_text(result, 9812) == (
        "Checked 9,812 presets in 41 min. Blacklisted 120: 120 load errors."
    )
    assert summary_text(CheckRunResult(checked=5, elapsed=3), 5) == (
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
    assert len(start) == len(later) == 3
    assert [line.label for line in later] == ["Checked", "Preset", "Time left"]
