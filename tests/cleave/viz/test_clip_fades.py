"""Timeline clip fades: played in stack, replaced by the Regions wipe in split."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from cleave.preset_list_entry import PresetListEntry
from cleave.preset_playlist import PresetPlaylist
from cleave.split_transition import SplitTransitionTracker
from cleave.timeline import SlotCue, TimelineLane
from cleave.viz.layer import StemLayer
from cleave.viz.layer_visibility import apply_layer_visibility, build_timeline_view_state
from cleave.viz.preset_switching import clip_switch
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
    session = _session("stack", "soft")
    layers = _layers()
    apply_layer_visibility(session, layers, CUT_AT - FADE / 2)
    assert layers["layer_2"].visibility_level == pytest.approx(0.5)
    apply_layer_visibility(session, layers, CUT_AT + FADE / 2)
    assert layers["layer_1"].visibility_level == pytest.approx(0.5)


@pytest.mark.parametrize(("mode", "starts"), [("split", CUT_AT), ("stack", CUT_AT - FADE)])
def test_clip_preset_starts_as_its_layer_starts_to_show(mode: str, starts: float) -> None:
    session = _session(mode, "soft")
    assert clip_switch(session, "layer_2", CUT_AT).trigger == pytest.approx(starts)


@pytest.mark.parametrize("mode", ["split", "stack"])
def test_strip_draws_fades_only_in_stack(mode: str) -> None:
    state = build_timeline_view_state(_session(mode, "soft"), 0.0, 30.0)
    assert state.soft_cut_fades.enabled is (mode == "stack")
    assert state.hard_cut_fades.enabled is (mode == "stack")
