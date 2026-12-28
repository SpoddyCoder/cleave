"""The inspector's title block: a page with nothing on its icon line has no such line."""

from __future__ import annotations

import math
import os
from collections.abc import Sequence

from imgui_bundle import imgui
import pytest

from cleave.viz import imgui_theme, shell_inspector_title
from cleave.viz.icon_button import icon_gap
from cleave.viz.imgui_theme import row_band_side
from cleave.viz.navigator import PageTab
from cleave.viz.shell_inspector_title import (
    draw_inspector_subtabs,
    draw_inspector_title,
    subtab_lines_shown,
    TitleButton,
    wrap_tabs,
)
from cleave.viz.shell_widgets import divider_rule_y, PANEL_BORDER_PX
from cleave.viz.title_bar import (
    title_bar_gap,
    title_block_growth,
    title_block_height,
)

_TABS = (PageTab("layout", "Main", True),)
_BACK = TitleButton("back", "<", True, lambda: "")


def _draw_block(tabs: Sequence[PageTab], subtitle: str | None) -> dict[str, float]:
    """Draw one title and return where its bar and divider rule sit."""
    context = imgui.create_context()
    try:
        io = imgui.get_io()
        io.set_ini_filename(os.devnull)
        io.display_size = imgui.ImVec2(640.0, 200.0)
        io.backend_flags = int(io.backend_flags) | int(
            imgui.BackendFlags_.renderer_has_textures
        )
        imgui.new_frame()
        imgui.set_next_window_pos(imgui.ImVec2(0.0, 0.0))
        imgui.set_next_window_size(imgui.ImVec2(600.0, 180.0))
        imgui.begin("inspector", None, imgui.WindowFlags_.no_title_bar)
        gap = title_bar_gap()
        growth = title_block_growth(gap, icon_line=bool(tabs or subtitle))
        expected_rule = growth + divider_rule_y(
            imgui.get_cursor_screen_pos().y
            + title_block_height()
            + imgui.get_style().item_spacing.y
        )
        rects: dict[str, tuple[float, float, float, float]] = {}
        draw_inspector_title(
            "Settings > UI", math.inf, expected_rule, (), (_BACK,), tabs, gap, rects, subtitle
        )
        rule = divider_rule_y(imgui.get_cursor_screen_pos().y)
        _x, bar_y, _w, bar_h = rects["back"]
        result = {
            "gap": gap,
            "side": row_band_side(),
            "expected_rule": expected_rule,
            "rule": rule,
            "bar_top": bar_y,
            "bar_bottom": bar_y + bar_h,
        }
        imgui.end()
        imgui.render()
        return result
    finally:
        imgui.destroy_context(context)


@pytest.mark.parametrize(("tabs", "subtitle"), [(_TABS, None), ((), "0:10 - 0:20")])
def test_empty_icon_line_is_dropped_and_the_bar_stays_put(
    monkeypatch: pytest.MonkeyPatch, tabs: Sequence[PageTab], subtitle: str | None
) -> None:
    # A bold face an earlier test loaded belongs to a context that is gone.
    monkeypatch.setattr(imgui_theme, "_heading_font", None)
    full = _draw_block(tabs, subtitle)
    bare = _draw_block((), None)
    for block in (full, bare):
        assert block["rule"] == pytest.approx(block["expected_rule"], abs=1.0)
    assert bare["bar_top"] == full["bar_top"]
    assert full["rule"] - bare["rule"] == pytest.approx(full["side"] + full["gap"], abs=1.0)
    above = bare["bar_top"] - PANEL_BORDER_PX
    assert bare["rule"] - bare["bar_bottom"] == pytest.approx(above, abs=1.0)


def test_tabs_wrap_onto_as_many_lines_as_they_take() -> None:
    assert wrap_tabs((), 10.0, 1.0) == ()
    assert wrap_tabs((4.0, 5.0), 10.0, 1.0) == ((0.0, 5.0),)
    assert wrap_tabs((4.0, 6.0, 3.0, 3.0), 10.0, 1.0) == ((0.0,), (0.0, 7.0), (0.0,))
    # One wider than the room gets a line to itself, not a blank one above it.
    assert wrap_tabs((12.0, 4.0), 10.0, 1.0) == ((0.0,), (0.0,))


def test_every_line_of_tabs_shows_until_it_would_crowd_the_settings() -> None:
    assert subtab_lines_shown(3, 1000.0, 20.0) == 3
    assert subtab_lines_shown(50, 1000.0, 20.0) == 20
    assert subtab_lines_shown(5, 10.0, 20.0) == 2


@pytest.mark.parametrize("count", [0, 2, 12, 200])
def test_subtabs_sit_under_the_icon_line_and_push_the_rows_down(
    monkeypatch: pytest.MonkeyPatch, count: int
) -> None:
    monkeypatch.setattr(imgui_theme, "_heading_font", None)
    boxes: list[tuple[str, tuple[float, float, float, float]]] = []
    real = shell_inspector_title.tab_button

    def record(item_id, label, box, *, active):
        boxes.append((item_id, box))
        return real(item_id, label, box, active=active)

    monkeypatch.setattr(shell_inspector_title, "tab_button", record)
    tabs = tuple(
        PageTab(f"t{n}", f"Some words {n}", n == count - 1) for n in range(count)
    )
    context = imgui.create_context()
    try:
        io = imgui.get_io()
        io.set_ini_filename(os.devnull)
        io.display_size = imgui.ImVec2(640.0, 640.0)
        io.backend_flags = int(io.backend_flags) | int(
            imgui.BackendFlags_.renderer_has_textures
        )
        # A scroll asked for in one frame shows in the next.
        for _frame in range(3):
            boxes.clear()
            imgui.new_frame()
            imgui.set_next_window_pos(imgui.ImVec2(0.0, 0.0))
            imgui.set_next_window_size(imgui.ImVec2(300.0, 600.0))
            imgui.begin("inspector", None, imgui.WindowFlags_.no_title_bar)
            gap = title_bar_gap()
            rule_y = title_block_growth(gap, icon_line=True) + divider_rule_y(
                imgui.get_cursor_screen_pos().y
                + title_block_height()
                + imgui.get_style().item_spacing.y
            )
            draw_inspector_title(
                "Overlay > Text", math.inf, rule_y, (), (), _TABS, gap
            )
            before = imgui.get_cursor_screen_pos().y
            draw_inspector_subtabs(tabs, gap, reveal=True)
            height = imgui.get_cursor_screen_pos().y - before
            imgui.dummy(imgui.ImVec2(1.0, 1.0))
            stride = row_band_side() + icon_gap()
            imgui.end()
            imgui.render()
    finally:
        imgui.destroy_context(context)

    main, *subtabs = [box for _id, box in boxes]
    assert len(subtabs) == count
    lines = {box[1] for box in subtabs}
    shown = subtab_lines_shown(len(lines), 600.0, stride) if count else 0
    assert height == pytest.approx(shown * stride)
    if not count:
        return
    assert (len(lines) > 1) == (count > 2)
    assert subtabs[0][0] == main[0]
    assert max(x + w for x, _y, w, _h in subtabs) <= 300.0
    top = main[1] + stride
    if count < 200:
        assert min(lines) == pytest.approx(top, abs=1.0)
    else:
        # The open page's tab, the last, has scrolled into view.
        assert shown < len(lines)
        last_y = subtabs[-1][1]
        assert top - 1.0 <= last_y <= top + (shown - 1) * stride + 1.0
