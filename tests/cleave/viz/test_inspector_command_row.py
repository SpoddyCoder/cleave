"""Where a row of inspector buttons lands: left to right, the last one flush
right when the row asks for it, clear of the scrollbar."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import pytest
from imgui_bundle import imgui

from cleave.viz import shell_inspector
from cleave.viz.commands import CommandContext
from cleave.viz.inspector import InspectorRow
from cleave.viz.shell_focus import ShellRegion
from cleave.viz.shell_inspector import _begin_inspector_rows
from tests.support.shell import draw_shell, headless_shell_host

_IDS = ("presets.import_blacklists", "presets.reset_blacklists")


def _measure(
    *, last_right: bool, scrolls: bool, width: float = 900.0
) -> tuple[list[tuple[float, float]], float, bool]:
    """Each button's left and right edge, the content's right edge, and
    whether the scrollbar showed."""
    row = InspectorRow(
        descriptor=None,
        is_heading=False,
        depth=0,
        navigable=True,
        command_ids=_IDS,
        last_right=last_right,
    )
    spans: list[tuple[float, float]] = []
    found: dict[str, float] = {}
    real = shell_inspector.draw_button

    def record(label: str, **kwargs: object) -> bool:
        clicked = real(label, **kwargs)
        spans.append((imgui.get_item_rect_min().x, imgui.get_item_rect_max().x))
        return clicked

    with headless_shell_host() as host:
        panel = host.inspector

        def draw(_state: object) -> None:
            spans.clear()
            imgui.set_next_window_size(imgui.ImVec2(width, 300.0))
            imgui.begin("##command-row-test")
            _begin_inspector_rows()
            origin = imgui.get_cursor_screen_pos().x
            found["right"] = origin + imgui.get_content_region_avail().x
            panel._draw_command_row(row)
            if scrolls:
                imgui.dummy(imgui.ImVec2(1.0, 2000.0))
            found["scroll"] = imgui.get_scroll_max_y()
            imgui.end_child()
            imgui.end()

        panel.draw = draw
        host.context.controls.shell_focus = SimpleNamespace(
            region=ShellRegion.NAVIGATOR, inspector_command_id=None, selected_id=None
        )
        with (
            patch.object(shell_inspector, "draw_button", record),
            patch.object(shell_inspector, "command_context", lambda _c: CommandContext()),
        ):
            # The scrollbar shows from the frame after the rows overflow.
            for _ in range(3):
                draw_shell(host)
            result = (list(spans), found["right"], found["scroll"] > 0)
        panel.draw = lambda _state: None
    return result


@pytest.mark.parametrize("scrolls", [False, True])
def test_last_button_ends_at_the_right_edge_beside_any_scrollbar(scrolls: bool) -> None:
    spans, right, scrolled = _measure(last_right=True, scrolls=scrolls)
    assert scrolled is scrolls
    (first, last) = spans
    assert last[1] == pytest.approx(right, abs=1.0)
    assert last[0] > first[1] + 50


def test_the_scrollbar_moves_the_right_button_in() -> None:
    clear, _, _ = _measure(last_right=True, scrolls=False)
    beside, _, _ = _measure(last_right=True, scrolls=True)
    assert beside[0] == clear[0]
    assert beside[1][1] < clear[1][1] - 5


def test_buttons_follow_each_other_without_last_right_or_the_room() -> None:
    packed, _, _ = _measure(last_right=False, scrolls=False)
    narrow, _, _ = _measure(last_right=True, scrolls=False, width=300.0)
    assert packed[1][0] - packed[0][1] < 20
    assert narrow[1][0] - narrow[0][1] == pytest.approx(packed[1][0] - packed[0][1])
