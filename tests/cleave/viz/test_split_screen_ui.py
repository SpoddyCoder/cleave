"""The split screen's row and marks: navigator, Layers page, strip, and pages."""

from __future__ import annotations

import os

import pygame
import pytest
from imgui_bundle import imgui

from cleave.layer_order import POST_FX_LINE, SPLIT_SCREEN, text_layer_key
from cleave.viz.context_menu import ContextMenuItem
from cleave.viz.drag_reorder import DRAG_MIXER
from cleave.viz.inspector import build_inspector_rows
from cleave.viz.layer_visibility import build_timeline_view_state
from cleave.viz.navigator import (
    SPLIT_SCREEN_ID,
    TOGGLE_HIDDEN,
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
from tests.support.viz import keydown, make_controls, press_layer_row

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
    return controls.navigator.rows()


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
    controls.session.solo_slot = None
    # The split lets it show with another blend mode, or less than full opacity.
    layout = controls.session.layout
    layout.split_blend_mode = "cover"
    assert marked() == []
    assert _view(controls).tracks[V1].on_screen.reason != BEHIND_SPLIT
    layout.split_blend_mode, layout.split_opacity_pct = "solid", 99
    assert marked() == []
    layout.split_opacity_pct = 100
    assert marked() == [V1, B]
    # Nobody in the split shows, so nothing covers them.
    for slot in (V2, V3):
        controls.session.layers[slot].enabled = False
    assert marked() == []


def test_the_splits_row_opens_its_page_and_moves_with_m(controls) -> None:
    controls.navigator.select(SPLIT_SCREEN_ID)
    focus = controls.shell_focus
    assert focus.selected_id == SPLIT_SCREEN_ID
    assert focus.page_id == "split_screen"
    focus.region = ShellRegion.NAVIGATOR
    controls.navigator.handle_hotkey(keydown(pygame.K_m))
    assert controls.layer_rows.moving == SPLIT_SCREEN
    controls.handle_move_mode_keydown(keydown(pygame.K_UP))
    controls.handle_move_mode_keydown(keydown(pygame.K_m))
    order = controls.session.layer_order
    assert order == [A, POST_FX_LINE, V2, V3, V1, B]
    controls.undo()
    assert controls.session.layer_order == [A, POST_FX_LINE, V1, V2, V3, B]


def test_the_splits_row_takes_e_and_l_for_its_page(controls) -> None:
    controls.navigator.select(SPLIT_SCREEN_ID)
    controls.shell_focus.region = ShellRegion.NAVIGATOR
    controls.navigator.handle_hotkey(keydown(pygame.K_l))
    assert controls.session.layout.locked
    assert not controls.session.mixer_locked
    controls.navigator.handle_hotkey(keydown(pygame.K_e))
    assert controls.session.layout.split
    controls.session.layout.locked = False
    controls.navigator.handle_hotkey(keydown(pygame.K_e))
    assert not controls.session.layout.split
    # Its row is gone, so another page takes over.
    controls.navigator.reconcile()
    assert controls.shell_focus.selected_id != SPLIT_SCREEN_ID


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
    assert own.keys() >= {"Move up", "Move down", "Move above Post-FX"}
    assert not any("split screen" in label for label in own)
    own["Move down"].run()
    assert session.layer_order == [A, POST_FX_LINE, V3, B, V1, V2]
    session.layout.mode = "stack"
    assert not any("split screen" in label for label in menu(V1) if "Move" in label)


def test_the_layers_page_lists_the_split_and_opens_its_page(controls) -> None:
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
    assert controls.shell_focus.selected_id == "split_screen"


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
    assert "on Split Screen" in row_spec(RowKind.TIMELINE_CUTS_NOTICE).panel_label
    controls.session.layers[V2].placed = True
    assert len(page()) > 1


# --- The Mixer's Split screen card ----------------------------------------------

SPLIT_CARD = RowDescriptor(RowKind.MIXER_SPLIT)


def _mixer_page(controls) -> list[str]:
    rows = []
    for row in build_inspector_rows(_view(controls), "mixer"):
        if row.post_fx_line:
            rows.append(POST_FX_LINE)
        elif row.descriptor is not None:
            rows.append(row.descriptor.slot or row.descriptor.kind.name)
    return rows


def test_the_mixer_has_a_split_card_where_the_group_is(controls) -> None:
    session = controls.session
    assert _mixer_page(controls) == [V1, "MIXER_SPLIT", V2, V3, "MIXER_OUTPUT"]
    set_layer_order(session, [A, V2, V3, POST_FX_LINE, V1, B])
    assert _mixer_page(controls) == [
        "MIXER_SPLIT", V2, V3, POST_FX_LINE, V1, "MIXER_OUTPUT",
    ]  # fmt: skip
    set_layer_order(session, [A, V1, POST_FX_LINE, V2, V3, B])
    assert _mixer_page(controls)[:3] == [V1, POST_FX_LINE, "MIXER_SPLIT"]
    for slot in (V2, V3):
        session.layers[slot].in_split = False
    assert "MIXER_SPLIT" not in _mixer_page(controls)
    session.layout.mode = "stack"
    assert "MIXER_SPLIT" not in _mixer_page(controls)


def test_dividers_inside_the_split_are_indented_with_its_cards(controls) -> None:
    def dividers() -> list[bool]:
        rows = build_inspector_rows(_view(controls), "mixer")
        return [row.in_split for row in rows if row.divider]

    # V1 | split card, V2, V3 | Output
    assert dividers() == [False, True, True, False]
    controls.shell_focus.toggle_split_fold("mixer")
    assert dividers() == [False, False]


def test_the_rail_runs_from_the_split_card_to_its_last_card(
    controls, monkeypatch
) -> None:
    from types import SimpleNamespace

    from cleave.viz import shell_inspector

    rails: list[tuple[float, float, float]] = []
    draw_rail = shell_inspector._draw_split_rail

    def note_rail(x: float, top: float, bottom: float) -> None:
        rails.append((x, top, bottom))
        draw_rail(x, top, bottom)

    monkeypatch.setattr(shell_inspector, "_draw_split_rail", note_rail)
    spans: dict[str, tuple[float, float]] = {}

    def draw_row(_state, row) -> None:
        top = imgui.get_cursor_screen_pos().y
        imgui.dummy(imgui.ImVec2(100.0, 40.0))
        desc = row.descriptor
        assert row.depth == 0  # The rail and dividers start at the same edge.
        spans[desc.slot or desc.kind.name] = (top, top + 40.0)

    panel = SimpleNamespace(
        _ctx=SimpleNamespace(
            controls=SimpleNamespace(
                shell_focus=controls.shell_focus, session=controls.session
            )
        ),
        draw_row=draw_row,
    )
    context = imgui.create_context()
    try:
        io = imgui.get_io()
        io.set_ini_filename(os.devnull)
        io.display_size = imgui.ImVec2(1000.0, 600.0)
        io.backend_flags = int(io.backend_flags) | int(
            imgui.BackendFlags_.renderer_has_textures
        )

        def frame() -> None:
            state = _view(controls)
            imgui.new_frame()
            imgui.begin("panel")
            with shell_inspector.padded_rows():
                shell_inspector.InspectorPanel._draw_rows(
                    panel, state, build_inspector_rows(state, "mixer")
                )
            imgui.end()
            imgui.render()

        frame()
        ((_x, top, bottom),) = rails
        assert spans["MIXER_SPLIT"][0] < top < spans[V2][0]
        assert bottom == pytest.approx(spans[V3][1])
        rails.clear()
        controls.shell_focus.toggle_split_fold("mixer")
        frame()
        assert rails == []
    finally:
        imgui.destroy_context(context)


def test_the_split_card_takes_the_keys_of_a_layer_card(controls) -> None:
    layout = controls.session.layout

    def press(key: int, mod: int = 0) -> None:
        controls.shell_focus.selected_id = "mixer"
        press_layer_row(controls, SPLIT_CARD, keydown(key, mod=mod))

    press(pygame.K_LEFT)
    assert layout.split_opacity_pct == 99
    press(pygame.K_PAGEDOWN)
    assert layout.split_opacity_pct == 89
    press(pygame.K_b, pygame.KMOD_SHIFT)
    assert layout.split_blend_mode == "cover"
    press(pygame.K_b)
    assert layout.split_blend_mode == "solid"
    # Its card goes by the Mixer's lock, not its own page's.
    layout.locked = True
    press(pygame.K_PAGEDOWN)
    assert layout.split_opacity_pct == 79
    press(pygame.K_PAGEUP)
    controls.session.mixer_locked = True
    press(pygame.K_b, pygame.KMOD_SHIFT)
    press(pygame.K_PAGEUP)
    assert (layout.split_blend_mode, layout.split_opacity_pct) == ("solid", 89)


def test_the_split_card_draws_and_its_fader_drags(controls) -> None:
    from types import SimpleNamespace

    from cleave.viz.inspector import InspectorRow
    from cleave.viz.shell_inspector_mixer import MixerCards

    combos: list[str] = []
    shell = SimpleNamespace(
        controls=SimpleNamespace(
            layout=controls.layout,
            session=controls.session,
            shell_focus=controls.shell_focus,
            layer_rows=controls.layer_rows,
            inspector=SimpleNamespace(focus_row=lambda _row: None),
        ),
        input_blocked=lambda: False,
    )
    values = SimpleNamespace(
        control_hovered=False,
        press_swallowed=False,
        draw_choice_value=lambda _s, _r, _d, _o, shown, **_k: combos.append(shown),
    )
    handles: list[tuple[str, str]] = []

    def handle(kind, key, _x, _band, **_kwargs) -> bool:
        handles.append((kind, key))
        return False

    cards = MixerCards(shell, values, SimpleNamespace(draw_layer_handle=handle))
    state = _view(controls)
    row = InspectorRow(SPLIT_CARD, is_heading=False, depth=1, navigable=True)
    context = imgui.create_context()
    try:
        io = imgui.get_io()
        io.set_ini_filename(os.devnull)
        io.display_size = imgui.ImVec2(1000.0, 200.0)
        io.backend_flags = int(io.backend_flags) | int(
            imgui.BackendFlags_.renderer_has_textures
        )
        spot = [0.0, 0.0]

        def frame() -> None:
            imgui.new_frame()
            imgui.set_next_window_pos(imgui.ImVec2(0.0, 0.0))
            imgui.set_next_window_size(imgui.ImVec2(900.0, 180.0))
            imgui.begin("panel")
            imgui.selectable("##card", False)
            top, bottom = imgui.get_item_rect_min(), imgui.get_item_rect_max()
            spot[:] = [bottom.x - 60.0, (top.y + bottom.y) / 2]
            cards.draw(
                state, row, SPLIT_CARD,
                activated=imgui.is_item_activated(),
                active=imgui.is_item_active(),
                hovered=False, stepped=True, tone=None,
            )
            imgui.end()
            imgui.render()

        frame()
        assert combos == ["solid"]
        assert handles == [(DRAG_MIXER, SPLIT_SCREEN)]
        assert [label for _x, label, _c in _headings(cards, state)] == [
            "blend mode", "opacity", "audio",
        ]  # fmt: skip
        io.add_mouse_pos_event(*spot)
        frame()
        frame()
        io.add_mouse_button_event(0, True)
        frame()
        assert 50 < controls.session.layout.split_opacity_pct < 100
    finally:
        imgui.destroy_context(context)


def _headings(cards, state):
    imgui.new_frame()
    try:
        return cards.column_headings(state)
    finally:
        imgui.end_frame()


# --- Folding the split screen --------------------------------------------------


def test_the_navigator_folds_the_split_with_the_keys(controls) -> None:
    def keys() -> list[str]:
        return [node.drag_key for node in _nodes(controls) if node.drag_key]

    navigator, focus = controls.navigator, controls.shell_focus
    navigator.select(layer_node_id(V3))
    navigator.handle_keydown(keydown(pygame.K_LEFT))
    assert focus.selected_id == SPLIT_SCREEN_ID
    navigator.handle_keydown(keydown(pygame.K_LEFT))
    assert keys() == [A, POST_FX_LINE, V1, SPLIT_SCREEN, B]
    row = next(node for node in _nodes(controls) if node.is_split_screen)
    assert row.label_value == "2 visualizers"
    # It moves as one row, and opening a visualizer in it lights it.
    controls.layer_rows.step(SPLIT_SCREEN, 1)
    assert controls.session.layer_order == [A, POST_FX_LINE, V1, B, V2, V3]
    navigator.select(layer_node_id(V2))
    assert focus.selected_id == layer_node_id(V2)
    assert navigator.lit_row_id() == SPLIT_SCREEN_ID
    assert keys() == [A, POST_FX_LINE, V1, B, SPLIT_SCREEN]
    navigator.select(layer_node_id(V1))
    assert navigator.lit_row_id() == layer_node_id(V1)
    navigator.select(SPLIT_SCREEN_ID)
    for selected in (SPLIT_SCREEN_ID, layer_node_id(V2)):
        navigator.handle_keydown(keydown(pygame.K_RIGHT))
        assert focus.selected_id == selected
    assert keys() == [A, POST_FX_LINE, V1, B, SPLIT_SCREEN, V2, V3]


def test_a_folded_split_shows_the_solo_and_no_arrow_while_empty(controls) -> None:
    controls.shell_focus.toggle_split_fold("navigator")
    controls.session.solo_slot = V1

    def row():
        return next(node for node in _nodes(controls) if node.is_split_screen)

    assert row().closed_marks == ()
    controls.session.solo_slot = V2
    assert [mark.slot for mark in row().closed_marks] == [V2]
    controls.session.solo_slot = None
    for slot in (V2, V3):
        controls.session.layers[slot].in_split = False
    assert not row().expandable
    assert row().label_value == "drag a visualizer in"


def test_each_list_folds_the_split_by_itself(controls) -> None:
    def layers() -> list[str]:
        rows = build_inspector_rows(_view(controls), "layers")
        return [row.descriptor.slot for row in rows if row.descriptor and row.descriptor.slot]

    controls.shell_focus.selected_id = "mixer"
    press_layer_row(controls, SPLIT_CARD, keydown(pygame.K_f))
    assert _mixer_page(controls) == [V1, "MIXER_SPLIT", "MIXER_OUTPUT"]
    assert layers() == [V1, V2, V3]
    desc = RowDescriptor(RowKind.LAYERS_SPLIT_SCREEN)
    controls.shell_focus.selected_id = "layers"
    press_layer_row(controls, desc, keydown(pygame.K_f))
    assert layers() == [V1]
    assert format_row_value(_view(controls), desc) == "2 visualizers"
    # A visualizer's mixer row unfolds the split screen its card is in.
    note = RowDescriptor(RowKind.TRACK_MIXER_NOTE, slot=V2)
    row_spec(note.kind).apply_action(controls, note)
    assert V2 in _mixer_page(controls)
    assert controls.shell_focus.inspector_cursor.slot == V2
