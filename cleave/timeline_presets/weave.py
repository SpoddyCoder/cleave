"""Spread a plan's changes out in time, one layer at a time.

Between markers, layers come in, go out, brighten, and dim one after another,
a bar or two apart, so the screen never jumps as a whole. A marker may land
a few changes together. Preset changes are then placed on layers that stay
on, at markers and at a steady pace between them, offset from layer to layer.
"""

from __future__ import annotations

import math
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field

from cleave.cue_roles import CueRole
from cleave.timeline_presets.plan import ACCENT_SEC, Plan, Target, accent_slot
from cleave.timeline_presets.shapes import INTENSITY_STEP, quantize

_EPS = 1e-6
# Opacity changes smaller than this are left alone.
_LEVEL_EPS = 0.025
_FULL = 0.999
# How far a layer's opacity steps at a marker that has nothing else to change.
_MARKER_STEP = 0.25


@dataclass
class SlotEvents:
    """One layer's changes: opacity, role, and where a preset starts."""

    levels: list[tuple[float, float]] = field(default_factory=list)
    roles: list[tuple[float, CueRole | None]] = field(default_factory=list)
    recasts: list[float] = field(default_factory=list)

    def level_at(self, t: float) -> float:
        level = 0.0
        for at, value in sorted(self.levels, key=lambda item: item[0]):
            if at > t + _EPS:
                break
            level = value
        return level

    def level_before(self, t: float) -> float:
        """The opacity just before *t*, ignoring a change at *t* itself."""
        level = 0.0
        for at, value in sorted(self.levels, key=lambda item: item[0]):
            if at >= t - _EPS:
                break
            level = value
        return level

    def times(self) -> list[float]:
        """Every time this layer changes anything."""
        return sorted(
            {t for t, _ in self.levels} | {t for t, _ in self.roles} | set(self.recasts)
        )


@dataclass(frozen=True)
class _Move:
    slot: str
    level: float
    kind: int  # 0 enter, 1 leave, 2 brighten, 3 dim


def _gap_bars(target: Target) -> int:
    return 2 if target.shape.pace == "slow" else 1


def _grid_after(t: float, bars: Sequence[float], bar_sec: float, count: int) -> float:
    """The bar *count* bars after *t* (or as many bar lengths without a grid).

    A bar *t* would snap to does not count, so snapping to bars never lands
    two changes on one layer at the same time.
    """
    later = [b for b in bars if b > t + 0.55 * bar_sec]
    if len(later) >= count:
        return later[count - 1]
    return t + count * bar_sec


def weave(
    slots: Sequence[str],
    plan: Plan,
    duration_sec: float,
    recast_slots: Collection[str] | None = None,
) -> dict[str, SlotEvents]:
    """Every layer's changes over the whole song.

    Only layers in *recast_slots* (every layer when None) change preset. Every
    song marker shows: as a layer change, or else a preset or opacity change.
    """
    recastable = [s for s in slots if recast_slots is None or s in recast_slots]
    events = {slot: SlotEvents() for slot in slots}
    targets = _merged(plan.targets)
    current: dict[str, float] = {}
    for index, target in enumerate(targets):
        until = targets[index + 1].t if index + 1 < len(targets) else duration_sec
        groups = _moves(current, target)
        at_marker = target.t > 0.0 and target.t == target.part.section.start
        if at_marker and not groups and not any(s in current for s in recastable):
            groups = [[_step_opacity(current, target.lead)]]
        # Layers over what the target allows leave at once.
        surplus = max(0, len(current) - len(target.levels))
        # Layers whose stem comes in or drops out change with it.
        times = _move_times(
            target, len(groups), until, plan, surplus, _groups_on_event(groups, target)
        )
        for group, t in zip(groups, times):
            for move in group:
                events[move.slot].levels.append((t, move.level))
                if move.level > 0.0:
                    current[move.slot] = move.level
                else:
                    current.pop(move.slot, None)
        for slot, slot_events in events.items() if target.roles else ():
            # A layer still waiting to leave no longer leads.
            waiting = slot not in target.roles and slot_events.level_at(target.t) > 0.0
            if waiting and _role_now(slot_events) == "lead":
                slot_events.roles.append((target.t, "bed"))
        for slot, role in target.roles.items():
            events[slot].roles.append((target.t, role))
    _place_accents(events, targets, duration_sec)
    _place_preset_changes(events, recastable, targets, plan, duration_sec)
    return events


def _step_opacity(current: dict[str, float], lead: str) -> _Move:
    """A clear step in one layer's opacity, the lead's only when it is alone."""
    slot = min(current, key=lambda s: (s == lead, s))
    level = current[slot]
    if level - _MARKER_STEP >= 0.5:
        return _Move(slot, quantize(level - _MARKER_STEP), 3)
    return _Move(slot, quantize(level + _MARKER_STEP), 2)


def _groups_on_event(groups: Sequence[Sequence[_Move]], target: Target) -> int:
    """How many of the first *groups* land with the stems that cause them.

    Every stem that comes in brings its layer in, but no other layer comes in
    or brightens beside them.
    """
    count = 0
    rising = False
    for group in groups:
        if not any(move.slot in target.on_event for move in group):
            break
        rises = [move for move in group if move.kind in (0, 2)]
        if rising and any(move.slot not in target.on_event for move in rises):
            break
        rising = rising or bool(rises)
        count += 1
    return count


def _role_now(slot_events: SlotEvents) -> CueRole | None:
    return slot_events.roles[-1][1] if slot_events.roles else None


def _merged(targets: Sequence[Target]) -> list[Target]:
    """Targets in time order; of two at one time, the later wins."""
    by_time: dict[float, Target] = {}
    for target in targets:
        by_time[round(target.t, 6)] = target
    return [by_time[t] for t in sorted(by_time)]


def _moves(current: dict[str, float], target: Target) -> list[list[_Move]]:
    """Changes from *current* to *target*, in groups that land together.

    A layer reaching full lands with one dropping from full, so the lead is
    handed over in one crossfade and the number at full never jumps. The lead
    goes first; then new layers, leavers (first when there are too many),
    rises, and dims.
    """
    moves: list[_Move] = []
    for slot, level in target.levels.items():
        before = current.get(slot, 0.0)
        if before <= 0.0:
            moves.append(_Move(slot, level, 0))
        elif level - before > _LEVEL_EPS:
            moves.append(_Move(slot, level, 2))
        elif before - level > _LEVEL_EPS:
            moves.append(_Move(slot, level, 3))
    for slot in current:
        if slot not in target.levels:
            moves.append(_Move(slot, 0.0, 1))
    surplus = len(current) > len(target.levels)
    order = {0: 1, 1: 0, 2: 2, 3: 3} if surplus else {0: 0, 1: 1, 2: 2, 3: 3}
    first = {m.slot for m in moves if m.slot in target.on_event and m.kind in (0, 1)}
    if any(current.get(slot, 0.0) >= _FULL for slot in first):
        # The leaver takes full opacity with it, so the lead takes over at once.
        first.add(target.lead)
    moves.sort(
        key=lambda m: (
            m.slot not in first,
            not (m.kind == 0 and m.slot in target.on_event),
            m.slot != target.lead,
            order[m.kind],
            m.slot,
        )
    )
    # Layers at full now that will not be: each can hand over to one reaching full.
    handing = [
        m for m in moves if m.kind in (1, 3) and current.get(m.slot, 0.0) >= _FULL
    ]
    groups: list[list[_Move]] = []
    for move in moves:
        if any(move in group for group in groups):
            continue
        group = [move]
        if move.kind in (0, 2) and move.level >= _FULL and handing:
            partner = handing.pop(0)
            group.append(partner)
        elif move in handing:
            handing.remove(move)
        groups.append(group)
    enters = next(
        (g for g in groups if any(m.kind == 0 and m.slot in target.on_event for m in g)),
        None,
    )
    if enters is not None:
        # Layers over the target make way for a stem's entrance as it lands.
        leaving = [g for g in groups if g is not enters and all(m.kind == 1 for m in g)]
        joining = sum(m.kind == 0 and m.slot in target.on_event for m in moves)
        for group in leaving[: max(0, len(current) + joining - len(target.levels))]:
            groups.remove(group)
            enters.extend(group)
    return _never_dark(groups, current)


def _never_dark(
    groups: Sequence[list[_Move]], current: dict[str, float]
) -> list[list[_Move]]:
    """*groups*, with the next layer to come in beside a leaver that was alone."""
    out: list[list[_Move]] = []
    waiting = list(groups)
    on = set(current)
    while waiting:
        group = waiting.pop(0)
        after = _on_after(on, group)
        if on and not after:
            arrival = next((g for g in waiting if _on_after(set(), g)), None)
            if arrival is not None:
                waiting.remove(arrival)
                group = [*group, *arrival]
                after = _on_after(on, group)
        on = after
        out.append(group)
    return out


def _on_after(on: set[str], group: Sequence[_Move]) -> set[str]:
    left = {move.slot for move in group if move.level <= 0.0}
    return (on | {move.slot for move in group}) - left


def _move_times(
    target: Target,
    count: int,
    until: float,
    plan: Plan,
    surplus: int = 0,
    on_event: int = 0,
) -> list[float]:
    """When each of *count* groups of moves lands: up to ``together`` at the
    target, or all *on_event* groups if more, then one per gap.

    At a marker, *surplus* leavers also land at the target.
    """
    if count == 0:
        return []
    at_marker = target.t == target.part.section.start
    together = target.together + (surplus if at_marker else 0)
    times = [target.t] * min(count, max(together, on_event))
    gap = _gap_bars(target)
    t = target.t
    while len(times) < count:
        t = _grid_after(t, plan.bars, plan.bar_sec, gap)
        if t >= until - 0.25 * plan.bar_sec:
            break
        times.append(t)
    # Out of room: what is left waits for the next target, which starts
    # again from what is on by then.
    return times


def _place_accents(
    events: dict[str, SlotEvents], targets: Sequence[Target], duration_sec: float
) -> None:
    for index, target in enumerate(targets):
        held = [
            slot
            for slot, slot_events in events.items()
            if slot_events.level_before(target.t) > 0.0
            and slot_events.level_at(target.t) > 0.0
        ]
        slot = accent_slot(target, held)
        if slot is None:
            continue
        until = targets[index + 1].t if index + 1 < len(targets) else duration_sec
        end = min(target.t + ACCENT_SEC, until, target.part.section.end)
        if end - target.t < 1.0:
            continue
        events[slot].roles.append((target.t, "accent"))
        events[slot].roles.append((end, target.roles.get(slot, "bed")))


def _preset_bars(target: Target, density_bias: int = 0) -> float:
    bars = float(target.shape.preset_bars)
    step = INTENSITY_STEP[target.part.section.intensity]
    bars *= 0.85**step
    return max(2.0, bars * 0.85 ** max(-2, min(2, density_bias)))


def _place_preset_changes(
    events: dict[str, SlotEvents],
    slots: Sequence[str],
    targets: Sequence[Target],
    plan: Plan,
    duration_sec: float,
) -> None:
    """New presets on held layers: at markers, and at each section's pace.

    At a section change about half the held layers change, those that have
    shown one preset longest; at a marker inside a run, one does. Between
    markers each layer keeps its own clock, offset from the others so they
    rarely change together.
    """
    bar_sec = plan.bar_sec
    taken: set[float] = set()

    def on_through(slot: str, t: float) -> bool:
        slot_events = events[slot]
        return slot_events.level_before(t) > 0.0 and slot_events.level_at(t) > 0.0

    def entries(slot: str) -> list[float]:
        return [
            t
            for t, level in sorted(events[slot].levels)
            if level > 0.0 and events[slot].level_before(t) <= 0.0
        ]

    def last_start(slot: str, t: float) -> float:
        starts = [x for x in entries(slot) + events[slot].recasts if x <= t + _EPS]
        return max(starts, default=0.0)

    for target in targets:
        if target.t != target.part.section.start:
            continue
        held = [slot for slot in slots if on_through(slot, target.t)]
        held.sort(key=lambda slot: last_start(slot, target.t))
        want = math.ceil(len(held) / 2) if target.part.first else min(1, len(held))
        for slot in held[:want]:
            events[slot].recasts.append(target.t)
            taken.add(round(target.t, 6))

    def target_at(t: float) -> Target:
        current = targets[0]
        for target in targets:
            if target.t > t + _EPS:
                break
            current = target
        return current

    def clear(slot: str, t: float) -> bool:
        return round(t, 6) not in taken and all(
            abs(t - other) >= 0.5 * bar_sec for other in events[slot].times()
        )

    for position, slot in enumerate(slots):
        resets = sorted(set(entries(slot) + events[slot].recasts))
        if not resets:
            continue
        # A layer's first change comes early or late in its pace, by its place.
        share = 0.5 + 0.5 * position / max(1, len(slots))
        t = resets[0]
        due = t + _preset_bars(target_at(t)) * bar_sec * share
        while due < duration_sec - bar_sec:
            later = [x for x in resets if t + _EPS < x <= due + _EPS]
            if later:
                t = later[0]
                due = t + _preset_bars(target_at(t)) * bar_sec
                continue
            when = _grid_after(due - 0.25 * bar_sec, plan.bars, bar_sec, 1)
            for _try in range(4):
                if clear(slot, when):
                    break
                when = _grid_after(when, plan.bars, bar_sec, 1)
            if when >= duration_sec - 0.5 * bar_sec:
                break
            if not on_through(slot, when):
                # Off here: the clock waits for the layer's next entry.
                following = [x for x in resets if x > when + _EPS]
                if not following:
                    break
                t = following[0]
            elif clear(slot, when):
                events[slot].recasts.append(when)
                taken.add(round(when, 6))
                t = when
            else:
                # Busy for a while: try again a bar later.
                due = when + bar_sec
                continue
            due = t + _preset_bars(target_at(t)) * bar_sec
