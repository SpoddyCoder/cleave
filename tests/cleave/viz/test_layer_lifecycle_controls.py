"""Tests for layer add/delete and z-order move-mode controller."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from unittest.mock import MagicMock

from cleave.layer_order import POST_FX_LINE
from cleave.preset_playlist import PresetPlaylist
from cleave.viz.layer_lifecycle_controls import LayerLifecycleController
from cleave.viz.modal import ModalHost
from cleave.viz.session import (
    LayerRuntime,
    TuningSession,
    add_layer_to_session,
    remove_layer_from_session,
)
from tests.support.viz import (
    keydown,
    make_controls_with_manager,
    noop_layer_bindings,
)

import pygame
import pytest


def _make_controller(
    slots: tuple[str, ...] = ("layer_1", "layer_2"),
    *,
    can_add: bool = True,
    can_remove: bool = True,
    on_rebuild_view=None,
    on_notification=None,
    on_focus_after_add=None,
    on_focus_after_delete=None,
) -> tuple[LayerLifecycleController, TuningSession, ModalHost, MagicMock]:
    session = TuningSession(
        layer_order=list(slots),
        layers={
            slot: LayerRuntime(
                playlist=PresetPlaylist(
                    current_dir=Path(f"/tmp/presets/{slot}"),
                    paths=(Path(f"/tmp/presets/{slot}/preset-0.milk"),),
                    index=0,
                ),
                browse_floor=Path(f"/tmp/presets/{slot}"),
                stem="drums",
                opacity_pct=50,
            )
            for slot in slots
        },
    )
    modal = ModalHost()
    manager = MagicMock()
    manager.can_add.return_value = can_add
    manager.can_remove.return_value = can_remove
    controller = LayerLifecycleController(
        session,
        manager,
        modal,
        noop_layer_bindings(),
        on_rebuild_view=on_rebuild_view,
        on_notification=on_notification,
        on_focus_after_add=on_focus_after_add,
        on_focus_after_delete=on_focus_after_delete,
    )
    return controller, session, modal, manager


def test_the_dialog_asks_for_a_name_and_a_stem() -> None:
    controller, session, modal, manager = _make_controller()
    controller.prompt_add()
    view = modal.view_state()
    assert view is not None
    assert view.cta == "Add visualizer"
    assert [field.draft for field in view.text_fields] == ["Mix", "full-mix"]
    choice = view.text_fields[1].choice
    assert choice is not None
    assert len(choice.options) == len(session.stem_sources)
    manager.add_layer.assert_not_called()

    modal.set_form_value(1, choice.options.index("drums"))
    assert modal.view_state().text_fields[0].draft == "Drums"
    modal.activate_text_button(0)
    # The stem's own name is kept as none, so it goes on following the stem.
    manager.add_layer.assert_called_once_with("drums", "")


def test_a_typed_name_outlasts_the_stem() -> None:
    controller, session, modal, manager = _make_controller()
    controller.prompt_add()
    modal.handle_text_input("Kick")
    modal.set_form_value(1, session.stem_sources.index("drums"))
    assert modal.view_state().text_fields[0].draft == "Kick"
    modal.activate_text_button(0)
    manager.add_layer.assert_called_once_with("drums", "Kick")


def test_cancelling_adds_nothing() -> None:
    controller, _session, modal, manager = _make_controller()
    controller.prompt_add()
    modal.activate_text_button(1)
    assert not modal.active
    manager.add_layer.assert_not_called()


def test_a_full_project_opens_no_dialog() -> None:
    controller, _session, modal, _manager = _make_controller(can_add=False)
    controller.prompt_add()
    assert not modal.active


def test_add_rebuilds_and_focuses() -> None:
    rebuilt: list[str] = []
    focused: list[str] = []
    controller, _session, modal, manager = _make_controller(
        on_rebuild_view=lambda: rebuilt.append("rebuild"),
        on_focus_after_add=lambda: focused.append("focus"),
    )
    controller.add()
    assert modal.view_state() is None
    manager.add_layer.assert_called_once()
    assert rebuilt == ["rebuild"]
    assert focused == ["focus"]


def test_add_skipped_when_cannot_add() -> None:
    controller, _session, modal, manager = _make_controller(can_add=False)
    controller.add()
    assert modal.view_state() is None
    manager.add_layer.assert_not_called()


def test_prompt_delete_toasts_at_min() -> None:
    notes: list[str] = []
    controller, _session, modal, manager = _make_controller(
        ("layer_1",),
        can_remove=False,
        on_notification=notes.append,
    )
    controller.prompt_delete("layer_1")
    assert modal.view_state() is None
    manager.remove_layer.assert_not_called()
    assert notes == ["Must have at least 1 visualizer"]


def test_confirm_delete_rebuilds_and_focuses() -> None:
    focused: list[tuple[str, int | None]] = []
    rebuilt: list[str] = []
    controller, _session, modal, manager = _make_controller(
        on_rebuild_view=lambda: rebuilt.append("rebuild"),
        on_focus_after_delete=lambda slot, index: focused.append((slot, index)),
    )
    controller.prompt_delete("layer_2")
    modal.handle_keydown(keydown(pygame.K_LEFT))
    modal.handle_keydown(keydown(pygame.K_RETURN))
    manager.remove_layer.assert_called_once_with("layer_2")
    assert rebuilt == ["rebuild"]
    assert focused == [("layer_2", 1)]


def test_enter_move_mode_and_move() -> None:
    controller, session, _modal, manager = _make_controller(
        ("layer_1", "layer_2", "layer_3")
    )
    controller.enter_move_mode("layer_2")
    assert controller.move_mode_slot == "layer_2"
    controller.move_slot_to("layer_2", 0)
    assert list(session.layer_z_order) == ["layer_2", "layer_1", "layer_3"]
    assert controller.order_before_move() == [
        POST_FX_LINE,
        "layer_1",
        "layer_2",
        "layer_3",
    ]
    manager.apply_preview_resolutions.assert_called_once()


def test_move_slot_to_jumps_and_cancel_restores() -> None:
    controller, session, _modal, manager = _make_controller(
        ("layer_1", "layer_2", "layer_3")
    )
    controller.enter_move_mode("layer_3")
    controller.move_slot_to("layer_3", 0)
    assert list(session.layer_z_order) == ["layer_3", "layer_1", "layer_2"]
    manager.apply_preview_resolutions.assert_called_once()
    manager.apply_preview_resolutions.reset_mock()
    controller.move_slot_to("layer_3", 0)
    controller.move_slot_to("layer_3", 3)
    controller.move_slot_to("missing", 0)
    manager.apply_preview_resolutions.assert_not_called()
    controller.cancel_move_mode()
    assert list(session.layer_z_order) == ["layer_1", "layer_2", "layer_3"]


def test_cancel_move_mode_restores_z_order() -> None:
    controller, session, _modal, manager = _make_controller(
        ("layer_1", "layer_2", "layer_3")
    )
    controller.enter_move_mode("layer_2")
    controller.move_slot_to("layer_2", 0)
    manager.apply_preview_resolutions.reset_mock()
    controller.cancel_move_mode()
    assert list(session.layer_z_order) == ["layer_1", "layer_2", "layer_3"]
    assert controller.move_mode_slot is None
    assert controller.order_before_move() is None
    manager.apply_preview_resolutions.assert_called_once()


def test_confirm_move_mode_keeps_z_order() -> None:
    controller, session, _modal, _manager = _make_controller(
        ("layer_1", "layer_2", "layer_3")
    )
    controller.enter_move_mode("layer_2")
    controller.move_slot_to("layer_2", 0)
    controller.confirm_move_mode()
    assert list(session.layer_z_order) == ["layer_2", "layer_1", "layer_3"]
    assert controller.move_mode_slot is None
    assert controller.order_before_move() is None


def test_apply_preview_resolutions_noops_without_manager() -> None:
    session = TuningSession(
        layer_order=["layer_1"],
        layers={
            "layer_1": LayerRuntime(
                playlist=PresetPlaylist(
                    current_dir=Path("/tmp/presets/layer_1"),
                    paths=(Path("/tmp/presets/layer_1/preset-0.milk"),),
                    index=0,
                ),
                browse_floor=Path("/tmp/presets/layer_1"),
                stem="drums",
            )
        },
    )
    controller = LayerLifecycleController(
        session, None, ModalHost(), None
    )
    controller.apply_preview_resolutions()
    assert controller.can_add() is False
    assert controller.can_remove() is False


def test_a_visualizer_reorder_is_one_undo_step() -> None:
    controls, manager = make_controls_with_manager(("layer_1", "layer_2", "layer_3"))
    session, rows = controls.session, controls.layer_rows
    order = list(session.layer_order)
    rows.enter_move_mode("layer_3")
    rows.move_to("layer_3", 1)
    rows.move_to("layer_3", 0)
    # Not an edit until it is confirmed.
    assert not controls.edit_history.can_undo
    rows.confirm_move_mode()
    manager.apply_preview_resolutions.reset_mock()
    controls.undo()
    assert session.layer_order == order
    # The canvases follow the order, so they are sized again.
    manager.apply_preview_resolutions.assert_called_once()
    controls.redo()
    assert session.layer_z_order == ("layer_3", "layer_1", "layer_2")

    rows.enter_move_mode("layer_1")
    rows.move_to("layer_1", 0)
    rows.cancel_move_mode()
    rows.step("layer_2", -1)
    assert session.layer_z_order == ("layer_3", "layer_2", "layer_1")
    controls.undo()
    controls.undo()
    assert session.layer_order == order


def test_a_locked_visualizer_holds_the_undo_of_its_move() -> None:
    controls, _manager = make_controls_with_manager(("layer_1", "layer_2", "layer_3"))
    controls.layer_rows.move_to("layer_3", 0)
    moved = list(controls.session.layer_order)
    controls.session.layers["layer_3"].locked = True
    controls.undo()
    assert controls.session.layer_order == moved
    controls.session.layers["layer_3"].locked = False
    controls.session.layers["layer_1"].locked = True
    controls.undo()
    assert controls.session.layer_z_order == ("layer_1", "layer_2", "layer_3")


@pytest.mark.parametrize("added", [True, False])
def test_a_visualizer_added_or_deleted_since_refuses_the_undo(added: bool) -> None:
    controls, _manager = make_controls_with_manager(("layer_1", "layer_2", "layer_3"))
    session = controls.session
    controls.layer_rows.move_to("layer_3", 0)
    assert controls.edit_history.can_undo
    if added:
        add_layer_to_session(session, "layer_4", replace(session.layers["layer_1"]))
    else:
        remove_layer_from_session(session, "layer_2")
    assert not controls.edit_history.can_undo
