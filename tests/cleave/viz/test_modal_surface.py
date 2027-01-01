"""Headless ModalSurface: z-order, kinds, and pointer intents. No GL window."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pygame
import pytest
from imgui_bundle import imgui

from cleave.viz.context_menu import ContextMenuState
from cleave.viz.inline_edit import InlineEditController
from cleave.viz.button_paint import ButtonState, ButtonTone, button_look
from cleave.viz.commands import CommandContext
from cleave.viz.imgui_theme import rgba
from cleave.viz.menu_bar import MenuBarState
from cleave.viz.text_edit import caret_line_column
from cleave.viz.modal import (
    ButtonRole,
    FormField,
    FormSpec,
    ModalHost,
    ModalKind,
    ModalLabeledLine,
    ModalOption,
    ModalViewState,
    TextField,
    TextFocusRegion,
)
from cleave.viz.modal_layout import (
    EDITING_HINT,
    TEXT_BUTTON_LABELS,
    caret_index_at_point,
    measure_panel,
    measure_text_panel,
    single_line_scroll_x,
    text_field_lines,
    text_max_field_lines,
    visible_field_lines,
)
from cleave.viz.modal_surface import (
    ImGuiTextMeasure,
    ModalPointerIntent,
    ModalPointerKind,
    ModalPlacement,
    ModalSurface,
    apply_modal_pointer,
)
from cleave.viz.shell_focus import ShellRegion
from cleave.viz.shell_layout import ShellLayout
from cleave.viz.progress_bar import accent_at
from cleave.viz.theme import palette, tuning_ui_metrics
from tests.support.shell import (
    Rect,
    draw_shell,
    headless_shell_host,
    mouse_down,
    mouse_motion,
    rect_center,
)
from tests.support.text_cards import CARD_1


class _Overlay:
    def __init__(self) -> None:
        self.visibility = 1.0

    def notify_input(self) -> None:
        return None


def _content_names() -> list[str]:
    lists = list(imgui.get_draw_data().cmd_lists)
    names = [
        str(draw_list._owner_name)
        for draw_list in lists
        if "Foreground" not in str(draw_list._owner_name)
    ]
    del lists
    return names


def _assert_shell_before(names: list[str], later: str) -> None:
    later_at = names.index(later)
    for name in (
        "##MainMenuBar",
        "##shell-transport",
        "##shell-navigator",
        "##shell-inspector",
        "##shell-chrome",
    ):
        assert names.index(name) < later_at, names


def _above(rect: Rect) -> tuple[int, int]:
    x, y, width, _height = rect
    return (x + width // 2, y - 1)


def _glyphs(text: str) -> int:
    """ImGui emits no quad for a space, and four vertices for every other glyph."""
    return sum(1 for char in text if char != " ")


def _pack(role: tuple[int, int, int], alpha: float = 1.0) -> int:
    return int(imgui.get_color_u32(rgba(role, alpha)))


def _lit_buttons(colors: dict[int, int]) -> int:
    """Vertices in any button tone's lit border: a focused or hovered button."""
    borders = {
        _pack(button_look(tone, state).border)
        for tone in ButtonTone
        for state in (ButtonState.HOVER, ButtonState.PRESSED)
    }
    return sum(colors.get(border, 0) for border in borders)


def _color_counts() -> dict[int, int]:
    found: dict[int, int] = {}
    for draw_list in imgui.get_draw_data().cmd_lists:
        if str(draw_list._owner_name) != "##modal":
            continue
        for index in range(draw_list.vtx_buffer.size()):
            color = int(draw_list.vtx_buffer[index].col)
            found[color] = found.get(color, 0) + 1
    return found


def _field_clip_elems(field: Rect) -> int:
    total = 0
    matched = False
    for draw_list in imgui.get_draw_data().cmd_lists:
        if str(draw_list._owner_name) != "##modal":
            continue
        for index in range(draw_list.cmd_buffer.size()):
            clip = draw_list.cmd_buffer[index].clip_rect
            if (
                abs(clip.x - field[0]) <= 1
                and abs(clip.y - field[1]) <= 1
                and abs(clip.z - (field[0] + field[2])) <= 1
                and abs(clip.w - (field[1] + field[3])) <= 1
            ):
                matched = True
                total += int(draw_list.cmd_buffer[index].elem_count)
    assert matched, field
    return total


def _contains(rect: Rect, x: int, y: int) -> bool:
    rx, ry, rw, rh = rect
    return rw > 0 and rh > 0 and rx <= x < rx + rw and ry <= y < ry + rh


def _idle(host: object, surface: ModalSurface) -> None:
    host.process_event(mouse_motion((0, 0)))
    host.top_layer.push(surface)
    draw_shell(host)


def _pointer(host: object, surface: ModalSurface, pos: tuple[int, int], *, click: bool) -> None:
    host.process_event(mouse_motion(pos))
    if click:
        host.process_event(mouse_down(pos))
    host.top_layer.push(surface)
    draw_shell(host)


def _yes_no() -> ModalViewState:
    return ModalViewState(
        kind=ModalKind.CONFIRM,
        message="Save changes?",
        options=("Yes", "No"),
        focus_index=0,
        option_roles=(ButtonRole.PRIMARY, ButtonRole.PLAIN),
    )


def _three_buttons() -> ModalViewState:
    return ModalViewState(
        kind=ModalKind.CONFIRM,
        message="Pick a layer",
        options=("Drums", "Bass", "Other"),
        focus_index=0,
        option_roles=(ButtonRole.PLAIN,) * 3,
    )


def _unsaved() -> ModalViewState:
    return ModalViewState(
        kind=ModalKind.UNSAVED_QUIT,
        message="Unsaved changes - save changes before exit?",
        options=("Save", "Don't save", "Cancel"),
        focus_index=0,
        option_roles=(ButtonRole.PRIMARY, ButtonRole.PLAIN, ButtonRole.PLAIN),
    )


def _progress() -> ModalViewState:
    return ModalViewState(
        kind=ModalKind.PROGRESS,
        message="Rendering",
        options=(),
        focus_index=0,
        labeled_lines=(ModalLabeledLine("Stem", "drums"),),
        progress_fraction=0.5,
    )


def _text() -> ModalViewState:
    return ModalViewState(
        kind=ModalKind.TEXT,
        message=None,
        options=(),
        focus_index=0,
        cta="Preset name",
        draft="Hello",
        single_line=True,
        editing=True,
        caret_index=len("Hello"),
        focus_region=TextFocusRegion.FIELD,
        button_index=0,
        caret_visible=True,
    )


def test_modal_draws_after_shell_and_scrim() -> None:
    with headless_shell_host() as host:
        host.top_layer.push(ModalSurface(_yes_no(), ImGuiTextMeasure()))
        draw_shell(host)
        names = _content_names()
        _assert_shell_before(names, "##top-scrim")
        assert names.index("##top-scrim") < names.index("##modal"), names
        del names
        window = imgui.internal.find_window_by_name("##modal")
        assert window is not None
        flags = int(window.flags)
        for name in (
            "no_title_bar",
            "no_resize",
            "no_move",
            "no_saved_settings",
            "no_nav",
        ):
            assert flags & int(getattr(imgui.WindowFlags_, name)), name
    assert not imgui.get_current_context()


@pytest.mark.parametrize(
    "view",
    [_yes_no(), _three_buttons(), _unsaved(), _progress(), _text()],
    ids=["yes_no", "three_buttons", "unsaved_quit", "progress", "text"],
)
def test_kind_renders_with_idle_mouse(view: ModalViewState) -> None:
    with headless_shell_host() as host:
        surface = ModalSurface(view, ImGuiTextMeasure())
        _idle(host, surface)
        names = _content_names()
        assert "##modal" in names
        del names
        assert surface.intent is None
        assert surface.panel_rect is not None
        assert not _contains(surface.panel_rect, 0, 0)
        screen_w, screen_h = host.imgui.display_size
        line_gap = tuning_ui_metrics().line_gap
        if view.kind == ModalKind.TEXT:
            expected = measure_text_panel(
                surface.measure,
                view,
                line_gap=line_gap,
                screen_w=screen_w,
                screen_h=screen_h,
            )
        else:
            expected = measure_panel(
                surface.measure, view, line_gap=line_gap, screen_w=screen_w
            )
        assert surface.panel_rect[2:] == expected
        assert abs(surface.panel_rect[0] - (screen_w - expected[0]) // 2) <= 1
        assert abs(surface.panel_rect[1] - (screen_h - expected[1]) // 2) <= 1
        colors = _color_counts()
        wash = _pack(palette().row_select_tint, palette().row_focused_alpha[0])
        border = _pack(palette().row_focus_edge)
        assert colors.get(_pack(accent_at(0.0)), 0) > 0
        assert colors.get(_pack(accent_at(1.0)), 0) > 0
        if view.kind == ModalKind.TEXT:
            assert colors.get(_pack(palette().disabled), 0) == 4 * _glyphs(EDITING_HINT)
            # The buttons rest in the OFF tone while the field holds the keys.
            assert colors.get(_pack(palette().off_control_text), 0) == 4 * sum(
                _glyphs(label) for label in TEXT_BUTTON_LABELS
            )
            assert colors.get(_pack(palette().highlight), 0) == 4
            assert wash not in colors
            assert border not in colors
        elif view.kind == ModalKind.PROGRESS:
            assert colors.get(_pack(palette().label), 0) == 4 * sum(
                _glyphs(line.prefix()) for line in view.labeled_lines
            )
            assert colors.get(_pack(palette().highlight), 0) == 4
            assert wash not in colors
            assert border not in colors
        else:
            assert _pack(palette().highlight) not in colors
            assert wash not in colors
            assert _lit_buttons(colors) > 0
            assert colors.get(_pack(palette().value), 0) > 0
        if view.kind == ModalKind.TEXT:
            assert surface.text_field_rect is not None
            assert len(surface.text_button_rects) == 2
            assert surface.option_rects == ()
        elif view.kind == ModalKind.PROGRESS:
            assert surface.option_rects == ()
            assert surface.text_field_rect is None
        else:
            assert len(surface.option_rects) == len(view.options)


def test_click_option_activates_that_index() -> None:
    with headless_shell_host() as host:
        surface = ModalSurface(_three_buttons(), ImGuiTextMeasure())
        _idle(host, surface)
        assert len(surface.option_rects) == 3
        _pointer(host, surface, rect_center(surface.option_rects[2]), click=True)
        assert surface.intent == ModalPointerIntent(
            ModalPointerKind.ACTIVATE_OPTION, index=2
        )


def test_click_option_runs_action_once_after_the_frame() -> None:
    ran: list[str] = []
    modal = ModalHost()
    modal.prompt_buttons(
        "Pick a layer",
        [
            ModalOption("Drums", lambda: ran.append("drums")),
            ModalOption("Bass", lambda: ran.append("bass")),
            ModalOption("Other", lambda: ran.append("other")),
        ],
    )
    view = modal.view_state()
    assert view is not None
    with headless_shell_host() as host:
        surface = ModalSurface(view, ImGuiTextMeasure())
        _idle(host, surface)
        _pointer(host, surface, rect_center(surface.option_rects[2]), click=True)
        assert ran == []
        assert modal.active
        apply_modal_pointer(modal, surface.intent)
    assert ran == ["other"]
    assert not modal.active


def test_hover_option_records_that_index() -> None:
    with headless_shell_host() as host:
        surface = ModalSurface(_three_buttons(), ImGuiTextMeasure())
        _idle(host, surface)
        _pointer(host, surface, rect_center(surface.option_rects[1]), click=False)
        assert surface.intent == ModalPointerIntent(
            ModalPointerKind.HOVER_OPTION, index=1
        )


@pytest.mark.parametrize(
    "view",
    [_yes_no(), _three_buttons(), _unsaved(), _text()],
    ids=["yes_no", "three_buttons", "unsaved_quit", "text"],
)
def test_click_outside_cancels(view: ModalViewState) -> None:
    with headless_shell_host() as host:
        surface = ModalSurface(view, ImGuiTextMeasure())
        _idle(host, surface)
        assert surface.panel_rect is not None
        _pointer(host, surface, _above(surface.panel_rect), click=True)
        assert surface.intent == ModalPointerIntent(ModalPointerKind.CANCEL)


def test_click_outside_progress_records_nothing() -> None:
    with headless_shell_host() as host:
        surface = ModalSurface(_progress(), ImGuiTextMeasure())
        _idle(host, surface)
        assert surface.panel_rect is not None
        assert surface.option_rects == ()
        _pointer(host, surface, _above(surface.panel_rect), click=True)
        assert surface.intent is None


def test_click_inside_progress_records_nothing() -> None:
    with headless_shell_host() as host:
        surface = ModalSurface(_progress(), ImGuiTextMeasure())
        _idle(host, surface)
        assert surface.panel_rect is not None
        _pointer(host, surface, rect_center(surface.panel_rect), click=True)
        assert surface.intent is None


def test_click_inside_miss_records_nothing() -> None:
    with headless_shell_host() as host:
        surface = ModalSurface(_yes_no(), ImGuiTextMeasure())
        _idle(host, surface)
        panel = surface.panel_rect
        assert panel is not None
        point = (panel[0] + panel[2] // 2, panel[1] + 1)
        assert _contains(panel, point[0], point[1])
        assert all(not _contains(rect, point[0], point[1]) for rect in surface.option_rects)
        _pointer(host, surface, point, click=True)
        assert surface.intent is None


def test_click_text_field_places_caret_at_prefix() -> None:
    view = _text()
    with headless_shell_host() as host:
        surface = ModalSurface(view, ImGuiTextMeasure())
        _idle(host, surface)
        field = surface.text_field_rect
        assert field is not None
        prefix = "Hel"
        local_x = surface.measure.size(prefix)[0]
        local_y = 1
        scroll = single_line_scroll_x(
            surface.measure,
            view.draft or "",
            view.caret_index,
            field[2],
        )
        assert scroll == 0
        screen_w = int(host.imgui.display_size[0])
        expected = caret_index_at_point(
            view.draft or "",
            text_field_lines(surface.measure, view, screen_w=screen_w),
            0,
            local_x,
            local_y,
            surface.measure,
            tuning_ui_metrics().line_gap,
            scroll,
        )
        _pointer(host, surface, (field[0] + local_x, field[1] + local_y), click=True)
        assert surface.intent == ModalPointerIntent(
            ModalPointerKind.FOCUS_TEXT_FIELD, index=0, caret_index=expected
        )
        assert expected == len(prefix)


def _fields() -> ModalHost:
    host = ModalHost()
    host.prompt_text_fields(
        "Add credits",
        (
            TextField("title", "Title", single_line=True),
            TextField("text", "One\nTwo"),
        ),
        lambda _answer: None,
    )
    return host


def _headed_fields() -> ModalHost:
    host = ModalHost()
    host.prompt_text_fields(
        "Add",
        (
            TextField("name", "Name", single_line=True, heading="Layer"),
            TextField("text", "One\nTwo", heading="Clip"),
        ),
        lambda _answer: None,
    )
    return host


def test_headings_make_the_dialog_taller_by_what_they_push_down() -> None:
    drawn = []
    with headless_shell_host() as host:
        for dialog in (_fields(), _headed_fields()):
            view = dialog.view_state()
            assert view is not None
            surface = ModalSurface(view, ImGuiTextMeasure())
            _idle(host, surface)
            assert surface.panel_rect is not None
            _, top, _, height = surface.panel_rect
            fields = [hit.press_rect[1] - top for hit in surface._text_field_hits]
            drawn.append((*fields, surface.text_button_rects[0][1] - top, height))
    name, text, buttons, height = (b - a for a, b in zip(*drawn))
    assert 0 < name < text == buttons == height


@pytest.mark.parametrize("dialog", (_fields, _headed_fields))
def test_a_dialog_with_fields_draws_each_one_inside_the_panel(dialog) -> None:
    view = dialog().view_state()
    assert view is not None
    with headless_shell_host() as host:
        surface = ModalSurface(view, ImGuiTextMeasure())
        _idle(host, surface)
        rects = [hit.press_rect for hit in surface._text_field_hits]
        assert len(rects) == 2
        assert surface.panel_rect is not None
        left, top, width, height = surface.panel_rect
        stacked = [*rects, surface.text_button_rects[0]]
        for above, below in zip(stacked, stacked[1:]):
            assert above[1] + above[3] < below[1]
        for x, y, w, h in stacked:
            assert left <= x and x + w <= left + width
            assert top <= y and y + h <= top + height


def test_a_dialog_is_wide_enough_for_a_label_and_its_tip() -> None:
    dialog = ModalHost()
    tip = "a tip much longer than the words, so that it sets the width " * 2
    dialog.prompt_text_fields(
        "Add", (TextField("name"), TextField("text", tip=tip)), lambda _a: None
    )
    view = dialog.view_state()
    assert view is not None
    label = view.text_fields[1].label
    assert label == f"text ({tip})"
    with headless_shell_host() as host:
        measure = ImGuiTextMeasure()
        surface = ModalSurface(view, measure)
        _idle(host, surface)
        assert surface.panel_rect is not None
        x = surface._text_field_hits[1].press_rect[0]
        left, _, width, _ = surface.panel_rect
        assert x + measure.size(label)[0] <= left + width


def test_a_click_reaches_the_field_under_it() -> None:
    dialog = _fields()
    view = dialog.view_state()
    assert view is not None
    with headless_shell_host() as host:
        surface = ModalSurface(view, ImGuiTextMeasure())
        _idle(host, surface)
        second = surface._text_field_hits[1].rect
        _pointer(host, surface, (second[0] + 1, second[1] + 1), click=True)
        assert surface.intent == ModalPointerIntent(
            ModalPointerKind.FOCUS_TEXT_FIELD, index=1, caret_index=0
        )


def test_long_words_keep_the_dialog_within_the_screen() -> None:
    dialog = _fields()
    dialog.focus_text_field(0, field=1)
    dialog.handle_text_input("line\n" * 80)
    view = dialog.view_state()
    assert view is not None
    with headless_shell_host() as host:
        surface = ModalSurface(view, ImGuiTextMeasure())
        _idle(host, surface)
        assert surface.panel_rect is not None
        assert surface.panel_rect[3] <= host.imgui.display_size[1] * 0.8


def test_click_confirm_activates_text_button() -> None:
    with headless_shell_host() as host:
        surface = ModalSurface(_text(), ImGuiTextMeasure())
        _idle(host, surface)
        assert len(surface.text_button_rects) == 2
        _pointer(host, surface, rect_center(surface.text_button_rects[0]), click=True)
        assert surface.intent == ModalPointerIntent(
            ModalPointerKind.ACTIVATE_TEXT_BUTTON, index=0
        )


def test_apply_modal_pointer_dispatches_each_kind() -> None:
    host = MagicMock()
    apply_modal_pointer(host, None)
    host.hover_option.assert_not_called()
    host.activate_option.assert_not_called()
    host.cancel.assert_not_called()
    host.focus_text_field.assert_not_called()
    host.hover_text_field.assert_not_called()
    host.hover_text_button.assert_not_called()
    host.activate_text_button.assert_not_called()

    apply_modal_pointer(
        host, ModalPointerIntent(ModalPointerKind.HOVER_OPTION, index=1)
    )
    host.hover_option.assert_called_once_with(1)
    apply_modal_pointer(
        host, ModalPointerIntent(ModalPointerKind.ACTIVATE_OPTION, index=0)
    )
    host.activate_option.assert_called_once_with(0)
    apply_modal_pointer(host, ModalPointerIntent(ModalPointerKind.CANCEL))
    host.cancel.assert_called_once_with()
    apply_modal_pointer(
        host,
        ModalPointerIntent(
            ModalPointerKind.FOCUS_TEXT_FIELD, index=0, caret_index=3
        ),
    )
    host.focus_text_field.assert_called_once_with(3, field=0)
    apply_modal_pointer(
        host, ModalPointerIntent(ModalPointerKind.HOVER_TEXT_FIELD, index=0)
    )
    host.hover_text_field.assert_called_once_with(0)
    apply_modal_pointer(
        host, ModalPointerIntent(ModalPointerKind.HOVER_TEXT_BUTTON, index=1)
    )
    host.hover_text_button.assert_called_once_with(1)
    apply_modal_pointer(
        host, ModalPointerIntent(ModalPointerKind.ACTIVATE_TEXT_BUTTON, index=0)
    )
    host.activate_text_button.assert_called_once_with(0)

    ran: list[str] = []
    modal = ModalHost()
    modal.prompt_confirm("Save?", "Confirm", on_confirm=lambda: ran.append("yes"))
    apply_modal_pointer(
        modal, ModalPointerIntent(ModalPointerKind.ACTIVATE_OPTION, index=0)
    )
    assert ran == ["yes"]
    assert not modal.active

    modal.prompt_confirm("Save?", "Confirm", on_confirm=lambda: None)
    apply_modal_pointer(modal, ModalPointerIntent(ModalPointerKind.CANCEL))
    assert not modal.active

    modal.prompt_text("Name", "hello", on_confirm=lambda _draft: None)
    modal.handle_keydown(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0))
    assert modal.view_state() is not None
    assert modal.view_state().editing is False
    apply_modal_pointer(
        modal,
        ModalPointerIntent(ModalPointerKind.FOCUS_TEXT_FIELD, caret_index=2),
    )
    focused = modal.view_state()
    assert focused is not None
    assert focused.editing is True
    assert focused.caret_index == 2

    modal.prompt_progress("Rendering…", fraction=0.4)
    apply_modal_pointer(modal, ModalPointerIntent(ModalPointerKind.CANCEL))
    progress = modal.view_state()
    assert modal.active
    assert progress is not None
    assert progress.kind == ModalKind.PROGRESS
    assert progress.progress_fraction == 0.4


def test_navigator_click_does_not_set_shell_region() -> None:
    with headless_shell_host() as host:
        host.top_layer.push(ModalSurface(_yes_no(), ImGuiTextMeasure()))
        draw_shell(host)
        assert host.top_layer.modal_active
        layout = host.layout
        assert layout is not None
        nav_x, nav_y, nav_w, nav_h = layout.navigator
        navigator = (nav_x + nav_w - 1, nav_y + nav_h // 2)
        host.process_event(mouse_down(navigator))
        assert host.imgui.queued_buttons == [(0, True)]
        assert host.splitters.active is None
        host.context.controls.set_shell_region.assert_not_called()


def test_modal_host_active_routes_navigator_click_before_draw() -> None:
    with headless_shell_host() as host:
        host.context.controls.modal_host.prompt_confirm("Save?", "Confirm", on_confirm=lambda: None)
        assert host.context.controls.modal_host.active
        assert not host.top_layer.modal_active
        layout = host.layout
        assert layout is not None
        nav_x, nav_y, nav_w, nav_h = layout.navigator
        navigator = (nav_x + nav_w - 1, nav_y + nav_h // 2)
        host.process_event(mouse_down(navigator))
        assert host.imgui.queued_buttons == [(0, True)]
        host.context.controls.set_shell_region.assert_not_called()


def test_right_click_does_not_activate_or_cancel() -> None:
    with headless_shell_host() as host:
        surface = ModalSurface(_three_buttons(), ImGuiTextMeasure())
        _idle(host, surface)
        option = rect_center(surface.option_rects[1])
        host.process_event(mouse_motion(option))
        host.process_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=option, button=3))
        host.top_layer.push(surface)
        draw_shell(host)
        assert surface.intent == ModalPointerIntent(
            ModalPointerKind.HOVER_OPTION, index=1
        )
        outside = _above(surface.panel_rect)
        assert surface.panel_rect is not None
        host.process_event(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=option, button=3))
        host.process_event(mouse_motion(outside))
        host.process_event(
            pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=outside, button=3)
        )
        host.top_layer.push(surface)
        draw_shell(host)
        assert surface.intent is None


def test_click_scrolled_field_uses_scroll_and_clip() -> None:
    draft = "W" * 80
    view = ModalViewState(
        kind=ModalKind.TEXT,
        message=None,
        options=(),
        focus_index=0,
        cta="Name",
        draft=draft,
        single_line=True,
        editing=True,
        caret_index=len(draft),
        focus_region=TextFocusRegion.FIELD,
        button_index=0,
        caret_visible=True,
    )
    with headless_shell_host() as host:
        surface = ModalSurface(view, ImGuiTextMeasure())
        _idle(host, surface)
        field = surface.text_field_rect
        assert field is not None
        assert surface.measure.size(draft)[0] > field[2]
        assert _field_clip_elems(field) > 0
        scroll = single_line_scroll_x(
            surface.measure, draft, view.caret_index, field[2]
        )
        assert scroll > 0
        local_x, local_y = 2, 1
        screen_w = int(host.imgui.display_size[0])
        lines = text_field_lines(surface.measure, view, screen_w=screen_w)
        line_gap = tuning_ui_metrics().line_gap
        expected = caret_index_at_point(
            draft, lines, 0, local_x, local_y, surface.measure, line_gap, scroll
        )
        unscrolled = caret_index_at_point(
            draft, lines, 0, local_x, local_y, surface.measure, line_gap, 0
        )
        assert expected != unscrolled
        _pointer(host, surface, (field[0] + local_x, field[1] + local_y), click=True)
        assert surface.intent == ModalPointerIntent(
            ModalPointerKind.FOCUS_TEXT_FIELD, index=0, caret_index=expected
        )


def test_click_multiline_field_uses_visible_window() -> None:
    lines = [f"line{index:02d}xxxx" for index in range(40)]
    draft = "\n".join(lines)
    view = ModalViewState(
        kind=ModalKind.TEXT,
        message=None,
        options=(),
        focus_index=0,
        cta="Body",
        draft=draft,
        single_line=False,
        editing=True,
        caret_index=len(draft),
        focus_region=TextFocusRegion.FIELD,
        button_index=0,
        caret_visible=True,
    )
    with headless_shell_host() as host:
        surface = ModalSurface(view, ImGuiTextMeasure())
        _idle(host, surface)
        field = surface.text_field_rect
        assert field is not None
        screen_w = int(host.imgui.display_size[0])
        screen_h = int(host.imgui.display_size[1])
        measure = surface.measure
        line_gap = tuning_ui_metrics().line_gap
        line_h = measure.get_linesize()
        field_lines = text_field_lines(measure, view, screen_w=screen_w)
        caret_line, _column = caret_line_column(draft, field_lines, view.caret_index)
        max_lines = text_max_field_lines(
            line_h=line_h,
            line_gap=line_gap,
            screen_h=screen_h,
            cta_line_count=2,
            has_error=False,
        )
        visible, visual = visible_field_lines(field_lines, caret_line, max_lines)
        clamped = max(0, min(caret_line, max(0, len(field_lines) - 1)))
        visible_start = clamped - visual
        assert visible_start > 0
        assert len(visible) < len(field_lines)
        local_x = measure.size(visible[1][:3])[0]
        local_y = (line_h + line_gap) + line_h // 2
        assert local_y < field[3]
        expected = caret_index_at_point(
            draft,
            field_lines,
            visible_start,
            local_x,
            local_y,
            measure,
            line_gap,
            0,
        )
        from_first_line = caret_index_at_point(
            draft, field_lines, 0, local_x, local_y, measure, line_gap, 0
        )
        assert expected != from_first_line
        _pointer(host, surface, (field[0] + local_x, field[1] + local_y), click=True)
        assert surface.intent == ModalPointerIntent(
            ModalPointerKind.FOCUS_TEXT_FIELD, index=0, caret_index=expected
        )


def test_caret_quad_follows_caret_visible() -> None:
    hidden = ModalViewState(
        kind=ModalKind.TEXT,
        message=None,
        options=(),
        focus_index=0,
        cta="Name",
        draft="Hello",
        single_line=True,
        editing=True,
        caret_index=5,
        focus_region=TextFocusRegion.FIELD,
        button_index=0,
        caret_visible=False,
    )
    shown = ModalViewState(
        kind=ModalKind.TEXT,
        message=None,
        options=(),
        focus_index=0,
        cta="Name",
        draft="Hello",
        single_line=True,
        editing=True,
        caret_index=5,
        focus_region=TextFocusRegion.FIELD,
        button_index=0,
        caret_visible=True,
    )
    with headless_shell_host() as host:
        surface = ModalSurface(hidden, ImGuiTextMeasure())
        _idle(host, surface)
        field = surface.text_field_rect
        assert field is not None
        hidden_elems = _field_clip_elems(field)
        assert _color_counts().get(_pack(palette().highlight), 0) == 0
        surface = ModalSurface(shown, ImGuiTextMeasure())
        _idle(host, surface)
        field = surface.text_field_rect
        assert field is not None
        assert _field_clip_elems(field) == hidden_elems + 6
        assert _color_counts().get(_pack(palette().highlight), 0) == 4


def test_text_button_colours_follow_focus() -> None:
    navigating = ModalViewState(
        kind=ModalKind.TEXT,
        message=None,
        options=(),
        focus_index=0,
        cta="Preset name",
        draft="Hello",
        single_line=True,
        editing=False,
        caret_index=0,
        focus_region=TextFocusRegion.FIELD,
        button_index=0,
        caret_visible=False,
    )
    confirming = ModalViewState(
        kind=ModalKind.TEXT,
        message=None,
        options=(),
        focus_index=0,
        cta="Preset name",
        draft="Hello",
        single_line=True,
        editing=False,
        caret_index=0,
        focus_region=TextFocusRegion.BUTTONS,
        button_index=0,
        caret_visible=False,
    )
    with headless_shell_host() as host:
        surface = ModalSurface(navigating, ImGuiTextMeasure())
        _idle(host, surface)
        colors = _color_counts()
        wash = _pack(palette().row_select_tint, palette().row_focused_alpha[0])
        border = _pack(palette().row_focus_edge)
        assert colors.get(_pack(palette().off_control_text), 0) == 4 * sum(
            _glyphs(label) for label in TEXT_BUTTON_LABELS
        )
        assert colors.get(wash, 0) == 2
        assert border in colors
        assert _lit_buttons(colors) == 0
        assert _pack(palette().highlight) not in colors
        _pointer(host, surface, rect_center(surface.text_field_rect), click=False)
        assert surface.intent == ModalPointerIntent(
            ModalPointerKind.HOVER_TEXT_FIELD, index=0
        )

        surface = ModalSurface(confirming, ImGuiTextMeasure())
        _idle(host, surface)
        colors = _color_counts()
        assert _pack(palette().off_control_text) not in colors
        assert _pack(palette().highlight) not in colors
        assert _lit_buttons(colors) > 0
        _pointer(host, surface, rect_center(surface.text_button_rects[1]), click=False)
        assert surface.intent == ModalPointerIntent(
            ModalPointerKind.HOVER_TEXT_BUTTON, index=1
        )
        _pointer(host, surface, rect_center(surface.text_button_rects[1]), click=True)
        assert surface.intent == ModalPointerIntent(
            ModalPointerKind.ACTIVATE_TEXT_BUTTON, index=1
        )


def test_hover_text_button_while_editing_keeps_the_caret() -> None:
    with headless_shell_host() as host:
        surface = ModalSurface(_text(), ImGuiTextMeasure())
        _idle(host, surface)
        _pointer(host, surface, rect_center(surface.text_button_rects[0]), click=False)
        assert surface.intent is None
        colors = _color_counts()
        wash = _pack(palette().row_select_tint, palette().row_focused_alpha[0])
        assert _lit_buttons(colors) > 0
        assert colors.get(_pack(palette().highlight), 0) == 4
        assert colors.get(_pack(palette().disabled), 0) == 4 * _glyphs(EDITING_HINT)
        assert colors.get(_pack(palette().off_control_text), 0) == 4 * _glyphs(TEXT_BUTTON_LABELS[1])
        _pointer(host, surface, rect_center(surface.text_button_rects[0]), click=True)
        assert surface.intent == ModalPointerIntent(
            ModalPointerKind.ACTIVATE_TEXT_BUTTON, index=0
        )


def _form_host_view() -> tuple[ModalHost, list[dict[str, int]]]:
    modal = ModalHost()
    confirmed: list[dict[str, int]] = []
    modal.prompt_form(
        FormSpec(
            title="Snap clips",
            body="Moves cues.",
            fields=(
                FormField("target", "snap to", ("a", "b"), 0),
                FormField("step", "proximity", ("1s", "2s"), 0),
                FormField("source", "from", ("x", "y"), 0),
            ),
            confirm_label="Go",
            on_confirm=confirmed.append,
            info=lambda values: f"target {values['target']}",
        )
    )
    return modal, confirmed


def test_form_draws_and_a_segment_click_sets_the_value() -> None:
    modal, confirmed = _form_host_view()
    with headless_shell_host() as host:
        surface = ModalSurface(modal.view_state(), ImGuiTextMeasure())
        _idle(host, surface)
        assert len(surface.option_rects) == 2
        hits = [
            hit
            for hit in surface._form_hits
            if hit.kind is ModalPointerKind.SET_FORM_VALUE and hit.row == 0
        ]
        assert len(hits) == 2
        _pointer(host, surface, rect_center(hits[1].rect), click=True)
        assert surface.intent == ModalPointerIntent(
            ModalPointerKind.SET_FORM_VALUE, index=0, value=1
        )
        apply_modal_pointer(modal, surface.intent)
        assert modal.view_state().form_rows[0].value == 1
        assert modal.view_state().form_info == "target 1"

    # The harness never releases the button, so a second click needs a new host.
    with headless_shell_host() as host:
        surface = ModalSurface(modal.view_state(), ImGuiTextMeasure())
        _idle(host, surface)
        _pointer(host, surface, rect_center(surface.option_rects[0]), click=True)
        apply_modal_pointer(modal, surface.intent)
    assert confirmed == [{"target": 1, "step": 0, "source": 0}]


def test_form_combo_click_opens_its_list_and_a_row_click_picks() -> None:
    modal = ModalHost()
    modal.prompt_form(
        FormSpec(
            title="Pick",
            fields=(FormField("shape", "shape", ("one", "two", "three", "four"), 0),),
            confirm_label="Go",
            on_confirm=lambda _values: None,
        )
    )
    with headless_shell_host() as host:
        surface = ModalSurface(modal.view_state(), ImGuiTextMeasure())
        _idle(host, surface)
        combo = next(
            hit
            for hit in surface._form_hits
            if hit.kind is ModalPointerKind.OPEN_FORM_CHOICE
        )
        _pointer(host, surface, rect_center(combo.rect), click=True)
        assert surface.intent == ModalPointerIntent(
            ModalPointerKind.OPEN_FORM_CHOICE, index=0
        )
        apply_modal_pointer(modal, surface.intent)
    assert modal.view_state().form_choice is not None

    with headless_shell_host() as host:
        surface = ModalSurface(modal.view_state(), ImGuiTextMeasure())
        _idle(host, surface)
        assert len(surface.choice_list_rows) == 4
        row = surface.choice_list_rows[2]
        _pointer(host, surface, rect_center(row), click=True)
        assert surface.intent == ModalPointerIntent(
            ModalPointerKind.PICK_FORM_CHOICE, value=2
        )
        apply_modal_pointer(modal, surface.intent)
    view = modal.view_state()
    assert view.form_choice is None
    assert view.form_rows[0].value == 2


def test_inspector_button_inline_field_and_colour_picker_draw() -> None:
    from imgui_bundle import imgui

    from cleave.viz import shell_widgets, theme
    from cleave.viz.inline_edit import ColourTarget, InlineEditController, InlineTextView
    from cleave.viz.row_kinds import RowDescriptor, RowKind

    row = RowDescriptor(RowKind.TEXT_LAYER_TITLE_COLOUR, text_layer=CARD_1)
    applied: list[object] = []
    inline = InlineEditController()
    inline.begin_colour(row, ColourTarget((10, 20, 30), applied.append, optional=True))
    drawn: list[bool] = []

    with headless_shell_host() as host:
        host.context.controls.inline_edit = inline

        def draw_inspector(_state: object) -> None:
            imgui.selectable("label##row", False)
            for error in (None, "bad value"):
                host.inspector.draw_inline_field(InlineTextView("#ffffff", 3, True, error))
            drawn.append(
                shell_widgets.draw_button(
                    "Go##button",
                    text_role=theme.palette().value,
                    selected=True,
                    enabled=True,
                )
            )
            host.inspector.values.draw_colour_picker()

        host.inspector.draw = draw_inspector
        draw_shell(host)
        draw_shell(host)
    assert drawn
    assert inline.colour_edit is not None
    assert applied == []


def _help_host_form(modal: ModalHost) -> None:
    modal.prompt_form(
        FormSpec(
            title="Generate timeline",
            fields=(
                FormField("a", "first", ("x", "y"), help=("First help.",)),
                FormField("b", "second", ("x", "y"), help=("Second help.",)),
            ),
            confirm_label="Go",
            on_confirm=lambda _values: None,
            help=("Dialog help.",),
        )
    )


def test_form_help_lifts_the_help_column_above_the_scrim() -> None:
    with headless_shell_host() as host:
        height = host.menu_bar_height_px
        host.set_layout(
            ShellLayout.compute(1280, 720, height, 0, help_width=300)
        )
        help_rect = host.layout.help
        assert help_rect[2] > 0
        modal = host.context.controls.modal_host
        _help_host_form(modal)

        def surface() -> ModalSurface:
            return ModalSurface(
                modal.view_state(),
                ImGuiTextMeasure(),
                passthrough=host.top_layer.lifted_rects,
            )

        first = surface()
        _idle(host, first)
        names = _content_names()
        assert (
            names.index("##top-scrim")
            < names.index("##shell-help")
            < names.index("##modal")
        ), names
        del names

        # A press in the help column does not cancel the dialog.
        lifted = surface()
        _pointer(host, lifted, rect_center(help_rect), click=True)
        assert lifted.intent is None

    with headless_shell_host() as host:
        modal = host.context.controls.modal_host
        _help_host_form(modal)
        idle = ModalSurface(modal.view_state(), ImGuiTextMeasure())
        _idle(host, idle)
        rows = [
            hit.rect
            for hit in idle._form_hits
            if hit.kind is ModalPointerKind.FOCUS_FORM_ROW
        ]
        # Hover alone leaves the help on the focused row.
        hovered = ModalSurface(modal.view_state(), ImGuiTextMeasure())
        _pointer(host, hovered, rect_center(rows[1]), click=False)
        apply_modal_pointer(modal, hovered.intent)
        assert modal.help_sections()[0].lines == ("First help.",)


@pytest.mark.parametrize("side", ["left", "right"])
@pytest.mark.parametrize("help_width", [300, 700])
def test_dialog_is_centred_until_it_meets_the_help_column(
    side: str, help_width: int
) -> None:
    with headless_shell_host() as host:
        height = host.menu_bar_height_px
        layout = ShellLayout.compute(
            1280, 720, height, 0, help_width=help_width, help_side=side
        )
        host.set_layout(layout)
        modal = host.context.controls.modal_host
        _help_host_form(modal)
        surface = ModalSurface(
            modal.view_state(),
            ImGuiTextMeasure(),
            placement=ModalPlacement(),
            area=layout.beside_help,
        )
        _idle(host, surface)
        x, _y, width, _h = surface.panel_rect
        help_x, _hy, help_w, _hh = layout.help
        centred = (1280 - width) // 2
        if side == "right":
            assert x == min(centred, help_x - width)
        else:
            assert x == max(centred, help_x + help_w)
        # The wide help column reaches the dialog, the narrow one does not.
        assert (x == centred) is (help_width == 300)


def test_dialog_without_help_keeps_the_help_column_under_the_scrim() -> None:
    with headless_shell_host() as host:
        height = host.menu_bar_height_px
        host.set_layout(
            ShellLayout.compute(1280, 720, height, 0, help_width=300)
        )
        _idle(host, ModalSurface(_yes_no(), ImGuiTextMeasure()))
        names = _content_names()
        assert names.index("##shell-help") < names.index("##top-scrim"), names
        del names
        assert host.top_layer.lifted_rects() == ()


def _cancellable_progress() -> tuple[ModalHost, list[bool]]:
    cancelled: list[bool] = []
    modal = ModalHost()
    modal.prompt_progress(
        "Downloading…",
        labeled_lines=(ModalLabeledLine("Demucs htdemucs", "Downloading 42%"),),
        fraction=0.42,
        on_cancel=lambda: cancelled.append(True),
    )
    return modal, cancelled


def test_progress_cancel_button_click_runs_cancel() -> None:
    modal, cancelled = _cancellable_progress()
    view = modal.view_state()
    assert view is not None
    with headless_shell_host() as host:
        surface = ModalSurface(view, ImGuiTextMeasure())
        _idle(host, surface)
        assert len(surface.option_rects) == 1
        _pointer(host, surface, rect_center(surface.option_rects[0]), click=True)
        apply_modal_pointer(modal, surface.intent)
    assert cancelled == [True]
    assert not modal.active


def test_click_outside_cancellable_progress_records_nothing() -> None:
    modal, _cancelled = _cancellable_progress()
    view = modal.view_state()
    assert view is not None
    with headless_shell_host() as host:
        surface = ModalSurface(view, ImGuiTextMeasure())
        _idle(host, surface)
        assert surface.panel_rect is not None
        _pointer(host, surface, _above(surface.panel_rect), click=True)
        assert surface.intent is None


def test_progress_panel_width_ignores_text() -> None:
    from dataclasses import replace

    from cleave.viz.modal_layout import progress_panel_width

    short = replace(_progress(), message="Go", labeled_lines=())
    long = replace(
        _progress(),
        message="A title far wider than any progress panel " * 4,
        body="Status " * 60,
        labeled_lines=(ModalLabeledLine("output", "x" * 400),),
    )
    with headless_shell_host() as host:
        screen_w, _screen_h = host.imgui.display_size
        widths = []
        for view in (short, long):
            surface = ModalSurface(view, ImGuiTextMeasure())
            _idle(host, surface)
            assert surface.panel_rect is not None
            widths.append(surface.panel_rect[2])
        assert widths == [progress_panel_width(screen_w)] * 2


def test_a_locked_form_row_draws_muted_text_with_no_value_hits() -> None:
    modal = ModalHost()
    modal.prompt_form(
        FormSpec(
            title="Downloads",
            fields=(
                FormField("pack", "pack", ("Required",), 0, locked=True),
                FormField("other", "other", ("Off", "On"), 0),
            ),
            confirm_label="Go",
            on_confirm=lambda _values: None,
        )
    )
    with headless_shell_host() as host:
        surface = ModalSurface(modal.view_state(), ImGuiTextMeasure())
        _idle(host, surface)
        row_kinds = {hit.kind for hit in surface._form_hits if hit.row == 0}
        assert row_kinds == {ModalPointerKind.FOCUS_FORM_ROW}
        assert any(
            hit.kind is ModalPointerKind.SET_FORM_VALUE
            for hit in surface._form_hits
            if hit.row == 1
        )


def test_scrolled_form_clicks_the_field_under_the_pointer() -> None:
    modal = ModalHost()
    modal.prompt_form(
        FormSpec(
            title="Reset",
            fields=tuple(FormField(f"f{i}", f"field {i}", ("a", "b")) for i in range(9)),
            confirm_label="Go",
            on_confirm=lambda _values: None,
            visible_rows=4,
        )
    )
    modal.scroll_rows(3)
    view = modal.view_state()
    assert view is not None
    assert [row.label for row in view.form_rows] == [f"field {i}" for i in range(3, 7)]
    with headless_shell_host() as host:
        surface = ModalSurface(view, ImGuiTextMeasure())
        _idle(host, surface)
        assert surface.panel_rect is not None
        screen_w, _screen_h = host.imgui.display_size
        assert surface.panel_rect[2:] == measure_panel(
            surface.measure,
            view,
            line_gap=tuning_ui_metrics().line_gap,
            screen_w=screen_w,
        )
        hits = [h for h in surface._form_hits if h.kind is ModalPointerKind.SET_FORM_VALUE]
        assert {hit.row for hit in hits} == {3, 4, 5, 6}
        # The controls stay clear of the scrollbar at the right.
        rows = surface._scroll_rect
        assert rows is not None
        assert all(h.rect[0] + h.rect[2] < rows[0] + rows[2] for h in hits)
        target = next(hit for hit in hits if (hit.row, hit.value) == (4, 1))
        # ImGui takes a move and a wheel turn on separate frames.
        _pointer(host, surface, rect_center(target.rect), click=False)
        host.process_event(pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=-1))
        host.top_layer.push(surface)
        draw_shell(host)
        assert surface.intent == ModalPointerIntent(ModalPointerKind.SCROLL_ROWS, value=1)
        _pointer(host, surface, rect_center(target.rect), click=True)
        apply_modal_pointer(modal, surface.intent)
    view = modal.view_state()
    assert view is not None and view.form_top == 3
    assert [row.value for row in view.form_rows] == [0, 1, 0, 0]


def _tag_list(ran: list[tuple[str, int]]) -> ModalHost:
    from cleave.viz.modal import ListAction, ListRow, ListSpec

    modal = ModalHost()
    modal.prompt_list(
        ListSpec(
            title="Manage tags",
            rows=(ListRow("bright", "(0)"), ListRow("dark", "(4)")),
            actions=(
                ListAction("", "Rename…", lambda row: ran.append(("rename", row))),
                ListAction("", "Delete…", lambda row: ran.append(("delete", row))),
            ),
            buttons=(
                ModalOption("New tag…", lambda: ran.append(("new", -1)), ButtonRole.PRIMARY),
                ModalOption("Close", lambda: None),
            ),
        )
    )
    return modal


def test_list_draws_rows_and_a_click_on_an_icon_runs_it() -> None:
    ran: list[tuple[str, int]] = []
    modal = _tag_list(ran)
    view = modal.view_state()
    assert view is not None
    with headless_shell_host() as host:
        surface = ModalSurface(view, ImGuiTextMeasure())
        _idle(host, surface)
        assert surface.panel_rect is not None
        line_gap = tuning_ui_metrics().line_gap
        screen_w, _screen_h = host.imgui.display_size
        assert surface.panel_rect[2:] == measure_panel(
            surface.measure, view, line_gap=line_gap, screen_w=screen_w
        )
        icons = [hit for hit in surface._list_hits if hit.action is not None]
        assert [(hit.row, hit.action) for hit in icons] == [(0, 0), (0, 1), (1, 0), (1, 1)]
        delete_dark = icons[3].rect
        assert _contains(surface.panel_rect, *rect_center(delete_dark))
        assert delete_dark[0] + delete_dark[2] <= surface.panel_rect[0] + surface.panel_rect[2]
        _pointer(host, surface, rect_center(delete_dark), click=True)
        assert surface.intent == ModalPointerIntent(
            ModalPointerKind.RUN_LIST_ACTION, index=1, value=1
        )
        apply_modal_pointer(modal, surface.intent)
    assert ran == [("delete", 1)]
    assert not modal.active


def test_list_click_on_a_row_gives_it_the_keys() -> None:
    modal = _tag_list([])
    view = modal.view_state()
    assert view is not None
    with headless_shell_host() as host:
        surface = ModalSurface(view, ImGuiTextMeasure())
        _idle(host, surface)
        row = next(hit for hit in surface._list_hits if hit.row == 1 and hit.action is None)
        x, y, _w, h = row.rect
        _pointer(host, surface, (x + 4, y + h // 2), click=True)
        assert surface.intent == ModalPointerIntent(ModalPointerKind.FOCUS_LIST_ROW, index=1)
        apply_modal_pointer(modal, surface.intent)
    view = modal.view_state()
    assert view is not None and view.list_rows[1].focused


def test_checklist_click_on_a_row_flips_its_tick() -> None:
    from cleave.viz.modal import ListRow, ListSpec

    flips: list[tuple[int, bool]] = []
    modal = ModalHost()
    modal.prompt_list(
        ListSpec(
            title="Tag preset: demo.milk",
            rows=(ListRow("bright"), ListRow("dark", checked=True)),
            actions=(),
            buttons=(ModalOption("Confirm", lambda: None, ButtonRole.PRIMARY),),
            on_check=lambda row, on: flips.append((row, on)),
        )
    )
    view = modal.view_state()
    assert view is not None and view.list_checklist
    assert [row.checked for row in view.list_rows] == [False, True]
    with headless_shell_host() as host:
        surface = ModalSurface(view, ImGuiTextMeasure())
        _idle(host, surface)
        row = next(hit for hit in surface._list_hits if hit.row == 1)
        x, y, _w, h = row.rect
        _pointer(host, surface, (x + 4, y + h // 2), click=True)
        assert surface.intent == ModalPointerIntent(
            ModalPointerKind.TOGGLE_LIST_ROW, index=1
        )
        apply_modal_pointer(modal, surface.intent)
    assert flips == [(1, False)]
    view = modal.view_state()
    assert view is not None
    assert [row.checked for row in view.list_rows] == [False, False]
    assert view.list_rows[1].focused


def test_a_choice_field_draws_in_the_panel_and_opens_its_list() -> None:
    dialog = ModalHost()
    dialog.prompt_text_fields(
        "Add",
        (
            TextField("name", "One", single_line=True),
            TextField("pick", "one", options=("one", "two", "three", "four")),
        ),
        lambda _answer: None,
    )
    view = dialog.view_state()
    assert view is not None
    with headless_shell_host() as host:
        surface = ModalSurface(view, ImGuiTextMeasure())
        _idle(host, surface)
        assert surface.panel_rect is not None
        left, top, width, height = surface.panel_rect
        x, y, w, h = surface._form_controls[1]
        name = surface._text_field_hits[0].press_rect
        assert left <= x and x + w <= left + width
        assert name[1] + name[3] < y
        assert y + h < surface.text_button_rects[0][1] < top + height
        _pointer(host, surface, (x + w // 2, y + h // 2), click=True)
        assert surface.intent == ModalPointerIntent(
            ModalPointerKind.OPEN_FORM_CHOICE, index=1
        )
        apply_modal_pointer(dialog, surface.intent)
        surface.view = dialog.view_state()
        _idle(host, surface)
        assert len(surface.choice_list_rows) == 4


# --- a box that scrolls


def _box(text: str) -> ModalHost:
    host = ModalHost()
    host.prompt_text_fields(
        "Lyrics",
        (TextField("lyrics", text, box_lines=5),),
        lambda _answer: None,
        body="What to type here.",
        info=lambda answer: f"{len(answer[0].splitlines())} lines",
    )
    return host


def _shown(host: object, dialog: ModalHost, placement: ModalPlacement, *, wheel: float = 0.0):
    """The box's first line and the dialog's size, drawn with the wheel turned."""
    surface = ModalSurface(dialog.view_state(), ImGuiTextMeasure(), placement=placement)
    _idle(host, surface)
    block = surface._text_field_hits[0].block
    if wheel:
        rect = surface._text_field_hits[0].rect
        _pointer(host, surface, rect_center(rect), click=False)
        imgui.get_io().add_mouse_wheel_event(0.0, wheel)
        _pointer(host, surface, rect_center(rect), click=False)
    return block.first_line, surface.panel_rect[2:]


def test_a_scrolling_box_keeps_its_size_and_follows_the_wheel_then_the_caret() -> None:
    dialog = _box("")
    placement = ModalPlacement()
    with headless_shell_host() as host:
        _, size = _shown(host, dialog, placement)
        dialog.handle_text_input("\n".join(f"line {n}" for n in range(20)))
        assert _shown(host, dialog, placement) == (15, size)
        _shown(host, dialog, placement, wheel=1.0)
        assert _shown(host, dialog, placement) == (12, size)
        # A click on a line that shows leaves the box where it is.
        dialog.focus_text_field(dialog.view_state().draft.index("line 13"))
        assert _shown(host, dialog, placement) == (12, size)
        dialog.focus_text_field(0)
        assert _shown(host, dialog, placement) == (0, size)


def test_instructions_and_info_fit_inside_the_dialog() -> None:
    dialog = _box("one\ntwo")
    with headless_shell_host() as host:
        surface = ModalSurface(dialog.view_state(), ImGuiTextMeasure())
        _idle(host, surface)
        _, top, _, height = surface.panel_rect
        box, button = surface._text_field_hits[0].press_rect, surface.text_button_rects[0]
        line_h = ImGuiTextMeasure().get_linesize()
        assert box[1] - top > line_h * 3
        assert button[1] - (box[1] + box[3]) > line_h
        assert button[1] + button[3] <= top + height
