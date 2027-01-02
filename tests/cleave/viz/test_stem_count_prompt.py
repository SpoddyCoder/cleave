"""Picking a stem the project has to be separated to get."""

from __future__ import annotations

from pathlib import Path

import pytest

from cleave.open_target import OpenTargetKind
from cleave.project import write_manifest
from cleave.stems import StemCount, stem_sources
from cleave.model_weights import demucs_model_for
from cleave.viz.commands import command_by_id, command_context
from cleave.viz.controls import TuningControls
from cleave.viz.row_kinds import RowKind
from cleave.viz.row_spec import ROW_SPECS, apply_field_choice
from cleave.viz.shell_menu_bar import command_row_view
from cleave.viz.tuning_view_state import RowDescriptor
from tests.support.viz import choose_modal_option, make_controls

_STEM_ROW = RowDescriptor(RowKind.TRACK_STEM, slot="layer_1")


@pytest.fixture
def project_controls(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    def make(count: StemCount, *, download_mb: int | None = None) -> TuningControls:
        monkeypatch.setattr("cleave.viz.commands.stem_split_installed", lambda: True)
        monkeypatch.setattr(
            "cleave.viz.stem_count_prompt.missing_split_download_mb",
            lambda _count: download_mb,
        )
        monkeypatch.setattr(
            "cleave.viz.session._active_stem_sources", stem_sources(count)
        )
        write_manifest(
            tmp_path,
            slug="song",
            mix_filename="song.wav",
            original_path=tmp_path / "song.wav",
            demucs_model=demucs_model_for(count),
        )
        controls = make_controls(("layer_1",), project_dir=tmp_path)
        controls.session.stem_sources = stem_sources(count)
        controls.session.layers["layer_1"].stem = "full_mix"
        return controls

    return make


def _pick(controls: TuningControls, label: str) -> None:
    labels = ROW_SPECS[RowKind.TRACK_STEM].choice.labels()
    assert apply_field_choice(controls, _STEM_ROW, labels.index(label))


def test_a_full_mix_project_lists_every_stem(project_controls) -> None:
    project_controls(0)
    labels = ROW_SPECS[RowKind.TRACK_STEM].choice.labels()
    assert labels[:2] == ("full-mix", "drums (separate…)")
    assert len(labels) == 7


def test_stepping_never_offers_to_separate(project_controls) -> None:
    controls = project_controls(0)
    controls.layer_mutations.step_stem("layer_1", delta=1)
    assert controls.session.layers["layer_1"].stem == "full_mix"
    assert not controls.modal_host.active


@pytest.mark.parametrize(("stem", "count"), [("vocals", 4), ("guitar", 6)])
def test_picking_a_missing_stem_separates_then_drives_the_visualizer(
    project_controls, stem: str, count: int
) -> None:
    controls = project_controls(0)
    _pick(controls, f"{stem} (separate…)")
    view = controls.modal_host.view_state()
    assert view is not None
    assert view.options == ("Separate", "Cancel")
    assert controls.session.layers["layer_1"].stem == "full_mix"

    choose_modal_option(controls, "Separate")
    if controls.modal_host.active:
        choose_modal_option(controls, "Don't save")
    target = controls.project_switch.take_accepted()
    assert target is not None
    assert target.kind is OpenTargetKind.RESEPARATE
    assert target.stem_count == count
    assert target.stem_pick == ("layer_1", stem)


@pytest.mark.parametrize(
    ("count", "stem", "model"),
    [(0, "drums", "Demucs, "), (0, "piano", "Demucs 6-stem, "), (4, "piano", "Demucs 6-stem, ")],
)
def test_the_dialog_names_the_model_it_has_to_download(
    project_controls, count: StemCount, stem: str, model: str
) -> None:
    controls = project_controls(count, download_mb=80)
    _pick(controls, f"{stem} (separate…)")
    view = controls.modal_host.view_state()
    assert view is not None
    assert view.options == ("Download and separate", "Cancel")
    assert view.labeled_lines[0].value.startswith(model)
    assert "~80 MB" in view.labeled_lines[0].value


def test_cancel_changes_nothing(project_controls) -> None:
    controls = project_controls(0)
    _pick(controls, "drums (separate…)")
    choose_modal_option(controls, "Cancel")
    assert controls.project_switch.take_accepted() is None
    assert controls.session.layers["layer_1"].stem == "full_mix"


def test_a_four_stem_project_warns_that_its_stems_are_replaced(project_controls) -> None:
    controls = project_controls(4)
    _pick(controls, "piano (separate…)")
    view = controls.modal_host.view_state()
    assert view is not None and view.body is not None
    assert "replace the 4 you have" in view.body


@pytest.mark.parametrize(
    ("count", "label"), [(0, "Separate stems…"), (4, "Re-separate stems…")]
)
def test_the_menu_item_follows_the_project(
    project_controls, count: StemCount, label: str
) -> None:
    controls = project_controls(count)
    command = command_by_id("project.separate")
    assert command_row_view(command, command_context(controls)).label == label
