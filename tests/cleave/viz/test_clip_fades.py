"""Timeline clip fades: played in stack, replaced by the Regions wipe in split."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from cleave.preset_list_entry import PresetListEntry
from cleave.preset_playlist import PresetPlaylist
from cleave.song_tempo import SongTempo
from cleave.split_transition import SplitTransitionTracker
from cleave.timeline import SlotCue, TimelineLane
from cleave.viz.clip_fades import clip_fade_groups, clip_glide_seconds
from cleave.viz.layer import StemLayer
from cleave.viz.layer_visibility import apply_layer_visibility, build_timeline_view_state
from cleave.viz.preset_switching import clip_switch
from cleave.viz.timeline_cut_controls import (
    set_glide,
    step_cut_fade,
    step_cut_fade_unit,
    step_glide,
    step_glide_unit,
)
from cleave.viz.session import LayerRuntime, TimelineRuntime, TuningSession

SLOTS = ("layer_1", "layer_2")
CUT_AT = 10.0
FADE = 2.0
PRESET = PresetListEntry("/tmp/presets/in.milk")


def _playlist(slot: str) -> PresetPlaylist:
    folder = Path(f"/tmp/presets/{slot}")
    return PresetPlaylist(current_dir=folder, paths=(folder / "a.milk",), index=0)


def _session(mode: str, cut: str) -> TuningSession:
    """layer_1 goes out and layer_2 comes in at ``CUT_AT``."""
    session = TuningSession(
        layer_z_order=list(SLOTS),
        timeline=TimelineRuntime(
            enabled=True,
            lanes={
                "layer_1": TimelineLane(
                    baseline=1.0, cues=[SlotCue(t=CUT_AT, level=0.0, cut=cut)]
                ),
                "layer_2": TimelineLane(
                    baseline=0.0,
                    cues=[SlotCue(t=CUT_AT, level=1.0, cut=cut, preset=PRESET)],
                ),
            },
        ),
        layers={
            slot: LayerRuntime(
                playlist=_playlist(slot),
                browse_floor=Path(f"/tmp/presets/{slot}"),
                stem="drums",
            )
            for slot in SLOTS
        },
    )
    session.layout.mode = mode
    for fades in (session.timeline.hard_cut_fades, session.timeline.soft_cut_fades):
        fades.enabled = True
        fades.fade_unit = "seconds"
        fades.fade_in = fades.fade_out = FADE
    return session


def _layers() -> dict[str, StemLayer]:
    return {
        slot: StemLayer(
            slot=slot,
            pm=MagicMock(),
            fbo=MagicMock(enabled=True),
            playlist=_playlist(slot),
        )
        for slot in SLOTS
    }


@pytest.mark.parametrize("cut", ["hard", "soft"])
def test_split_swap_is_one_wipe_on_the_cut_at_full_level(cut: str) -> None:
    session = _session("split", cut)
    layers = _layers()
    tracker = SplitTransitionTracker()
    wipes = []
    for frame in range(int((CUT_AT - 3) * 60), int((CUT_AT + 3) * 60)):
        t = frame / 60
        apply_layer_visibility(session, layers, t)
        active = tuple(layers[slot].fbo.enabled for slot in SLOTS)
        wipe = tracker.peek(active, song_time_sec=t, duration=0.5, mask_type="strips")
        tracker.commit(active, t)
        if wipe is not None:
            wipes.append(wipe)
        for slot in SLOTS:
            assert layers[slot].visibility_level in (0.0, 1.0)

    assert [(w.start_sec, w.from_slots) for w in wipes] == [
        (pytest.approx(CUT_AT), (True, False))
    ]


def test_stack_still_fades_on_the_cut() -> None:
    session = _session("stack", "hard")
    layers = _layers()
    apply_layer_visibility(session, layers, CUT_AT - FADE / 2)
    assert layers["layer_2"].visibility_level == pytest.approx(0.5)
    apply_layer_visibility(session, layers, CUT_AT + FADE / 2)
    assert layers["layer_1"].visibility_level == pytest.approx(0.5)


def test_soft_cut_swap_crosses_half_way_on_the_cut() -> None:
    session = _session("stack", "soft")
    layers = _layers()
    for t, leaving, arriving in (
        (CUT_AT - FADE / 2, 1.0, 0.0),
        (CUT_AT, 0.5, 0.5),
        (CUT_AT + FADE / 2, 0.0, 1.0),
    ):
        apply_layer_visibility(session, layers, t)
        assert layers["layer_1"].visibility_level == pytest.approx(leaving)
        assert layers["layer_2"].visibility_level == pytest.approx(arriving)


@pytest.mark.parametrize(
    ("mode", "cut", "starts"),
    [
        ("split", "soft", CUT_AT),
        ("stack", "soft", CUT_AT - FADE / 2),
        ("stack", "hard", CUT_AT - FADE),
    ],
)
def test_clip_preset_starts_as_its_layer_starts_to_show(
    mode: str, cut: str, starts: float
) -> None:
    session = _session(mode, cut)
    assert clip_switch(session, "layer_2", CUT_AT).trigger == pytest.approx(starts)


@pytest.mark.parametrize("mode", ["split", "stack"])
def test_strip_draws_fades_only_in_stack(mode: str) -> None:
    state = build_timeline_view_state(_session(mode, "soft"), 0.0, 30.0)
    for slot in SLOTS:
        hard, soft = state.cut_fades[slot]
        assert hard.enabled is soft.enabled is (mode == "stack")


def test_a_placed_layer_fades_by_its_cuts_in_split() -> None:
    session = _session("split", "soft")
    session.layers["layer_2"].placed = True
    layers = _layers()
    apply_layer_visibility(session, layers, CUT_AT)
    assert layers["layer_1"].visibility_level == 0.0
    assert layers["layer_2"].visibility_level == pytest.approx(0.5)
    fades = build_timeline_view_state(session, 0.0, 30.0).cut_fades
    assert not fades["layer_1"][1].enabled and fades["layer_2"][1].enabled


def test_hard_fades_start_at_a_beat_soft_fades_and_glide_at_four() -> None:
    tl = TuningSession(layer_z_order=[]).timeline
    for fades, beats in ((tl.hard_cut_fades, 1.0), (tl.soft_cut_fades, 4.0)):
        assert (fades.fade_unit, fades.fade_in, fades.fade_out) == (
            "beats",
            beats,
            beats,
        )
    assert (tl.glide_unit, tl.glide) == ("beats", 4.0)


def test_only_hard_cut_fades_start_on() -> None:
    tl = TuningSession(layer_z_order=[]).timeline
    assert tl.hard_cut_fades.enabled is True
    assert tl.soft_cut_fades.enabled is False


def test_fades_and_glide_follow_the_song_tempo() -> None:
    session = _session("stack", "soft")
    for fades in (session.timeline.hard_cut_fades, session.timeline.soft_cut_fades):
        fades.fade_unit = "beats"
        fades.fade_in = fades.fade_out = 1.0
    session.song_tempo = SongTempo(beat_sec=0.4, bar_sec=1.6)
    session.timeline.soft_cut_fades.fade_unit = "bars"
    session.timeline.soft_cut_fades.fade_in = 2.0
    hard, soft = clip_fade_groups(session, "layer_1")
    assert (hard.fade_in, hard.fade_out) == pytest.approx((0.4, 0.4))
    assert soft.fade_in == pytest.approx(3.2)
    assert clip_glide_seconds(session) == pytest.approx(1.6)


def test_switching_fade_unit_keeps_both_lengths() -> None:
    session = TuningSession(layer_z_order=[])
    fades = session.timeline.hard_cut_fades
    fades.fade_in = 4.0
    fades.fade_out = 2.0
    step_cut_fade_unit(session, "hard", delta=1)
    assert (fades.fade_unit, fades.fade_in, fades.fade_out) == ("bars", 1.0, 0.5)
    step_cut_fade_unit(session, "hard", delta=1)
    assert (fades.fade_unit, fades.fade_in, fades.fade_out) == ("seconds", 2.0, 1.0)
    assert session.timeline.soft_cut_fades.fade_unit == "beats"


def test_fade_and_glide_steps_follow_their_unit() -> None:
    session = TuningSession(layer_z_order=[])
    tl = session.timeline
    step_cut_fade(session, "soft", "fade_in", forward=False, large=False)
    assert (tl.soft_cut_fades.fade_in, tl.soft_cut_fades.fade_out) == (3.0, 4.0)
    step_glide(session, forward=True, large=False)
    assert tl.glide == 4.0
    step_glide_unit(session, delta=2)
    assert (tl.glide_unit, tl.glide) == ("seconds", 2.0)
    step_glide(session, forward=True, large=True)
    assert tl.glide == 3.0
    set_glide(session, 99.0)
    assert tl.glide == 30.0
