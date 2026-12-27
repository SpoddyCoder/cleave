"""Toasts and the frame rate over the preview. No GL window."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pygame
from imgui_bundle import imgui

from cleave.viz.modal import ModalHost
from cleave.viz.context_menu import ContextMenuState
from cleave.viz.commands import CommandContext
from cleave.viz.inline_edit import InlineEditController
from cleave.viz.menu_bar import MenuBarState
from cleave.viz.panel_notification import PanelNotificationActive
from cleave.viz.shell_focus import ShellRegion
from cleave.viz.shell_layout import ShellLayout
from cleave.viz.shell_preview_status import active_toast, fps_rect, fps_text, toast_span
from cleave.viz.theme import palette
from tests.support.shell import closed_placement_grid, no_placement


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


@contextmanager
def _host() -> Iterator[object]:
    from cleave.viz import imgui_host
    from cleave.viz.imgui_host import ImGuiHost
    from cleave.viz.shell_host import ShellHost
    from cleave.viz.shell_menu_bar import menu_bar_height_px

    controls = SimpleNamespace(
        cfg=SimpleNamespace(project_slug="song"),
        config_dirty=False,
        session=SimpleNamespace(
            layer_z_order=(),
            help_visible=False,
            timeline=SimpleNamespace(panel_open=False),
        ),
        shell_focus=SimpleNamespace(region=ShellRegion.NAVIGATOR),
        build_view_state=lambda **_kwargs: None,
        set_shell_region=MagicMock(),
        inline_edit=InlineEditController(),
        preset_browser=SimpleNamespace(active=False, view_state=lambda: None),
        placement=no_placement(),
        placement_grid=closed_placement_grid(),
        context_menu=ContextMenuState(),
        modal_host=ModalHost(),
        transport=MagicMock(),
    )
    menu = MenuBarState()
    with patch.object(imgui_host, "_gl_context_current", return_value=False):
        host = ShellHost(
            ImGuiHost.create(),
            menu,
            controls,
            menu_bar_height_px(),
        )
    host.imgui.display_size = (1280, 720)
    height = host.menu_bar_height_px
    host.set_layout(ShellLayout.compute(1280, 720, height, 0))
    host.navigator.draw = lambda _frame: None
    host.navigator.visible_nodes = lambda: ()
    host.inspector.draw = lambda _state: None
    try:
        yield host
    finally:
        host.imgui.destroy()


def _notice(
    *,
    message: str | None,
    persistent: str | None = None,
) -> PanelNotificationActive:
    return PanelNotificationActive(
        persistent_message=persistent,
        persistent_elapsed_sec=10.0,
        message=message,
        remaining_sec=2.0 if message is not None else 0.0,
        elapsed_sec=0.05,
    )


def _draw(
    host: object, notice: PanelNotificationActive | None, *, show_fps: bool = False
) -> None:
    from cleave.viz.shell_host import draw_shell_frame

    draw_shell_frame(
        host,
        host.context.menu_state,
        CommandContext(show_fps=show_fps),
        1.0 / 60.0,
        notice=notice,
    )


def _click(host: object, pos: tuple[int, int], notice: PanelNotificationActive) -> None:
    host.process_event(
        pygame.event.Event(
            pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0)
        )
    )
    host.process_event(
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1)
    )
    _draw(host, notice)


def _center(rect: tuple[int, int, int, int]) -> tuple[int, int]:
    x, y, width, height = rect
    return (x + width // 2, y + height // 2)


def _press_up(host: object, pos: tuple[int, int]) -> None:
    host.process_event(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=1))


def test_a_timed_warning_shows_ahead_of_a_pinned_error() -> None:
    both = active_toast(_notice(message="Saved", persistent="Missing stem"))
    assert both is not None
    assert (both.text, both.accent) == ("Saved", palette().highlight)
    error = active_toast(_notice(message=None, persistent="Missing stem"))
    assert error is not None
    assert (error.text, error.accent) == ("Missing stem", palette().error_notification)
    assert error.elapsed_sec == 10.0
    assert active_toast(_notice(message=None)) is None


def test_toast_centres_on_the_preview() -> None:
    assert toast_span(100.0, 200.0, 600.0, 1280.0, 8.0, 360.0) == (450.0, 100.0)


def test_a_long_toast_fills_the_preview_less_its_inset() -> None:
    assert toast_span(2000.0, 200.0, 600.0, 1280.0, 8.0, 360.0) == (208.0, 584.0)


def test_a_toast_spills_past_a_narrow_preview_but_not_the_window() -> None:
    assert toast_span(2000.0, 500.0, 100.0, 1280.0, 8.0, 360.0) == (370.0, 360.0)
    assert toast_span(2000.0, 0.0, 100.0, 1280.0, 8.0, 360.0) == (8.0, 360.0)
    assert toast_span(2000.0, 1180.0, 100.0, 1280.0, 8.0, 360.0) == (912.0, 360.0)


def test_fps_sits_in_the_top_right_corner_and_hides_when_it_does_not_fit() -> None:
    assert fps_rect((100, 40, 600, 400), 90.0, 28.0, 8.0) == (602, 48, 90, 28)
    assert fps_rect((100, 40, 100, 400), 90.0, 28.0, 8.0) is None
    assert fps_text(59.6) == "60 FPS"
    assert fps_text(None) == "— FPS"


def test_fps_draws_only_while_it_is_switched_on() -> None:
    with _host() as host:
        _draw(host, None)
        assert "##shell-fps" not in _content_names()
        _draw(host, None, show_fps=True)
        assert "##shell-fps" in _content_names()


def test_a_click_on_the_toast_is_its_own_and_reaches_nothing_under_it() -> None:
    with _host() as host:
        notice = _notice(message="Saved")
        _draw(host, notice)
        _draw(host, notice)
        px, py, pw, ph = host.layout.visualiser
        rect = host.preview_status.toast_rect
        assert rect is not None
        assert px <= rect[0] and rect[0] + rect[2] <= px + pw and rect[1] > py

        _click(host, _center(rect), notice)
        assert host.toast_clicked is True
        host.context.controls.set_shell_region.assert_not_called()
        _press_up(host, _center(rect))

        beside = (px + 40, py + ph // 2)
        _click(host, beside, notice)
        assert host.toast_clicked is False
        host.context.controls.set_shell_region.assert_called_once_with(ShellRegion.PREVIEW)
        _press_up(host, beside)


def test_a_click_on_a_pinned_error_counts_too() -> None:
    with _host() as host:
        notice = _notice(message=None, persistent="Missing stem")
        _draw(host, notice)
        _draw(host, notice)
        rect = host.preview_status.toast_rect
        assert rect is not None
        _click(host, _center(rect), notice)
        assert host.toast_clicked is True


def test_no_toast_takes_no_pointer() -> None:
    with _host() as host:
        _draw(host, _notice(message="Saved"))
        x, y = _center(host.preview_status.toast_rect)
        assert host.preview_status.captures_pointer(x, y)
        _draw(host, None)
        assert not host.preview_status.captures_pointer(x, y)
