"""What the Washout Guards act on while split screen is on."""

from __future__ import annotations

import numpy as np
import pytest

from cleave.layer_order import POST_FX_LINE
from cleave.viz.navigator import TOGGLE_ENABLED, build_navigator
from cleave.viz.row_hotkeys import activate_header_toggle
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.session import set_layer_order
from cleave.viz.strip_rows import GUARDS_IDLE_REASON
from cleave.viz.visual_limiter import (
    LimiterFrameState,
    compensated_washout,
    visual_limiter_active,
)
from tests.support.viz import make_controls

V1, V2, V3 = "layer_1", "layer_2", "layer_3"


@pytest.fixture
def controls():
    controls = make_controls((V1, V2, V3))
    controls.session.layout.mode = "split"
    return controls


def _acts(controls) -> bool:
    session = controls.session
    acts = session.guards_act
    # The panel, the page list, and the picture agree.
    assert controls.build_view_state(paused=True).guards_act is acts
    assert session.guards_live is acts
    assert visual_limiter_active(LimiterFrameState.from_session(session)) is acts
    nodes = {node.id: node for node in build_navigator(session, {"mixer"})}
    assert nodes["mixer.washout_guards"].dimmed is not acts
    return acts


def test_they_act_once_a_visualizer_is_over_the_split(controls) -> None:
    session = controls.session
    session.layout.limiter.enabled = True
    assert not _acts(controls)
    session.layers[V1].in_split = False
    assert _acts(controls)
    # Whether it shows now does not matter.
    session.layers[V1].enabled = False
    assert _acts(controls)
    session.layers[V1].placed = True
    assert not _acts(controls)
    session.layers[V1].placed = False
    set_layer_order(session, [V1, POST_FX_LINE, V2, V3])
    assert not _acts(controls)
    set_layer_order(session, [POST_FX_LINE, V2, V3, V1])
    assert not _acts(controls)
    # Behind the split, once that lets it show.
    session.layout.split_blend_mode = "cover"
    assert _acts(controls)
    session.layout.split_blend_mode = "solid"
    session.layout.split_opacity_pct = 70
    assert _acts(controls)
    session.layout.split_opacity_pct = 100
    # With the split above the line, those below it are a picture of their own.
    set_layer_order(session, [V2, V3, POST_FX_LINE, V1])
    assert _acts(controls)
    set_layer_order(session, [V1, V2, V3, POST_FX_LINE])
    assert not _acts(controls)
    set_layer_order(session, [POST_FX_LINE, V2, V3, V1])
    # Nobody in the split: they stack, as with it off.
    for layer in session.layers.values():
        layer.in_split = False
    assert _acts(controls)


def test_they_leave_the_regions_alone(controls) -> None:
    session = controls.session
    session.layers[V1].in_split = False
    frame = LimiterFrameState.from_session(session)
    assert frame.exempt_slots == {V2, V3}
    assert [slot for slot in session.layers if session.guarded(slot)] == [V1]
    # Behind a split that lets it show, it is still the only one.
    set_layer_order(session, [POST_FX_LINE, V2, V3, V1])
    session.layout.split_blend_mode = "screen"
    frame = LimiterFrameState.from_session(session)
    assert frame.exempt_slots == {V2, V3} and frame.over_split
    # Above the line, the split's light is not in what the limiter reads.
    set_layer_order(session, [V2, V3, POST_FX_LINE, V1])
    frame = LimiterFrameState.from_session(session)
    assert frame.exempt_slots == {V2, V3} and not frame.over_split
    set_layer_order(session, [POST_FX_LINE, V1, V2, V3])
    session.layout.mode = "stack"
    frame = LimiterFrameState.from_session(session)
    assert not frame.exempt_slots and not frame.over_split
    assert all(map(session.guarded, session.layers))


def test_the_split_does_not_hold_the_limiter_down() -> None:
    """The split's own light is not scaled up for a visualizer the limiter dims,
    so a moderately bright split alone does not read as washed out."""
    grid = np.zeros((10, 10, 2), dtype=np.float32)
    grid[..., 0] = 0.35
    gains = {V1: 0.3}
    assert compensated_washout(grid, gains) == 1.0
    assert compensated_washout(grid, gains, over_split=True) == 0.0


def test_their_switch_is_held_and_says_why_while_idle(controls) -> None:
    session = controls.session
    said: list[str] = []
    controls.layout._notify = said.append
    on = session.layout.washout_guards
    guards = RowDescriptor(RowKind.WASHOUT_GUARDS_HEADER)
    activate_header_toggle(controls, TOGGLE_ENABLED, guards)
    assert session.layout.washout_guards is on
    assert said == [GUARDS_IDLE_REASON]
    session.layers[V1].in_split = False
    activate_header_toggle(controls, TOGGLE_ENABLED, guards)
    assert session.layout.washout_guards is not on
    assert said == [GUARDS_IDLE_REASON]
