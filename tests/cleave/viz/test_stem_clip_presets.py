"""Presets on the clips of a layer that follows its stem: dealt from its list,
in order, and never stored."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from cleave.timeline import lane_clips, whole_song_lane
from cleave.viz.clip_presets import (
    CONTINUES_GLYPH,
    TIMELINE_LOCK_REASON,
    clip_preset_list,
    spare_preset_count,
)
from cleave.viz.layer import StemLayer
from cleave.viz.layer_problems import layer_notices, layer_problems
from cleave.viz.layer_visibility import timeline_level_multiplier
from cleave.viz.preset_list_populate import (
    on_segment_populate_count,
    plan_from_directory,
)
from cleave.viz.preset_schedule import row_labels, row_presets
from cleave.viz.preset_switching import advance_preset_switching, clip_switch_at
from cleave.viz.row_lanes import give_own_clips, row_lane
from tests.support.preset_list import entries
from tests.support.stem_signals import BAR_SEC, bar_signals
from tests.support.viz import make_controls

A, B, C, D = entries("/p/a.milk", "/p/b.milk", "/p/c.milk", "/p/d.milk")
SLOT = "layer_3"
BARS = [1.0, 1.0, 0.0, 1.0, 0.0, 1.0, 1.0, 0.0]
DURATION = len(BARS) * BAR_SEC
# Where the vocals come in: bars 0, 3, and 5.
STARTS = [0.0, 3 * BAR_SEC, 5 * BAR_SEC]


def _controls(*presets, trigger: str = "timeline"):
    """Layers that follow their stems; the vocals have three clips."""
    controls = make_controls(
        ("layer_1", "layer_2", SLOT), duration_sec=DURATION, follow_stem=True
    )
    session = controls.session
    on = [1.0] * len(BARS)
    session.signals = bar_signals({"drums": on, "bass": on, "vocals": BARS})
    session.timeline.stem_hold_bars = 1
    layer = session.layers[SLOT]
    layer.preset_switching = "off" if trigger == "off" else "on"
    layer.preset_switching_trigger = trigger
    layer.preset_list = list(presets)
    return controls


def _clips(session):
    return lane_clips(row_lane(session, SLOT), duration_sec=DURATION)


def _held(session):
    return [clip.preset for clip in _clips(session)]


def _labels(session):
    return row_labels(_clips(session), row_presets(session, SLOT))


@pytest.mark.parametrize(
    ("listing", "held"),
    [
        ([A, B, C], [A, B, C]),
        ([A, B, C, D], [A, B, C]),
        ([A, B], [A, B, None]),
        ([A, A, B], [A, A, B]),
        ([], [None, None, None]),
    ],
)
def test_the_list_is_dealt_in_order_and_not_stored(listing, held) -> None:
    session = _controls(*listing).session
    assert [clip.start for clip in _clips(session)] == STARTS
    assert _held(session) == held
    assert session.timeline.lanes == {}
    assert session.layers[SLOT].preset_list == listing


@pytest.mark.parametrize("trigger", ["off", "timer", "projectm"])
def test_only_a_timeline_clip_layer_has_presets_on_its_clips(trigger) -> None:
    session = _controls(A, B, C, trigger=trigger).session
    assert _held(session) == [None, None, None]


def test_dealing_presets_changes_no_level() -> None:
    session = _controls(A, B).session
    times = [step / 20.0 for step in range(int(DURATION * 20))]
    dealt = [timeline_level_multiplier(session, SLOT, t) for t in times]
    session.layers[SLOT].preset_switching_trigger = "timer"
    assert [timeline_level_multiplier(session, SLOT, t) for t in times] == dealt


def test_the_strip_names_the_presets_that_play() -> None:
    session = _controls(A, B).session
    layer = StemLayer(
        slot=SLOT, pm=MagicMock(), fbo=MagicMock(), playlist=MagicMock()
    )
    layer.preset_rotation = MagicMock()
    named = None
    for label in _labels(session):
        named = named if label.text == CONTINUES_GLYPH else label.text
        advance_preset_switching(session, {SLOT: layer}, label.start + 0.5)
        assert layer.auto_preset_path.stem == named
    assert named == "b"
    assert [call.args[0] for call in layer.pm.load_preset.call_args_list] == [
        A.file,
        B.file,
    ]


def test_a_short_list_holds_its_last_preset_without_a_notice() -> None:
    session = _controls(A, B).session
    for t in (STARTS[2] + 0.5, STARTS[1] + 0.5, STARTS[2] + 0.5):
        assert clip_switch_at(session, SLOT, t) == (1, B.file)
    last = _labels(session)[-1]
    assert (last.text, last.empty) == (CONTINUES_GLYPH, False)
    assert layer_problems(session, SLOT) == ()
    assert layer_notices(session, SLOT) == ()


def test_an_empty_list_is_a_problem() -> None:
    session = _controls().session
    assert [problem.message for problem in layer_problems(session, SLOT)] == [
        "Preset switching is on, but the preset list is empty"
    ]
    assert all(label.empty for label in _labels(session))


def test_presets_past_the_last_clip_are_spares() -> None:
    session = _controls(A, B, C, D).session
    assert spare_preset_count(session, SLOT, DURATION) == 1
    (notice,) = layer_notices(session, SLOT)
    assert notice.message == "1 preset in the list has no clip"


def test_a_stem_setting_moves_the_clips_and_keeps_the_order() -> None:
    session = _controls(A, B, C).session
    session.timeline.stem_hold_bars = 2
    assert [clip.start for clip in _clips(session)] != STARTS
    fewer = _held(session)
    assert fewer == [A, B, C][: len(fewer)]
    session.timeline.stem_hold_bars = 1
    assert _held(session) == [A, B, C]


def test_turning_the_layer_off_keeps_the_order() -> None:
    session = _controls(A, B, C).session
    session.layers[SLOT].enabled = False
    assert _held(session) == [A, B, C]


def test_no_analysis_puts_the_first_preset_on_the_whole_song() -> None:
    session = _controls(A, B).session
    session.signals = None
    assert [(clip.start, clip.end, clip.preset) for clip in _clips(session)] == [
        (0.0, DURATION, A)
    ]


def test_list_edits_flow_along_the_clips_and_undo() -> None:
    controls = _controls(A, B, C)
    session = controls.session
    controls.preset_list.remove(SLOT, 0)
    assert _held(session) == [B, C, None]
    controls.edit_history.undo()
    assert _held(session) == [A, B, C]
    controls.preset_list.move_item(SLOT, 0, 1)
    assert _held(session) == [B, A, C]
    assert session.timeline.lanes == {}


def test_a_list_edited_in_place_is_dealt_again() -> None:
    session = _controls(A, B).session
    assert _held(session) == [A, B, None]
    session.layers[SLOT].preset_list.append(C)
    assert _held(session) == [A, B, C]


def test_populate_picks_one_preset_for_each_stem_clip() -> None:
    session = _controls().session
    assert on_segment_populate_count(session, SLOT) == 3
    pool = (A.file, B.file)
    picks = plan_from_directory(session, SLOT, order="sequential", pool=pool)
    assert [pick.source for pick in picks] == [A.file, B.file, A.file]


def test_choosing_timeline_clip_does_not_ask_and_stores_nothing() -> None:
    controls = _controls(A, B, C, trigger="timer")
    session = controls.session
    controls.convert_to_each_clip(SLOT)
    assert not controls.modal_active
    assert _held(session) == [A, B, C]
    assert session.layers[SLOT].preset_list == [A, B, C]
    assert session.timeline.lanes == {}
    controls.edit_history.undo()
    assert session.layers[SLOT].preset_switching_trigger == "timer"


def test_a_locked_timeline_refuses_only_list_edits_that_change_its_clips() -> None:
    controls = _controls(A, B, C, D, trigger="timer")
    session = controls.session
    session.timeline.locked = True
    controls.convert_to_each_clip(SLOT)
    assert session.layers[SLOT].preset_switching_trigger == "timeline"
    controls.preset_list.remove(SLOT, 0)
    assert _held(session) == [A, B, C]
    assert controls.notification_active().message == TIMELINE_LOCK_REASON
    controls.preset_list.remove(SLOT, 3)
    assert session.layers[SLOT].preset_list == [A, B, C]


@pytest.mark.parametrize("lock", ["layer", "timeline"])
def test_locks_do_not_hold_clips_that_move_with_something_else(lock) -> None:
    controls = _controls(A, B, C)
    session = controls.session
    if lock == "layer":
        session.layers[SLOT].locked = True
    else:
        session.timeline.locked = True
    before = _held(session)
    with controls.edit_history.recording("Move the bars") as edit:
        session.timeline.bar_phase_offset = 1
        session.timeline.stem_hold_bars = 2
    assert edit.refused is None
    assert session.timeline.bar_phase_offset == 1
    assert _held(session) != before


def test_taking_the_row_over_keeps_its_presets_and_list() -> None:
    controls = _controls(A, B)
    session = controls.session
    times = [step / 4.0 for step in range(int(DURATION * 4))]
    played = [clip_switch_at(session, SLOT, t) for t in times]
    with controls.edit_history.recording("Take over"):
        give_own_clips(session, SLOT, row_lane(session, SLOT))
    assert session.layers[SLOT].preset_list == [A, B]
    assert clip_preset_list(session, SLOT, DURATION) == [A, B]
    assert [clip_switch_at(session, SLOT, t) for t in times] == played
    assert [p.message for p in layer_problems(session, SLOT)] == [
        "1 clip has no preset"
    ]
    controls.edit_history.undo()
    assert session.timeline.lanes == {}
    assert _held(session) == [A, B, None]


def test_replacing_the_rows_clips_puts_the_presets_they_held_behind_the_spares() -> None:
    controls = _controls(A, B, C, D)
    session = controls.session
    with controls.edit_history.recording("Reset timeline"):
        give_own_clips(session, SLOT, whole_song_lane())
    assert session.layers[SLOT].preset_list == [D, A, B, C]
    assert _held(session) == [D]
