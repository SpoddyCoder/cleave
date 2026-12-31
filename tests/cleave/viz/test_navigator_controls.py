"""Navigator Enter, selection, and reconcile."""

from __future__ import annotations

import pytest

from cleave.viz.inspector import build_inspector_rows
from cleave.viz.navigator import layer_node_id, layer_page_node_id
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.shell_focus import ShellRegion
from tests.support.text_cards import CARD_1, add_cards
from tests.support.viz import (
    make_controls,
    make_controls_with_manager,
)


def test_open_page_shows_a_project_page_without_a_navigator_row() -> None:
    controls = make_controls(("layer_1",))
    focus = controls.shell_focus
    expanded = set(focus.nav_expanded)
    controls.navigator.open_page("project.settings")
    assert focus.selected_id == "project.settings"
    assert focus.region is ShellRegion.INSPECTOR
    assert focus.nav_expanded == expanded
    assert focus.inspector_cursor == RowDescriptor(
        RowKind.PROJECT_RESOLUTION_WIDTH
    )


def test_open_page_survives_reconcile_and_quick_step_leaves_it() -> None:
    controls = make_controls(("layer_1",))
    focus = controls.shell_focus
    controls.navigator.open_page("settings.ui")
    controls.navigator.reconcile()
    assert focus.selected_id == "settings.ui"
    assert focus.region is ShellRegion.INSPECTOR

    controls.navigator.quick_step(1)
    assert focus.selected_id == "mixer"
    controls.navigator.open_page("settings.ui")
    controls.navigator.quick_step(-1)
    assert focus.selected_id == "post_fx"


def test_enter_on_root_page_focuses_its_first_row() -> None:
    controls = make_controls(("layer_1",))
    focus = controls.shell_focus
    for node_id, kind in (
        ("post_fx", RowKind.POST_FX_LOCKED),
        ("split_screen", RowKind.SPLIT_SCREEN_ENABLED),
        ("timeline", RowKind.TIMELINE_LOCKED),
    ):
        controls.navigator.select(node_id)
        controls.navigator.activate()
        assert focus.selected_id == node_id
        assert focus.region is ShellRegion.INSPECTOR
        assert focus.inspector_cursor == RowDescriptor(kind)


def test_enter_on_pages_focuses_first_navigable_row() -> None:
    controls = make_controls(("layer_1",))
    add_cards(controls.session)
    focus = controls.shell_focus
    view = controls.build_view_state(paused=controls.playback.paused)
    for node_id in (
        f"layers.{CARD_1}",
        "post_fx.fade",
        "split_screen",
        "timeline.grid",
        layer_page_node_id("layer_1", "effects"),
    ):
        controls.navigator.select(node_id)
        controls.navigator.activate()
        assert focus.region is ShellRegion.INSPECTOR
        assert focus.selected_id == node_id
        assert focus.inspector_cursor == next(
            row.descriptor
            for row in build_inspector_rows(view, node_id)
            if row.navigable and row.descriptor is not None
        )


def test_enter_on_layers_opens_inspector() -> None:
    controls = make_controls(("layer_1",))
    controls.navigator.select("layers")
    before = controls.focus_descriptor
    controls.navigator.activate()
    assert controls.shell_focus.region is ShellRegion.INSPECTOR
    assert controls.focus_descriptor == before
    view = controls.build_view_state(paused=controls.playback.paused)
    focus = controls.shell_focus
    rows = build_inspector_rows(
        view, "layers"
    )
    assert [row.descriptor.kind for row in rows if row.descriptor is not None] == [
        RowKind.LAYERS_POST_FX_LINE,
        RowKind.LAYERS_ITEM,
        RowKind.LAYERS_VISUALIZERS_HEADER,
    ]
    assert focus.inspector_command_id == "layers.add"
    assert focus.inspector_cursor is None

    controls.navigator.select(layer_node_id("layer_1"))
    controls.navigator.activate()
    assert controls.shell_focus.region is ShellRegion.INSPECTOR
    assert controls.focus_descriptor == before
    layer_rows = build_inspector_rows(
        view, layer_node_id("layer_1")
    )
    layer_kinds = [
        row.descriptor.kind
        for row in layer_rows
        if row.descriptor is not None
    ]
    assert RowKind.TRACK_HEADER not in layer_kinds
    assert RowKind.TRACK_STEM in layer_kinds
    assert RowKind.TRACK_PRESET not in layer_kinds
    assert focus.inspector_cursor == next(
        row.descriptor
        for row in layer_rows
        if row.navigable and row.descriptor is not None
    )


def test_selecting_nodes_does_not_move_the_leftover_cursor() -> None:
    controls = make_controls(("layer_1",))
    before = controls.focus_descriptor
    for node_id in ("post_fx", "layers", layer_node_id("layer_1")):
        controls.navigator.select(node_id)
        assert controls.shell_focus.region is ShellRegion.NAVIGATOR
        assert controls.focus_descriptor == before


def test_quick_step_stays_on_top_level_ids() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    focus = controls.shell_focus
    controls.navigator.select("post_fx")
    controls.navigator.quick_step(1)
    assert focus.selected_id == "mixer"
    controls.navigator.quick_step(1)
    assert focus.selected_id == "split_screen"
    controls.navigator.quick_step(-1)
    assert focus.selected_id == "mixer"


def test_quick_step_from_a_child_moves_from_its_root() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    focus = controls.shell_focus
    controls.navigator.select("post_fx.fade")
    controls.navigator.quick_step(1)
    assert focus.selected_id == "mixer"

    controls.navigator.select(layer_page_node_id("layer_2", "effects"))
    controls.navigator.quick_step(-1)
    assert focus.selected_id == "split_screen"


def test_delete_reconciles_to_nearest_layer_sibling() -> None:
    controls, manager = make_controls_with_manager(("layer_1", "layer_2", "layer_3"))
    controls.navigator.select(layer_node_id("layer_2"))

    def remove(slot: str) -> None:
        controls.session.layer_order.remove(slot)
        del controls.session.layers[slot]

    manager.remove_layer.side_effect = remove
    controls.layer_lifecycle.confirm_delete("layer_2")
    assert controls.shell_focus.selected_id == layer_node_id("layer_3")
    assert controls.layer_lifecycle.removed_layer_index is None

    controls.layer_lifecycle.confirm_delete("layer_3")
    assert controls.shell_focus.selected_id == layer_node_id("layer_1")


def test_delete_from_a_layer_page_lands_on_a_sibling_layer() -> None:
    controls, manager = make_controls_with_manager(("layer_1", "layer_2"))
    controls.navigator.select(layer_page_node_id("layer_2", "effects"))

    def remove(slot: str) -> None:
        controls.session.layer_order.remove(slot)
        del controls.session.layers[slot]

    manager.remove_layer.side_effect = remove
    controls.layer_lifecycle.confirm_delete("layer_2")
    assert controls.shell_focus.selected_id == layer_node_id("layer_1")


def test_reconcile_opens_the_branch_it_lands_on() -> None:
    controls = make_controls(("layer_1",))
    focus = controls.shell_focus
    controls.navigator.open_page("project.settings")
    controls.session.settings.editor_mode = "preset_curation"
    controls.navigator.reconcile()
    assert focus.selected_id == "layers"
    assert "layers" in focus.nav_expanded


def test_switching_off_moves_selection_off_the_preset_list_page() -> None:
    controls = make_controls(("layer_1",))
    focus = controls.shell_focus
    layer = controls.session.layers["layer_1"]
    layer.preset_switching_trigger = "timer"
    page = layer_page_node_id("layer_1", "preset_list")
    controls.navigator.select(page)
    controls.navigator.reconcile()
    assert focus.selected_id == page

    layer.preset_switching_trigger = "off"
    controls.navigator.reconcile()
    assert focus.selected_id == layer_node_id("layer_1")


def _visit(controls, page_id: str) -> None:
    controls.shell_focus.selected_id = page_id
    controls.page_history.observe(page_id, 0.0)
    controls.page_history.observe(page_id, 5.0)


def test_back_selects_the_previous_page_and_opens_its_ancestors() -> None:
    controls = make_controls(("layer_1",))
    focus = controls.shell_focus
    page = layer_page_node_id("layer_1", "effects")
    _visit(controls, "layers")
    _visit(controls, page)
    _visit(controls, "post_fx")
    focus.nav_expanded = set()
    assert controls.navigator.history_targets() == (page, None)
    controls.navigator.go_back()
    assert focus.selected_id == page
    assert {"layers", layer_node_id("layer_1")} <= focus.nav_expanded
    assert focus.region is ShellRegion.NAVIGATOR
    assert controls.navigator.history_targets()[1] == "post_fx"
    controls.navigator.go_forward()
    assert focus.selected_id == "post_fx"


def test_back_in_the_inspector_keeps_focus_and_moves_the_cursor() -> None:
    controls = make_controls(("layer_1",))
    focus = controls.shell_focus
    _visit(controls, "split_screen")
    controls.navigator.open_page("project.settings")
    _visit(controls, "project.settings")
    assert focus.region is ShellRegion.INSPECTOR
    controls.navigator.go_back()
    assert focus.selected_id == "split_screen"
    assert focus.region is ShellRegion.INSPECTOR
    assert focus.inspector_cursor == RowDescriptor(RowKind.SPLIT_SCREEN_ENABLED)


def test_back_skips_a_page_whose_layer_was_removed() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    _visit(controls, "split_screen")
    _visit(controls, layer_node_id("layer_2"))
    _visit(controls, "post_fx")
    controls.session.layer_order.remove("layer_2")
    del controls.session.layers["layer_2"]
    controls.navigator.go_back()
    assert controls.shell_focus.selected_id == "split_screen"


def test_back_from_the_strip_to_a_navigator_page_leaves_the_strip() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    controls.session.timeline.panel_open = True
    _visit(controls, "split_screen")
    controls.set_shell_region(ShellRegion.TIMELINE)
    controls.set_timeline_focus_row(1)
    _visit(controls, "timeline.row:layer_2")
    assert controls.shell_focus.selected_id == "timeline.row:layer_2"
    controls.navigator.go_back()
    assert controls.shell_focus.selected_id == "split_screen"
    assert controls.shell_focus.region is ShellRegion.NAVIGATOR
    controls.navigator.go_forward()
    assert controls.shell_focus.selected_id == "timeline.row:layer_2"
    assert controls.session.timeline.focus_row == 1


class _OpenBrowser:
    """Stand-in for an open preset browser that records a cancel."""

    def __init__(self) -> None:
        self.active = True
        self.cancelled = 0

    def cancel(self) -> None:
        self.cancelled += 1
        self.active = False


def test_moving_to_another_page_closes_the_preset_browser() -> None:
    controls = make_controls(("layer_1",))
    for move in (
        lambda: controls.navigator.open_page("settings.ui"),
        lambda: controls.navigator.select(layer_node_id("layer_1")),
        lambda: controls.navigator.quick_step(1),
    ):
        browser = _OpenBrowser()
        controls.preset_browser = browser
        move()
        assert browser.cancelled == 1


def test_follow_link_opens_a_navigator_page_and_a_config_page() -> None:
    controls = make_controls(("layer_1",))
    focus = controls.shell_focus
    page = f"{layer_node_id('layer_1')}:milkdrop_preset"
    controls.navigator.follow_link(page)
    assert focus.selected_id == page
    assert focus.region is ShellRegion.INSPECTOR
    controls.navigator.follow_link("settings.ui")
    assert focus.selected_id == "settings.ui"
    assert focus.region is ShellRegion.INSPECTOR


@pytest.mark.parametrize("page_id", ["settings.latency", "timeline.row:layer_1"])
def test_follow_link_to_the_open_page_stays_on_it(page_id: str) -> None:
    controls = make_controls(("layer_1",))
    focus = controls.shell_focus
    focus.selected_id = page_id
    expanded = set(focus.nav_expanded)
    controls.navigator.follow_link(page_id)
    assert focus.selected_id == page_id
    assert focus.nav_expanded == expanded


def test_selecting_a_layer_or_its_page_reveals_its_strip_row() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    view = controls.session.timeline.strip_view
    controls.navigator.select("post_fx")
    assert view.pending_row is None
    controls.navigator.select(layer_node_id("layer_2"))
    assert view.pending_row == 1
    controls.navigator.select(layer_page_node_id("layer_1", "effects"))
    assert view.pending_row == 0
