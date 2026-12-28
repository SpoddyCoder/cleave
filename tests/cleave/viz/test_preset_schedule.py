"""What each row shows of its presets, and timer slices as clips."""

from __future__ import annotations

import math
from dataclasses import replace

import pytest

from cleave.viz.clip_selection import ClipSelection
from cleave.preset_list_entry import PresetListEntry
from cleave.timeline import SlotCue, TimelineLane, clip_at, lane_clips
from cleave.viz.clip_presets import CONTINUES_GLYPH
from cleave.viz.preset_schedule import (
    PROJECTM_LABEL,
    RowPresets,
    row_presets,
    strip_presets,
    bake_timer_slices,
    clip_preset_row,
    label_at,
    row_labels,
    timer_first_times,
    timer_slices,
)
from cleave.viz.preset_switching import clip_switch_at
from tests.support.preset_list import entries
from tests.support.viz import make_controls

A, B, C = entries("/p/a.milk", "/p/b.milk", "/p/c.milk")
LANE = TimelineLane(
    baseline=0.0,
    cues=[
        SlotCue(t=5.0, level=0.5, role="lead", cut="soft"),
        SlotCue(t=48.0, level=0.0, cut="hard"),
        SlotCue(t=52.0, level=1.0),
        SlotCue(t=70.0, level=0.6),
        SlotCue(t=95.0, level=0.0),
    ],
)


def _clips(lane=LANE):
    return lane_clips(lane, inherit=1.0, duration_sec=100.0)


@pytest.mark.parametrize("listing", [[A], [A, B], [A, B, C], [A, A, B]])
@pytest.mark.parametrize("period", [5.0, 7.3, 20.0, 300.0])
def test_slices_match_timer_playback(listing, period) -> None:
    slices = timer_slices(_clips(), period, listing)
    for step in range(1000):
        t = step / 10.0 + 0.01
        part = next((s for s in slices if s.start <= t < s.end), None)
        if clip_at(_clips(), t) is None:
            assert part is None
        else:
            expected = listing[math.floor(t / period) % len(listing)]
            assert part is not None and part.entry.file == expected.file


def test_a_clip_opening_inside_a_shown_slice_continues() -> None:
    texts = [
        (lab.start, lab.text)
        for lab in row_labels(
            _clips(), RowPresets("timer", 60.0, (A, B))
        )
    ]
    assert texts == [
        (5.0, "a"),
        (52.0, CONTINUES_GLYPH),
        (60.0, "b"),
        (70.0, CONTINUES_GLYPH),
    ]


def test_a_preset_that_played_another_in_the_gap_is_named_again() -> None:
    lane = TimelineLane(
        baseline=0.0,
        cues=[
            SlotCue(t=0.0, level=1.0),
            SlotCue(t=10.0, level=0.0),
            SlotCue(t=20.0, level=1.0),
        ],
    )
    labels = row_labels(
        _clips(lane), RowPresets("timer", 10.0, (A, B))
    )
    assert labels[1].start == 20.0 and labels[1].text == "a"


@pytest.mark.parametrize(
    ("presets", "first"),
    [
        (RowPresets("off", layer_preset="x.milk"), "x"),
        (RowPresets("projectm", entries=(A,)), PROJECTM_LABEL),
    ],
)
def test_never_and_projectm_name_the_first_clip_only(presets, first) -> None:
    labels = row_labels(_clips(), presets)
    assert [lab.text for lab in labels] == [first, CONTINUES_GLYPH, CONTINUES_GLYPH]


@pytest.mark.parametrize("trigger", ["timer", "projectm"])
def test_an_empty_list_names_nothing(trigger) -> None:
    assert row_labels(_clips(), RowPresets(trigger, 10.0)) == []


@pytest.mark.parametrize("trigger", ["timer", "projectm"])
def test_a_switching_layer_with_an_empty_list_names_its_own_preset(trigger) -> None:
    session = make_controls(("layer_1",)).session
    layer = session.layers["layer_1"]
    layer.preset_switching, layer.preset_switching_trigger = "on", trigger
    assert row_presets(session, "layer_1") == RowPresets(
        layer_preset=layer.playlist.current.name
    )
    layer.preset_list = [A]
    assert row_presets(session, "layer_1").trigger == trigger
    layer.preset_list, layer.preset_switching_trigger = [], "timeline"
    assert row_presets(session, "layer_1").trigger == "timeline"


def test_a_timeline_clip_layer_names_the_preset_it_holds_with_the_timeline_off() -> None:
    session = make_controls(("layer_1",)).session
    layer = session.layers["layer_1"]
    layer.preset_switching, layer.preset_switching_trigger = "on", "timeline"
    copy = PresetListEntry("/proj/presets/a-2.milk", source="/packs/a.milk")
    layer.preset_list = [B, copy]

    # Before the live layer has said what it plays.
    layer.auto_preset_path = None
    assert strip_presets(session, "layer_1") == RowPresets(
        layer_preset=layer.playlist.current.name
    )
    # A project copy reads as the preset it came from.
    layer.auto_preset_path = copy.file
    assert strip_presets(session, "layer_1") == RowPresets(layer_preset="a.milk")
    assert row_labels(_clips(), strip_presets(session, "layer_1"))[0].text == "a"

    session.timeline.enabled = True
    assert strip_presets(session, "layer_1") == row_presets(session, "layer_1")


def test_each_clip_marks_empty_clips_apart_from_continuing_ones() -> None:
    lane = TimelineLane(
        baseline=0.0,
        cues=[
            SlotCue(t=0.0, level=1.0, preset=A),
            SlotCue(t=10.0, level=1.0, anchor=True),
            SlotCue(t=20.0, level=1.0, recast=True),
        ],
    )
    labels = row_labels(_clips(lane), RowPresets("timeline"))
    assert [lab.text for lab in labels] == ["a", CONTINUES_GLYPH, CONTINUES_GLYPH]
    assert [lab.empty for lab in labels] == [False, False, True]
    assert label_at(labels, 25.0) is labels[2]


@pytest.mark.parametrize("period", [5.0, 7.0, 20.0, 47.9, 300.0])
def test_baking_keeps_the_look_and_plays_what_the_timer_played(period) -> None:
    controls = make_controls(("layer_1",), duration_sec=100.0)
    session = controls.session
    layer = session.layers["layer_1"]
    layer.preset_switching = "on"
    layer.preset_switching_trigger = "timer"
    layer.preset_duration = period
    layer.preset_list = [A, B, C]
    session.timeline.enabled = True
    session.timeline.lanes["layer_1"] = replace(LANE, cues=list(LANE.cues))
    bake_timer_slices(session, "layer_1", 100.0)
    layer.preset_switching_trigger = "timeline"
    after = _clips(session.timeline.lanes["layer_1"])
    for step in range(1000):
        t = step / 10.0 + 0.01
        old, new = clip_at(_clips(), t), clip_at(after, t)
        assert (old is None) == (new is None)
        if old is None or new is None:
            continue
        assert (old.level, old.blend, old.role) == (new.level, new.blend, new.role)
        edge = min(t - old.start, old.end - t)
        if edge > 0.6:
            expected = [A, B, C][math.floor(t / period) % 3].file
            assert clip_switch_at(session, "layer_1", t)[1] == expected, t
    assert after[0].cut_in == "soft"
    assert next(c for c in after if c.end == 48.0).cut_out == "hard"


@pytest.mark.parametrize("trigger", ["off", "timer", "projectm", "timeline"])
def test_the_strip_draws_names_and_redraws_when_they_change(trigger, monkeypatch) -> None:
    import pygame

    from cleave.viz.timeline_overlay import TimelineOverlay
    from cleave.viz.timeline_panel_cache import timeline_static_signature
    from cleave.viz.timeline_strip_state import TimelineViewState

    def state(presets: RowPresets) -> TimelineViewState:
        return TimelineViewState(
            layer_z_order=["layer_1"],
            lanes={"layer_1": LANE},
            defaults={"layer_1": 1.0},
            position_sec=0.0,
            duration_sec=100.0,
            focus_row=0,
            monitor_visible={"layer_1": True},
            slot_stems={"layer_1": "drums"},
            presets={"layer_1": presets},
        )

    def signature(presets: RowPresets):
        return timeline_static_signature(
            state(presets), panel_w=800, panel_h=120, visibility=1.0
        )

    base = RowPresets(trigger, 20.0, (A, B), "x.milk")
    for other in (
        replace(base, period=30.0),
        replace(base, entries=(B, A)),
        replace(base, layer_preset="y.milk"),
    ):
        assert signature(base) != signature(other)

    pygame.font.init()
    # The playhead blinks on the pygame clock; hold it so draws compare equal.
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: 0)

    def pixels(presets: RowPresets) -> bytes:
        surface = pygame.Surface((1280, 400), pygame.SRCALPHA)
        TimelineOverlay().draw(surface, state(presets))
        return pygame.image.tobytes(surface, "RGBA")

    unnamed = RowPresets(trigger)
    if trigger != "timeline":
        assert pixels(base) != pixels(unnamed)
    else:
        # These clips hold no preset: the red hooked arrow shows either way.
        assert pixels(base) != pixels(RowPresets("off"))


def test_baking_keeps_presets_in_gaps_as_spares() -> None:
    controls = make_controls(("layer_1",), duration_sec=100.0)
    session = controls.session
    layer = session.layers["layer_1"]
    layer.preset_switching = "on"
    layer.preset_switching_trigger = "timer"
    layer.preset_duration = 10.0
    (D,) = entries("/p/d.milk")
    layer.preset_list = [A, B, C, D]
    session.timeline.enabled = True
    cues = []
    for start in (0.0, 20.0, 40.0):
        cues += [SlotCue(t=start, level=1.0), SlotCue(t=start + 10.0, level=0.0)]
    session.timeline.lanes["layer_1"] = TimelineLane(baseline=0.0, cues=cues)
    bake_timer_slices(session, "layer_1", 100.0)
    assert layer.preset_list == [A, C, A, B, D]


@pytest.mark.parametrize("listing", [[A], [A, A, B], [A, B, C] * 5])
@pytest.mark.parametrize("period", [5.0, 7.3, 20.0, 300.0])
def test_first_times_match_the_timer(listing, period) -> None:
    times = timer_first_times(
        _clips(), period, len(listing), timeline_enabled=True, duration_sec=100.0
    )
    seen: dict[int, float] = {}
    for step in range(10000):
        t = step / 100.0 + 0.005
        if clip_at(_clips(), t) is not None:
            seen.setdefault(math.floor(t / period) % len(listing), t)
    for index, first in enumerate(times):
        assert (first is None) == (index not in seen)
        if first is not None:
            assert first == pytest.approx(seen[index], abs=0.02)


def test_first_times_ignore_clips_while_the_timeline_is_off() -> None:
    assert timer_first_times(
        _clips(), 40.0, 4, timeline_enabled=False, duration_sec=100.0
    ) == (0.0, 40.0, 80.0, None)
    assert (
        timer_first_times(_clips(), 5.0, 0, timeline_enabled=True, duration_sec=9.0)
        == ()
    )


def _clip_layer(trigger: str, listing=(A, B)):
    """One layer with clips at 0-10 s and 20-50 s, switching on *trigger*."""
    controls = make_controls(("layer_1",), duration_sec=100.0)
    session = controls.session
    layer = session.layers["layer_1"]
    if trigger == "off":
        layer.preset_switching = "off"
    else:
        layer.preset_switching = "on"
        layer.preset_switching_trigger = trigger
    layer.preset_duration = 30.0
    layer.preset_list = list(listing)
    session.timeline.enabled = True
    session.timeline.lanes["layer_1"] = TimelineLane(
        baseline=0.0,
        cues=[
            SlotCue(t=0.0, level=1.0),
            SlotCue(t=10.0, level=0.0),
            SlotCue(t=20.0, level=1.0),
            SlotCue(t=50.0, level=0.0),
        ],
    )
    return controls


def _clip_row(controls, start: float):
    clips = lane_clips(
        controls.session.timeline.lanes["layer_1"], inherit=0.0, duration_sec=100.0
    )
    clip = next(c for c in clips if c.start == start)
    return clip_preset_row(controls.session, "layer_1", clips, clip)


def test_clip_row_on_projectm_says_projectm_decides() -> None:
    row = _clip_row(_clip_layer("projectm"), 0.0)
    assert (row.text, row.position, row.file) == (PROJECTM_LABEL, "list of 2", None)
    assert not row.browsable


def test_clip_row_on_a_timer_names_the_preset_at_the_clip_start() -> None:
    controls = _clip_layer("timer")
    first = _clip_row(controls, 0.0)
    assert (first.text, first.position, first.list_index) == ("a", "1/2", 0)
    # 20-50 s crosses the 30 s change: it opens on A and moves on to B.
    second = _clip_row(controls, 20.0)
    assert second.list_index == 0 and second.text == f"{CONTINUES_GLYPH} a"
    assert second.file == A.file and second.browsable


def test_clip_row_with_switching_off_names_the_layer_preset() -> None:
    controls = _clip_layer("off")
    current = controls.session.layers["layer_1"].playlist.current
    assert current is not None
    row = _clip_row(controls, 20.0)
    assert row.trigger == "off" and row.file == current and row.browsable
    assert row.position == ""


def test_browsing_a_clip_preset_follows_the_trigger(monkeypatch) -> None:
    opened = []
    for trigger, expected in (
        ("off", ("layer_1", None)),
        ("timer", ("layer_1", 0)),
        ("projectm", None),
    ):
        controls = _clip_layer(trigger)
        controls.session.timeline.clip_selection = ClipSelection.only("layer_1", 0.0)
        monkeypatch.setattr(
            controls.preset_browser,
            "open",
            lambda slot, replace_index=None, **_k: opened.append((slot, replace_index)),
        )
        controls.browse_clip_preset("layer_1")
        if expected is None:
            assert opened == []
        else:
            assert opened.pop() == expected


def test_browsing_a_projectm_clip_preset_opens_the_milkdrop_preset_page() -> None:
    from cleave.viz.navigator import LAYER_PAGE_MILKDROP_PRESET, layer_page_node_id

    controls = _clip_layer("projectm")
    controls.session.timeline.clip_selection = ClipSelection.only("layer_1", 0.0)
    controls.browse_clip_preset("layer_1")
    assert controls.shell_focus.selected_id == layer_page_node_id(
        "layer_1", LAYER_PAGE_MILKDROP_PRESET
    )
