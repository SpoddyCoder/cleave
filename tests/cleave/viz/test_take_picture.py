"""What a take changes on screen: only the rows in it."""

from __future__ import annotations

from unittest.mock import MagicMock

import pygame
import pytest

from cleave.timeline import SlotCue, TimelineLane
from cleave.viz.layer import StemLayer
from cleave.viz.layer_visibility import apply_layer_visibility
from cleave.viz.mixer_controls import mixer_channel_state
from cleave.viz.session import TuningSession
from cleave.viz.visual_limiter import (
    LimiterFrameState,
    collect_hot_layers,
    visual_limiter_active,
)
from tests.support.timeline import make_timeline_controls
from tests.support.viz import keydown

SLOTS = ("layer_1", "layer_2", "layer_3")
TAKE_AT = 6.0
# Inside layer_2's fade in, on its clip, inside its glide, and in its fade out.
SAMPLES = (6.0, 7.9, 9.0, 11.5, 13.0, 16.5, 18.0)


def _lanes() -> dict[str, TimelineLane]:
    return {
        "layer_1": TimelineLane(
            0.0,
            [
                SlotCue(t=2.0, level=0.6, blend="add", role="lead"),
                SlotCue(t=20.0, level=0.0),
            ],
        ),
        "layer_2": TimelineLane(
            0.0,
            [
                SlotCue(t=8.0, level=0.5, blend="multiply", role="bed", cut="soft"),
                SlotCue(t=12.0, level=0.9, blend="add", role="lead", cut="soft"),
                SlotCue(t=16.0, level=0.0, cut="soft"),
            ],
        ),
    }


def _controls(mode: str = "stack"):
    controls, session, *_ = make_timeline_controls(
        slots=SLOTS,
        lanes=_lanes(),
        armed_slots={"layer_1"},
        position_sec=TAKE_AT,
    )
    session.layout.mode = mode
    fades = session.timeline.soft_cut_fades
    fades.enabled = True
    fades.fade_unit = "seconds"
    fades.fade_in = fades.fade_out = 2.0
    session.timeline.glide_unit = "seconds"
    session.timeline.glide = 1.0
    return controls, session


def _picture(session: TuningSession, t_sec: float) -> dict[str, tuple]:
    """Each layer's switch, level, blend, and limiter weight at *t_sec*."""
    layers = {
        slot: StemLayer(
            slot=slot,
            pm=MagicMock(),
            fbo=MagicMock(enabled=True, opacity=1.0),
            playlist=MagicMock(),
        )
        for slot in SLOTS
    }
    apply_layer_visibility(session, layers, t_sec)
    frame = LimiterFrameState.from_session(session)
    ranks = {
        ref.slot: (ref.role_rank, ref.visibility_level)
        for ref in collect_hot_layers(frame, layers, t_sec)
    }
    return {
        slot: (
            layer.fbo.enabled,
            layer.visibility_level,
            layer.fbo.blend_mode,
            ranks.get(slot),
            mixer_channel_state(session, slot, t_sec),
        )
        for slot, layer in layers.items()
    }


@pytest.mark.parametrize("mode", ("stack", "split"))
def test_a_take_leaves_the_other_rows_as_they_were(mode: str) -> None:
    controls, session = _controls(mode)
    before = {t: _picture(session, t) for t in SAMPLES}
    limiting = visual_limiter_active(LimiterFrameState.from_session(session))
    controls.handle_keydown(keydown(pygame.K_r))
    assert session.timeline.recording
    controls.handle_keydown(keydown(pygame.K_1))
    assert (
        visual_limiter_active(LimiterFrameState.from_session(session)) is limiting
    )
    for t in SAMPLES:
        during = _picture(session, t)
        for slot in ("layer_2", "layer_3"):
            assert during[slot] == before[t][slot], (slot, t)
    if mode == "stack":
        # The samples do cover a fade and a glide.
        levels = [before[t]["layer_2"][1] for t in SAMPLES]
        assert 0.0 < levels[1] < 0.5 < levels[3] < 0.9


def test_a_row_joins_the_take_without_changing_until_its_first_press() -> None:
    controls, session = _controls()
    before = _picture(session, TAKE_AT)["layer_1"]
    assert before[:3] == (True, pytest.approx(0.6), "add")
    controls.handle_keydown(keydown(pygame.K_r))
    assert _picture(session, TAKE_AT)["layer_1"] == before


def test_a_row_in_the_take_steps_at_its_clips_opacity() -> None:
    controls, session = _controls()
    controls.handle_keydown(keydown(pygame.K_r))
    session.timeline.record_buffer["layer_1"] = [
        SlotCue(t=9.0, level=0.0),
        SlotCue(t=11.0, level=0.6),
    ]
    levels = [
        _picture(session, t)["layer_1"][1] for t in (8.99, 9.0, 10.99, 11.0, 11.01)
    ]
    assert levels == pytest.approx([0.6, 0.0, 0.0, 0.6, 0.6])
    # A press carries no blend, so the layer's own comes back.
    assert _picture(session, 11.0)["layer_1"][2] == session.layers["layer_1"].blend_mode


def test_what_the_take_showed_is_what_it_leaves() -> None:
    controls, session = _controls()
    controls.handle_keydown(keydown(pygame.K_r))
    tl = session.timeline
    tl.record_buffer["layer_1"] = [
        SlotCue(t=9.0, level=0.0),
        SlotCue(t=11.0, level=0.6),
    ]
    controls.playback.player.seek(14.0)
    times = (6.5, 9.5, 11.5, 13.5)
    during = [_picture(session, t)["layer_1"] for t in times]
    controls.handle_keydown(keydown(pygame.K_r))
    assert not tl.recording
    assert [_picture(session, t)["layer_1"] for t in times] == during


def test_a_row_in_the_take_does_not_fade_with_the_clips_it_records_over() -> None:
    controls, session = _controls()
    session.timeline.armed_slots = {"layer_2"}
    controls.playback.player.seek(13.0)
    faded = _picture(session, 16.5)["layer_2"][1]
    assert 0.0 < faded < 0.9
    controls.handle_keydown(keydown(pygame.K_r))
    assert _picture(session, 16.5)["layer_2"][1] == pytest.approx(0.9)
