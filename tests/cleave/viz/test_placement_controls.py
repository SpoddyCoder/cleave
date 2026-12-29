"""Dragging and nudging a layer's box: undo, cancel, locks, and when it shows."""

from __future__ import annotations

import pytest

from cleave.placement import Handle, Placement
from cleave.viz.controls import TuningControls
from cleave.viz.navigator import layer_node_id
from cleave.viz.session import LayerAudition
from tests.support.viz import make_controls

START = Placement(0.4, 0.4, 0.3, 0.3)


@pytest.fixture
def controls() -> TuningControls:
    made = make_controls(("layer_1", "layer_2"))
    layer = made.session.layers["layer_1"]
    layer.placed, layer.placement = True, START
    made.shell_focus.selected_id = layer_node_id("layer_1")
    return made


def _box(controls: TuningControls) -> Placement:
    return controls.session.layers["layer_1"].placement


def _drag(controls: TuningControls, dx: float, dy: float, near=None) -> None:
    controls.placement.drag_by(dx, dy, frame_aspect=16 / 9, near=near)


def test_only_the_selected_placed_layer_has_a_box(controls: TuningControls) -> None:
    target = controls.placement.target()
    assert target is not None and target.key == ("placement", "layer_1")
    controls.shell_focus.selected_id = layer_node_id("layer_1") + ":effects"
    assert controls.placement.target() is not None
    controls.shell_focus.selected_id = layer_node_id("layer_2")
    assert controls.placement.target() is None
    controls.shell_focus.selected_id = "layout"
    assert controls.placement.target() is None


def test_no_box_in_curation_or_while_auditioning(controls: TuningControls) -> None:
    controls.session.audition = LayerAudition("layer_1")
    assert controls.placement.target() is None
    controls.session.audition = None
    controls.session.settings.editor_mode = "preset_curation"
    assert controls.placement.target() is None


@pytest.mark.parametrize(
    ("handle", "label"), [(None, "Move visualizer"), (Handle(1, 0), "Resize visualizer")]
)
def test_a_drag_is_one_undo_step(
    controls: TuningControls, handle: Handle | None, label: str
) -> None:
    placement, history = controls.placement, controls.edit_history
    assert placement.begin_drag(handle)
    for step in range(1, 11):
        _drag(controls, step / 100, 0.0)
    placement.end_drag()
    moved = _box(controls)
    assert moved != START
    assert history.undo_label == label
    history.undo()
    assert _box(controls) == START
    assert not history.can_undo
    history.redo()
    assert _box(controls) == moved


def test_two_drags_are_two_steps(controls: TuningControls) -> None:
    for _ in range(2):
        controls.placement.begin_drag(None)
        _drag(controls, 0.1, 0.0)
        controls.placement.end_drag()
    controls.edit_history.undo()
    assert _box(controls).x == pytest.approx(0.5)


def test_a_press_without_a_drag_records_nothing(controls: TuningControls) -> None:
    controls.placement.begin_drag(None)
    assert not controls.edit_history.pending
    controls.placement.end_drag()
    assert not controls.edit_history.can_undo


def test_cancel_puts_the_box_back_unrecorded(controls: TuningControls) -> None:
    controls.placement.begin_drag(Handle(1, 1))
    _drag(controls, 0.1, 0.1)
    controls.placement.cancel_drag()
    assert _box(controls) == START
    assert not controls.placement.dragging
    assert not controls.edit_history.pending
    assert not controls.edit_history.can_undo


def test_a_locked_layer_refuses(controls: TuningControls) -> None:
    controls.session.layers["layer_1"].locked = True
    assert not controls.placement.begin_drag(None)
    assert controls.placement.nudge(0.1, 0.0)
    assert _box(controls) == START


def test_a_lock_during_a_drag_ends_it(controls: TuningControls) -> None:
    controls.placement.begin_drag(None)
    _drag(controls, 0.1, 0.0)
    controls.session.layers["layer_1"].locked = True
    _drag(controls, 0.3, 0.0)
    assert _box(controls).x == pytest.approx(0.5)
    assert not controls.placement.dragging


def test_choosing_another_page_ends_the_drag(controls: TuningControls) -> None:
    controls.placement.begin_drag(None)
    _drag(controls, 0.1, 0.0)
    controls.shell_focus.selected_id = "layout"
    _drag(controls, 0.3, 0.0)
    assert _box(controls).x == pytest.approx(0.5)
    assert controls.edit_history.undo_label == "Move visualizer"


def test_another_edit_takes_over_from_a_drag(controls: TuningControls) -> None:
    controls.placement.begin_drag(None)
    _drag(controls, 0.1, 0.0)
    with controls.edit_history.recording("Other"):
        controls.session.timeline.bar_phase_offset = 1
    _drag(controls, 0.3, 0.0)
    assert _box(controls).x == pytest.approx(0.5)
    controls.edit_history.undo()
    controls.edit_history.undo()
    assert _box(controls) == START


def test_a_drag_during_a_take_joins_the_take(controls: TuningControls) -> None:
    history = controls.edit_history
    take = history.begin("Record")
    controls.placement.begin_drag(None)
    _drag(controls, 0.1, 0.0)
    controls.placement.end_drag()
    assert history.holds(take)
    history.commit()
    assert history.undo_label == "Record"
    history.undo()
    assert _box(controls) == START


def test_a_drag_lines_up_with_other_placed_layers(controls: TuningControls) -> None:
    other = controls.session.layers["layer_2"]
    other.placed, other.placement = True, Placement(0.8, 0.8, 0.14, 0.14)
    controls.placement.begin_drag(None)
    # Right edge heads for 0.74, near the other box's left edge at 0.73.
    _drag(controls, 0.19, 0.0, near=(0.02, 0.02))
    assert _box(controls).x == pytest.approx(0.58)
    guides = controls.placement.guides
    assert guides is not None and guides.guide_xs == pytest.approx((0.73,))
    _drag(controls, 0.19, 0.0)
    assert _box(controls).x == pytest.approx(0.59)
    other.placed = False
    _drag(controls, 0.19, 0.0, near=(0.02, 0.02))
    assert _box(controls).x == pytest.approx(0.59)


def test_a_run_of_nudges_is_one_step(controls: TuningControls) -> None:
    for _ in range(5):
        assert controls.placement.nudge(0.01, 0.0)
    assert _box(controls).x == pytest.approx(0.45)
    controls.edit_history.undo()
    assert _box(controls) == START


def test_nudge_without_a_box_is_not_taken(controls: TuningControls) -> None:
    controls.session.layers["layer_1"].placed = False
    assert not controls.placement.nudge(0.01, 0.0)
