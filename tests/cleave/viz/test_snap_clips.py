"""Snap clips: which layers it moves, where to, and what its dialog says."""

from __future__ import annotations

import pygame
import pytest

from cleave.song_markers import SongMarker
from cleave.timeline import SlotCue, TimelineLane
from cleave.viz.commands import command_by_id
from cleave.viz.strip_rows import strip_row_keys
from cleave.viz.text_items import text_layer_key
from cleave.viz.timeline_clip_edits import strip_clips
from tests.support.following_strip import SLOT, SLOTS, FollowingStrip
from tests.support.text_cards import text_clip, text_layer
from tests.support.viz import choose_modal_option, keydown, make_controls

_BEATS = tuple(float(i) for i in range(121))
_BARS = _BEATS[::4]
_LAYER, _OTHER = "layer_1", "layer_2"
_TEXT = text_layer_key("text_1")


def _lane(*spans: tuple[float, float]) -> TimelineLane:
    cues = [cue for s, e in spans for cue in (SlotCue(s, 1.0), SlotCue(e, 0.0))]
    return TimelineLane(baseline=0.0, cues=cues)


def _controls(lanes=None, words=(), *, markers=(), **kwargs):
    """Two visualizers and one text layer with clips at the spans *words*."""
    clips = [text_clip(s, e, f"word {i}") for i, (s, e) in enumerate(words)]
    controls = make_controls(
        beat_times=_BEATS,
        bar_times=_BARS,
        text_layers=[text_layer(*clips)],
        **kwargs,
    )
    timeline = controls.session.timeline
    timeline.lanes = {_LAYER: _lane(), _OTHER: _lane()}
    for slot, spans in (lanes or {}).items():
        timeline.lanes[slot] = _lane(*spans)
    controls.session.song_markers.markers = [SongMarker(t) for t in markers]
    return controls


def _spans(controls, key):
    clips = strip_clips(controls.session, key, controls.duration_sec)
    return [(clip.start, clip.end) for clip in clips]


def _rows(controls):
    view = controls.modal_host.view_state()
    assert view is not None
    return view.form_rows


def _ticks(controls) -> list[int | None]:
    return [
        None if row.locked else row.value
        for row in _rows(controls)
        if row.checkbox or row.locked
    ]


def _open(controls, target=None, ticks=None, per_marker=None):
    controls.prompt_snap_clips()
    if ticks is not None:
        for index, tick in enumerate(ticks):
            controls.modal_host.set_form_value(index, tick)
    for label, option in (("snap to", target), ("per marker", per_marker)):
        if option is not None:
            index = [row.label for row in _rows(controls)].index(label)
            options = _rows(controls)[index].options
            controls.modal_host.set_form_value(index, options.index(option))
    view = controls.modal_host.view_state()
    return view.form_info.split("\n")


def _confirm(controls) -> str | None:
    choose_modal_option(controls, "Snap clips")
    return controls.notification_active().message


def test_layers_in_strip_order_with_only_own_visualizers_ticked() -> None:
    controls = _controls({_LAYER: [(1.2, 9.0)]}, [(3.2, 5.0)])
    controls.session.layers[_OTHER].follow_stem = True
    _open(controls)
    labels = [row.label for row in _rows(controls)]
    assert labels[1:] == ["VIZ 1: Drums", "VIZ 2: Bass", "snap to"]
    assert _ticks(controls) == [0, 1, 0]


def test_opens_as_last_confirmed_but_never_ticks_a_row_that_follows() -> None:
    controls = _controls({_LAYER: [(1.2, 9.0)], _OTHER: [(1.2, 9.0)]}, [(3.2, 5.0)])
    _open(controls, "beats", [1, 0, 1])
    _confirm(controls)
    _open(controls)
    assert _ticks(controls) == [1, 0, 1]
    assert _rows(controls)[3].value == 0
    # A cancelled draft is not remembered.
    controls.modal_host.set_form_value(1, 1)
    choose_modal_option(controls, "Cancel")
    controls.session.layers[_OTHER].follow_stem = True
    _open(controls)
    assert _ticks(controls) == [1, 0, 0]


def test_a_row_left_unticked_while_it_followed_starts_ticked_once_it_is_the_users() -> None:
    controls = _controls({_LAYER: [(1.2, 9.0)]})
    controls.session.layers[_OTHER].follow_stem = True
    _open(controls, "beats")
    _confirm(controls)
    controls.session.layers[_OTHER].follow_stem = False
    controls.session.timeline.lanes[_OTHER] = _lane((1.2, 9.0))
    _open(controls)
    assert _ticks(controls) == [0, 1, 1]


def test_a_project_with_only_text_clips() -> None:
    controls = _controls(words=[(3.2, 5.9)])
    for slot in (_LAYER, _OTHER):
        controls.session.layers[slot].locked = True
    assert _open(controls) == ["Tick at least one layer"]
    assert _confirm(controls) == "Tick at least one layer"
    assert not controls.edit_history.can_undo
    assert _open(controls, "beats", [1]) == ["Moves 2 of 2 clip edges"]
    assert _confirm(controls) == "Snapped 2 clip edges to beats"
    assert _spans(controls, _TEXT) == [(3.0, 6.0)]


@pytest.mark.parametrize(
    ("target", "expected"),
    [("beats", (7.0, 18.0)), ("bars", (8.0, 16.0)), ("song markers", (6.5, 17.5))],
)
def test_each_target_moves_text_as_it_moves_a_visualizer(target, expected) -> None:
    spans = [(7.2, 17.7)]
    controls = _controls({_LAYER: spans}, spans, markers=(0.0, 6.5, 17.5))
    _open(controls, target, [1, 1, 0])
    assert _confirm(controls) == f"Snapped 4 clip edges to {target}"
    assert _spans(controls, _TEXT) == _spans(controls, _LAYER) == [expected]


def test_closest_of_all_chooses_across_a_visualizer_and_text() -> None:
    controls = _controls({_LAYER: [(7.0, 40.0)]}, [(6.0, 41.0)], markers=(6.4, 40.9))
    _open(controls, "song markers", [1, 1, 0], "closest of all")
    assert _confirm(controls) == "Snapped 2 clip edges to song markers"
    assert _spans(controls, _TEXT) == [(6.4, 40.9)]
    assert _spans(controls, _LAYER) == [(7.0, 40.0)]


def test_dense_lyrics_on_bars_keep_every_clip_and_word() -> None:
    words = [(8.0 + (7 * i + 1) / 10, 8.0 + (7 * i + 8) / 10) for i in range(40)]
    controls = _controls(words=words)
    lines = _open(controls, "bars", [1])
    message = _confirm(controls)
    clips = strip_clips(controls.session, _TEXT, controls.duration_sec)
    assert [clip.body for clip in clips] == [f"word {i}" for i in range(40)]
    assert all(clip.end > clip.start for clip in clips)
    was = {t for span in words for t in span}
    now = {t for span in _spans(controls, _TEXT) for t in span}
    moved = len(was - now)
    assert moved and message == f"Snapped {moved} clip edges to bars"
    assert lines[0].startswith(f"Moves {moved} of ")
    assert lines[1].startswith("No room to move ")


def test_a_visualizer_clip_shorter_than_the_grid_survives() -> None:
    controls = _controls({_LAYER: [(8.2, 9.0), (20.0, 24.0)]})
    assert _open(controls, "bars") == [
        "Moves 1 of 4 clip edges",
        "No room to move 1 clip edge",
    ]
    assert _confirm(controls) == "Snapped 1 clip edge to bars"
    assert _spans(controls, _LAYER) == [(8.0, 9.0), (20.0, 24.0)]


def test_only_ticked_rows_change_and_stop_following() -> None:
    strip = FollowingStrip()
    controls = strip.controls
    before = {slot: strip.lane_clips(slot) for slot in SLOTS}
    controls.session.song_markers.markers = [SongMarker(before[SLOT][1].start + 0.3)]
    controls.prompt_snap_clips_to_song_markers()
    assert controls.modal_host.view_state().form_info == (
        "Tick at least one layer\nVisualizers that follow their stems start unticked"
    )
    controls.modal_host.set_form_value(0, 1)
    controls.modal_host.set_form_value(1, 1)
    choose_modal_option(controls, "Snap clips")
    assert strip.layer.follow_stem
    assert strip.lane_clips() == before[SLOT]


def test_one_undo_restores_every_row() -> None:
    controls = _controls(
        {_LAYER: [(1.2, 9.3)], _OTHER: [(2.2, 9.3)]}, [(3.2, 5.9), (5.9, 7.7)]
    )
    keys = strip_row_keys(controls.session)
    before = [_spans(controls, key) for key in keys]
    _open(controls, "beats", [1, 1, 1])
    _confirm(controls)
    after = [_spans(controls, key) for key in keys]
    assert all(was != now for was, now in zip(before, after))
    controls.undo()
    assert [_spans(controls, key) for key in keys] == before
    assert not controls.edit_history.can_undo
    controls.redo()
    assert [_spans(controls, key) for key in keys] == after


def test_a_locked_layer_cannot_be_ticked() -> None:
    controls = _controls({_LAYER: [(1.2, 9.0)], _OTHER: [(1.2, 9.0)]}, [(3.2, 5.0)])
    controls.session.layers[_LAYER].locked = True
    _open(controls, "beats")
    assert _ticks(controls) == [0, None, 1]
    assert _rows(controls)[1].options == ("locked",)
    controls.modal_host.set_form_value(1, 1)
    controls.modal_host.handle_keydown(keydown(pygame.K_SPACE))
    _confirm(controls)
    assert _spans(controls, _LAYER) == [(1.2, 9.0)]
    assert _spans(controls, _OTHER) == [(1.0, 9.0)]
    # It had no tick to remember, so it starts as any other once unlocked.
    controls.session.layers[_LAYER].locked = False
    _open(controls)
    assert _ticks(controls) == [0, 1, 1]


def test_says_which_locks_leave_nothing_to_snap() -> None:
    controls = _controls({_LAYER: [(1.2, 9.0)]})
    controls.session.layers[_LAYER].locked = True
    command_by_id("timeline.snap_clips").run(controls)
    assert not controls.modal_host.active
    assert (
        controls.notification_active().message
        == "Unlock visualizer 1 to change its clips"
    )


def test_many_layers_scroll_under_options_that_stay() -> None:
    slots = tuple(f"layer_{i}" for i in range(1, 9))
    controls = make_controls(
        slots,
        beat_times=_BEATS,
        bar_times=_BARS,
        text_layers=[
            text_layer(text_clip(3.2, 5.0, "a"), layer_id=f"text_{i}") for i in range(4)
        ],
    )
    controls.prompt_snap_clips()
    view = controls.modal_host.view_state()
    assert (len(view.form_rows), view.form_count) == (9, 12)
    assert view.form_rows[-1].label == "snap to"
    controls.modal_host.scroll_rows(20)
    assert [row.label.split(":")[0] for row in _rows(controls)[:-1]] == [
        f"VIZ {number}" for number in range(1, 9)
    ]
