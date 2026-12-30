"""Crossing a long song from a clip's start and end rows."""

from __future__ import annotations

import pytest

from cleave.viz.key_repeat import ACCEL_AFTER_SEC, INITIAL_DELAY_SEC
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_spec import row_spec
from cleave.viz.shell_inspector_values import apply_value_drag
from cleave.viz.shell_widgets import VALUE_DRAG_THRESHOLD_PX, smoothed_drag_speed
from cleave.viz.value_nudge import ValueNudgeHold
from tests.support.text_cards import lock_text, put_text_layers, text_clip, text_layer
from tests.support.viz import make_controls

_END = RowDescriptor(RowKind.TEXT_CLIP_END, text_layer="text_layer:text_1")
_FRAME = 1 / 60


@pytest.fixture
def controls():
    made = make_controls(("layer_1",))
    made.session.timeline.placement_snap = "off"
    put_text_layers(made.session, [*made.session.text.text_layers, text_layer(text_clip(0.0, 5.0, "one"))])
    return made


def _end(controls) -> float:
    return controls.session.text.text_layers[0].clips[0].end


def _hold(controls, seconds: float) -> None:
    hold = ValueNudgeHold(controls)
    hold.press(_END, True, True)
    for _ in range(round(seconds / _FRAME)):
        hold.tick(_FRAME)


def test_a_short_hold_takes_single_steps(controls) -> None:
    _hold(controls, INITIAL_DELAY_SEC + 2 * _FRAME)
    assert _end(controls) == pytest.approx(5.1)
    _hold(controls, ACCEL_AFTER_SEC)
    assert _end(controls) < 7.0


def test_a_long_hold_crosses_the_song_as_one_undo_step(controls) -> None:
    _hold(controls, 5.0)
    assert _end(controls) == 120.0
    controls.undo()
    assert _end(controls) == 5.0


def test_a_fast_drag_covers_more_than_a_slow_one(controls) -> None:
    ten_steps = VALUE_DRAG_THRESHOLD_PX * 10
    apply_value_drag(controls, _END, ten_steps, 0.0, speed=100.0)
    assert _end(controls) == pytest.approx(6.0)
    apply_value_drag(controls, _END, ten_steps, 0.0, speed=1500.0)
    assert _end(controls) == pytest.approx(56.0, abs=1.1)


def test_travel_lands_on_the_snap_grid(controls) -> None:
    controls.session.timeline.placement_snap = "beat"
    controls.clip_editor._beat_times = tuple(index * 0.7 for index in range(170))
    apply_value_drag(controls, _END, VALUE_DRAG_THRESHOLD_PX, 0.0, speed=1500.0)
    assert _end(controls) == pytest.approx(9.8)


def test_a_texts_lock_stops_travel(controls) -> None:
    lock_text(controls.session)
    apply_value_drag(controls, _END, 100.0, 0.0, speed=1500.0)
    assert _end(controls) == 5.0


def test_drag_speed_evens_out_frames() -> None:
    speed = 0.0
    for frame in range(60):
        speed = smoothed_drag_speed(speed, 20.0 if frame % 2 else 0.0, _FRAME)
    assert 400.0 < speed < 800.0


def test_layer_clip_edges_travel_too() -> None:
    for kind in (RowKind.TIMELINE_CLIP_START, RowKind.TIMELINE_CLIP_END):
        assert row_spec(kind).step_time is not None
