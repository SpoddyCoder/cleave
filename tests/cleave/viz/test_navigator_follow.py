"""Navigator sections: one at a time follows the selected page, and compact
opens a row only when the user does."""

from __future__ import annotations

from dataclasses import replace

import pygame
import pytest

from cleave.viz.navigator import (
    POST_FX_LINE_ID,
    SPLIT_SCREEN_ID,
    TOGGLE_SOLO,
    build_navigator,
    initial_expanded_ids,
    layer_node_id,
    layer_page_node_id,
    timeline_row_node_id,
)
from cleave.viz.navigator_follow import FOLLOW_KEY_PAUSE_SEC
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_spec import row_available
from cleave.viz.session import remove_layer_from_session
from cleave.viz.shell_focus import ShellRegion
from tests.support.text_cards import CARD_1, CARD_2, add_cards
from tests.support.viz import keydown, make_controls

_LAYERS = ("layer_1", "layer_2")
_ROOTS = ["mixer", "split_screen", "layers", "timeline", "post_fx"]


def _controls(mode: str):
    controls = make_controls(_LAYERS)
    add_cards(controls.session)
    controls.cfg.editor = replace(controls.cfg.editor, navigator_sections=mode)
    controls.navigator_follow.tick(0.0)
    return controls


def _rows(controls) -> list[str]:
    return [node.id for node in controls.navigator.rows()]


def _go(controls, page_id: str) -> None:
    controls.navigator.follow_link(page_id)
    controls.navigator_follow.tick(0.0)


def test_keep_open_leaves_other_sections_alone() -> None:
    controls = _controls("keep-open")
    before = set(controls.shell_focus.nav_expanded)
    _go(controls, "timeline.grid")
    assert controls.shell_focus.nav_expanded == before | {"timeline"}


def test_only_the_selected_section_is_open() -> None:
    controls = _controls("one-at-a-time")
    assert _rows(controls) == ["mixer", "mixer.washout_guards", *_ROOTS[1:]]
    _go(controls, "post_fx.bloom")
    assert [node.id for node in controls.navigator.rows() if node.depth == 1] == [
        "post_fx.mirror",
        "post_fx.bloom",
        "post_fx.colour",
        "post_fx.fade",
    ]


@pytest.mark.parametrize("page_id", ["settings.ui", timeline_row_node_id("layer_1")])
def test_a_page_with_no_row_closes_every_section(page_id: str) -> None:
    controls = _controls("one-at-a-time")
    controls.shell_focus.selected_id = page_id
    controls.navigator_follow.tick(0.0)
    assert _rows(controls) == _ROOTS


def test_one_layer_is_open_at_a_time() -> None:
    controls = _controls("one-at-a-time")
    _go(controls, layer_page_node_id("layer_1", "effects"))
    assert layer_page_node_id("layer_1", "placement") in _rows(controls)
    _go(controls, layer_node_id("layer_2"))
    rows = _rows(controls)
    assert layer_page_node_id("layer_1", "effects") not in rows
    assert layer_page_node_id("layer_2", "effects") in rows


def test_compact_lights_the_layer_for_a_page_it_does_not_list() -> None:
    controls = _controls("compact")
    page = layer_page_node_id("layer_1", "effects")
    _go(controls, page)
    controls.navigator.reconcile()
    focus = controls.shell_focus
    assert focus.selected_id == page
    assert _rows(controls) == [
        "mixer",
        "split_screen",
        "layers",
        f"layers.{CARD_1}",
        f"layers.{CARD_2}",
        POST_FX_LINE_ID,
        layer_node_id("layer_1"),
        layer_node_id("layer_2"),
        *_ROOTS[3:],
    ]
    assert controls.navigator.lit_row_id() == layer_node_id("layer_1")

    controls.set_shell_region(ShellRegion.NAVIGATOR)
    controls.navigator.handle_keydown(keydown(pygame.K_RETURN))
    assert (focus.selected_id, focus.region) == (page, ShellRegion.INSPECTOR)

    controls.set_shell_region(ShellRegion.NAVIGATOR)
    controls.navigator.handle_keydown(keydown(pygame.K_DOWN))
    assert focus.selected_id == layer_node_id("layer_2")

    _go(controls, page)
    controls.set_shell_region(ShellRegion.NAVIGATOR)
    controls.navigator.handle_keydown(keydown(pygame.K_LEFT))
    assert focus.selected_id == layer_node_id("layer_1")


@pytest.mark.parametrize("mode", ["keep-open", "one-at-a-time", "compact"])
def test_text_rows_open_close_and_light_as_visualizers_do(mode: str) -> None:
    controls = _controls(mode)
    style, placement = f"layers.{CARD_1}:style", f"layers.{CARD_2}:placement"

    def listed(page: str) -> bool:
        return page in _rows(controls)

    _go(controls, style)
    assert controls.shell_focus.selected_id == style
    lit = f"layers.{CARD_1}" if mode == "compact" else style
    assert controls.navigator.lit_row_id() == lit
    assert listed(style) is (mode != "compact")
    # The next text layer's page closes it, unless sections stay open.
    _go(controls, placement)
    assert listed(style) is (mode == "keep-open")
    assert listed(placement) is (mode != "compact")
    _go(controls, "timeline")
    assert listed(placement) is (mode == "keep-open")


def test_arrow_keys_wait_for_a_pause_before_the_tree_moves() -> None:
    controls = _controls("one-at-a-time")
    focus = controls.shell_focus
    _go(controls, "mixer")
    before = _rows(controls)
    for _ in range(4):
        controls.navigator.handle_keydown(keydown(pygame.K_DOWN))
        controls.navigator_follow.tick(FOLLOW_KEY_PAUSE_SEC * 0.6)
        assert _rows(controls) == before
    assert focus.selected_id == "timeline"
    controls.navigator_follow.tick(FOLLOW_KEY_PAUSE_SEC)
    assert "timeline.grid" in _rows(controls)
    assert "mixer.washout_guards" not in _rows(controls)


def test_a_section_opened_by_hand_stays_until_another_page_is_selected() -> None:
    controls = _controls("one-at-a-time")
    controls.shell_focus.nav_expanded.add("layers")
    controls.navigator_follow.tick(1.0)
    assert f"layers.{CARD_1}" in _rows(controls)
    _go(controls, "timeline")
    assert f"layers.{CARD_1}" not in _rows(controls)


def test_drags_menus_and_skips_hold_the_tree() -> None:
    controls = _controls("one-at-a-time")
    follow = controls.navigator_follow
    before = _rows(controls)
    controls.navigator.select("timeline")
    follow.dragging = True
    follow.tick(1.0)
    follow.dragging = False
    follow.tick(1.0, held=True)
    assert _rows(controls) == before
    follow.skip()
    follow.tick(1.0)
    assert _rows(controls) == before
    assert follow.apply()
    assert "timeline.grid" in _rows(controls)


def test_going_back_to_keep_open_reopens_the_starting_sections() -> None:
    controls = _controls("one-at-a-time")
    _go(controls, "settings.ui")
    controls.settings.set_navigator_sections("keep-open")
    controls.navigator_follow.tick(0.0)
    assert controls.shell_focus.nav_expanded >= initial_expanded_ids(controls.session)


def test_preset_curation_keeps_layers_open() -> None:
    controls = _controls("one-at-a-time")
    _go(controls, "settings.ui")
    controls.session.settings.editor_mode = "preset_curation"
    controls.navigator_follow.tick(0.0)
    assert "layers" in controls.shell_focus.nav_expanded


def test_row_click_setting_is_off_only_while_sections_follow() -> None:
    controls = make_controls(_LAYERS)
    row = RowDescriptor(RowKind.SETTINGS_NAVIGATOR_EXPAND_CLICK)
    assert row_available(controls.build_view_state(paused=True), row)
    controls.settings.set_navigator_sections("one-at-a-time")
    assert not row_available(controls.build_view_state(paused=True), row)
    controls.settings.set_navigator_sections("compact")
    assert row_available(controls.build_view_state(paused=True), row)


def test_closed_sections_show_what_they_hide() -> None:
    controls = make_controls(_LAYERS)
    session = controls.session
    session.post_fx.fade.enabled = True
    session.post_fx.bloom.enabled = True
    session.solo_slot = "layer_2"
    closed = {node.id: node for node in build_navigator(session, ())}
    assert closed["post_fx"].label_value == "2 on"
    (solo,) = [m for m in closed["layers"].closed_marks if m.id == TOGGLE_SOLO]
    assert solo.slot == "layer_2"
    opened = {node.id: node for node in build_navigator(session, {"layers", "post_fx"})}
    assert opened["post_fx"].label_value == ""
    assert opened["layers"].closed_marks == ()


def test_the_closed_mixer_says_when_the_guards_are_off() -> None:
    session = make_controls(_LAYERS).session

    def value(expanded=()) -> str:
        return build_navigator(session, expanded)[0].label_value

    session.layout.mode = "stack"
    session.layout.washout_guards = True
    assert value() == ""
    session.layout.washout_guards = False
    assert value() == "guards off"
    assert value({"mixer"}) == ""
    # Split screen lists no Washout Guards, so nothing is hidden.
    session.layout.mode = "split"
    assert value() == ""


def test_closed_layer_counts_its_effects() -> None:
    session = make_controls(_LAYERS).session
    layer = session.layers["layer_1"]
    layer.stem, layer.effects = "drums", {}
    layer_id = layer_node_id("layer_1")

    def value(expanded=("layers",)) -> str:
        nodes = {node.id: node for node in build_navigator(session, expanded)}
        return nodes[layer_id].label_value

    assert value() == ""
    # Drums have no pitch effect, so a leftover one does not count.
    layer.effects = {"pulse": {"onset": 40}, "flash": {"onset": 0}, "hue": {"pitch": 50}}
    assert value() == "1 effect"
    layer.colour = replace(layer.colour, hue_deg=90)
    assert value() == "2 effects"
    assert value(("layers", layer_id)) == ""


def _shell_host():
    from tests.cleave.viz.test_shell_mouse import _host

    return _host()


def test_a_click_that_moves_the_rows_swallows_the_second_press() -> None:
    from cleave.viz.commands import command_context
    from cleave.viz.menu_bar import MenuBarState
    from cleave.viz.shell_host import draw_shell_frame

    controls = _controls("one-at-a-time")
    controls.session.solo_slot = "layer_2"
    with _shell_host() as host:
        host.context.controls = controls
        host.imgui.display_size = (1280, 720)
        draw_shell_frame(host, MenuBarState(), command_context(controls), 1 / 60)
        rows = {node.id: node for node in controls.navigator.rows()}
        panel = host.navigator
        panel._label_click(rows["layers"], True, False)
        assert f"layers.{CARD_1}" in _rows(controls)
        _, x, y = panel._moving_click
        assert panel.swallows_press(x, y)
        assert not panel.swallows_press(x, y)
        # Already open: nothing moves, so the next press counts.
        panel._label_click(rows["layers"], True, False)
        assert not panel.swallows_press(x, y)
        panel.toggle_expanded("layers")
        controls.navigator_follow.tick(1.0)
        assert f"layers.{CARD_1}" not in _rows(controls)


def _navigator_px(controls, *, saved: int, content: int) -> int:
    from types import SimpleNamespace

    from cleave.viz.app import live_shell_layout

    controls.cfg.editor = replace(controls.cfg.editor, navigator_height=saved)
    shell = SimpleNamespace(
        navigator_height=None,
        insp_width=None,
        help_width=None,
        timeline_height=None,
        nav_content_height_px=content,
        menu_bar_height_px=30,
    )
    runtime = SimpleNamespace(
        seed=SimpleNamespace(cfg=controls.cfg, session=controls.session),
        controls=controls,
        overlay_surface=SimpleNamespace(get_size=lambda: (1600, 900)),
        shell_host=shell,
    )
    return live_shell_layout(runtime).navigator[3]


def test_a_dragged_navigator_height_is_a_ceiling_while_following() -> None:
    assert _navigator_px(_controls("keep-open"), saved=400, content=200) == 400
    assert _navigator_px(_controls("one-at-a-time"), saved=400, content=200) == 200
    assert _navigator_px(_controls("one-at-a-time"), saved=150, content=200) == 150
    assert _navigator_px(_controls("compact"), saved=400, content=200) == 200


def _drawn_titles(controls, page_ids) -> dict[str, str]:
    """The inspector title each page draws, with the tree as the mode leaves it."""
    from unittest.mock import patch

    from cleave.viz import shell_inspector
    from cleave.viz.commands import command_context
    from cleave.viz.menu_bar import MenuBarState
    from cleave.viz.shell_host import draw_shell_frame

    titles: list[str] = []
    real = shell_inspector.draw_inspector_title

    def record(title, *args, **kwargs):
        titles.append(title)
        return real(title, *args, **kwargs)

    found: dict[str, str] = {}
    with (
        _shell_host() as host,
        patch.object(shell_inspector, "draw_inspector_title", record),
    ):
        host.context.controls = controls
        host.imgui.display_size = (1280, 720)
        for page_id in page_ids:
            controls.navigator.follow_link(page_id)
            controls.navigator_follow.tick(0.0)
            controls.navigator.reconcile()
            assert controls.shell_focus.selected_id == page_id
            titles.clear()
            draw_shell_frame(host, MenuBarState(), command_context(controls), 1 / 60)
            found[page_id] = titles[-1]
    return found


@pytest.mark.parametrize("split", [False, True])
def test_every_page_has_the_same_title_in_every_mode(split: bool) -> None:
    from cleave.viz.config_pages import available_config_page_ids
    from cleave.viz.navigator import all_navigator_ids

    drawn = {}
    for mode in ("keep-open", "one-at-a-time", "compact"):
        controls = _controls(mode)
        controls.session.layout.mode = "split" if split else "stack"
        controls.session.layers["layer_1"].preset_switching_trigger = "timer"
        pages = sorted(all_navigator_ids(controls.session)) + list(
            available_config_page_ids("visualizer")
        )
        assert layer_page_node_id("layer_1", "preset_list") in pages
        drawn[mode] = _drawn_titles(controls, pages)
    assert drawn["one-at-a-time"] == drawn["keep-open"]
    assert drawn["compact"] == drawn["keep-open"]
    for page_id, title in drawn["compact"].items():
        # A page id in place of its name. A layer's label has a colon and a space.
        named = title.replace(": ", " ")
        assert ":" not in named and "_" not in named, page_id
        # The split screen's row among the layers shows a page of its own root.
        if page_id != SPLIT_SCREEN_ID:
            assert title.count(" > ") >= page_id.startswith(("layer:", "layers."))


@pytest.mark.parametrize("mode", ["keep-open", "one-at-a-time", "compact"])
def test_a_page_opened_partway_through_a_frame_is_named(mode: str) -> None:
    """A press on a closed row's icon opens a page the frame's rows lack."""
    from cleave.viz.navigator import page_nodes
    from cleave.viz.shell_inspector_title import inspector_title

    controls = _controls(mode)
    controls.shell_focus.nav_expanded = set()
    stale = controls.navigator.rows()
    page = layer_page_node_id("layer_1", "milkdrop_preset")
    title = inspector_title(page_nodes(controls.session, page, stale), page)
    assert title.startswith("Layers > VIZ 1: ") and title.endswith("Milkdrop Preset")


def test_compact_keeps_the_open_page_when_its_layers_icon_is_pressed() -> None:
    controls = _controls("compact")
    page = layer_page_node_id("layer_1", "effects")
    _go(controls, page)
    controls.navigator.select_row(layer_node_id("layer_1"))
    assert controls.shell_focus.selected_id == page
    controls.navigator.select_row(layer_node_id("layer_2"))
    assert controls.shell_focus.selected_id == layer_node_id("layer_2")


def _every_page(controls) -> list[str]:
    from cleave.viz.navigator import all_navigator_ids

    return [
        *sorted(all_navigator_ids(controls.session)),
        "settings.ui",
        f"layers.{CARD_1}:clip:style",
    ]


@pytest.mark.parametrize("folded", [False, True])
def test_compact_rows_never_move_as_pages_open(folded: bool) -> None:
    controls = _controls("compact")
    if folded:
        controls.shell_focus.set_open("layers", False)
    before = _rows(controls)
    assert (before == _ROOTS) is folded
    for page in _every_page(controls):
        _go(controls, page)
        controls.navigator.reconcile()
        assert controls.shell_focus.selected_id == page
        assert _rows(controls) == before
        controls.navigator.show_in_place(page)
        assert _rows(controls) == before
    _go(controls, "post_fx.bloom")
    assert controls.navigator.lit_row_id() == "post_fx"


def test_compact_arrows_list_a_rows_pages_until_it_is_closed() -> None:
    controls = _controls("compact")
    layer = layer_node_id("layer_1")
    bloom, effects = "post_fx.bloom", layer_page_node_id("layer_1", "effects")
    closed = _rows(controls)
    with _shell_host() as host:
        host.context.controls = controls
        for row, page in (("post_fx", bloom), (layer, effects)):
            host.navigator.toggle_expanded(row)
            assert page in _rows(controls)
        opened = _rows(controls)
        # Going to a page, listed or not, moves nothing.
        for page in (bloom, "timeline.grid", effects, "mixer"):
            _go(controls, page)
            controls.navigator.reconcile()
            assert _rows(controls) == opened
        _go(controls, bloom)
        assert controls.navigator.lit_row_id() == bloom
        host.navigator.toggle_expanded("post_fx")
        assert controls.shell_focus.selected_id == bloom
        assert controls.navigator.lit_row_id() == "post_fx"
        host.navigator.toggle_expanded(layer)
    assert _rows(controls) == closed


def test_compact_right_and_left_open_and_close_a_row() -> None:
    controls = _controls("compact")
    _go(controls, "post_fx")
    controls.set_shell_region(ShellRegion.NAVIGATOR)
    controls.navigator.handle_keydown(keydown(pygame.K_RIGHT))
    assert "post_fx.bloom" in _rows(controls)
    controls.navigator.handle_keydown(keydown(pygame.K_LEFT))
    assert "post_fx.bloom" not in _rows(controls)


@pytest.mark.parametrize("click", ["click-toggle", "click-expand"])
def test_compact_label_clicks_open_only_layers(click: str) -> None:
    controls = _controls("compact")
    controls.cfg.editor = replace(controls.cfg.editor, navigator_expand_click=click)
    controls.shell_focus.set_open("layers", False)
    rows = {node.id: node for node in controls.navigator.rows()}
    with _shell_host() as host:
        host.context.controls = controls
        host.navigator._label_click(rows["post_fx"], True, False)
        assert controls.shell_focus.selected_id == "post_fx"
        assert _rows(controls) == _ROOTS
        host.navigator._label_click(rows["layers"], True, False)
    assert layer_node_id("layer_1") in _rows(controls)


@pytest.mark.parametrize("before", ["keep-open", "one-at-a-time"])
def test_switching_to_compact_closes_the_rows_of_pages(before: str) -> None:
    controls = _controls(before)
    _go(controls, "timeline.grid")
    controls.settings.set_navigator_sections("compact")
    controls.navigator_follow.tick(0.0)
    assert _rows(controls) == _rows(_controls("compact"))
    assert controls.navigator.lit_row_id() == "timeline"


def test_compact_folds_layers_over_the_open_page_and_opens_again() -> None:
    controls = _controls("compact")
    page = layer_page_node_id("layer_1", "effects")
    with _shell_host() as host:
        host.context.controls = controls
        _go(controls, page)
        host.navigator.toggle_expanded("layers")
    assert _rows(controls) == _ROOTS
    assert controls.shell_focus.selected_id == page
    assert controls.navigator.lit_row_id() == "layers"
    controls.set_shell_region(ShellRegion.NAVIGATOR)
    controls.navigator.handle_keydown(keydown(pygame.K_RIGHT))
    assert controls.shell_focus.selected_id == page
    assert controls.navigator.lit_row_id() == layer_node_id("layer_1")


def test_compact_moves_to_the_nearest_layer_when_one_goes_while_folded() -> None:
    controls = _controls("compact")
    controls.shell_focus.set_open("layers", False)
    _go(controls, layer_node_id("layer_1"))
    remove_layer_from_session(controls.session, "layer_1")
    controls.layer_lifecycle.removed_layer_index = 0
    controls.navigator.reconcile()
    assert controls.shell_focus.selected_id == layer_node_id("layer_2")
    assert _rows(controls) == _ROOTS


def test_leaving_compact_shows_the_open_page_in_the_tree() -> None:
    controls = _controls("compact")
    _go(controls, "timeline.grid")
    assert "timeline.grid" not in _rows(controls)
    controls.settings.set_navigator_sections("keep-open")
    controls.navigator_follow.tick(0.0)
    assert controls.navigator.lit_row_id() == "timeline.grid"


def test_compact_opens_layers_for_preset_curation() -> None:
    controls = _controls("compact")
    controls.shell_focus.set_open("layers", False)
    controls.session.settings.editor_mode = "preset_curation"
    controls.navigator_follow.tick(0.0)
    assert len(_rows(controls)) > 1


def test_compact_sections_still_say_what_is_on() -> None:
    controls = _controls("compact")
    controls.session.post_fx.bloom.enabled = True
    _go(controls, "post_fx.bloom")
    values = {node.id: node.label_value for node in controls.navigator.rows()}
    assert values["post_fx"] == "2 on"  # Fade starts on.


def test_right_click_on_a_tab_opens_its_page_and_its_rows_menu() -> None:
    from cleave.viz.commands import command_context
    from cleave.viz.menu_bar import MenuBarState
    from cleave.viz.shell_host import draw_shell_frame

    controls = _controls("compact")
    _go(controls, "post_fx")
    with _shell_host() as host:
        host.context.controls = controls
        host.imgui.display_size = (1280, 720)
        draw_shell_frame(host, MenuBarState(), command_context(controls), 1 / 60)
        hits = {page: rect for rect, page in host.inspector.tab_hits}
        x, y, w, h = hits["post_fx.bloom"]
        provider = host._inspector_menu_at(x + w / 2, y + h / 2)
    assert controls.shell_focus.selected_id == "post_fx.bloom"
    (switch,) = [e for e in provider() if getattr(e, "label", "") == "Enabled"]
    switch.run()
    assert controls.session.post_fx.bloom.enabled
