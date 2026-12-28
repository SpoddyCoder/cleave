"""What the strip's layer rows draw on rows of both kinds, and under solo."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from unittest.mock import MagicMock

import pygame
import pytest

from cleave.preset_playlist import PresetPlaylist
from cleave.song_markers import SongMarker
from cleave.song_tempo import SongTempo
from cleave.timeline import SlotCue, TimelineLane, lane_level_envelope, whole_song_lane
from cleave.viz.clip_selection import ClipSelection
from cleave.viz.layer import StemLayer
from cleave.viz.layer_visibility import (
    apply_layer_visibility,
    build_timeline_view_state,
)
from cleave.viz.row_lanes import give_own_clips, row_lanes
from cleave.viz.session import LayerRuntime, TimelineRuntime, TuningSession
from cleave.viz.theme import palette
from cleave.viz.timeline_overlay import TimelineOverlay
from cleave.viz.timeline_panel_cache import timeline_static_signature
from cleave.viz.timeline_strip_layout import time_to_x
from cleave.viz.timeline_strip_state import (
    TimelineViewState,
    bar_level_breakpoints_for_row,
)
from cleave.viz.timeline_strip_static import (
    derived_clip_color,
    dimmed_clip_color,
    track_color,
)
from tests.support.stem_signals import BAR_SEC, bar_signals

SLOTS = ("layer_1", "layer_2", "layer_3")
STEMS = ("drums", "bass", "vocals")
SONG_SEC = 8 * BAR_SEC
# Vocals play from here to the song's end; drums and bass throughout.
VOCALS_IN_AT = 4 * BAR_SEC


def _session(*, follow: bool = True) -> TuningSession:
    folder = Path("/tmp/presets")
    session = TuningSession(
        layer_z_order=list(SLOTS),
        timeline=TimelineRuntime(
            lanes={} if follow else {slot: whole_song_lane() for slot in SLOTS}
        ),
        layers={
            slot: LayerRuntime(
                playlist=PresetPlaylist(
                    current_dir=folder, paths=(folder / "a.milk",), index=0
                ),
                browse_floor=folder,
                stem=stem,
                enabled=True,
                follow_stem=follow,
            )
            for slot, stem in zip(SLOTS, STEMS)
        },
    )
    session.signals = bar_signals(
        {
            "drums": [1.0] * 8,
            "bass": [1.0] * 8,
            "vocals": [0.0] * 4 + [1.0] * 4,
        }
    )
    session.song_tempo = SongTempo(beat_sec=BAR_SEC / 4, bar_sec=BAR_SEC)
    session.layout.mode = "stack"
    session.timeline.stem_hold_bars = 1
    session.layout.transition = 1.0
    session.layout.transition_unit = "bars"
    return session


def _state(session: TuningSession, t_sec: float = 0.0) -> TimelineViewState:
    return build_timeline_view_state(session, t_sec, SONG_SEC)


def _signature(session: TuningSession, t_sec: float = 0.0):
    return timeline_static_signature(
        _state(session, t_sec), panel_w=800, panel_h=120, visibility=1.0
    )


def test_only_rows_that_follow_are_derived() -> None:
    session = _session()
    own = TimelineLane(baseline=1.0, cues=[])
    give_own_clips(session, "layer_1", own)
    tl = session.timeline
    tl.armed_slots = {"layer_1"}
    tl.clip_selection = ClipSelection.only("layer_1", 0.0)

    state = _state(session)
    assert state.derived_slots == {"layer_2", "layer_3"}
    assert state.lanes["layer_1"] == own
    assert state.lanes["layer_3"] == row_lanes(session)["layer_3"].lane
    assert state.armed_slots == {"layer_1"}
    assert state.clip_selection == tl.clip_selection


@pytest.mark.parametrize("mode", ("stack", "split"))
def test_rows_of_both_kinds_fade_as_the_picture_does(mode: str) -> None:
    session = _session()
    session.layout.mode = mode
    session.timeline.hard_cut_fades.fade_in = 3.0
    give_own_clips(
        session,
        "layer_2",
        TimelineLane(
            baseline=0.0,
            cues=[SlotCue(3.0, 1.0, cut="hard"), SlotCue(9.0, 0.0, cut="hard")],
        ),
    )
    layers = {
        slot: StemLayer(
            slot=slot,
            pm=MagicMock(),
            fbo=MagicMock(enabled=True),
            playlist=session.layers[slot].playlist,
        )
        for slot in SLOTS
    }
    state = _state(session)
    points = {slot: bar_level_breakpoints_for_row(state, slot) for slot in SLOTS}
    for step in range(int(SONG_SEC * 10)):
        t_sec = step / 10 + 0.05
        apply_layer_visibility(session, layers, t_sec)
        for slot, layer in layers.items():
            assert lane_level_envelope(t_sec, points[slot]) == pytest.approx(
                layer.visibility_level
            ), (slot, t_sec)


@pytest.mark.parametrize("follow", (True, False))
def test_power_is_lit_by_the_layers_own_switch(follow: bool) -> None:
    session = _session(follow=follow)
    session.layers["layer_2"].enabled = False
    session.solo_slot = "layer_1"
    # Vocals are quiet here, and another layer is solo.
    state = _state(session)
    assert state.enabled_slots == {"layer_1", "layer_3"}
    assert "layer_2" in state.dimmed_slots


@pytest.mark.parametrize("follow", (False, True))
def test_solo_greys_every_other_row(follow: bool) -> None:
    session = _session(follow=follow)
    session.solo_slot = "layer_2"
    assert _state(session).dimmed_slots == {"layer_1", "layer_3"}
    # Solo shows a layer that is off.
    session.layers["layer_2"].enabled = False
    assert _state(session).dimmed_slots == {"layer_1", "layer_3"}


@pytest.mark.parametrize("follow", (False, True))
def test_a_layer_that_is_off_is_grey(follow: bool) -> None:
    session = _session(follow=follow)
    session.layers["layer_2"].enabled = False
    assert _state(session).dimmed_slots == {"layer_2"}


def _set_hold(session: TuningSession) -> None:
    session.timeline.stem_hold_bars = 8


def _set_bar_phase(session: TuningSession) -> None:
    session.timeline.bar_phase_offset = 1


def _add_marker(session: TuningSession) -> None:
    session.song_markers.markers.append(SongMarker(VOCALS_IN_AT + 1.0))


def _solo(session: TuningSession) -> None:
    session.solo_slot = "layer_1"


def _switch_off(session: TuningSession) -> None:
    session.layers["layer_3"].enabled = False


def _hard_cut_fade(session: TuningSession) -> None:
    session.timeline.hard_cut_fades.fade_in = 2.0


def _take_over(session: TuningSession) -> None:
    give_own_clips(session, "layer_3", whole_song_lane())


@pytest.mark.parametrize(
    "change",
    (_set_hold, _set_bar_phase, _add_marker, _solo, _switch_off, _hard_cut_fade, _take_over),
)
def test_the_strip_redraws_on(change: Callable[[TuningSession], None]) -> None:
    session = _session()
    before = _signature(session)
    change(session)
    assert _signature(session) != before


def test_the_strip_does_not_redraw_as_the_playhead_passes_a_stems_clip() -> None:
    session = _session()
    assert _signature(session, 0.5) == _signature(session, VOCALS_IN_AT + 0.5)


def _row_colors(session: TuningSession, slot: str, t_sec: float) -> set[tuple]:
    """The colours down the drawn row of *slot* at *t_sec*."""
    pygame.font.init()
    session.timeline.show_preset_names = False
    surface = pygame.Surface((1280, 300), pygame.SRCALPHA)
    overlay = TimelineOverlay()
    overlay.draw(surface, _state(session))
    _, y, _, h, _ = next(row[1:] for row in overlay.row_layout if row[5] == slot)
    panel_x, panel_y, _, _ = overlay.panel_rect
    x = panel_x + time_to_x(t_sec, *overlay.bar_layout, 0.0, SONG_SEC)
    return {tuple(surface.get_at((x, panel_y + row))[:3]) for row in range(y, y + h)}


def test_each_look_is_drawn_in_its_own_colours() -> None:
    session = _session()
    t_sec = VOCALS_IN_AT + 3.3
    derived = _row_colors(session, "layer_3", t_sec)
    # A darker fill inside an outline of the track's colour.
    assert {derived_clip_color(2), track_color(2)} <= derived
    quiet = _row_colors(session, "layer_3", 1.3)
    assert palette().timeline_off_segment in quiet
    assert not {derived_clip_color(2), track_color(2)} & quiet

    session.solo_slot = "layer_1"
    dimmed = _row_colors(session, "layer_3", t_sec)
    assert dimmed_clip_color() in dimmed
    assert not {derived_clip_color(2), track_color(2)} & dimmed

    session.solo_slot = None
    give_own_clips(
        session,
        "layer_3",
        TimelineLane(baseline=0.0, cues=[SlotCue(t=VOCALS_IN_AT, level=1.0)]),
    )
    own = _row_colors(session, "layer_3", t_sec)
    assert track_color(2) in own and derived_clip_color(2) not in own
