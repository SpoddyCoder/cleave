"""The icon after a placed layer's name, in the navigator and on its Mixer card."""

from __future__ import annotations

import os
from types import SimpleNamespace

import pytest
from imgui_bundle import imgui

from cleave.viz.navigator import (
    LAYER_PAGE_PLACEMENT,
    NavNode,
    build_navigator,
    layer_node_id,
    layer_page_node_id,
    placed_mark_tooltip,
)
from cleave.viz.shell_inspector_mixer import MixerCards
from cleave.viz.shell_navigator import NavigatorPanel
from cleave.viz.session import TuningSession
from tests.support.viz import make_controls


def _layer_nodes(session: TuningSession) -> dict[str, NavNode]:
    return {
        node.slot: node
        for node in build_navigator(session, {"layers"})
        if node.slot is not None
    }


@pytest.mark.parametrize("mode", ["stack", "split"])
def test_only_a_placed_layer_is_marked(mode: str) -> None:
    session = make_controls().session
    session.layout.mode = mode
    first, second = session.layer_z_order
    session.layers[second].placed = True

    nodes = _layer_nodes(session)

    assert not nodes[first].placed
    assert nodes[second].placed


def test_curation_marks_no_layer() -> None:
    session = make_controls().session
    slot = session.layer_z_order[0]
    session.layers[slot].placed = True
    session.settings.editor_mode = "preset_curation"

    assert not any(node.placed for node in build_navigator(session, {"layers"}))


def test_tooltip_says_a_placed_layer_is_not_in_the_split() -> None:
    assert "not part of it" in placed_mark_tooltip(split=True)
    assert "split" not in placed_mark_tooltip(split=False)


@pytest.mark.parametrize("host", ["navigator", "mixer"])
def test_a_press_opens_the_placement_page(host: str) -> None:
    opened: list[str] = []
    controls = SimpleNamespace(
        navigator=SimpleNamespace(select=opened.append, activate=lambda: None),
        session=SimpleNamespace(layout=SimpleNamespace(split=True)),
    )
    shell = SimpleNamespace(controls=controls, input_blocked=lambda: False)
    values = SimpleNamespace(control_hovered=False, press_swallowed=False)
    band = (40.0, 60.0)
    x = 50.0

    def draw() -> None:
        if host == "navigator":
            node = NavNode(layer_node_id("layer_1"), "1  DRUMS", 1, None, slot="layer_1")
            NavigatorPanel(shell, None)._draw_placed_mark(node, x, band)
        else:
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
        assert values.press_swallowed is (host == "mixer")
    finally:
        imgui.destroy_context(context)
