"""Which visualizers are in the split screen, and where the group is.

The order of the layers and each visualizer's ``in_split`` change together, so
that the group stays next to each other in ``session.layer_order``. Everything
that changes either, or whether split screen is on, goes through here. The rules
for moving within an order are in ``cleave.layer_order``.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence

from cleave.layer_order import (
    Arrangement,
    arrangement,
    gathered,
    is_gathered,
    visualizer_slots,
)
from cleave.viz.session import TuningSession, set_layer_order
from cleave.viz.strip_rows import keeping_focus_row

Order = tuple[str, ...]


def arrangement_of(session: TuningSession) -> Arrangement:
    """The order now, and who is in the split screen."""
    return arrangement(session.layer_order, session.split_group)


def can_hold_region(session: TuningSession, key: str) -> bool:
    """Whether *key* names a visualizer that may be in the split screen: any that
    is not placed."""
    layer = session.layers.get(key)
    return layer is not None and not layer.placed


def arrange(session: TuningSession, wanted: Arrangement) -> None:
    """Put the layers in *wanted*'s order, with its visualizers and no others in
    the split screen. One that is placed keeps its own setting, which has no
    effect until it is not."""
    if wanted.group is not None:
        for slot in visualizer_slots(wanted.order):
            if can_hold_region(session, slot):
                session.layers[slot].in_split = slot in wanted.group
    _reorder(session, wanted.order)


def _reorder(session: TuningSession, order: Sequence[str]) -> None:
    with keeping_focus_row(session):
        set_layer_order(session, order)


def _remembered(
    session: TuningSession,
    memory: tuple[Order, Order] | None,
    group: Collection[str],
) -> Order | None:
    """The order *memory* goes back to, if no layer has been moved, added, or
    deleted since, and it keeps *group* together."""
    if memory is None or tuple(session.layer_order) != memory[1]:
        return None
    return memory[0] if is_gathered(memory[0], group) else None


def _order_switched(session: TuningSession, on: bool) -> Order:
    """The order with split screen turned on, which brings its visualizers
    together at the rearmost, or off, which puts them back where they were."""
    order = tuple(session.layer_order)
    if session.layout.split == on:
        return order
    if on:
        return tuple(gathered(order, session.split_members))
    return _remembered(session, session.split_memory.split_on, ()) or order


def switching_renumbers(session: TuningSession, on: bool) -> bool:
    """Whether turning split screen on or off would change the visualizers'
    numbers, which a take is played by."""
    return visualizer_slots(_order_switched(session, on)) != session.layer_z_order


def set_split_screen(session: TuningSession, on: bool) -> None:
    before, after = tuple(session.layer_order), _order_switched(session, on)
    if session.layout.split == on:
        return
    if on:
        left_out = session.leave_out_of_split()
        session.layout.mode = "split"
        _reorder(session, after)
        session.split_memory.split_on = (before, after)
        session.split_memory.left_out = left_out
        return
    memory = session.split_memory
    restores = _remembered(session, memory.split_on, ()) is not None
    session.layout.mode = "stack"
    _reorder(session, after)
    if restores:
        for slot in memory.left_out:
            session.layers[slot].in_split = True


def _beside(order: Order, group: Sequence[str], slot: str, *, inside: bool) -> Order:
    """*order* with *slot* just in front of the others of *group*. In the group or
    out of it, that is the same place. Alone, it stays where it is."""
    others = [member for member in group if member != slot]
    if not others or (not inside and order.index(slot) < order.index(others[0])):
        return order
    rest = [key for key in order if key != slot]
    at = rest.index(others[0])
    return (*rest[:at], slot, *rest[at:])


def set_in_split(session: TuningSession, slot: str, on: bool) -> None:
    """Move *slot* to the front of the split screen, or to just in front of it.
    Where it can hold no region now, only its setting changes."""
    group = session.split_group
    layer = session.layers[slot]
    if group is None or not can_hold_region(session, slot):
        layer.in_split = on
    elif (slot in group) != on:
        others = [member for member in group if member != slot]
        order = _beside(tuple(session.layer_order), others, slot, inside=on)
        arrange(session, arrangement(order, (*others, slot) if on else others))


def _order_placed(session: TuningSession, slot: str, placed: bool) -> Order:
    """The order with *slot* placed, or not."""
    order = tuple(session.layer_order)
    group = session.split_group
    layer = session.layers[slot]
    if group is None or layer.placed == placed:
        return order
    if placed:
        return _beside(order, group, slot, inside=False) if slot in group else order
    if not layer.in_split:
        return order
    held = _remembered(session, session.split_memory.placed.get(slot), (*group, slot))
    return held or _beside(order, group, slot, inside=True)


def placing_renumbers(session: TuningSession, slot: str, placed: bool) -> bool:
    """Whether placing *slot*, or not, would change the visualizers' numbers."""
    return visualizer_slots(_order_placed(session, slot, placed)) != session.layer_z_order


def set_placed(session: TuningSession, slot: str, placed: bool) -> None:
    """Place *slot*, which takes it out of the split screen to just in front of
    it, or not, which puts it back in its old place there, or at the front if the
    layers have been moved since. Its ``in_split`` stays as it is."""
    layer = session.layers[slot]
    if layer.placed == placed:
        return
    leaves = placed and slot in (session.split_group or ())
    before, after = tuple(session.layer_order), _order_placed(session, slot, placed)
    layer.placed = placed
    _reorder(session, after)
    if leaves:
        session.split_memory.placed[slot] = (before, after)
