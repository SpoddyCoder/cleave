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
)
from cleave.viz.layer import StemLayer
from cleave.viz.layer_visibility import (
    VisibilityOwner,
    apply_layer_visibility,
    effective_layer_enabled,
    layer_visibility_owner,
    stem_presence_applies,
    stem_presence_fades,
    strip_lanes,
)
from cleave.viz.material_icons import (
    POWER_GLYPH,
    STEM_OWNED_GLYPH,
    TIMELINE_OWNED_GLYPH,
)
from cleave.viz.navigator import (
    TOGGLE_ENABLED,
    NavToggle,
    PageStatus,
    PageToggle,
    build_navigator,
    layer_node_id,
    live_layer_toggle,
)
from cleave.viz.shell_inspector_title import page_toggle_buttons, page_toggle_tooltip
from cleave.viz.shell_navigator import (
    navigator_toggle_color,
    navigator_toggle_edge,
    navigator_toggle_fill,
    navigator_toggle_glyph,
    navigator_toggle_tooltip,
)
from cleave.viz.theme import palette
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


def _enabled_toggle(session: TuningSession, slot: str) -> NavToggle:
    nodes = build_navigator(session, {"layers"})
    node = next(n for n in nodes if n.id == layer_node_id(slot))
    return next(t for t in node.toggles if t.id == TOGGLE_ENABLED)


def test_owner_is_the_stem_the_timeline_or_nothing() -> None:
    session = _session()
    assert layer_visibility_owner(session, "layer_3") is VisibilityOwner.STEMS
    session.layers["layer_1"].enabled = False
    assert layer_visibility_owner(session, "layer_1") is None
    session.timeline.enabled = True
    assert layer_visibility_owner(session, "layer_1") is VisibilityOwner.TIMELINE
    session.solo_slot = "layer_2"
    assert layer_visibility_owner(session, "layer_3") is None
    session.solo_slot = None
    session.timeline.enabled = False
    session.layout.auto_visibility = False
    assert layer_visibility_owner(session, "layer_3") is None


def test_stem_owned_switch_shows_whether_the_layer_shows() -> None:
    session = _session()
    owned = _enabled_toggle(session, "layer_3")
    assert owned.owner is VisibilityOwner.STEMS
    assert navigator_toggle_glyph(owned) == STEM_OWNED_GLYPH
    hidden = live_layer_toggle(owned, False)
    showing = live_layer_toggle(owned, True)
    assert navigator_toggle_fill(hidden) == palette().nav_off_bg
    assert navigator_toggle_edge(hidden) == palette().nav_off_edge
    assert navigator_toggle_color(hidden) == palette().off_control_text
    assert navigator_toggle_edge(showing) is None
    (title,) = page_toggle_buttons(
        (PageToggle(hidden, "layer:layer_3", "3 Vocals"),), PageStatus()
    )
    assert (title.fill, title.edge) == (palette().nav_off_bg, palette().nav_off_edge)
    assert navigator_toggle_fill(showing) == palette().nav_on_bg
    assert navigator_toggle_tooltip(hidden).startswith("Hidden while its stem is quiet")
    assert navigator_toggle_tooltip(showing).startswith("Shows while its stem plays")


def test_timeline_owned_switch_names_the_timeline() -> None:
    session = _session(timeline=True)
    owned = _enabled_toggle(session, "layer_1")
    assert owned.owner is VisibilityOwner.TIMELINE
    assert navigator_toggle_glyph(owned) == TIMELINE_OWNED_GLYPH
    assert navigator_toggle_tooltip(live_layer_toggle(owned, False)) == (
        "The timeline decides when this layer shows: hidden at the playhead"
    )


def test_overridden_switch_says_the_layer_is_taken_over() -> None:
    session = _session(timeline=True)
    session.timeline.override_slots.add("layer_1")
    owned = _enabled_toggle(session, "layer_1")
    for active, now in ((True, "showing"), (False, "hidden")):
        toggle = live_layer_toggle(owned, active)
        assert navigator_toggle_tooltip(toggle) == f"Taken over from the timeline: {now}"
    session.timeline.recording = True
    session.timeline.record_baseline["layer_1"] = 1.0
    assert _enabled_toggle(session, "layer_1").detail == ""


@pytest.mark.parametrize("timeline", (False, True))
def test_switch_names_the_solo_that_hides_the_layer(timeline: bool) -> None:
    session = _session(timeline=timeline)
    session.solo_slot = "layer_2"
    hidden = _enabled_toggle(session, "layer_1")
    suffix = "" if timeline else ". Click to turn off"
    assert navigator_toggle_tooltip(hidden) == f"Hidden while 2 Bass is soloed{suffix}"
    title = page_toggle_tooltip(PageToggle(hidden, "layer:layer_1", "1 Drums"), PageStatus())
    assert title.startswith("Hidden while 2 Bass is soloed")
    assert _enabled_toggle(session, "layer_2").detail == ""
    session.layers["layer_1"].enabled = False
    assert bool(_enabled_toggle(session, "layer_1").detail) is timeline


def test_switch_the_user_owns_keeps_its_power_icon() -> None:
    session = _session()
    session.layout.auto_visibility = False
    toggle = _enabled_toggle(session, "layer_3")
    assert toggle.owner is None
    assert navigator_toggle_glyph(toggle) == POWER_GLYPH
    assert live_layer_toggle(toggle, False) is toggle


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
        strip_lanes(session)[slot].lane, inherit=1.0, duration_sec=SONG_SEC
    )
    return [(clip.start, clip.end) for clip in clips]


def test_strip_shows_the_rows_own_clips_with_the_timeline_on() -> None:
    session = _session(timeline=True)
    own = TimelineLane(baseline=0.0, cues=[])
    session.timeline.lanes["layer_3"] = own
    row = strip_lanes(session)["layer_3"]
    assert row.lane == own
    assert row.derived is False


def test_strip_shows_where_each_stem_plays_with_the_timeline_off() -> None:
    session = _session()
    # Stored clips wait out of sight.
    session.timeline.lanes["layer_3"] = TimelineLane(baseline=0.0, cues=[])
    assert _strip_spans(session, "layer_3") == [(VOCALS_IN_AT, SONG_SEC)]
    assert _strip_spans(session, "layer_1") == [(0.0, SONG_SEC)]
    assert all(row.derived for row in strip_lanes(session).values())


@pytest.mark.parametrize("missing", ("analysis", "auto_visibility"))
def test_strip_shows_the_whole_song_when_nothing_follows_stems(missing: str) -> None:
    session = _session()
    if missing == "analysis":
        session.signals = None
    else:
        session.layout.auto_visibility = False
    assert _strip_spans(session, "layer_3") == [(0.0, SONG_SEC)]
    assert strip_lanes(session)["layer_3"].derived is True


def test_strip_gives_an_off_layer_its_stem_alone() -> None:
    session = _session()
    before = strip_lanes(session)
    session.layers["layer_3"].enabled = False
    assert _strip_spans(session, "layer_3") == [(VOCALS_IN_AT, SONG_SEC)]
    # The layers left on play throughout, so nothing has to fill the dark.
    after = strip_lanes(session)
    assert all(after[slot] == before[slot] for slot in ("layer_1", "layer_2", "layer_4"))


def test_strip_with_every_layer_off_still_has_its_stem_clips() -> None:
    session = _session()
    for layer in session.layers.values():
        layer.enabled = False
    assert _strip_spans(session, "layer_3") == [(VOCALS_IN_AT, SONG_SEC)]


def test_solo_changes_no_strip_lane() -> None:
    session = _session()
    before = strip_lanes(session)
    session.solo_slot = "layer_1"
    assert strip_lanes(session) == before


def test_strip_lanes_are_not_rebuilt_each_frame() -> None:
    session = _session()
    session.layers["layer_1"].enabled = False
    first = strip_lanes(session)
    second = strip_lanes(session)
    assert all(first[slot].lane is second[slot].lane for slot in first)


@pytest.mark.parametrize("mode", ("stack", "split"))
def test_strip_level_is_the_level_on_the_picture(mode: str) -> None:
    session = _session(mode=mode)
    layers = _layers()
    rows = strip_lanes(session)
    for step in range(int(SONG_SEC * 10)):
        t_sec = step / 10 + 0.05
        apply_layer_visibility(session, layers, t_sec)
        for slot, layer in layers.items():
            fades = stem_presence_fades(session, slot)
            points = lane_level_breakpoints(
                rows[slot].lane,
                inherit=1.0,
                hard_cut_fades=fades,
                soft_cut_fades=fades,
                duration_sec=SONG_SEC,
            )
            assert lane_level_envelope(t_sec, points) == pytest.approx(
                layer.visibility_level
            ), (slot, t_sec)
