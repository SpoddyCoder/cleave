"""Keyboard and click selection for the shell navigator."""

from __future__ import annotations

from collections.abc import Callable, Collection, Sequence
from typing import TYPE_CHECKING

import pygame

from cleave.config_schema.editor import navigator_opens_to_page
from cleave.viz.config_pages import available_config_page_ids, is_config_page
from cleave.viz.editor_mode_controls import is_preset_curation_mode
from cleave.viz.inspector import InspectorRow, build_inspector_rows
from cleave.viz.layer_visibility import hidden_by_split
from cleave.viz.navigator import (
    NavNode,
    SPLIT_SCREEN_ID,
    all_navigator_ids,
    ancestor_ids,
    build_navigator,
    layer_node_id,
    parent_id_of,
    root_id,
    row_key_of,
    text_clip_node_ids,
    timeline_row_node_id,
    timeline_row_slot_of,
    visible_top_level_ids,
)
from cleave.viz.row_hotkeys import handle_row_hotkey, node_control_descriptor
from cleave.viz.shell_focus import (
    ShellRegion,
    quick_nav_id,
    reconcile_nav_id,
    tree_nav_id,
)
from cleave.viz.strip_rows import strip_row_of

if TYPE_CHECKING:
    from cleave.viz.controls import TuningControls
    from cleave.viz.tuning_view_state import TuningViewState


class NavigatorControls:
    """Tree keys, Enter, and Esc while the navigator region is active."""

    def __init__(self, controls: TuningControls) -> None:
        self._controls = controls

    def handle_keydown(self, event: pygame.event.Event) -> bool:
        """Consume navigator keys. Unowned keys return False."""
        key = event.key
        if key in (pygame.K_UP, pygame.K_DOWN):
            self.reconcile()
            delta = -1 if key == pygame.K_UP else 1
            self._tree_step(delta)
            self._controls.arm_key_repeat(
                key,
                event.mod,
                accel=False,
                on_repeat=lambda repeat_key, _mod: self._tree_step(
                    -1 if repeat_key == pygame.K_UP else 1
                ),
            )
            return True
        if key in (pygame.K_LEFT, pygame.K_RIGHT):
            self.reconcile()
            self._horizontal(key)
            return True
        if key in (pygame.K_PAGEUP, pygame.K_PAGEDOWN):
            self.reconcile()
            return True
        if key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.reconcile()
            self.activate()
            return True
        return False

    def handle_hotkey(self, event: pygame.event.Event) -> bool:
        """Letter, Delete, and Backspace for the selected navigator page."""
        header = node_control_descriptor(self._controls.shell_focus.selected_id)
        if header is None:
            return False
        return handle_row_hotkey(
            self._controls, header, event, page_desc=header
        )

    @property
    def opens_to_page(self) -> bool:
        """Whether selecting a page opens the rows over it."""
        return navigator_opens_to_page(self._controls.cfg.editor.navigator_sections)

    def label_opens(self, node: NavNode) -> bool:
        """Whether a click on *node*'s label may open or close it. Under compact
        sections a row with pages under it leaves that to its arrow."""
        return node.expandable and (
            self.opens_to_page or node.id in ("layers", SPLIT_SCREEN_ID)
        )

    def open_to(self, page_id: str) -> None:
        """Open the rows over *page_id*. Compact sections stay as the user has
        them, and the nearest row in view stands for the page."""
        if self.opens_to_page:
            self._controls.shell_focus.nav_expanded |= ancestor_ids(page_id)

    def reconcile(self) -> None:
        """Repair a selected id that is no longer a visible navigator row."""
        focus = self._controls.shell_focus
        lifecycle = self._controls.layer_lifecycle
        prior = lifecycle.removed_layer_index
        lifecycle.removed_layer_index = None
        repaired = reconcile_nav_id(
            self._visible_ids(focus.selected_id),
            focus.selected_id,
            self._controls.session.layer_z_order,
            prior_index=prior,
            pages=self._pages(),
        )
        if repaired != focus.selected_id:
            self.open_to(repaired)
            focus.selected_id = repaired

    def quick_step(self, delta: int) -> None:
        """Select the next visible top-level id and stay on the navigator."""
        self.reconcile()
        focus = self._controls.shell_focus
        ids = visible_top_level_ids(self._controls.session)
        self.select(quick_nav_id(ids, root_id(focus.selected_id), delta))
        self._controls.navigator_follow.defer()

    def select(self, node_id: str) -> None:
        """Select *node_id*, show its row (``open_to``), and stay on the navigator.

        A layer, one of its pages, or a text scrolls its strip row into view. A
        page of how a text layer's clips look selects them all.
        """
        self._close_preset_browser()
        focus = self._controls.shell_focus
        self.open_to(node_id)
        node_id = reconcile_nav_id(
            self._visible_ids(node_id),
            node_id,
            self._controls.session.layer_z_order,
            pages=self._text_clip_pages(),
        )
        self.open_to(node_id)
        self._controls.set_shell_region(ShellRegion.NAVIGATOR)
        focus.selected_id = node_id
        key = row_key_of(node_id)
        session = self._controls.session
        row = None if key is None else strip_row_of(session, key)
        if row is not None:
            session.timeline.strip_view.reveal_row(row)
        self._controls.select_page_clips()

    def select_row(self, node_id: str) -> None:
        """Select a row for a press on its icon, handle, or menu.

        The row already lit keeps the open page, which under compact sections
        may be one under it.
        """
        if self.lit_row_id() != node_id:
            self.select(node_id)

    def activate(self) -> None:
        """Open the selected node's inspector.

        A page with no rows keeps focus on the navigator.
        """
        if self.lit_row_id() is not None:
            self._enter_inspector(self._controls.shell_focus.page_id)

    def open_page(self, page_id: str) -> None:
        """Show a Settings, Project, or Presets page in the inspector.

        The page has no navigator row, so no row is selected and no node
        opens. Focus moves into the inspector when the page has rows.
        """
        self._close_preset_browser()
        focus = self._controls.shell_focus
        focus.selected_id = page_id
        self._controls.set_shell_region(ShellRegion.NAVIGATOR)
        self._enter_inspector(page_id)

    def follow_link(self, page_id: str) -> None:
        """Open *page_id* from a breadcrumb or tab on the inspector title.

        The open page's own link stays on the page and moves focus to its
        first row.
        """
        if page_id == self._controls.shell_focus.page_id:
            self._enter_inspector(page_id)
        elif is_config_page(page_id):
            self.open_page(page_id)
        else:
            self.select(page_id)
            self.activate()

    def page_filter(self) -> Callable[[str], bool]:
        """Test for a page id that history may still show.

        Config pages follow the editor mode, a strip row page needs its layer
        and the open strip, and a navigator page needs its node to exist once
        its ancestors open.
        """
        shown = set(self._pages()) | all_navigator_ids(self._controls.session)
        return shown.__contains__

    def history_targets(self) -> tuple[str | None, str | None]:
        """Pages Back and Forward would show now, None where there is none."""
        can_show = self.page_filter()
        history = self._controls.page_history
        return history.peek_back(can_show), history.peek_forward(can_show)

    def go_back(self) -> None:
        """Show the previous page in the history."""
        page_id = self._controls.page_history.back(self.page_filter())
        if page_id is not None:
            self.show_in_place(page_id)

    def go_forward(self) -> None:
        """Show the next page in the history."""
        page_id = self._controls.page_history.forward(self.page_filter())
        if page_id is not None:
            self.show_in_place(page_id)

    def show_in_place(self, page_id: str) -> None:
        """Select *page_id* and keep the focus region where it is.

        The inspector cursor moves to the page's first row, or focus returns
        to the navigator when the page has none. A strip row page moves the
        strip lane with it; any other page takes focus off the strip.
        """
        self._close_preset_browser()
        controls = self._controls
        focus = controls.shell_focus
        self.open_to(page_id)
        slot = timeline_row_slot_of(page_id)
        if slot is not None:
            controls.set_timeline_focus_row(strip_row_of(controls.session, slot) or 0)
            # With no clip selected the strip would show the layer's own page.
            focus.selected_id = page_id
        else:
            if focus.region is ShellRegion.TIMELINE:
                controls.set_shell_region(ShellRegion.NAVIGATOR)
            focus.selected_id = page_id
        controls.select_page_clips()
        if focus.region is not ShellRegion.INSPECTOR:
            return
        rows = build_inspector_rows(self._view(), page_id)
        first = next((row for row in rows if row.navigable), None)
        if first is None:
            controls.set_shell_region(ShellRegion.NAVIGATOR)
            return
        _set_inspector_cursor(focus, first)

    def _close_preset_browser(self) -> None:
        """Close an open preset browser, which covers the navigator and inspector.

        A move to another page (a menu jump, Back, a tree step) would
        otherwise land out of sight behind it. Closing puts back the layer's
        starting preset, as Esc does.
        """
        browser = self._controls.preset_browser
        if browser.active:
            browser.cancel()

    def _enter_inspector(self, node_id: str) -> None:
        focus = self._controls.shell_focus
        view = self._view()
        rows = build_inspector_rows(view, node_id)
        first = next((row for row in rows if row.navigable), None)
        if first is None:
            return
        self._controls.set_shell_region(ShellRegion.INSPECTOR)
        _set_inspector_cursor(focus, first)

    def _tree_step(self, delta: int) -> None:
        focus = self._controls.shell_focus
        if timeline_row_slot_of(focus.selected_id) is not None:
            # A strip row has no navigator row; arrows start from Timeline.
            self.select("timeline")
            return
        row_id = self.lit_row_id() or focus.selected_id
        ids = tuple(node.id for node in self.rows() if not node.is_line)
        self.select(tree_nav_id(ids, row_id, delta))
        self._controls.navigator_follow.defer()

    def _horizontal(self, key: int) -> None:
        selected_id = self._controls.shell_focus.selected_id
        row_id = self.lit_row_id()
        if row_id is not None and row_id != selected_id:
            # The open page is not listed: Left goes to the row it sits under,
            # and Right opens that row while it is closed over the page.
            if key == pygame.K_LEFT:
                self.select(row_id)
                return
            row = self._node(row_id)
            if row is not None and row.expandable:
                self._controls.shell_focus.set_open(row_id, True)
            return
        node = self._node(selected_id)
        if node is None:
            return
        if key == pygame.K_RIGHT:
            self._expand_or_enter(node)
            return
        self._collapse_or_parent(node)

    def _expand_or_enter(self, node: NavNode) -> None:
        if not node.expandable:
            return
        focus = self._controls.shell_focus
        if not focus.is_open(node.id):
            focus.set_open(node.id, True)
            return
        child = self._first_child(node)
        if child is not None:
            self.select(child.id)

    def _collapse_or_parent(self, node: NavNode) -> None:
        focus = self._controls.shell_focus
        if node.expandable and focus.is_open(node.id):
            focus.set_open(node.id, False)
            return
        if node.in_split and node.row_key is not None:
            self.select(SPLIT_SCREEN_ID)
        elif node.parent_id is not None:
            self.select(node.parent_id)

    def _first_child(self, parent: NavNode) -> NavNode | None:
        for node in self.rows():
            if parent.is_split_screen:
                if node.in_split:
                    return node
            elif node.parent_id == parent.id and not node.is_line:
                return node
        return None

    def _pages(self) -> tuple[str, ...]:
        """Inspector pages with no navigator row: config pages, text clips, and
        strip rows."""
        session = self._controls.session
        pages = (
            *available_config_page_ids(session.settings.editor_mode),
            *self._text_clip_pages(),
        )
        if not session.timeline.panel_open:
            return pages
        return pages + tuple(
            timeline_row_node_id(slot) for slot in session.layer_z_order
        )

    def _text_clip_pages(self) -> tuple[str, ...]:
        session = self._controls.session
        if is_preset_curation_mode(session.settings.editor_mode):
            return ()
        return text_clip_node_ids(session)

    def _visible_ids(self, page_id: str) -> tuple[str, ...]:
        """Ids the selection may rest on when it asks for *page_id*: the rows,
        what a folded split screen hides, and, as compact sections may leave it
        out of the rows, the page and every layer."""
        expanded = set(self._controls.shell_focus.nav_expanded)
        if not self.opens_to_page:
            expanded |= {"layers"} | ancestor_ids(page_id)
        return tuple(
            node.id
            for node in build_navigator(self._controls.session, expanded)
            if not node.is_line
        )

    def rows(self) -> tuple[NavNode, ...]:
        """The rows the navigator shows now."""
        return build_navigator(
            self._controls.session,
            self._controls.shell_focus.nav_expanded,
            hidden=hidden_by_split(
                self._controls.session, self._controls.playhead_sec()
            ),
            split_open=self._controls.shell_focus.is_open(SPLIT_SCREEN_ID),
        )

    def lit_row_id(self, rows: Sequence[NavNode] | None = None) -> str | None:
        """The row that stands for the open page: its own, or the nearest
        one over it while compact sections leave it out, or the split screen's while that
        is folded over it. None when it has no row."""
        ids = {node.id for node in (self.rows() if rows is None else rows)}
        node_id: str | None = self._controls.shell_focus.selected_id
        in_group: Collection[str] = ()
        if SPLIT_SCREEN_ID in ids:
            group = self._controls.session.split_group or ()
            in_group = [layer_node_id(slot) for slot in group]
        while node_id is not None and node_id not in ids:
            in_split = node_id in in_group
            node_id = SPLIT_SCREEN_ID if in_split else parent_id_of(node_id)
            in_group = ()
        return node_id

    def _node(self, node_id: str) -> NavNode | None:
        for node in self.rows():
            if node.id == node_id:
                return node
        return None

    def _view(self) -> TuningViewState:
        playback = self._controls.playback
        return self._controls.build_view_state(paused=playback.paused)


def _set_inspector_cursor(focus, row: InspectorRow) -> None:
    if row.command_ids:
        focus.inspector_cursor = None
        focus.inspector_command_id = row.command_ids[0]
        return
    focus.inspector_cursor = row.descriptor
    focus.inspector_command_id = None
