"""Layers that follow their stems: visibility, fades, wipes, and overrides."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from cleave.config_schema.layers import DEFAULT_LAYER_SLOTS
from cleave.preset_playlist import PresetPlaylist
from cleave.song_tempo import SongTempo
from cleave.timeline import (
    TimelineLane,
    lane_clips,
    lane_level_breakpoints,
    lane_level_envelope,
    whole_song_lane,
)
from cleave.viz.layer import StemLayer
from cleave.viz.clip_fades import clip_fade_groups
from cleave.viz.layer_visibility import (
    apply_layer_visibility,
    effective_layer_enabled,
)
from cleave.viz.material_icons import POWER_GLYPH
from cleave.viz.navigator import (
    TOGGLE_ENABLED,
    NavToggle,
    PageStatus,
    PageToggle,
    build_navigator,
    layer_node_id,
)
from cleave.viz.shell_inspector_title import page_toggle_tooltip
from cleave.viz.shell_navigator import (
    navigator_toggle_glyph,
    navigator_toggle_tooltip,
)
from cleave.viz.mixer_controls import mixer_channel_state
from cleave.viz.on_screen import layer_on_screen
from cleave.viz.row_lanes import RowLane, give_own_clips, row_lanes
from cleave.viz.session import LayerRuntime, TimelineRuntime, TuningSession
from tests.support.config import TEST_LAYER_STEMS
from tests.support.stem_signals import BAR_SEC, bar_signals

ON, OFF = 1.0, 0.0
# layer_1 drums, layer_2 bass, layer_3 vocals, layer_4 other.
VOCALS_IN_AT = 2 * BAR_SEC
DURATION = 6 * BAR_SEC


def _playlist(name: str) -> PresetPlaylist:
    current_dir = Path(f"/tmp/presets/{name}")
    paths = (current_dir / "a.milk",)
    return PresetPlaylist(current_dir=current_dir, paths=paths, index=0)


def _session(*, mode: str = "stack", follow: bool = True) -> TuningSession:
    session = TuningSession(
        layer_z_order=list(DEFAULT_LAYER_SLOTS),
        timeline=TimelineRuntime(
            lanes={}
            if follow
            else {slot: whole_song_lane() for slot in DEFAULT_LAYER_SLOTS}
        ),
        layers={
            slot: LayerRuntime(
                playlist=_playlist(slot),
                browse_floor=Path(f"/tmp/presets/{slot}"),
                stem=TEST_LAYER_STEMS[slot],
                enabled=True,
                follow_stem=follow,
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
    session.timeline.stem_hold_bars = 1
    fades = session.timeline.hard_cut_fades
    fades.fade_unit = "bars"
    fades.fade_in = fades.fade_out = 1.0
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


def test_stack_fades_in_over_the_hard_cut_fade_and_lands_on_the_bar() -> None:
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


def test_default_fades_last_a_beat_into_and_out_of_the_change() -> None:
    session = _session()
    session.timeline.hard_cut_fades = TimelineRuntime().hard_cut_fades
    # The transition is the split's alone.
    session.layout.transition = 4.0
    session.signals = bar_signals(
        {
            "drums": [ON] * 6,
            "bass": [ON] * 6,
            "vocals": [OFF, OFF, ON, ON, OFF, OFF],
            "other": [ON] * 6,
        }
    )
    layers = _layers()
    beat = BAR_SEC / 4
    out_at = 4 * BAR_SEC
    for t_sec, level in (
        (VOCALS_IN_AT - beat - 0.01, 0.0),
        (VOCALS_IN_AT - beat / 2, 0.5),
        (VOCALS_IN_AT, 1.0),
        (out_at - 0.01, 1.0),
        (out_at + beat / 2, 0.5),
        (out_at + beat + 0.01, 0.0),
    ):
        apply_layer_visibility(session, layers, t_sec)
        assert layers["layer_3"].visibility_level == pytest.approx(level), t_sec


def test_hard_cut_fades_off_steps_a_stems_clips() -> None:
    session = _session()
    session.timeline.hard_cut_fades.enabled = False
    layers = _layers()
    apply_layer_visibility(session, layers, VOCALS_IN_AT - 0.01)
    assert layers["layer_3"].visibility_level == 0.0
    apply_layer_visibility(session, layers, VOCALS_IN_AT + 0.01)
    assert layers["layer_3"].visibility_level == 1.0


def test_split_steps_on_the_bar_for_the_regions_wipe() -> None:
    session = _session(mode="split")
    layers = _layers()
    vocals = layers["layer_3"]

    apply_layer_visibility(session, layers, VOCALS_IN_AT - 0.1)
    assert vocals.fbo.enabled is False
    apply_layer_visibility(session, layers, VOCALS_IN_AT + 0.01)
    assert vocals.fbo.enabled is True
    assert vocals.visibility_level == pytest.approx(1.0)


def test_effective_enabled_and_on_screen_follow_the_stem() -> None:
    session = _session()
    assert effective_layer_enabled(session, "layer_3", 0.5) is False
    assert effective_layer_enabled(session, "layer_3", VOCALS_IN_AT + 0.5) is True
    assert layer_on_screen(session, "layer_3", 0.5, DURATION).text == (
        "no: next clip at 0:04"
    )
    assert layer_on_screen(session, "layer_1", 0.5, DURATION).showing


def test_a_row_with_its_own_clips_ignores_its_stem() -> None:
    session = _session()
    give_own_clips(session, "layer_3", whole_song_lane())
    assert effective_layer_enabled(session, "layer_3", 0.5) is True
    assert layer_on_screen(session, "layer_3", 0.5, DURATION).showing


def test_mute_and_solo_still_win() -> None:
    session = _session()
    session.layers["layer_1"].enabled = False
    assert effective_layer_enabled(session, "layer_1", VOCALS_IN_AT + 0.5) is False

    session.solo_slot = "layer_3"
    assert effective_layer_enabled(session, "layer_3", 0.5) is True
    assert effective_layer_enabled(session, "layer_2", 0.5) is False


def test_no_analysis_plays_the_whole_song() -> None:
    session = _session()
    session.signals = None
    assert effective_layer_enabled(session, "layer_3", 0.5) is True


def test_any_time_changes_without_waiting_for_the_bar() -> None:
    session = _session(mode="split")
    session.signals.stems["vocals"]["rms"][:] = 0.0
    session.signals.stems["vocals"]["rms"][25:] = 1.0  # vocals from 2.5 s
    session.timeline.stem_snap = "any"
    session.timeline.stem_hold_sec = 0.5
    assert effective_layer_enabled(session, "layer_3", 2.4) is False
    assert effective_layer_enabled(session, "layer_3", 2.6) is True


def _enabled_toggle(session: TuningSession, slot: str) -> NavToggle:
    nodes = build_navigator(session, {"layers"})
    node = next(n for n in nodes if n.id == layer_node_id(slot))
    return next(t for t in node.toggles if t.id == TOGGLE_ENABLED)


@pytest.mark.parametrize("follow", (False, True))
def test_switch_names_the_solo_that_hides_the_layer(follow: bool) -> None:
    session = _session(follow=follow)
    session.solo_slot = "layer_2"
    hidden = _enabled_toggle(session, "layer_1")
    assert navigator_toggle_tooltip(hidden) == "Hidden while VIZ 2: Bass is soloed. Click to turn off"
    title = page_toggle_tooltip(PageToggle(hidden, "layer:layer_1", "VIZ 1: Drums"), PageStatus())
    assert title.startswith("Hidden while VIZ 2: Bass is soloed")
    assert _enabled_toggle(session, "layer_2").detail == ""
    session.layers["layer_1"].enabled = False
    assert _enabled_toggle(session, "layer_1").detail == ""


@pytest.mark.parametrize("follow", (False, True))
def test_the_switch_is_one_power_icon_lit_by_the_layers_own_switch(follow: bool) -> None:
    session = _session(follow=follow)
    # Vocals are quiet at the start, which does not dim their switch.
    toggle = _enabled_toggle(session, "layer_3")
    assert toggle == NavToggle(TOGGLE_ENABLED, True)
    assert navigator_toggle_glyph(toggle) == POWER_GLYPH
    session.layers["layer_3"].enabled = False
    assert _enabled_toggle(session, "layer_3") == NavToggle(TOGGLE_ENABLED, False)


def test_audition_shows_a_layer_whose_stem_is_out() -> None:
    from cleave.viz.session import LayerAudition

    session = _session()
    layers = _layers()
    session.audition = LayerAudition("layer_3")
    apply_layer_visibility(session, layers, 0.5)
    assert layers["layer_3"].visibility_level == pytest.approx(1.0)
    assert [slot for slot, layer in layers.items() if layer.fbo.enabled] == ["layer_3"]


SONG_SEC = 6 * BAR_SEC


def _strip_spans(session: TuningSession, slot: str) -> list[tuple[float, float]]:
    clips = lane_clips(
        row_lanes(session)[slot].lane, duration_sec=SONG_SEC
    )
    return [(clip.start, clip.end) for clip in clips]


def test_a_row_has_its_own_clips_or_its_stems() -> None:
    session = _session()
    own = TimelineLane(baseline=0.0, cues=[])
    before = row_lanes(session)
    assert _strip_spans(session, "layer_3") == [(VOCALS_IN_AT, SONG_SEC)]
    assert _strip_spans(session, "layer_1") == [(0.0, SONG_SEC)]
    assert all(row.derived for row in before.values())
    give_own_clips(session, "layer_2", own)
    after = row_lanes(session)
    assert after.pop("layer_2") == RowLane(own, derived=False)
    del before["layer_2"]
    assert after == before


@pytest.mark.parametrize("mode", ("stack", "split"))
def test_giving_a_row_its_own_clips_moves_no_other_row(mode: str) -> None:
    session = _session(mode=mode)
    # The bass alone fills the quiet at the start.
    session.signals = bar_signals(
        {
            "drums": [OFF, OFF, ON, ON, ON, ON],
            "bass": [ON, ON, OFF, OFF, OFF, OFF],
            "vocals": [OFF, OFF, ON, ON, OFF, OFF],
            "other": [OFF, OFF, OFF, ON, ON, ON],
        }
    )
    before = row_lanes(session)
    for slot in DEFAULT_LAYER_SLOTS:
        changed = _session(mode=mode)
        changed.signals = session.signals
        give_own_clips(changed, slot, TimelineLane(baseline=0.0, cues=[]))
        after = row_lanes(changed)
        assert all(after[other] == before[other] for other in before if other != slot)


@pytest.mark.parametrize("missing", ("analysis", "a stem of its own"))
def test_a_row_with_no_stem_to_follow_is_one_clip(missing: str) -> None:
    session = _session()
    if missing == "analysis":
        session.signals = None
    else:
        session.layers["layer_3"].stem = "full_mix"
    assert _strip_spans(session, "layer_3") == [(0.0, SONG_SEC)]
    assert row_lanes(session)["layer_3"].derived is True


def test_strip_gives_an_off_layer_its_stem_alone() -> None:
    session = _session()
    before = row_lanes(session)
    session.layers["layer_3"].enabled = False
    assert _strip_spans(session, "layer_3") == [(VOCALS_IN_AT, SONG_SEC)]
    # The layers left on play throughout, so nothing has to fill the dark.
    after = row_lanes(session)
    assert all(after[slot] == before[slot] for slot in ("layer_1", "layer_2", "layer_4"))


def test_strip_with_every_layer_off_still_has_its_stem_clips() -> None:
    session = _session()
    for layer in session.layers.values():
        layer.enabled = False
    assert _strip_spans(session, "layer_3") == [(VOCALS_IN_AT, SONG_SEC)]


def test_solo_changes_no_strip_lane() -> None:
    session = _session()
    before = row_lanes(session)
    session.solo_slot = "layer_1"
    assert row_lanes(session) == before


def test_row_lanes_are_not_rebuilt_each_frame() -> None:
    session = _session()
    session.layers["layer_1"].enabled = False
    first = row_lanes(session)
    second = row_lanes(session)
    assert all(first[slot].lane is second[slot].lane for slot in first)


@pytest.mark.parametrize("mode", ("stack", "split"))
def test_strip_level_is_the_level_on_the_picture(mode: str) -> None:
    session = _session(mode=mode)
    layers = _layers()
    rows = row_lanes(session)
    for step in range(int(SONG_SEC * 10)):
        t_sec = step / 10 + 0.05
        apply_layer_visibility(session, layers, t_sec)
        for slot, layer in layers.items():
            hard, soft = clip_fade_groups(session, slot)
            points = lane_level_breakpoints(
                rows[slot].lane,
                hard_cut_fades=hard,
                soft_cut_fades=soft,
                duration_sec=SONG_SEC,
            )
            assert lane_level_envelope(t_sec, points) == pytest.approx(
                layer.visibility_level
            ), (slot, t_sec)
