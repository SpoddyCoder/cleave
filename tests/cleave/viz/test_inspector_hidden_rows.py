"""Preset list entries out of view take up their height without being drawn."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from unittest.mock import patch

import pytest
from imgui_bundle import imgui

from cleave.preset_list_entry import PresetListEntry
from cleave.viz import shell_inspector
from cleave.viz.drag_reorder import DRAG_PRESET
from cleave.viz.inspector import build_inspector_rows
from cleave.viz.navigator import LAYER_PAGE_PRESET_LIST, layer_page_node_id
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.shell_focus import ShellRegion
from cleave.viz.shell_inspector import InspectorPanel
from cleave.viz.theme import set_ui_scale_percent, ui_scale_percent
from tests.support.shell import draw_shell, headless_shell_host, mouse_down, mouse_motion
from tests.support.viz import make_controls, make_playlist

_ENTRIES = 60
_PAGE = layer_page_node_id("layer_1", LAYER_PAGE_PRESET_LIST)


def _entry(index: int) -> RowDescriptor:
    return RowDescriptor(
        RowKind.TRACK_PRESET_LIST_ITEM, slot="layer_1", preset_index=index
    )


class _Page:
    """The Preset List page, and what each frame did with its rows."""

    def __init__(self, host, controls) -> None:
        self.host = host
        self.controls = controls
        self.panel: InspectorPanel = host.inspector
        self.skip = True
        # Each drawn row's top in the last frame, then the scroll range.
        self.tops: dict[RowDescriptor | None, float] = {}
        self.drawn: list[RowDescriptor | None] = []
        self.scroll_max = 0.0

    def frame(self) -> None:
        self.tops, self.drawn = {}, []
        host = self.host
        host.set_layout(host.layout)
        draw_shell(host)

    def scroll_to(self, y: float) -> None:
        self._scroll = y
        self.frame()
        self._scroll = None
        self.frame()

    _scroll: float | None = None


@contextmanager
def _page(entries: int = _ENTRIES) -> Iterator[_Page]:
    controls = make_controls(("layer_1",))
    layer = controls.session.layers["layer_1"]
    layer.playlist = make_playlist("layer_1", entries)
    layer.preset_list = [PresetListEntry(path=str(p)) for p in layer.playlist.paths]
    layer.preset_switching = "on"
    layer.preset_switching_trigger = "timer"
    controls.navigator.select(_PAGE)
    with headless_shell_host() as host:
        host.context.controls = controls
        page = _Page(host, controls)
        draw_row, draw_rows = InspectorPanel.draw_row, InspectorPanel._draw_rows
        end_child = imgui.end_child

        def rows(panel, state, all_rows) -> None:
            if page.skip:
                draw_rows(panel, state, all_rows)
                return
            with patch.object(shell_inspector.imgui, "is_any_item_active", lambda: True):
                draw_rows(panel, state, all_rows)

        def record_draw(panel, state, row) -> None:
            page.drawn.append(row.descriptor)
            page.tops[row.descriptor] = imgui.get_cursor_screen_pos().y
            draw_row(panel, state, row)

        def end_rows() -> None:
            page.scroll_max = imgui.get_scroll_max_y()
            if page._scroll is not None:
                imgui.set_scroll_y(page._scroll)
            end_child()

        def draw(frame) -> None:
            with patch.object(shell_inspector.imgui, "end_child", end_rows):
                InspectorPanel.draw(host.inspector, frame)

        host.inspector.draw = draw
        with (
            patch.object(InspectorPanel, "_draw_rows", rows),
            patch.object(InspectorPanel, "draw_row", record_draw),
        ):
            for _ in range(3):
                page.frame()
            yield page


def _drawn_entries(page: _Page) -> set[int]:
    return {
        d.preset_index
        for d in page.drawn
        if d is not None and d.kind is RowKind.TRACK_PRESET_LIST_ITEM
    }


@pytest.fixture(autouse=True)
def _restore_scale() -> Iterator[None]:
    before = ui_scale_percent()
    yield
    set_ui_scale_percent(before)


@pytest.mark.parametrize("scale", [100, 150, 200])
def test_skipping_moves_no_row_at_any_scroll(scale: int) -> None:
    set_ui_scale_percent(scale)
    with _page() as page:
        assert page.scroll_max > 0.0
        for share in (0.0, 0.37, 1.0):
            page.skip = True
            page.scroll_to(share * page.scroll_max)
            skipped, scroll_max = dict(page.tops), page.scroll_max
            entries = _drawn_entries(page)
            assert len(entries) < _ENTRIES
            # At a large scale the rows above the list fill the unscrolled view.
            assert entries or (share == 0.0 and scale == 200)
            rects = dict(page.panel.row_rects)

            page.skip = False
            page.frame()
            page.frame()
            assert _drawn_entries(page) == set(range(_ENTRIES))
            assert page.scroll_max == scroll_max
            assert {desc: page.tops[desc] for desc in skipped} == skipped
            # Every row with a visible part was drawn, in the same place.
            assert {d: r for d, (r, _row) in page.panel.row_rects.items()} == {
                d: r for d, (r, _row) in rects.items()
            }


def test_keyboard_focus_on_a_hidden_entry_scrolls_it_into_view() -> None:
    with _page() as page:
        last = _entry(_ENTRIES - 1)
        assert _ENTRIES - 1 not in _drawn_entries(page)
        state = page.controls.build_view_state(paused=False)
        row = next(r for r in build_inspector_rows(state, _PAGE) if r.descriptor == last)
        page.controls.inspector.focus_row(row)
        assert page.controls.shell_focus.region is ShellRegion.INSPECTOR
        for _ in range(3):
            page.frame()
        assert last in page.panel.row_rects


def test_a_held_reorder_handle_keeps_every_row() -> None:
    with _page() as page:
        host = page.host
        first = next(d for d in page.drawn if d is not None and d.preset_index == 1)
        x, y, _w, _h = page.panel.row_rects[first][0]
        at = (x + 6, y + 8)
        host.process_event(mouse_motion(at))
        page.frame()
        page.frame()
        host.process_event(mouse_down(at))
        page.frame()
        gesture = page.panel._row_drag.gesture
        assert gesture is not None and gesture.kind == DRAG_PRESET
        page.frame()
        assert _drawn_entries(page) == set(range(_ENTRIES))
        host.process_event(mouse_motion((x + 6, y + 8 + 3 * _h)))
        page.frame()
        page.frame()
        assert gesture.index > 1


def test_a_short_list_draws_every_row() -> None:
    with _page(entries=2) as page:
        assert _drawn_entries(page) == {0, 1}
