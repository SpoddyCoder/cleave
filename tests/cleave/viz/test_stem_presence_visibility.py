"""Layers that follow their stems: visibility, fades, wipes, and overrides."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from cleave.config_schema.layers import DEFAULT_LAYER_SLOTS
from cleave.preset_playlist import PresetPlaylist
from cleave.song_tempo import SongTempo
from cleave.viz.layer import StemLayer
from cleave.viz.layer_visibility import (
    apply_layer_visibility,
    effective_layer_enabled,
    stem_presence_applies,
)
from cleave.viz.mixer_controls import mixer_channel_state
from cleave.viz.session import LayerRuntime, TimelineRuntime, TuningSession
from tests.support.config import TEST_LAYER_STEMS
from tests.support.stem_signals import BAR_SEC, bar_signals

ON, OFF = 1.0, 0.0
# layer_1 drums, layer_2 bass, layer_3 vocals, layer_4 other.
VOCALS_IN_AT = 2 * BAR_SEC


def _playlist(name: str) -> PresetPlaylist:
    current_dir = Path(f"/tmp/presets/{name}")
    paths = (current_dir / "a.milk",)
    return PresetPlaylist(current_dir=current_dir, paths=paths, index=0)


def _session(*, mode: str = "stack", timeline: bool = False) -> TuningSession:
    session = TuningSession(
        layer_z_order=list(DEFAULT_LAYER_SLOTS),
        timeline=TimelineRuntime(enabled=timeline, lanes={}),
        layers={
            slot: LayerRuntime(
                playlist=_playlist(slot),
                browse_floor=Path(f"/tmp/presets/{slot}"),
                stem=TEST_LAYER_STEMS[slot],
                enabled=True,
            )
            for slot in DEFAULT_LAYER_SLOTS
        },
    )
    session.signals = bar_signals(
        {
            "drums": [ON] * 6,
            "bass": [ON] * 6,
            "vocals": [OFF, OFF, ON, ON, ON, ON],
            "other": [ON] * 6,
        }
    )
    session.song_tempo = SongTempo(beat_sec=BAR_SEC / 4, bar_sec=BAR_SEC)
    session.layout.mode = mode
    session.layout.auto_visibility = True
    session.layout.stem_hold_bars = 1
    session.layout.transition = 1.0
    session.layout.transition_unit = "bars"
    return session


def _layers() -> dict[str, StemLayer]:
    return {
        slot: StemLayer(
            slot=slot,
            pm=MagicMock(),
            fbo=MagicMock(enabled=True),
            playlist=_playlist(slot),
        )
        for slot in DEFAULT_LAYER_SLOTS
    }


def test_stack_fades_in_over_the_transition_and_lands_on_the_bar() -> None:
    session = _session()
    layers = _layers()
    vocals = layers["layer_3"]

    apply_layer_visibility(session, layers, 0.5)
    assert vocals.fbo.enabled is False
    assert vocals.visibility_level == pytest.approx(0.0)

    apply_layer_visibility(session, layers, VOCALS_IN_AT - BAR_SEC / 2)
    assert vocals.fbo.enabled is True
    assert 0.0 < vocals.visibility_level < 1.0

    apply_layer_visibility(session, layers, VOCALS_IN_AT)
    assert vocals.visibility_level == pytest.approx(1.0)
    assert layers["layer_1"].visibility_level == pytest.approx(1.0)


def test_split_steps_on_the_bar_for_the_regions_wipe() -> None:
    session = _session(mode="split")
    layers = _layers()
    vocals = layers["layer_3"]

    apply_layer_visibility(session, layers, VOCALS_IN_AT - 0.1)
    assert vocals.fbo.enabled is False
    apply_layer_visibility(session, layers, VOCALS_IN_AT + 0.01)
    assert vocals.fbo.enabled is True
    assert vocals.visibility_level == pytest.approx(1.0)


def test_effective_enabled_and_mixer_follow_the_stem() -> None:
    session = _session()
    assert effective_layer_enabled(session, "layer_3", 0.5) is False
    assert effective_layer_enabled(session, "layer_3", VOCALS_IN_AT + 0.5) is True
    assert mixer_channel_state(session, "layer_3", 0.5).stem_out is True
    assert mixer_channel_state(session, "layer_1", 0.5).stem_out is False


def test_always_ignores_the_stems() -> None:
    session = _session()
    session.layout.auto_visibility = False
    layers = _layers()
    apply_layer_visibility(session, layers, 0.5)
    assert layers["layer_3"].fbo.enabled is True
    assert not stem_presence_applies(session, "layer_3")


def test_timeline_on_decides_instead() -> None:
    session = _session(timeline=True)
    assert not stem_presence_applies(session, "layer_3")
    assert effective_layer_enabled(session, "layer_3", 0.5) is True


def test_mute_and_solo_still_win() -> None:
    session = _session()
    session.layers["layer_1"].enabled = False
    assert not stem_presence_applies(session, "layer_1")
    assert effective_layer_enabled(session, "layer_1", VOCALS_IN_AT + 0.5) is False

    session.solo_slot = "layer_3"
    assert effective_layer_enabled(session, "layer_3", 0.5) is True
    assert effective_layer_enabled(session, "layer_2", 0.5) is False


def test_no_signals_leaves_layers_as_they_are() -> None:
    session = _session()
    session.signals = None
    assert not stem_presence_applies(session, "layer_3")
    assert effective_layer_enabled(session, "layer_3", 0.5) is True


def test_any_time_changes_without_waiting_for_the_bar() -> None:
    session = _session(mode="split")
    session.signals.stems["vocals"]["rms"][:] = 0.0
    session.signals.stems["vocals"]["rms"][25:] = 1.0  # vocals from 2.5 s
    session.layout.stem_snap = "any"
    session.layout.stem_hold_sec = 0.5
    assert effective_layer_enabled(session, "layer_3", 2.4) is False
    assert effective_layer_enabled(session, "layer_3", 2.6) is True
