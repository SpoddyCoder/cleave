"""Tests for the split transition, counted in beats, bars, or time."""

from __future__ import annotations

from pathlib import Path

from cleave.song_length import song_length_display, song_length_seconds
from cleave.signals import Signals
from cleave.song_tempo import SongTempo, song_tempo_from_signals
from cleave.viz.layout_controls import LayoutControls
from cleave.viz.session import TuningSession
from tests.support.viz import make_controls

_TEMPO = SongTempo(beat_sec=0.5, bar_sec=2.0)


def _controls() -> LayoutControls:
    session = TuningSession(layer_order=[])
    session.song_tempo = _TEMPO
    return LayoutControls(session)


def test_default_transition_is_one_beat() -> None:
    pm = TuningSession(layer_order=[]).layout
    assert (pm.transition_unit, pm.transition) == ("beats", 1.0)


def test_song_length_seconds_follow_the_tempo() -> None:
    assert song_length_seconds(0.25, "beats", _TEMPO) == 0.125
    assert song_length_seconds(2.0, "bars", _TEMPO) == 4.0
    assert song_length_seconds(1.5, "seconds", _TEMPO) == 1.5


def test_beats_step_through_quarter_and_half_beats() -> None:
    controls = _controls()
    pm = controls.session.layout
    seen = []
    for _ in range(4):
        controls.step_transition(forward=False, large=False)
        seen.append(pm.transition)
    assert seen == [0.5, 0.25, 0.0, 0.0]
    controls.step_transition(forward=True, large=True)
    assert pm.transition == 0.25


def test_seconds_step_by_tenths_and_whole_seconds() -> None:
    controls = _controls()
    pm = controls.session.layout
    controls.set_transition_unit("seconds")
    assert pm.transition == 0.5
    controls.step_transition(forward=True, large=False)
    assert pm.transition == 0.6
    controls.step_transition(forward=True, large=True)
    assert pm.transition == 1.6


def test_switching_unit_keeps_the_length() -> None:
    controls = _controls()
    pm = controls.session.layout
    pm.transition = 4.0
    controls.set_transition_unit("bars")
    assert (pm.transition_unit, pm.transition) == ("bars", 1.0)
    controls.set_transition_unit("seconds")
    assert pm.transition == 2.0
    controls.step_transition_unit(delta=-2)
    assert (pm.transition_unit, pm.transition) == ("beats", 4.0)


def test_transition_display() -> None:
    assert song_length_display(0.25, "beats") == "1/4 beat"
    assert song_length_display(0.5, "bars") == "1/2 bar"
    assert song_length_display(1.0, "beats") == "1 beat"
    assert song_length_display(2.0, "bars") == "2 bars"
    assert song_length_display(0.0, "beats") == "0 (instant)"
    assert song_length_display(1.5, "seconds") == "1.5s"


def test_song_tempo_from_signals() -> None:
    signals = Signals(
        sample_rate_hz=44100.0,
        duration_sec=8.0,
        path=Path("signals.json"),
        stems={},
        beat_times=tuple(i * 0.4 for i in range(20)),
        downbeat_times=tuple(i * 1.6 for i in range(5)),
    )
    tempo = song_tempo_from_signals(signals)
    assert abs(tempo.beat_sec - 0.4) < 1e-9
    assert abs(tempo.bar_sec - 1.6) < 1e-9
    assert song_tempo_from_signals(None) == SongTempo()


def test_per_layer_rolloff_follows_the_mode_while_paused() -> None:
    from unittest.mock import MagicMock

    from cleave.viz.stack_bindings import StackBindings

    session = make_controls(("layer_1",)).session
    session.layout.highlight_rolloff.mode = "per_layer"
    changes = MagicMock()
    controls = LayoutControls(
        session,
        bindings=StackBindings(
            on_highlight_rolloff_per_layer_change=changes, is_paused=lambda: True
        ),
    )
    controls.reconcile()
    changes.assert_not_called()
    # Split from anywhere (row, Generate, Undo): the held layers lose it.
    session.layout.mode = "split"
    controls.reconcile()
    changes.assert_called_once_with(False)
    controls.set_mode("stack")
    controls.reconcile()
    changes.assert_called_with(True)


def test_per_layer_chroma_boost_follows_the_mode_while_paused() -> None:
    from unittest.mock import MagicMock

    from cleave.viz.stack_bindings import StackBindings

    session = make_controls(("layer_1",)).session
    session.layout.chroma_boost.mode = "per_layer"
    rolloff = MagicMock()
    chroma = MagicMock()
    controls = LayoutControls(
        session,
        bindings=StackBindings(
            on_highlight_rolloff_per_layer_change=rolloff,
            on_chroma_boost_per_layer_change=chroma,
            is_paused=lambda: True,
        ),
    )
    controls.set_chroma_boost_enabled(True)
    controls.reconcile()
    chroma.assert_called_once_with(True)
    session.layout.mode = "split"
    controls.reconcile()
    chroma.assert_called_with(False)
    rolloff.assert_not_called()


def test_chroma_boost_setters_write_the_layout() -> None:
    controls = _controls()
    controls.set_chroma_boost_amount_pct(150)
    controls.step_chroma_boost_variant(forward=False)
    controls.step_chroma_boost_mode(forward=False)
    cb = controls.session.layout.chroma_boost
    assert cb.amount_pct == 100
    assert cb.variant == "saturation"
    assert cb.mode == "per_layer"


def test_stack_guard_setters_write_the_layout() -> None:
    controls = _controls()
    controls.set_limiter_enabled(False)
    controls.set_highlight_rolloff_threshold_pct(50)
    controls.set_highlight_rolloff_ceiling_pct(90)
    layout = controls.session.layout
    assert layout.limiter.enabled is False
    assert layout.highlight_rolloff.threshold_pct == 50
    assert layout.highlight_rolloff.ceiling_pct == 50


def test_density_follows_the_pattern_default_until_set() -> None:
    controls = _controls()
    layout = controls.session.layout
    controls.set_pattern("strips")
    controls.set_density(1.0)
    controls.set_pattern("plasma")
    assert layout.density == 5.0
    controls.step_pattern(delta=-1)
    assert (layout.pattern, layout.density) == ("checker", 1.0)
    controls.set_density(2.5)
    controls.set_pattern("plasma")
    assert layout.density == 2.5
    controls.set_pattern("radial")
    assert layout.density == 2.5
