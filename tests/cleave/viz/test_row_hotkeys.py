"""Shell hotkeys follow the navigator or inspector row."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pygame

from cleave.viz.focus_nav import MainFocus
from cleave.viz.input_dispatch import dispatch_keydown
from cleave.viz.inspector import InspectorRow, build_inspector_rows
from cleave.viz.inspector_controls import run_inspector_command
from cleave.viz.menu_bar import MenuBarState
from cleave.viz.navigator import layer_node_id, layer_page_node_id
import cleave.viz.row_hotkeys as row_hotkeys
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_spec import apply_field_horizontal, apply_field_nav_button
from cleave.viz.shell_focus import ShellRegion
from tests.support.confirm import confirm
from tests.support.overlay_cards import CARD_1, CARD_2, add_cards, lock_text
from tests.support.viz import (
    keydown,
    layer_page_id_for_row,
    make_controls,
    make_controls_with_manager,
)
from tests.support.preset_list import entries


_LAYER_DELETE = "Delete layer"


def _runtime(controls):
    return SimpleNamespace(
        controls=controls,
        seed=SimpleNamespace(session=controls.session),
        modal_host=controls.modal_host,
        menu_bar=MenuBarState(),
        timeline_controls=None,
        overlay_profiler=MagicMock(),
        playback=controls.playback,
    )


def _select_layer(controls, slot: str, *, region: ShellRegion) -> None:
    focus = controls.shell_focus
    focus.region = region
    focus.selected_id = layer_node_id(slot)
    focus.inspector_command_id = None


def test_node_header_descriptor_maps_render_and_layer_ids() -> None:
    assert not hasattr(row_hotkeys, "layer_header_for_node")
    assert row_hotkeys.node_header_descriptor(layer_node_id("layer_2")) == RowDescriptor(
        RowKind.TRACK_HEADER, slot="layer_2"
    )
    header = row_hotkeys.node_header_descriptor
    assert header("overlay") == RowDescriptor(
        RowKind.OVERLAYS_HEADER
    )
    assert header("post_fx") == RowDescriptor(
        RowKind.POST_FX_HEADER
    )
    assert header("layout") == RowDescriptor(
        RowKind.LAYOUT_HEADER
    )
    assert header("timeline") == RowDescriptor(RowKind.TIMELINE_HEADER)
    assert header(f"overlay.{CARD_1}") == (
        RowDescriptor(RowKind.TEXT_LAYER_HEADER, text_layer=CARD_1)
    )
    assert header(f"overlay.{CARD_2}") == (
        RowDescriptor(RowKind.TEXT_LAYER_HEADER, text_layer=CARD_2)
    )
    assert header("overlay.other") is None
    assert header("render") is None
    assert header("settings") is None
    assert header("timeline.song_markers") == RowDescriptor(
        RowKind.SONG_MARKERS_HEADER
    )
    assert header("post_fx.fade") == RowDescriptor(RowKind.POST_FX_FADE_HEADER)
    assert header(layer_page_node_id("layer_1", "effects")) == RowDescriptor(
        RowKind.TRACK_EFFECTS_HEADER, slot="layer_1"
    )


def test_node_control_descriptor_resolves_to_the_owner() -> None:
    assert row_hotkeys.node_control_descriptor("post_fx.fade") == RowDescriptor(
        RowKind.POST_FX_FADE_HEADER
    )
    assert row_hotkeys.node_control_descriptor("timeline.grid") == RowDescriptor(
        RowKind.TIMELINE_HEADER
    )
    assert row_hotkeys.node_control_descriptor(f"overlay.{CARD_2}") == RowDescriptor(
        RowKind.TEXT_LAYER_HEADER, text_layer=CARD_2
    )
    assert row_hotkeys.node_control_descriptor(
        layer_page_node_id("layer_1", "effects")
    ) == RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1")
    assert row_hotkeys.node_control_descriptor("settings.ui") is None
    assert row_hotkeys.node_control_descriptor("project.settings") is None


def test_hotkeys_on_a_child_page_reach_the_owner() -> None:
    controls, _manager = make_controls_with_manager(("layer_1",))
    controls.navigator.select(layer_page_node_id("layer_1", "effects"))
    assert controls.navigator.handle_hotkey(keydown(pygame.K_l)) is True
    assert controls.session.layers["layer_1"].locked is True

    controls.navigator.select("post_fx.fade")
    assert controls.navigator.handle_hotkey(keydown(pygame.K_e)) is True
    assert controls.session.post_fx.fade.enabled is False
    assert controls.navigator.handle_hotkey(keydown(pygame.K_l)) is True
    assert controls.session.post_fx.locked is True
    assert controls.navigator.handle_hotkey(keydown(pygame.K_e)) is True
    assert controls.session.post_fx.fade.enabled is False


def test_navigator_layer_lock_and_delete_follow_selected_node() -> None:
    controls, manager = make_controls_with_manager(("layer_1", "layer_2"))

    def remove_layer(slot: str) -> None:
        controls.session.layer_z_order.remove(slot)
        del controls.session.layers[slot]

    manager.remove_layer.side_effect = remove_layer
    controls.focus_cursor = MainFocus(RowDescriptor(RowKind.OVERLAYS_HEADER))
    _select_layer(controls, "layer_2", region=ShellRegion.NAVIGATOR)
    runtime = _runtime(controls)

    assert dispatch_keydown(keydown(pygame.K_l), runtime) is True
    assert controls.session.layers["layer_2"].locked is True
    assert controls.session.layers["layer_1"].locked is False

    # Locked, it stays, and says what to unlock.
    assert dispatch_keydown(keydown(pygame.K_DELETE), runtime) is True
    assert controls.modal_host.view_state() is None
    said = controls.notification_active().message
    assert said == "Unlock layer 2 to delete it"
    assert dispatch_keydown(keydown(pygame.K_l), runtime) is True

    assert dispatch_keydown(keydown(pygame.K_DELETE), runtime) is True
    modal = controls.modal_host.view_state()
    assert modal is not None
    assert modal.message.startswith(_LAYER_DELETE)
    assert dispatch_keydown(keydown(pygame.K_LEFT), runtime) is True
    assert dispatch_keydown(keydown(pygame.K_RETURN), runtime) is True
    manager.remove_layer.assert_called_once_with("layer_2")
    assert "layer_2" not in controls.session.layer_z_order


def test_inspector_preset_item_delete_and_move_stay_on_the_item() -> None:
    controls, manager = make_controls_with_manager(("layer_1",))
    layer = controls.session.layers["layer_1"]
    layer.preset_switching = "on"
    layer.preset_switching_trigger = "timer"
    layer.preset_list = entries("/tmp/presets/a.milk", "/tmp/presets/b.milk")
    item = RowDescriptor(
        RowKind.TRACK_PRESET_LIST_ITEM, slot="layer_1", preset_index=0
    )
    _select_layer(controls, "layer_1", region=ShellRegion.INSPECTOR)
    controls.shell_focus.inspector_cursor = item
    view = controls.build_view_state(paused=False)
    rows = build_inspector_rows(
        view, layer_page_node_id("layer_1", "preset_list")
    )
    assert any(row.descriptor == item for row in rows)
    controls.shell_focus.selected_id = layer_page_node_id(
        "layer_1", "preset_list"
    )
    runtime = _runtime(controls)

    assert dispatch_keydown(keydown(pygame.K_DELETE), runtime) is True
    assert controls.modal_host.view_state().message == "Remove preset from list?"
    assert len(layer.preset_list) == 2
    confirm(controls.modal_host)
    assert layer.preset_list == entries("/tmp/presets/b.milk")
    manager.remove_layer.assert_not_called()
    assert "layer_1" in controls.session.layers

    assert dispatch_keydown(keydown(pygame.K_m), runtime) is True
    assert controls.preset_list.move_mode_preset == ("layer_1", 0)
    assert controls.layer_lifecycle.move_mode_slot is None


def test_inspector_value_row_l_locks_the_page_layer() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    opacity = RowDescriptor(RowKind.MIXER_CHANNEL, slot="layer_1")
    controls.focus_cursor = MainFocus(RowDescriptor(RowKind.OVERLAYS_HEADER))
    _select_layer(controls, "layer_1", region=ShellRegion.INSPECTOR)
    controls.shell_focus.inspector_cursor = opacity
    runtime = _runtime(controls)

    assert dispatch_keydown(keydown(pygame.K_l), runtime) is True
    assert controls.session.layers["layer_1"].locked is True
    assert controls.session.layers["layer_2"].locked is False


def test_move_mode_up_reorders_layers_before_navigator_cursor() -> None:
    controls = make_controls(("layer_1", "layer_2", "layer_3"))
    _select_layer(controls, "layer_2", region=ShellRegion.NAVIGATOR)
    runtime = _runtime(controls)
    selected = layer_node_id("layer_2")

    assert dispatch_keydown(keydown(pygame.K_m), runtime) is True
    assert controls.layer_lifecycle.move_mode_slot == "layer_2"
    assert dispatch_keydown(keydown(pygame.K_UP), runtime) is True
    assert controls.shell_focus.selected_id == selected
    assert controls.session.layer_z_order == ["layer_2", "layer_1", "layer_3"]

    assert dispatch_keydown(keydown(pygame.K_ESCAPE), runtime) is True
    assert controls.layer_lifecycle.move_mode_slot is None
    assert controls.session.layer_z_order == ["layer_1", "layer_2", "layer_3"]
    assert controls.shell_focus.selected_id == selected

    assert dispatch_keydown(keydown(pygame.K_m), runtime) is True
    assert dispatch_keydown(keydown(pygame.K_UP), runtime) is True
    assert dispatch_keydown(keydown(pygame.K_m), runtime) is True
    assert controls.layer_lifecycle.move_mode_slot is None
    assert controls.session.layer_z_order == ["layer_2", "layer_1", "layer_3"]
    assert controls.shell_focus.selected_id == selected


def test_navigator_l_locks_the_selected_text() -> None:
    controls = make_controls(("layer_1",))
    add_cards(controls.session)
    controls.shell_focus.region = ShellRegion.NAVIGATOR
    controls.navigator.select(f"overlay.{CARD_1}")
    runtime = _runtime(controls)

    assert dispatch_keydown(keydown(pygame.K_l), runtime) is True
    layers = controls.session.overlays.text_layers
    assert [layer.locked for layer in layers] == [True, False]
    assert controls.session.layers["layer_1"].locked is False


def _focus_inspector(controls, slot: str, desc: RowDescriptor) -> None:
    _select_layer(controls, slot, region=ShellRegion.INSPECTOR)
    controls.shell_focus.selected_id = layer_page_id_for_row(slot, desc.kind)
    controls.shell_focus.inspector_cursor = desc


def test_section_lock_inspector_refuses_edits_and_delete() -> None:
    controls, _manager = make_controls_with_manager(("layer_1", "layer_2"))
    layer = controls.session.layers["layer_1"]
    layer.locked = True
    layer.preset_switching_trigger = "timer"
    layer.preset_list = entries("/tmp/presets/a.milk", "/tmp/presets/b.milk")
    runtime = _runtime(controls)
    opacity = RowDescriptor(RowKind.MIXER_CHANNEL, slot="layer_1")
    _focus_inspector(controls, "layer_1", opacity)

    before = layer.opacity_pct
    assert dispatch_keydown(keydown(pygame.K_RIGHT), runtime) is True
    assert dispatch_keydown(keydown(pygame.K_LEFT), runtime) is True
    assert layer.opacity_pct == before

    controls.shell_focus.selected_id = layer_page_node_id("layer_1", "preset_list")
    run_inspector_command(controls, "layers.populate_presets")
    assert controls.modal_host.view_state() is None
    preset_row = RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1")
    assert apply_field_nav_button(controls, preset_row, 0) is False
    assert layer.preset_list == entries("/tmp/presets/a.milk", "/tmp/presets/b.milk")

    item = RowDescriptor(
        RowKind.TRACK_PRESET_LIST_ITEM, slot="layer_1", preset_index=0
    )
    _focus_inspector(controls, "layer_1", item)
    controls.preset_list.prompt_remove = MagicMock()
    assert dispatch_keydown(keydown(pygame.K_m), runtime) is True
    assert controls.preset_list.move_mode_preset is None
    assert dispatch_keydown(keydown(pygame.K_DELETE), runtime) is True
    controls.preset_list.prompt_remove.assert_not_called()
    assert controls.modal_host.view_state() is None

    assert dispatch_keydown(keydown(pygame.K_l), runtime) is True
    assert layer.locked is False
    assert dispatch_keydown(keydown(pygame.K_l), runtime) is True
    assert layer.locked is True

    _focus_inspector(
        controls, "layer_1", RowDescriptor(RowKind.TRACK_STEM, slot="layer_1")
    )
    found_delete = False
    for _ in range(32):
        controls.inspector.move(1)
        if controls.shell_focus.inspector_command_id == "layers.delete":
            found_delete = True
            break
    assert found_delete

    # Enter clears a timed toast (the lock refusals) before it acts.
    controls.dismiss_notification()

    assert dispatch_keydown(keydown(pygame.K_RETURN), runtime) is True
    assert controls.modal_host.view_state() is None
    assert controls.notification_active().message == "Unlock layer 1 to delete it"
    controls.dismiss_notification()
    layer.locked = False

    assert dispatch_keydown(keydown(pygame.K_RETURN), runtime) is True
    modal = controls.modal_host.view_state()
    assert modal is not None
    assert modal.message.startswith(_LAYER_DELETE)


def test_curation_shell_allowlist() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    controls.session.settings.editor_mode = "preset_curation"
    layer = controls.session.layers["layer_1"]
    current = layer.playlist.current
    assert current is not None
    current.parent.mkdir(parents=True, exist_ok=True)
    current.write_text("milk", encoding="utf-8")
    layer.preset_switching = "on"
    controls.layer_lifecycle.prompt_delete = MagicMock()
    controls.layer_lifecycle.add = MagicMock()
    mock_curation = MagicMock()
    controls._preset_curation = mock_curation
    runtime = _runtime(controls)
    preset = RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1")
    _focus_inspector(controls, "layer_1", preset)

    for key in (pygame.K_f, pygame.K_b, pygame.K_r):
        dispatch_keydown(keydown(key), runtime)
    mock_curation.toggle_favourite.assert_called_once_with(current)
    mock_curation.toggle_blacklist.assert_called_once_with("layer_1", current)
    assert not hasattr(type(controls.preset_curation), "prompt_restore")

    stem = RowDescriptor(RowKind.TRACK_STEM, slot="layer_1")
    _focus_inspector(controls, "layer_1", stem)
    before_stem = layer.stem
    assert dispatch_keydown(keydown(pygame.K_RIGHT), runtime) is True
    assert layer.stem != before_stem

    was_paused = controls.playback.paused
    assert dispatch_keydown(keydown(pygame.K_SPACE), runtime) is True
    assert controls.playback.paused is not was_paused

    assert layer.locked is False
    assert layer.enabled is True
    assert controls.session.solo_slot is None
    for key in (pygame.K_l, pygame.K_m, pygame.K_s, pygame.K_e, pygame.K_p):
        assert dispatch_keydown(keydown(key), runtime) is True
    assert layer.locked is False
    assert controls.layer_lifecycle.move_mode_slot is None
    assert controls.session.solo_slot is None
    assert layer.enabled is True
    assert controls.modal_host.view_state() is None

    assert dispatch_keydown(keydown(pygame.K_DELETE), runtime) is True
    controls.layer_lifecycle.prompt_delete.assert_not_called()

    _select_layer(controls, "layer_1", region=ShellRegion.NAVIGATOR)
    assert dispatch_keydown(keydown(pygame.K_DELETE), runtime) is True
    controls.layer_lifecycle.prompt_delete.assert_not_called()

    delete = RowDescriptor(RowKind.LAYER_MANAGEMENT_DELETE, slot="layer_1")
    _focus_inspector(controls, "layer_1", delete)
    controls.inspector._navigable_rows = lambda: (
        InspectorRow(descriptor=delete, is_heading=False, depth=0, navigable=True),
    )
    assert dispatch_keydown(keydown(pygame.K_RETURN), runtime) is True
    controls.layer_lifecycle.prompt_delete.assert_not_called()
    controls.layer_lifecycle.add.assert_not_called()

    assert dispatch_keydown(keydown(pygame.K_ESCAPE), runtime) is True
    assert controls.shell_focus.region is ShellRegion.NAVIGATOR

    _select_layer(controls, "layer_1", region=ShellRegion.NAVIGATOR)
    assert dispatch_keydown(keydown(pygame.K_ESCAPE), runtime) is True
    assert controls.shell_focus.region is ShellRegion.NAVIGATOR

    order = list(controls.session.layer_z_order)
    controls.layer_lifecycle.enter_move_mode("layer_2")
    _select_layer(controls, "layer_2", region=ShellRegion.NAVIGATOR)
    assert dispatch_keydown(keydown(pygame.K_UP), runtime) is True
    assert controls.session.layer_z_order == order


def test_section_switch_rows_step_their_flags_and_respect_the_lock() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    enabled = RowDescriptor(RowKind.LAYOUT_MODE)
    locked = RowDescriptor(RowKind.LAYOUT_LOCKED)
    session.layout.mode = "split"

    assert apply_field_horizontal(controls, enabled, False, False) is True
    assert session.layout.mode == "stack"
    assert apply_field_horizontal(controls, locked, True, False) is True
    assert session.layout.locked is True
    assert apply_field_horizontal(controls, enabled, True, False) is False
    assert session.layout.mode == "stack"
    assert apply_field_horizontal(controls, locked, False, False) is True
    assert session.layout.locked is False


def test_overlay_preview_row_ignores_a_texts_lock() -> None:
    controls = make_controls(("layer_1",))
    add_cards(controls.session)
    lock_text(controls.session)
    preview = RowDescriptor(RowKind.OVERLAYS_PREVIEW)
    assert apply_field_horizontal(controls, preview, True, False) is True
    assert controls.session.overlay_preview is True


def test_card_enabled_row_steps_one_card_and_respects_the_lock() -> None:
    controls = make_controls(("layer_1",))
    add_cards(controls.session)
    overlays = controls.session.overlays
    row = RowDescriptor(RowKind.TEXT_LAYER_ENABLED, text_layer=CARD_1)

    assert apply_field_horizontal(controls, row, False, False) is True
    assert overlays.text_layers[0].enabled is False
    assert overlays.text_layers[1].enabled is True

    lock_text(controls.session, ids=("card_1",))
    assert apply_field_horizontal(controls, row, True, False) is False
    assert overlays.text_layers[0].enabled is False


def test_layer_switch_rows_step_their_flags_and_respect_the_lock() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    layer = session.layers["layer_1"]
    enabled = RowDescriptor(RowKind.TRACK_ENABLED, slot="layer_1")
    solo = RowDescriptor(RowKind.TRACK_SOLO, slot="layer_1")
    locked = RowDescriptor(RowKind.TRACK_LOCKED, slot="layer_1")

    apply_field_horizontal(controls, enabled, False, False)
    assert layer.enabled is False
    apply_field_horizontal(controls, locked, True, False)
    assert layer.locked is True
    assert apply_field_horizontal(controls, enabled, True, False) is False
    assert layer.enabled is False
    assert apply_field_horizontal(controls, solo, True, False) is True
    assert session.solo_slot == "layer_1"
    apply_field_horizontal(controls, solo, False, False)
    assert session.solo_slot is None
    apply_field_horizontal(controls, locked, False, False)
    assert layer.locked is False



def test_hold_toggle_resumes_the_layer_switching() -> None:
    from cleave.viz.navigator import TOGGLE_HOLD

    controls = SimpleNamespace(preset_list=MagicMock())
    row_hotkeys.activate_header_toggle(
        controls, TOGGLE_HOLD, RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1")
    )
    controls.preset_list.resume.assert_called_once_with("layer_1")
