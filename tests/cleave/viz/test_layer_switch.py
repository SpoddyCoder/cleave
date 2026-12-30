"""A layer has one on/off switch, whichever control the user presses."""

from __future__ import annotations

from collections.abc import Callable
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from cleave.timeline import whole_song_lane
from cleave.viz.app import tick_frame_core
from cleave.viz.layer_stack import FrameText
from cleave.viz.layer import StemLayer
from cleave.viz.layer_mutations import SWITCH_DURING_TAKE_REASON
from cleave.viz.navigator import TOGGLE_ENABLED
from cleave.viz.row_hotkeys import activate_header_toggle
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_specs.track import _toggle_track_enabled
from tests.support.timeline_strip import ComposedStrip

SLOT = "layer_2"
HEADER = RowDescriptor(RowKind.TRACK_HEADER, slot=SLOT)


def _strip_row(strip: ComposedStrip) -> int:
    return next(i for i in range(9) if strip.strip.row_key(i) == SLOT)


CONTROLS: dict[str, Callable[[ComposedStrip], None]] = {
    "navigator": lambda s: activate_header_toggle(s.controls, TOGGLE_ENABLED, HEADER),
    "layer page": lambda s: _toggle_track_enabled(
        s.controls, RowDescriptor(RowKind.TRACK_ENABLED, slot=SLOT)
    ),
    "mixer": lambda s: s.controls.mixer.toggle_mute(SLOT),
    "strip": lambda s: s.strip.toggle_row_enabled(_strip_row(s)),
}


@pytest.fixture(params=(True, False), ids=("follows", "own clips"))
def strip(request: pytest.FixtureRequest) -> ComposedStrip:
    return ComposedStrip(follow_stem=request.param)


@pytest.mark.parametrize("name", CONTROLS)
def test_every_control_is_the_layers_switch(strip: ComposedStrip, name: str) -> None:
    layer = strip.session.layers[SLOT]
    CONTROLS[name](strip)
    assert layer.enabled is False
    CONTROLS[name](strip)
    assert layer.enabled is True
    layer.locked = True
    CONTROLS[name](strip)
    assert layer.enabled is True


@pytest.mark.parametrize("name", CONTROLS)
def test_every_control_refuses_during_a_take(name: str) -> None:
    strip = ComposedStrip()
    strip.session.timeline.recording = True
    CONTROLS[name](strip)
    assert strip.session.layers[SLOT].enabled is True
    assert strip.controls.notification_active().message == SWITCH_DURING_TAKE_REASON


def test_off_hides_the_layer_in_the_frame_the_window_and_renders_share(
    strip: ComposedStrip, monkeypatch
) -> None:
    monkeypatch.setattr("cleave.viz.app.apply_visual_limiter_gains", lambda *a, **k: None)
    session = strip.session
    session.timeline.lanes[SLOT] = whole_song_lane()
    layers = {
        slot: StemLayer(slot=slot, pm=MagicMock(), fbo=MagicMock(), playlist=MagicMock())
        for slot in session.layer_z_order
    }
    runtime = MagicMock(
        seed=SimpleNamespace(session=session), layers_by_slot=layers, layers=[]
    )

    def shows() -> bool:
        tick_frame_core(
            runtime, 1.0, paused=False, was_paused=None, pm_time_sec=1.0,
            text=FrameText(60.0), blank_visualizers=True,
        )
        return bool(layers[SLOT].fbo.enabled)

    assert shows()
    session.layers[SLOT].enabled = False
    assert not shows()
