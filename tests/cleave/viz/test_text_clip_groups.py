"""Editing the looks and places of several selected text clips at once."""

from __future__ import annotations

import math
from dataclasses import replace

import pygame
import pytest

from cleave.layer_order import text_layer_key
from cleave.placement import CardPlacement, Handle, scale_card
from cleave.viz.clip_selection import ClipSelection
from cleave.viz.commands import command_by_id, command_context
from cleave.viz.controls import TuningControls
from cleave.viz.inspector import build_inspector_rows
from cleave.viz.inspector_controls import run_inspector_command
from cleave.viz.navigator_context_menu import navigator_node_menu_entries
from cleave.viz.numeric_entry import begin_numeric_entry
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_spec import (
    apply_field_action,
    apply_field_choice,
    apply_field_horizontal,
    format_row_value,
    row_available,
    row_spec,
)
from cleave.viz.text_items import text_clip_look, with_look
from cleave.viz.timeline_clip_edits import select_clip, set_clip_selection
from tests.support.text_cards import (
    clip_page_ids,
    lock_text,
    put_text_layers,
    text_clip,
    text_layer,
)
from tests.support.viz import keydown, make_controls

A = text_layer_key("text_1")
B = text_layer_key("text_2")
WIDE = 16 / 9


def _styled(clip, **values):
    return with_look(clip, replace(text_clip_look(clip), **values))


def _placed(clip, *place, **more):
    return _styled(clip, placement=CardPlacement(*place, **more))


ONE = _placed(text_clip(1.0, 3.0, "one"), "centre", 0.5, 0.5)
TWO = _placed(
    _styled(text_clip(3.0, 5.0, "two"), body_font_size=50, align="left"),
    "centre",
    0.3,
    0.4,
)
THREE = _placed(text_clip(20.0, 25.0, "three"), "centre", 0.6, 0.7)
FAR = _styled(text_clip(30.0, 35.0, "far"), body_font_size=80)


@pytest.fixture
def controls() -> TuningControls:
    """ONE and TWO selected, TWO last, with THREE left out."""
    made = make_controls(("layer_1",))
    put_text_layers(made.session, [*made.session.text.text_layers, *[text_layer(ONE, TWO, THREE), text_layer(FAR, layer_id="text_2")]])
    made.navigator.select(f"layers.{A}")
    _select(made, (A, 1.0), (A, 3.0))
    return made


def _select(controls: TuningControls, *keys: tuple[str, float]) -> None:
    set_clip_selection(controls.session, ClipSelection.of(keys, keys[-1]))


def _clips(controls: TuningControls, index: int = 0):
    return controls.session.text.text_layers[index].clips


def _looks(controls: TuningControls, name: str, index: int = 0) -> list:
    return [getattr(text_clip_look(c), name) for c in _clips(controls, index)]


def _boxes(controls: TuningControls) -> list:
    """The box at rest of each clip on the first layer."""
    found = []
    selection = controls.session.timeline.clip_selection
    for clip in _clips(controls):
        select_clip(controls.session, A, clip.start)
        found.append(controls.text_layers.layer("text_1").box())
    set_clip_selection(controls.session, selection)
    return found


def _row(kind: RowKind, key: str = A) -> RowDescriptor:
    return RowDescriptor(kind, text_layer=key)


def _shown(controls: TuningControls, kind: RowKind, key: str = A) -> str:
    return format_row_value(controls.build_view_state(paused=True), _row(kind, key))


def _kinds(controls: TuningControls, page: int | None = None) -> list[RowKind]:
    view = controls.build_view_state(paused=True)
    pages = clip_page_ids(A) if page is None else (clip_page_ids(A)[page],)
    return [
        row.descriptor.kind
        for node in pages
        for row in build_inspector_rows(view, node)
        if row.descriptor is not None
    ]


def _step(controls: TuningControls, kind: RowKind, forward: bool = True) -> None:
    apply_field_horizontal(controls, _row(kind), forward, False)


def _picked(controls: TuningControls) -> list[bool]:
    """Which of the first layer's clip buttons are lit."""
    view = controls.build_view_state(paused=True)
    return [
        format_row_value(view, replace(_row(RowKind.TEXT_CLIP_PICK), clip_index=index))
        == "on"
        for index in range(len(_clips(controls)))
    ]


# --- what the pages show


def test_the_pages_name_how_many_are_selected_and_what_differs(controls) -> None:
    assert _picked(controls) == [True, True, False]
    for kind in (
        RowKind.TEXT_LAYER_BODY_FONT_SIZE,
        RowKind.TEXT_LAYER_ALIGN,
        RowKind.TEXT_LAYER_X,
        RowKind.TEXT_LAYER_Y,
    ):
        assert _shown(controls, kind) == "mixed", kind
    assert _shown(controls, RowKind.TEXT_LAYER_SCALE) == "100%"
    assert _shown(controls, RowKind.TEXT_LAYER_WRAP) == "off"
    # Alone, each reads its own.
    select_clip(controls.session, A, 1.0)
    assert _picked(controls) == [True, False, False]
    assert _shown(controls, RowKind.TEXT_LAYER_BODY_FONT_SIZE) == "30px"


def test_what_belongs_to_one_clip_is_hidden(controls) -> None:
    alone = {
        RowKind.TEXT_CLIP_TITLE,
        RowKind.TEXT_CLIP_BODY,
        RowKind.TEXT_CLIP_START,
        RowKind.TEXT_CLIP_END,
    }
    assert not alone & set(_kinds(controls))
    select_clip(controls.session, A, 1.0)
    assert alone <= set(_kinds(controls))


def test_title_style_and_slide_direction_show_when_any_clip_uses_them(controls) -> None:
    text = controls.session.text
    titled = replace(_styled(ONE, title_font_size=61), title="Name")
    sliding = with_look(
        titled,
        replace(
            text_clip_look(titled),
            animation=replace(
                titled.look.animation, type="slide", slide_direction="right"
            ),
        ),
    )
    text.text_layers[0] = text_layer(sliding, TWO, THREE)
    kinds = _kinds(controls)
    assert RowKind.TEXT_LAYER_TITLE_FONT_SIZE in kinds
    assert RowKind.TEXT_LAYER_ANIMATION_SLIDE_DIRECTION in kinds
    # From the clip that uses it, not the one selected last.
    assert _shown(controls, RowKind.TEXT_LAYER_TITLE_FONT_SIZE) == "61px"
    assert _shown(controls, RowKind.TEXT_LAYER_ANIMATION_SLIDE_DIRECTION) == "right"
    select_clip(controls.session, A, 3.0)
    kinds = _kinds(controls)
    assert RowKind.TEXT_LAYER_TITLE_FONT_SIZE not in kinds


def test_speed_shows_when_any_clip_has_a_transition(controls) -> None:
    def animated(clip, **parts):
        look = text_clip_look(clip)
        return with_look(clip, replace(look, animation=replace(look.animation, **parts)))

    still = animated(TWO, type="none", duration=3.0)
    controls.session.text.text_layers[0] = text_layer(
        animated(ONE, type="fade", duration=1.5), still, THREE
    )
    _select(controls, (A, 1.0), (A, 3.0))
    assert RowKind.TEXT_LAYER_SPEED_HEADER in _kinds(controls)
    assert _shown(controls, RowKind.TEXT_LAYER_ANIMATION_TYPE) == "mixed"
    # From the clip that uses it, not the one selected last.
    assert _shown(controls, RowKind.TEXT_LAYER_ANIMATION_DURATION) == "1.50s"
    select_clip(controls.session, A, 3.0)
    assert RowKind.TEXT_LAYER_SPEED_HEADER not in _kinds(controls)


def test_body_style_shows_when_any_clip_has_a_body(controls) -> None:
    text = controls.session.text
    bare = replace(_styled(TWO, body_font_size=70), body="", title="Name")
    other = replace(bare, start=20.0, end=25.0)
    text.text_layers[0] = text_layer(ONE, bare, other)
    kinds = _kinds(controls)
    assert RowKind.TEXT_LAYER_TITLE_HEADER in kinds
    assert RowKind.TEXT_LAYER_BODY_HEADER in kinds
    assert kinds.count(RowKind.TEXT_LAYER_ALIGN) == 1
    # From the clip that has one, not the one selected last.
    assert _shown(controls, RowKind.TEXT_LAYER_BODY_FONT_SIZE) == "30px"
    assert _shown(controls, RowKind.TEXT_LAYER_ALIGN) == "mixed"
    for keys in (((A, 3.0),), ((A, 3.0), (A, 20.0))):
        _select(controls, *keys)
        kinds = _kinds(controls)
        assert RowKind.TEXT_LAYER_TITLE_HEADER in kinds
        assert RowKind.TEXT_LAYER_BODY_HEADER not in kinds
        assert RowKind.TEXT_LAYER_BODY_FONT_SIZE not in kinds
        # It lines up a title too.
        assert kinds.count(RowKind.TEXT_LAYER_ALIGN) == 1


def test_the_gap_under_a_title_shows_when_any_clip_has_both(controls) -> None:
    gap = RowKind.TEXT_LAYER_TITLE_MARGIN_BOTTOM
    both = replace(_styled(ONE, title_margin_bottom=33), title="Name")
    bare = replace(_styled(TWO, title_margin_bottom=5), body="", title="Name")
    controls.session.text.text_layers[0] = text_layer(both, bare, THREE)
    assert gap in _kinds(controls)
    # From the one clip that uses it.
    assert _shown(controls, gap) == "33px"
    for keys in (((A, 3.0),), ((A, 20.0),), ((A, 3.0), (A, 20.0))):
        _select(controls, *keys)
        assert gap not in _kinds(controls), keys


def test_a_layer_whose_clips_were_not_selected_last_shows_a_selected_one(
    controls,
) -> None:
    _select(controls, (A, 20.0), (B, 30.0))
    layer = controls.text_layers.layer("text_1")
    # Not the clip at the playhead, which an edit would leave out.
    assert layer.clip() == THREE
    assert _picked(controls) == [False, False, True]
    layer.set_number("body_font_size", 44)
    assert _looks(controls, "body_font_size") == [30, 50, 44]
    assert _looks(controls, "body_font_size", 1) == [44]
    assert controls.session.timeline.clip_selection.count == 2


def test_a_layer_with_no_selected_clip_edits_only_its_own(controls) -> None:
    layer = controls.text_layers.layer("text_2")
    layer.set_number("body_font_size", 44)
    assert _looks(controls, "body_font_size") == [30, 50, 30]
    assert _looks(controls, "body_font_size", 1) == [44]
    assert controls.session.timeline.clip_selection.sole_start(B) == 30.0


# --- one edit, every clip


def test_a_stepped_number_moves_each_by_the_same_and_a_typed_one_sets_all(
    controls,
) -> None:
    _step(controls, RowKind.TEXT_LAYER_BODY_FONT_SIZE)
    _step(controls, RowKind.TEXT_LAYER_BODY_FONT_SIZE)
    assert _looks(controls, "body_font_size") == [32, 52, 30]
    # Only that setting is written.
    assert _looks(controls, "align") == ["centre", "left", "centre"]
    controls.undo()
    assert _clips(controls) == (ONE, TWO, THREE)
    assert not controls.edit_history.can_undo
    size = _row(RowKind.TEXT_LAYER_BODY_FONT_SIZE)
    begin_numeric_entry(controls, size, row_spec(size.kind).numeric)
    controls.inline_edit.handle_text_input("70")
    controls.inline_edit.handle_keydown(keydown(pygame.K_RETURN))
    assert _looks(controls, "body_font_size") == [70, 70, 30]
    assert controls.session.timeline.clip_selection.count == 2


def test_each_number_stays_in_its_own_range(controls) -> None:
    controls.text_layers.layer("text_1").step_number("body_font_size", -40)
    assert _looks(controls, "body_font_size") == [1, 10, 30]
    controls.text_layers.layer("text_1").step_number("x", 0.6)
    assert [round(box.x, 3) for box in _boxes(controls)] == [1.0, 0.9, 0.6]


@pytest.mark.parametrize("entered", [True, False])
def test_enter_gives_every_clip_the_number_shown(controls, entered: bool) -> None:
    size = _row(RowKind.TEXT_LAYER_BODY_FONT_SIZE)
    begin_numeric_entry(controls, size, row_spec(size.kind).numeric)
    if entered:
        controls.inline_edit.handle_keydown(keydown(pygame.K_RETURN))
        assert _looks(controls, "body_font_size") == [50, 50, 30]
    else:
        # A click elsewhere.
        controls.inline_edit.finish()
        assert _looks(controls, "body_font_size") == [30, 50, 30]


def test_a_choice_steps_from_the_clip_selected_last(controls) -> None:
    align = _row(RowKind.TEXT_LAYER_ALIGN)
    # Its own option too, which the others may not have.
    assert not apply_field_choice(controls, align, 0)
    assert apply_field_choice(controls, align, 0, mixed=True)
    assert _looks(controls, "align") == ["left", "left", "centre"]
    controls.undo()
    _step(controls, RowKind.TEXT_LAYER_ALIGN)
    assert _looks(controls, "align") == ["centre", "centre", "centre"]


def test_an_open_list_picks_the_option_it_opened_on(controls) -> None:
    fonts = row_spec(RowKind.TEXT_LAYER_BODY_FONT).choice.labels()
    if len(fonts) < 4:
        pytest.skip("needs a list of fonts")
    controls.text_layers.layer("text_2").set_number("body_font_size", 80)
    _select(controls, (A, 1.0), (A, 3.0))
    layer = controls.session.text.text_layers[0]
    controls.session.text.text_layers[0] = replace(
        layer,
        clips=(
            _styled(ONE, body_font=fonts[0]),
            _styled(TWO, body_font=fonts[2]),
            THREE,
        ),
    )
    controls.navigator.select(clip_page_ids(A)[1])
    view = controls.build_view_state(paused=True)
    row = next(
        row
        for row in build_inspector_rows(view, clip_page_ids(A)[1])
        if row.descriptor == _row(RowKind.TEXT_LAYER_BODY_FONT)
    )
    controls.inspector.open_choice(row)
    assert controls.inline_edit.choice_view.chosen == -1
    controls.inline_edit.pick_choice(2)
    assert _looks(controls, "body_font")[:2] == [fonts[2], fonts[2]]


def test_a_colour_goes_to_all_and_escape_gives_each_its_own_back(controls) -> None:
    layer = controls.session.text.text_layers[0]
    red, blue = (200, 0, 0), (0, 0, 200)
    clips = (_styled(ONE, border_colour=red), _styled(TWO, border_colour=blue), THREE)
    controls.session.text.text_layers[0] = replace(layer, clips=clips)
    row = _row(RowKind.TEXT_LAYER_BORDER_COLOUR)
    assert _shown(controls, row.kind) == "mixed"

    def pick(*greens: int) -> None:
        target = row_spec(row.kind).colour_target(controls, row)
        assert target.current == blue
        controls.inline_edit.begin_colour(row, target)
        for green in greens:
            controls.inline_edit.set_colour((0, green, 0))

    pick(1, 2)
    assert _looks(controls, "border_colour")[:2] == [(0, 2, 0)] * 2
    # Even from the colour it opened on.
    controls.inline_edit.set_colour(blue)
    controls.inline_edit.handle_keydown(keydown(pygame.K_ESCAPE))
    assert _clips(controls) == clips
    assert not controls.edit_history.can_undo
    pick(1, 2)
    controls.inline_edit.finish()
    controls.undo()
    assert _clips(controls) == clips


def test_enter_on_a_hex_value_gives_it_to_all(controls) -> None:
    layer = controls.session.text.text_layers[0]
    clips = (_styled(ONE, body_colour=(1, 2, 3)), _styled(TWO, body_colour=(4, 5, 6)))
    controls.session.text.text_layers[0] = replace(layer, clips=clips)
    row = _row(RowKind.TEXT_LAYER_BODY_COLOUR)
    row_spec(row.kind).apply_action(controls, row)
    controls.inline_edit.handle_keydown(keydown(pygame.K_RETURN))
    assert _looks(controls, "body_colour") == [(4, 5, 6)] * 2


def test_wrap_and_its_width(controls) -> None:
    layer = controls.session.text.text_layers[0]
    wrapped = _placed(TWO, "centre", 0.3, 0.4, wrap=True, wrap_width=0.5)
    controls.session.text.text_layers[0] = replace(layer, clips=(ONE, wrapped, THREE))
    assert _shown(controls, RowKind.TEXT_LAYER_WRAP) == "mixed"
    # Of the clips that wrap.
    assert _shown(controls, RowKind.TEXT_LAYER_WRAP_WIDTH) == "50%"
    _select(controls, (A, 3.0), (A, 1.0))
    width = _row(RowKind.TEXT_LAYER_WRAP_WIDTH)
    assert row_available(controls.build_view_state(paused=True), width)
    _step(controls, width.kind)
    first, second, _ = _looks(controls, "placement")
    assert first == ONE.look.placement
    assert second.wrap_width == pytest.approx(0.51)
    # Off is what the clip selected last has; picking it turns all off.
    apply_field_choice(controls, _row(RowKind.TEXT_LAYER_WRAP), 0, mixed=True)
    assert [place.wrap for place in _looks(controls, "placement")] == [False] * 3


def test_sixty_clips_change_font_in_one_step(controls) -> None:
    clips = tuple(
        _styled(text_clip(n * 2.0, n * 2.0 + 2.0, f"line {n}"), body_font_size=10 + n)
        for n in range(60)
    )
    controls.session.text.text_layers[0] = text_layer(*clips)
    controls.text_layers.select_all_clips("text_1")
    assert controls.session.timeline.clip_selection.count == 60
    before = _looks(controls, "body_font")
    controls.text_layers.layer("text_1").step_option("body_font", 1)
    after = _looks(controls, "body_font")
    assert len(set(after)) == 1 and after != before
    assert _looks(controls, "body_font_size") == [10 + n for n in range(60)]
    controls.undo()
    assert _clips(controls) == clips
    assert not controls.edit_history.can_undo


# --- locks


@pytest.mark.parametrize("whole", [False, True])
def test_a_lock_on_any_selected_clip_refuses_the_whole_edit(controls, whole) -> None:
    _select(controls, (A, 1.0), (B, 30.0), (A, 3.0))
    if whole:
        controls.session.timeline.locked = True
    else:
        lock_text(controls.session, ids=("text_2",))
        name = controls.session.text.text_layers[1].name
    before = list(controls.session.text.text_layers)
    layer = controls.text_layers.layer("text_1")
    for edit in (
        lambda: layer.step_number("body_font_size", 1),
        lambda: layer.set_number("x", 0.2),
        lambda: layer.step_option("align", 1),
        lambda: layer.set_wrap(True),
        lambda: layer.set_colour("body_colour", (1, 2, 3)),
        lambda: controls.placement.begin_drag(None),
        lambda: controls.placement.nudge(0.1, 0.0),
    ):
        controls.dismiss_notification()
        edit()
        assert controls.session.text.text_layers == before
        said = controls.notification_active().message
        assert ("timeline" if whole else name).lower() in said.lower()
    assert not controls.placement.dragging
    assert not controls.edit_history.can_undo


# --- the box on the preview


def test_a_drag_moves_each_clip_by_the_same_distance(controls) -> None:
    before = _boxes(controls)
    assert controls.placement.target().box() == before[1]
    assert controls.placement.begin_drag(None)
    # Out and back again: every update starts from where the drag began.
    for dx, dy in ((0.9, 0.9), (0.1, 0.05)):
        controls.placement.drag_by(dx, dy, frame_aspect=WIDE, near=None)
    controls.placement.end_drag()
    after = _boxes(controls)
    for was, now, moved in zip(before, after, (True, True, False), strict=True):
        assert now.x - was.x == pytest.approx(0.1 if moved else 0.0, abs=1e-4)
        assert now.y - was.y == pytest.approx(0.05 if moved else 0.0, abs=1e-4)
    controls.undo()
    assert _clips(controls) == (ONE, TWO, THREE)
    assert not controls.edit_history.can_undo


def test_a_corner_scales_each_clip_by_the_same_factor(controls) -> None:
    layer = controls.session.text.text_layers[0]
    double = _placed(ONE, "centre", 0.5, 0.5, scale=2.0)
    controls.session.text.text_layers[0] = replace(layer, clips=(double, TWO, THREE))
    before = _boxes(controls)
    assert controls.placement.begin_drag(Handle(1, 1))
    controls.placement.drag_by(0.02, 0.02, frame_aspect=WIDE, near=None)
    first, second, third = _looks(controls, "placement")
    assert second.scale > 1.0
    assert first.scale / 2.0 == pytest.approx(second.scale)
    assert third == THREE.look.placement
    for was, now in zip(before[:2], _boxes(controls)[:2], strict=True):
        # The corner opposite stays put.
        assert now.x - now.width / 2 == pytest.approx(was.x - was.width / 2, abs=1e-4)
        assert now.y - now.height / 2 == pytest.approx(was.y - was.height / 2, abs=1e-4)
    controls.placement.cancel_drag()
    assert _clips(controls) == (double, TWO, THREE)


def test_a_side_moves_by_the_same_distance_on_each_clip(controls) -> None:
    before = _boxes(controls)
    assert controls.placement.begin_drag(Handle(-1, 0))
    controls.placement.drag_by(-0.1, 0.0, frame_aspect=WIDE, near=None)
    controls.placement.end_drag()
    for was, now in zip(before[:2], _boxes(controls)[:2], strict=True):
        assert now.width - was.width == pytest.approx(0.1, abs=2e-3)
    assert [place.wrap for place in _looks(controls, "placement")] == [
        True,
        True,
        False,
    ]


def test_scaling_stops_at_each_clips_own_limit() -> None:
    small = CardPlacement("centre", 0.5, 0.5)
    wide = replace(small, wrap=True, wrap_width=0.5)
    assert scale_card(small, 10.0).scale == 4.0
    assert scale_card(wide, 3.0) == replace(wide, scale=2.0, wrap_width=1.0)


def test_nudges_fold_with_the_pages_own_steps(controls) -> None:
    controls.placement.nudge(0.01, 0.0)
    _step(controls, RowKind.TEXT_LAYER_X)
    after = _boxes(controls)
    assert [round(box.x, 3) for box in after] == [0.52, 0.32, 0.6]
    controls.undo()
    assert _clips(controls) == (ONE, TWO, THREE)
    assert not controls.edit_history.can_undo


def test_a_grid_spot_takes_every_clip(controls) -> None:
    controls.placement.pick_spot("bottom-left")
    controls.placement.end_pick()
    first, second, third = _looks(controls, "placement")
    assert (first.anchor, first.x, first.y) == (second.anchor, second.x, second.y)
    assert first.anchor == "bottom-left"
    assert third == THREE.look.placement
    controls.undo()
    assert _clips(controls) == (ONE, TWO, THREE)


def test_a_drag_does_not_line_up_with_the_clips_it_moves(controls) -> None:
    placement = controls.placement
    boxes = _boxes(controls)
    others = placement._other_boxes(placement.target())
    assert boxes[0] not in others and boxes[1] not in others
    # THREE is the next clip that stays put.
    assert boxes[2] in others


# --- selecting them


def test_select_all_clips_is_on_every_clip_page_and_takes_one_layer(controls) -> None:
    controls.navigator.select(clip_page_ids(A)[0])
    select_clip(controls.session, A, 3.0)
    view = controls.build_view_state(paused=True)
    for page in clip_page_ids(A):
        buttons = build_inspector_rows(view, page)[0].buttons
        assert buttons[0].kind is RowKind.TEXT_CLIP_PICK_ALL, page
    apply_field_action(controls, buttons[0])
    selection = controls.session.timeline.clip_selection
    assert selection.on_slot(A) == (1.0, 3.0, 20.0) and selection.slots() == (A,)
    # The clip on show stays so.
    assert selection.anchor == (A, 3.0)


def test_the_menu_selects_the_clips_of_its_own_layer(controls) -> None:
    def item():
        entries = navigator_node_menu_entries(controls, f"layers.{B}", lambda _id: None)
        return next(e for e in entries if getattr(e, "id", "") == "navigator.text.select_clips")

    item().run()
    assert controls.session.timeline.clip_selection.sorted_keys() == ((B, 30.0),)
    controls.session.text.text_layers[1] = text_layer(layer_id="text_2")
    assert not item().enabled


def test_delete_asks_about_every_selected_clip(controls) -> None:
    delete = command_by_id("text_layer.delete_clip")
    assert delete.label_in(command_context(controls)).startswith("Delete clips")
    run_inspector_command(controls, delete.id)
    assert "2 clips" in controls.modal_host.view_state().message
    assert _clips(controls) == (ONE, TWO, THREE)
    controls.modal_host.handle_keydown(keydown(pygame.K_ESCAPE))
    select_clip(controls.session, A, 1.0)
    assert delete.label_in(command_context(controls)).startswith("Delete clip…")


def test_an_empty_layer_still_reads_and_does_nothing(controls) -> None:
    put_text_layers(controls.session, [*controls.session.text.text_layers, text_layer(layer_id="text_3")])
    layer = controls.text_layers.layer("text_3")
    layer.step_number("x", 0.1)
    layer.set_wrap(True)
    assert not controls.edit_history.can_undo
    view = controls.build_view_state(paused=True)
    row = _row(RowKind.TEXT_LAYER_X, text_layer_key("text_3"))
    assert math.isclose(float(format_row_value(view, row).rstrip("%")), 50.0)
