"""What the strip's layer rows draw with the timeline off, and under solo."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pygame
import pytest

from cleave.preset_playlist import PresetPlaylist
from cleave.song_markers import SongMarker
from cleave.song_tempo import SongTempo
from cleave.timeline import SlotCue, TimelineLane, lane_level_envelope
from cleave.viz.clip_selection import ClipSelection
from cleave.viz.layer_visibility import (
    build_timeline_view_state,
    stem_presence_level,
    strip_lanes,
)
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


def _session(*, timeline: bool = False) -> TuningSession:
    folder = Path("/tmp/presets")
    session = TuningSession(
        layer_z_order=list(SLOTS),
        timeline=TimelineRuntime(enabled=timeline, lanes={}),
        layers={
            slot: LayerRuntime(
                playlist=PresetPlaylist(
                    current_dir=folder, paths=(folder / "a.milk",), index=0
                ),
                browse_floor=folder,
                stem=stem,
                enabled=True,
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
    session.layout.auto_visibility = True
    session.layout.stem_hold_bars = 1
    session.layout.transition = 1.0
    session.layout.transition_unit = "bars"
    return session


def _state(session: TuningSession, t_sec: float = 0.0) -> TimelineViewState:
    return build_timeline_view_state(session, t_sec, SONG_SEC)


def _signature(session: TuningSession, t_sec: float = 0.0):
    return timeline_static_signature(
        _state(session, t_sec), panel_w=800, panel_h=120, visibility=1.0
    )


def test_timeline_off_rows_are_derived_and_carry_no_timeline_state() -> None:
    session = _session()
    tl = session.timeline
    tl.lanes["layer_3"] = TimelineLane(baseline=1.0, cues=[])
    tl.armed_slots = {"layer_1"}
    tl.arm_flash_start_ms = {"layer_1": pygame.time.get_ticks()}
    tl.override_slots = {"layer_2"}
    tl.clip_selection = ClipSelection.of(
        (("layer_1", 0.0), ("text_layer:1", 2.0)), ("layer_1", 0.0)
    )

    off = _state(session)
    assert off.derived_slots == set(SLOTS)
    assert off.lanes["layer_3"] == strip_lanes(session)["layer_3"].lane
    assert off.glide == 0.0
    assert not off.armed_slots and not off.override_slots
    assert not off.arm_flash_start_ms
    # A stored clip's selection would outline a stem's clip with its start.
    assert off.clip_selection.sorted_keys() == (("text_layer:1", 2.0),)

    tl.enabled = True
    on = _state(session)
    assert on.derived_slots == frozenset()
    assert on.lanes["layer_3"] == tl.lanes["layer_3"]
    assert on.glide > 0.0
    assert on.armed_slots == {"layer_1"} and on.override_slots == {"layer_2"}
    assert on.clip_selection == tl.clip_selection


@pytest.mark.parametrize("mode", ("stack", "split"))
def test_timeline_off_rows_fade_as_the_picture_does(mode: str) -> None:
    session = _session()
    session.layout.mode = mode
    # Clip fades of another length, which must not show.
    session.timeline.hard_cut_fades.enabled = True
    session.timeline.hard_cut_fades.fade_in = 7.0
    points = bar_level_breakpoints_for_row(_state(session), "layer_3")
    for step in range(int(SONG_SEC * 10)):
        t_sec = step / 10 + 0.05
        assert lane_level_envelope(t_sec, points) == pytest.approx(
            stem_presence_level(session, "layer_3", t_sec)
        ), t_sec


def test_the_eye_is_the_layers_own_switch_with_the_timeline_off() -> None:
    session = _session()
    session.layers["layer_2"].enabled = False
    session.solo_slot = "layer_1"
    # Vocals are quiet here, and another layer is solo.
    assert _state(session).monitor_visible == {
        "layer_1": True,
        "layer_2": False,
        "layer_3": True,
    }


@pytest.mark.parametrize("timeline", (False, True))
def test_solo_greys_every_other_row(timeline: bool) -> None:
    session = _session(timeline=timeline)
    session.solo_slot = "layer_2"
    assert _state(session).dimmed_slots == {"layer_1", "layer_3"}
    # Solo shows a layer that is off.
    session.layers["layer_2"].enabled = False
    assert _state(session).dimmed_slots == {"layer_1", "layer_3"}


def test_an_off_layer_is_grey_only_while_its_switch_decides() -> None:
    session = _session()
    session.layers["layer_2"].enabled = False
    assert _state(session).dimmed_slots == {"layer_2"}
    session.timeline.enabled = True
    assert _state(session).dimmed_slots == frozenset()


def _set_hold(session: TuningSession) -> None:
    session.layout.stem_hold_bars = 8


def _set_bar_phase(session: TuningSession) -> None:
    session.timeline.bar_phase_offset = 1


def _add_marker(session: TuningSession) -> None:
    session.song_markers.markers.append(SongMarker(VOCALS_IN_AT + 1.0))


def _solo(session: TuningSession) -> None:
    session.solo_slot = "layer_1"


def _switch_off(session: TuningSession) -> None:
    session.layers["layer_3"].enabled = False


def _transition(session: TuningSession) -> None:
    session.layout.transition = 2.0


def _timeline_on(session: TuningSession) -> None:
    session.timeline.enabled = True


@pytest.mark.parametrize(
    "change",
    (_set_hold, _set_bar_phase, _add_marker, _solo, _switch_off, _transition, _timeline_on),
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
    session.timeline.enabled = True
    session.timeline.lanes["layer_3"] = TimelineLane(
        baseline=0.0, cues=[SlotCue(t=VOCALS_IN_AT, level=1.0)]
    )
    own = _row_colors(session, "layer_3", t_sec)
    assert track_color(2) in own and derived_clip_color(2) not in own
