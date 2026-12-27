"""Where layers are drawn, and the Placement page's rows, buttons, and undo."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from cleave.placement import FULL_FRAME, Placement
from cleave.viz.commands import command_by_id, command_context
from cleave.viz.inspector import build_inspector_rows
from cleave.viz.layer_placement import apply_layer_placements, placement_at
from cleave.viz.layer_pipeline import LayerFramePipeline, paused_preset_pending
from cleave.viz.navigator import LAYER_PAGE_PLACEMENT, layer_page_node_id
from cleave.viz.numeric_entry import begin_numeric_entry
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_spec import format_row_value, row_spec, section_lock_blocks_mutation
from cleave.viz.session import LayerAudition
from tests.support.viz import make_controls

BOX = Placement(0.2, 0.2, 0.25, 0.25)
SLOT = "layer_1"
PAGE = layer_page_node_id(SLOT, LAYER_PAGE_PLACEMENT)


def _controls(*, placed: bool = True):
    controls = make_controls((SLOT, "layer_2"))
    controls.session.layout.mode = "stack"
    layer = controls.session.layers[SLOT]
    layer.placed, layer.placement = placed, BOX
    controls.shell_focus.selected_id = PAGE
    return controls


def _page(controls):
    return build_inspector_rows(controls.build_view_state(paused=False), PAGE)


def _kinds(controls) -> list[RowKind]:
    return [row.descriptor.kind for row in _page(controls) if row.descriptor is not None]


def test_only_a_placed_layer_has_a_box() -> None:
    session = _controls().session
    assert placement_at(session, SLOT, 0.0) == BOX
    assert placement_at(session, "layer_2", 0.0) is None
    session.layers[SLOT].placed = False
    assert placement_at(session, SLOT, 0.0) is None
    assert session.layers[SLOT].placement == BOX


def test_presets_are_judged_full_frame() -> None:
    session = _controls().session
    session.audition = LayerAudition(SLOT)
    assert placement_at(session, SLOT, 0.0) is None
    session.audition = None
    session.settings.editor_mode = "preset_curation"
    assert placement_at(session, SLOT, 0.0) is None


def test_a_placed_layer_leaves_the_split_and_keeps_its_box() -> None:
    session = _controls().session
    assert not session.layer_in_split(SLOT)
    session.layout.mode = "split"
    assert placement_at(session, SLOT, 0.0) == BOX
    assert not session.layer_in_split(SLOT)
    assert session.layer_in_split("layer_2")


def test_framebuffers_get_their_box_each_frame() -> None:
    session = _controls().session
    session.layers[SLOT].edge_softness_pct = 25
    layers = {slot: MagicMock() for slot in session.layer_z_order}
    apply_layer_placements(session, layers, 0.0)
    assert layers[SLOT].fbo.placement == BOX
    assert layers[SLOT].fbo.edge_softness == 0.25
    assert layers["layer_2"].fbo.placement is None


def test_a_resize_that_changes_shape_redraws_a_paused_layer() -> None:
    session = _controls(placed=False).session
    cfg = MagicMock()
    cfg.editor.preview_quality = "output"
    compositor = MagicMock(content_width=1920, content_height=1080)
    layers = {}
    for slot in session.layer_z_order:
        layers[slot] = MagicMock(reshaped=False)
        layers[slot].fbo.width, layers[slot].fbo.height = 1920, 1080
        layers[slot].pm.preset_changed = False

    def resize() -> bool:
        return LayerFramePipeline.apply_preview_resolutions(
            cfg, session, layers, compositor
        )

    assert resize() is False
    session.layers[SLOT].placed = True
    assert resize() is True
    assert not paused_preset_pending(list(layers.values()))
    session.layers[SLOT].placement = Placement(0.5, 0.5, 1.0, 0.25)
    assert resize() is True
    assert layers[SLOT].reshaped and not layers["layer_2"].reshaped
    assert paused_preset_pending(list(layers.values()))


def test_the_box_rows_show_only_while_placed() -> None:
    controls = _controls(placed=False)
    assert _kinds(controls) == [RowKind.PAGE_GENERAL_HEADER, RowKind.TRACK_PLACED]
    controls.layer_mutations.set_placed(SLOT, True)
    assert _kinds(controls) == [
        RowKind.PAGE_GENERAL_HEADER,
        RowKind.TRACK_PLACED,
        RowKind.TRACK_PLACEMENT_BOX_HEADER,
        RowKind.TRACK_PLACEMENT_X,
        RowKind.TRACK_PLACEMENT_Y,
        RowKind.TRACK_PLACEMENT_WIDTH,
        RowKind.TRACK_PLACEMENT_HEIGHT,
        RowKind.TRACK_EDGE_SOFTNESS,
    ]
    assert [row.command_ids for row in _page(controls) if row.command_ids] == [
        ("layers.place_top_left", "layers.place_top_right"),
        ("layers.place_bottom_left", "layers.place_bottom_right"),
        ("layers.place_centre", "layers.place_full_frame"),
    ]


@pytest.mark.parametrize(
    ("kind", "field", "shown"),
    [
        (RowKind.TRACK_PLACEMENT_X, "x", "21%"),
        (RowKind.TRACK_PLACEMENT_Y, "y", "21%"),
        (RowKind.TRACK_PLACEMENT_WIDTH, "width", "26%"),
        (RowKind.TRACK_PLACEMENT_HEIGHT, "height", "26%"),
    ],
)
def test_box_rows_step_type_and_show_percent(
    kind: RowKind, field: str, shown: str
) -> None:
    controls = _controls()
    layer = controls.session.layers[SLOT]
    desc = RowDescriptor(kind, slot=SLOT)
    spec = row_spec(kind)
    spec.apply_horizontal(controls, desc, True, False)
    assert format_row_value(controls.build_view_state(paused=False), desc) == shown
    spec.apply_horizontal(controls, desc, True, True)
    assert getattr(layer.placement, field) == pytest.approx(int(shown[:-1]) / 100 + 0.1)
    spec.numeric.write(controls, desc, 37.5)
    assert getattr(layer.placement, field) == 0.375
    assert format_row_value(controls.build_view_state(paused=False), desc) == "37.5%"
    begin_numeric_entry(controls, desc, spec.numeric)
    assert controls.inline_edit.active


def test_a_run_of_moves_is_one_undo_step() -> None:
    controls = _controls()
    layer = controls.session.layers[SLOT]
    mutations = controls.layer_mutations
    for x in (0.3, 0.4, 0.5):
        mutations.set_placement_x(SLOT, x)
    mutations.set_placement_y(SLOT, 0.6)
    mutations.set_placement_width(SLOT, 0.5)
    assert layer.placement == Placement(0.5, 0.6, 0.5, 0.25)
    controls.undo()
    assert layer.placement == Placement(0.5, 0.6, 0.25, 0.25)
    controls.undo()
    assert layer.placement == BOX
    controls.redo()
    assert layer.placement == Placement(0.5, 0.6, 0.25, 0.25)


def test_placing_and_softness_undo() -> None:
    controls = _controls(placed=False)
    layer = controls.session.layers[SLOT]
    controls.layer_mutations.set_placed(SLOT, True)
    controls.layer_mutations.set_edge_softness(SLOT, 400)
    assert layer.edge_softness_pct == 100
    controls.undo()
    assert layer.edge_softness_pct == 0 and layer.placed
    controls.undo()
    assert not layer.placed


def test_spot_buttons_move_the_selected_layer_unless_locked() -> None:
    controls = _controls()
    layer = controls.session.layers[SLOT]
    corner = command_by_id("layers.place_bottom_right")
    corner.run(controls)
    assert layer.placement == Placement(0.825, 0.825, 0.25, 0.25)
    layer.locked = True
    command_by_id("layers.place_full_frame").run(controls)
    assert layer.placement == Placement(0.825, 0.825, 0.25, 0.25)
    assert corner.locked(command_context(controls))
    layer.locked = False
    command_by_id("layers.place_full_frame").run(controls)
    assert layer.placement == FULL_FRAME and layer.placed


def test_a_locked_layer_refuses_rows_and_undo() -> None:
    controls = _controls()
    layer = controls.session.layers[SLOT]
    controls.layer_mutations.set_placement_x(SLOT, 0.4)
    layer.locked = True
    desc = RowDescriptor(RowKind.TRACK_PLACEMENT_X, slot=SLOT)
    assert section_lock_blocks_mutation(controls.session, desc)
    controls.undo()
    assert layer.placement.x == 0.4
    assert "Unlock layer 1 to undo" in controls.notification_active().message
