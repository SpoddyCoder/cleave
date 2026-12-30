"""A text layer's own pages, its list of clips, and the pages of one clip."""

from __future__ import annotations

from unittest.mock import patch

import pygame
import pytest
from imgui_bundle import imgui

from cleave.layer_order import text_layer_key
from cleave.viz import shell_inspector
from cleave.viz.choice_widgets import TickButtonPart, draw_tick_button
from cleave.viz.controls import TuningControls
from cleave.viz.inspector import build_inspector_rows, page_command_ids
from cleave.viz.navigator import (
    page_tabs,
    row_node_id,
    text_clip_node_id,
    text_page_node_id,
)
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_spec import apply_field_action, format_row_value, row_label
from cleave.viz.shell_focus import ShellRegion
from cleave.viz.shell_inspector import InspectorPanel, inspector_selectable_id
from cleave.viz.shell_inspector_title import page_title, title_crumb_targets
from cleave.viz.text_items import text_clip_look
from cleave.viz.timeline_clip_edits import (
    clear_clip_selection,
    select_clip,
    toggle_clip_selected,
)
from tests.support.shell import draw_shell, headless_shell_host
from tests.support.text_cards import lock_text, put_text_layers, text_clip, text_layer
from tests.support.viz import keydown, make_controls

A = text_layer_key("text_1")
B = text_layer_key("text_2")
LAYER = row_node_id(A)
CLIP = text_clip_node_id(A)
LAYER_STYLE = text_page_node_id(A, "style")
CLIP_STYLE = text_clip_node_id(A, "style")
STARTS = (1.0, 3.0, 20.0)


@pytest.fixture
def controls() -> TuningControls:
    made = make_controls(("layer_1",))
    put_text_layers(made.session, [*made.session.text.text_layers, *[
            text_layer(
                text_clip(1.0, 3.0, "one"),
                text_clip(3.0, 5.0, "two\nlines", "Name"),
                text_clip(20.0, 25.0, "three"),
            ),
            text_layer(text_clip(30.0, 35.0, "far"), layer_id="text_2"),
        ]])
    made.navigator.select(LAYER)
    return made


def _view(controls: TuningControls):
    return controls.build_view_state(paused=True)


def _open_id(controls: TuningControls) -> str:
    return controls.shell_focus.selected_id


def _selected(controls: TuningControls) -> set[tuple[str, float]]:
    return set(controls.session.timeline.clip_selection.clips)


def _rows(controls: TuningControls, page: str) -> list[RowDescriptor]:
    return [
        row.descriptor
        for row in build_inspector_rows(_view(controls), page)
        if row.descriptor is not None
    ]


def _button(index: int) -> RowDescriptor:
    return RowDescriptor(RowKind.TEXT_CLIP_PICK, text_layer=A, clip_index=index)


ALL = RowDescriptor(RowKind.TEXT_CLIP_PICK_ALL, text_layer=A)


def _picked(controls: TuningControls) -> list[bool]:
    view = _view(controls)
    return [format_row_value(view, _button(index)) == "on" for index in range(3)]


def _sizes(controls: TuningControls) -> list[int]:
    clips = controls.session.text.text_layers[0].clips
    return [text_clip_look(clip).body_font_size for clip in clips]


def test_the_layers_page_lists_its_clips_and_no_clips_settings(controls) -> None:
    view = _view(controls)
    rows = _rows(controls, LAYER)
    listed = [row for row in rows if row.kind is RowKind.TEXT_LAYER_CLIP]
    assert [(row_label(view, row), format_row_value(view, row)) for row in listed] == [
        ("1  00:01.00", "one"),
        ("2  00:03.00", "Name · two lines"),
        ("3  00:20.00", "three"),
    ]
    assert not {row.kind for row in rows} & {
        RowKind.TEXT_CLIP_TITLE,
        RowKind.TEXT_CLIP_BODY,
        RowKind.TEXT_CLIP_START,
    }
    assert page_command_ids(view, LAYER) == ("text_layer.add_clip", "text_layer.delete")


@pytest.mark.parametrize("locked", (False, True))
def test_a_listed_clip_opens_its_own_page(controls, locked: bool) -> None:
    lock_text(controls.session, locked)
    row = RowDescriptor(RowKind.TEXT_LAYER_CLIP, text_layer=A, clip_index=1)
    assert apply_field_action(controls, row)
    assert _open_id(controls) == CLIP
    assert controls.shell_focus.region is ShellRegion.INSPECTOR
    # On the clip's own button, not the first.
    assert controls.shell_focus.inspector_cursor == _button(1)
    assert _selected(controls) == {(A, 3.0)}
    assert _picked(controls) == [False, True, False]
    # The page outlives a frame, and Back returns to the layer.
    controls.navigator.reconcile()
    controls.tick(0.1)
    assert _open_id(controls) == CLIP
    controls.navigator.follow_link(LAYER)
    assert _open_id(controls) == LAYER


def test_clip_pages_have_their_own_tabs_and_title(controls) -> None:
    session = controls.session
    select_clip(session, A, 3.0)
    tabs = page_tabs(session, CLIP_STYLE)
    assert [(tab.label, tab.active) for tab in tabs] == [
        ("Main", False),
        ("Style", True),
        ("Placement", False),
        ("Animation", False),
    ]
    assert tabs[0].page_id == CLIP
    title = page_title(session, set(), CLIP_STYLE, 0.0)
    assert title == "Layers > TXT 1: Lyrics > Clip 2 > Style"
    assert title_crumb_targets(CLIP_STYLE, title) == ("layers", LAYER, CLIP, CLIP_STYLE)
    # With none selected it follows the playhead, as the page does.
    clear_clip_selection(session)
    assert page_title(session, set(), CLIP, 21.0) == "Layers > TXT 1: Lyrics > Clip 3"
    controls.text_layers.select_all_clips("text_1")
    assert page_title(session, set(), CLIP, 0.0) == "Layers > TXT 1: Lyrics > 3 clips"
    # The layer's row stands for them in the navigator, and stays closed.
    controls.shell_focus.nav_expanded.discard(LAYER)
    controls.navigator.select(CLIP_STYLE)
    assert controls.navigator.lit_row_id() == LAYER
    assert LAYER not in controls.shell_focus.nav_expanded


@pytest.mark.parametrize("page", ("style", "placement", "animation"))
def test_a_layers_look_page_selects_every_clip(controls, page: str) -> None:
    select_clip(controls.session, B, 30.0)
    controls.navigator.select(text_page_node_id(A, page))
    assert _selected(controls) == {(A, start) for start in STARTS}
    view = _view(controls)
    rows = _rows(controls, text_page_node_id(A, page))
    assert rows[0] == ALL
    assert format_row_value(view, ALL) == "on"
    assert _picked(controls) == [True, True, True]
    assert page_command_ids(view, text_page_node_id(A, page)) == ()


def test_an_edit_on_a_layers_look_page_changes_every_clip(controls) -> None:
    before = _sizes(controls)
    controls.navigator.select(LAYER_STYLE)
    controls.text_layers.layer("text_1").step_number("body_font_size", 2)
    assert _sizes(controls) == [size + 2 for size in before]
    controls.undo()
    controls.tick(0.1)
    assert _sizes(controls) == before
    assert _open_id(controls) == LAYER_STYLE


def test_back_to_a_layers_look_page_selects_every_clip_again(controls) -> None:
    controls.navigator.select(LAYER_STYLE)
    controls.open_text_clip(A, 0)
    assert _selected(controls) == {(A, 1.0)}
    controls.navigator.show_in_place(LAYER_STYLE)
    assert _selected(controls) == {(A, start) for start in STARTS}


def test_a_look_page_follows_a_narrower_selection(controls) -> None:
    controls.navigator.select(LAYER_STYLE)
    select_clip(controls.session, A, 3.0)
    controls.tick(0.1)
    assert _open_id(controls) == CLIP_STYLE
    # A selection on the layer's own page leaves it there.
    controls.navigator.select(LAYER)
    select_clip(controls.session, A, 1.0)
    controls.tick(0.1)
    assert _open_id(controls) == LAYER


def test_a_take_holds_the_selection_and_the_page_says_so(controls) -> None:
    controls.session.timeline.recording = True
    controls.navigator.select(LAYER_STYLE)
    controls.tick(0.1)
    assert _selected(controls) == set()
    assert _picked(controls) == [True, False, False]
    assert apply_field_action(controls, _button(1))
    assert _picked(controls) == [True, False, False]
    assert controls.notification_active().message == "Stop recording to select clips"
    controls.session.timeline.recording = False
    controls.tick(0.1)
    assert _picked(controls) == [True, True, True]


def test_deleting_the_last_clip_returns_to_the_layer(controls) -> None:
    controls.navigator.select(row_node_id(B))
    controls.open_text_clip(B, 0)
    controls.delete_text_clip(B)
    controls.modal_host.handle_keydown(keydown(pygame.K_LEFT))
    controls.modal_host.handle_keydown(keydown(pygame.K_RETURN))
    assert controls.session.text.text_layers[1].clips == ()
    controls.tick(0.1)
    assert _open_id(controls) == row_node_id(B)
    # With no clips, a look page has only a button to add one.
    page = text_page_node_id(B, "style")
    controls.navigator.select(page)
    controls.tick(0.1)
    assert _open_id(controls) == page
    assert page_command_ids(_view(controls), page) == ("text_layer.add_clip",)


def test_all_takes_every_clip_then_goes_back_to_one(controls) -> None:
    controls.navigator.select(CLIP_STYLE)
    select_clip(controls.session, A, 3.0)
    (row, *_) = build_inspector_rows(_view(controls), CLIP_STYLE)
    assert row.buttons == (ALL, *(_button(index) for index in range(3)))
    assert format_row_value(_view(controls), ALL) == "off"
    apply_field_action(controls, ALL)
    assert _picked(controls) == [True, True, True]
    assert format_row_value(_view(controls), ALL) == "on"
    apply_field_action(controls, ALL)
    assert _picked(controls) == [False, True, False]
    assert _open_id(controls) == CLIP_STYLE


def test_a_layers_main_page_is_for_every_clip_until_one_is_left_out(controls) -> None:
    (row, *_) = build_inspector_rows(_view(controls), LAYER)
    assert row.buttons and row.all_on
    controls.set_shell_region(ShellRegion.INSPECTOR)
    controls.shell_focus.inspector_cursor = _button(1)
    # Whatever the strip had selected, the press starts from them all.
    select_clip(controls.session, A, 1.0)
    apply_field_action(controls, _button(1))
    controls.tick(0.1)
    assert _open_id(controls) == CLIP
    assert _picked(controls) == [True, False, True]
    kinds = [row.kind for row in _rows(controls, CLIP)]
    assert RowKind.TEXT_CLIP_SEVERAL_NOTE in kinds
    assert RowKind.TEXT_CLIP_BODY not in kinds
    # All of them again is the layer's page, with the keys on the same button.
    apply_field_action(controls, _button(1))
    controls.tick(0.1)
    assert _open_id(controls) == LAYER
    assert controls.shell_focus.inspector_cursor == _button(1)
    # All goes to one clip, which has its text.
    apply_field_action(controls, ALL)
    controls.tick(0.1)
    assert _open_id(controls) == CLIP
    assert _picked(controls).count(True) == 1
    assert RowKind.TEXT_CLIP_BODY in [row.kind for row in _rows(controls, CLIP)]


def test_a_layers_only_clip_has_no_all_and_stays_on_its_page(controls) -> None:
    page = text_clip_node_id(B)
    only = RowDescriptor(RowKind.TEXT_CLIP_PICK, text_layer=B, clip_index=0)
    controls.navigator.select(page)
    select_clip(controls.session, B, 30.0)
    controls.tick(0.1)
    assert _open_id(controls) == page
    assert build_inspector_rows(_view(controls), page)[0].buttons == (only,)


def test_selecting_every_clip_on_the_strip_keeps_the_strips_focus(controls) -> None:
    controls.navigator.select(CLIP)
    controls.set_shell_region(ShellRegion.TIMELINE)
    controls.text_layers.select_all_clips("text_1")
    controls.tick(0.1)
    assert _open_id(controls) == LAYER
    assert controls.shell_focus.region is ShellRegion.TIMELINE


@pytest.mark.parametrize("locked", (False, True))
def test_clip_buttons_choose_what_a_style_changes(controls, locked: bool) -> None:
    controls.navigator.select(LAYER_STYLE)
    lock_text(controls.session, locked)
    apply_field_action(controls, _button(1))
    controls.tick(0.1)
    # No longer every clip, so the page is the selected clips' own.
    assert _open_id(controls) == CLIP_STYLE
    assert _picked(controls) == [True, False, True]
    lock_text(controls.session, False)
    before = _sizes(controls)
    controls.text_layers.layer("text_1").step_number("body_font_size", 2)
    assert _sizes(controls) == [before[0] + 2, before[1], before[2] + 2]


def test_the_last_clip_stays_selected_and_a_message_says_why(controls) -> None:
    controls.navigator.select(CLIP_STYLE)
    # The clip at the playhead is lit though none is selected yet.
    clear_clip_selection(controls.session)
    assert _picked(controls) == [True, False, False]
    apply_field_action(controls, _button(0))
    assert _picked(controls) == [True, False, False]
    assert "Select another clip" in controls.notification_active().message
    apply_field_action(controls, _button(2))
    assert _picked(controls) == [True, False, True]
    apply_field_action(controls, _button(0))
    assert _picked(controls) == [False, False, True]


def test_keys_move_along_the_clip_buttons_and_press_them(controls) -> None:
    controls.open_text_clip(A, 0)
    controls.navigator.select(CLIP_STYLE)
    controls.shell_focus.inspector_cursor = _button(0)
    controls.set_shell_region(ShellRegion.INSPECTOR)
    keys = controls.inspector.handle_keydown
    keys(keydown(pygame.K_LEFT))
    assert controls.shell_focus.inspector_cursor == ALL
    for _ in range(4):
        keys(keydown(pygame.K_RIGHT))
    assert controls.shell_focus.inspector_cursor == _button(2)
    keys(keydown(pygame.K_LEFT))
    keys(keydown(pygame.K_RETURN))
    assert _picked(controls) == [True, True, False]
    assert controls.shell_focus.inspector_cursor == _button(1)
    keys(keydown(pygame.K_DOWN))
    assert controls.shell_focus.inspector_cursor.kind not in (ALL.kind, _button(0).kind)
    keys(keydown(pygame.K_UP))
    assert controls.shell_focus.inspector_cursor == ALL


def test_clips_selected_on_another_layer_are_counted(controls) -> None:
    def note(page: str) -> str | None:
        return build_inspector_rows(_view(controls), page)[0].status

    select_clip(controls.session, A, 1.0)
    assert note(CLIP_STYLE) is None
    toggle_clip_selected(controls.session, B, 30.0)
    assert note(CLIP_STYLE) == "+1 on other layers"
    # The layer's own page is about its clips alone.
    assert note(LAYER) is None


def test_a_clips_number_selects_it_alone(controls) -> None:
    controls.navigator.select(LAYER)
    controls.pick_only_text_clip(A, 1)
    assert _open_id(controls) == CLIP
    assert _picked(controls) == [False, True, False]
    controls.navigator.select(LAYER_STYLE)
    assert _picked(controls) == [True, True, True]
    controls.pick_only_text_clip(A, 2)
    controls.tick(0.1)
    assert _open_id(controls) == CLIP_STYLE
    assert _picked(controls) == [False, False, True]
    # Again changes nothing: it is never a way to select none.
    controls.pick_only_text_clip(A, 2)
    assert _picked(controls) == [False, False, True]
    controls.session.timeline.recording = True
    controls.pick_only_text_clip(A, 0)
    assert _picked(controls) == [False, False, True]
    assert controls.notification_active().message == "Stop recording to select clips"


@pytest.mark.parametrize(
    ("share", "picked"),
    # Of the button's width: beside the number, then on the tick box.
    ((0.08, [False, True, False]), (0.7, [True, False, True])),
)
def test_a_click_beside_the_number_or_on_the_tick_box(
    controls, share: float, picked: list[bool]
) -> None:
    controls.navigator.select(LAYER_STYLE)
    spot: list[tuple[int, int]] = []
    lit: list[bool] = []

    def button(label: str, **kwargs):
        part = draw_tick_button(label, **kwargs)
        lit.append(kwargs["selected"])
        if label.endswith(inspector_selectable_id(_button(1))):
            low, high = imgui.get_item_rect_min(), imgui.get_item_rect_max()
            spot[:] = [
                (round(low.x + (high.x - low.x) * share), round((low.y + high.y) / 2))
            ]
        return part

    with headless_shell_host() as host:
        host.context.controls = controls
        host.inspector.draw = lambda frame: InspectorPanel.draw(host.inspector, frame)

        def frame(down: bool | None = None) -> None:
            host.set_layout(host.layout)
            if spot:
                io = imgui.get_io()
                io.add_mouse_pos_event(*spot[0])
                if down is not None:
                    io.add_mouse_button_event(0, down)
            draw_shell(host)

        with (
            patch.object(shell_inspector, "draw_tick_button", button),
            patch("pygame.mouse.get_pos", lambda: spot[0] if spot else (0, 0)),
        ):
            for down in (None, None, None, True, None, False, None, None):
                frame(down)
            assert _picked(controls) == picked
            assert controls.shell_focus.inspector_cursor == _button(1)
            # A click lights nothing; the keys do.
            lit.clear()
            frame()
            assert not any(lit)
            controls.inspector.handle_keydown(keydown(pygame.K_RIGHT))
            lit.clear()
            frame()
            assert lit == [False, False, False, True]


def test_many_clip_buttons_wrap_inside_the_panel_and_a_click_presses_one(controls) -> None:
    clips = [text_clip(n * 2.0, n * 2.0 + 2.0, f"line {n}") for n in range(60)]
    controls.session.text.text_layers[0] = text_layer(*clips)
    controls.navigator.select(LAYER_STYLE)
    pressed = _button(7)
    boxes: list[tuple[float, float, float, bool]] = []
    press = False

    def button(label: str, **kwargs) -> TickButtonPart | None:
        clicked = draw_tick_button(label, **kwargs)
        if RowKind.TEXT_CLIP_PICK.name in label:
            low, high = imgui.get_item_rect_min(), imgui.get_item_rect_max()
            right = imgui.get_window_pos().x + imgui.get_window_width()
            if "PICK_ALL" in label:
                return clicked
            boxes.append((low.y, high.x, right, kwargs["checked"]))
            hit = press and label.endswith(inspector_selectable_id(pressed))
            return TickButtonPart.TICKBOX if hit else None
        return clicked

    with headless_shell_host() as host:
        host.context.controls = controls
        host.inspector.draw = lambda frame: InspectorPanel.draw(host.inspector, frame)
        with patch.object(shell_inspector, "draw_tick_button", button):
            for press in (False, False, True, False):
                boxes.clear()
                host.set_layout(host.layout)
                draw_shell(host)
    assert len(boxes) == 60
    assert len({top for top, *_ in boxes}) > 1
    assert all(edge <= right for _, edge, right, _ in boxes)
    assert [checked for *_, checked in boxes] == [n != 7 for n in range(60)]
    assert controls.shell_focus.inspector_cursor == pressed
