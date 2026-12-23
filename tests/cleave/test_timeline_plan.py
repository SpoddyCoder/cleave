"""The layers-mode planner: section shapes, intensity, weaving, and preset changes."""

from __future__ import annotations

import random
from itertools import product

import numpy as np
import pytest

from cleave.signals import Signals
from cleave.song_markers import SongMarker, resolve_sections, section_at
from cleave.timeline import lane_clips, lane_level_at, switching_clips
from cleave.timeline_presets.lanes import compose_stack_timeline
from cleave.timeline_presets.plan import song_phrase_starts
from cleave.timeline_presets.song_activity import SongActivity
from cleave.timeline_presets.shapes import (
    LEVELS,
    layer_bounds,
    level_ranges,
    quantize,
    section_parts,
)

_DUR = 240.0
_BARS = [0.4 + 2.0 * i for i in range(120)]
_MARKERS = [
    SongMarker(16.4, "intro", "calm"),
    SongMarker(32.4, "verse"),
    SongMarker(64.4, "build", "calm"),
    SongMarker(80.4, "build"),
    SongMarker(96.4, "build", "intense"),
    SongMarker(112.4, "drop", "very intense"),
    SongMarker(144.4, "verse", "very calm"),
    SongMarker(160.4, "chorus", "intense"),
    SongMarker(192.4, "breakdown"),
    SongMarker(208.4, "outro"),
    SongMarker(224.4, "outro", "calm"),
]
_STEMS = ("drums", "bass", "vocals", "other")


def _signals() -> Signals:
    rate = 50.0
    t = np.arange(0.0, _DUR, 1.0 / rate)
    loud = 0.3 + 0.6 * ((t > 100) & (t < 200))
    wobble = 0.5 + 0.5 * np.sin(t / 7.0)
    return Signals(
        sample_rate_hz=rate,
        duration_sec=_DUR,
        path=__import__("pathlib").Path("."),
        stems={
            "drums": {"onset_strength": loud * wobble},
            "bass": {"rms": loud * (1.0 - wobble) + 0.05},
            "vocals": {"rms": 0.4 * wobble + 0.1},
            "other": {"rms": loud},
            "full_mix": {"rms": loud, "onset_strength": loud * 0.8},
        },
    )


_SIGNALS = _signals()


def _lanes(seed=1, n=4, density=0, conductor=True, markers=_MARKERS, bars=_BARS):
    slots = [f"layer_{i + 1}" for i in range(n)]
    kwargs: dict = {"bar_times": bars, "song_markers": markers, "density_bias": density}
    if conductor:
        kwargs["signals"] = _SIGNALS
        kwargs["slot_stems"] = {s: _STEMS[i % 4] for i, s in enumerate(slots)}
    return slots, compose_stack_timeline(slots, _DUR, random.Random(seed), **kwargs)


def _spans(lanes, slots):
    times = sorted({0.0} | {c.t for lane in lanes.values() for c in lane.cues})
    for a, b in zip(times, [*times[1:], _DUR]):
        levels = {s: lane_level_at(lanes[s], a, inherit=0.0) for s in slots}
        yield a, b, levels


_CASES = list(product(range(6), (1, 2, 4, 6, 8), (-2, 0, 2), (False, True)))


@pytest.mark.parametrize("seed,n,density,conductor", _CASES)
def test_brightness_rules(seed, n, density, conductor) -> None:
    slots, lanes = _lanes(seed, n, density, conductor)
    sections = resolve_sections(_MARKERS, _DUR)
    over = 0.0
    for a, b, levels in _spans(lanes, slots):
        on = sorted((v for v in levels.values() if v > 0), reverse=True)
        section = section_at(sections, 0.5 * (a + b))
        assert on, ("nothing on", a)
        # Never the whole stack of four flat out.
        assert sum(v >= 0.999 for v in on) < 4, (a, on)
        if section.intensity in ("normal", "intense", "very intense") and len(on) <= 2:
            # One or two layers: the brightest is at full.
            assert on[0] >= 0.999, (a, section, on)
        lo, hi = layer_bounds(section.intensity, n)
        # A swap may overlap by a bar or two.
        over = over + (b - a) if not lo <= len(on) <= hi else 0.0
        assert over <= 4.5, (a, section, on)


@pytest.mark.parametrize("seed,n", list(product(range(6), (2, 4, 8))))
def test_layers_never_rise_together_away_from_markers(seed, n) -> None:
    slots, lanes = _lanes(seed, n)
    markers = {0.0} | {m.time for m in _MARKERS}
    activity = SongActivity.build(_SIGNALS, _STEMS, _BARS)
    assert activity is not None
    entrances = [e.t for e in activity.events if e.kind == "enter"]
    times = sorted({c.t for lane in lanes.values() for c in lane.cues})
    for t in times:
        rising = [
            s
            for s in slots
            if lane_level_at(lanes[s], t, inherit=0.0)
            > lane_level_at(lanes[s], t - 1e-4, inherit=0.0) + 1e-6
        ]
        # Stems that come in within a bar of each other bring their layers in together.
        entering = sum(abs(e - t) <= 2.1 for e in entrances)
        assert len(rising) <= max(1, entering) or t in markers, (t, rising)


@pytest.mark.parametrize("seed,n", list(product(range(6), (1, 2, 4, 8))))
def test_held_layers_change_presets(seed, n) -> None:
    slots, lanes = _lanes(seed, n)
    for slot in slots:
        lane = lanes[slot]
        starts = sorted(
            {c.t for c in lane.cues if c.recast}
            | {c.start for c in switching_clips(lane_clips(lane, inherit=0.0, duration_sec=_DUR))}
        )
        for a, b in zip(starts, starts[1:]):
            held = lane_level_at(lane, a, inherit=0.0) > 0 and all(
                c.level > 0 for c in lane.cues if a < c.t < b
            )
            if held:
                assert b - a <= 48.0, (slot, a, b)
    # Every marker inside a song changes at least one held layer's preset.
    if n > 1:
        recasts = {round(c.t, 6) for lane in lanes.values() for c in lane.cues if c.recast}
        entries = {
            round(clip.start, 6)
            for lane in lanes.values()
            for clip in switching_clips(lane_clips(lane, inherit=0.0, duration_sec=_DUR))
        }
        for marker in _MARKERS:
            assert round(marker.time, 6) in recasts | entries, marker


def test_a_build_rises_across_its_whole_run() -> None:
    slots, lanes = _lanes(3, 4, conductor=False)

    def weight(t: float) -> float:
        return sum(lane_level_at(lanes[s], t, inherit=0.0) for s in slots)

    # Calm, then normal, then intense: lighter in the calm part, fullest at the end.
    assert weight(70.0) < weight(90.0) < weight(110.0)
    assert sum(lane_level_at(lanes[s], 111.0, inherit=0.0) > 0 for s in slots) == 4


def test_runs_join_back_to_back_markers() -> None:
    parts = section_parts(resolve_sections(_MARKERS, _DUR))
    builds = [p for p in parts if p.section.section_type == "build"]
    assert [p.first for p in builds] == [True, False, False]
    assert {(p.run_start, p.run_end) for p in builds} == {(64.4, 112.4)}
    plain = [p for p in parts if p.section.section_type == "standard"]
    assert all(p.first for p in plain)


def test_the_opening_is_arranged_like_any_plain_section() -> None:
    slots, lanes = _lanes(2, 4)
    counts = {
        sum(lane_level_at(lanes[s], t, inherit=0.0) > 0 for s in slots)
        for t in (1.0, 8.0, 15.0)
    }
    assert max(counts) >= 2


def test_same_seed_same_timeline() -> None:
    assert _lanes(5)[1] == _lanes(5)[1]


@pytest.mark.parametrize("markers,bars", [([], _BARS), (_MARKERS, []), ([], [])])
def test_without_markers_or_bars(markers, bars) -> None:
    slots, lanes = _lanes(1, 4, markers=markers, bars=bars)
    for a, b, levels in _spans(lanes, slots):
        assert any(v > 0 for v in levels.values()), a


@pytest.mark.parametrize("conductor", [False, True])
def test_layers_keep_their_blends(conductor) -> None:
    _slots, lanes = _lanes(1, 4, conductor=conductor)
    cues = [c for lane in lanes.values() for c in lane.cues]
    assert all(c.blend is None for c in cues)
    assert any(c.role is not None for c in cues) == conductor


def test_conductor_casts_one_lead_and_accents_a_chorus() -> None:
    slots, lanes = _lanes(1, 4)
    for a, _b, levels in _spans(lanes, slots):
        roles = [
            c.role
            for s in slots
            if levels[s] > 0
            for c in [max((c for c in lanes[s].cues if c.t <= a), key=lambda c: c.t)]
        ]
        assert roles.count("lead") <= 1, (a, roles)
    accents = [c.t for lane in lanes.values() for c in lane.cues if c.role == "accent"]
    assert any(abs(t - 160.4) < 1e-6 or abs(t - 112.4) < 1e-6 for t in accents)


def test_level_tables_match_their_layer_bounds() -> None:
    for intensity, table in LEVELS.items():
        for count, ranges in table.items():
            assert len(ranges) == count
            assert all(0.0 < lo <= hi <= 1.0 for lo, hi in ranges)
            assert [hi for _lo, hi in ranges] == sorted((hi for _lo, hi in ranges), reverse=True)
        lo, hi = layer_bounds(intensity, 4)
        assert min(table) <= lo and hi <= max(table)
    # A count a table lacks takes its nearest, with extra ranks below it.
    assert len(level_ranges("calm", 4)) == 4
    assert level_ranges("intense", 1) == ((1.0, 1.0),)
    assert quantize(0.62) == pytest.approx(0.6)
    assert quantize(0.0) == pytest.approx(0.05)


def test_an_unused_layer_is_off_not_inherited() -> None:
    _slots, lanes = _lanes(1, 8, markers=[SongMarker(0.0, "intro", "very calm")])
    assert all(lane.baseline == 0.0 for lane in lanes.values())


def test_conductor_never_shows_a_silent_stem() -> None:
    """A late-entering vocal stays off until it plays, even in a one-layer intro."""
    signals = _signals()
    signals.stems["vocals"]["rms"] = np.where(
        np.arange(0.0, _DUR, 1.0 / signals.sample_rate_hz) < 100.0, 0.0, 0.5
    )
    markers = [SongMarker(0.0, "intro", "very calm"), *_MARKERS]
    slots = [f"layer_{i + 1}" for i in range(4)]
    stems = {s: _STEMS[i] for i, s in enumerate(slots)}
    for seed in range(12):
        lanes = compose_stack_timeline(
            slots,
            _DUR,
            random.Random(seed),
            bar_times=_BARS,
            song_markers=markers,
            signals=signals,
            slot_stems=stems,
        )
        for a, _b, levels in _spans(lanes, slots):
            if a < 90.0:
                assert levels["layer_3"] == 0.0, (seed, a)


def test_song_phrase_starts_follow_each_section_type() -> None:
    parts = section_parts(resolve_sections(_MARKERS, _DUR))
    starts = [round(t, 1) for t in song_phrase_starts(parts, _BARS, _DUR)]
    # Every marker starts a phrase.
    assert {m.time for m in _MARKERS} <= set(starts)
    # A verse's phrase is eight 2 s bars; a build's is four.
    assert [t for t in starts if 32.4 <= t < 64.4] == [32.4, 48.4]
    assert [t for t in starts if 64.4 <= t < 112.4] == [
        64.4, 72.4, 80.4, 88.4, 96.4, 104.4
    ]


def _stem_song(vocals_until: float = 160.0) -> Signals:
    """Bass from bar 11 and vocals from bar 53, off the eight-bar phrases."""
    signals = _signals()
    t = np.arange(0.0, _DUR, 1.0 / signals.sample_rate_hz)
    bass = np.where(t >= 22.4, 0.8, 0.0)
    vocals = np.where((t >= 106.4) & (t < vocals_until), 0.8, 0.0)
    mix = 0.3 + 0.2 * (bass > 0) + 0.4 * (vocals > 0)
    signals.stems["drums"]["onset_strength"] = np.ones_like(t)
    signals.stems["other"]["rms"] = np.ones_like(t)
    signals.stems["bass"]["rms"] = bass
    signals.stems["vocals"]["rms"] = vocals
    signals.stems["full_mix"] = {"rms": mix, "onset_strength": mix}
    return signals


@pytest.mark.parametrize("seed", range(8))
def test_layers_follow_their_stems_and_overlap_most_when_the_song_is_full(seed) -> None:
    slots = [f"layer_{i + 1}" for i in range(4)]
    lanes = compose_stack_timeline(
        slots,
        _DUR,
        random.Random(seed),
        bar_times=_BARS,
        signals=_stem_song(),
        slot_stems={s: _STEMS[i] for i, s in enumerate(slots)},
    )

    def on(slot: str, t: float) -> bool:
        return lane_level_at(lanes[slot], t, inherit=0.0) > 0

    for slot, t in (("layer_2", 22.4), ("layer_3", 106.4)):
        assert not on(slot, t - 0.01) and on(slot, t + 0.01), (slot, t)
    # Gone with the vocals, give or take a bar for the lead to hand over.
    assert not on("layer_3", 162.5)

    def crowded(t0: float, t1: float) -> float:
        times = np.arange(t0, t1, 1.0)
        return float(np.mean([sum(on(s, t) for s in slots) >= 3 for t in times]))

    assert crowded(24.0, 106.0) < 0.35
    assert crowded(106.5, 130.0) > crowded(24.0, 106.0)


@pytest.mark.parametrize("seed", range(6))
def test_something_is_always_on_as_stems_hand_over(seed) -> None:
    signals = _stem_song(vocals_until=150.0)
    t = np.arange(0.0, _DUR, 1.0 / signals.sample_rate_hz)
    # One stem at a time: other, then vocals, then other again.
    alone = (t >= 106.4) & (t < 150.0)
    signals.stems["drums"]["onset_strength"] = np.zeros_like(t)
    signals.stems["bass"]["rms"] = np.zeros_like(t)
    signals.stems["other"]["rms"] = np.where(alone, 0.0, 0.8)
    slots = [f"layer_{i + 1}" for i in range(4)]
    lanes = compose_stack_timeline(
        slots,
        _DUR,
        random.Random(seed),
        bar_times=_BARS,
        signals=signals,
        slot_stems={s: _STEMS[i] for i, s in enumerate(slots)},
    )
    for a, _b, levels in _spans(lanes, slots):
        assert any(v > 0 for v in levels.values()), a


@pytest.mark.parametrize(
    "seed,n,conductor,recast_slots",
    list(product(range(4), (1, 2, 4), (False, True), (None, ()))),
)
def test_every_marker_shows_whatever_the_music_does(seed, n, conductor, recast_slots) -> None:
    """Even with one layer, one stem playing, or presets that never change."""
    signals = _stem_song()
    for stem in ("bass", "vocals", "other"):
        signals.stems[stem]["rms"][:] = 0.0
    slots = [f"layer_{i + 1}" for i in range(n)]
    lanes = compose_stack_timeline(
        slots,
        _DUR,
        random.Random(seed),
        bar_times=_BARS,
        song_markers=_MARKERS,
        signals=signals if conductor else None,
        slot_stems={s: _STEMS[i] for i, s in enumerate(slots)} if conductor else None,
        recast_slots=recast_slots,
    )

    def levels(t: float) -> list[float]:
        return [lane_level_at(lanes[s], t, inherit=0.0) for s in slots]

    for marker in _MARKERS:
        t = marker.time
        recast = any(c.recast and c.t == t for lane in lanes.values() for c in lane.cues)
        assert recast or levels(t - 1e-3) != levels(t + 1e-3), marker
