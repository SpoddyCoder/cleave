"""The split screen's row and marks: navigator, Layers page, strip, and pages."""

from __future__ import annotations

import pygame
import pytest

from cleave.layer_order import POST_FX_LINE, SPLIT_SCREEN, text_layer_key
from cleave.viz.context_menu import ContextMenuItem
from cleave.viz.inspector import build_inspector_rows
from cleave.viz.layer_visibility import build_timeline_view_state
from cleave.viz.navigator import (
    SPLIT_SCREEN_ID,
    TOGGLE_HIDDEN,
    build_navigator,
    layer_node_id,
)
from cleave.viz.navigator_context_menu import (
    layer_list_menu,
    navigator_node_menu_entries,
)
from cleave.viz.on_screen import BEHIND_SPLIT
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_spec import format_row_value, row_spec
from cleave.viz.session import set_layer_order
from cleave.viz.shell_focus import ShellRegion
from cleave.viz.timeline_panel_cache import timeline_static_signature
from cleave.viz.tuning_view_state import view_state_structure_signature
from tests.support.text_cards import put_text_layers, text_clip, text_layer
from tests.support.viz import keydown, make_controls

A, B = text_layer_key("a"), text_layer_key("b")
V1, V2, V3 = "layer_1", "layer_2", "layer_3"
WORDS = text_clip(0.0, 9.0, "one")


@pytest.fixture
def controls():
    """Text a, the line, V1, then V2 and V3 in the split, then text b behind it."""
    controls = make_controls((V1, V2, V3))
    session = controls.session
    put_text_layers(
        session, [text_layer(WORDS, layer_id="a"), text_layer(WORDS, layer_id="b")]
    )
    set_layer_order(session, [A, POST_FX_LINE, V1, V2, V3, B])
    session.layers[V1].in_split = False
    session.layout.mode = "split"
    controls.shell_focus.nav_expanded = {"layers"}
    return controls


def _nodes(controls):
    focus = controls.shell_focus
    return build_navigator(controls.session, focus.nav_expanded)


def _menu(entries) -> dict[str, ContextMenuItem]:
    return {e.label: e for e in entries if isinstance(e, ContextMenuItem)}


def _view(controls, t_sec: float = 1.0):
    return controls.build_view_state(paused=True, position_sec=t_sec)


def test_the_navigator_lists_the_split_over_its_visualizers(controls) -> None:
    listed = [
        (node.drag_key, node.depth) for node in _nodes(controls) if node.drag_key
    ]
    assert listed == [
        (A, 1), (POST_FX_LINE, 1), (V1, 1),
        (SPLIT_SCREEN, 1), (V2, 2), (V3, 2), (B, 1),
    ]  # fmt: skip
    controls.session.layout.mode = "stack"
    assert SPLIT_SCREEN_ID not in {node.id for node in _nodes(controls)}


def test_a_layer_behind_the_split_is_marked_and_says_why(controls) -> None:
    def marked() -> list[str]:
        return [
            node.drag_key
            for node in _nodes(controls)
            if any(toggle.id == TOGGLE_HIDDEN for toggle in node.toggles)
        ]

    assert marked() == [B]
    view = _view(controls)
    assert view.text.text_layer(B).on_screen.reason == BEHIND_SPLIT
    assert view.text.text_layer(A).on_screen.showing
    set_layer_order(controls.session, [A, POST_FX_LINE, V2, V3, V1, B])
    assert marked() == [V1, B]
    assert _view(controls).tracks[V1].on_screen.reason == BEHIND_SPLIT
    # Soloed, it is drawn alone, with no split over it.
    controls.session.solo_slot = V1
    assert marked() == []


def test_the_splits_row_opens_regions_and_moves_with_m(controls) -> None:
    controls.navigator.select(SPLIT_SCREEN_ID)
    focus = controls.shell_focus
    assert focus.selected_id == SPLIT_SCREEN_ID
    assert focus.page_id == "layout.regions"
    focus.region = ShellRegion.NAVIGATOR
    controls.navigator.handle_hotkey(keydown(pygame.K_m))
    assert controls.layer_rows.moving == SPLIT_SCREEN
    controls.handle_move_mode_keydown(keydown(pygame.K_UP))
    controls.handle_move_mode_keydown(keydown(pygame.K_m))
    order = controls.session.layer_order
    assert order == [A, POST_FX_LINE, V2, V3, V1, B]
    controls.undo()
    assert controls.session.layer_order == [A, POST_FX_LINE, V1, V2, V3, B]


def test_the_splits_row_locks_layout_with_l(controls) -> None:
    controls.navigator.select(SPLIT_SCREEN_ID)
    controls.shell_focus.region = ShellRegion.NAVIGATOR
    controls.navigator.handle_hotkey(keydown(pygame.K_l))
    assert controls.session.layout.locked


@pytest.mark.parametrize("listed", [False, True])
def test_the_menus_move_into_and_out_of_the_split(controls, listed: bool) -> None:
    def menu(key: str):
        if listed:
            return _menu(layer_list_menu(controls, key)())
        node = SPLIT_SCREEN_ID if key == SPLIT_SCREEN else layer_node_id(key)
        return _menu(navigator_node_menu_entries(controls, node, lambda _id: None))

    session = controls.session
    menu(V1)["Move into split screen"].run()
    assert session.split_group == (V1, V2, V3)
    menu(V3)["Move out of split screen"].run()
    assert session.split_group == (V1, V2)
    assert session.layer_order == [A, POST_FX_LINE, V3, V1, V2, B]
    session.layers[V3].placed = True
    refused = menu(V3)["Move into split screen"]
    assert not refused.enabled
    assert refused.hint == "Turn placed visualizer off first"
    own = menu(SPLIT_SCREEN)
    assert {"Move up", "Move down"} <= own.keys()
    assert not any("Post-FX" in label for label in own)
    own["Move down"].run()
    assert session.layer_order == [A, POST_FX_LINE, V3, B, V1, V2]
    session.layout.mode = "stack"
    assert not any("split screen" in label for label in menu(V1) if "Move" in label)


def test_the_layers_page_lists_the_split_and_opens_regions(controls) -> None:
    desc = RowDescriptor(RowKind.LAYERS_SPLIT_SCREEN)
    rows = [row.descriptor for row in build_inspector_rows(_view(controls), "layers")]
    at = rows.index(desc)
    assert [row.slot for row in rows[at + 1 : at + 3]] == [V2, V3]
    assert format_row_value(_view(controls), desc) == controls.session.layout.pattern
    for slot in (V2, V3):
        controls.session.layers[slot].in_split = False
    assert format_row_value(_view(controls), desc) == "drag a visualizer in"
    rows = [row.descriptor for row in build_inspector_rows(_view(controls), "layers")]
    # Empty, it is the last of the layers.
    assert rows[rows.index(desc) - 1].text_layer == B
    row_spec(desc.kind).apply_action(controls, desc)
    assert controls.shell_focus.selected_id == "layout.regions"


def test_the_visualizers_own_row(controls) -> None:
    desc = RowDescriptor(RowKind.TRACK_IN_SPLIT, slot=V1)
    spec = row_spec(desc.kind)

    def kinds() -> list[RowKind]:
        rows = build_inspector_rows(_view(controls), layer_node_id(V1))
        return [row.descriptor.kind for row in rows if row.descriptor is not None]

    assert desc.kind in kinds()
    assert format_row_value(_view(controls), desc) == "off"
    spec.apply_horizontal(controls, desc, True, False)
    assert controls.session.split_group == (V1, V2, V3)
    assert format_row_value(_view(controls), desc) == "on"
    controls.session.layers[V1].placed = True
    assert format_row_value(_view(controls), desc) == "off"
    assert not spec.available(_view(controls), desc)
    assert "placed" in spec.tooltip(_view(controls), desc)
    controls.session.layout.mode = "stack"
    assert desc.kind not in kinds()


def test_the_strip_joins_the_split_and_greys_what_it_hides(controls) -> None:
    def strip():
        return build_timeline_view_state(controls.session, 1.0, 30.0)

    state = strip()
    assert state.row_keys == (A, V1, V2, V3, B)
    assert state.split_rows == (2, 3)
    assert state.hidden_rows == {B}
    seen = [timeline_static_signature(state, panel_w=900, panel_h=200, visibility=1.0)]
    controls.layer_rows.set_in_split(V1, True)
    state = strip()
    assert state.split_rows == (1, 3)
    seen.append(
        timeline_static_signature(state, panel_w=900, panel_h=200, visibility=1.0)
    )
    assert seen[0] != seen[1]
    controls.session.layout.mode = "stack"
    state = strip()
    assert state.split_rows is None and not state.hidden_rows


def test_structure_signature_invalidates_on_in_split(controls) -> None:
    def signature() -> str:
        return view_state_structure_signature(controls.session, controls._config_save)

    before = signature()
    controls.session.layers[V1].in_split = True
    assert signature() != before


def test_visualizer_cuts_has_only_the_notice_while_every_one_is_in_the_split(
    controls,
) -> None:
    def page():
        return build_inspector_rows(_view(controls), "timeline.visualizer_cuts")

    assert page()[-1].command_ids == ("timeline.set_visualizer_cuts",)
    controls.layer_rows.set_in_split(V1, True)
    rows = page()
    assert [row.descriptor.kind for row in rows] == [RowKind.TIMELINE_CUTS_NOTICE]
    assert "Layout > Regions" in row_spec(RowKind.TIMELINE_CUTS_NOTICE).panel_label
    controls.session.layers[V2].placed = True
    assert len(page()) > 1
