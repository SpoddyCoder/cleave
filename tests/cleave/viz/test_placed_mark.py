"""The icon that marks a placed layer: with the navigator's and inspector title's
information icons, and after its name on its Mixer card."""

from __future__ import annotations

import os
from types import SimpleNamespace

import pytest
from imgui_bundle import imgui

from cleave.viz.navigator import (
    LAYER_PAGE_PLACEMENT,
    TOGGLE_ENABLED,
    TOGGLE_LOCK,
    TOGGLE_PLACED,
    TOGGLE_WARN,
    build_navigator,
    layer_node_id,
    layer_page_node_id,
    page_toggles,
    placed_mark_tooltip,
)
from cleave.viz.row_hotkeys import activate_header_toggle
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.session import TuningSession
from cleave.viz.shell_inspector_mixer import MixerCards
from cleave.viz.shell_inspector_title import TitleButton, title_buttons_beside_tabs
from tests.support.viz import make_controls


def _marked(session: TuningSession) -> list[str]:
    """Layers whose navigator row has the placed icon."""
    return [
        node.slot
        for node in build_navigator(session, {"layers"})
        if node.slot is not None
        and any(toggle.id == TOGGLE_PLACED for toggle in node.toggles)
    ]


@pytest.mark.parametrize("mode", ["stack", "split"])
def test_only_a_placed_layer_is_marked(mode: str) -> None:
    session = make_controls().session
    session.layout.mode = mode
    first, second = session.layer_z_order
    session.layers[second].placed = True

    assert _marked(session) == [second]
    assert TOGGLE_PLACED in [
        item.toggle.id for item in page_toggles(session, layer_node_id(second))
    ]
    assert TOGGLE_PLACED not in [
        item.toggle.id for item in page_toggles(session, layer_node_id(first))
    ]


def test_curation_marks_no_layer() -> None:
    session = make_controls().session
    slot = session.layer_z_order[0]
    session.layers[slot].placed = True
    session.settings.editor_mode = "preset_curation"

    assert _marked(session) == []


def test_the_navigator_icon_opens_the_placement_page() -> None:
    controls = make_controls()
    slot = controls.session.layer_z_order[0]
    controls.session.layers[slot].placed = True
    activate_header_toggle(
        controls, TOGGLE_PLACED, RowDescriptor(RowKind.TRACK_HEADER, slot=slot)
    )
    assert controls.shell_focus.selected_id == layer_page_node_id(
        slot, LAYER_PAGE_PLACEMENT
    )


def test_the_title_drops_the_placed_icon_when_it_would_run_into_the_tabs() -> None:
    buttons = tuple(
        TitleButton(toggle_id, "x", True, lambda: "")
        for toggle_id in (TOGGLE_WARN, TOGGLE_PLACED, TOGGLE_ENABLED, TOGGLE_LOCK)
    )

    def ids(tabs_w: float) -> list[str]:
        kept = title_buttons_beside_tabs(buttons, tabs_w, 200.0, 20.0, 2.0)
        return [button.id for button in kept]

    # Four icons, with half an icon between the information and the controls.
    assert ids(104.0) == [TOGGLE_WARN, TOGGLE_PLACED, TOGGLE_ENABLED, TOGGLE_LOCK]
    assert ids(105.0) == [TOGGLE_WARN, TOGGLE_ENABLED, TOGGLE_LOCK]


def test_tooltip_says_a_placed_layer_is_not_in_the_split() -> None:
    assert "not part of it" in placed_mark_tooltip(split=True)
    assert "split" not in placed_mark_tooltip(split=False)


def test_a_press_on_the_mixer_icon_opens_the_placement_page() -> None:
    opened: list[str] = []
    controls = SimpleNamespace(
        navigator=SimpleNamespace(select=opened.append, activate=lambda: None),
    )
    shell = SimpleNamespace(controls=controls, input_blocked=lambda: False)
    values = SimpleNamespace(control_hovered=False, press_swallowed=False)
    band = (40.0, 60.0)
    x = 50.0

    def draw() -> None:
        MixerCards(shell, values, None)._draw_placed_mark(
            "layer_1", x, band, split=True, dimmed=False
        )

    context = imgui.create_context()
    try:
        io = imgui.get_io()
        io.set_ini_filename(os.devnull)
        io.display_size = imgui.ImVec2(640.0, 200.0)
        io.backend_flags = int(io.backend_flags) | int(
            imgui.BackendFlags_.renderer_has_textures
        )

        def frame() -> None:
            imgui.new_frame()
            imgui.set_next_window_pos(imgui.ImVec2(0.0, 0.0))
            imgui.set_next_window_size(imgui.ImVec2(600.0, 180.0))
            imgui.begin("panel")
            draw()
            imgui.end()
            imgui.render()

        frame()
        io.add_mouse_pos_event(x + 10.0, 50.0)
        frame()
        frame()
        io.add_mouse_button_event(0, True)
        frame()
        assert opened == []
        io.add_mouse_button_event(0, False)
        frame()
        assert opened == [layer_page_node_id("layer_1", LAYER_PAGE_PLACEMENT)]
        assert values.press_swallowed
    finally:
        imgui.destroy_context(context)
