"""The split screen as one group of layers: who is in it, and where it is."""

from __future__ import annotations

import pytest

from cleave.config_snapshot import persisted_session_payload
from cleave.layer_order import (
    POST_FX_LINE,
    SPLIT_SCREEN,
    Arrangement,
    dragged_to,
    gathered,
    is_gathered,
    moves,
    text_layer_key,
)
from cleave.viz.session import set_layer_order
from cleave.viz.split_group import arrangement_of, set_split_screen
from tests.support.text_cards import put_text_layers, text_clip, text_layer
from tests.support.viz import make_controls

A, B = text_layer_key("a"), text_layer_key("b")
LINE = POST_FX_LINE
V1, V2, V3, V4 = "layer_1", "layer_2", "layer_3", "layer_4"
WORDS = text_clip(1.0, 2.0, "one")


@pytest.fixture
def controls():
    """Text a in front, then the line, V1, text b, V2, V3, V4. Split screen off."""
    controls = make_controls((V1, V2, V3, V4))
    put_text_layers(
        controls.session,
        [
            *controls.session.text.text_layers,
            text_layer(WORDS, layer_id="a"),
            text_layer(WORDS, layer_id="b"),
        ],
    )
    set_layer_order(controls.session, [A, LINE, V1, B, V2, V3, V4])
    return controls


@pytest.fixture
def split(controls):
    """The same with split screen on: V1 brought in front of V2."""
    controls.layout.set_mode("split")
    controls.edit_history._undo.clear()
    return controls


def _state(controls) -> tuple:
    session = controls.session
    return (
        session.layout.mode,
        list(session.layer_order),
        {slot: (la.in_split, la.placed) for slot, la in session.layers.items()},
    )


def _said(controls) -> str:
    said = controls.notification_active()
    return "" if said is None else said.message


# --- The rules -----------------------------------------------------------


def test_gathering_goes_to_the_rearmost() -> None:
    order = [A, LINE, V1, B, V2, V3]
    assert gathered(order, {V1, V2}) == [A, LINE, B, V1, V2, V3]
    assert gathered(order, set()) == order
    assert is_gathered(gathered(order, {V1, V3}), {V1, V3})
    assert not is_gathered(order, {V1, V2})


GROUPED = Arrangement((A, LINE, V1, V2, V3, B), (V2, V3))


# Only a visualizer can join the split, and one already in it always can.
MOVES = [
    (A, False),
    (B, False),
    (LINE, False),
    (SPLIT_SCREEN, False),
    (V1, True),
    (V1, False),
    (V2, True),
]


@pytest.mark.parametrize(("key", "can_join"), MOVES)
@pytest.mark.parametrize("group", [(V2, V3), (V2,), ()])
def test_every_move_keeps_the_rules(key, can_join, group) -> None:
    start = Arrangement(GROUPED.order, group)
    options = moves(start, key, can_join=can_join)
    assert len(set(options)) == len(options)
    if key != SPLIT_SCREEN or group:
        assert start in options
    for option in options:
        assert sorted(option.order) == sorted(start.order)
        assert is_gathered(option.order, option.group)
        assert set(option.group) ^ set(group) <= {key}
        moved = [other for other in option.order if other != key]
        if key != SPLIT_SCREEN:
            assert moved == [other for other in start.order if other != key]


def test_beside_the_group_there_is_a_place_in_it_and_one_out() -> None:
    options = moves(GROUPED, V1, can_join=True)
    assert [(o.order.index(V1), V1 in o.group) for o in options] == [
        (0, False),
        (1, False),
        (2, False),
        (2, True),
        (3, True),
        (4, True),
        (4, False),
        (5, False),
    ]


# --- Switching -----------------------------------------------------------


def test_on_gathers_and_off_puts_back_each_as_one_step(controls) -> None:
    session = controls.session
    before = _state(controls)
    controls.layout.set_mode("split")
    assert session.layer_order == [A, LINE, B, V1, V2, V3, V4]
    on = _state(controls)
    controls.layout.set_mode("stack")
    assert _state(controls) == before
    controls.undo()
    assert _state(controls) == on
    controls.undo()
    assert _state(controls) == before
    controls.redo()
    assert _state(controls) == on


def test_off_keeps_the_order_once_a_layer_has_moved(split) -> None:
    split.layer_rows.move_to(B, 6)
    order = list(split.session.layer_order)
    split.layout.set_mode("stack")
    assert split.session.layer_order == order


def test_a_switch_that_renumbers_waits_for_a_take(controls) -> None:
    session = controls.session
    session.layers[V2].in_split = False
    session.timeline.recording = True
    controls.layout.set_mode("split")
    assert not session.layout.split
    assert _said(controls) == "Stop recording to turn split screen on or off"
    session.layers[V2].in_split = True
    controls.layout.set_mode("split")
    assert session.layout.split


def test_undoing_a_switch_waits_for_the_split_screen_lock_alone(controls) -> None:
    session = controls.session
    session.layers[V1].locked = True
    controls.layout.set_mode("split")
    session.layout.locked = True
    controls.undo()
    assert session.layout.split
    assert _said(controls) == "Unlock Split Screen to undo this step"
    session.layout.locked = False
    controls.undo()
    assert not session.layout.split


# --- Moving ----------------------------------------------------------------


def test_a_visualizer_over_the_split_is_not_in_it(split) -> None:
    session = split.session
    split.layer_rows.set_in_split(V3, False)
    assert session.layer_order == [A, LINE, B, V3, V1, V2, V4]
    assert session.split_group == (V1, V2, V4)
    assert not session.above_post_fx(V3)
    split.layer_rows.set_in_split(V3, True)
    assert session.split_group == (V3, V1, V2, V4)


@pytest.mark.parametrize(
    "edit",
    [
        lambda c: c.layer_rows.set_in_split(V3, False),
        lambda c: c.layer_rows.move_to(V4, 0),
        lambda c: c.layer_rows.move_to(V1, 2),
        lambda c: c.layer_rows.step(V4, 1),
        lambda c: c.layer_rows.step(SPLIT_SCREEN, -1),
        lambda c: c.layer_rows.move_to(B, 6),
        lambda c: c.layer_rows.cross_line(V2),
        lambda c: c.layer_mutations.set_placed(V2, True),
    ],
)
def test_every_move_is_one_undo_step(split, edit) -> None:
    before = _state(split)
    edit(split)
    after = _state(split)
    assert after != before
    split.undo()
    assert _state(split) == before
    assert not split.edit_history.can_undo
    split.redo()
    assert _state(split) == after


def test_steps_at_the_edge_leave_and_join(split) -> None:
    session, rows = split.session, split.layer_rows
    order = list(session.layer_order)
    rows.step(V4, 1)
    assert session.layer_order == order
    assert session.split_group == (V1, V2, V3)
    assert rows.step_refusal(V4, 1) == "Already at the back"
    rows.step(V4, -1)
    assert session.split_group == (V1, V2, V3, V4)


def test_text_passes_the_group_as_one_place(split) -> None:
    session, rows = split.session, split.layer_rows
    rows.step(B, 1)
    assert session.layer_order == [A, LINE, V1, V2, V3, V4, B]
    rows.step(B, -1)
    assert session.layer_order == [A, LINE, B, V1, V2, V3, V4]


def test_the_group_and_the_line_pass_each_other(split) -> None:
    session, rows = split.session, split.layer_rows
    rows.step(SPLIT_SCREEN, -1)
    assert session.layer_order == [A, LINE, V1, V2, V3, V4, B]
    rows.step(SPLIT_SCREEN, -1)
    above = [A, V1, V2, V3, V4, LINE, B]
    assert session.layer_order == above
    assert session.split_above_post_fx and session.split_group == (V1, V2, V3, V4)
    rows.step(LINE, -1)
    assert session.layer_order == [A, LINE, V1, V2, V3, V4, B]
    rows.cross_line(SPLIT_SCREEN)
    assert session.layer_order == above
    rows.cross_line(SPLIT_SCREEN)
    assert not session.split_above_post_fx


# --- Either side of the line -------------------------------------------------


def test_on_leaves_out_those_above_the_line_and_off_puts_them_back(controls) -> None:
    session = controls.session
    set_layer_order(session, [A, V1, LINE, V2, B, V3, V4])
    before = _state(controls)
    controls.layout.set_mode("split")
    assert session.layer_order == [A, V1, LINE, B, V2, V3, V4]
    assert session.split_group == (V2, V3, V4)
    assert not session.layers[V1].in_split
    on = _state(controls)
    controls.layout.set_mode("stack")
    assert _state(controls) == before
    controls.undo()
    assert _state(controls) == on
    controls.undo()
    assert _state(controls) == before


def test_on_with_every_one_above_the_line_splits_there(controls) -> None:
    session = controls.session
    set_layer_order(session, [A, V1, V2, V3, V4, LINE, B])
    set_split_screen(session, True)
    assert session.split_group == (V1, V2, V3, V4) and session.split_above_post_fx


def test_one_placed_out_of_an_emptied_split_brings_in_no_other(controls) -> None:
    session = controls.session
    set_layer_order(session, [A, V1, LINE, V2, B, V3, V4])
    controls.layout.set_mode("split")
    for slot in (V2, V3, V4):
        controls.layer_mutations.set_placed(slot, True)
    assert session.split_group == ()


def test_a_file_with_one_above_the_line_is_not_split_across_it(controls) -> None:
    session = controls.session
    set_layer_order(session, [A, V1, LINE, V2, B, V3, V4])
    session.layout.mode = "split"
    session.gather_split()
    assert session.layer_order == [A, V1, LINE, B, V2, V3, V4]
    assert session.split_group == (V2, V3, V4)


def test_the_locks_that_hold_a_move(split) -> None:
    session, rows = split.session, split.layer_rows
    session.layers[V2].locked = True
    rows.step(SPLIT_SCREEN, -1)
    assert session.layer_order.index(B) == 6
    rows.set_in_split(V2, False)
    assert session.layers[V2].in_split
    session.layout.locked = True
    order = list(session.layer_order)
    rows.step(SPLIT_SCREEN, 1)
    assert session.layer_order == order
    assert _said(split) == "Unlock Split Screen to move the split screen"


def test_one_brought_below_the_line_stays_out(split) -> None:
    session, rows = split.session, split.layer_rows
    rows.cross_line(V2)
    assert session.above_post_fx(V2) and not session.layers[V2].in_split
    rows.cross_line(V2)
    assert not session.above_post_fx(V2)
    assert V2 not in session.split_group
    rows.set_in_split(V2, True)
    rows.cross_line(V2)
    rows.move_to(LINE, 0)
    assert V2 not in session.split_group
    # From above the line it can go straight back in.
    rows.cross_line(V2)
    rows.set_in_split(V2, True)
    assert session.split_group == (V2, V1, V3, V4)
    assert not session.above_post_fx(V2)


def test_a_move_under_way_is_not_saved(split) -> None:
    session, rows = split.session, split.layer_rows
    split._config_save.clear_config_dirty()
    rows.enter_move_mode(V4)
    rows.step(V4, 1)
    assert rows.in_split_before_move()[V4]
    assert not session.layers[V4].in_split
    assert not split._config_save.compute_config_dirty()
    before = _state(split)
    rows.cancel_move_mode()
    assert _state(split) != before
    assert session.split_group == (V1, V2, V3, V4)


# --- Placing ---------------------------------------------------------------


def test_placing_and_unplacing_comes_back_to_its_place(split) -> None:
    session = split.session
    order = list(session.layer_order)
    split.layer_mutations.set_placed(V3, True)
    assert session.layer_order == [A, LINE, B, V3, V1, V2, V4]
    assert session.layers[V3].in_split
    split.layer_mutations.set_placed(V3, False)
    assert session.layer_order == order
    assert session.split_group == (V1, V2, V3, V4)


def test_unplacing_after_a_move_joins_the_front(split) -> None:
    session = split.session
    split.layer_mutations.set_placed(V3, True)
    split.layer_rows.move_to(V3, 0)
    split.layer_rows.cross_line(V3)
    split.layer_mutations.set_placed(V3, False)
    assert session.split_group == (V3, V1, V2, V4)


def test_placing_that_renumbers_waits_for_a_take(split) -> None:
    split.session.timeline.recording = True
    split.layer_mutations.set_placed(V3, True)
    assert not split.session.layers[V3].placed
    split.layer_mutations.set_placed(V1, True)
    assert split.session.layers[V1].placed


# --- Dragging ----------------------------------------------------------------


def _spans(now: Arrangement, *, header: bool) -> dict[str, tuple[float, float]]:
    rows = [key for key in now.listed() if header or key != SPLIT_SCREEN]
    return {key: (10.0 * i, 10.0 * i + 10.0) for i, key in enumerate(rows)}


def _drag(start, key, path, *, header, can_join=True) -> Arrangement:
    """Drag over *path*, holding still at each point: nothing may flicker."""
    now = start
    for y in path:
        for _frame in range(4):
            now = dragged_to(
                start, now, key, _spans(now, header=header), y, can_join=can_join
            )
        still = dragged_to(
            start, now, key, _spans(now, header=header), y, can_join=can_join
        )
        assert still == now, y
    return now


ALL_KEYS = [(A, False), (B, False), (LINE, False), (SPLIT_SCREEN, False), (V1, True), (V2, True), (V3, True)]


# The split screen has a row to drag only with its header shown and a group.
DRAGS = [
    (key, can_join, group, header)
    for key, can_join in ALL_KEYS
    for group in [(V2, V3), (V2,), ()]
    for header in (True, False)
    if key != SPLIT_SCREEN or (header and group)
]


@pytest.mark.parametrize(("key", "can_join", "group", "header"), DRAGS)
def test_a_drag_never_flickers(key, can_join, group, header) -> None:
    start = Arrangement((A, LINE, V1, V2, V3, B), group)
    down = [float(y) for y in range(-15, 95)]
    _drag(start, key, down, header=header, can_join=can_join)
    _drag(start, key, down[::-1], header=header, can_join=can_join)


@pytest.mark.parametrize("header", [True, False])
@pytest.mark.parametrize("key", [V1, V2, V3])
def test_a_press_that_does_not_leave_the_row_changes_nothing(key, header) -> None:
    span = _spans(GROUPED, header=header)[key]
    for y in (span[0] + 0.5, span[1] - 0.5):
        assert _drag(GROUPED, key, [y], header=header) == GROUPED


def test_a_drag_into_the_group_and_out_past_its_last_row() -> None:
    # Rows: A, line, V1, header, V2, V3, B.
    joined = _drag(GROUPED, V1, [36.0], header=True)
    assert joined.group == (V1, V2, V3)
    last = _drag(GROUPED, V1, [36.0, 46.0, 56.0], header=True)
    assert last.group == (V2, V3, V1)
    assert last.order == (A, LINE, V2, V3, V1, B)
    out = _drag(GROUPED, V1, [36.0, 46.0, 56.0, 61.0], header=True)
    assert out == Arrangement(last.order, (V2, V3))
    # Back up from there it stays out until the pointer is on the last of them.
    assert _drag(GROUPED, V1, [61.0, 55.0], header=True) == out
    assert _drag(GROUPED, V1, [61.0, 49.0], header=True) == last


def test_the_header_drags_the_group_a_row_at_a_time() -> None:
    down = _drag(GROUPED, SPLIT_SCREEN, [46.0], header=True)
    assert down.order == (A, LINE, V1, B, V2, V3)
    top = _drag(GROUPED, SPLIT_SCREEN, [1.0], header=True)
    assert top.order == (V2, V3, A, LINE, V1, B)


@pytest.mark.parametrize("key", [A, V1, B, SPLIT_SCREEN])
def test_a_folded_group_is_one_row_that_nothing_can_join(key) -> None:
    def spans(now: Arrangement) -> dict[str, tuple[float, float]]:
        rows = [row for row in now.listed() if row not in (V2, V3)]
        return {row: (10.0 * i, 10.0 * i + 10.0) for i, row in enumerate(rows)}

    seen, now = set(), GROUPED
    for y in [*range(-15, 75), *range(75, -15, -1)]:
        for _frame in range(3):
            now = dragged_to(
                GROUPED, now, key, spans(now), float(y), can_join=key == V1
            )
        assert now.group == (V2, V3)
        assert is_gathered(now.order, now.group)
        seen.add([row for row in now.listed() if row not in (V2, V3)].index(key))
    assert seen == {0, 1, 2, 3, 4}


def test_a_list_without_text_drags_the_group_past_its_cards_only() -> None:
    start = Arrangement((V1, A, LINE, V2, V3, B), (V2, V3))
    shown = (V1, SPLIT_SCREEN, V2, V3)

    def drag(now: Arrangement, y: float) -> Arrangement:
        rows = [row for row in now.listed() if row in shown]
        spans = {row: (10.0 * i, 10.0 * i + 10.0) for i, row in enumerate(rows)}
        return dragged_to(start, now, SPLIT_SCREEN, spans, y, can_join=False)

    for y in (6.0, 15.0, 39.0, 90.0):
        assert drag(start, y) == start
    up = drag(start, 1.0)
    assert up.order == (V2, V3, V1, A, LINE, B)
    assert drag(up, 30.0) == start


def test_an_empty_group_takes_a_visualizer_past_its_row() -> None:
    empty = Arrangement((A, LINE, V1, V2), ())
    assert _drag(empty, V1, [46.0], header=True).group == (V1,)
    assert _drag(empty, V1, [36.0], header=True).group == ()


# --- Files -------------------------------------------------------------------


def test_in_split_is_saved_only_when_off(split) -> None:
    split.session.layers[V2].in_split = False
    layers = persisted_session_payload(split.cfg, split.session)["layers"]
    assert {
        entry["id"]: entry["in_split"] for entry in layers if "in_split" in entry
    } == {V2: False}
    assert arrangement_of(split.session).group == (V1, V3, V4)
