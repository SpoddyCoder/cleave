"""Plan a split timeline: layers come and go through the split's wipes.

Under the split layout each layer gets a region of the frame, and every change
of which layers are on is an animated wipe. The wipes are the point, so:

- Two or more layers are on, except in calm and very calm sections, which
  can drop to one (an intro opening, a breakdown, an outro's end),
  and only an intense section shows all of them, so there is nearly always
  a layer to bring in.
- Every song marker shows, always: it changes the set, or the presets when only
  one stem plays. The wipe starts on the marker. A
  drop's wipe finishes on it instead, so the new picture lands with the drop.
- With audio analysis the music's strong events (``song_activity``) come next:
  a stem that comes in wipes its layer in, and one that drops out, out.
- The gaps between fill with changes as often as the section's intensity asks,
  scaled by the layer changes option (``mask_options.MaskChangesPace``) and by
  how full the music is, with a still bar before big moments.
- The marker's type sets how the layers move: an intro opens out, a build
  adds layers ever faster up to a full last bar, a chorus or drop opens with
  a big change and keeps changing, a breakdown holds the fewest, a bridge
  brings in layers that were not on before, and an outro thins out.

Layer counts and timing are this mode's own; stack mode's opacity shapes do
not apply, since a hard-edged mask shows every layer at full.

Compose/compositor contract
---------------------------
This module emits ``SlotCue`` on/off (slot-set changes) and optional
``SlotCue.recast`` (preset switch on a continuing slot). Recast is not a
wipe and is not a slot-set change. Changes are at least ``transition_duration``
apart, give or take how much bars vary, so each wipe plays out before the next
starts. A one-bar wipe always starts on a downbeat.

``LayerFramePipeline.composite`` turns a slot-set change into an explicit
``MaskTransition`` (``hard_layout`` for strips/bars/radial, ``weight_field`` for
checker/plasma, or ``clear`` when duration is 0). The masked compositor
applies that command; it does not infer wipes from slot diffs.
"""

from __future__ import annotations

import bisect
import math
import random
import statistics
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Literal, TypeVar

from cleave.blend_modes import BlendMode
from cleave.cue_roles import CueRole
from cleave.signals import Signals
from cleave.song_markers import SongIntensity, SongMarker, SongSection, resolve_sections
from cleave.stems import StemSource
from cleave.timeline import (
    LEVEL_EPS,
    SlotCue,
    TimelineLane,
    canonicalize,
    lane_level_at,
)
from cleave.timeline_presets.conductor import (
    AIRTIME_PENALTY,
    CONDUCTOR_ACTIVITY_MIDPOINT,
    CONDUCTOR_GAIN_MAX,
    CONDUCTOR_GAIN_MIN,
    PhraseWeights,
    StemConductor,
)
from cleave.timeline_presets.emit import cues_from_states, levels_from_active
from cleave.timeline_presets.grid import thin_bar_times_for_arrange
from cleave.timeline_presets.mask_options import (
    DEFAULT_TIMELINE_PRESET_MASK_CHANGES,
    MaskChangesPace,
    TimelinePresetMaskChanges,
    mask_changes_pace,
)
from cleave.timeline_presets.shapes import SHAPES, Part, section_parts
from cleave.timeline_presets.song_activity import STRONG_EVENT, SongActivity

FALLBACK_BAR_SEC = 2.0
_MIN_STATE_GAP = 1e-3

# Bars between layer changes inside a section, with weights, by intensity.
CHANGE_BARS: dict[SongIntensity, tuple[tuple[float, float], ...]] = {
    "very calm": ((4.0, 0.5), (8.0, 0.5)),
    "calm": ((2.0, 0.3), (4.0, 0.5), (8.0, 0.2)),
    "normal": ((1.0, 0.3), (2.0, 0.5), (4.0, 0.2)),
    "intense": ((1.0, 0.6), (2.0, 0.4)),
    "very intense": ((0.5, 0.35), (1.0, 0.65)),
}

# Layers on, fewest and most, by intensity, for up to five layers.
MASK_LAYERS: dict[SongIntensity, tuple[int, int]] = {
    "very calm": (1, 2),
    "calm": (1, 3),
    "normal": (2, 3),
    "intense": (3, 4),
    "very intense": (3, 4),
}
# With this many layers, normal and up can show one more, very intense two.
_WIDE_STACK = 6
# Intensities that may show a single layer on its own.
_SOLO_LAYER: frozenset[SongIntensity] = frozenset({"very calm", "calm"})
# Intensities that may show every layer at once.
_ALL_LAYERS: frozenset[SongIntensity] = frozenset({"intense", "very intense"})

# How a change that keeps the count is made: a swap trades one layer for
# another; otherwise one layer comes in or goes out, and the next change
# brings the count back.
_STAGGER_SWAP_P = 0.5
_MARKER_RECAST_P = 0.5
_BIG_ENTRY_RECAST_P = 0.8
_PLAIN_PRESET_BARS = 8

# A wipe counts as over this share of the way through: bars vary in length, and
# the next wipe carries on from wherever the last one has got to.
_WIPE_SLACK = 0.92
# The longest wipe, in bars, that starts early so a drop lands as it ends.
_MAX_LEAD_BARS = 2.0
# Wipes on the music's events are at least this many bars apart.
_EVENT_GAP_BARS = 2.0
# Events this strong, and choruses and drops, come after a still bar or more.
_BIG_EVENT = 0.8
_HUSH_BARS = 1.0
# From this many bars, gaps between changes end on even bars of the section.
_EVEN_BARS_FROM = 3.0
# Holds between wipes in the song's quietest and fullest music, against normal.
_QUIET_HOLD, _BUSY_HOLD = 2.0, 0.5


@dataclass(frozen=True)
class MaskMotion:
    """How a kind of section moves its layers under the mask.

    ``span`` is where the count sits in the intensity's range at the start and
    end of the run: 0 is the fewest, 1 the most. ``pace`` multiplies the bars
    between changes; with ``end_pace`` it moves from one to the other through
    the run. ``swap`` is the chance a change that keeps the count trades
    one layer for another rather than bringing one in or out.
    """

    span: tuple[float, float]
    pace: float
    swap: float
    # The count only rises (1) or only falls (-1) through the run.
    direction: int = 0
    # Changes come faster as the run goes, from ``pace`` to this, and its last
    # bar has every layer.
    end_pace: float | None = None
    # The marker swaps out most of the layers that were on.
    big_entry: bool = False
    # The marker's wipe finishes on the marker instead of starting there.
    lands: bool = False
    # The marker brings in layers that were not on before.
    fresh_entry: bool = False

    @property
    def accelerate(self) -> bool:
        return self.end_pace is not None

    def pace_at(self, progress: float) -> float:
        """The pace *progress* (0 to 1) of the way through the run."""
        if self.end_pace is None:
            return self.pace
        return self.pace + (self.end_pace - self.pace) * progress


PLAIN_MOTION = MaskMotion((0.5, 0.5), 1.0, 0.5)

MOTIONS: dict[str, MaskMotion] = {
    "intro": MaskMotion((0.0, 1.0), 1.5, 0.3, direction=1),
    "verse": MaskMotion((0.5, 0.5), 1.0, 0.7),
    # A build starts sparser than a plain section and ends four times as busy.
    "build": MaskMotion((0.0, 1.0), 1.5, 0.2, direction=1, end_pace=0.25),
    "chorus": MaskMotion((0.75, 0.75), 1.0, 0.5, big_entry=True),
    "drop": MaskMotion((1.0, 1.0), 0.75, 0.8, big_entry=True, lands=True),
    # A quarter up the range, so a calm breakdown is often one layer, not always.
    "breakdown": MaskMotion((0.25, 0.25), 1.5, 0.8),
    "bridge": MaskMotion((0.5, 0.5), 1.0, 0.6, fresh_entry=True),
    "outro": MaskMotion((1.0, 0.0), 1.5, 0.3, direction=-1),
}

_ChangeKind = Literal["opening", "marker", "event", "inner", "finish"]


@dataclass(frozen=True)
class _Change:
    t: float
    kind: _ChangeKind
    part: Part
    # The run's first section starts here: count direction starts afresh.
    new_run: bool = False
    # A big event: the changes before it hold still.
    strong: bool = False


@dataclass(frozen=True)
class _Grid:
    bars: tuple[float, ...]
    bar_sec: float
    beats: tuple[float, ...]
    beat_sec: float

    def position(self, t: float) -> float:
        """*t* in bars from the first bar line."""
        bars = self.bars
        i = bisect.bisect_right(bars, t) - 1
        if i < 0:
            return (t - bars[0]) / self.bar_sec
        if i >= len(bars) - 1:
            return (len(bars) - 1) + (t - bars[-1]) / self.bar_sec
        return i + (t - bars[i]) / (bars[i + 1] - bars[i])

    def time(self, position: float) -> float:
        bars = self.bars
        i = math.floor(position)
        if i < 0:
            return bars[0] + position * self.bar_sec
        if i >= len(bars) - 1:
            return bars[-1] + (position - (len(bars) - 1)) * self.bar_sec
        return bars[i] + (position - i) * (bars[i + 1] - bars[i])

    def on_beat(self, t: float) -> float:
        if not self.beats:
            return t
        i = bisect.bisect_left(self.beats, t)
        near = [b for b in self.beats[max(0, i - 1) : i + 1]]
        return min(near, key=lambda b: abs(b - t)) if near else t

    def last_beat_by(self, t: float) -> float:
        i = bisect.bisect_right(self.beats, t + 1e-6)
        return self.beats[i - 1] if i else t

    def step_for(self, bars: float) -> float:
        """The shortest musical step of at least *bars*: a beat, half a bar, or bars."""
        beats = max(1, round(self.bar_sec / self.beat_sec))
        steps = [1.0 / beats, 1.0, 2.0, 4.0, 8.0]
        if beats % 2 == 0:
            steps.insert(1, 0.5)
        return next((s for s in steps if s >= bars - 1e-6), steps[-1])


def mask_layer_range(
    intensity: SongIntensity, n_slots: int, density_bias: int = 0
) -> tuple[int, int]:
    """Fewest and most layers on under the mask in a section of *intensity*.

    Never fewer than two, except in a calm or very calm section or when there
    are only two layers, which can drop to one. Only an intense or very intense
    section shows every layer; otherwise one is always left out for the next
    wipe to bring in.
    """
    if n_slots <= 1:
        return (n_slots, n_slots)
    if n_slots == 2:
        return (1, 2)
    lo, hi = MASK_LAYERS[intensity]
    if n_slots >= _WIDE_STACK and intensity in ("normal", "intense", "very intense"):
        hi += 1
        if intensity == "very intense":
            lo += 1
            hi += 1
    hi += max(-1, min(1, density_bias))
    lo += -1 if density_bias <= -2 else (1 if density_bias >= 2 else 0)
    cap = n_slots if intensity in _ALL_LAYERS else n_slots - 1
    lo = max(1 if intensity in _SOLO_LAYER else 2, min(cap, lo))
    hi = max(lo, min(cap, hi))
    return lo, hi


def motion_for(section: SongSection) -> MaskMotion:
    return MOTIONS.get(section.section_type, PLAIN_MOTION)


def compose_split_timeline(
    slots: Sequence[str],
    duration_sec: float,
    rng: random.Random,
    bar_times: Sequence[float],
    song_markers: Sequence[SongMarker] = (),
    density_bias: int = 0,
    signals: Signals | None = None,
    slot_stems: Mapping[str, StemSource] | None = None,
    beat_times: Sequence[float] = (),
    transition_duration: float = 0.0,
    changes: TimelinePresetMaskChanges = DEFAULT_TIMELINE_PRESET_MASK_CHANGES,
    recast_slots: Collection[str] | None = None,
    whole_bars: bool = False,
) -> dict[str, TimelineLane]:
    """A split timeline for the song's sections. Only layers in
    ``recast_slots`` (every layer when None) get planned preset changes.
    With ``whole_bars`` every change is on a bar line or a marker."""
    slot_list = list(slots)
    if not slot_list or duration_sec <= 0.0:
        return {}
    recastable = frozenset(slot_list if recast_slots is None else recast_slots)
    parts = section_parts(resolve_sections(song_markers, duration_sec))
    if len(slot_list) == 1:
        # Nothing to wipe to: a new preset is the one change a marker can make.
        lanes = cues_from_states(slot_list, [(0.0, levels_from_active(set(slot_list)))])
        starts = [p.section.start for p in parts if p.section.start > 0.0]
        return _apply_recasts(
            lanes, [(slot, t) for slot in slot_list if slot in recastable for t in starts]
        )

    grid = _grid(bar_times, beat_times, duration_sec)
    wipe_sec = max(float(transition_duration), 0.0)
    pace = mask_changes_pace(changes)
    if whole_bars:
        pace = replace(pace, grid_bars=1.0)
    min_gap = max(
        min_change_gap(wipe_sec, grid),
        _WIPE_SLACK * grid.bar_sec if whole_bars else 0.0,
    )
    activity = (
        SongActivity.build(signals, slot_stems.values(), grid.bars)
        if slot_stems
        else None
    )
    schedule = _schedule(
        parts,
        grid,
        rng,
        wipe_sec,
        duration_sec,
        pace,
        activity,
        min_gap,
    )
    spans = [
        (change.t, nxt.t)
        for change, nxt in zip(schedule, [*schedule[1:], None])
        if nxt is not None
    ] + [(schedule[-1].t, duration_sec)]
    conductor = StemConductor.build(signals, slot_stems, spans, activity)

    planner = _Planner(
        slot_list,
        rng,
        density_bias,
        conductor,
        grid,
        min_gap,
        # An extra layer stays for half a bar at least.
        grid.step_for(max(1.0 if whole_bars else 0.5, _WIPE_SLACK * wipe_sec / grid.bar_sec)),
        duration_sec,
        activity,
        slot_stems or {},
        recastable,
    )
    for index, change in enumerate(schedule):
        next_t = schedule[index + 1].t if index + 1 < len(schedule) else duration_sec
        planner.change(change, next_t)
    lanes = cues_from_states(slot_list, planner.states, planner.casts)
    recasts = [
        (slot, t)
        for slot, t in planner.recasts(schedule)
        if slot in recastable
    ]
    return _apply_recasts(lanes, recasts)


def _grid(
    bar_times: Sequence[float], beat_times: Sequence[float], duration_sec: float
) -> _Grid:
    bars = tuple(thin_bar_times_for_arrange(sorted(bar_times), duration_sec))
    gaps = [b - a for a, b in zip(bars, bars[1:]) if b > a]
    bar_sec = statistics.median(gaps) if gaps else FALLBACK_BAR_SEC
    if not bars:
        bars = (0.0,)
    beats = tuple(sorted(float(b) for b in beat_times if 0.0 <= b < duration_sec))
    beat_gaps = [b - a for a, b in zip(beats, beats[1:]) if b > a]
    beat_sec = statistics.median(beat_gaps) if beat_gaps else bar_sec / 4.0
    return _Grid(bars, bar_sec, beats, beat_sec)


def _schedule(
    parts: Sequence[Part],
    grid: _Grid,
    rng: random.Random,
    wipe_sec: float,
    duration_sec: float,
    pace: MaskChangesPace,
    activity: SongActivity | None,
    min_gap: float,
) -> list[_Change]:
    """Every time the layers change: markers and events first, then the gaps.

    With audio analysis, each section's strong events get a wipe, and the
    changes between them come faster where the music is fuller.
    """
    walk = _Walk(grid, rng, wipe_sec, pace, activity, min_gap)
    starts: list[float] = []
    for part in parts:
        starts.append(_marker_wipe_start(part, grid, wipe_sec, starts, pace))
    out: list[_Change] = []
    for index, part in enumerate(parts):
        motion = motion_for(part.section)
        kind: _ChangeKind = "marker" if out else "opening"
        out.append(_Change(starts[index], kind, part, new_run=part.first))
        # The next marker's wipe can start before the marker.
        end = starts[index + 1] if index + 1 < len(parts) else part.section.end
        finish: float | None = None
        if motion.accelerate and abs(part.section.end - part.run_end) < 1e-6:
            finish = walk.finish(part, end)
        until = end if finish is None else finish
        anchors: list[_Change] = []
        if activity is not None:
            anchors = walk.events(part, until, activity)
        previous = part.section.start
        for anchor in anchors:
            out.extend(walk.fill(part, motion, previous, anchor.t, anchor.strong))
            out.append(anchor)
            previous = anchor.t
        big = finish is None and index + 1 < len(parts) and _opens_big(parts[index + 1])
        out.extend(
            walk.fill(part, motion, previous, until, big and not motion.accelerate)
        )
        if finish is not None:
            out.append(_Change(finish, "finish", part))
    return [change for change in out if change.t < duration_sec]


def _opens_big(part: Part) -> bool:
    return part.first and motion_for(part.section).big_entry


def _marker_wipe_start(
    part: Part, grid: _Grid, wipe_sec: float, starts: Sequence[float], pace: MaskChangesPace
) -> float:
    """When a marker's wipe starts: on the marker, or a wipe before a drop.

    A drop's wipe finishes as the drop lands. It starts on the drop when the
    wipe is very long or the section before has no room for it.
    """
    start = part.section.start
    lands = part.first and motion_for(part.section).lands
    if not (lands and starts and 0.0 < wipe_sec <= _MAX_LEAD_BARS * grid.bar_sec * 1.1):
        return start
    bars = wipe_sec / grid.bar_sec
    if pace.grid_bars >= 1.0 and abs(bars - round(bars)) > 1.0 - _WIPE_SLACK:
        # On whole bars, a wipe of part of one cannot end on the drop.
        return start
    lead = grid.last_beat_by(start - _WIPE_SLACK * wipe_sec)
    room = max(2.0 * wipe_sec, pace.grid_bars * grid.bar_sec)
    return lead if lead - starts[-1] >= room else start


class _Walk:
    """Finds times for the changes inside one section at a time."""

    def __init__(
        self,
        grid: _Grid,
        rng: random.Random,
        wipe_sec: float,
        pace: MaskChangesPace,
        activity: SongActivity | None,
        min_gap: float,
    ) -> None:
        self.grid = grid
        self.rng = rng
        self.pace = pace
        self.activity = activity
        self.wipe_bars = wipe_sec / grid.bar_sec
        self.need = min_gap
        self.step = grid.step_for(max(self.wipe_bars * _WIPE_SLACK, pace.grid_bars))

    def finish(self, part: Part, end: float) -> float | None:
        """The bar a build's full stack comes in on, for its last bar."""
        position = min(
            self.grid.position(part.section.end) - 1.0,
            math.floor(self.grid.position(end) - self.need / self.grid.bar_sec + 0.05),
        )
        t = self.grid.time(position)
        return t if part.section.start + self.need <= t <= end - self.need else None

    def events(
        self, part: Part, until: float, activity: SongActivity
    ) -> list[_Change]:
        """The section's strong events that have room for a wipe, strongest first."""
        start = part.section.start
        gap = max(self.need, _EVENT_GAP_BARS * self.grid.bar_sec * _WIPE_SLACK)
        placed: list[float] = []
        found = activity.events_between(start, until, strength=STRONG_EVENT)
        strength: dict[float, float] = {}
        for event in sorted(found, key=lambda e: (-e.strength, e.t)):
            if event.t in strength:
                continue
            if all(abs(event.t - t) >= gap for t in (start, until, *placed)):
                placed.append(event.t)
                strength[event.t] = event.strength
        return [
            _Change(t, "event", part, strong=strength[t] >= _BIG_EVENT)
            for t in sorted(placed)
        ]

    def fill(
        self, part: Part, motion: MaskMotion, start: float, end: float, hush: bool
    ) -> list[_Change]:
        """Changes after *start* and before *end*, at the section's pace.

        With *hush* the last bars before *end* stay still, so the change there
        stands out.
        """
        grid = self.grid
        still = max(self.need, _HUSH_BARS * grid.bar_sec) if hush else 0.0
        limit = end - self.need - still * _WIPE_SLACK
        home = round(grid.position(part.section.start))
        out: list[_Change] = []
        t = start
        while True:
            gap = self.wipe_bars + self._hold(part, motion, t)
            position = self._snap(grid.position(t) + gap, home, gap)
            at = grid.on_beat(grid.time(position))
            while at < t + self.need:
                position += self.step
                at = max(grid.on_beat(grid.time(position)), grid.time(position))
            if at > limit:
                return out
            out.append(_Change(at, "inner", part))
            t = at

    def _hold(self, part: Part, motion: MaskMotion, t: float) -> float:
        """Bars the frame holds still between the last wipe and the next."""
        bars = _weighted_choice(self.rng, CHANGE_BARS[part.section.intensity])
        bars *= motion.pace_at(part.progress(t)) * self.pace.scale
        if self.activity is not None and not motion.accelerate:
            busy = self.activity.busy(t, t + 2.0 * self.grid.bar_sec)
            bars *= _QUIET_HOLD + (_BUSY_HOLD - _QUIET_HOLD) * busy
        return bars

    def _snap(self, position: float, home: int, gap: float) -> float:
        """The grid step nearest *position*; long gaps end on even bars."""
        if gap >= _EVEN_BARS_FROM:
            even = home + 2.0 * round((position - home) / 2.0)
            return even
        return round(position / self.step) * self.step


def min_change_gap(wipe_sec: float, grid: _Grid) -> float:
    """The least time between changes: the wipe, or a beat if that is longer.

    Bars vary a little in length, so a wipe may start as the one before ends.
    """
    return max(float(wipe_sec), grid.beat_sec) * _WIPE_SLACK


class _Planner:
    """Walks the changes and decides which layers each one leaves on."""

    def __init__(
        self,
        slots: Sequence[str],
        rng: random.Random,
        density_bias: int,
        conductor: StemConductor | None,
        grid: _Grid,
        min_gap: float,
        stagger_bars: float,
        duration_sec: float,
        activity: SongActivity | None,
        slot_stems: Mapping[str, StemSource],
        recastable: frozenset[str],
    ) -> None:
        self.order = list(slots)
        rng.shuffle(self.order)
        self.rng = rng
        self.density_bias = density_bias
        self.conductor = conductor
        self.grid = grid
        self.min_gap = min_gap
        self.stagger_bars = stagger_bars
        self.duration_sec = duration_sec
        self.activity = activity
        self.slot_stems = slot_stems
        self.recastable = recastable
        self.current: frozenset[str] = frozenset()
        self.airtime = {slot: 0.0 for slot in self.order}
        self.states: list[tuple[float, dict[str, float]]] = []
        self.casts: list[dict[str, tuple[CueRole, BlendMode]]] = []
        self._last_t = 0.0

    # -- decisions ------------------------------------------------------

    def change(self, change: _Change, next_t: float) -> None:
        section = change.part.section
        motion = motion_for(section)
        weights = None if self.conductor is None else self.conductor.phrase_at(change.t)
        n = len(self.order)
        lo, hi = mask_layer_range(section.intensity, n, self.density_bias)
        if weights is not None:
            # A stem that only bleeds through waits, so its entrance is a wipe.
            weights = weights.for_at_least(1)
        if motion.direction > 0 and n >= 3:
            # A rise keeps one layer back for its last bar to bring in.
            hi = min(hi, n - 1)
        # A staggered swap shows one extra layer for a moment.
        stagger = not motion.direction and len(self.current) + 1 <= max(
            hi, n - 1 if section.intensity not in _ALL_LAYERS else n
        )
        target = self._target(change, motion, weights, lo, hi)
        current = self.current
        audible = self.order if weights is None else weights.audible(self.order)
        if change.kind == "opening":
            self._emit(change.t, frozenset(self._pick(self.order, target, weights, busy=True)), weights)
            return
        if change.kind == "finish":
            # A build's last bar: every playing layer, for the next marker to break open.
            self._emit(change.t, frozenset(audible or self.order), weights)
            return
        if change.kind == "event":
            self._emit(
                change.t,
                self._on_event(change.t, current, target, lo, hi, motion, weights),
                weights,
            )
            return
        stale = current - frozenset(audible) if audible else frozenset()
        if stale:
            # A layer whose stem has gone quiet makes way for one that plays.
            self._emit(change.t, self._resize(current - stale, target, weights), weights)
            return
        if change.kind == "marker":
            self._emit(
                change.t, self._enter(current, target, lo, motion, weights), weights
            )
            return
        count = len(current)
        rising_ok = motion.direction >= 0
        falling_ok = motion.direction <= 0
        if count < target and rising_ok:
            self._emit(change.t, self._resize(current, count + 1, weights), weights)
        elif count > target and falling_ok:
            self._emit(change.t, self._resize(current, count - 1, weights), weights)
        elif self.rng.random() < motion.swap or not (lo < hi):
            self._swap(change.t, next_t, weights, stagger=stagger)
        else:
            # Breathe: one in or out, and the next change brings the count back.
            grow = count < hi and (count <= lo or self.rng.random() < 0.5)
            if grow and rising_ok:
                self._emit(change.t, self._resize(current, count + 1, weights), weights)
            elif not grow and count > lo and falling_ok:
                self._emit(change.t, self._resize(current, count - 1, weights), weights)
            else:
                self._swap(change.t, next_t, weights, stagger=stagger)

    def _on_event(
        self,
        t: float,
        current: frozenset[str],
        target: int,
        lo: int,
        hi: int,
        motion: MaskMotion,
        weights: PhraseWeights | None,
    ) -> frozenset[str]:
        """The set an event in the music wipes to: always a change.

        A stem that comes in brings its layer in and one that drops out takes
        its layers out; a jump in the whole song adds or drops a layer.
        """
        assert self.activity is not None
        # A stem a bar away is part of the same moment.
        near = 1.1 * self.grid.bar_sec
        events = self.activity.events_between(t - near, t + near, strength=STRONG_EVENT)
        audible = self.order if weights is None else weights.audible(self.order)
        out = current & frozenset(audible) if audible else current
        entering: set[str] = set()
        for event in events:
            slots = [
                s for s in self.order if s in audible and self.slot_stems.get(s) == event.stem
            ]
            if event.kind == "enter" and slots and not out.intersection(slots):
                entering.add(min(slots, key=lambda s: self.airtime[s]))
        # A rise may add a layer for the moment, a fall take one out.
        kinds = {event.kind for event in events if event.stem is None}
        size = target
        if motion.direction >= 0 and "rise" in kinds:
            size = max(size, len(current) + 1)
        if motion.direction <= 0 and "fall" in kinds:
            size = min(size, len(current) - 1)
        if entering and motion.direction >= 0:
            size = max(size, min(len(out) + 1, hi))
        if motion.direction > 0:
            size = max(size, len(out))
        elif motion.direction < 0:
            size = min(size, len(current))
        size = max(lo, min(hi, size, len(audible) or len(self.order)))
        room = max(0, size - len(entering))
        if len(out) > room:
            stay = sorted(out, key=self.order.index)
            gone = self._pick(stay, len(out) - room, weights, busy=False)
            out = out - frozenset(gone)
        out = self._resize(out | entering, size, weights)
        return out if out != current else self._swapped(current, weights)

    def _target(
        self,
        change: _Change,
        motion: MaskMotion,
        weights: PhraseWeights | None,
        lo: int,
        hi: int,
    ) -> int:
        part = change.part
        first, last = motion.span
        share = first + (last - first) * part.progress(change.t)
        if motion is PLAIN_MOTION and weights is not None:
            share = (weights.budget_gain - CONDUCTOR_GAIN_MIN) / (
                CONDUCTOR_GAIN_MAX - CONDUCTOR_GAIN_MIN
            )
            if weights.near_silent:
                share = 0.0
        raw = lo + max(0.0, min(1.0, share)) * (hi - lo)
        if motion.direction:
            target = int(math.floor(raw + 0.5))
        else:
            whole = math.floor(raw)
            target = whole + (1 if self.rng.random() < raw - whole else 0)
        target = max(lo, min(hi, target))
        if not change.new_run and self.current:
            # A rising run never loses a layer, a falling one never gains one.
            if motion.direction > 0:
                target = max(target, min(hi, len(self.current)))
            elif motion.direction < 0:
                target = min(target, max(lo, len(self.current)))
        if weights is not None and weights.audible(self.order):
            # Only stems that play in this phrase are shown.
            target = min(target, len(weights.audible(self.order)))
        return target

    def _enter(
        self,
        current: frozenset[str],
        target: int,
        lo: int,
        motion: MaskMotion,
        weights: PhraseWeights | None,
    ) -> frozenset[str]:
        """The set a marker opens with: always a change, bigger for some types."""
        inactive = [s for s in self.order if s not in current]
        if weights is not None and weights.audible(self.order):
            # Only a playing stem can take over from the layers that are on.
            inactive = weights.audible(inactive)
        if motion.big_entry and not inactive:
            # Out of a full stack, a big change opens up two regions.
            out = self._resize(current, max(lo, len(current) - 2), weights)
            if out != current:
                return out
        if motion.fresh_entry or motion.big_entry:
            want_new = target if motion.fresh_entry else max(2, (target + 1) // 2)
            n_new = min(len(inactive), want_new, target)
            n_keep = min(len(current), target - n_new)
            n_new = min(len(inactive), target - n_keep)
            kept = self._pick(sorted(current, key=self.order.index), n_keep, weights, busy=True)
            new = self._pick(inactive, n_new, weights, busy=True)
            out = frozenset(kept) | frozenset(new)
            if out != current:
                return out
        out = self._resize(current, target, weights)
        if out == current:
            out = self._swapped(current, weights)
        if out == current and len(current) > 1:
            # Everything is on: the marker takes one out.
            out = self._resize(current, len(current) - 1, weights)
        if out == current and not current & self.recastable:
            # No other stem plays and no preset can change, but a marker always
            # shows: a quiet layer comes in until the next change.
            quiet = [s for s in self.order if s not in current]
            out = current | {min(quiet, key=lambda s: self.airtime[s])}
        return out

    def _resize(
        self, current: frozenset[str], target: int, weights: PhraseWeights | None
    ) -> frozenset[str]:
        active = [s for s in self.order if s in current]
        if len(active) > target:
            gone = self._pick(active, len(active) - target, weights, busy=False)
            return current - frozenset(gone)
        inactive = [s for s in self.order if s not in current]
        new = self._pick(inactive, target - len(active), weights, busy=True)
        return current | frozenset(new)

    def _swapped(
        self, current: frozenset[str], weights: PhraseWeights | None
    ) -> frozenset[str]:
        active = [s for s in self.order if s in current]
        inactive = [s for s in self.order if s not in current]
        if not active or not inactive:
            return current
        new = self._pick(inactive, 1, weights, busy=True)
        if not new:
            return current
        gone = self._pick(active, 1, weights, busy=False)
        return (current - frozenset(gone)) | frozenset(new)

    def _swap(
        self,
        t: float,
        next_t: float,
        weights: PhraseWeights | None,
        *,
        stagger: bool,
    ) -> None:
        """Trade one layer for another: in one wipe, or in, then the other out."""
        current = self.current
        swapped = self._swapped(current, weights)
        if swapped == current:
            return
        joining = swapped - current
        later = self.grid.on_beat(
            self.grid.time(self.grid.position(t) + self.stagger_bars)
        )
        later = max(later, t + self.min_gap)
        if (
            stagger
            and later <= next_t - self.min_gap
            and later < self.duration_sec
            and self.rng.random() < _STAGGER_SWAP_P
        ):
            self._emit(t, current | joining, weights)
            self._emit(later, swapped, weights)
            return
        self._emit(t, swapped, weights)

    def _pick(
        self,
        pool: Sequence[str],
        k: int,
        weights: PhraseWeights | None,
        *,
        busy: bool,
    ) -> list[str]:
        return _pick_slots(self.rng, pool, k, weights, self.airtime, prefer_busy=busy)

    # -- output ---------------------------------------------------------

    def _emit(
        self, t: float, active: frozenset[str], weights: PhraseWeights | None
    ) -> None:
        if self.states and t <= self._last_t + _MIN_STATE_GAP:
            t = self._last_t + _MIN_STATE_GAP
        if t >= self.duration_sec:
            return
        for slot in self.current:
            self.airtime[slot] += max(0.0, t - self._last_t)
        cast: dict[str, tuple[CueRole, BlendMode]] = {}
        if self.conductor is not None and weights is not None:
            cast = self.conductor.cast_for_state(active, weights)
        self.states.append((t, levels_from_active(active)))
        self.casts.append(cast)
        self.current = active
        self._last_t = t

    def recasts(self, schedule: Sequence[_Change]) -> list[tuple[str, float]]:
        """Preset changes on layers that stay on: at markers, and in long holds."""
        if not self.states:
            return []
        markers = {
            round(change.t, 6): change
            for change in schedule
            if change.kind == "marker"
        }
        out: list[tuple[str, float]] = []
        preset_start: dict[str, float] = {}
        previous: frozenset[str] = frozenset()
        times = [t for t, _levels in self.states]
        for index, (t, levels) in enumerate(self.states):
            active = frozenset(levels)
            for slot in active - previous:
                preset_start[slot] = t
            end = times[index + 1] if index + 1 < len(times) else self.duration_sec
            marker = markers.get(round(t, 6))
            if marker is not None:
                # A drop's wipe starts early; its presets change as it lands.
                at = max(t, marker.part.section.start)
                p = _BIG_ENTRY_RECAST_P if motion_for(marker.part.section).big_entry else _MARKER_RECAST_P
                if active == previous:
                    # No wipe to make here, so the presets mark the moment.
                    p = 1.0
                for slot in sorted(active & previous, key=self.order.index):
                    if self.rng.random() < p and at < end - _MIN_STATE_GAP:
                        out.append((slot, at))
                        preset_start[slot] = at
            section = _section_at(schedule, t)
            shape = None if section is None else SHAPES.get(section.section_type)
            preset_bars = _PLAIN_PRESET_BARS if shape is None else shape.preset_bars
            hold = preset_bars * self.grid.bar_sec
            room = self.grid.beat_sec
            if end - t < 2.0 * room:
                previous = active
                continue
            mid = self.grid.on_beat(self.grid.time(round(self.grid.position(0.5 * (t + end)))))
            if not t + room <= mid <= end - room:
                mid = self.grid.on_beat(0.5 * (t + end))
            if not t + room <= mid <= end - room:
                previous = active
                continue
            for slot in sorted(active, key=self.order.index):
                if mid - preset_start.get(slot, t) >= hold:
                    out.append((slot, mid))
                    preset_start[slot] = mid
            previous = active
        return out


def _section_at(schedule: Sequence[_Change], t: float) -> SongSection | None:
    for change in reversed(schedule):
        if change.t <= t + 1e-9:
            return change.part.section
    return None


_T = TypeVar("_T")


def _weighted_choice(rng: random.Random, items: Sequence[tuple[_T, float]]) -> _T:
    values = [item for item, weight in items if weight > 0.0]
    weights = [weight for _item, weight in items if weight > 0.0]
    if not values:
        return items[0][0]
    return rng.choices(values, weights=weights, k=1)[0]


def _pick_slots(
    rng: random.Random,
    pool: Sequence[str],
    k: int,
    weights: PhraseWeights | None,
    airtime: Mapping[str, float],
    *,
    prefer_busy: bool,
) -> list[str]:
    """*k* layers from *pool*: busy stems in (quiet ones out), fair on airtime.

    Silent stems never come in while the conductor is on, and go out first.
    """
    remaining = list(pool)
    picked: list[str] = []
    if k <= 0:
        return picked
    if weights is not None:
        if prefer_busy and weights.audible(list(airtime)):
            remaining = weights.audible(remaining)
        else:
            picked = [slot for slot in remaining if slot in weights.silent][:k]
            remaining = [slot for slot in remaining if slot not in picked]
            if len(picked) >= k:
                return picked
    n = max(len(airtime), 1)
    if weights is not None and remaining:

        def activity(slot: str) -> float:
            return float(weights.slot_activity.get(slot, 0.0))

        key = lambda slot: (activity(slot), -float(airtime.get(slot, 0.0)))  # noqa: E731
        seeded = max(remaining, key=key) if prefer_busy else min(remaining, key=key)
        picked.append(seeded)
        remaining.remove(seeded)
    while remaining and len(picked) < k:
        slot_weights = [
            _slot_weight(slot, weights, airtime, n, prefer_busy=prefer_busy)
            for slot in remaining
        ]
        choice = rng.choices(remaining, weights=slot_weights, k=1)[0]
        picked.append(choice)
        remaining.remove(choice)
    return picked


def _slot_weight(
    slot: str,
    weights: PhraseWeights | None,
    airtime: Mapping[str, float],
    n: int,
    *,
    prefer_busy: bool,
) -> float:
    even = 1.0 / max(n, 1)
    total = sum(max(0.0, float(v)) for v in airtime.values())
    share = (max(0.0, float(airtime.get(slot, 0.0))) / total) if total > 0.0 else even
    activity = CONDUCTOR_ACTIVITY_MIDPOINT
    if weights is not None:
        activity = float(weights.slot_activity.get(slot, CONDUCTOR_ACTIVITY_MIDPOINT))
    # Airtime counts double here: rotation through every layer is the show.
    penalty = 2.0 * AIRTIME_PENALTY * (share - even) * n
    if prefer_busy:
        score = (activity * activity) * 3.0 - penalty
    else:
        quiet = 1.0 - activity
        score = (quiet * quiet) * 3.0 + penalty
    return max(0.05, score + 1.0)


def _apply_recasts(
    lanes: dict[str, TimelineLane],
    recasts: Sequence[tuple[str, float]],
) -> dict[str, TimelineLane]:
    """A new preset on each layer at each time; the clip keeps its blend and role."""
    if not recasts:
        return lanes
    out = dict(lanes)
    for slot, t in recasts:
        lane = out.get(slot)
        if lane is None:
            continue
        if any(abs(cue.t - t) <= _MIN_STATE_GAP for cue in lane.cues):
            continue
        if lane_level_at(lane, t - _MIN_STATE_GAP, inherit=0.0) <= LEVEL_EPS:
            continue
        prior = next((cue for cue in reversed(lane.cues) if cue.t < t), None)
        cue = SlotCue(
            t=t,
            level=1.0,
            blend=None if prior is None else prior.blend,
            role=None if prior is None else prior.role,
            cut="none",
            recast=True,
            anchor=True,
        )
        out[slot] = TimelineLane(
            baseline=lane.baseline,
            cues=canonicalize(lane.baseline, [*lane.cues, cue]),
        )
    return out
