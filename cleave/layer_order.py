"""The one order of a project's layers, front to back, with the Post-FX line in it.

Each entry is a row key: a visualizer's slot, or ``text_layer:<id>``. One more,
:data:`POST_FX_LINE`, parts the layers above it, which Post-FX and the Washout
Guards leave alone, from those below, which are the picture they work on.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass

# The line's key, and its id and type in the project file.
POST_FX_LINE = "post_fx"

_TEXT_LAYER_PREFIX = "text_layer:"


def text_layer_key(layer_id: str) -> str:
    return f"{_TEXT_LAYER_PREFIX}{layer_id}"


def text_layer_id_of(key: str | None) -> str | None:
    """The id of the text layer *key* names, or None for any other key."""
    if key is None or not key.startswith(_TEXT_LAYER_PREFIX):
        return None
    return key[len(_TEXT_LAYER_PREFIX) :]


def is_visualizer_key(key: str) -> bool:
    return key != POST_FX_LINE and text_layer_id_of(key) is None


def visualizer_slots(order: Iterable[str]) -> tuple[str, ...]:
    """The visualizers in *order*, front to back."""
    return tuple(key for key in order if is_visualizer_key(key))


def complete_layer_order(order: Iterable[str], text_ids: Iterable[str]) -> list[str]:
    """*order* with what it leaves out: text layers go in front of everything,
    and the line in front of the first visualizer."""
    full = list(order)
    missing = [key for key in map(text_layer_key, text_ids) if key not in full]
    full[:0] = missing
    if POST_FX_LINE not in full:
        first = next(
            (index for index, key in enumerate(full) if is_visualizer_key(key)),
            len(full),
        )
        full.insert(first, POST_FX_LINE)
    return full


def moved_among(order: Sequence[str], like: Sequence[str], key: str, target: int) -> list[str]:
    """*order* with *key* at *target* among *like*, the part of the order that
    counts as places: all of it, or the visualizers alone. It lands next to the
    entry now there, on the far side, and every other one keeps its place."""
    index = like.index(key)
    if target == index:
        return list(order)
    passed = like[target]
    moved = [other for other in order if other != key]
    at = moved.index(passed)
    moved.insert(at + 1 if target > index else at, key)
    return moved


# --- The split screen group -------------------------------------------------
#
# While split screen is on, the visualizers in it are next to each other in the
# order. That run is the group's place, so the order holds no entry for it.

# The key of the group's own row, in a list of layers. Never in the order.
SPLIT_SCREEN = "split_screen"


@dataclass(frozen=True)
class Arrangement:
    """An order, and the visualizers of it that are in the split screen, front
    to back. Without split screen there is no group, and *group* is None."""

    order: tuple[str, ...]
    group: tuple[str, ...] | None = None

    def listed(self) -> tuple[str, ...]:
        """The order as a list shows it, with the group's own row in front of its
        visualizers, or at the back while it has none."""
        if self.group is None:
            return self.order
        at = self.order.index(self.group[0]) if self.group else len(self.order)
        return (*self.order[:at], SPLIT_SCREEN, *self.order[at:])

    def place(self, key: str) -> int | None:
        """Where *key* is in the order. The group's own row has the place of its
        first visualizer, and none while it is empty."""
        if key == SPLIT_SCREEN:
            return self.order.index(self.group[0]) if self.group else None
        return self.order.index(key) if key in self.order else None


def arrangement(order: Sequence[str], group: Iterable[str] | None) -> Arrangement:
    if group is None:
        return Arrangement(tuple(order))
    members = frozenset(group)
    return Arrangement(tuple(order), tuple(key for key in order if key in members))


def is_gathered(order: Sequence[str], group: Collection[str]) -> bool:
    """Whether the visualizers of *group* are next to each other in *order*."""
    places = [index for index, key in enumerate(order) if key in group]
    return not places or places[-1] - places[0] + 1 == len(places)


def gathered(order: Sequence[str], group: Collection[str]) -> list[str]:
    """*order* with the visualizers of *group* brought to the rearmost of them.
    What was between them ends up in front, so the split does not cover it."""
    members = [key for key in order if key in group]
    if not members:
        return list(order)
    rest = [key for key in order if key not in group]
    behind = len(order) - 1 - order.index(members[-1])
    at = len(rest) - behind
    return [*rest[:at], *members, *rest[at:]]


def moves(start: Arrangement, key: str, *, can_join: bool) -> list[Arrangement]:
    """Every arrangement that moving *key* from *start* can give, front to back,
    *start* among them. *key* is a layer, the Post-FX line, or the group's own
    row, which moves its visualizers as one. The group and the line never pass
    each other. *can_join* says whether *key* may hold a region: anything else
    passes the whole group as one place.

    Beside the group there are two for one place in the order: in the group, and
    out of it.
    """
    if start.group is None:
        rest = [other for other in start.order if other != key]
        return [
            Arrangement((*rest[:at], key, *rest[at:])) for at in range(len(rest) + 1)
        ]
    if key == SPLIT_SCREEN:
        return _group_moves(start.order, start.group)
    rest = [other for other in start.order if other != key]
    group = tuple(member for member in start.group if member != key)
    first = rest.index(group[0]) if group else len(rest)
    last = first + len(group)
    found: list[Arrangement] = []
    for at in range(len(rest) + 1):
        order = (*rest[:at], key, *rest[at:])
        apart = Arrangement(order, group)
        joined = arrangement(order, (*group, key))
        if not group:
            # Alone, its own place is the group's. An empty group is at the back.
            home = key in start.group and order == start.order
            found.append(apart)
            if can_join and (home or at == len(rest)):
                found.append(joined)
        elif not first <= at <= last:
            found.append(apart)
        else:
            if at == first:
                found.append(apart)
            if can_join:
                found.append(joined)
            if at == last:
                found.append(apart)
    if key == POST_FX_LINE and group:
        found = [move for move in found if move.order.index(key) <= first]
    line = [move.order.index(POST_FX_LINE) for move in found if POST_FX_LINE in move.order]
    if not line:
        return found
    # Nothing above the line holds a region.
    return [
        move
        for move, at in zip(found, line, strict=True)
        if not move.group or move.order.index(move.group[0]) > at
    ]


def _group_moves(order: Sequence[str], group: tuple[str, ...]) -> list[Arrangement]:
    if not group:
        return []
    rest = [key for key in order if key not in group]
    front = rest.index(POST_FX_LINE) + 1 if POST_FX_LINE in rest else 0
    return [
        Arrangement((*rest[:at], *group, *rest[at:]), group)
        for at in range(front, len(rest) + 1)
    ]


def move_to_place(
    options: Sequence[Arrangement], now: Arrangement, key: str, target: int
) -> Arrangement:
    """The one of *options* with *key* at *target* in the order, or else the next
    one on in the same direction, and *now* when there is none. Where it can be in
    the group or beside it, it stays as it is now."""
    place = now.place(key)
    if place is None or place == target:
        return now
    ahead = [
        option
        for option in options
        if (at := option.place(key)) is not None
        and (at >= target if target > place else at <= target)
    ]
    if not ahead:
        return now
    nearest = ahead[0] if target > place else ahead[-1]
    same_place = [o for o in ahead if o.place(key) == nearest.place(key)]
    was_in = key in (now.group or ())
    return next(
        (o for o in same_place if (key in (o.group or ())) == was_in), nearest
    )


def dragged_to(
    start: Arrangement,
    now: Arrangement,
    key: str,
    spans: Mapping[str, tuple[float, float]],
    y: float,
    *,
    can_join: bool,
) -> Arrangement:
    """Where a drag of *key* that began at *start*, and is at *now*, goes with the
    pointer at *y*.

    *spans* are the top and bottom of each row on show, *key*'s included, and of
    the group's own row where the list has one. A row is passed once the pointer
    is beyond its centre, so rows of different heights work and the result holds
    still while the pointer stays on the dragged row. Beside the group, where one
    place is both in it and out of it, the dragged row changes sides as the
    pointer leaves it: into the group's half, or the half of the row past it.
    """
    if key not in spans:
        return now
    options = moves(start, key, can_join=can_join)
    alone = start.group is not None and not set(start.group) - {key}
    header = spans.get(SPLIT_SCREEN)
    if alone and header is None:
        # With no row for an empty group, a visualizer alone in it can only go
        # back to its own place there, and no other can join it.
        was_in = key in (start.group or ())
        options = [
            option
            for option in options
            if (key in (option.group or ())) == (was_in and option.order == start.order)
        ]
    if not options:
        return now
    units = _drag_units(now, key, spans, alone=alone, joins=can_join)
    passed = sum((top + bottom) * 0.5 < y for top, bottom in units.values())
    counts = [
        sum(_is_ahead(option, unit, key) for unit in units) for option in options
    ]
    nearest = min(counts, key=lambda count: abs(count - passed))
    beside = [o for o, count in zip(options, counts, strict=True) if count == nearest]
    if len(beside) == 1:
        return beside[0]
    if alone and header is not None:
        joined = (header[0] + header[1]) * 0.5 < y
        return next((o for o in beside if bool(o.group) == joined), beside[0])
    if now not in beside:
        came_down = now in options and options.index(now) < options.index(beside[0])
        return beside[0] if came_down else beside[-1]
    top, bottom = spans[key]
    if y < top:
        return beside[0]
    return beside[-1] if y > bottom else now


def _drag_units(
    now: Arrangement,
    key: str,
    spans: Mapping[str, tuple[float, float]],
    *,
    alone: bool,
    joins: bool,
) -> dict[str, tuple[float, float]]:
    """The rows a drag of *key* can pass, with their spans. Where it can only pass
    the whole group, that is one row, under the group's key."""
    group = tuple(member for member in now.group or () if member != key)
    shown = [member for member in group if member in spans]
    units = {
        other: spans[other]
        for other in now.order
        if other != key and other in spans and (joins or other not in group)
    }
    if key == SPLIT_SCREEN:
        # The rows behind the group are a pointer's move away, not the group's
        # whole height.
        own = spans[key]
        height = max((spans[member][1] for member in shown), default=own[1]) - own[1]
        first = now.place(key) or 0
        return {
            other: (top - height, bottom - height)
            if now.order.index(other) > first
            else (top, bottom)
            for other, (top, bottom) in units.items()
            if other not in group
        }
    if alone or not shown:
        return units
    header = spans.get(SPLIT_SCREEN)
    if joins:
        if header is not None:
            units[SPLIT_SCREEN] = header
        return units
    first_row = header if header is not None else spans[shown[0]]
    units[SPLIT_SCREEN] = (first_row[0], spans[shown[-1]][1])
    return units


def _is_ahead(option: Arrangement, unit: str, key: str) -> bool:
    """Whether the row *unit* is in front of the row *key* in *option*."""
    listed = option.listed()
    return listed.index(unit) < listed.index(key)
