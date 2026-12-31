"""Moving any layer, or the Post-FX line, in the one order of layers."""

from __future__ import annotations

from unittest.mock import patch

import pygame
import pytest

from cleave.layer_order import POST_FX_LINE, text_layer_key
from cleave.viz.drag_reorder import RowDragGesture
from cleave.viz.inspector import build_inspector_rows
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_spec import apply_field_action, format_row_value
from cleave.viz.session import set_layer_order
from tests.support.text_cards import lock_text, put_text_layers, text_clip, text_layer
from tests.support.timeline_strip import LOW, TOP, ComposedStrip
from tests.support.viz import keydown, make_controls

A = text_layer_key("a")
B = text_layer_key("b")
LINE = POST_FX_LINE
ONE = text_clip(1.0, 2.0, "one")


@pytest.fixture
def controls():
    controls = make_controls(("layer_1", "layer_2"))
    put_text_layers(
        controls.session,
        [
            *controls.session.text.text_layers,
            text_layer(ONE, layer_id="a"),
            text_layer(ONE, layer_id="b"),
        ],
    )
    assert controls.session.layer_order == [A, B, LINE, "layer_1", "layer_2"]
    return controls


def _said(controls) -> str:
    said = controls.notification_active()
    return "" if said is None else said.message


@pytest.mark.parametrize(
    ("key", "target", "after"),
    [
        (A, 4, [B, LINE, "layer_1", "layer_2", A]),
        ("layer_2", 0, ["layer_2", A, B, LINE, "layer_1"]),
        (LINE, 0, [LINE, A, B, "layer_1", "layer_2"]),
        (LINE, 4, [A, B, "layer_1", "layer_2", LINE]),
        (B, 2, [A, LINE, B, "layer_1", "layer_2"]),
    ],
)
def test_anything_moves_anywhere_as_one_undo_step(controls, key, target, after) -> None:
    session = controls.session
    before = list(session.layer_order)
    controls.layer_rows.move_to(key, target)
    assert session.layer_order == after
    controls.undo()
    assert session.layer_order == before
    assert not controls.edit_history.can_undo
    controls.redo()
    assert session.layer_order == after


@pytest.mark.parametrize("key", [A, "layer_2", LINE])
def test_a_drag_holds_its_step_until_it_ends(controls, key) -> None:
    session, rows = controls.session, controls.layer_rows
    before = list(session.layer_order)
    rows.enter_move_mode(key)
    assert rows.moving == key
    for target in (0, 4, 1):
        rows.move_to(key, target)
        assert session.layer_order.index(key) == target
    assert rows.order_before_move() == before
    assert not controls.edit_history.can_undo
    rows.cancel_move_mode()
    assert session.layer_order == before
    assert (rows.moving, rows.order_before_move()) == (None, None)

    rows.enter_move_mode(key)
    rows.move_to(key, 3)
    rows.confirm_move_mode()
    assert session.layer_order.index(key) == 3
    controls.undo()
    assert session.layer_order == before


def test_places_that_are_not_there_are_ignored(controls) -> None:
    session, rows = controls.session, controls.layer_rows
    before = list(session.layer_order)
    rows.move_to(A, 5)
    rows.move_to(A, -1)
    rows.move_to(A, 0)
    rows.move_to("missing", 0)
    rows.step(A, -1)
    rows.step("layer_2", 1)
    rows.enter_move_mode("missing")
    assert session.layer_order == before
    assert rows.moving is None
    assert not controls.edit_history.can_undo


def test_preset_curation_has_nothing_to_reorder(controls) -> None:
    controls.session.settings.editor_mode = "preset_curation"
    controls.layer_rows.enter_move_mode("layer_1")
    assert controls.layer_rows.moving is None


def test_a_layer_crosses_to_the_place_beside_the_line(controls) -> None:
    session, rows = controls.session, controls.layer_rows
    rows.cross_line(A)
    assert session.layer_order == [B, LINE, A, "layer_1", "layer_2"]
    rows.cross_line("layer_2")
    assert session.layer_order == [B, "layer_2", LINE, A, "layer_1"]
    rows.cross_line("layer_2")
    assert session.layer_order == [B, LINE, "layer_2", A, "layer_1"]


def test_only_moves_that_can_change_a_canvas_resize_them(controls) -> None:
    rows = controls.layer_rows
    with patch.object(
        controls.layer_lifecycle, "apply_preview_resolutions"
    ) as resized:
        rows.move_to(A, 4)
        assert resized.call_count == 0
        rows.move_to("layer_1", 0)
        assert resized.call_count == 1
        rows.move_to(LINE, 0)
        assert resized.call_count == 2


def test_each_lock_holds_only_its_own_row(controls) -> None:
    session, rows = controls.session, controls.layer_rows
    session.layers["layer_1"].locked = True
    lock_text(session, ids=("a",))
    before = list(session.layer_order)
    for key in (A, "layer_1"):
        controls.dismiss_notification()
        rows.step(key, 1)
        rows.enter_move_mode(key)
        assert session.layer_order == before
        assert rows.moving is None
        assert _said(controls).startswith("Unlock ")
        assert rows.drag_refusal(key) == "Locked: unlock to reorder"
    # Other rows still go past the locked ones, and so does the line.
    rows.move_to("layer_2", 0)
    rows.move_to(LINE, 4)
    assert session.layer_order == ["layer_2", A, B, "layer_1", LINE]


def test_the_post_fx_lock_holds_the_line_and_no_layer(controls) -> None:
    session, rows = controls.session, controls.layer_rows
    session.post_fx.locked = True
    rows.move_to(LINE, 0)
    assert session.layer_order.index(LINE) == 2
    assert _said(controls) == "Unlock Post-FX to move the line"
    assert rows.drag_refusal(LINE) == "Locked: unlock Post-FX to move"
    rows.cross_line("layer_1")
    assert session.above_post_fx("layer_1")
    rows.cross_line(A)
    assert not session.above_post_fx(A)


def test_a_take_holds_the_visualizers_and_the_line_but_not_text(controls) -> None:
    session, rows = controls.session, controls.layer_rows
    session.timeline.recording = True
    before = list(session.layer_order)
    for key, verb in ((LINE, "move the Post-FX line"), ("layer_1", "reorder")):
        controls.dismiss_notification()
        rows.step(key, 1)
        assert session.layer_order == before
        assert _said(controls).startswith("Stop recording to ")
        assert verb in _said(controls)
    rows.move_to(A, 4)
    assert session.layer_order == [B, LINE, "layer_1", "layer_2", A]


def test_a_mixer_card_passes_what_the_mixer_leaves_out_only_with_a_card(
    controls,
) -> None:
    session, rows = controls.session, controls.layer_rows
    before = ["layer_1", A, LINE, B, "layer_2"]
    set_layer_order(session, before)
    rows.enter_move_mode("layer_1")
    first, second = (0.0, 40.0), (50.0, 90.0)
    for y in (-20.0, 20.0, 45.0, 60.0):
        rows.drag_to("layer_1", {"layer_1": first, "layer_2": second}, y)
        assert session.layer_order == before
    rows.drag_to("layer_1", {"layer_1": first, "layer_2": second}, 80.0)
    after = [A, LINE, B, "layer_2", "layer_1"]
    assert session.layer_order == after
    for y in (80.0, 120.0):
        rows.drag_to("layer_1", {"layer_2": first, "layer_1": second}, y)
        assert session.layer_order == after
    # Back over the card it passed, it is where it began.
    rows.drag_to("layer_1", {"layer_2": first, "layer_1": second}, 10.0)
    assert session.layer_order == before


def test_the_mixer_draws_the_line_between_cards_on_different_sides(controls) -> None:
    session = controls.session

    def cards() -> list[str]:
        rows = build_inspector_rows(controls.build_view_state(paused=True), "mixer")
        return [
            "line" if row.post_fx_line else row.descriptor.slot
            for row in rows
            if row.post_fx_line
            or (row.descriptor and row.descriptor.kind is RowKind.MIXER_CHANNEL)
        ]

    assert cards() == ["layer_1", "layer_2"]
    set_layer_order(session, [A, "layer_1", B, LINE, "layer_2"])
    assert cards() == ["layer_1", "line", "layer_2"]


def test_m_moves_a_layer_one_place_at_a_time_past_the_line(controls) -> None:
    session = controls.session
    controls.navigator.select("layer:layer_1")
    controls.navigator.handle_hotkey(keydown(pygame.K_m))
    assert controls.layer_rows.moving == "layer_1"
    controls.handle_move_mode_keydown(keydown(pygame.K_UP))
    assert session.layer_order == [A, B, "layer_1", LINE, "layer_2"]
    controls.handle_move_mode_keydown(keydown(pygame.K_UP))
    assert session.layer_order == [A, "layer_1", B, LINE, "layer_2"]
    controls.handle_move_mode_keydown(keydown(pygame.K_m))
    controls.undo()
    assert session.layer_order == [A, B, LINE, "layer_1", "layer_2"]


@pytest.mark.parametrize("down", [True, False])
@pytest.mark.parametrize("dragged", [0, 1, 2])
def test_a_navigator_drag_is_steady_whatever_the_heights(dragged: int, down: bool) -> None:
    """Rows as tall as an open layer beside a thin one: each pixel of the
    pointer's way moves the row on, never back."""
    heights = {"tall": 140.0, "line": 6.0, "short": 20.0}
    order = list(heights)
    key = order[dragged]

    def spans() -> list[tuple[float, float]]:
        out, y = [], 0.0
        for name in order:
            out.append((y, y + heights[name]))
            y += heights[name]
        return out

    gesture = RowDragGesture("layer", key, dragged)
    top, bottom = spans()[dragged]
    start = (top + bottom) / 2
    way = range(int(start), 170) if down else range(int(start), -5, -1)
    seen = [dragged]
    for y in way:
        # Twice at each point, as a held pointer gives the same answer.
        for _ in range(2):
            gesture.clear_spans()
            for index, (row_top, row_bottom) in enumerate(spans()):
                gesture.record_span(index, row_top, row_bottom)
            target = gesture.target(float(y))
            assert target is not None
            order.remove(key)
            order.insert(target, key)
            gesture.index = target
            seen.append(target)
    assert seen == sorted(seen, reverse=not down)
    assert seen[-1] == (2 if down else 0)


# --- the strip, with rows of the two types mixed


@pytest.fixture
def mixed() -> ComposedStrip:
    strip = ComposedStrip()
    set_layer_order(strip.session, [TOP, "layer_1", LINE, LOW, "layer_2", "layer_3"])
    strip.compose()
    return strip


def test_shift_click_skips_the_rows_of_the_other_type(mixed: ComposedStrip) -> None:
    mixed.click(TOP, 5.0)
    mixed.click(TOP, 15.0)
    mixed.click(LOW, 45.0, shift=True)
    rows = {key for key, _start in mixed.selection}
    assert rows == {TOP, LOW}


def test_paste_skips_the_rows_of_the_other_type(mixed: ComposedStrip) -> None:
    mixed.click(TOP, 15.0)
    mixed.click(LOW, 45.0, shift=True)
    copied = {key: len(mixed.clips(key)) for key in (TOP, LOW)}
    lanes = dict(mixed.session.timeline.lanes)
    mixed.controls.clip_clipboard.copy(TOP)
    mixed.controls.clip_clipboard.paste(TOP, 80.0)
    assert len(mixed.clips(TOP)) > copied[TOP]
    assert len(mixed.clips(LOW)) > copied[LOW]
    assert mixed.session.timeline.lanes == lanes


def test_a_click_reaches_the_row_that_is_drawn_there(mixed: ComposedStrip) -> None:
    mixed.click("layer_1", 15.0)
    assert mixed.selection == {("layer_1", 10.0)}
    mixed.click(LOW, 45.0)
    assert mixed.selection == {(LOW, 40.0)}


@pytest.mark.parametrize(
    ("kind", "row", "page"),
    [
        (RowKind.TRACK_POST_FX, {"slot": "layer_1"}, "layer:layer_1"),
        (RowKind.TEXT_LAYER_POST_FX, {"text_layer": B}, f"layers.{B}"),
    ],
)
def test_a_layers_page_says_whether_post_fx_applies(controls, kind, row, page) -> None:
    key = next(iter(row.values()))

    def value() -> str:
        return format_row_value(
            controls.build_view_state(paused=True), RowDescriptor(kind, **row)
        )

    set_layer_order(controls.session, [A, LINE, B, "layer_1", "layer_2"])
    controls.navigator.select(page)
    shown = [
        shown.descriptor.kind
        for shown in build_inspector_rows(controls.build_view_state(paused=True), page)
        if shown.descriptor is not None
    ]
    assert kind in shown
    assert value() == "applies"
    controls.layer_rows.cross_line(key)
    assert value() == "skipped (above the line)"
    assert apply_field_action(controls, RowDescriptor(kind, **row))
    assert controls.shell_focus.selected_id == "post_fx"
