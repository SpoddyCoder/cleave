"""Unit-style tests for live tuning controls (no Milkdrop window)."""

from __future__ import annotations

import copy
import io
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pygame
import pytest
from tests.support.viz import (
    choose_modal_option,
    keydown,
    make_controls,
    make_controls_with_manager,
    make_playlist,
    make_test_cfg,
    make_track_block,
    mutate_dirty,
    noop_layer_bindings,
    press_layer_row,
    save_now,
    stub_playback_state,
)


_MOVE_MODE_KEY = pygame.K_m

from cleave.choice import ChoiceKind
from cleave.preset_list_entry import PresetListEntry
from cleave.viz.clip_selection import ClipSelection
from cleave.config_schema.editor import (
    DEFAULT_NOTIFICATION_DISPLAY_SEC,
    DEFAULT_HELP_SIDE,
    DEFAULT_HELP_WIDTH,
    DEFAULT_INSPECTOR_WIDTH,
    DEFAULT_NAVIGATOR_SIDE,
    MIN_COLUMN_WIDTH,
    MIN_HELP_WIDTH,
    MIN_INSPECTOR_WIDTH,
    DEFAULT_UI_SCALE,
    default_help_width,
    default_inspector_width,
)
from cleave.config_schema.layers import (
    DEFAULT_LAYER_SLOTS,
    MAX_LAYER_COUNT,
)
from tests.support.config import TEST_LAYER_STEMS
from cleave.preset_playlist import (
    PresetPlaylist,
    DirectoryDisplay,
    playlist_at_dir,
    preset_browse_floor,
    preset_filename_display,
    preset_position_display,
    scan_preset_playlist,
)
from cleave.timeline import SlotCue, TimelineLane, canonicalize, copy_lane, lane_level_at
from cleave.project import load_manifest, write_manifest
from cleave.song_markers import SongMarker
from cleave.viz.focus_nav import MainFocus, TimelineFocus
from cleave.viz.input_dispatch import dispatch_keydown
from cleave.viz.menu_bar import MenuBarState
from cleave.viz.inspector import build_inspector_rows
from cleave.viz.shell_focus import ShellRegion
from cleave.viz.navigator import (
    LAYER_PAGE_EFFECTS,
    LAYER_PAGE_MILKDROP_PRESET,
    layer_node_id,
    layer_page_node_id,
)
from cleave.viz.key_repeat import mod_shift
from cleave.viz.playback import format_mmss
from cleave.user_config import load_user_config
from cleave.viz.clip_fades import clip_fade_groups
from cleave.viz.controls import (
    NOTIFICATION_STEMS_VISIBILITY_TEXT,
    NOTIFICATION_SWITCHES_VISIBILITY_TEXT,
    NOTIFICATION_TIMELINE_ENABLED_TEXT,
    timeline_enabled_notification,
    SEEK_SHORT,
    TuningControls,
)
from cleave.viz.visualiser_resolution import VISUALISER_RESOLUTION_SETTLE_SEC
from cleave.viz.modal import ButtonRole, ModalKind, ModalLabeledLine
from cleave.viz.session import (
    LayerRuntime,
    TimelineRuntime,
    TuningSession,
)
from cleave.viz.row_hotkeys import handle_row_hotkey
from cleave.viz.row_spec import (
    REPEAT_ROW_KINDS,
    ROW_SPECS,
    apply_field_action,
    apply_field_choice,
    apply_field_horizontal,
    format_row_value,
    row_dynamic_panel_label,
    row_label,
    row_spec,
)
from cleave.viz.commands import command_by_id, command_context
from cleave.viz.inspector_controls import run_inspector_command
from cleave.viz.timeline_preset_controls import SHIPPED_FAVOURITES_HINT
from cleave.viz.theme import palette, set_ui_scale_percent
from cleave.viz.material_icons import (
    FILE_GLYPH,
    FOLDER_GLYPH,
    LOCK_GLYPH,
    VISIBILITY_GLYPH,
    VISIBILITY_OFF_GLYPH,
    render_glyph,
    render_transport_icons,
    track_header_lock_suffix_width,
    visibility_icon_prefix_width,
)
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_present_renderers import (
    render_visibility_icon,
    row_value_color_for,
)
from cleave.viz.tuning_view_state import TuningViewState
from tests.support.preset_list import entries


def _expand_project(controls: TuningControls) -> None:
    return None


def test_build_view_state_passes_fps() -> None:
    controls = make_controls()
    view = controls.build_view_state(paused=False, fps=42.0)
    assert view.fps == 42.0


def test_add_layer_row_omitted_at_max() -> None:
    controls, manager = make_controls_with_manager(("layer_1",), can_add=False)
    controls.focus_descriptor = RowDescriptor(RowKind.LAYER_MANAGEMENT_ADD)

    press_layer_row(controls, RowDescriptor(RowKind.LAYER_MANAGEMENT_ADD), keydown(pygame.K_RETURN))

    manager.add_layer.assert_not_called()
    assert controls.modal_host.view_state() is None


def test_delete_layer_at_min_shows_toast() -> None:
    controls, manager = make_controls_with_manager(("layer_1",), can_remove=False)
    controls.shell_focus.selected_id = layer_node_id("layer_1")
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1")

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1"), keydown(pygame.K_DELETE))

    manager.remove_layer.assert_not_called()
    assert controls.modal_host.view_state() is None
    assert (
        controls.build_view_state(paused=False).notification_message
        == "Must have at least 1 layer"
    )


def test_add_layer_confirm_calls_manager() -> None:
    controls, manager = make_controls_with_manager(("layer_1",))

    def add_layer() -> None:
        controls.session.layer_z_order.append("layer_2")
        controls.session.layers["layer_2"] = LayerRuntime(
            playlist=make_playlist("layer_2"),
            browse_floor=Path("/tmp/presets/layer_2"),
            stem="bass",
            opacity_pct=50,
        )

    manager.add_layer.side_effect = add_layer
    press_layer_row(
        controls,
        RowDescriptor(RowKind.LAYER_MANAGEMENT_ADD),
        keydown(pygame.K_RETURN),
    )
    controls.handle_modal_keydown(keydown(pygame.K_RETURN))

    manager.add_layer.assert_called_once()
    assert "layer_2" in controls.session.layer_z_order


@pytest.mark.parametrize("confirm_key", (pygame.K_RETURN, pygame.K_DELETE))
def test_delete_layer_confirm_calls_manager(confirm_key: int) -> None:
    controls, manager = make_controls_with_manager(("layer_1", "layer_2"))

    def remove_layer(slot: str) -> None:
        controls.session.layer_z_order.remove(slot)
        del controls.session.layers[slot]

    manager.remove_layer.side_effect = remove_layer
    controls.shell_focus.selected_id = layer_node_id("layer_2")
    controls.focus_descriptor = RowDescriptor(RowKind.LAYER_MANAGEMENT_DELETE, slot="layer_2")

    press_layer_row(controls, RowDescriptor(RowKind.LAYER_MANAGEMENT_DELETE, slot="layer_2"), keydown(confirm_key))
    press_layer_row(controls, RowDescriptor(RowKind.LAYER_MANAGEMENT_DELETE, slot="layer_2"), keydown(pygame.K_LEFT))
    press_layer_row(controls, RowDescriptor(RowKind.LAYER_MANAGEMENT_DELETE, slot="layer_2"), keydown(pygame.K_RETURN))

    manager.remove_layer.assert_called_once_with("layer_2")
    assert "layer_2" not in controls.session.layer_z_order


def test_delete_layer_from_header_with_delete_key() -> None:
    controls, manager = make_controls_with_manager(("layer_1", "layer_2"))

    def remove_layer(slot: str) -> None:
        controls.session.layer_z_order.remove(slot)
        del controls.session.layers[slot]

    manager.remove_layer.side_effect = remove_layer
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_HEADER, slot="layer_2")

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_HEADER, slot="layer_2"), keydown(pygame.K_DELETE))
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_HEADER, slot="layer_2"), keydown(pygame.K_LEFT))
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_HEADER, slot="layer_2"), keydown(pygame.K_RETURN))

    manager.remove_layer.assert_called_once_with("layer_2")
    assert "layer_2" not in controls.session.layer_z_order


def test_delete_layer_clamps_timeline_focus_row() -> None:
    slots = ("layer_1", "layer_2", "layer_3", "layer_4")
    controls, manager = make_controls_with_manager(slots)
    controls.session.timeline.enabled = True
    controls.session.timeline.panel_open = True
    controls.focus_cursor = TimelineFocus(3)

    def remove_layer(slot: str) -> None:
        controls.session.layer_z_order.remove(slot)
        del controls.session.layers[slot]

    manager.remove_layer.side_effect = remove_layer
    controls.layer_lifecycle.confirm_delete("layer_4")

    manager.remove_layer.assert_called_once_with("layer_4")
    assert len(controls.session.layer_z_order) == 3
    assert controls.session.timeline.focus_row == 2


def test_delete_layer_exits_move_mode() -> None:
    controls, manager = make_controls_with_manager(("layer_1", "layer_2"))

    def remove_layer(slot: str) -> None:
        controls.session.layer_z_order.remove(slot)
        del controls.session.layers[slot]

    manager.remove_layer.side_effect = remove_layer
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1")
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1"), keydown(_MOVE_MODE_KEY))
    assert controls.layer_lifecycle.move_mode_slot == "layer_1"

    controls.layer_lifecycle.prompt_delete("layer_2")
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1"), keydown(pygame.K_LEFT))
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1"), keydown(pygame.K_RETURN))

    assert controls.layer_lifecycle.move_mode_slot is None
    manager.remove_layer.assert_called_once_with("layer_2")


def _inspector_kinds(controls: TuningControls, slot: str) -> list[RowKind]:
    from cleave.viz.inspector import build_inspector_rows

    view = controls.build_view_state(paused=False)
    return [
        row.descriptor.kind
        for node_id in (
            layer_node_id(slot),
            layer_page_node_id(slot, LAYER_PAGE_MILKDROP_PRESET),
            layer_page_node_id(slot, LAYER_PAGE_EFFECTS),
        )
        for row in build_inspector_rows(view, node_id)
        if row.descriptor is not None
    ]


def _row(
    view: TuningViewState,
    stem: str,
    kind: RowKind,
    *,
    effect_id: str | None = None,
    driver_slug: str | None = None,
) -> RowDescriptor:
    del view
    return RowDescriptor(
        kind, slot=stem, effect_id=effect_id, driver_slug=driver_slug
    )


def _row_value_color(
    state: TuningViewState, index: int | RowDescriptor
) -> tuple[int, int, int]:
    assert isinstance(index, RowDescriptor)
    return row_value_color_for(state, index)


def _page_kinds(state: TuningViewState, node_id: str) -> list[RowKind]:
    rows = build_inspector_rows(state, node_id)
    return [
        row.descriptor.kind for row in rows if row.descriptor is not None
    ]


def _assert_card_order(state: TuningViewState, card: str, *kinds: RowKind) -> None:
    page = _page_kinds(state, f"overlay.{card}")
    indexes = [page.index(kind) for kind in kinds]
    assert indexes == sorted(indexes)
    assert len(set(indexes)) == len(indexes)


def _text_for_descriptor(state: TuningViewState, desc: RowDescriptor) -> str:
    if desc.kind is RowKind.TRACK_EFFECT:
        label = row_dynamic_panel_label(desc)
    else:
        label = row_label(state, desc)
    if row_spec(desc.kind).format_value is None:
        return label
    return f"{label}: {format_row_value(state, desc)}"


def _row_text(state: TuningViewState, index: int | RowDescriptor) -> str:
    assert isinstance(index, RowDescriptor)
    return _text_for_descriptor(state, index)


def _desc(view: TuningViewState, index: int | RowDescriptor) -> RowDescriptor:
    del view
    assert isinstance(index, RowDescriptor)
    return index


def _expand_settings(controls: TuningControls) -> None:
    return None


def _expand_settings_ui(controls: TuningControls) -> None:
    return None


def _expand_settings_preview(controls: TuningControls) -> None:
    return None


_INSPECTOR_COMMANDS = {
    RowKind.TIMELINE_GENERATE: "timeline.generate",
    RowKind.TIMELINE_RESET: "timeline.reset",
    RowKind.TIMELINE_SNAP_CLIPS: "timeline.snap_clips",
}
_BEAT_INSPECTOR_KINDS = {
    RowKind.TIMELINE_BAR_PHASE,
    RowKind.TIMELINE_BAR_GRID,
    RowKind.TIMELINE_PLACEMENT_SNAP,
    RowKind.TIMELINE_SNAP_CLIPS,
}
_CUT_INSPECTOR_KINDS = {
    RowKind.TIMELINE_HARD_CUTS,
    RowKind.TIMELINE_HARD_CUT_FADE_UNIT,
    RowKind.TIMELINE_HARD_CUT_FADE_IN,
    RowKind.TIMELINE_HARD_CUT_FADE_OUT,
    RowKind.TIMELINE_HARD_CUT_CROSSFADE,
    RowKind.TIMELINE_SOFT_CUTS,
    RowKind.TIMELINE_SOFT_CUT_FADE_UNIT,
    RowKind.TIMELINE_SOFT_CUT_FADE_IN,
    RowKind.TIMELINE_SOFT_CUT_FADE_OUT,
    RowKind.TIMELINE_SOFT_CUT_CROSSFADE,
    RowKind.TIMELINE_GLIDE_UNIT,
    RowKind.TIMELINE_GLIDE,
}
_SONG_INSPECTOR_KINDS = {
    RowKind.SONG_MARKERS_HEADER,
    RowKind.SONG_MARKER_ITEM,
}


def _focus_inspector_kind(
    controls: TuningControls,
    kind: RowKind,
    *,
    marker_index: int | None = None,
) -> None:
    focus = controls.shell_focus
    focus.region = ShellRegion.INSPECTOR
    if kind in _SONG_INSPECTOR_KINDS:
        focus.selected_id = "timeline.song_markers"
    elif kind in _BEAT_INSPECTOR_KINDS:
        focus.selected_id = "timeline.grid"
    elif kind in _CUT_INSPECTOR_KINDS:
        focus.selected_id = "timeline.clip_cuts"
    else:
        focus.selected_id = "timeline"
    command_id = _INSPECTOR_COMMANDS.get(kind)
    if command_id is not None:
        focus.inspector_command_id = command_id
        focus.inspector_cursor = None
        return
    focus.inspector_command_id = None
    focus.inspector_cursor = RowDescriptor(kind, marker_index=marker_index)


def _press_focused(controls: TuningControls, event: pygame.event.Event) -> bool:
    """Route a key the way the tests name their target.

    Inspector region uses the inspector. A main-list cursor still applies
    that descriptor's row action so field tests do not need the old tree.
    """
    if controls.inline_edit.handle_keydown(event):
        return True
    if controls.modal_host.active:
        return TuningControls.handle_keydown(controls, event)
    if controls.shell_focus.region is ShellRegion.INSPECTOR:
        if event.key in (pygame.K_DELETE, pygame.K_BACKSPACE):
            return controls.inspector.handle_hotkey(event)
        if controls.inspector.handle_keydown(event):
            return True
    cursor = controls.focus_cursor
    if isinstance(cursor, MainFocus):
        desc = cursor.descriptor
        key = event.key
        if key in (
            pygame.K_LEFT,
            pygame.K_RIGHT,
            pygame.K_PAGEUP,
            pygame.K_PAGEDOWN,
        ):
            forward = key in (pygame.K_RIGHT, pygame.K_PAGEUP)
            large = key in (pygame.K_PAGEUP, pygame.K_PAGEDOWN)
            if apply_field_horizontal(controls, desc, forward, large):
                return True
        if key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            if apply_field_action(controls, desc):
                return True
        if handle_row_hotkey(controls, desc, event):
            return True
    return TuningControls.handle_keydown(controls, event)


def _press_timeline_hotkey(controls: TuningControls, key: int) -> bool:
    controls.shell_focus.region = ShellRegion.NAVIGATOR
    controls.shell_focus.selected_id = "timeline"
    return controls.navigator.handle_hotkey(keydown(key))


def test_focus_navigation_does_not_walk_a_main_list() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    before = controls.focus_cursor
    assert _press_focused(controls, keydown(pygame.K_DOWN)) is True
    assert controls.focus_cursor == before
    assert _press_focused(controls, keydown(pygame.K_UP)) is True
    assert controls.focus_cursor == before
    assert _press_focused(controls, keydown(pygame.K_LEFT)) is True
    assert controls.focus_cursor == before

def test_audio_gain_clamps() -> None:
    controls = make_controls(("layer_1",))
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_AUDIO_GAIN, slot="layer_1")
    for _ in range(400):
        press_layer_row(controls, RowDescriptor(RowKind.TRACK_AUDIO_GAIN, slot="layer_1"), keydown(pygame.K_RIGHT))
    assert controls.session.layers["layer_1"].audio_gain == pytest.approx(5.0)

    for _ in range(500):
        press_layer_row(controls, RowDescriptor(RowKind.TRACK_AUDIO_GAIN, slot="layer_1"), keydown(pygame.K_LEFT))
    assert controls.session.layers["layer_1"].audio_gain == pytest.approx(0.0)


def test_opacity_ctrl_step_is_ten_percent() -> None:
    controls = make_controls(("layer_1",))
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.MIXER_CHANNEL, slot="layer_1")
    controls.session.layers["layer_1"].opacity_pct = 50

    press_layer_row(controls, RowDescriptor(RowKind.MIXER_CHANNEL, slot="layer_1"), keydown(pygame.K_PAGEUP),)
    assert controls.session.layers["layer_1"].opacity_pct == 60

    press_layer_row(controls, RowDescriptor(RowKind.MIXER_CHANNEL, slot="layer_1"), keydown(pygame.K_PAGEDOWN),)
    assert controls.session.layers["layer_1"].opacity_pct == 50


def test_move_mode_swaps_z_order() -> None:
    controls = make_controls(("layer_1", "layer_2", "layer_3"))

    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_HEADER, slot="layer_2")
    assert press_layer_row(controls, RowDescriptor(RowKind.TRACK_HEADER, slot="layer_2"), keydown(_MOVE_MODE_KEY)) is True
    assert controls.layer_lifecycle.move_mode_slot == "layer_2"

    assert controls.handle_move_mode_keydown(keydown(pygame.K_UP)) is True
    assert controls.session.layer_z_order == ["layer_2", "layer_1", "layer_3"]

    assert controls.handle_move_mode_keydown(keydown(_MOVE_MODE_KEY)) is True
    assert controls.layer_lifecycle.move_mode_slot is None
    assert controls.session.layer_z_order == ["layer_2", "layer_1", "layer_3"]
    assert controls.config_dirty


def test_move_mode_esc_cancels_without_applying() -> None:
    controls = make_controls(("layer_1", "layer_2", "layer_3"))

    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_HEADER, slot="layer_2")
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_HEADER, slot="layer_2"), keydown(_MOVE_MODE_KEY))
    controls.handle_move_mode_keydown(keydown(pygame.K_UP))
    assert controls.session.layer_z_order == ["layer_2", "layer_1", "layer_3"]

    assert controls.handle_move_mode_keydown(keydown(pygame.K_ESCAPE)) is True
    assert controls.layer_lifecycle.move_mode_slot is None
    assert controls.session.layer_z_order == ["layer_1", "layer_2", "layer_3"]
    assert not controls.config_dirty


def test_move_mode_backspace_cancels_without_applying() -> None:
    controls = make_controls(("layer_1", "layer_2", "layer_3"))

    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_HEADER, slot="layer_2")
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_HEADER, slot="layer_2"), keydown(_MOVE_MODE_KEY))
    controls.handle_move_mode_keydown(keydown(pygame.K_DOWN))
    assert controls.session.layer_z_order == ["layer_1", "layer_3", "layer_2"]

    assert controls.handle_move_mode_keydown(keydown(pygame.K_BACKSPACE)) is True
    assert controls.layer_lifecycle.move_mode_slot is None
    assert controls.session.layer_z_order == ["layer_1", "layer_2", "layer_3"]
    assert not controls.config_dirty


def test_save_triggers_notification_without_blocking_input() -> None:
    controls = make_controls(("layer_1",))
    stderr = io.StringIO()
    with patch.object(time, "monotonic", return_value=1000.0):
        with patch("sys.stderr", stderr):
            save_now(controls)

        assert "Saved" in stderr.getvalue()
        state = controls.build_view_state(paused=False)
        assert state.notification_message == "Saved"
        assert state.notification_remaining_sec == DEFAULT_NOTIFICATION_DISPLAY_SEC

        before = controls.focus_cursor
        assert _press_focused(controls, keydown(pygame.K_DOWN)) is True
        assert controls.focus_cursor == before
        assert controls.playback.paused is False


def test_save_writes_immediately_no_modal() -> None:
    launch_path = Path("/tmp/projects/my-track/cleave-viz.yaml")
    writes: list[Path] = []
    controls = make_controls(("layer_1",), launch_config_path=launch_path)
    controls._config_save._on_save_config = lambda path: writes.append(path) or path.name
    mutate_dirty(controls)
    save_now(controls)
    assert writes == [launch_path]
    assert not controls.config_dirty
    assert not controls.modal_host.active


def test_save_command_label() -> None:
    controls = make_controls(("layer_1",))
    command = command_by_id("file.save")
    assert command.label == "Save"
    assert command.enabled(command_context(controls)) is True
    assert command.label_role(command_context(controls)) == palette().value


def test_save_command_label_role_when_dirty() -> None:
    controls = make_controls(("layer_1",))
    mutate_dirty(controls)
    assert controls.config_dirty
    assert command_by_id("file.save").label_role(command_context(controls)) == palette().config_dirty


def test_blend_and_opacity_change_sets_dirty_save_clears() -> None:
    controls = make_controls(("layer_1",))
    assert not controls.config_dirty

    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.MIXER_CHANNEL, slot="layer_1")
    press_layer_row(controls, RowDescriptor(RowKind.MIXER_CHANNEL, slot="layer_1"), keydown(pygame.K_b))
    assert controls.config_dirty

    controls.focus_descriptor = RowDescriptor(RowKind.MIXER_CHANNEL, slot="layer_1")
    press_layer_row(controls, RowDescriptor(RowKind.MIXER_CHANNEL, slot="layer_1"), keydown(pygame.K_RIGHT))
    assert controls.config_dirty

    save_now(controls)
    assert not controls.config_dirty


def test_save_writes_launch_path() -> None:
    launch_path = Path("/tmp/my-launch.cleave.config.yaml")
    writes: list[Path] = []
    controls = make_controls(("layer_1",))
    controls._config_save._active_config_path = launch_path
    controls._config_save._on_save_config = lambda path: (
        writes.append(path) or path.name
    )

    stderr = io.StringIO()
    with patch.object(time, "monotonic", return_value=2000.0):
        with patch("sys.stderr", stderr):
            save_now(controls)

        assert writes == [launch_path]
        assert not controls.modal_host.active
        state = controls.build_view_state(paused=False)
        assert state.notification_message == "Saved"
        assert "Saved" in stderr.getvalue()


def test_esc_leaves_focus_when_not_in_timeline_submenu() -> None:
    controls = make_controls()
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1")
    assert _press_focused(controls, keydown(pygame.K_ESCAPE)) is True
    controls.exit_timeline_submenu()
    assert controls.focus_descriptor.kind == RowKind.TRACK_PRESET


def test_exit_timeline_submenu_only_when_submenu_focused() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1")
    controls.exit_timeline_submenu()
    assert controls.focus_descriptor.kind == RowKind.TRACK_PRESET

    controls.focus_cursor = TimelineFocus(0)
    controls.exit_timeline_submenu()
    assert controls.focus_descriptor.kind == RowKind.TIMELINE_HEADER
    assert controls.shell_focus.region is ShellRegion.NAVIGATOR

    controls.session.timeline.focus_row = 1
    controls.session.timeline.panel_open = True
    controls.set_shell_region(ShellRegion.TIMELINE)
    assert controls.focus_cursor == TimelineFocus(1)
    controls.exit_timeline_submenu()
    assert controls.shell_focus.region is ShellRegion.NAVIGATOR
    assert isinstance(controls.focus_cursor, MainFocus)
    assert controls.focus_descriptor.kind == RowKind.TIMELINE_HEADER
    assert controls.session.timeline.focus_row == 1
    assert controls.session.timeline.panel_open is True


def test_timeline_row_selection_opens_its_inspector_page() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    controls.session.timeline.panel_open = True
    controls.session.timeline.focus_row = 1
    controls.set_shell_region(ShellRegion.TIMELINE)
    assert controls.shell_focus.selected_id == "timeline.row:layer_2"
    controls.set_timeline_focus_row(0)
    assert controls.shell_focus.selected_id == "timeline.row:layer_1"
    controls.close_timeline_panel()
    assert controls.shell_focus.selected_id == "timeline"


def test_timeline_row_page_shows_the_selected_clip() -> None:
    controls = make_controls(("layer_1",))
    tl = controls.session.timeline
    tl.lanes["layer_1"] = TimelineLane(
        baseline=0.0,
        cues=[SlotCue(t=10.0, level=1.0, cut="soft"), SlotCue(t=20.0, level=0.0)],
    )
    tl.clip_selection = ClipSelection.only("layer_1", 10.0)
    view = controls.build_view_state(paused=False)
    clip = view.timeline.selected_clips["layer_1"]
    assert (clip.start, clip.end, clip.cut_in) == (10.0, 20.0, "soft")
    tl.clip_selection = ClipSelection.only("layer_1", 99.0)
    view = controls.build_view_state(paused=False)
    assert view.timeline.selected_clips == {}


def test_timeline_row_page_edits_the_selected_clip() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    tl = controls.session.timeline
    tl.lanes["layer_2"] = TimelineLane(
        baseline=0.0,
        cues=[SlotCue(t=10.0, level=0.5), SlotCue(t=20.0, level=0.0)],
    )
    tl.clip_selection = ClipSelection.only("layer_2", 10.0)

    def desc(kind: RowKind) -> RowDescriptor:
        return RowDescriptor(kind, slot="layer_2")

    def cues() -> list[SlotCue]:
        return tl.lanes["layer_2"].cues

    apply_field_horizontal(controls, desc(RowKind.TIMELINE_CLIP_OPACITY), True, True)
    assert cues()[0].level == pytest.approx(0.6)
    apply_field_choice(controls, desc(RowKind.TIMELINE_CLIP_CUT_IN), 2)
    assert cues()[0].cut == "soft"
    # Clamps at the end of the list instead of wrapping.
    apply_field_choice(controls, desc(RowKind.TIMELINE_CLIP_CUT_IN), 1)
    assert cues()[0].cut == "soft"
    apply_field_choice(controls, desc(RowKind.TIMELINE_CLIP_CUT_OUT), 1)
    assert cues()[1].cut == "hard"
    apply_field_choice(controls, desc(RowKind.TIMELINE_CLIP_BLEND), 3)
    assert cues()[0].blend == "add"
    assert not tl.clip_selection.on_slot("layer_1")

    # With no snap grid, Start and End trim in tenths of a second.
    apply_field_horizontal(controls, desc(RowKind.TIMELINE_CLIP_END), True, False)
    assert cues()[1].t == pytest.approx(20.1)
    apply_field_horizontal(controls, desc(RowKind.TIMELINE_CLIP_START), False, False)
    assert cues()[0].t == pytest.approx(9.9)
    # The selection follows the clip's new start.
    assert tl.clip_selection.sole_start("layer_2") == pytest.approx(9.9)

    tl.locked = True
    assert not apply_field_horizontal(
        controls, desc(RowKind.TIMELINE_CLIP_OPACITY), True, False
    )
    assert not apply_field_horizontal(
        controls, desc(RowKind.TIMELINE_CLIP_START), True, False
    )


def test_esc_in_move_mode_does_not_request_overlay_hide() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1")
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1"), keydown(_MOVE_MODE_KEY))
    assert controls.layer_lifecycle.move_mode_slot == "layer_1"
    assert controls.handle_move_mode_keydown(keydown(pygame.K_ESCAPE)) is True
    assert controls.layer_lifecycle.move_mode_slot is None


def test_ctrl_q_not_handled_by_main_controls() -> None:
    controls = make_controls()
    assert _press_focused(controls, 
        keydown(pygame.K_q, mod=pygame.KMOD_CTRL)
    ) is True


def test_q_alone_does_not_quit() -> None:
    controls = make_controls()
    assert _press_focused(controls, keydown(pygame.K_q)) is True


def test_row_icons_render() -> None:
    line_height = 17
    color = (255, 255, 255)
    for glyph in (FOLDER_GLYPH, FILE_GLYPH, VISIBILITY_GLYPH, VISIBILITY_OFF_GLYPH):
        surf = render_glyph(glyph, color=color, line_height=line_height)
        assert surf.get_width() > 0
        assert surf.get_height() == line_height
        assert pygame.mask.from_surface(surf).count() > 0


def test_track_header_icons_render() -> None:
    line_height = 17
    header_color = (170, 210, 255)
    lock_color = (235, 90, 90)
    for glyph in (VISIBILITY_GLYPH, VISIBILITY_OFF_GLYPH):
        surf = render_glyph(glyph, color=header_color, line_height=line_height)
        assert surf.get_width() > 0
        assert surf.get_height() == line_height
        assert pygame.mask.from_surface(surf).count() > 0

    lock = render_glyph(LOCK_GLYPH, color=lock_color, line_height=line_height)
    assert lock.get_width() > 0
    assert visibility_icon_prefix_width(line_height) > lock.get_width()
    assert track_header_lock_suffix_width(line_height) > lock.get_width()


_OVERLAY_TEST_FONTS = ("alpha", "bravo", "charlie")


@patch(
    "cleave.viz.fonts.overlay_system_fonts",
    return_value=_OVERLAY_TEST_FONTS,
)
def test_overlay_title_font_row(_mock_fonts) -> None:
    controls = make_controls()
    controls.session.overlays.opening_card.title_font = "alpha"
    view = controls.build_view_state(paused=False)
    font_row = RowDescriptor(RowKind.OVERLAY_CARD_TITLE_FONT, card="opening_card")
    assert _row_text(view, font_row) == "font: alpha (1/3)"

    controls.focus_descriptor = _desc(view, font_row)
    _press_focused(controls, keydown(pygame.K_RIGHT))
    assert controls.session.overlays.opening_card.title_font == "bravo"


@patch(
    "cleave.viz.fonts.overlay_system_fonts",
    return_value=_OVERLAY_TEST_FONTS,
)
def test_overlay_body_font_row(_mock_fonts) -> None:
    controls = make_controls()
    controls.session.overlays.opening_card.body_font = "bravo"
    view = controls.build_view_state(paused=False)
    font_row = RowDescriptor(RowKind.OVERLAY_CARD_BODY_FONT, card="opening_card")
    assert _row_text(view, font_row) == "font: bravo (2/3)"

    controls.focus_descriptor = _desc(view, font_row)
    _press_focused(controls, keydown(pygame.K_LEFT))
    assert controls.session.overlays.opening_card.body_font == "alpha"


def test_overlay_title_font_size_row() -> None:
    controls = make_controls()
    controls.session.overlays.opening_card.title_font_size = 12
    view = controls.build_view_state(paused=False)
    font_row = RowDescriptor(RowKind.OVERLAY_CARD_TITLE_FONT_SIZE, card="opening_card")
    assert _row_text(view, font_row) == "font size: 12px"

    controls.focus_descriptor = _desc(view, font_row)
    _press_focused(controls, keydown(pygame.K_RIGHT))
    assert controls.session.overlays.opening_card.title_font_size == 13


def test_overlay_title_margin_bottom_row() -> None:
    controls = make_controls()
    controls.session.overlays.opening_card.title_margin_bottom = 10
    view = controls.build_view_state(paused=False)
    margin_row = RowDescriptor(RowKind.OVERLAY_CARD_TITLE_MARGIN_BOTTOM, card="opening_card")
    assert _row_text(view, margin_row) == "margin bottom: 10px"

    controls.focus_descriptor = _desc(view, margin_row)
    _press_focused(controls, keydown(pygame.K_RIGHT))
    assert controls.session.overlays.opening_card.title_margin_bottom == 11


def test_overlay_body_font_size_row() -> None:
    controls = make_controls()
    controls.session.overlays.opening_card.body_font_size = 18
    view = controls.build_view_state(paused=False)
    font_row = RowDescriptor(RowKind.OVERLAY_CARD_BODY_FONT_SIZE, card="opening_card")
    assert _row_text(view, font_row) == "font size: 18px"

    controls.focus_descriptor = _desc(view, font_row)
    _press_focused(controls, keydown(pygame.K_LEFT))
    assert controls.session.overlays.opening_card.body_font_size == 17


def test_overlay_background_margin_and_padding_placement() -> None:
    controls = make_controls()
    view = controls.build_view_state(paused=False)
    colour = RowDescriptor(RowKind.OVERLAY_CARD_BACKGROUND_COLOUR, card="opening_card")
    margin = RowDescriptor(RowKind.OVERLAY_CARD_BACKGROUND_MARGIN, card="opening_card")
    padding = RowDescriptor(RowKind.OVERLAY_CARD_BACKGROUND_PADDING, card="opening_card")
    border_width = RowDescriptor(RowKind.OVERLAY_CARD_BORDER_WIDTH, card="opening_card")
    _assert_card_order(
        view,
        "opening_card",
        colour.kind,
        margin.kind,
        padding.kind,
        border_width.kind,
    )


def test_overlay_background_margin_row() -> None:
    controls = make_controls()
    controls.session.overlays.opening_card.background_margin = 40
    view = controls.build_view_state(paused=False)
    margin_row = RowDescriptor(RowKind.OVERLAY_CARD_BACKGROUND_MARGIN, card="opening_card")
    assert _row_text(view, margin_row) == "margin: 40px"

    controls.focus_descriptor = _desc(view, margin_row)
    _press_focused(controls, keydown(pygame.K_RIGHT))
    assert controls.session.overlays.opening_card.background_margin == 41
    _press_focused(controls, keydown(pygame.K_PAGEDOWN))
    assert controls.session.overlays.opening_card.background_margin == 31


def test_overlay_background_padding_row() -> None:
    controls = make_controls()
    controls.session.overlays.opening_card.background_padding = 20
    view = controls.build_view_state(paused=False)
    padding_row = RowDescriptor(RowKind.OVERLAY_CARD_BACKGROUND_PADDING, card="opening_card")
    assert _row_text(view, padding_row) == "padding: 20px"

    controls.focus_descriptor = _desc(view, padding_row)
    _press_focused(controls, keydown(pygame.K_LEFT))
    assert controls.session.overlays.opening_card.background_padding == 19
    _press_focused(controls, keydown(pygame.K_PAGEUP))
    assert controls.session.overlays.opening_card.background_padding == 29


def _expand_overlay_card_title(controls: TuningControls, card: str) -> None:
    overlays = controls.session.overlays


def test_overlay_title_text_row_present_for_both_cards() -> None:
    controls = make_controls()
    _expand_overlay_card_title(controls, "opening_card")
    _expand_overlay_card_title(controls, "closing_card")
    view = controls.build_view_state(paused=False)
    opening = RowDescriptor(RowKind.OVERLAY_CARD_TITLE_TEXT, card="opening_card")
    closing = RowDescriptor(RowKind.OVERLAY_CARD_TITLE_TEXT, card="closing_card")
    opening_font = RowDescriptor(RowKind.OVERLAY_CARD_TITLE_FONT, card="opening_card")
    closing_font = RowDescriptor(RowKind.OVERLAY_CARD_TITLE_FONT, card="closing_card")
    assert opening.card == "opening_card"
    assert closing.card == "closing_card"
    _assert_card_order(view, "opening_card", opening.kind, opening_font.kind)
    _assert_card_order(view, "closing_card", closing.kind, closing_font.kind)


def test_overlay_title_text_formats_newlines_as_spaces() -> None:
    controls = make_controls()
    _expand_overlay_card_title(controls, "opening_card")
    controls.session.overlays.opening_card.title_content = "Line one\nLine two"
    view = controls.build_view_state(paused=False)
    row = RowDescriptor(RowKind.OVERLAY_CARD_TITLE_TEXT, card="opening_card")
    assert _row_text(view, row) == "text: Line one Line two"


def test_overlay_title_text_enter_edits_in_place() -> None:
    controls = make_controls()
    _expand_overlay_card_title(controls, "opening_card")
    controls.session.overlays.opening_card.title_content = "Opening title"
    view = controls.build_view_state(paused=False)
    row = RowDescriptor(RowKind.OVERLAY_CARD_TITLE_TEXT, card="opening_card")
    controls.focus_descriptor = _desc(view, row)
    _press_focused(controls, keydown(pygame.K_RETURN))
    edit = controls.inline_edit.text_view()
    assert edit is not None
    assert edit.draft == "Opening title"


def test_overlay_title_text_confirm_updates_session() -> None:
    controls = make_controls()
    _expand_overlay_card_title(controls, "opening_card")
    controls.session.overlays.opening_card.title_content = "Opening title"
    view = controls.build_view_state(paused=False)
    row = RowDescriptor(RowKind.OVERLAY_CARD_TITLE_TEXT, card="opening_card")
    controls.focus_descriptor = _desc(view, row)
    _press_focused(controls, keydown(pygame.K_RETURN))
    # The field opens with its text selected; End appends instead of replacing.
    controls.inline_edit.handle_keydown(keydown(pygame.K_END))
    controls.inline_edit.handle_text_input(" edited")
    _press_focused(controls, keydown(pygame.K_RETURN))
    assert not controls.inline_edit.active
    assert (
        controls.session.overlays.opening_card.title_content
        == "Opening title edited"
    )


def test_overlay_title_text_cancel_keeps_session() -> None:
    controls = make_controls()
    _expand_overlay_card_title(controls, "closing_card")
    controls.session.overlays.closing_card.title_content = "Closing title"
    view = controls.build_view_state(paused=False)
    row = RowDescriptor(RowKind.OVERLAY_CARD_TITLE_TEXT, card="closing_card")
    controls.focus_descriptor = _desc(view, row)
    _press_focused(controls, keydown(pygame.K_RETURN))
    controls.inline_edit.handle_text_input(" edited")
    _press_focused(controls, keydown(pygame.K_ESCAPE))
    assert not controls.inline_edit.active
    assert controls.session.overlays.closing_card.title_content == (
        "Closing title"
    )


def test_overlay_title_text_lock_blocks_enter() -> None:
    controls = make_controls()
    _expand_overlay_card_title(controls, "opening_card")
    view = controls.build_view_state(paused=False)
    row = RowDescriptor(RowKind.OVERLAY_CARD_TITLE_TEXT, card="opening_card")
    controls.focus_descriptor = _desc(view, row)
    controls.session.overlays.locked = True
    _press_focused(controls, keydown(pygame.K_RETURN))
    assert not controls.inline_edit.active


def _replace_inline_draft(controls: TuningControls, text: str) -> None:
    view = controls.inline_edit.text_view()
    assert view is not None
    for _ in range(len(view.draft)):
        _press_focused(controls, keydown(pygame.K_BACKSPACE))
    if text:
        controls.inline_edit.handle_text_input(text)


def _confirm_inline(controls: TuningControls) -> None:
    _press_focused(controls, keydown(pygame.K_RETURN))


def test_overlay_title_colour_row_present_for_both_cards() -> None:
    controls = make_controls()
    _expand_overlay_card_title(controls, "opening_card")
    _expand_overlay_card_title(controls, "closing_card")
    view = controls.build_view_state(paused=False)
    opening_text = RowDescriptor(RowKind.OVERLAY_CARD_TITLE_TEXT, card="opening_card")
    opening_colour = RowDescriptor(RowKind.OVERLAY_CARD_TITLE_COLOUR, card="opening_card")
    opening_font = RowDescriptor(RowKind.OVERLAY_CARD_TITLE_FONT, card="opening_card")
    closing_text = RowDescriptor(RowKind.OVERLAY_CARD_TITLE_TEXT, card="closing_card")
    closing_colour = RowDescriptor(RowKind.OVERLAY_CARD_TITLE_COLOUR, card="closing_card")
    closing_font = RowDescriptor(RowKind.OVERLAY_CARD_TITLE_FONT, card="closing_card")
    assert opening_colour.card == "opening_card"
    assert closing_colour.card == "closing_card"
    _assert_card_order(
        view, "opening_card", opening_text.kind, opening_colour.kind, opening_font.kind
    )
    _assert_card_order(
        view, "closing_card", closing_text.kind, closing_colour.kind, closing_font.kind
    )


def test_overlay_title_colour_formats_hex() -> None:
    controls = make_controls()
    _expand_overlay_card_title(controls, "opening_card")
    controls.session.overlays.opening_card.title_colour = (255, 0, 0)
    view = controls.build_view_state(paused=False)
    row = RowDescriptor(RowKind.OVERLAY_CARD_TITLE_COLOUR, card="opening_card")
    assert _row_text(view, row) == "colour: #ff0000"


def test_overlay_title_colour_enter_edits_hex_in_place() -> None:
    controls = make_controls()
    _expand_overlay_card_title(controls, "opening_card")
    controls.session.overlays.opening_card.title_colour = (255, 255, 255)
    view = controls.build_view_state(paused=False)
    row = RowDescriptor(RowKind.OVERLAY_CARD_TITLE_COLOUR, card="opening_card")
    controls.focus_descriptor = _desc(view, row)
    _press_focused(controls, keydown(pygame.K_RETURN))
    edit = controls.inline_edit.text_view()
    assert edit is not None
    assert edit.draft == "#ffffff"


def test_overlay_title_colour_confirm_updates_session() -> None:
    controls = make_controls()
    _expand_overlay_card_title(controls, "opening_card")
    controls.session.overlays.opening_card.title_colour = (255, 255, 255)
    view = controls.build_view_state(paused=False)
    row = RowDescriptor(RowKind.OVERLAY_CARD_TITLE_COLOUR, card="opening_card")
    controls.focus_descriptor = _desc(view, row)
    _press_focused(controls, keydown(pygame.K_RETURN))
    _replace_inline_draft(controls, "#ff0000")
    _confirm_inline(controls)
    assert not controls.inline_edit.active
    assert controls.session.overlays.opening_card.title_colour == (255, 0, 0)


def test_overlay_title_colour_confirm_invalid_stays_open() -> None:
    controls = make_controls()
    _expand_overlay_card_title(controls, "opening_card")
    controls.session.overlays.opening_card.title_colour = (255, 255, 255)
    view = controls.build_view_state(paused=False)
    row = RowDescriptor(RowKind.OVERLAY_CARD_TITLE_COLOUR, card="opening_card")
    controls.focus_descriptor = _desc(view, row)
    _press_focused(controls, keydown(pygame.K_RETURN))
    _replace_inline_draft(controls, "bad")
    _confirm_inline(controls)
    edit = controls.inline_edit.text_view()
    assert edit is not None
    assert edit.error == "invalid hex colour (use #rgb or #rrggbb)"
    assert controls.session.overlays.opening_card.title_colour == (
        255,
        255,
        255,
    )


def test_overlay_title_colour_cancel_keeps_session() -> None:
    controls = make_controls()
    _expand_overlay_card_title(controls, "closing_card")
    controls.session.overlays.closing_card.title_colour = (255, 255, 255)
    view = controls.build_view_state(paused=False)
    row = RowDescriptor(RowKind.OVERLAY_CARD_TITLE_COLOUR, card="closing_card")
    controls.focus_descriptor = _desc(view, row)
    _press_focused(controls, keydown(pygame.K_RETURN))
    _replace_inline_draft(controls, "#ff0000")
    _press_focused(controls, keydown(pygame.K_ESCAPE))
    assert not controls.inline_edit.active
    assert controls.session.overlays.closing_card.title_colour == (
        255,
        255,
        255,
    )


def test_overlay_title_colour_lock_blocks_enter() -> None:
    controls = make_controls()
    _expand_overlay_card_title(controls, "opening_card")
    view = controls.build_view_state(paused=False)
    row = RowDescriptor(RowKind.OVERLAY_CARD_TITLE_COLOUR, card="opening_card")
    controls.focus_descriptor = _desc(view, row)
    controls.session.overlays.locked = True
    _press_focused(controls, keydown(pygame.K_RETURN))
    assert not controls.inline_edit.active


def _expand_overlay_card_body(controls: TuningControls, card: str) -> None:
    overlays = controls.session.overlays


def test_overlay_body_text_row_present_for_both_cards() -> None:
    controls = make_controls()
    _expand_overlay_card_body(controls, "opening_card")
    _expand_overlay_card_body(controls, "closing_card")
    view = controls.build_view_state(paused=False)
    opening = RowDescriptor(RowKind.OVERLAY_CARD_BODY_TEXT, card="opening_card")
    closing = RowDescriptor(RowKind.OVERLAY_CARD_BODY_TEXT, card="closing_card")
    opening_font = RowDescriptor(RowKind.OVERLAY_CARD_BODY_FONT, card="opening_card")
    closing_font = RowDescriptor(RowKind.OVERLAY_CARD_BODY_FONT, card="closing_card")
    assert opening.card == "opening_card"
    assert closing.card == "closing_card"
    _assert_card_order(view, "opening_card", opening.kind, opening_font.kind)
    _assert_card_order(view, "closing_card", closing.kind, closing_font.kind)


def test_overlay_body_text_formats_newlines_as_spaces() -> None:
    controls = make_controls()
    _expand_overlay_card_body(controls, "opening_card")
    controls.session.overlays.opening_card.body_content = "Line one\nLine two"
    view = controls.build_view_state(paused=False)
    row = RowDescriptor(RowKind.OVERLAY_CARD_BODY_TEXT, card="opening_card")
    assert _row_text(view, row) == "text: Line one Line two"


def test_overlay_body_text_enter_opens_multiline_modal() -> None:
    controls = make_controls()
    _expand_overlay_card_body(controls, "opening_card")
    controls.session.overlays.opening_card.body_content = "Opening body"
    view = controls.build_view_state(paused=False)
    row = RowDescriptor(RowKind.OVERLAY_CARD_BODY_TEXT, card="opening_card")
    controls.focus_descriptor = _desc(view, row)
    _press_focused(controls, keydown(pygame.K_RETURN))
    modal = controls.modal_host.view_state()
    assert modal is not None
    assert modal.kind == ModalKind.TEXT
    assert modal.single_line is False
    assert modal.cta == "Edit body text"
    assert modal.draft == "Opening body"
    assert modal.editing is True


def test_overlay_body_text_confirm_updates_session() -> None:
    controls = make_controls()
    _expand_overlay_card_body(controls, "opening_card")
    controls.session.overlays.opening_card.body_content = "Opening body"
    view = controls.build_view_state(paused=False)
    row = RowDescriptor(RowKind.OVERLAY_CARD_BODY_TEXT, card="opening_card")
    controls.focus_descriptor = _desc(view, row)
    _press_focused(controls, keydown(pygame.K_RETURN))
    controls.modal_host.handle_text_input(" edited")
    _press_focused(controls, keydown(pygame.K_RETURN))
    _press_focused(controls, keydown(pygame.K_RETURN))
    assert controls.modal_host.view_state() is None
    assert (
        controls.session.overlays.opening_card.body_content
        == "Opening body edited"
    )


def test_overlay_body_text_cancel_keeps_session() -> None:
    controls = make_controls()
    _expand_overlay_card_body(controls, "closing_card")
    controls.session.overlays.closing_card.body_content = "Closing body"
    view = controls.build_view_state(paused=False)
    row = RowDescriptor(RowKind.OVERLAY_CARD_BODY_TEXT, card="closing_card")
    controls.focus_descriptor = _desc(view, row)
    _press_focused(controls, keydown(pygame.K_RETURN))
    controls.modal_host.handle_text_input(" edited")
    _press_focused(controls, keydown(pygame.K_ESCAPE))
    _press_focused(controls, keydown(pygame.K_ESCAPE))
    assert controls.modal_host.view_state() is None
    assert controls.session.overlays.closing_card.body_content == (
        "Closing body"
    )


def test_overlay_body_text_lock_blocks_enter() -> None:
    controls = make_controls()
    _expand_overlay_card_body(controls, "opening_card")
    view = controls.build_view_state(paused=False)
    row = RowDescriptor(RowKind.OVERLAY_CARD_BODY_TEXT, card="opening_card")
    controls.focus_descriptor = _desc(view, row)
    controls.session.overlays.locked = True
    _press_focused(controls, keydown(pygame.K_RETURN))
    assert controls.modal_host.view_state() is None


def _expand_overlay_card(controls: TuningControls, card: str) -> None:
    overlays = controls.session.overlays


def _focus_overlay_colour_row(
    controls: TuningControls, kind: RowKind, card: str
):
    view = controls.build_view_state(paused=False)
    row = RowDescriptor(kind, card=card)
    controls.focus_descriptor = row
    return view, row


def _assert_overlay_colour_row_present_confirm_cancel(
    *,
    kind: RowKind,
    field: str,
    expand: str,
    after_kind: RowKind,
    before_kind: RowKind | None,
    label: str,
    nested: bool,
) -> None:
    controls = make_controls()
    if expand == "title":
        _expand_overlay_card_title(controls, "opening_card")
        _expand_overlay_card_title(controls, "closing_card")
    elif expand == "body":
        _expand_overlay_card_body(controls, "opening_card")
        _expand_overlay_card_body(controls, "closing_card")
    else:
        _expand_overlay_card(controls, "opening_card")
        _expand_overlay_card(controls, "closing_card")
    opening_card = controls.session.overlays.opening_card
    closing_card = controls.session.overlays.closing_card
    setattr(opening_card, field, (255, 255, 255))
    setattr(closing_card, field, (255, 255, 255))
    view = controls.build_view_state(paused=False)
    opening_colour = RowDescriptor(kind, card="opening_card")
    closing_colour = RowDescriptor(kind, card="closing_card")
    assert opening_colour.card == "opening_card"
    assert closing_colour.card == "closing_card"
    order = (after_kind, kind) + ((before_kind,) if before_kind else ())
    _assert_card_order(view, "opening_card", *order)
    _assert_card_order(view, "closing_card", *order)
    assert _row_text(view, opening_colour) == f"{label}: #ffffff"

    controls.focus_descriptor = _desc(view, opening_colour)
    _press_focused(controls, keydown(pygame.K_RETURN))
    edit = controls.inline_edit.text_view()
    assert edit is not None
    assert edit.draft == "#ffffff"
    _replace_inline_draft(controls, "#ff0000")
    _confirm_inline(controls)
    assert not controls.inline_edit.active
    assert getattr(opening_card, field) == (255, 0, 0)

    view = controls.build_view_state(paused=False)
    closing_colour = RowDescriptor(kind, card="closing_card")
    controls.focus_descriptor = closing_colour
    _press_focused(controls, keydown(pygame.K_RETURN))
    _replace_inline_draft(controls, "#00ff00")
    _press_focused(controls, keydown(pygame.K_ESCAPE))
    assert not controls.inline_edit.active
    assert getattr(closing_card, field) == (255, 255, 255)


def test_overlay_title_background_colour_row_present_and_confirm_cancel() -> None:
    _assert_overlay_colour_row_present_confirm_cancel(
        kind=RowKind.OVERLAY_CARD_TITLE_BACKGROUND_COLOUR,
        field="title_background_colour",
        expand="title",
        after_kind=RowKind.OVERLAY_CARD_TITLE_COLOUR,
        before_kind=RowKind.OVERLAY_CARD_TITLE_FONT,
        label="background",
        nested=True,
    )


def test_overlay_body_colour_row_present_and_confirm_cancel() -> None:
    _assert_overlay_colour_row_present_confirm_cancel(
        kind=RowKind.OVERLAY_CARD_BODY_COLOUR,
        field="body_colour",
        expand="body",
        after_kind=RowKind.OVERLAY_CARD_BODY_TEXT,
        before_kind=RowKind.OVERLAY_CARD_BODY_BACKGROUND_COLOUR,
        label="colour",
        nested=True,
    )


def test_overlay_body_background_colour_row_present_and_confirm_cancel() -> None:
    _assert_overlay_colour_row_present_confirm_cancel(
        kind=RowKind.OVERLAY_CARD_BODY_BACKGROUND_COLOUR,
        field="body_background_colour",
        expand="body",
        after_kind=RowKind.OVERLAY_CARD_BODY_COLOUR,
        before_kind=RowKind.OVERLAY_CARD_BODY_FONT,
        label="background",
        nested=True,
    )


def test_overlay_background_colour_row_present_and_confirm_cancel() -> None:
    _assert_overlay_colour_row_present_confirm_cancel(
        kind=RowKind.OVERLAY_CARD_BACKGROUND_COLOUR,
        field="background_colour",
        expand="card",
        after_kind=RowKind.OVERLAY_CARD_BACKGROUND_HEADER,
        before_kind=RowKind.OVERLAY_CARD_OPACITY,
        label="colour",
        nested=False,
    )


def test_overlay_border_colour_row_present_and_confirm_cancel() -> None:
    _assert_overlay_colour_row_present_confirm_cancel(
        kind=RowKind.OVERLAY_CARD_BORDER_COLOUR,
        field="border_colour",
        expand="card",
        after_kind=RowKind.OVERLAY_CARD_BORDER_WIDTH,
        before_kind=None,
        label="colour",
        nested=False,
    )


def test_overlay_optional_colour_formats_none() -> None:
    controls = make_controls()
    _expand_overlay_card_title(controls, "opening_card")
    _expand_overlay_card_body(controls, "opening_card")
    controls.session.overlays.opening_card.title_background_colour = None
    controls.session.overlays.opening_card.body_background_colour = None
    view = controls.build_view_state(paused=False)
    title_bg = RowDescriptor(RowKind.OVERLAY_CARD_TITLE_BACKGROUND_COLOUR, card="opening_card")
    body_bg = RowDescriptor(RowKind.OVERLAY_CARD_BODY_BACKGROUND_COLOUR, card="opening_card")
    assert _row_text(view, title_bg) == "background: none"
    assert _row_text(view, body_bg) == "background: none"
    controls.focus_descriptor = _desc(view, title_bg)
    _press_focused(controls, keydown(pygame.K_RETURN))
    edit = controls.inline_edit.text_view()
    assert edit is not None
    assert edit.draft == ""


def test_overlay_optional_colour_empty_confirm_clears() -> None:
    controls = make_controls()
    _expand_overlay_card_title(controls, "opening_card")
    _expand_overlay_card_body(controls, "opening_card")
    opening = controls.session.overlays.opening_card
    opening.title_background_colour = (10, 20, 30)
    opening.body_background_colour = (40, 50, 60)
    for kind, field in (
        (
            RowKind.OVERLAY_CARD_TITLE_BACKGROUND_COLOUR,
            "title_background_colour",
        ),
        (
            RowKind.OVERLAY_CARD_BODY_BACKGROUND_COLOUR,
            "body_background_colour",
        ),
    ):
        view, _row = _focus_overlay_colour_row(controls, kind, "opening_card")
        _press_focused(controls, keydown(pygame.K_RETURN))
        edit = controls.inline_edit.text_view()
        assert edit is not None
        assert edit.draft != ""
        _replace_inline_draft(controls, "")
        _confirm_inline(controls)
        assert not controls.inline_edit.active
        assert getattr(opening, field) is None


def test_overlay_remaining_colour_rows_invalid_hex_stays_open() -> None:
    controls = make_controls()
    _expand_overlay_card_title(controls, "opening_card")
    _expand_overlay_card_body(controls, "opening_card")
    opening = controls.session.overlays.opening_card
    opening.title_background_colour = (255, 255, 255)
    opening.body_colour = (255, 255, 255)
    opening.body_background_colour = (255, 255, 255)
    opening.background_colour = (255, 255, 255)
    opening.border_colour = (255, 255, 255)
    for kind, field in (
        (
            RowKind.OVERLAY_CARD_TITLE_BACKGROUND_COLOUR,
            "title_background_colour",
        ),
        (RowKind.OVERLAY_CARD_BODY_COLOUR, "body_colour"),
        (
            RowKind.OVERLAY_CARD_BODY_BACKGROUND_COLOUR,
            "body_background_colour",
        ),
        (RowKind.OVERLAY_CARD_BACKGROUND_COLOUR, "background_colour"),
        (RowKind.OVERLAY_CARD_BORDER_COLOUR, "border_colour"),
    ):
        _focus_overlay_colour_row(controls, kind, "opening_card")
        _press_focused(controls, keydown(pygame.K_RETURN))
        _replace_inline_draft(controls, "bad")
        _confirm_inline(controls)
        edit = controls.inline_edit.text_view()
        assert edit is not None
        assert edit.error == "invalid hex colour (use #rgb or #rrggbb)"
        assert getattr(opening, field) == (255, 255, 255)
        _press_focused(controls, keydown(pygame.K_ESCAPE))
        assert not controls.inline_edit.active


def test_overlay_remaining_colour_rows_lock_blocks_enter() -> None:
    controls = make_controls()
    _expand_overlay_card_title(controls, "opening_card")
    _expand_overlay_card_body(controls, "opening_card")
    for kind in (
        RowKind.OVERLAY_CARD_TITLE_BACKGROUND_COLOUR,
        RowKind.OVERLAY_CARD_BODY_COLOUR,
        RowKind.OVERLAY_CARD_BODY_BACKGROUND_COLOUR,
        RowKind.OVERLAY_CARD_BACKGROUND_COLOUR,
        RowKind.OVERLAY_CARD_BORDER_COLOUR,
    ):
        _focus_overlay_colour_row(controls, kind, "opening_card")
        controls.session.overlays.locked = True
        _press_focused(controls, keydown(pygame.K_RETURN))
        assert not controls.inline_edit.active
        controls.session.overlays.locked = False


def test_overlay_title_header_toggles_expansion() -> None:
    controls = make_controls()
    view = controls.build_view_state(paused=False)
    title_header = RowDescriptor(RowKind.OVERLAY_CARD_TITLE_HEADER, card="opening_card")
    controls.focus_descriptor = _desc(view, title_header)
    _press_focused(controls, keydown(pygame.K_RIGHT))

    _press_focused(controls, keydown(pygame.K_LEFT))


def test_overlay_collapse_refocuses_from_title_font_row() -> None:
    controls = make_controls()
    view = controls.build_view_state(paused=False)
    font_row = RowDescriptor(RowKind.OVERLAY_CARD_TITLE_FONT_SIZE, card="opening_card")
    font_desc = _desc(view, font_row)
    controls.focus_descriptor = font_desc
    assert controls.focus_descriptor == font_desc
    view = controls.build_view_state(paused=False)
    assert view.focus_descriptor == font_desc


def test_overlay_title_collapse_refocuses_from_font_row() -> None:
    controls = make_controls()
    font_row = RowDescriptor(RowKind.OVERLAY_CARD_TITLE_FONT_SIZE, card="opening_card")
    controls.focus_descriptor = font_row
    view = controls.build_view_state(paused=False)
    assert view.focus_descriptor == font_row


def test_strip_solo_letter_sits_centred_in_its_box() -> None:
    from cleave.viz.material_icons import SOLO_GLYPH, is_letter_icon
    from cleave.viz.row_present_renderers import render_header_toggle

    assert is_letter_icon(SOLO_GLYPH)
    assert not is_letter_icon(VISIBILITY_OFF_GLYPH)
    surf = render_header_toggle(SOLO_GLYPH, color=(255, 255, 255), line_height=24)
    side = surf.get_width()
    rects = pygame.mask.from_surface(surf).get_bounding_rects()
    ink = rects[0].unionall(rects[1:])
    assert ink.h >= side * 0.4
    assert abs(ink.x - (side - ink.right)) <= 1
    assert abs(ink.y - (side - ink.bottom)) <= 1


def test_track_header_visibility_icon_color() -> None:
    line_height = 17
    enabled = render_glyph(
        VISIBILITY_GLYPH, color=palette().value, line_height=line_height
    )
    disabled = render_glyph(
        VISIBILITY_OFF_GLYPH, color=palette().disabled, line_height=line_height
    )
    assert enabled.get_width() > 0
    assert disabled.get_width() > 0
    assert enabled.get_at((enabled.get_width() // 2, line_height // 2))[:3] != (
        0,
        0,
        0,
    )
    assert disabled.get_at((disabled.get_width() // 2, line_height // 2))[:3] != (
        0,
        0,
        0,
    )


def test_transport_icons_render() -> None:
    s = render_transport_icons(color=(255, 255, 255), line_height=17, paused=False)
    assert s.get_width() > 0
    assert s.get_height() == 17
    assert pygame.mask.from_surface(s).count() > 50


def test_transport_icons_play_vs_pause() -> None:
    playing = render_transport_icons(color=(255, 255, 255), line_height=17, paused=False)
    paused = render_transport_icons(color=(255, 255, 255), line_height=17, paused=True)
    assert playing.get_width() == paused.get_width()

    w, h = playing.get_size()
    x0 = w // 3
    x1 = 2 * w // 3
    region_w = x1 - x0
    play_middle = pygame.Surface((region_w, h), pygame.SRCALPHA)
    pause_middle = pygame.Surface((region_w, h), pygame.SRCALPHA)
    play_middle.blit(playing, (0, 0), (x0, 0, region_w, h))
    pause_middle.blit(paused, (0, 0), (x0, 0, region_w, h))
    play_mask = pygame.mask.from_surface(play_middle)
    pause_mask = pygame.mask.from_surface(pause_middle)
    assert play_mask.count() > 0
    assert pause_mask.count() > 0
    overlap_px = play_mask.overlap_area(pause_mask, (0, 0))
    assert overlap_px < play_mask.count() or overlap_px < pause_mask.count()


def test_post_fx_fade_rows_step_window_edges() -> None:
    controls = make_controls(("layer_1",))
    pp = controls.session.post_fx
    view = controls.build_view_state(paused=False)

    fade_in_start = RowDescriptor(RowKind.POST_FX_FADE_IN_START)
    controls.focus_descriptor = _desc(view, fade_in_start)
    fin = pp.fade.fade_in
    start = fin.start
    _press_focused(controls, keydown(pygame.K_RIGHT))
    assert fin.start == start + 1.0
    view = controls.build_view_state(paused=False)
    assert view.post_fx.fade.fade_in.start == fin.start

    fade_in_end = RowDescriptor(RowKind.POST_FX_FADE_IN_END)
    controls.focus_descriptor = _desc(view, fade_in_end)
    end = fin.end
    _press_focused(controls, keydown(pygame.K_RIGHT))
    assert fin.end == end + 1.0
    view = controls.build_view_state(paused=False)
    assert view.post_fx.fade.fade_in.end == fin.end

    fade_out_start = RowDescriptor(RowKind.POST_FX_FADE_OUT_START)
    controls.focus_descriptor = _desc(view, fade_out_start)
    fout = pp.fade.fade_out
    fout_start = fout.start
    _press_focused(controls, keydown(pygame.K_RIGHT))
    assert fout.start == fout_start + 1.0
    view = controls.build_view_state(paused=False)
    assert view.post_fx.fade.fade_out.start == fout.start


def test_post_fx_fade_setters_clamp_and_cycle() -> None:
    controls = make_controls(("layer_1",))
    fade = controls.session.post_fx.fade
    controls.post_fx.set_fade_end("fade_in", 12.0)
    assert fade.fade_in.end == 12.0
    controls.post_fx.set_fade_start("fade_in", 20.0)
    assert fade.fade_in.start == 20.0
    assert fade.fade_in.end == 20.0
    controls.post_fx.set_fade_start("fade_in", -3.0)
    assert fade.fade_in.start == 0.0
    assert fade.fade_in.end == 20.0

    controls.post_fx.set_fade_end("fade_out", 5.0)
    assert fade.fade_out.end == 5.0
    assert fade.fade_out.start == 5.0
    controls.post_fx.set_fade_start("fade_out", 1.0)
    assert fade.fade_out.start == 5.0

    assert fade.fade_in.type == "smoothstep"
    controls.post_fx.step_fade_type("fade_in", delta=1)
    assert fade.fade_in.type == "ease_out_cubic"
    controls.post_fx.step_fade_type("fade_in", delta=-1)
    assert fade.fade_in.type == "smoothstep"


def test_stack_highlight_rolloff_mode_clamps_at_per_layer() -> None:
    controls = make_controls()
    controls.session.layout.highlight_rolloff.mode = "per_layer"

    controls.layout.step_highlight_rolloff_mode(forward=False)

    assert controls.session.layout.highlight_rolloff.mode == "per_layer"


def _focus_timeline_presets(controls: TuningControls) -> None:
    _focus_inspector_kind(controls, RowKind.TIMELINE_GENERATE)


def _focus_timeline_snap_clips(controls: TuningControls) -> None:
    _focus_inspector_kind(controls, RowKind.TIMELINE_SNAP_CLIPS)


def _open_timeline_snap_song_markers(controls: TuningControls) -> None:
    """Press the Song Markers page's title button."""
    controls.shell_focus.region = ShellRegion.INSPECTOR
    controls.shell_focus.selected_id = "timeline.song_markers"
    run_inspector_command(controls, "timeline.snap_to_markers")


def _focus_timeline_set_cut_type(controls: TuningControls) -> None:
    focus = controls.shell_focus
    focus.region = ShellRegion.INSPECTOR
    focus.selected_id = "timeline.clip_cuts"
    focus.inspector_cursor = None
    focus.inspector_command_id = "timeline.set_cut_type"


def _focus_timeline_bar_phase(controls: TuningControls) -> None:
    _focus_inspector_kind(controls, RowKind.TIMELINE_BAR_PHASE)


def _focus_timeline_bar_grid(controls: TuningControls) -> None:
    _focus_inspector_kind(controls, RowKind.TIMELINE_BAR_GRID)


def _confirm_snap_song_markers(
    controls: TuningControls,
    *,
    proximity_label: str = "5.0s",
    scope_label: str = "All Layers",
) -> None:
    _set_form_field(controls, "proximity", proximity_label)
    _set_form_field(controls, "layers", scope_label)
    choose_modal_option(controls, "Snap clips")


def _focus_timeline_bar_phase(controls: TuningControls) -> None:
    controls.session.timeline.panel_open = True
    _focus_inspector_kind(controls, RowKind.TIMELINE_BAR_PHASE)
    view = controls.build_view_state(paused=False)
    phase_row = RowDescriptor(RowKind.TIMELINE_BAR_PHASE)


def _focus_timeline_bar_grid(controls: TuningControls) -> None:
    controls.session.timeline.panel_open = True
    _focus_inspector_kind(controls, RowKind.TIMELINE_BAR_GRID)
    view = controls.build_view_state(paused=False)
    grid_row = RowDescriptor(RowKind.TIMELINE_BAR_GRID)


def _set_form_field(controls: TuningControls, label: str, option: str) -> None:
    modal_view = controls.modal_host.view_state()
    assert modal_view is not None
    for index, row in enumerate(modal_view.form_rows):
        if row.label == label:
            controls.modal_host.set_form_value(index, row.options.index(option))
            return
    raise AssertionError(f"no form field {label!r}")


def _snap_to(controls: TuningControls, target: str) -> None:
    _set_form_field(controls, "snap to", target)
    choose_modal_option(controls, "Snap clips")


def _set_cut_type(controls: TuningControls, cut: str, scope: str) -> None:
    _set_form_field(controls, "cut type", cut)
    _set_form_field(controls, "applies to", scope)
    choose_modal_option(controls, "Set cut type")


def test_generate_opens_a_form_seeded_from_the_session() -> None:
    controls = make_controls(("layer_1", "layer_2", "layer_3", "layer_4"))
    _focus_timeline_presets(controls)
    assert _press_focused(controls, keydown(pygame.K_RETURN)) is True
    modal_view = controls.modal_host.view_state()
    assert modal_view is not None
    assert modal_view.kind == ModalKind.FORM
    assert modal_view.options == ("Generate", "Cancel")
    assert modal_view.message == "Generate timeline"
    assert [
        (row.label, row.options[row.value]) for row in modal_view.form_rows
    ] == [
        ("mode", "stack"),
        ("preset switching", "timeline clip"),
        ("cut type", "all soft"),
        ("preset list", "new, shuffled from folder"),
        ("preset folder", "anywhere in the library"),
        ("density", "normal"),
        ("frame fill", "balanced"),
        ("opacity", "set to 100%"),
        ("snap to grid", "beats"),
    ]
    assert [row.heading for row in modal_view.form_rows] == [
        "Arrangement",
        "Switching",
        None,
        "Presets",
        None,
        "Layer density",
        None,
        None,
        "Clip timing",
    ]
    assert all(row.indented for row in modal_view.form_rows)


def test_generate_refill_defaults_to_a_new_shuffled_list() -> None:
    controls = make_controls(("layer_1",))
    _focus_timeline_presets(controls)
    assert _press_focused(controls, keydown(pygame.K_RETURN)) is True
    _set_form_field(controls, "preset switching", "timeline clip")
    modal_view = controls.modal_host.view_state()
    assert modal_view is not None
    refill = next(
        row for row in modal_view.form_rows if row.label == "preset list"
    )
    assert "use current list" not in refill.options
    assert refill.options[refill.value] == "new, shuffled from folder"


def test_generate_offers_the_current_list_only_when_a_layer_has_one() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    controls.session.layers["layer_2"].preset_list = [
        PresetListEntry(path="/project/presets/a.milk")
    ]
    _focus_timeline_presets(controls)
    _press_focused(controls, keydown(pygame.K_RETURN))
    _set_form_field(controls, "preset switching", "timeline clip")

    def rows() -> dict[str, tuple[tuple[str, ...], str]]:
        view = controls.modal_host.view_state()
        assert view is not None
        return {
            row.label: (tuple(row.options), row.options[row.value])
            for row in view.form_rows
        }

    view = controls.modal_host.view_state()
    assert view is not None
    kinds = {row.label: row.kind for row in view.form_rows}
    # Even two options are too long to sit side by side.
    assert kinds["preset folder"] is ChoiceKind.COMBO
    assert kinds["preset list"] is ChoiceKind.COMBO
    options, chosen = rows()["preset list"]
    assert options[-2:] == ("use current list", "use current list, top up from folder")
    assert chosen == "new, shuffled from folder"
    # No favourites, so no my favourites.
    assert rows()["preset folder"][0] == (
        "anywhere in the library",
        "current directory",
    )


def test_generate_says_when_the_preset_folder_changes_nothing() -> None:
    controls = make_controls(("layer_1",))
    controls.session.layers["layer_1"].preset_list = [
        PresetListEntry(path="/project/presets/a.milk")
    ]
    _focus_timeline_presets(controls)
    _press_focused(controls, keydown(pygame.K_RETURN))
    _set_form_field(controls, "preset switching", "timeline clip")
    _set_form_field(controls, "preset folder", "anywhere in the library")
    note = "No layer takes new presets from the preset folder"

    def info() -> str:
        view = controls.modal_host.view_state()
        assert view is not None
        return view.form_info or ""

    _set_form_field(controls, "preset list", "use current list")
    assert note in info()
    _set_form_field(controls, "preset list", "new, shuffled from folder")
    assert note not in info()
    _set_form_field(controls, "preset list", "use current list")
    _set_form_field(controls, "preset folder", "current directory")
    assert note not in info()


def test_generate_shows_preset_list_only_when_a_layer_uses_it() -> None:
    controls = make_controls(("layer_1",))
    controls.session.timeline.timeline_preset_switching = "keep"
    _focus_timeline_presets(controls)
    _press_focused(controls, keydown(pygame.K_RETURN))

    def labels() -> list[str]:
        return [row.label for row in controls.modal_host.view_state().form_rows]

    assert "preset list" not in labels()
    assert "preset folder" not in labels()
    _set_form_field(controls, "preset switching", "timeline clip")
    assert labels()[labels().index("cut type") + 1 :][:2] == ["preset list", "preset folder"]
    choose_modal_option(controls, "Cancel")

    layer = controls.session.layers["layer_1"]
    layer.preset_switching = "on"
    layer.preset_switching_trigger = "timeline"
    _press_focused(controls, keydown(pygame.K_RETURN))
    assert labels()[labels().index("cut type") + 1 :][:2] == ["preset list", "preset folder"]


def test_generate_names_the_cues_it_replaces_under_the_title() -> None:
    controls = make_controls(("layer_1",))
    controls.session.timeline.lanes["layer_1"] = TimelineLane(
        baseline=0.0, cues=[SlotCue(t=1.0, level=1.0)]
    )
    _focus_timeline_presets(controls)
    _press_focused(controls, keydown(pygame.K_RETURN))
    modal_view = controls.modal_host.view_state()
    assert modal_view is not None
    assert modal_view.form_info == (
        "Replaces 1 clip on the timeline\nTurns on soft cuts in Timeline > Clip Cuts\n"
        f"{SHIPPED_FAVOURITES_HINT}"
    )


def test_generate_says_when_it_will_centre_soft_fades() -> None:
    controls = make_controls(("layer_1",))
    line = "Turns on shift for crossfade for soft cuts"
    _focus_timeline_presets(controls)
    for crossfade in (False, True):
        controls.session.timeline.soft_cut_fades.crossfade = crossfade
        _press_focused(controls, keydown(pygame.K_RETURN))
        modal_view = controls.modal_host.view_state()
        assert modal_view is not None
        assert (line in (modal_view.form_info or "")) is not crossfade
        choose_modal_option(controls, "Cancel")


def test_generate_can_set_up_every_layer_for_its_plan() -> None:
    beats = tuple(float(i) for i in range(241))
    controls = make_controls(
        ("layer_1", "layer_2", "layer_3"),
        beat_times=beats,
        bar_times=beats[::4],
        duration_sec=240.0,
    )
    session = controls.session
    session.layers["layer_3"].locked = True
    before = {slot: (l.opacity_pct, l.preset_switching_trigger) for slot, l in session.layers.items()}
    _focus_timeline_presets(controls)
    _press_focused(controls, keydown(pygame.K_RETURN))
    _set_form_field(controls, "opacity", "set to 100%")
    _set_form_field(controls, "preset switching", "timeline clip")
    _set_form_field(controls, "cut type", "none")
    assert controls.modal_host.view_state().form_info == SHIPPED_FAVOURITES_HINT
    choose_modal_option(controls, "Generate")
    for slot in ("layer_1", "layer_2"):
        layer = session.layers[slot]
        assert layer.opacity_pct == 100
        assert layer.preset_switching_trigger == "timeline"
        assert layer.preset_switching == "on"
    # A locked layer is left as it was.
    locked = session.layers["layer_3"]
    assert (locked.opacity_pct, locked.preset_switching_trigger) == before["layer_3"]
    controls.edit_history.undo()
    assert {
        slot: (l.opacity_pct, l.preset_switching_trigger) for slot, l in session.layers.items()
    } == before


def _generate_with_switching(choice: str, slots=("layer_1", "layer_2", "layer_3")):
    beats = tuple(float(i) for i in range(241))
    controls = make_controls(
        slots, beat_times=beats, bar_times=beats[::4], duration_sec=240.0
    )
    _focus_timeline_presets(controls)
    _press_focused(controls, keydown(pygame.K_RETURN))
    return controls


def _recast_slots(controls: TuningControls) -> set[str]:
    return {
        slot
        for slot, lane in controls.session.timeline.lanes.items()
        if any(cue.recast for cue in lane.cues)
    }


def test_generate_lists_preset_switching_with_each_clip_first() -> None:
    controls = _generate_with_switching("timeline")
    rows = {row.label: row for row in controls.modal_host.view_state().form_rows}
    assert rows["preset switching"].options == (
        "timeline clip",
        "projectM",
        "timer",
        "keep current",
    )
    assert rows["opacity"].options == ("set to 100%", "keep current")


def test_generate_on_timers_gives_each_layer_whole_bars() -> None:
    controls = _generate_with_switching("timer")
    _set_form_field(controls, "preset switching", "timer")
    choose_modal_option(controls, "Generate")
    session = controls.session
    for slot in ("layer_1", "layer_2", "layer_3"):
        layer = session.layers[slot]
        assert (layer.preset_switching, layer.preset_switching_trigger) == ("on", "timer")
        # Bars here are 4 s long.
        assert (layer.preset_duration / 4.0).is_integer()
    assert len({session.layers[s].preset_duration for s in session.layers}) == 3
    # Timer layers do not follow clips, so no preset changes are planned.
    assert _recast_slots(controls) == set()


def test_generate_under_projectm_plans_no_preset_changes() -> None:
    controls = _generate_with_switching("projectm")
    _set_form_field(controls, "preset switching", "projectM")
    choose_modal_option(controls, "Generate")
    assert all(
        layer.preset_switching_trigger == "projectm"
        for layer in controls.session.layers.values()
    )
    assert _recast_slots(controls) == set()


def test_generate_keeping_switching_plans_changes_only_on_each_clip_layers() -> None:
    controls = _generate_with_switching("keep")
    session = controls.session
    for slot, trigger in (("layer_1", "timeline"), ("layer_2", "timer")):
        session.layers[slot].preset_switching = "on"
        session.layers[slot].preset_switching_trigger = trigger
    session.layers["layer_2"].preset_duration = 17.0
    _set_form_field(controls, "preset switching", "keep current")
    choose_modal_option(controls, "Generate")
    assert session.layers["layer_2"].preset_duration == 17.0
    assert _recast_slots(controls) == {"layer_1"}
    assert session.layers["layer_3"].preset_switching_trigger == "off"


def _place_before_generate(mode: str, *placed: str) -> TuningControls:
    beats = tuple(float(i) for i in range(241))
    controls = make_controls(
        ("layer_1", "layer_2", "layer_3", "layer_4"),
        beat_times=beats,
        bar_times=beats[::4],
        duration_sec=240.0,
    )
    controls.session.layout.mode = mode
    for slot in placed:
        controls.session.layers[slot].placed = True
    return controls


@pytest.mark.parametrize("mode", ["stack", "split"])
def test_generate_leaves_placed_layers_alone(mode: str) -> None:
    controls = _place_before_generate(mode, "layer_1", "layer_3")
    session = controls.session
    clips = TimelineLane(baseline=0.0, cues=[SlotCue(10.0, 0.7), SlotCue(20.0, 0.0)])
    session.timeline.lanes["layer_1"] = copy_lane(clips)
    # Reset to all off: no clips, so it comes back for the whole song.
    session.timeline.lanes["layer_3"] = TimelineLane(baseline=0.0, cues=[])
    for slot in ("layer_1", "layer_3"):
        session.layers[slot].opacity_pct = 40
    switching = session.layers["layer_1"].preset_switching_trigger
    _focus_timeline_presets(controls)
    _press_focused(controls, keydown(pygame.K_RETURN))
    assert "Leaves out layers 1 and 3 (placed)" in controls.modal_host.view_state().form_info
    _set_form_field(controls, "preset switching", "timer")
    choose_modal_option(controls, "Generate")
    lanes = session.timeline.lanes
    assert session.layout.mode == mode
    assert lanes["layer_1"] == clips
    assert (lanes["layer_3"].baseline, lanes["layer_3"].cues) == (1.0, [])
    assert lanes["layer_2"].cues and lanes["layer_4"].cues
    for slot in ("layer_1", "layer_3"):
        assert session.layers[slot].opacity_pct == 40
    assert session.layers["layer_1"].preset_switching_trigger == switching
    assert session.layers["layer_2"].preset_switching_trigger == "timer"


def test_generate_refuses_when_every_layer_is_placed() -> None:
    slots = ("layer_1", "layer_2", "layer_3", "layer_4")
    controls = _place_before_generate("stack", *slots)
    _focus_timeline_presets(controls)
    _press_focused(controls, keydown(pygame.K_RETURN))
    assert not controls.modal_host.active
    assert "Every layer is placed" in controls.notification_active().message


def test_generate_all_soft_makes_projectm_switches_blend() -> None:
    controls = _generate_with_switching("projectm")
    session = controls.session
    session.layers["layer_2"].soft_cut_duration = 5.0
    before = {
        slot: (l.hard_cut_enabled, l.soft_cut_duration)
        for slot, l in session.layers.items()
    }
    _set_form_field(controls, "preset switching", "projectM")
    _set_form_field(controls, "cut type", "all soft")
    choose_modal_option(controls, "Generate")
    fade_in = clip_fade_groups(session, "layer_1")[1].fade_in
    assert all(not l.hard_cut_enabled for l in session.layers.values())
    assert session.layers["layer_1"].soft_cut_duration == fade_in
    # A soft cut length already set is the user's own.
    assert session.layers["layer_2"].soft_cut_duration == 5.0
    controls.edit_history.undo()
    assert {
        slot: (l.hard_cut_enabled, l.soft_cut_duration)
        for slot, l in session.layers.items()
    } == before


def test_generate_all_hard_makes_projectm_switches_instant() -> None:
    controls = _generate_with_switching("projectm")
    session = controls.session
    for layer in session.layers.values():
        layer.hard_cut_enabled = False
        layer.soft_cut_duration = 3.0
    _set_form_field(controls, "preset switching", "projectM")
    _set_form_field(controls, "cut type", "all hard")
    choose_modal_option(controls, "Generate")
    assert all(
        (l.hard_cut_enabled, l.soft_cut_duration) == (True, 0.0)
        for l in session.layers.values()
    )


def test_generate_all_soft_blends_touching_each_clip_presets() -> None:
    controls = _generate_with_switching("timeline")
    _set_form_field(controls, "cut type", "all soft")
    choose_modal_option(controls, "Generate")
    fade_in = clip_fade_groups(controls.session, "layer_1")[1].fade_in
    assert all(
        l.soft_cut_duration == fade_in for l in controls.session.layers.values()
    )


def test_generate_mostly_soft_keeps_projectm_hard_cuts() -> None:
    controls = _generate_with_switching("projectm")
    session = controls.session
    for layer in session.layers.values():
        layer.hard_cut_enabled = False
    _set_form_field(controls, "preset switching", "projectM")
    _set_form_field(controls, "cut type", "mostly soft")
    choose_modal_option(controls, "Generate")
    fade_in = clip_fade_groups(session, "layer_1")[1].fade_in
    assert all(
        (l.hard_cut_enabled, l.soft_cut_duration) == (True, fade_in)
        for l in session.layers.values()
    )


def test_generate_by_song_marker_makes_projectm_switches_blend() -> None:
    controls = _generate_with_switching("projectm")
    session = controls.session
    session.song_markers.times = [30.0, 90.0]
    choose_modal_option(controls, "Cancel")
    for layer in session.layers.values():
        layer.hard_cut_enabled = True
    _press_focused(controls, keydown(pygame.K_RETURN))
    _set_form_field(controls, "preset switching", "projectM")
    _set_form_field(controls, "cut type", "by song marker")
    choose_modal_option(controls, "Generate")
    fade_in = clip_fade_groups(session, "layer_1")[1].fade_in
    assert all(
        (l.hard_cut_enabled, l.soft_cut_duration) == (False, fade_in)
        for l in session.layers.values()
    )


def test_generate_offers_by_song_marker_only_with_song_markers() -> None:
    controls = _generate_with_switching("timeline")
    rows = {row.label: row for row in controls.modal_host.view_state().form_rows}
    assert rows["cut type"].options == ("none", "all soft", "mostly soft", "all hard")
    choose_modal_option(controls, "Cancel")
    controls.session.song_markers.times = [30.0, 90.0]
    _press_focused(controls, keydown(pygame.K_RETURN))
    rows = {row.label: row for row in controls.modal_host.view_state().form_rows}
    assert rows["cut type"].options == (
        "none",
        "all soft",
        "by song marker",
        "mostly soft",
        "all hard",
    )


def test_generate_without_song_markers_starts_by_song_marker_on_mostly_soft() -> None:
    controls = _generate_with_switching("timeline")
    choose_modal_option(controls, "Cancel")
    controls.session.timeline.timeline_preset_timeline_cuts = "by song marker"
    _press_focused(controls, keydown(pygame.K_RETURN))
    choose_modal_option(controls, "Generate")
    assert controls.session.timeline.timeline_preset_timeline_cuts == "mostly soft"


def test_generate_cut_type_sets_timer_soft_cut_length() -> None:
    controls = _generate_with_switching("timer")
    session = controls.session
    _set_form_field(controls, "preset switching", "timer")
    _set_form_field(controls, "cut type", "all soft")
    choose_modal_option(controls, "Generate")
    fade_in = clip_fade_groups(session, "layer_1")[1].fade_in
    assert all(l.soft_cut_duration == fade_in for l in session.layers.values())
    _press_focused(controls, keydown(pygame.K_RETURN))
    _set_form_field(controls, "preset switching", "timer")
    _set_form_field(controls, "cut type", "all hard")
    choose_modal_option(controls, "Generate")
    assert all(l.soft_cut_duration == 0.0 for l in session.layers.values())


def test_generate_undo_restores_timer_lengths() -> None:
    controls = _generate_with_switching("timer")
    session = controls.session
    before = {slot: l.preset_duration for slot, l in session.layers.items()}
    _set_form_field(controls, "preset switching", "timer")
    choose_modal_option(controls, "Generate")
    assert {slot: l.preset_duration for slot, l in session.layers.items()} != before
    controls.edit_history.undo()
    assert {slot: l.preset_duration for slot, l in session.layers.items()} == before


def test_generate_keeps_and_loops_an_each_clip_layers_list(tmp_path: Path) -> None:
    from cleave.viz.clip_presets import clip_preset_list

    beats = tuple(float(i) for i in range(241))
    controls = make_controls(
        ("layer_1",),
        beat_times=beats,
        bar_times=beats[::4],
        duration_sec=240.0,
        project_dir=tmp_path,
    )
    layer = controls.session.layers["layer_1"]
    layer.preset_switching = "on"
    layer.preset_switching_trigger = "timeline"
    layer.preset_list = entries("a.milk", "b.milk")
    curated = list(layer.preset_list)
    _focus_timeline_presets(controls)
    _press_focused(controls, keydown(pygame.K_RETURN))
    _set_form_field(controls, "preset list", "use current list")
    choose_modal_option(controls, "Generate")
    held = clip_preset_list(controls.session, "layer_1", 240.0)
    assert len(held) > 2
    assert held == [curated[i % 2] for i in range(len(held))]
    assert layer.preset_list == held


def test_generate_hides_character_in_split_mode() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    _focus_timeline_presets(controls)
    _press_focused(controls, keydown(pygame.K_RETURN))
    _set_form_field(controls, "mode", "split")
    modal_view = controls.modal_host.view_state()
    assert modal_view is not None
    labels = [row.label for row in modal_view.form_rows]
    assert "character" not in labels
    assert modal_view.form_rows[0].heading == "Arrangement"


def test_generate_shows_split_options_only_in_split_mode() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    _focus_timeline_presets(controls)
    _press_focused(controls, keydown(pygame.K_RETURN))

    def labels() -> list[str]:
        modal_view = controls.modal_host.view_state()
        assert modal_view is not None
        return [row.label for row in modal_view.form_rows]

    mask_fields = {"pattern", "layer changes"}
    assert not mask_fields & set(labels())
    assert "opacity" in labels()
    _set_form_field(controls, "mode", "split")
    assert mask_fields <= set(labels())
    # Opacity and frame fill apply only to stacked layers.
    assert not {"opacity", "frame fill"} & set(labels())
    _set_form_field(controls, "pattern", "plasma")
    _set_form_field(controls, "layer changes", "fewer")
    choose_modal_option(controls, "Generate")
    tl = controls.session.timeline
    assert tl.timeline_preset_mask_pattern == "plasma"
    assert tl.timeline_preset_mask_changes == "fewer"


def test_generate_offers_frame_fill_for_shuffled_presets_and_keeps_the_choice() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    _focus_timeline_presets(controls)
    _press_focused(controls, keydown(pygame.K_RETURN))

    def shown() -> dict[str, str]:
        modal_view = controls.modal_host.view_state()
        assert modal_view is not None
        return {row.label: row.options[row.value] for row in modal_view.form_rows}

    _set_form_field(controls, "frame fill", "airy")
    _set_form_field(controls, "preset list", "new, in order from folder")
    assert "frame fill" not in shown()
    _set_form_field(controls, "preset list", "new, shuffled from folder")
    assert shown()["frame fill"] == "airy"
    choose_modal_option(controls, "Generate")
    assert controls.session.timeline.timeline_preset_frame_fill == "airy"
    _focus_timeline_presets(controls)
    _press_focused(controls, keydown(pygame.K_RETURN))
    assert shown()["frame fill"] == "airy"


def test_generate_writes_values_only_on_confirm() -> None:
    controls = make_controls(
        ("layer_1",),
        beat_times=tuple(float(i) for i in range(241)),
        bar_times=tuple(float(i) for i in range(0, 241, 4)),
    )
    tl = controls.session.timeline
    _focus_timeline_presets(controls)
    _press_focused(controls, keydown(pygame.K_RETURN))
    _set_form_field(controls, "snap to grid", "bars")
    _set_form_field(controls, "cut type", "all hard")
    assert tl.timeline_preset_cue_snap == "beats"
    choose_modal_option(controls, "Cancel")
    assert tl.timeline_preset_cue_snap == "beats"
    assert tl.timeline_preset_timeline_cuts == "all soft"

    _press_focused(controls, keydown(pygame.K_RETURN))
    _set_form_field(controls, "snap to grid", "bars")
    _set_form_field(controls, "cut type", "all hard")
    choose_modal_option(controls, "Generate")
    assert tl.timeline_preset_cue_snap == "bars"
    assert tl.timeline_preset_timeline_cuts == "all hard"


def test_timeline_presets_cuts_none_keeps_cut_none() -> None:
    beats = tuple(float(i) for i in range(241))
    bars = tuple(float(i) for i in range(0, 241, 4))
    controls = make_controls(
        ("layer_1", "layer_2"),
        beat_times=beats,
        bar_times=bars,
    )
    controls.session.timeline.timeline_preset_timeline_cuts = "none"
    _focus_timeline_presets(controls)
    _confirm_timeline_preset(controls)
    assert not controls.modal_host.active
    for lane in controls.session.timeline.lanes.values():
        assert all(cue.cut == "none" for cue in lane.cues)


def test_timeline_presets_by_song_marker_cuts_assign_soft_or_hard() -> None:
    beats = tuple(float(i) for i in range(241))
    bars = tuple(float(i) for i in range(0, 241, 4))
    controls = make_controls(
        ("layer_1", "layer_2", "layer_3", "layer_4"),
        beat_times=beats,
        bar_times=bars,
        duration_sec=240.0,
    )
    controls.session.song_markers.times = [30.0, 90.0, 150.0]
    controls.session.timeline.timeline_preset_timeline_cuts = "by song marker"
    _focus_timeline_presets(controls)
    _confirm_timeline_preset(controls)
    assert not controls.modal_host.active
    cuts = {
        cue.cut
        for lane in controls.session.timeline.lanes.values()
        for cue in lane.cues
    }
    assert cuts
    assert cuts <= {"soft", "hard"}
    assert "soft" in cuts


def test_timeline_presets_mostly_soft_cuts_hard_on_phrase_starts() -> None:
    beats = tuple(float(i) for i in range(241))
    bars = tuple(float(i) for i in range(0, 241, 4))
    controls = make_controls(
        ("layer_1", "layer_2", "layer_3", "layer_4"),
        beat_times=beats,
        bar_times=bars,
        duration_sec=240.0,
    )
    tl = controls.session.timeline
    tl.timeline_preset_timeline_cuts = "mostly soft"
    tl.hard_cut_fades.enabled = False
    tl.soft_cut_fades.enabled = False
    _focus_timeline_presets(controls)
    _confirm_timeline_preset(controls)
    # No song markers: one plain section, a phrase every eight 4 s bars.
    phrases = {float(t) for t in range(0, 240, 32)}
    cues = [cue for lane in tl.lanes.values() for cue in lane.cues]
    assert {cue.cut for cue in cues} == {"soft", "hard"}
    assert all((cue.cut == "hard") == (cue.t in phrases) for cue in cues)
    assert tl.hard_cut_fades.enabled is True
    assert tl.soft_cut_fades.enabled is True


def _as_level(value):
    if value is None:
        return None
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    return float(value)


def _lane(
    baseline,
    *transitions,
) -> TimelineLane:
    base = _as_level(baseline)
    cues = [SlotCue(t=t, level=float(_as_level(level))) for t, level in transitions]
    return TimelineLane(baseline=base, cues=canonicalize(base, cues))


def _confirm_timeline_preset(controls: TuningControls) -> None:
    _press_focused(controls, keydown(pygame.K_RETURN))
    choose_modal_option(controls, "Generate")


def test_timeline_presets_clear_and_apply() -> None:
    beats = tuple(float(i) for i in range(241))
    bars = tuple(float(i) for i in range(0, 241, 4))
    controls = make_controls(
        ("layer_1", "layer_2", "layer_3", "layer_4"),
        beat_times=beats,
        bar_times=bars,
    )
    prior = {
        "layer_1": _lane(True, (1.0, False)),
        "layer_2": _lane(True, (2.0, True)),
    }
    controls.session.timeline.lanes = dict(prior)
    controls.session.timeline.enabled = False
    controls.session.timeline.recording = True
    controls.session.timeline.armed_slots.add("layer_1")
    _focus_timeline_presets(controls)
    _confirm_timeline_preset(controls)
    assert not controls.modal_host.active
    assert controls.session.timeline.enabled is True
    assert controls.session.timeline.recording is False
    assert not controls.session.timeline.armed_slots
    lanes = controls.session.timeline.lanes
    assert lanes
    assert lanes != prior
    assert set(lanes) == set(controls.session.layer_z_order)
    assert all(lane.baseline is not None for lane in lanes.values())
    assert any(
        lane_level_at(lane, 0.0, inherit=0.0) > 0.0 for lane in lanes.values()
    )


def test_timeline_presets_apply_with_the_timeline_off() -> None:
    beats = tuple(float(i) for i in range(241))
    bars = tuple(float(i) for i in range(0, 241, 4))
    controls = make_controls(
        ("layer_1", "layer_2"),
        beat_times=beats,
        bar_times=bars,
    )
    controls.session.timeline.lanes = {"layer_1": _lane(True, (5.0, False))}
    controls.session.timeline.enabled = False
    _focus_timeline_presets(controls)
    _confirm_timeline_preset(controls)
    assert not controls.modal_host.active
    assert controls.session.timeline.enabled is True
    lanes = controls.session.timeline.lanes
    assert lanes
    assert set(lanes) == {"layer_1", "layer_2"}
    assert all(lane.baseline is not None for lane in lanes.values())


@pytest.mark.parametrize("stage", ["build", "repopulate"])
def test_failed_generate_keeps_the_session_and_the_timeline(
    stage: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    beats = tuple(float(i) for i in range(241))
    controls = make_controls(
        ("layer_1", "layer_2"),
        beat_times=beats,
        bar_times=beats[::4],
        duration_sec=240.0,
    )
    tl = controls.session.timeline
    tl.lanes = {
        "layer_1": _lane(True, (1.0, False)),
        "layer_2": _lane(False, (2.0, True)),
    }
    prior = copy.deepcopy(tl.lanes)
    tl.armed_slots.add("layer_1")
    enabled = tl.enabled

    def fail(*_args, **_kwargs):
        raise ValueError("no bars here")

    if stage == "build":
        monkeypatch.setattr(
            "cleave.viz.timeline_preset_controls.compose_stack_timeline", fail
        )
    else:
        monkeypatch.setattr(controls._timeline_presets, "_on_repopulate", fail)
    _focus_timeline_presets(controls)
    _confirm_timeline_preset(controls)

    assert not controls.modal_host.active
    assert tl.lanes == prior
    assert tl.enabled == enabled
    assert not controls.edit_history.can_undo
    assert not controls.edit_history.pending
    if stage == "build":
        assert tl.armed_slots == {"layer_1"}
    view = controls.build_view_state(paused=False)
    assert view.notification_message == (
        "Generate timeline failed, timeline unchanged: ValueError: no bars here"
    )
    assert "Traceback" in capsys.readouterr().err

    monkeypatch.undo()
    if stage == "build":
        _focus_timeline_presets(controls)
        _confirm_timeline_preset(controls)
        assert tl.lanes != prior
        assert controls.edit_history.can_undo


def test_timeline_presets_generate_with_a_typed_marker() -> None:
    from cleave.song_markers import SongMarker

    beats = tuple(float(i) for i in range(241))
    bars = tuple(float(i) for i in range(0, 241, 4))
    controls = make_controls(
        ("layer_1", "layer_2", "layer_3", "layer_4"),
        beat_times=beats,
        bar_times=bars,
        duration_sec=240.0,
    )
    controls.session.song_markers.markers = [
        SongMarker(30.0),
        SongMarker(90.0),
        SongMarker(150.0),
        SongMarker(200.0, "build"),
    ]
    _focus_timeline_presets(controls)
    _confirm_timeline_preset(controls)
    assert not controls.modal_host.active
    view = controls.build_view_state(paused=False)
    assert view.notification_message == "Generated timeline without audio analysis"


def test_timeline_presets_generate_with_plain_markers() -> None:
    beats = tuple(float(i) for i in range(241))
    bars = tuple(float(i) for i in range(0, 241, 4))
    controls = make_controls(
        ("layer_1", "layer_2"),
        beat_times=beats,
        bar_times=bars,
        duration_sec=240.0,
    )
    controls.session.song_markers.times = [30.0, 90.0, 150.0, 200.0]
    _focus_timeline_presets(controls)
    _confirm_timeline_preset(controls)
    assert not controls.modal_host.active
    view = controls.build_view_state(paused=False)
    assert view.notification_message == "Generated timeline without audio analysis"


def _focus_timeline_reset(controls: TuningControls) -> None:
    _focus_inspector_kind(controls, RowKind.TIMELINE_RESET)


def test_timeline_reset_enter_opens_choice_modal() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    _focus_timeline_reset(controls)
    assert _press_focused(controls, keydown(pygame.K_RETURN)) is True
    modal_view = controls.modal_host.view_state()
    assert modal_view is not None
    assert modal_view.kind == ModalKind.FORM
    assert modal_view.options == ("Reset timeline", "Cancel")
    assert modal_view.option_roles[0] is ButtonRole.DANGER
    assert modal_view.focus_index == 1
    assert "reset" in modal_view.message.lower()
    assert modal_view.body is None
    assert modal_view.form_info == "Removes 0 clips"


def test_timeline_reset_all_off() -> None:
    controls = make_controls(("layer_1", "layer_2", "layer_3"))
    controls.session.timeline.lanes = {
        "layer_1": _lane(True, (1.0, False)),
        "layer_2": _lane(False, (2.0, True)),
    }
    controls.session.timeline.enabled = False
    controls.session.timeline.recording = True
    controls.session.timeline.armed_slots.add("layer_1")
    _focus_timeline_reset(controls)
    _press_focused(controls, keydown(pygame.K_RETURN))
    _set_form_field(controls, "layers after reset", "off")
    choose_modal_option(controls, "Reset timeline")
    assert not controls.modal_host.active
    assert controls.session.timeline.enabled is True
    assert controls.session.timeline.recording is False
    assert not controls.session.timeline.armed_slots
    lanes = controls.session.timeline.lanes
    assert set(lanes) == {"layer_1", "layer_2", "layer_3"}
    assert all(lane.baseline == 0.0 and lane.cues == [] for lane in lanes.values())
    view = controls.build_view_state(paused=False)
    assert view.notification_message == "Reset timeline: all layers off"


def test_timeline_reset_opens_on_the_last_layers_choice() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    _focus_timeline_reset(controls)
    _press_focused(controls, keydown(pygame.K_RETURN))
    first = controls.modal_host.view_state().form_rows[0]
    other = next(o for i, o in enumerate(first.options) if i != first.value)
    _set_form_field(controls, "layers after reset", other)
    choose_modal_option(controls, "Reset timeline")
    _focus_timeline_reset(controls)
    _press_focused(controls, keydown(pygame.K_RETURN))
    row = controls.modal_host.view_state().form_rows[0]
    assert row.options[row.value] == other


def test_timeline_reset_all_on() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    controls.session.timeline.lanes = {
        "layer_1": _lane(False, (3.0, True)),
    }
    controls.session.timeline.enabled = False
    _focus_timeline_reset(controls)
    _press_focused(controls, keydown(pygame.K_RETURN))
    _set_form_field(controls, "layers after reset", "on")
    choose_modal_option(controls, "Reset timeline")
    assert not controls.modal_host.active
    assert controls.session.timeline.enabled is True
    lanes = controls.session.timeline.lanes
    assert set(lanes) == {"layer_1", "layer_2"}
    assert all(lane.baseline == 1.0 and lane.cues == [] for lane in lanes.values())
    view = controls.build_view_state(paused=False)
    assert view.notification_message == "Reset timeline: all layers on"


def test_timeline_presets_refuse_without_bars() -> None:
    controls = make_controls(
        ("layer_1", "layer_2"),
        beat_times=(0.0, 1.0),
        bar_times=(),
    )
    prior = {
        "layer_1": _lane(True, (3.0, True)),
        "layer_2": _lane(True, (3.0, False)),
    }
    controls.session.timeline.lanes = dict(prior)
    _focus_timeline_presets(controls)
    _confirm_timeline_preset(controls)
    assert not controls.modal_host.active
    assert controls.session.timeline.lanes == prior
    view = controls.build_view_state(paused=False)
    assert view.notification_message == "No bars available; re-run separate"


def test_timeline_presets_passes_signals_to_builder() -> None:
    from cleave.signals import Signals
    import numpy as np

    beats = tuple(float(i) for i in range(241))
    bars = tuple(float(i) for i in range(0, 241, 4))
    n = 100
    ones = np.ones(n, dtype=np.float64)
    signals = Signals(
        sample_rate_hz=100.0,
        duration_sec=1.0,
        path=Path("."),
        stems={
            "drums": {"onset_strength": ones},
            "bass": {"rms": ones, "sub_bass": ones, "mid_bass": ones},
            "vocals": {"rms": ones, "pitch_hz": ones},
            "other": {"spectral_centroid": ones, "rms": ones},
            "full_mix": {"onset_strength": ones, "rms": ones},
        },
    )
    controls = make_controls(
        ("layer_1", "layer_2", "layer_3", "layer_4"),
        beat_times=beats,
        bar_times=bars,
        signals=signals,
    )
    captured: dict = {}

    def _fake_builder(slots, duration_sec, rng, **kwargs):
        captured["kwargs"] = kwargs
        return {slot: TimelineLane(baseline=1.0, cues=[]) for slot in slots}

    with patch(
        "cleave.viz.timeline_preset_controls.compose_stack_timeline",
        side_effect=_fake_builder,
    ):
        _focus_timeline_presets(controls)
        _confirm_timeline_preset(controls)
    assert captured["kwargs"]["signals"] is signals
    assert captured["kwargs"]["slot_stems"] == {
        "layer_1": "drums",
        "layer_2": "bass",
        "layer_3": "vocals",
        "layer_4": "other",
    }
    view = controls.build_view_state(paused=False)
    assert view.notification_message == "Generated timeline"


def test_timeline_presets_says_when_there_are_no_signals() -> None:
    beats = tuple(float(i) for i in range(241))
    bars = tuple(float(i) for i in range(0, 241, 4))
    controls = make_controls(
        ("layer_1", "layer_2"),
        beat_times=beats,
        bar_times=bars,
        signals=None,
    )
    captured: dict = {}

    def _fake_builder(slots, duration_sec, rng, **kwargs):
        captured["kwargs"] = kwargs
        return {slot: TimelineLane(baseline=1.0, cues=[]) for slot in slots}

    with patch(
        "cleave.viz.timeline_preset_controls.compose_stack_timeline",
        side_effect=_fake_builder,
    ):
        _focus_timeline_presets(controls)
        _confirm_timeline_preset(controls)
    assert captured["kwargs"]["signals"] is None
    assert controls.session.timeline.enabled is True
    assert set(controls.session.timeline.lanes) == {"layer_1", "layer_2"}
    view = controls.build_view_state(paused=False)
    assert view.notification_message == "Generated timeline without audio analysis"


def test_timeline_presets_cancel_and_escape_leave_unchanged() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    prior = {
        "layer_1": _lane(True, (3.0, True)),
        "layer_2": _lane(True, (3.0, False)),
    }
    controls.session.timeline.lanes = dict(prior)
    controls.session.timeline.enabled = False

    _focus_timeline_presets(controls)
    _press_focused(controls, keydown(pygame.K_RETURN))
    choose_modal_option(controls, "Cancel")
    assert not controls.modal_host.active
    assert controls.session.timeline.lanes == prior
    assert controls.session.timeline.enabled is False

    _focus_timeline_presets(controls)
    _press_focused(controls, keydown(pygame.K_RETURN))
    controls.handle_modal_keydown(keydown(pygame.K_ESCAPE))
    assert not controls.modal_host.active
    assert controls.session.timeline.lanes == prior
    assert controls.session.timeline.enabled is False


def test_timeline_snap_clips_opens_a_form() -> None:
    controls = make_controls(
        ("layer_1",),
        beat_times=(0.0, 1.0, 2.0),
        bar_times=(0.0, 4.0),
    )
    controls.session.timeline.lanes = {
        "layer_1": _lane(None, (0.4, True)),
    }
    _focus_timeline_snap_clips(controls)
    assert _press_focused(controls, keydown(pygame.K_RETURN)) is True
    modal_view = controls.modal_host.view_state()
    assert modal_view is not None
    assert modal_view.kind == ModalKind.FORM
    assert modal_view.options == ("Snap clips", "Cancel")
    assert modal_view.message == "Snap clips"
    assert [row.label for row in modal_view.form_rows] == ["snap to"]
    assert modal_view.form_rows[0].options == ("beats", "bars")
    assert modal_view.form_info == "Moves 1 of 1 clip edges"


def test_timeline_snap_beats_mutates_cues() -> None:
    controls = make_controls(
        ("layer_1", "layer_2"),
        beat_times=(0.0, 1.0, 2.0),
    )
    controls.session.timeline.lanes = {
        "layer_1": _lane(None, (0.4, True)),
        "layer_2": _lane(None, (1.6, False)),
    }
    _focus_timeline_snap_clips(controls)
    _press_focused(controls, keydown(pygame.K_RETURN))
    _snap_to(controls, "beats")
    assert not controls.modal_host.active
    assert controls.session.timeline.lanes["layer_1"].cues == [
        SlotCue(t=0.0, level=1.0),
    ]
    assert controls.session.timeline.lanes["layer_2"].cues == [
        SlotCue(t=2.0, level=0.0),
    ]
    view = controls.build_view_state(paused=False)
    assert view.notification_message == "Snapped timeline clips to beats"


def test_timeline_snap_bars_mutates_cues() -> None:
    controls = make_controls(
        ("layer_1", "layer_2"),
        beat_times=(0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0),
        bar_times=(0.0, 4.0),
    )
    controls.session.timeline.lanes = {
        "layer_1": _lane(None, (0.4, True)),
        "layer_2": _lane(None, (3.6, False)),
    }
    _focus_timeline_snap_clips(controls)
    _press_focused(controls, keydown(pygame.K_RETURN))
    _snap_to(controls, "bars")
    assert not controls.modal_host.active
    assert controls.session.timeline.lanes["layer_1"].cues == [
        SlotCue(t=0.0, level=1.0),
    ]
    assert controls.session.timeline.lanes["layer_2"].cues == [
        SlotCue(t=4.0, level=0.0),
    ]
    view = controls.build_view_state(paused=False)
    assert view.notification_message == "Snapped timeline clips to bars"


def test_timeline_snap_bars_follows_bar_phase() -> None:
    controls = make_controls(
        ("layer_1", "layer_2"),
        beat_times=tuple(float(i) for i in range(12)),
        bar_times=(0.0, 4.0, 8.0),
    )
    # Shifted bars are 1, 5, 9, so one cue is already on the grid.
    controls.session.timeline.bar_phase_offset = 1
    controls.session.timeline.lanes = {
        "layer_1": _lane(None, (1.0, True), (4.4, False)),
        "layer_2": _lane(None, (8.4, True)),
    }
    _focus_timeline_snap_clips(controls)
    _press_focused(controls, keydown(pygame.K_RETURN))
    _set_form_field(controls, "snap to", "bars")
    modal_view = controls.modal_host.view_state()
    assert modal_view is not None
    assert modal_view.form_info == "Moves 2 of 3 clip edges"
    _snap_to(controls, "bars")
    assert controls.session.timeline.lanes["layer_1"].cues == [
        SlotCue(t=1.0, level=1.0),
        SlotCue(t=5.0, level=0.0),
    ]
    assert controls.session.timeline.lanes["layer_2"].cues == [
        SlotCue(t=9.0, level=1.0),
    ]


def test_timeline_snap_bars_with_bar_phase_past_last_beat() -> None:
    controls = make_controls(
        ("layer_1",),
        beat_times=(0.0, 1.0, 2.0),
        bar_times=(0.0, 2.0),
    )
    # Both bars clamp to the last beat.
    controls.session.timeline.bar_phase_offset = 3
    controls.session.timeline.lanes = {
        "layer_1": _lane(None, (0.4, True)),
    }
    _focus_timeline_snap_clips(controls)
    _press_focused(controls, keydown(pygame.K_RETURN))
    _snap_to(controls, "bars")
    assert controls.session.timeline.lanes["layer_1"].cues == [
        SlotCue(t=2.0, level=1.0),
    ]


def test_timeline_snap_beats_recording_blocks() -> None:
    controls = make_controls(
        ("layer_1",),
        beat_times=(0.0, 1.0),
    )
    prior = {"layer_1": _lane(None, (0.4, True))}
    controls.session.timeline.lanes = dict(prior)
    controls.session.timeline.recording = True
    _focus_timeline_snap_clips(controls)
    assert _press_focused(controls, keydown(pygame.K_RETURN)) is True
    assert not controls.modal_host.active
    assert controls.session.timeline.lanes == prior
    view = controls.build_view_state(paused=False)
    assert view.notification_message is None


def test_timeline_snap_beats_no_cues_notifies() -> None:
    controls = make_controls(
        ("layer_1",),
        beat_times=(0.0, 1.0),
    )
    controls.session.timeline.lanes = {}
    _focus_timeline_snap_clips(controls)
    assert _press_focused(controls, keydown(pygame.K_RETURN)) is True
    assert not controls.modal_host.active
    view = controls.build_view_state(paused=False)
    assert view.notification_message == "No timeline clips to snap"


def test_timeline_bar_phase_right_nudges_cues_and_offset() -> None:
    controls = make_controls(
        ("layer_1", "layer_2"),
        beat_times=(0.0, 1.0, 2.0, 3.0, 4.0, 5.0),
        bar_times=(0.0, 4.0),
    )
    controls.session.timeline.lanes = {
        "layer_1": _lane(None, (0.0, True)),
        "layer_2": _lane(None, (4.0, False)),
    }
    assert controls.session.timeline.bar_phase_offset == 0
    _focus_timeline_bar_phase(controls)
    assert _press_focused(controls, keydown(pygame.K_RIGHT)) is True
    assert controls.session.timeline.bar_phase_offset == 1
    assert controls.session.timeline.lanes["layer_1"].cues == [
        SlotCue(t=1.0, level=1.0),
    ]
    assert controls.session.timeline.lanes["layer_2"].cues == [
        SlotCue(t=5.0, level=0.0),
    ]
    view = controls.build_view_state(paused=False)
    assert view.notification_message == "Bar phase +1"
    phase_row = RowDescriptor(RowKind.TIMELINE_BAR_PHASE)
    assert "+1" in _row_text(view, phase_row)


def test_timeline_bar_grid_right_shows_left_hides() -> None:
    controls = make_controls(("layer_1",))
    assert controls.session.timeline.show_bar_grid is False
    _focus_timeline_bar_grid(controls)
    view = controls.build_view_state(paused=False)
    grid_row = RowDescriptor(RowKind.TIMELINE_BAR_GRID)
    assert "hide" in _row_text(view, grid_row)

    assert _press_focused(controls, keydown(pygame.K_RIGHT)) is True
    assert controls.session.timeline.show_bar_grid is True
    view = controls.build_view_state(paused=False)
    grid_row = RowDescriptor(RowKind.TIMELINE_BAR_GRID)
    assert "show" in _row_text(view, grid_row)

    assert _press_focused(controls, keydown(pygame.K_LEFT)) is True
    assert controls.session.timeline.show_bar_grid is False
    view = controls.build_view_state(paused=False)
    grid_row = RowDescriptor(RowKind.TIMELINE_BAR_GRID)
    assert "hide" in _row_text(view, grid_row)


def test_timeline_preset_names_left_hides_right_shows() -> None:
    controls = make_controls(("layer_1",))
    _focus_inspector_kind(controls, RowKind.TIMELINE_PRESET_NAMES)
    row = RowDescriptor(RowKind.TIMELINE_PRESET_NAMES)
    assert "show" in _row_text(controls.build_view_state(paused=False), row)

    assert _press_focused(controls, keydown(pygame.K_LEFT)) is True
    assert controls.session.timeline.show_preset_names is False
    assert "hide" in _row_text(controls.build_view_state(paused=False), row)

    assert _press_focused(controls, keydown(pygame.K_RIGHT)) is True
    assert controls.session.timeline.show_preset_names is True


def test_timeline_bar_phase_left_wraps_offset() -> None:
    controls = make_controls(
        ("layer_1",),
        beat_times=(0.0, 1.0, 2.0, 3.0),
        bar_times=(0.0,),
    )
    controls.session.timeline.lanes = {
        "layer_1": _lane(None, (1.0, True)),
    }
    _focus_timeline_bar_phase(controls)
    assert _press_focused(controls, keydown(pygame.K_LEFT)) is True
    assert controls.session.timeline.bar_phase_offset == 3
    assert controls.session.timeline.lanes["layer_1"].cues == [
        SlotCue(t=0.0, level=1.0),
    ]
    view = controls.build_view_state(paused=False)
    assert view.notification_message == "Bar phase +3"


def test_timeline_bar_phase_nudges_without_clips() -> None:
    controls = make_controls(
        ("layer_1",),
        beat_times=(0.0, 1.0, 2.0, 3.0),
        bar_times=(0.0,),
    )
    controls.session.timeline.lanes = {"layer_1": _lane(None)}
    _focus_timeline_bar_phase(controls)
    assert _press_focused(controls, keydown(pygame.K_RIGHT)) is True
    assert controls.session.timeline.bar_phase_offset == 1
    assert controls.session.timeline.lanes["layer_1"].cues == []
    view = controls.build_view_state(paused=False)
    assert view.notification_message == "Bar phase +1"


def test_timeline_bar_phase_undo_and_redo_restore_clips_and_offset() -> None:
    controls = make_controls(
        ("layer_1",),
        beat_times=(0.0, 1.0, 2.0, 3.0),
        bar_times=(0.0,),
    )
    tl = controls.session.timeline
    tl.lanes = {"layer_1": _lane(None, (1.0, True))}
    _focus_timeline_bar_phase(controls)
    _press_focused(controls, keydown(pygame.K_RIGHT))
    _press_focused(controls, keydown(pygame.K_RIGHT))
    assert (tl.bar_phase_offset, tl.lanes["layer_1"].cues[0].t) == (2, 3.0)
    controls.undo()
    assert (tl.bar_phase_offset, tl.lanes["layer_1"].cues[0].t) == (0, 1.0)
    assert not controls.edit_history.can_undo
    controls.redo()
    assert (tl.bar_phase_offset, tl.lanes["layer_1"].cues[0].t) == (2, 3.0)


def test_marker_and_clip_edits_undo_in_order() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    session.timeline.lanes = {"layer_1": _lane(None, (1.0, True))}
    controls.song_markers.drop_at(30.0)
    with controls.edit_history.recording("Delete clip"):
        session.timeline.lanes["layer_1"] = _lane(None)
    controls.song_markers.set_type(1, "drop")
    controls.undo()
    assert session.song_markers.markers[1].marker_type == "standard"
    controls.undo()
    assert len(session.timeline.lanes["layer_1"].cues) == 1
    session.timeline.locked = True
    controls.undo()
    assert controls.build_view_state(paused=False).notification_message == (
        "Unlock the timeline to undo this step"
    )
    assert session.song_markers.times == [0.0, 30.0]
    session.timeline.locked = False
    controls.undo()
    assert session.song_markers.times == []


def test_undoing_a_drop_keeps_the_page_cursor_on_a_marker_and_the_region() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    focus = controls.shell_focus
    session.song_markers.times = [0.0, 30.0]
    controls.song_markers.drop_at(60.0)
    controls.select_song_marker(2)
    focus.region = ShellRegion.TIMELINE
    controls.undo()
    assert session.song_markers.times == [0.0, 30.0]
    assert focus.inspector_cursor == RowDescriptor(
        RowKind.SONG_MARKER_ITEM, marker_index=1
    )
    assert session.song_markers.selected_index == 1
    assert focus.region is ShellRegion.TIMELINE


def test_timeline_bar_phase_undo_steps_back_before_deleted_clips() -> None:
    controls = make_controls(
        ("layer_1",),
        beat_times=(0.0, 1.0, 2.0, 3.0),
        bar_times=(0.0,),
    )
    tl = controls.session.timeline
    tl.lanes = {"layer_1": _lane(None, (1.0, True))}
    with controls.edit_history.recording("Delete clip"):
        tl.lanes["layer_1"] = _lane(None)
    _focus_timeline_bar_phase(controls)
    _press_focused(controls, keydown(pygame.K_RIGHT))
    assert tl.bar_phase_offset == 1
    controls.undo()
    assert tl.bar_phase_offset == 0
    assert tl.lanes["layer_1"].cues == []
    controls.undo()
    assert tl.bar_phase_offset == 0
    assert tl.lanes["layer_1"].cues[0].t == 1.0


def test_transport_bars_follow_bar_phase() -> None:
    controls = make_controls(
        ("layer_1",),
        beat_times=(0.0, 1.0, 2.0, 3.0, 4.0, 5.0),
        bar_times=(0.0, 4.0),
    )
    assert tuple(controls.transport.bar_times) == (0.0, 4.0)
    controls.session.timeline.bar_phase_offset = 1
    assert tuple(controls.transport.bar_times) == (1.0, 5.0)
    # Bars clamped onto the last beat count once.
    controls.session.timeline.bar_phase_offset = 3
    assert tuple(controls.transport.bar_times) == (3.0, 5.0)
    assert controls.bar_lane_shown is False
    controls.session.timeline.show_bar_grid = True
    assert controls.bar_lane_shown is True


def test_timeline_bar_phase_recording_blocks() -> None:
    controls = make_controls(
        ("layer_1",),
        beat_times=(0.0, 1.0),
    )
    prior = {"layer_1": _lane(None, (0.0, True))}
    controls.session.timeline.lanes = dict(prior)
    controls.session.timeline.recording = True
    _focus_timeline_bar_phase(controls)
    assert _press_focused(controls, keydown(pygame.K_RIGHT)) is True
    assert controls.session.timeline.lanes == prior
    assert controls.session.timeline.bar_phase_offset == 0


def test_timeline_snap_bars_no_bars_notifies() -> None:
    controls = make_controls(
        ("layer_1",),
        beat_times=(0.0, 1.0),
        bar_times=(),
    )
    controls.session.timeline.lanes = {
        "layer_1": _lane(None, (0.4, True)),
    }
    _focus_timeline_snap_clips(controls)
    assert _press_focused(controls, keydown(pygame.K_RETURN)) is True
    _snap_to(controls, "bars")
    assert not controls.modal_host.active
    view = controls.build_view_state(paused=False)
    assert view.notification_message == "No bars available; re-run separate"


def test_timeline_snap_beats_no_beats_notifies() -> None:
    controls = make_controls(
        ("layer_1",),
        beat_times=(),
        bar_times=(0.0, 4.0),
    )
    controls.session.timeline.lanes = {
        "layer_1": _lane(None, (0.4, True)),
    }
    _focus_timeline_snap_clips(controls)
    assert _press_focused(controls, keydown(pygame.K_RETURN)) is True
    _snap_to(controls, "beats")
    assert not controls.modal_host.active
    view = controls.build_view_state(paused=False)
    assert view.notification_message == "No beats available; re-run separate"


def test_snap_to_markers_opens_one_form_with_proximity_and_layers() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    controls.session.song_markers.times = [10.0, 40.0]
    controls.session.timeline.lanes = {
        "layer_1": _lane(None, (9.0, True)),
    }
    _open_timeline_snap_song_markers(controls)
    modal_view = controls.modal_host.view_state()
    assert modal_view is not None
    assert modal_view.kind == ModalKind.FORM
    assert [row.label for row in modal_view.form_rows] == [
        "snap to",
        "layers",
        "proximity",
    ]
    target, layers, proximity = modal_view.form_rows
    assert target.options[target.value] == "song markers"
    assert proximity.options[proximity.value] == "5.0s"
    assert layers.options[layers.value] == "All Layers"
    assert "Closest Wins" in layers.options
    assert "Layer 1" in layers.options
    assert modal_view.form_info == "Moves 1 of 1 clip edges"


def test_snap_form_hides_marker_fields_for_beats() -> None:
    controls = make_controls(("layer_1",), beat_times=(0.0, 1.0))
    controls.session.song_markers.times = [10.0]
    controls.session.timeline.lanes = {"layer_1": _lane(None, (9.0, True))}
    _open_timeline_snap_song_markers(controls)
    _set_form_field(controls, "snap to", "beats")
    modal_view = controls.modal_host.view_state()
    assert [row.label for row in modal_view.form_rows] == ["snap to"]


def test_timeline_snap_song_markers_layer_mutates_only_that_lane() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    controls.session.song_markers.times = [5.0]
    controls.session.timeline.lanes = {
        "layer_1": _lane(None, (4.0, True)),
        "layer_2": _lane(None, (4.2, False)),
    }
    _open_timeline_snap_song_markers(controls)
    _confirm_snap_song_markers(controls, scope_label="Layer 1")
    assert not controls.modal_host.active
    assert controls.session.timeline.lanes["layer_1"].cues == [
        SlotCue(t=5.0, level=1.0),
    ]
    assert controls.session.timeline.lanes["layer_2"].cues == [
        SlotCue(t=4.2, level=0.0),
    ]
    view = controls.build_view_state(paused=False)
    assert view.notification_message == "Snapped 1 clip edge to song markers"


def test_timeline_snap_song_markers_each_layer_vs_closest_wins() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    controls.session.song_markers.times = [5.0]
    controls.session.timeline.lanes = {
        "layer_1": _lane(None, (4.5, True)),
        "layer_2": _lane(None, (4.8, False)),
    }
    _open_timeline_snap_song_markers(controls)
    _confirm_snap_song_markers(controls, scope_label="All Layers")
    assert controls.session.timeline.lanes["layer_1"].cues == [
        SlotCue(t=5.0, level=1.0),
    ]
    assert controls.session.timeline.lanes["layer_2"].cues == [
        SlotCue(t=5.0, level=0.0),
    ]
    view = controls.build_view_state(paused=False)
    assert view.notification_message == "Snapped 2 clip edges to song markers"

    controls.session.timeline.lanes = {
        "layer_1": _lane(None, (4.5, True)),
        "layer_2": _lane(None, (4.8, False)),
    }
    _open_timeline_snap_song_markers(controls)
    _confirm_snap_song_markers(controls, scope_label="Closest Wins")
    assert controls.session.timeline.lanes["layer_1"].cues == [
        SlotCue(t=4.5, level=1.0),
    ]
    assert controls.session.timeline.lanes["layer_2"].cues == [
        SlotCue(t=5.0, level=0.0),
    ]
    view = controls.build_view_state(paused=False)
    assert view.notification_message == "Snapped 1 clip edge to song markers"


def test_timeline_snap_song_markers_recording_blocks() -> None:
    controls = make_controls(("layer_1",))
    controls.session.song_markers.times = [5.0]
    prior = {"layer_1": _lane(None, (4.0, True))}
    controls.session.timeline.lanes = dict(prior)
    controls.session.timeline.recording = True
    _open_timeline_snap_song_markers(controls)
    assert not controls.modal_host.active
    assert controls.session.timeline.lanes == prior
    view = controls.build_view_state(paused=False)
    assert view.notification_message is None


def test_timeline_snap_song_markers_no_markers_notifies() -> None:
    controls = make_controls(("layer_1",))
    controls.session.song_markers.times = []
    controls.session.timeline.lanes = {
        "layer_1": _lane(None, (4.0, True)),
    }
    _open_timeline_snap_song_markers(controls)
    assert not controls.modal_host.active
    view = controls.build_view_state(paused=False)
    assert view.notification_message == "No song markers to snap to"


def test_timeline_snap_song_markers_no_cues_notifies() -> None:
    controls = make_controls(("layer_1",))
    controls.session.song_markers.times = [5.0]
    controls.session.timeline.lanes = {}
    _open_timeline_snap_song_markers(controls)
    assert not controls.modal_host.active
    view = controls.build_view_state(paused=False)
    assert view.notification_message == "No timeline clips to snap"


def test_timeline_snap_song_markers_uses_proximity() -> None:
    controls = make_controls(("layer_1",))
    controls.session.song_markers.times = [5.0]
    controls.session.timeline.lanes = {
        "layer_1": _lane(None, (3.0, True)),
    }
    _open_timeline_snap_song_markers(controls)
    _confirm_snap_song_markers(controls, proximity_label="1.0s")
    assert controls.session.timeline.lanes["layer_1"].cues == [
        SlotCue(t=3.0, level=1.0),
    ]
    view = controls.build_view_state(paused=False)
    assert view.notification_message == "No clip edges within snap proximity"


def test_set_cut_type_opens_one_form_with_a_live_count() -> None:
    controls = make_controls(("layer_1",))
    controls.session.song_markers.times = [10.0]
    controls.session.timeline.lanes = {
        "layer_1": _lane(None, (4.0, True), (10.0, False)),
    }
    before = dict(controls.session.timeline.lanes)
    _focus_timeline_set_cut_type(controls)
    assert _press_focused(controls, keydown(pygame.K_RETURN)) is True
    modal_view = controls.modal_host.view_state()
    assert modal_view is not None
    assert modal_view.kind == ModalKind.FORM
    assert modal_view.message == "Set cut type on clips"
    assert [row.label for row in modal_view.form_rows] == ["applies to", "cut type"]
    assert modal_view.form_rows[1].options == ("hard", "soft", "none")
    assert modal_view.form_info == (
        "Changes 2 of 2 clip edges\nTurns on soft cuts in Timeline > Clip Cuts"
    )
    _set_form_field(controls, "applies to", "song markers only")
    _set_form_field(controls, "cut type", "none")
    assert controls.modal_host.view_state().form_info == "Changes 1 of 2 clip edges"
    assert controls.session.timeline.lanes == before


def test_set_cut_type_remembers_its_values() -> None:
    controls = make_controls(("layer_1",))
    controls.session.timeline.lanes = {"layer_1": _lane(None, (4.0, True))}
    _focus_timeline_set_cut_type(controls)
    _press_focused(controls, keydown(pygame.K_RETURN))
    _set_cut_type(controls, "hard", "except song markers")
    _press_focused(controls, keydown(pygame.K_RETURN))
    scope, cut = controls.modal_host.view_state().form_rows
    assert cut.options[cut.value] == "hard"
    assert scope.options[scope.value] == "except song markers"


def test_set_cut_type_hard_on_markers_only() -> None:
    controls = make_controls(("layer_1",))
    controls.session.song_markers.times = [10.0]
    controls.session.timeline.lanes = {
        "layer_1": TimelineLane(
            baseline=None,
            cues=[
                SlotCue(t=4.0, level=1.0, cut="soft"),
                SlotCue(t=10.0, level=0.0, cut="soft"),
            ],
        ),
    }
    _focus_timeline_set_cut_type(controls)
    _press_focused(controls, keydown(pygame.K_RETURN))
    _set_cut_type(controls, "hard", "song markers only")
    assert not controls.modal_host.active
    assert controls.session.timeline.lanes["layer_1"].cues == [
        SlotCue(t=4.0, level=1.0, cut="soft"),
        SlotCue(t=10.0, level=0.0, cut="hard"),
    ]
    view = controls.build_view_state(paused=False)
    assert view.notification_message == "Applied hard cuts to 1 clip edge"


def test_set_cut_type_hard_on_all_clips() -> None:
    controls = make_controls(("layer_1",))
    controls.session.timeline.lanes = {
        "layer_1": TimelineLane(
            baseline=None,
            cues=[
                SlotCue(t=4.0, level=1.0, cut="soft"),
                SlotCue(t=10.0, level=0.0, cut="soft"),
            ],
        ),
    }
    _focus_timeline_set_cut_type(controls)
    _press_focused(controls, keydown(pygame.K_RETURN))
    _set_cut_type(controls, "hard", "all clips")
    assert controls.session.timeline.lanes["layer_1"].cues == [
        SlotCue(t=4.0, level=1.0, cut="hard"),
        SlotCue(t=10.0, level=0.0, cut="hard"),
    ]
    view = controls.build_view_state(paused=False)
    assert view.notification_message == "Applied hard cuts to 2 clip edges"


def test_set_cut_type_soft_except_markers() -> None:
    controls = make_controls(("layer_1",))
    controls.session.song_markers.times = [10.0]
    controls.session.timeline.lanes = {
        "layer_1": TimelineLane(
            baseline=None,
            cues=[
                SlotCue(t=4.0, level=1.0),
                SlotCue(t=10.0, level=0.0),
            ],
        ),
    }
    _focus_timeline_set_cut_type(controls)
    _press_focused(controls, keydown(pygame.K_RETURN))
    _set_cut_type(controls, "soft", "except song markers")
    assert controls.session.timeline.lanes["layer_1"].cues == [
        SlotCue(t=4.0, level=1.0, cut="soft"),
        SlotCue(t=10.0, level=0.0),
    ]


def test_set_cut_type_none_on_markers_only() -> None:
    controls = make_controls(("layer_1",))
    controls.session.song_markers.times = [10.0]
    controls.session.timeline.lanes = {
        "layer_1": TimelineLane(
            baseline=None,
            cues=[
                SlotCue(t=4.0, level=1.0, cut="hard"),
                SlotCue(t=10.0, level=0.0, cut="soft"),
            ],
        ),
    }
    _focus_timeline_set_cut_type(controls)
    _press_focused(controls, keydown(pygame.K_RETURN))
    _set_cut_type(controls, "none", "song markers only")
    assert not controls.modal_host.active
    assert controls.session.timeline.lanes["layer_1"].cues == [
        SlotCue(t=4.0, level=1.0, cut="hard"),
        SlotCue(t=10.0, level=0.0, cut="none"),
    ]
    view = controls.build_view_state(paused=False)
    assert view.notification_message == "Removed cuts from 1 clip edge"


def test_set_cut_type_none_on_all_clears_every_cut() -> None:
    controls = make_controls(("layer_1",))
    controls.session.timeline.lanes = {
        "layer_1": TimelineLane(
            baseline=None,
            cues=[
                SlotCue(t=4.0, level=1.0, cut="hard"),
                SlotCue(t=10.0, level=0.0, cut="soft"),
            ],
        ),
    }
    _focus_timeline_set_cut_type(controls)
    _press_focused(controls, keydown(pygame.K_RETURN))
    _set_cut_type(controls, "none", "all clips")
    assert controls.session.timeline.lanes["layer_1"].cues == [
        SlotCue(t=4.0, level=1.0, cut="none"),
        SlotCue(t=10.0, level=0.0, cut="none"),
    ]
    view = controls.build_view_state(paused=False)
    assert view.notification_message == "Removed cuts from 2 clip edges"


def test_timeline_e_toggles_enabled() -> None:
    controls = make_controls(timeline_enabled=True)
    assert controls.session.timeline.enabled is True
    assert _press_timeline_hotkey(controls, pygame.K_e) is True
    assert controls.session.timeline.enabled is False
    assert _press_timeline_hotkey(controls, pygame.K_e) is True
    assert controls.session.timeline.enabled is True
    assert controls.session.timeline.panel_open is True
    assert controls.shell_focus.region is ShellRegion.NAVIGATOR
    assert not isinstance(controls.focus_cursor, TimelineFocus)


def test_timeline_enabled_startup_shows_notification() -> None:
    with patch.object(time, "monotonic", return_value=1000.0):
        controls = make_controls(timeline_enabled=True)
        view = controls.build_view_state(paused=False)
    assert view.notification_message == NOTIFICATION_TIMELINE_ENABLED_TEXT
    assert view.notification_remaining_sec == pytest.approx(
        DEFAULT_NOTIFICATION_DISPLAY_SEC, abs=0.01
    )


def test_timeline_toggle_shows_notification() -> None:
    with patch.object(time, "monotonic", return_value=1000.0):
        controls = make_controls(timeline_enabled=True)
        assert _press_timeline_hotkey(controls, pygame.K_e) is True
        view = controls.build_view_state(paused=False)
        assert view.notification_message == NOTIFICATION_SWITCHES_VISIBILITY_TEXT
        assert _press_timeline_hotkey(controls, pygame.K_e) is True
        view = controls.build_view_state(paused=False)
        assert view.notification_message == NOTIFICATION_TIMELINE_ENABLED_TEXT


def test_timeline_off_notification_names_what_controls_visibility() -> None:
    session = make_controls(timeline_enabled=False).session
    session.signals = object()
    session.layout.auto_visibility = True
    assert (
        timeline_enabled_notification(session)
        == NOTIFICATION_STEMS_VISIBILITY_TEXT
    )
    session.layout.auto_visibility = False
    assert (
        timeline_enabled_notification(session)
        == NOTIFICATION_SWITCHES_VISIBILITY_TEXT
    )


def test_auto_visibility_toggle_shows_notification() -> None:
    controls = make_controls(timeline_enabled=False)
    controls.session.signals = object()
    controls.session.layout.auto_visibility = True
    spec = row_spec(RowKind.LAYOUT_AUTO_VISIBILITY_ENABLED)
    desc = RowDescriptor(RowKind.LAYOUT_AUTO_VISIBILITY_ENABLED)
    for enabled, text in (
        (False, NOTIFICATION_SWITCHES_VISIBILITY_TEXT),
        (True, NOTIFICATION_STEMS_VISIBILITY_TEXT),
    ):
        with patch.object(controls, "show_notification") as notify:
            spec.apply_horizontal(controls, desc, enabled, False)
            notify.assert_called_once_with(text)
            # Setting it to what it already is says nothing.
            spec.apply_horizontal(controls, desc, enabled, False)
            notify.assert_called_once()
        assert controls.session.layout.auto_visibility is enabled


def test_panel_notification_expires_after_duration() -> None:
    with patch.object(time, "monotonic", return_value=5000.0):
        controls = make_controls(timeline_enabled=True)
        view = controls.build_view_state(paused=False)
        assert view.notification_message == NOTIFICATION_TIMELINE_ENABLED_TEXT

    with patch.object(
        time,
        "monotonic",
        return_value=5000.0 + DEFAULT_NOTIFICATION_DISPLAY_SEC + 0.1,
    ):
        controls.tick(0.0)
        view = controls.build_view_state(paused=False)
        assert view.notification_message is None
        assert view.notification_remaining_sec == 0.0


def _notification_runtime(controls: TuningControls):
    return SimpleNamespace(
        controls=controls,
        seed=SimpleNamespace(session=controls.session),
        modal_host=controls.modal_host,
        menu_bar=MenuBarState(),
        timeline_controls=None,
        overlay_profiler=MagicMock(),
        playback=controls.playback,
    )


def test_panel_notification_until_dismissed_stays_until_enter() -> None:
    controls = make_controls(("layer_1",))
    for _ in range(DEFAULT_NOTIFICATION_DISPLAY_SEC):
        controls.settings.adjust_notification_display_sec(forward=False, large=False)
    assert controls.cfg.editor.notification_display_sec == 0

    with patch.object(time, "monotonic", return_value=8000.0):
        controls.show_notification("Saved")
        view = controls.build_view_state(paused=False)
        assert view.notification_message == "Saved"

    with patch.object(time, "monotonic", return_value=8000.0 + 10_000.0):
        controls.tick(0.0)
        view = controls.build_view_state(paused=False)
        assert view.notification_message == "Saved"
        before = controls.focus_cursor
        assert controls.playback.paused is False
        assert (
            dispatch_keydown(keydown(pygame.K_RETURN), _notification_runtime(controls))
            is True
        )
        view = controls.build_view_state(paused=False)
        assert view.notification_message is None
        assert controls.focus_cursor == before
        assert controls.playback.paused is False


def test_panel_notification_expires_after_adjusted_duration(tmp_path: Path) -> None:
    controls = make_controls(("layer_1",))
    controls.cfg.user_config_path = tmp_path / "config.yaml"
    for _ in range(DEFAULT_NOTIFICATION_DISPLAY_SEC - 1):
        controls.settings.adjust_notification_display_sec(forward=False, large=False)
    assert controls.cfg.editor.notification_display_sec == 1

    with patch.object(time, "monotonic", return_value=200.0):
        controls.show_notification("Saved")
        view = controls.build_view_state(paused=False)
        assert view.notification_message == "Saved"

    with patch.object(time, "monotonic", return_value=200.5):
        controls.tick(0.0)
        view = controls.build_view_state(paused=False)
        assert view.notification_message == "Saved"

    with patch.object(time, "monotonic", return_value=201.1):
        controls.tick(0.0)
        view = controls.build_view_state(paused=False)
        assert view.notification_message is None
        assert view.notification_remaining_sec == 0.0


def test_panel_notification_retargets_when_display_sec_changes(tmp_path: Path) -> None:
    controls = make_controls(("layer_1",))
    controls.cfg.user_config_path = tmp_path / "config.yaml"
    for _ in range(DEFAULT_NOTIFICATION_DISPLAY_SEC):
        controls.settings.adjust_notification_display_sec(forward=False, large=False)
    assert controls.cfg.editor.notification_display_sec == 0

    with patch.object(time, "monotonic", return_value=100.0):
        controls.show_notification("Saved")
        view = controls.build_view_state(paused=False)
        assert view.notification_message == "Saved"

    with patch.object(time, "monotonic", return_value=110.0):
        controls.tick(0.0)
        view = controls.build_view_state(paused=False)
        assert view.notification_message == "Saved"
        controls.settings.adjust_notification_display_sec(forward=True, large=False)
        assert controls.cfg.editor.notification_display_sec == 1
        view = controls.build_view_state(paused=False)
        assert view.notification_message == "Saved"
        assert view.notification_remaining_sec == pytest.approx(1.0)

    with patch.object(time, "monotonic", return_value=111.1):
        controls.tick(0.0)
        view = controls.build_view_state(paused=False)
        assert view.notification_message is None


def test_panel_notification_enter_dismisses_before_timeout() -> None:
    with patch.object(time, "monotonic", return_value=9000.0):
        controls = make_controls(("layer_1",))
        controls.show_notification("Saved")
        view = controls.build_view_state(paused=False)
        assert view.notification_message == "Saved"
        runtime = _notification_runtime(controls)
        before = controls.focus_cursor
        assert controls.playback.paused is False
        assert (
            dispatch_keydown(
                keydown(pygame.K_RETURN, mod=pygame.KMOD_CTRL), runtime
            )
            is True
        )
        view = controls.build_view_state(paused=False)
        assert view.notification_message == "Song marker 00:00.00"
        assert controls.focus_cursor == before
        confirmed: list[bool] = []
        controls.modal_host.prompt_confirm(
            "Leave?", "Leave", lambda: confirmed.append(True)
        )
        assert dispatch_keydown(keydown(pygame.K_RETURN), runtime) is True
        assert confirmed == [True]
        view = controls.build_view_state(paused=False)
        assert view.notification_message == "Song marker 00:00.00"
        assert dispatch_keydown(keydown(pygame.K_KP_ENTER), runtime) is True
        view = controls.build_view_state(paused=False)
        assert view.notification_message is None
        assert controls.focus_cursor == before
        assert controls.playback.paused is False


def test_panel_notification_enter_dismisses_without_focusing_toast() -> None:
    with patch.object(time, "monotonic", return_value=9000.0):
        controls = make_controls(("layer_1",))
        controls.focus_descriptor = RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1")
        controls.show_notification("Saved")
        assert controls.playback.paused is False
        before = controls.focus_cursor
        assert (
            dispatch_keydown(keydown(pygame.K_RETURN), _notification_runtime(controls))
            is True
        )
        view = controls.build_view_state(paused=False)
        assert view.notification_message is None
        assert controls.playback.paused is False
        assert controls.focus_cursor == before

    with patch.object(time, "monotonic", return_value=9100.0):
        controls = make_controls(("layer_1",))
        _expand_settings_ui(controls)
        controls.focus_descriptor = RowDescriptor(
            RowKind.SETTINGS_UI_NOTIFICATION_DISPLAY
        )
        controls.show_notification("Saved")
        before = controls.focus_cursor
        display_sec = controls.cfg.editor.notification_display_sec
        assert (
            dispatch_keydown(
                keydown(pygame.K_KP_ENTER), _notification_runtime(controls)
            )
            is True
        )
        view = controls.build_view_state(paused=False)
        assert view.notification_message is None
        assert controls.focus_cursor == before
        assert controls.cfg.editor.notification_display_sec == display_sec


def test_timeline_enable_opens_panel() -> None:
    controls = make_controls()
    assert controls.session.timeline.enabled is False
    assert controls.session.timeline.panel_open is False
    assert _press_timeline_hotkey(controls, pygame.K_e) is True
    assert controls.session.timeline.enabled is True
    assert controls.session.timeline.panel_open is True
    assert controls.shell_focus.region is ShellRegion.NAVIGATOR
    assert isinstance(controls.focus_cursor, MainFocus)


def test_timeline_right_does_not_open_the_strip() -> None:
    controls = make_controls(timeline_enabled=True)
    controls.shell_focus.selected_id = "timeline"
    controls.session.timeline.focus_row = 2
    controls.navigator.handle_keydown(keydown(pygame.K_RIGHT))
    assert controls.session.timeline.panel_open is False
    assert controls.session.timeline.focus_row == 2


def test_timeline_disable_closes_panel() -> None:
    controls = make_controls()
    controls.session.timeline.enabled = True
    controls.session.timeline.panel_open = True
    assert _press_timeline_hotkey(controls, pygame.K_e) is True
    assert controls.session.timeline.enabled is False
    assert controls.session.timeline.panel_open is False


def test_timeline_header_eye_color_when_disabled() -> None:
    controls = make_controls(timeline_enabled=True)
    view = controls.build_view_state(paused=False)
    header = RowDescriptor(RowKind.TIMELINE_HEADER)
    assert _row_value_color(view, header) == palette().value
    controls.session.timeline.enabled = False
    view = controls.build_view_state(paused=False)
    assert _row_value_color(view, header) == palette().disabled


def test_timeline_sub_rows_dim_when_disabled() -> None:
    controls = make_controls(timeline_enabled=True)
    controls.session.timeline.panel_open = True
    controls.session.timeline.hard_cut_fades.enabled = True
    controls.session.timeline.soft_cut_fades.enabled = True
    controls.session.timeline.enabled = False
    view = controls.build_view_state(paused=False)
    for kind in (
        RowKind.TIMELINE_HEADER,
        RowKind.SONG_MARKERS_HEADER,
        RowKind.TIMELINE_BEAT_BAR_GRID_HEADER,
        RowKind.TIMELINE_BAR_PHASE,
        RowKind.TIMELINE_BAR_GRID,
        RowKind.TIMELINE_PLACEMENT_SNAP,
        RowKind.TIMELINE_SNAP_CLIPS,
        RowKind.TIMELINE_SNAP_SONG_MARKERS,
        RowKind.TIMELINE_CUTS_HEADER,
        RowKind.TIMELINE_HARD_CUTS,
        RowKind.TIMELINE_HARD_CUT_FADE_UNIT,
        RowKind.TIMELINE_HARD_CUT_FADE_IN,
        RowKind.TIMELINE_HARD_CUT_FADE_OUT,
        RowKind.TIMELINE_HARD_CUT_CROSSFADE,
        RowKind.TIMELINE_SOFT_CUTS,
        RowKind.TIMELINE_SOFT_CUT_FADE_UNIT,
        RowKind.TIMELINE_SOFT_CUT_FADE_IN,
        RowKind.TIMELINE_SOFT_CUT_FADE_OUT,
        RowKind.TIMELINE_SOFT_CUT_CROSSFADE,
        RowKind.TIMELINE_GLIDE_UNIT,
        RowKind.TIMELINE_GLIDE,
        RowKind.TIMELINE_GENERATE,
        RowKind.TIMELINE_RESET,
    ):
        assert _row_value_color(view, RowDescriptor(kind)) == palette().disabled, kind


def test_timeline_enabled_change_callback() -> None:
    controls = make_controls(timeline_enabled=True)
    events: list[bool] = []
    controls._layer_bindings = noop_layer_bindings(
        on_timeline_enabled_change=lambda: events.append(
            controls.session.timeline.enabled
        )
    )
    assert _press_timeline_hotkey(controls, pygame.K_e) is True
    assert events == [False]
    assert _press_timeline_hotkey(controls, pygame.K_e) is True
    assert events == [False, True]


def test_track_header_visible_follows_timeline_at_position() -> None:
    controls = make_controls(("layer_1", "layer_2"), timeline_enabled=True)
    controls.session.timeline.lanes = {
        "layer_1": _lane(True, (5.0, False)),
    }
    before = controls.build_view_state(paused=False, position_sec=4.9)
    after = controls.build_view_state(paused=False, position_sec=5.0)
    assert before.tracks["layer_1"].visible is True
    assert after.tracks["layer_1"].visible is False
    assert before.tracks["layer_2"].visible is True
    assert after.tracks["layer_2"].visible is True


def test_track_header_visible_uses_layer_enabled_when_timeline_off() -> None:
    controls = make_controls(("layer_1",))
    controls.session.layers["layer_1"].enabled = False
    view = controls.build_view_state(paused=False, position_sec=10.0)
    assert view.tracks["layer_1"].visible is False
    assert view.tracks["layer_1"].runtime.enabled is False


def test_solo_marks_non_solo_tracks_not_visible_when_timeline_off() -> None:
    controls = make_controls(("layer_1", "layer_2"), timeline_enabled=False)
    controls.session.solo_slot = "layer_1"
    view = controls.build_view_state(paused=False)
    assert view.tracks["layer_1"].visible is True
    assert view.tracks["layer_2"].visible is False


def test_timeline_enabled_change_callback() -> None:
    controls = make_controls(timeline_enabled=True)
    events: list[bool] = []
    controls._layer_bindings = noop_layer_bindings(
        on_timeline_enabled_change=lambda: events.append(
            controls.session.timeline.enabled
        )
    )
    assert _press_timeline_hotkey(controls, pygame.K_e) is True
    assert events == [False]
    assert _press_timeline_hotkey(controls, pygame.K_e) is True
    assert events == [False, True]


def test_space_toggles_pause_from_any_focus() -> None:
    controls = make_controls(("layer_1",))
    assert controls.playback.paused is False
    assert controls.focus_descriptor == RowDescriptor(RowKind.TIMELINE_HEADER)

    _press_focused(controls, keydown(pygame.K_SPACE))
    assert controls.playback.paused is True

    _press_focused(controls, keydown(pygame.K_SPACE))
    assert controls.playback.paused is False


def test_timeline_focus_change_clears_selected_clip_flash() -> None:
    controls = make_controls(("layer_1", "layer_2"), timeline_enabled=True)
    controls.session.timeline.panel_open = True
    controls.focus_cursor = TimelineFocus(0)
    selection = ClipSelection.of((("layer_1", 10.0), ("layer_2", 20.0)))
    controls.session.timeline.clip_selection = selection
    controls.session.timeline.selected_clip_flash_start_ms = 1234

    controls.focus_cursor = TimelineFocus(1)
    assert controls.session.timeline.focus_row == 1
    assert controls.session.timeline.clip_selection == selection
    assert controls.session.timeline.selected_clip_flash_start_ms is None

    controls.session.timeline.selected_clip_flash_start_ms = 5678
    controls.focus_cursor = TimelineFocus(1)
    assert controls.session.timeline.selected_clip_flash_start_ms == 5678


def _write_milk(path: Path) -> None:
    path.write_text("milk")


def _make_sibling_dir_tree(
    count: int,
    *,
    child_name: str = "child",
    child_preset_count: int = 1,
) -> tuple[Path, tuple[Path, ...]]:
    """Return (preset_root, sibling_dirs) each with at least one .milk file."""
    tmp = tempfile.mkdtemp()
    root = Path(tmp)
    siblings: list[Path] = []
    for i in range(count):
        sibling = root / f"dir-{i:02d}"
        sibling.mkdir()
        for j in range(child_preset_count):
            _write_milk(sibling / f"preset-{j}.milk")
        siblings.append(sibling)
    if child_name:
        child = siblings[0] / child_name
        child.mkdir()
        _write_milk(child / "nested.milk")
    return root, tuple(siblings)


def _controls_with_playlist(
    root: Path,
    current_dir: Path,
    *,
    index: int = 0,
    browse_floor: Path | None = None,
) -> TuningControls:
    anchor = current_dir / "preset-0.milk"
    floor = browse_floor if browse_floor is not None else preset_browse_floor(
        anchor, root
    )
    session = TuningSession(
        layer_z_order=["layer_1"],
        layers={
            "layer_1": LayerRuntime(
                playlist=playlist_at_dir(current_dir, index=index),
                browse_floor=floor,
                stem="layer_1",
                opacity_pct=50,
            )
        },
    )
    cfg = make_test_cfg(("layer_1",), preset_root=root)
    return TuningControls(
        session,
        cfg,
        preset_root=root,
        playback=stub_playback_state(),
        duration_sec=120.0,
    )


def test_directory_row_lr_changes_current_dir() -> None:
    root, siblings = _make_sibling_dir_tree(3)
    controls = _controls_with_playlist(root, siblings[0])
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1")
    playlist = controls.session.layers["layer_1"].playlist
    layer = controls.session.layers["layer_1"]

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_RIGHT))
    assert playlist.current_dir.resolve() == siblings[1].resolve()
    assert layer.browse_floor.resolve() == siblings[1].resolve()

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_LEFT))
    assert playlist.current_dir.resolve() == siblings[0].resolve()
    assert layer.browse_floor.resolve() == siblings[0].resolve()


def test_directory_pack_hop_then_enter_ctrl_left_still_ascends() -> None:
    root, siblings = _make_sibling_dir_tree(2)
    other = siblings[1]
    child = other / "nested"
    child.mkdir()
    _write_milk(child / "nested.milk")
    controls = _controls_with_playlist(root, siblings[0])
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1")
    playlist = controls.session.layers["layer_1"].playlist

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_RIGHT))
    assert playlist.current_dir.resolve() == other.resolve()

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_RETURN))
    assert playlist.current_dir.resolve() == child.resolve()
    view = controls.build_view_state(paused=False)
    assert view.tracks["layer_1"].preset_dir_can_go_up

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_BACKSPACE))
    assert playlist.current_dir.resolve() == other.resolve()


def test_directory_enter_then_ctrl_left_ascends_within_pack() -> None:
    root, siblings = _make_sibling_dir_tree(2)
    controls = _controls_with_playlist(root, siblings[0])
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1")
    playlist = controls.session.layers["layer_1"].playlist
    child = siblings[0] / "child"

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_RETURN))
    assert playlist.current_dir.resolve() == child.resolve()
    view = controls.build_view_state(paused=False)
    assert view.tracks["layer_1"].preset_dir_can_go_up

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_BACKSPACE))
    assert playlist.current_dir.resolve() == siblings[0].resolve()


def test_directory_enter_descends_backspace_goes_parent() -> None:
    root, siblings = _make_sibling_dir_tree(2)
    controls = _controls_with_playlist(root, siblings[0])
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1")
    playlist = controls.session.layers["layer_1"].playlist
    child = siblings[0] / "child"

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_RETURN))
    assert playlist.current_dir.resolve() == child.resolve()

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_BACKSPACE))
    assert playlist.current_dir.resolve() == siblings[0].resolve()


def test_directory_ctrl_arrows_descend_and_ascend() -> None:
    root, siblings = _make_sibling_dir_tree(2)
    controls = _controls_with_playlist(root, siblings[0])
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1")
    playlist = controls.session.layers["layer_1"].playlist
    child = siblings[0] / "child"

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_RETURN))
    assert playlist.current_dir.resolve() == child.resolve()

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_BACKSPACE))
    assert playlist.current_dir.resolve() == siblings[0].resolve()


def test_directory_ctrl_arrows_follow_browse_while_auto_preset_elsewhere() -> None:
    """Dir row tracks browse nav. Enter selects the child directory's first preset."""
    root, siblings = _make_sibling_dir_tree(2)
    roles_bed = root / "roles" / "bed"
    roles_bed.mkdir(parents=True)
    cast = roles_bed / "cast.milk"
    _write_milk(cast)
    controls = _controls_with_playlist(root, siblings[0])
    layer = controls.session.layers["layer_1"]
    layer.preset_switching = "on"
    layer.auto_preset_path = cast.resolve()
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1")
    child = siblings[0] / "child"

    before = controls.build_view_state(paused=False).tracks["layer_1"].preset_dir_label
    assert "roles/" not in before

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_RETURN))
    assert layer.playlist.current_dir.resolve() == child.resolve()
    after_down = controls.build_view_state(paused=False).tracks["layer_1"]
    assert "roles/" not in after_down.preset_dir_label
    assert after_down.preset_dir_can_go_up
    assert after_down.preset_label.startswith("nested.milk")

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_BACKSPACE))
    assert layer.playlist.current_dir.resolve() == siblings[0].resolve()
    after_up = controls.build_view_state(paused=False).tracks["layer_1"].preset_dir_label
    assert after_up == before


def test_directory_moves_select_first_preset_file() -> None:
    """Parent and sibling moves land on the first file so Left/Right can step."""
    root, siblings = _make_sibling_dir_tree(2)
    parent = siblings[0]
    other = siblings[1]
    _write_milk(parent / "preset-1.milk")
    _write_milk(other / "preset-1.milk")
    child = parent / "child"
    controls = _controls_with_playlist(root, child)
    layer = controls.session.layers["layer_1"]
    layer.auto_preset_path = (child / "nested.milk").resolve()
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1")

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_BACKSPACE))
    assert layer.playlist.current == (parent / "preset-0.milk").resolve()
    assert controls.build_view_state(paused=False).tracks[
        "layer_1"
    ].preset_label.startswith("preset-0.milk")

    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1")
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1"), keydown(pygame.K_RIGHT))
    assert layer.playlist.current == (parent / "preset-1.milk").resolve()
    assert controls.build_view_state(paused=False).tracks[
        "layer_1"
    ].preset_label.startswith("preset-1.milk")

    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1")
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_RIGHT))
    assert layer.playlist.current_dir.resolve() == other.resolve()
    assert layer.playlist.current == (other / "preset-0.milk").resolve()
    assert controls.build_view_state(paused=False).tracks[
        "layer_1"
    ].preset_label.startswith("preset-0.milk")


def test_parent_directory_clears_preset_from_previous_directory() -> None:
    root, siblings = _make_sibling_dir_tree(1)
    parent = siblings[0]
    for path in parent.glob("*.milk"):
        path.unlink()
    child = parent / "child"
    controls = _controls_with_playlist(root, child)
    layer = controls.session.layers["layer_1"]
    layer.auto_preset_path = (child / "nested.milk").resolve()
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1")

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_BACKSPACE))
    assert layer.playlist.current is None
    assert layer.auto_preset_path is None
    expected = "1 subfolder below (1 preset)"
    view = controls.build_view_state(paused=False)
    assert view.tracks["layer_1"].preset_label == expected

    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1")
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1"), keydown(pygame.K_RIGHT))
    assert controls.build_view_state(paused=False).tracks[
        "layer_1"
    ].preset_label == expected


def test_ctrl_left_at_browse_floor_is_noop() -> None:
    root, siblings = _make_sibling_dir_tree(2)
    controls = _controls_with_playlist(root, siblings[0])
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1")
    playlist = controls.session.layers["layer_1"].playlist

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_BACKSPACE))
    assert playlist.current_dir.resolve() == siblings[0].resolve()

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_BACKSPACE))
    assert playlist.current_dir.resolve() == siblings[0].resolve()


def test_ctrl_left_at_preset_root_is_noop_when_floor_is_root() -> None:
    root, siblings = _make_sibling_dir_tree(2)
    controls = _controls_with_playlist(root, root, browse_floor=root)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1")
    playlist = controls.session.layers["layer_1"].playlist

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_BACKSPACE))
    assert playlist.current_dir.resolve() == root.resolve()


def test_directory_ctrl_arrows_do_not_repeat_parent_climb() -> None:
    root, siblings = _make_sibling_dir_tree(2)
    controls = _controls_with_playlist(root, siblings[0])
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1")
    playlist = controls.session.layers["layer_1"].playlist
    child = siblings[0] / "child"

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_RETURN))
    assert playlist.current_dir.resolve() == child.resolve()

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_BACKSPACE))
    assert playlist.current_dir.resolve() == siblings[0].resolve()

    for _ in range(20):
        controls.tick(0.5)
    assert playlist.current_dir.resolve() == siblings[0].resolve()


def test_backspace_at_browse_floor_is_noop() -> None:
    root, siblings = _make_sibling_dir_tree(2)
    controls = _controls_with_playlist(root, siblings[0])
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1")
    playlist = controls.session.layers["layer_1"].playlist

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_BACKSPACE))
    assert playlist.current_dir.resolve() == siblings[0].resolve()

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_BACKSPACE))
    assert playlist.current_dir.resolve() == siblings[0].resolve()


def test_directory_parent_round_trip_reaches_browse_floor() -> None:
    root, siblings = _make_sibling_dir_tree(2)
    child = siblings[0] / "child"
    controls = _controls_with_playlist(root, child)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1")
    playlist = controls.session.layers["layer_1"].playlist
    floor = siblings[0]

    for _ in range(3):
        press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_BACKSPACE))
    assert playlist.current_dir.resolve() == floor.resolve()

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_RETURN))
    assert playlist.current_dir.resolve() != floor.resolve()

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_BACKSPACE))
    assert playlist.current_dir.resolve() == floor.resolve()


def test_preset_lr_noop_when_paths_empty() -> None:
    root, siblings = _make_sibling_dir_tree(2)
    empty_dir = root / "empty"
    empty_dir.mkdir()
    controls = _controls_with_playlist(root, empty_dir)
    changed: list[tuple[str, int]] = []
    controls._layer_bindings = noop_layer_bindings(
        on_preset_change=lambda stem, pl: changed.append((stem, pl.index))
    )
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1")
    playlist = controls.session.layers["layer_1"].playlist
    assert playlist.paths == ()

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1"), keydown(pygame.K_RIGHT))
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1"), keydown(pygame.K_LEFT))
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1"), keydown(pygame.K_PAGEDOWN))
    assert changed == []
    assert playlist.index == 0


def test_track_preset_dir_in_repeat_row_kinds() -> None:
    assert RowKind.TRACK_PRESET_DIR in REPEAT_ROW_KINDS


def test_ctrl_preset_steps_by_ten_wrapping() -> None:
    changed: list[tuple[str, int]] = []
    controls = make_controls(("layer_1",))
    current_dir = Path("/tmp/presets/drums")
    paths = tuple(current_dir / f"preset-{i:02d}.milk" for i in range(12))
    controls.session.layers["layer_1"].playlist = PresetPlaylist(
        current_dir=current_dir, paths=paths, index=5
    )
    controls._layer_bindings = noop_layer_bindings(
        on_preset_change=lambda stem, pl: changed.append((stem, pl.index))
    )

    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1")
    playlist = controls.session.layers["layer_1"].playlist

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1"), keydown(pygame.K_PAGEUP))
    assert playlist.index == 3
    assert changed == [("layer_1", 3)]

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1"), keydown(pygame.K_PAGEDOWN))
    assert playlist.index == 5
    assert changed[-1] == ("layer_1", 5)


def test_empty_playlist_view_state() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        empty_dir = root / "empty"
        empty_dir.mkdir()
        controls = _controls_with_playlist(root, empty_dir)
        view = controls.build_view_state(paused=False)
        block = view.tracks["layer_1"]
        assert block.preset_label == "NO PRESETS FOUND"
        assert block.preset_empty is True


def test_move_mode_colors_focused_track_header() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    view = controls.build_view_state(paused=False)
    header = RowDescriptor(RowKind.TRACK_HEADER, slot="layer_2")
    controls.focus_descriptor = header
    assert press_layer_row(controls, header, keydown(_MOVE_MODE_KEY)) is True

    view = controls.build_view_state(paused=False)
    header_row = RowDescriptor(RowKind.TRACK_HEADER, slot="layer_2")
    child_row = RowDescriptor(RowKind.TRACK_PRESET, slot="layer_2")
    assert _row_value_color(view, header_row) == palette().move_mode
    assert _row_value_color(view, child_row) == palette().move_mode


def test_move_mode_colors_preset_list_item() -> None:
    controls = make_controls(("layer_1",))
    layer = controls.session.layers["layer_1"]
    layer.preset_switching = "on"
    layer.preset_switching_trigger = "timer"
    layer.preset_list = entries("/tmp/presets/a.milk", "/tmp/presets/b.milk")

    item = RowDescriptor(
        RowKind.TRACK_PRESET_LIST_ITEM, slot="layer_1", preset_index=0
    )
    sibling = RowDescriptor(
        RowKind.TRACK_PRESET_LIST_ITEM, slot="layer_1", preset_index=1
    )
    controls.focus_descriptor = item
    assert press_layer_row(controls, item, keydown(_MOVE_MODE_KEY)) is True
    assert controls.preset_list.move_mode_preset == ("layer_1", 0)

    view = controls.build_view_state(paused=False)
    assert _row_value_color(view, item) == palette().move_mode
    assert _row_value_color(view, sibling) != palette().move_mode


def test_preset_list_move_keeps_inspector_selection_on_moved_row() -> None:
    controls = make_controls(("layer_1",))
    layer = controls.session.layers["layer_1"]
    layer.preset_switching = "on"
    layer.preset_switching_trigger = "timer"
    layer.preset_list = entries(
        "/tmp/presets/a.milk",
        "/tmp/presets/b.milk",
        "/tmp/presets/c.milk",
    )
    first = RowDescriptor(
        RowKind.TRACK_PRESET_LIST_ITEM, slot="layer_1", preset_index=0
    )
    controls.shell_focus.inspector_cursor = first
    controls.preset_list.enter_move_mode("layer_1", 0)

    controls.preset_list.move_item_to(2)

    assert layer.preset_list[2].path == "/tmp/presets/a.milk"
    assert controls.shell_focus.inspector_cursor == RowDescriptor(
        RowKind.TRACK_PRESET_LIST_ITEM, slot="layer_1", preset_index=2
    )
    assert controls.shell_focus.inspector_command_id is None


def test_preset_list_enter_auditions_item_and_resumes() -> None:
    controls = make_controls(("layer_1",))
    auditioned: list[tuple[str, int]] = []
    resumed: list[str] = []

    def audition(slot: str, index: int) -> None:
        auditioned.append((slot, index))

    def resume(slot: str) -> None:
        resumed.append(slot)

    controls.preset_list.audition = audition
    controls.preset_list.resume = resume
    layer = controls.session.layers["layer_1"]
    layer.preset_switching = "on"
    layer.preset_switching_trigger = "timer"
    layer.switching_paused = True
    layer.preset_list = entries(
        "/tmp/presets/a.milk",
        "/tmp/presets/b.milk",
        "/tmp/presets/c.milk",
    )
    item = RowDescriptor(
        RowKind.TRACK_PRESET_LIST_ITEM, slot="layer_1", preset_index=2
    )

    assert press_layer_row(controls, item, keydown(pygame.K_RETURN)) is True
    assert auditioned == [("layer_1", 2)]

    layer.locked = True
    assert press_layer_row(controls, item, keydown(pygame.K_RETURN)) is True
    assert auditioned == [("layer_1", 2)]

    layer.locked = False
    controls.shell_focus.selected_id = layer_page_node_id(
        "layer_1", "milkdrop_preset"
    )
    command_by_id("layers.resume_switching").run(controls)
    assert resumed == ["layer_1"]

    layer.locked = True
    controls.shell_focus.selected_id = layer_page_node_id(
        "layer_1", "milkdrop_preset"
    )
    command_by_id("layers.resume_switching").run(controls)
    assert resumed == ["layer_1"]


def test_active_preset_list_item_uses_highlight_color() -> None:
    controls = make_controls(("layer_1",))
    layer = controls.session.layers["layer_1"]
    layer.preset_switching = "on"
    layer.preset_switching_trigger = "timer"
    a = Path("/tmp/presets/list-a.milk").resolve()
    b = Path("/tmp/presets/list-b.milk").resolve()
    layer.preset_list = entries(str(a), str(b))
    layer.auto_preset_path = b

    controls.focus_descriptor = RowDescriptor(RowKind.OVERLAYS_HEADER)
    view = controls.build_view_state(paused=False)
    assert view.tracks["layer_1"].active_preset_list_index == 1
    active_row = RowDescriptor(
        RowKind.TRACK_PRESET_LIST_ITEM, slot="layer_1", preset_index=1
    )
    idle_row = RowDescriptor(
        RowKind.TRACK_PRESET_LIST_ITEM, slot="layer_1", preset_index=0
    )
    assert _row_value_color(view, active_row) == palette().highlight
    assert _row_value_color(view, idle_row) == palette().value

    layer.auto_preset_path = a
    view = controls.build_view_state(paused=False)
    assert view.tracks["layer_1"].active_preset_list_index == 0
    assert _row_value_color(view, active_row) == palette().value
    assert _row_value_color(view, idle_row) == palette().highlight


def test_first_preset_list_item_highlighted_when_auto_unset() -> None:
    controls = make_controls(("layer_1",))
    layer = controls.session.layers["layer_1"]
    layer.preset_switching = "on"
    layer.preset_switching_trigger = "projectm"
    listed = Path("/tmp/user/presets/copy-a.milk").resolve()
    layer.preset_list = entries(str(listed))
    layer.auto_preset_path = None
    controls.focus_descriptor = RowDescriptor(RowKind.OVERLAYS_HEADER)
    view = controls.build_view_state(paused=False)
    assert view.tracks["layer_1"].active_preset_list_index == 0
    item_row = RowDescriptor(
        RowKind.TRACK_PRESET_LIST_ITEM, slot="layer_1", preset_index=0
    )
    assert _row_value_color(view, item_row) == palette().highlight


def test_row_value_color_dim_for_focused_empty_preset() -> None:
    state = TuningViewState(
        layer_z_order=("layer_1",),
        tracks={
            "layer_1": make_track_block(
                stem="drums",
                preset_dir_label="empty/",
                preset_label="NO PRESETS FOUND",
                blend_mode="screen",
                opacity_pct=50,
                audio_gain=1.0,
                effects={},
                preset_empty=True,
            )
        },
        paused=False,
        position_sec=0.0,
        focus_cursor=MainFocus(
            RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1")
        ),
        move_mode_slot=None,
        notification_message=None,
        notification_remaining_sec=0.0,
    )
    preset_row = RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1")
    assert _row_value_color(state, preset_row) == palette().disabled


def test_preset_overlay_shows_directory_and_position() -> None:
    controls = make_controls(("layer_1",))
    view = controls.build_view_state(paused=False)
    block = view.tracks["layer_1"]
    assert block.preset_dir_label == "layer_1/"
    assert block.preset_label == "preset-0.milk"
    assert block.preset_position == "1/3"

    controls.session.layers["layer_1"].playlist.index = 1
    view = controls.build_view_state(paused=False)
    assert view.tracks["layer_1"].preset_label == "preset-1.milk"
    assert view.tracks["layer_1"].preset_position == "2/3"


def test_scan_file_anchor_builds_parent_directory_playlist() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        preset_dir = root / "pack" / "Aurora"
        preset_dir.mkdir(parents=True)
        first = preset_dir / "alpha.milk"
        second = preset_dir / "beta.milk"
        first.write_text("milk")
        second.write_text("milk")

        playlist = scan_preset_playlist(second)
        assert playlist.current_dir == preset_dir.resolve()
        assert playlist.paths == (first.resolve(), second.resolve())
        assert playlist.index == 1
        assert preset_filename_display(playlist) == "beta.milk"
        assert preset_position_display(playlist) == "2/2"
        assert playlist.directory_display(root) == DirectoryDisplay(
            "pack/Aurora/", "1/1", True, False
        )


def test_l_toggles_lock() -> None:
    controls = make_controls(("layer_1",))
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1")
    assert controls.session.layers["layer_1"].locked is False

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1"), keydown(pygame.K_l))
    assert controls.session.layers["layer_1"].locked is True

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1"), keydown(pygame.K_l))
    assert controls.session.layers["layer_1"].locked is False


def test_l_toggles_overlay_lock() -> None:
    controls = make_controls(("layer_1",))
    controls.focus_descriptor = RowDescriptor(RowKind.OVERLAYS_HEADER)
    assert controls.session.overlays.locked is False
    _press_focused(controls, keydown(pygame.K_l))
    assert controls.session.overlays.locked is True
    _press_focused(controls, keydown(pygame.K_l))
    assert controls.session.overlays.locked is False


def test_l_toggles_post_fx_lock() -> None:
    controls = make_controls(("layer_1",))
    controls.focus_descriptor = RowDescriptor(RowKind.POST_FX_HEADER)
    assert controls.session.post_fx.locked is False
    _press_focused(controls, keydown(pygame.K_l))
    assert controls.session.post_fx.locked is True


def test_l_toggles_timeline_lock() -> None:
    controls = make_controls(("layer_1",))
    assert controls.session.timeline.locked is False
    assert _press_timeline_hotkey(controls, pygame.K_l) is True
    assert controls.session.timeline.locked is True


def test_l_refused_on_timeline_header_while_recording() -> None:
    controls = make_controls(("layer_1",))
    controls.session.timeline.recording = True
    _press_timeline_hotkey(controls, pygame.K_l)
    assert controls.session.timeline.locked is False


def test_overlay_lock_blocks_e_enable_disable() -> None:
    controls = make_controls(("layer_1",))
    controls.session.overlays.locked = True
    controls.focus_descriptor = RowDescriptor(RowKind.OVERLAYS_HEADER)
    assert controls.session.overlays.opening_card.enabled is True
    _press_focused(controls, keydown(pygame.K_e))
    assert controls.session.overlays.opening_card.enabled is True


def test_overlay_lock_allows_preview() -> None:
    controls = make_controls(("layer_1",))
    controls.session.overlays.locked = True
    controls.focus_descriptor = RowDescriptor(RowKind.OVERLAYS_HEADER)
    _press_focused(controls, keydown(pygame.K_v))
    assert controls.session.overlay_preview is True


def test_overlay_locked_skips_children_in_nav() -> None:
    controls = make_controls(("layer_1",))
    controls.session.overlays.locked = True
    view = controls.build_view_state(paused=False)
    position_row = RowDescriptor(
        RowKind.OVERLAY_CARD_POSITION, card="opening_card"
    )
    assert _row_value_color(view, position_row) == palette().locked
    assert RowKind.OVERLAY_CARD_POSITION in _page_kinds(
        view, "overlay.opening_card"
    )


def test_timeline_locked_dims_inspector_children() -> None:
    controls = make_controls(("layer_1",))
    controls.session.timeline.enabled = True
    controls.session.timeline.locked = True
    view = controls.build_view_state(paused=False)
    assert _row_value_color(
        view, RowDescriptor(RowKind.TIMELINE_PLACEMENT_SNAP)
    ) == palette().locked
    assert RowKind.TIMELINE_PLACEMENT_SNAP in _page_kinds(view, "timeline.grid")


def test_locked_blocks_enable_disable() -> None:
    controls = make_controls(("layer_1",))
    controls.session.layers["layer_1"].locked = True
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1")
    assert controls.session.layers["layer_1"].enabled is True

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1"), keydown(pygame.K_e))
    assert controls.session.layers["layer_1"].enabled is True

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1"), keydown(pygame.K_e))
    assert controls.session.layers["layer_1"].enabled is True


def test_ctrl_arrow_on_value_row_does_not_change_value() -> None:
    controls = make_controls(("layer_1",))
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.MIXER_CHANNEL, slot="layer_1")
    before = controls.session.layers["layer_1"].opacity_pct
    _press_focused(controls, keydown(pygame.K_RIGHT, mod=pygame.KMOD_CTRL))
    _press_focused(controls, keydown(pygame.K_LEFT, mod=pygame.KMOD_SHIFT))
    assert controls.session.layers["layer_1"].opacity_pct == before


def test_e_toggles_each_enable_header() -> None:
    controls = make_controls(("layer_1",))
    view = controls.build_view_state(paused=False)

    assert controls.session.layers["layer_1"].enabled is True
    press_layer_row(
        controls,
        RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1"),
        keydown(pygame.K_e),
    )
    assert controls.session.layers["layer_1"].enabled is False

    controls.focus_descriptor = RowDescriptor(RowKind.OVERLAYS_HEADER)
    assert controls.session.overlays.opening_card.enabled is True
    _press_focused(controls, keydown(pygame.K_e))
    assert controls.session.overlays.opening_card.enabled is True
    assert controls.session.overlays.closing_card.enabled is True

    view = controls.build_view_state(paused=False)
    card_row = RowDescriptor(RowKind.OVERLAY_CARD_HEADER, card="opening_card")
    controls.focus_descriptor = _desc(view, card_row)
    _press_focused(controls, keydown(pygame.K_e))
    assert controls.session.overlays.opening_card.enabled is False

    controls.focus_descriptor = RowDescriptor(RowKind.POST_FX_FADE_HEADER)
    assert controls.session.post_fx.fade.enabled is True
    _press_focused(controls, keydown(pygame.K_e))
    assert controls.session.post_fx.fade.enabled is False

    # Layout has no on/off: E on its header leaves the mode alone.
    controls.focus_descriptor = RowDescriptor(RowKind.LAYOUT_HEADER)
    _press_focused(controls, keydown(pygame.K_e))
    assert controls.session.layout.mode == "stack"

    controls.focus_descriptor = RowDescriptor(RowKind.TIMELINE_HEADER)
    assert controls.session.timeline.enabled is False
    _press_focused(controls, keydown(pygame.K_e))
    assert controls.session.timeline.enabled is True


def test_v_toggles_overlay_preview() -> None:
    controls = make_controls(("layer_1",))
    controls.focus_descriptor = RowDescriptor(RowKind.OVERLAYS_HEADER)
    _press_focused(controls, keydown(pygame.K_v))
    assert controls.session.overlay_preview is True
    _press_focused(controls, keydown(pygame.K_v))
    assert controls.session.overlay_preview is False


def test_locked_headers_block_e() -> None:
    controls = make_controls(("layer_1",))
    controls.session.post_fx.locked = True
    controls.session.layout.locked = True
    controls.session.timeline.locked = True
    controls.focus_descriptor = RowDescriptor(RowKind.POST_FX_FADE_HEADER)
    _press_focused(controls, keydown(pygame.K_e))
    assert controls.session.post_fx.fade.enabled is True
    controls.focus_descriptor = RowDescriptor(RowKind.TIMELINE_HEADER)
    _press_focused(controls, keydown(pygame.K_e))
    assert controls.session.timeline.enabled is False


def test_locked_blocks_move_mode() -> None:
    controls = make_controls(("layer_1",))
    controls.session.layers["layer_1"].locked = True
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1")
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1"), keydown(_MOVE_MODE_KEY))
    assert controls.layer_lifecycle.move_mode_slot is None


def test_locked_sub_rows_use_locked_color() -> None:
    controls = make_controls(("layer_1",))
    controls.session.layers["layer_1"].locked = True
    view = controls.build_view_state(paused=False)
    header_row = _row(view, "layer_1", RowKind.TRACK_HEADER)
    preset_dir_row = _row(view, "layer_1", RowKind.TRACK_PRESET_DIR)
    assert _row_value_color(view, header_row) == palette().value
    assert _row_value_color(view, preset_dir_row) == palette().locked


def test_locked_disabled_layer_sub_rows_prefer_locked_color() -> None:
    controls = make_controls(("layer_1",))
    controls.session.layers["layer_1"].locked = True
    controls.session.layers["layer_1"].enabled = False
    view = controls.build_view_state(paused=False)
    header_row = _row(view, "layer_1", RowKind.TRACK_HEADER)
    preset_dir_row = _row(view, "layer_1", RowKind.TRACK_PRESET_DIR)
    assert _row_value_color(view, header_row) == palette().disabled
    assert _row_value_color(view, preset_dir_row) == palette().locked


def test_only_the_layers_own_switch_dims_its_rows() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    session = controls.session
    session.layout.auto_visibility = False

    def dir_color() -> tuple[int, int, int]:
        view = controls.build_view_state(paused=False)
        return _row_value_color(view, _row(view, "layer_1", RowKind.TRACK_PRESET_DIR))

    session.solo_slot = "layer_2"
    assert not controls.build_view_state(paused=False).tracks["layer_1"].visible
    assert dir_color() == palette().value
    session.solo_slot = None
    session.layers["layer_1"].enabled = False
    assert dir_color() == palette().disabled
    # The timeline ignores the switch, and a layer it hides stays lit.
    session.timeline.enabled = True
    assert not controls.build_view_state(paused=False).tracks["layer_1"].visible
    assert dir_color() == palette().value


def test_locked_not_toggleable_during_move_mode() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_HEADER, slot="layer_2")
    assert controls.session.layers["layer_2"].locked is False

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_HEADER, slot="layer_2"), keydown(_MOVE_MODE_KEY))
    assert controls.layer_lifecycle.move_mode_slot == "layer_2"

    controls.handle_move_mode_keydown(keydown(pygame.K_l))
    assert controls.session.layers["layer_2"].locked is False


def test_ctrl_quick_nav_blocked_during_move_mode() -> None:
    controls = make_controls(("layer_1", "layer_2", "layer_3"))
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_HEADER, slot="layer_2")
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_HEADER, slot="layer_2"), keydown(_MOVE_MODE_KEY))
    assert controls.layer_lifecycle.move_mode_slot == "layer_2"

    controls.handle_move_mode_keydown(keydown(pygame.K_UP, mod=pygame.KMOD_CTRL))
    assert controls.session.layer_z_order == ["layer_2", "layer_1", "layer_3"]
    assert controls.focus_descriptor == RowDescriptor(
        RowKind.TRACK_HEADER, slot="layer_2"
    )


def test_effect_pulse_clamps() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    pulse = RowDescriptor(
        RowKind.TRACK_EFFECT, slot="layer_1", effect_id="pulse", driver_slug="onset"
    )
    bass_pulse = RowDescriptor(
        RowKind.TRACK_EFFECT,
        slot="layer_2",
        effect_id="pulse",
        driver_slug="sub_bass",
    )
    for _ in range(120):
        press_layer_row(controls, pulse, keydown(pygame.K_RIGHT))
    assert controls.session.layers["layer_1"].effects["pulse"]["onset"] == 100

    for _ in range(120):
        press_layer_row(controls, pulse, keydown(pygame.K_LEFT))
    assert "pulse" not in controls.session.layers["layer_1"].effects

    for _ in range(20):
        press_layer_row(controls, bass_pulse, keydown(pygame.K_RIGHT))
    assert controls.session.layers["layer_2"].effects["pulse"]["sub_bass"] == 20


def test_effect_pulse_row_label() -> None:
    controls = make_controls(("layer_1",))
    controls.session.layers["layer_1"].effects = {"pulse": {"onset": 35}}
    view = controls.build_view_state(paused=False)
    pulse_row = _row(
        view, "layer_1", RowKind.TRACK_EFFECT, effect_id="pulse", driver_slug="onset"
    )
    assert _row_text(view, pulse_row) == "pulse (onset): 35%"


def test_effects_page_links_to_the_mixer() -> None:
    controls = make_controls(("layer_1",))
    page = layer_page_node_id("layer_1", LAYER_PAGE_EFFECTS)
    heading = RowDescriptor(RowKind.TRACK_EFFECTS_HEADER, slot="layer_1")

    def kinds() -> list[RowKind]:
        view = controls.build_view_state(paused=False)
        return [
            row.descriptor.kind
            for row in build_inspector_rows(view, page)
            if row.descriptor is not None
        ]

    note = RowDescriptor(RowKind.TRACK_MIXER_NOTE, slot="layer_1")
    view = controls.build_view_state(paused=False)
    assert row_label(view, heading) == "effects"
    assert RowKind.TRACK_MIXER_NOTE in kinds()
    assert RowKind.MIXER_CHANNEL not in kinds()
    layer = controls.session.layers["layer_1"]
    assert format_row_value(view, note) == f"{layer.blend_mode}, {layer.opacity_pct}%"

    controls.session.layout.mode = "split"
    view = controls.build_view_state(paused=False)
    assert RowKind.TRACK_MIXER_NOTE in kinds()
    assert format_row_value(view, note) == "full strength (split)"


def test_mixer_note_opens_the_mixer_on_its_card() -> None:
    controls = make_controls(("layer_1",))
    note = RowDescriptor(RowKind.TRACK_MIXER_NOTE, slot="layer_1")
    row_spec(RowKind.TRACK_MIXER_NOTE).apply_action(controls, note)
    assert controls.shell_focus.selected_id == "layout.mixer"
    assert controls.shell_focus.inspector_cursor == RowDescriptor(
        RowKind.MIXER_CHANNEL, slot="layer_1"
    )


def test_split_note_opens_the_layers_mixer_card() -> None:
    controls = make_controls(("layer_1",))
    controls.session.layout.mode = "split"
    note = RowDescriptor(RowKind.TRACK_MIXER_NOTE, slot="layer_1")
    row_spec(RowKind.TRACK_MIXER_NOTE).apply_action(controls, note)
    assert controls.shell_focus.selected_id == "layout.mixer"
    assert controls.shell_focus.inspector_cursor == RowDescriptor(
        RowKind.MIXER_CHANNEL, slot="layer_1"
    )


def test_format_mmss() -> None:
    assert format_mmss(0) == "00:00"
    assert format_mmss(42.7) == "00:42"
    assert format_mmss(222) == "03:42"
    assert format_mmss(-5) == "00:00"


def test_mod_shift_detects_shift_modifier() -> None:
    assert mod_shift(pygame.KMOD_SHIFT)
    assert mod_shift(pygame.KMOD_LSHIFT)
    assert not mod_shift(0)
    assert not mod_shift(pygame.KMOD_CTRL)


def test_s_enters_solo() -> None:
    solo_calls: list[str | None] = []
    controls = make_controls(("layer_1", "layer_2"))
    controls._layer_bindings = noop_layer_bindings(
        on_solo_change=lambda: solo_calls.append(controls.session.solo_slot)
    )

    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1")
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1"), keydown(pygame.K_s))
    assert controls.session.solo_slot == "layer_1"
    assert solo_calls == ["layer_1"]
    state = controls.build_view_state(paused=False)
    assert state.solo_active is True
    assert state.solo_slot == "layer_1"


def test_s_switches_solo_target() -> None:
    controls = make_controls(("layer_1", "layer_2"))

    press_layer_row(
        controls,
        RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1"),
        keydown(pygame.K_s),
    )
    assert controls.session.solo_slot == "layer_1"

    press_layer_row(
        controls,
        RowDescriptor(RowKind.TRACK_HEADER, slot="layer_2"),
        keydown(pygame.K_s),
    )
    assert controls.session.solo_slot == "layer_2"


def test_s_exits_solo_only_for_active_target() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    drums = RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1")
    bass = RowDescriptor(RowKind.TRACK_HEADER, slot="layer_2")

    press_layer_row(controls, drums, keydown(pygame.K_s))
    assert controls.session.solo_slot == "layer_1"

    press_layer_row(controls, bass, keydown(pygame.K_s))
    assert controls.session.solo_slot == "layer_2"

    press_layer_row(controls, drums, keydown(pygame.K_s))
    assert controls.session.solo_slot == "layer_1"

    press_layer_row(controls, drums, keydown(pygame.K_s))
    assert controls.session.solo_slot is None


def test_save_blocked_while_solo_active() -> None:
    controls = make_controls(("layer_1",))
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1")
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1"), keydown(pygame.K_s))

    stderr = io.StringIO()
    with patch("sys.stderr", stderr):
        command_by_id("file.save").run(controls)
    assert stderr.getvalue() == ""
    assert controls.build_view_state(paused=False).solo_active is True
    assert command_by_id("file.save").enabled(command_context(controls)) is False


def test_solo_visibility_icon_same_width_as_normal() -> None:
    line_h = 17
    soloed = render_visibility_icon(enabled=True, solo=True, line_height=line_h)
    normal = render_visibility_icon(enabled=True, solo=False, line_height=line_h)
    assert soloed.get_width() == normal.get_width()
    assert soloed.get_at((1, 1))[:3] == palette().solo_bg


def test_try_quit_clean_session_returns_true_immediately() -> None:
    controls = make_controls(("layer_1",))
    assert controls.try_quit() is True


def test_try_quit_dirty_opens_dialog_and_blocks_exit() -> None:
    controls = make_controls(("layer_1",))
    mutate_dirty(controls)
    assert controls.try_quit() is False
    modal_view = controls.modal_host.view_state()
    assert modal_view is not None
    assert modal_view.kind == ModalKind.UNSAVED_QUIT
    assert modal_view.focus_index == 0


def test_try_quit_dont_save_sets_pending_exit() -> None:
    controls = make_controls(("layer_1",))
    mutate_dirty(controls)
    controls.try_quit()
    controls.handle_modal_keydown(keydown(pygame.K_RIGHT))
    controls.handle_modal_keydown(keydown(pygame.K_RETURN))
    assert controls.consume_pending_exit() is True
    assert controls.consume_pending_exit() is False
    assert not controls.modal_host.active


def test_try_quit_cancel_and_escape_stay() -> None:
    controls = make_controls(("layer_1",))
    mutate_dirty(controls)
    controls.try_quit()

    controls.handle_modal_keydown(keydown(pygame.K_RIGHT))
    controls.handle_modal_keydown(keydown(pygame.K_RIGHT))
    controls.handle_modal_keydown(keydown(pygame.K_RETURN))
    assert controls.pending_exit is False
    assert controls.consume_pending_switch() is False
    assert controls.config_dirty
    assert not controls.modal_host.active

    controls.try_quit()
    controls.handle_modal_keydown(keydown(pygame.K_ESCAPE))
    assert controls.pending_exit is False
    assert controls.consume_pending_switch() is False
    assert controls.config_dirty
    assert not controls.modal_host.active


def test_try_quit_save_writes_immediately() -> None:
    launch_path = Path("/tmp/projects/my-track/cleave-viz.yaml")
    writes: list[Path] = []
    controls = make_controls(("layer_1",), launch_config_path=launch_path)
    controls._config_save._on_save_config = lambda path: writes.append(path) or path.name
    mutate_dirty(controls)

    controls.try_quit()
    modal_view = controls.modal_host.view_state()
    assert modal_view is not None
    assert modal_view.kind == ModalKind.UNSAVED_QUIT
    controls.handle_modal_keydown(keydown(pygame.K_RETURN))
    assert writes == [launch_path]
    assert not controls.modal_host.active
    assert not controls.config_dirty
    assert controls.try_quit() is True


def test_stem_row_cycles_sources() -> None:
    controls = make_controls(("layer_1",))
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_STEM, slot="layer_1")
    assert controls.session.layers["layer_1"].stem == "drums"

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_STEM, slot="layer_1"), keydown(pygame.K_RIGHT))
    assert controls.session.layers["layer_1"].stem == "bass"

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_STEM, slot="layer_1"), keydown(pygame.K_LEFT))
    assert controls.session.layers["layer_1"].stem == "drums"


def test_stem_change_clears_effects() -> None:
    controls = make_controls(("layer_1",))
    controls.session.layers["layer_1"].effects = {"pulse": {"onset": 50}}
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_STEM, slot="layer_1")

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_STEM, slot="layer_1"), keydown(pygame.K_RIGHT))
    assert controls.session.layers["layer_1"].effects == {}


def test_locked_blocks_stem_change() -> None:
    controls = make_controls(("layer_1",))
    controls.session.layers["layer_1"].locked = True
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_STEM, slot="layer_1")
    assert controls.session.layers["layer_1"].stem == "drums"

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_STEM, slot="layer_1"), keydown(pygame.K_RIGHT))
    assert controls.session.layers["layer_1"].stem == "drums"


def test_locked_blocks_preset_dir_enter_and_backspace() -> None:
    root, siblings = _make_sibling_dir_tree(2)
    controls = _controls_with_playlist(root, siblings[0])
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1")
    playlist = controls.session.layers["layer_1"].playlist
    child = siblings[0] / "child"

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_RETURN))
    assert playlist.current_dir.resolve() == child.resolve()

    controls.session.layers["layer_1"].locked = True

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_BACKSPACE))
    assert playlist.current_dir.resolve() == child.resolve()

    controls.session.layers["layer_1"].locked = False
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_BACKSPACE))
    assert playlist.current_dir.resolve() == siblings[0].resolve()

    controls.session.layers["layer_1"].locked = True
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_RETURN))
    assert playlist.current_dir.resolve() == siblings[0].resolve()


def test_cycle_stem_to_full_mix() -> None:
    controls = make_controls(("layer_1",))
    controls.session.layers["layer_1"].stem = "other"
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_STEM, slot="layer_1")

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_STEM, slot="layer_1"), keydown(pygame.K_RIGHT))
    assert controls.session.layers["layer_1"].stem == "full_mix"

    view = controls.build_view_state(paused=False)
    assert _row_text(view, _row(view, "layer_1", RowKind.TRACK_STEM)) == (
        "driving stem: full-mix"
    )


def test_project_render_size_applies_live_once_after_steps_settle() -> None:
    controls = make_controls(("layer_1",))
    apply = MagicMock()
    controls.layer_lifecycle.apply_visualiser_resolution = apply

    controls.project.adjust_width(forward=True, large=False)
    controls.tick(VISUALISER_RESOLUTION_SETTLE_SEC / 2)
    controls.project.adjust_height(forward=True, large=False)
    controls.tick(VISUALISER_RESOLUTION_SETTLE_SEC / 2)
    controls.tick(VISUALISER_RESOLUTION_SETTLE_SEC / 2)
    apply.assert_not_called()

    controls.tick(VISUALISER_RESOLUTION_SETTLE_SEC)
    apply.assert_called_once_with((1930, 1090))
    controls.tick(VISUALISER_RESOLUTION_SETTLE_SEC)
    apply.assert_called_once_with((1930, 1090))


def test_project_render_size_step_and_back_does_not_apply() -> None:
    controls = make_controls(("layer_1",))
    apply = MagicMock()
    controls.layer_lifecycle.apply_visualiser_resolution = apply

    controls.project.adjust_width(forward=True, large=False)
    controls.tick(VISUALISER_RESOLUTION_SETTLE_SEC / 2)
    controls.project.adjust_width(forward=False, large=False)
    for _ in range(4):
        controls.tick(VISUALISER_RESOLUTION_SETTLE_SEC)
    apply.assert_not_called()


def test_project_resolution_set_directly_applies_live() -> None:
    controls = make_controls(("layer_1",))
    apply = MagicMock()
    controls.layer_lifecycle.apply_visualiser_resolution = apply

    # Revert and editor-mode reloads write the session directly.
    resolution = controls.session.project.resolution
    resolution.width, resolution.height = 1080, 1920
    controls.tick(0.0)
    controls.tick(VISUALISER_RESOLUTION_SETTLE_SEC)
    apply.assert_called_once_with((1080, 1920))


def test_settings_preview_quality_writes_user_config_without_dirty(
    tmp_path: Path,
) -> None:
    user_path = tmp_path / "config.yaml"
    controls = make_controls(("layer_1",))
    controls.cfg.user_config_path = user_path
    assert not controls.config_dirty
    command_by_id("view.preview_quality.balanced").run(controls)
    assert controls.cfg.editor.preview_quality == "balanced"
    assert not controls.config_dirty
    assert user_path.is_file()
    assert load_user_config(user_path).editor.preview_quality == "balanced"


def test_settings_adjust_notification_display() -> None:
    controls = make_controls(("layer_1",))
    assert (
        controls.cfg.editor.notification_display_sec
        == DEFAULT_NOTIFICATION_DISPLAY_SEC
    )
    controls.focus_descriptor = RowDescriptor(RowKind.SETTINGS_UI_NOTIFICATION_DISPLAY)

    _press_focused(controls, keydown(pygame.K_RIGHT))
    assert (
        controls.cfg.editor.notification_display_sec
        == DEFAULT_NOTIFICATION_DISPLAY_SEC + 1
    )
    _press_focused(controls, keydown(pygame.K_PAGEDOWN))
    assert (
        controls.cfg.editor.notification_display_sec
        == DEFAULT_NOTIFICATION_DISPLAY_SEC + 1 - 5
    )

    _press_focused(controls, keydown(pygame.K_PAGEDOWN))
    assert controls.cfg.editor.notification_display_sec == 1

    _press_focused(controls, keydown(pygame.K_LEFT))
    assert controls.cfg.editor.notification_display_sec == 0

    for _ in range(25):
        _press_focused(controls, keydown(pygame.K_RIGHT))
    assert controls.cfg.editor.notification_display_sec == 20


def test_settings_notification_display_change_does_not_mark_project_config_dirty() -> None:
    controls = make_controls(("layer_1",))
    assert not controls.config_dirty
    _expand_settings_ui(controls)
    controls.focus_descriptor = RowDescriptor(RowKind.SETTINGS_UI_NOTIFICATION_DISPLAY)
    _press_focused(controls, keydown(pygame.K_RIGHT))
    assert not controls.config_dirty


def test_settings_notification_display_writes_user_config_without_dirty(
    tmp_path: Path,
) -> None:
    user_path = tmp_path / "config.yaml"
    controls = make_controls(("layer_1",))
    controls.cfg.user_config_path = user_path
    assert not controls.config_dirty
    _expand_settings_ui(controls)
    controls.focus_descriptor = RowDescriptor(RowKind.SETTINGS_UI_NOTIFICATION_DISPLAY)
    _press_focused(controls, keydown(pygame.K_RIGHT))
    assert not controls.config_dirty
    assert user_path.is_file()
    loaded = load_user_config(user_path)
    assert (
        loaded.editor.notification_display_sec
        == controls.cfg.editor.notification_display_sec
    )


def test_settings_audio_latency_writes_user_config_without_dirty(
    tmp_path: Path,
) -> None:
    user_path = tmp_path / "config.yaml"
    controls = make_controls(("layer_1",))
    controls.cfg.user_config_path = user_path
    assert not controls.config_dirty
    _expand_settings_preview(controls)
    controls.focus_descriptor = RowDescriptor(RowKind.SETTINGS_AUDIO_LATENCY_MS)
    _press_focused(controls, keydown(pygame.K_RIGHT))
    assert not controls.config_dirty
    assert user_path.is_file()
    loaded = load_user_config(user_path)
    assert loaded.editor.audio_latency_ms == controls.cfg.editor.audio_latency_ms


def test_settings_tap_latency_steps_below_zero_and_reaches_the_player(
    tmp_path: Path,
) -> None:
    user_path = tmp_path / "config.yaml"
    controls = make_controls(("layer_1",))
    controls.cfg.user_config_path = user_path
    _expand_settings_preview(controls)
    controls.focus_descriptor = RowDescriptor(RowKind.SETTINGS_TAP_LATENCY_MS)
    _press_focused(controls, keydown(pygame.K_LEFT))
    assert controls.cfg.editor.tap_latency_ms == -10
    assert controls.playback.player._tap_latency_sec == pytest.approx(-0.01)
    assert not controls.config_dirty
    assert load_user_config(user_path).editor.tap_latency_ms == -10


def test_settings_audio_latency_leaves_tap_latency_alone(tmp_path: Path) -> None:
    controls = make_controls(("layer_1",))
    controls.cfg.user_config_path = tmp_path / "config.yaml"
    _expand_settings_preview(controls)
    controls.focus_descriptor = RowDescriptor(RowKind.SETTINGS_AUDIO_LATENCY_MS)
    _press_focused(controls, keydown(pygame.K_RIGHT))
    assert controls.cfg.editor.audio_latency_ms == 10
    assert controls.cfg.editor.tap_latency_ms == 0
    assert controls.playback.player._tap_latency_sec == 0.0


def test_settings_step_column_sides(tmp_path: Path) -> None:
    controls = make_controls(("layer_1",))
    user_path = tmp_path / "user.yaml"
    controls.cfg.user_config_path = user_path
    selected_id = controls.shell_focus.selected_id
    inspector_cursor = controls.shell_focus.inspector_cursor
    focus_cursor = controls.focus_cursor
    assert controls.cfg.editor.navigator_side == DEFAULT_NAVIGATOR_SIDE == "right"
    assert controls.cfg.editor.help_side == DEFAULT_HELP_SIDE == "right"
    assert not controls.config_dirty

    controls.settings.step_navigator_side(forward=True)
    assert controls.cfg.editor.navigator_side == "right"
    controls.settings.step_navigator_side(forward=False)
    assert controls.cfg.editor.navigator_side == "left"
    controls.settings.step_navigator_side(forward=False)
    assert controls.cfg.editor.navigator_side == "left"
    controls.settings.step_help_side(forward=False)
    assert controls.cfg.editor.help_side == "left"
    view = controls.build_view_state(paused=False).settings
    assert view.navigator_side == "left"
    assert view.help_side == "left"
    loaded = load_user_config(user_path).editor
    assert loaded.navigator_side == "left"
    assert loaded.help_side == "left"
    assert not controls.config_dirty
    assert controls.shell_focus.selected_id == selected_id
    assert controls.shell_focus.inspector_cursor == inspector_cursor
    assert controls.focus_cursor is focus_cursor


def test_settings_set_shell_column_widths_clamps_and_persists(tmp_path: Path) -> None:
    controls = make_controls(("layer_1",))
    user_path = tmp_path / "user.yaml"
    controls.cfg.user_config_path = user_path
    selected_id = controls.shell_focus.selected_id
    inspector_cursor = controls.shell_focus.inspector_cursor
    focus_cursor = controls.focus_cursor
    navigator_side = controls.cfg.editor.navigator_side
    help_side = controls.cfg.editor.help_side
    assert not controls.config_dirty

    controls.settings.set_shell_column_widths(40, 8)
    assert controls.cfg.editor.inspector_width == MIN_INSPECTOR_WIDTH
    assert controls.cfg.editor.help_width == MIN_HELP_WIDTH
    assert controls.cfg.editor.navigator_side == navigator_side
    assert controls.cfg.editor.help_side == help_side
    assert controls.shell_focus.selected_id == selected_id
    assert controls.shell_focus.inspector_cursor == inspector_cursor
    assert controls.focus_cursor is focus_cursor
    assert not controls.config_dirty
    loaded = load_user_config(user_path)
    assert loaded.editor.inspector_width == MIN_INSPECTOR_WIDTH
    assert loaded.editor.help_width == MIN_HELP_WIDTH

    controls.settings.set_shell_column_widths(510, 360)
    assert controls.cfg.editor.inspector_width == 510
    assert controls.cfg.editor.help_width == 360
    assert controls.cfg.editor.navigator_side == navigator_side
    assert controls.cfg.editor.help_side == help_side
    loaded = load_user_config(user_path)
    assert loaded.editor.inspector_width == 510
    assert loaded.editor.help_width == 360
    assert "navigator_width" not in user_path.read_text(encoding="utf-8")
    assert not controls.config_dirty


def test_settings_reset_splitter_resets_only_that_size(tmp_path: Path) -> None:
    controls = make_controls(("layer_1",))
    controls.cfg.user_config_path = tmp_path / "user.yaml"
    settings = controls.settings
    settings.set_shell_column_widths(510, 360)
    settings.set_navigator_height(200)
    settings.set_timeline_height(300)

    settings.reset_splitter("insp")
    assert controls.cfg.editor.inspector_width == DEFAULT_INSPECTOR_WIDTH
    assert controls.cfg.editor.help_width == 360
    settings.reset_splitter("help")
    assert controls.cfg.editor.help_width == DEFAULT_HELP_WIDTH
    settings.reset_splitter("nav")
    assert controls.cfg.editor.navigator_height == 0
    assert controls.cfg.editor.timeline_height == 300
    settings.reset_splitter("timeline")
    assert controls.cfg.editor.timeline_height == 0
    assert not controls.config_dirty


def test_reset_panel_layout_resets_every_size_and_persists(tmp_path: Path) -> None:
    controls = make_controls(("layer_1",))
    user_path = tmp_path / "user.yaml"
    controls.cfg.user_config_path = user_path
    settings = controls.settings
    settings.set_shell_column_widths(510, 360)
    settings.set_navigator_height(200)
    settings.set_timeline_height(300)

    command_by_id("view.reset_panel_layout").run(controls)
    editor = load_user_config(user_path).editor
    assert editor.inspector_width == DEFAULT_INSPECTOR_WIDTH
    assert editor.help_width == DEFAULT_HELP_WIDTH
    assert editor.navigator_height == 0
    assert editor.timeline_height == 0
    assert not controls.config_dirty


def test_default_inspector_width_grows_only_above_100_percent() -> None:
    assert default_inspector_width(80) == DEFAULT_INSPECTOR_WIDTH
    assert default_inspector_width(100) == DEFAULT_INSPECTOR_WIDTH
    assert default_inspector_width(150) == round(DEFAULT_INSPECTOR_WIDTH * 1.5)
    assert default_inspector_width(200) == DEFAULT_INSPECTOR_WIDTH * 2


def test_default_help_width_matches_stack_at_every_scale() -> None:
    assert DEFAULT_HELP_WIDTH == DEFAULT_INSPECTOR_WIDTH
    for percent in (80, 100, 130, 150, 200):
        assert default_help_width(percent) == default_inspector_width(percent)


def test_help_resets_follow_scaled_stack_default(tmp_path: Path) -> None:
    controls = make_controls(("layer_1",))
    controls.cfg.user_config_path = tmp_path / "user.yaml"
    settings = controls.settings
    try:
        settings.set_ui_scale(150)
        assert controls.cfg.editor.help_width == default_inspector_width(150)
        settings.set_shell_column_widths(700, 400)
        settings.reset_splitter("help")
        assert controls.cfg.editor.help_width == default_inspector_width(150)
        settings.set_shell_column_widths(700, 400)
        settings.reset_panel_layout()
        assert (
            controls.cfg.editor.help_width
            == controls.cfg.editor.inspector_width
            == default_inspector_width(150)
        )
    finally:
        set_ui_scale_percent(DEFAULT_UI_SCALE)


def test_ui_scale_change_resets_stack_width_to_scaled_default(
    tmp_path: Path,
) -> None:
    controls = make_controls(("layer_1",))
    controls.cfg.user_config_path = tmp_path / "user.yaml"
    settings = controls.settings
    assert controls.cfg.editor.inspector_width == DEFAULT_INSPECTOR_WIDTH
    try:

        settings.adjust_ui_scale(forward=True, large=True)
        assert controls.cfg.editor.ui_scale == 150
        assert controls.cfg.editor.inspector_width == default_inspector_width(150)
        settings.adjust_ui_scale(forward=False, large=False)
        assert controls.cfg.editor.inspector_width == default_inspector_width(140)
        settings.adjust_ui_scale(forward=False, large=True)
        settings.adjust_ui_scale(forward=False, large=False)
        assert controls.cfg.editor.ui_scale == 80
        assert controls.cfg.editor.inspector_width == DEFAULT_INSPECTOR_WIDTH

        settings.set_shell_column_widths(530, controls.cfg.editor.help_width)
        settings.adjust_ui_scale(forward=True, large=True)
        assert controls.cfg.editor.inspector_width == default_inspector_width(130)
        settings.set_shell_column_widths(530, controls.cfg.editor.help_width)
        settings.reset_splitter("insp")
        assert controls.cfg.editor.inspector_width == default_inspector_width(130)
    finally:
        set_ui_scale_percent(DEFAULT_UI_SCALE)


def test_move_mode_swap_calls_apply_preview_resolutions() -> None:
    controls, layer_manager = make_controls_with_manager(("layer_1", "layer_2", "layer_3"))
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_HEADER, slot="layer_2")
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_HEADER, slot="layer_2"), keydown(_MOVE_MODE_KEY))
    layer_manager.apply_preview_resolutions.reset_mock()

    controls.handle_move_mode_keydown(keydown(pygame.K_UP))

    layer_manager.apply_preview_resolutions.assert_called_once()


def test_default_focus_is_timeline_header() -> None:
    controls = make_controls(("layer_1",))
    assert controls.focus_descriptor == RowDescriptor(RowKind.TIMELINE_HEADER)


def test_projectm_mode_allows_preset_browse() -> None:
    controls = make_controls(("layer_1",))
    controls.session.layers["layer_1"].preset_switching = "on"
    changed: list[str] = []
    controls._layer_bindings = noop_layer_bindings(
        on_preset_change=lambda slot, _pl: changed.append(slot)
    )
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1")
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1"), keydown(pygame.K_RIGHT))
    assert changed == ["layer_1"]

    root, siblings = _make_sibling_dir_tree(3)
    dir_controls = _controls_with_playlist(root, siblings[0])
    dir_controls.session.layers["layer_1"].preset_switching = "on"
    dir_controls.focus_descriptor = RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1")
    playlist = dir_controls.session.layers["layer_1"].playlist
    press_layer_row(dir_controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_RIGHT))
    assert playlist.current_dir.resolve() == siblings[1].resolve()


def test_persistent_and_timed_notifications_stack() -> None:
    from cleave.viz.panel_notification import NOTIFICATION_ATTENTION_DURATION_SEC
    from cleave.viz.preset_switching import EMPTY_PRESET_LIST_NOTIFICATION

    controls = make_controls(("layer_1",))
    with patch.object(time, "monotonic", return_value=1000.0):
        controls._notification_host.set_persistent(EMPTY_PRESET_LIST_NOTIFICATION)
        controls.show_notification("Saved")
        controls.build_view_state(paused=False)
    with patch.object(
        time,
        "monotonic",
        return_value=1000.0 + NOTIFICATION_ATTENTION_DURATION_SEC + 0.1,
    ):
        view = controls.build_view_state(paused=False)

    assert view.persistent_notification_message == EMPTY_PRESET_LIST_NOTIFICATION
    assert view.notification_message == "Saved"


def test_preset_duration_ctrl_step_is_ten_seconds() -> None:
    controls = make_controls(("layer_1",))
    layer = controls.session.layers["layer_1"]
    layer.preset_switching = "on"
    layer.preset_switching_trigger = "timer"
    duration = RowDescriptor(RowKind.TRACK_PRESET_DURATION, slot="layer_1")
    controls.session.layers["layer_1"].preset_duration = 30.0

    press_layer_row(controls, duration, keydown(pygame.K_RIGHT))
    assert controls.session.layers["layer_1"].preset_duration == 31.0

    press_layer_row(controls, duration, keydown(pygame.K_PAGEUP))
    assert controls.session.layers["layer_1"].preset_duration == 41.0


def test_hard_cut_enabled_steps_and_hides_child_rows() -> None:
    controls = make_controls(("layer_1",))
    controls.session.layers["layer_1"].preset_switching = "on"
    controls.session.layers["layer_1"].preset_switching_trigger = "projectm"
    switched: list[str] = []
    controls._layer_bindings = noop_layer_bindings(
        on_preset_switching_change=lambda slot: switched.append(slot)
    )
    enabled = RowDescriptor(RowKind.TRACK_HARD_CUT_ENABLED, slot="layer_1")
    assert RowKind.TRACK_HARD_CUT_DURATION in _inspector_kinds(controls, "layer_1")
    assert RowKind.TRACK_HARD_CUT_SENSITIVITY in _inspector_kinds(controls, "layer_1")
    assert controls.session.layers["layer_1"].hard_cut_enabled is True

    press_layer_row(controls, enabled, keydown(pygame.K_RIGHT))
    assert controls.session.layers["layer_1"].hard_cut_enabled is True
    assert switched == []

    press_layer_row(controls, enabled, keydown(pygame.K_LEFT))
    assert controls.session.layers["layer_1"].hard_cut_enabled is False
    assert switched == ["layer_1"]
    assert RowKind.TRACK_HARD_CUT_DURATION not in _inspector_kinds(controls, "layer_1")

    press_layer_row(controls, enabled, keydown(pygame.K_RIGHT))
    assert controls.session.layers["layer_1"].hard_cut_enabled is True
    assert RowKind.TRACK_HARD_CUT_DURATION in _inspector_kinds(controls, "layer_1")


def test_easter_egg_steps_with_standard_and_large_increments() -> None:
    controls = make_controls(("layer_1",))
    controls.session.layers["layer_1"].preset_switching = "on"
    controls.session.layers["layer_1"].preset_switching_trigger = "projectm"
    switched: list[str] = []
    controls._layer_bindings = noop_layer_bindings(
        on_preset_switching_change=lambda slot: switched.append(slot)
    )
    egg = RowDescriptor(RowKind.TRACK_EASTER_EGG, slot="layer_1")
    controls.session.layers["layer_1"].easter_egg = 1.0

    press_layer_row(controls, egg, keydown(pygame.K_RIGHT))
    assert controls.session.layers["layer_1"].easter_egg == pytest.approx(1.01)
    assert switched == ["layer_1"]

    press_layer_row(controls, egg, keydown(pygame.K_PAGEUP))
    assert controls.session.layers["layer_1"].easter_egg == pytest.approx(1.11)


def test_preset_start_clean_cycles_yes_no() -> None:
    controls = make_controls(("layer_1",))
    controls.session.layers["layer_1"].preset_switching = "on"
    controls.session.layers["layer_1"].preset_switching_trigger = "timer"
    start_clean = RowDescriptor(RowKind.TRACK_PRESET_START_CLEAN, slot="layer_1")
    assert controls.session.layers["layer_1"].preset_start_clean is False

    press_layer_row(controls, start_clean, keydown(pygame.K_RIGHT))
    assert controls.session.layers["layer_1"].preset_start_clean is True

    press_layer_row(controls, start_clean, keydown(pygame.K_LEFT))
    assert controls.session.layers["layer_1"].preset_start_clean is False


def test_hard_cut_sensitivity_steps_like_audio_gain() -> None:
    controls = make_controls(("layer_1",))
    controls.session.layers["layer_1"].preset_switching = "on"
    controls.session.layers["layer_1"].preset_switching_trigger = "projectm"
    controls.session.layers["layer_1"].hard_cut_enabled = True
    sensitivity = RowDescriptor(RowKind.TRACK_HARD_CUT_SENSITIVITY, slot="layer_1")
    controls.session.layers["layer_1"].hard_cut_sensitivity = 1.5

    press_layer_row(controls, sensitivity, keydown(pygame.K_RIGHT))
    assert controls.session.layers["layer_1"].hard_cut_sensitivity == pytest.approx(
        1.51
    )

    press_layer_row(controls, sensitivity, keydown(pygame.K_PAGEUP))
    assert controls.session.layers["layer_1"].hard_cut_sensitivity == pytest.approx(
        1.61
    )


def _focus_preset_file_row(controls: TuningControls) -> Path:
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1")
    current = controls.session.layers["layer_1"].playlist.current
    assert current is not None
    current.parent.mkdir(parents=True, exist_ok=True)
    current.write_text("milk", encoding="utf-8")
    return current


def _focus_user_preset_item_row(
    controls: TuningControls, project_dir: Path
) -> tuple[RowDescriptor, Path]:
    layer = controls.session.layers["layer_1"]
    layer.preset_switching = "on"
    layer.preset_switching_trigger = "timer"
    path = project_dir / "user-preset-0.milk"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("milk", encoding="utf-8")
    layer.preset_list = entries(str(path))
    desc = RowDescriptor(
        RowKind.TRACK_PRESET_LIST_ITEM,
        slot="layer_1",
        preset_index=0,
    )
    controls.focus_descriptor = desc
    return desc, path


def test_f_on_preset_file_toggles_favourite() -> None:
    controls = make_controls(("layer_1",))
    current = _focus_preset_file_row(controls)
    mock_curation = MagicMock()
    controls._preset_curation = mock_curation

    preset = RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1")
    assert press_layer_row(controls, preset, keydown(pygame.K_f)) is True

    mock_curation.toggle_favourite.assert_called_once_with(current)


def test_b_on_preset_file_prompts_blacklist() -> None:
    controls = make_controls(("layer_1",))
    current = _focus_preset_file_row(controls)
    mock_curation = MagicMock()
    controls._preset_curation = mock_curation

    preset = RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1")
    assert press_layer_row(controls, preset, keydown(pygame.K_b)) is True

    mock_curation.toggle_blacklist.assert_called_once_with("layer_1", current)


def test_f_on_user_preset_item_toggles_favourite(tmp_path: Path) -> None:
    controls = make_controls(("layer_1",))
    desc, path = _focus_user_preset_item_row(controls, tmp_path)
    mock_curation = MagicMock()
    controls._preset_curation = mock_curation

    assert press_layer_row(controls, desc, keydown(pygame.K_f)) is True

    mock_curation.toggle_favourite.assert_called_once_with(path)


def test_b_on_user_preset_item_prompts_blacklist(tmp_path: Path) -> None:
    controls = make_controls(("layer_1",))
    desc, path = _focus_user_preset_item_row(controls, tmp_path)
    mock_curation = MagicMock()
    controls._preset_curation = mock_curation

    assert press_layer_row(controls, desc, keydown(pygame.K_b)) is True

    mock_curation.toggle_blacklist.assert_called_once_with("layer_1", path)


def test_f_b_not_on_preset_dir() -> None:
    controls = make_controls(("layer_1",))
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1")
    mock_curation = MagicMock()
    controls._preset_curation = mock_curation

    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_f))
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"), keydown(pygame.K_b))
    mock_curation.toggle_favourite.assert_not_called()
    mock_curation.toggle_blacklist.assert_not_called()


def test_f_b_blocked_when_layer_locked() -> None:
    controls = make_controls(("layer_1",))
    _focus_preset_file_row(controls)
    controls.session.layers["layer_1"].locked = True
    mock_curation = MagicMock()
    controls._preset_curation = mock_curation

    preset = RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1")
    assert press_layer_row(controls, preset, keydown(pygame.K_f)) is True
    assert press_layer_row(controls, preset, keydown(pygame.K_b)) is True
    mock_curation.toggle_favourite.assert_not_called()
    mock_curation.toggle_blacklist.assert_not_called()


def test_f_b_allowed_in_projectm_mode() -> None:
    controls = make_controls(("layer_1",))
    controls.session.layers["layer_1"].preset_switching = "on"
    current = _focus_preset_file_row(controls)
    mock_curation = MagicMock()
    controls._preset_curation = mock_curation

    preset = RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1")
    assert press_layer_row(controls, preset, keydown(pygame.K_f)) is True

    mock_curation.toggle_favourite.assert_called_once_with(current)


def test_f_b_ignored_on_non_preset_rows() -> None:
    controls = make_controls(("layer_1",))
    controls.focus_descriptor = RowDescriptor(RowKind.OVERLAYS_HEADER)
    mock_curation = MagicMock()
    controls._preset_curation = mock_curation

    _press_focused(controls, keydown(pygame.K_f))
    _press_focused(controls, keydown(pygame.K_b))
    mock_curation.toggle_favourite.assert_not_called()
    mock_curation.toggle_blacklist.assert_not_called()


def test_drop_song_marker_does_not_select_or_steal_focus() -> None:
    controls = make_controls(("layer_1",))
    prior_focus = RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1")
    controls.focus_descriptor = prior_focus
    controls.playback.player.seek(15.0)
    controls.song_markers.drop()
    markers = controls.session.song_markers
    assert markers.times == [0.0, 15.0]
    assert markers.markers == [SongMarker(0.0), SongMarker(15.0, "standard")]
    assert markers.selected_index is None
    assert controls.focus_descriptor == prior_focus


def test_song_marker_left_right_steps_type() -> None:
    controls = make_controls(("layer_1",))
    controls.session.timeline.panel_open = True
    markers = controls.session.song_markers
    markers.markers = [SongMarker(26.02, "standard")]
    _focus_inspector_kind(controls, RowKind.SONG_MARKER_ITEM, marker_index=0)
    controls.clear_config_dirty()

    view = controls.build_view_state(paused=False)
    row = RowDescriptor(RowKind.SONG_MARKER_ITEM, marker_index=0)
    assert _row_text(view, row) == "00:26.02: -"

    assert _press_focused(controls, keydown(pygame.K_RIGHT)) is True
    assert markers.markers[0].marker_type == "intro"
    assert controls.config_dirty
    view = controls.build_view_state(paused=False)
    row = RowDescriptor(RowKind.SONG_MARKER_ITEM, marker_index=0)
    assert _row_text(view, row) == "00:26.02: intro"

    assert _press_focused(controls, keydown(pygame.K_RIGHT)) is True
    assert markers.markers[0].marker_type == "verse"
    assert _press_focused(controls, keydown(pygame.K_LEFT)) is True
    assert markers.markers[0].marker_type == "intro"


def test_song_marker_combo_pick_sets_type_in_one_change() -> None:
    controls = make_controls(("layer_1",))
    markers = controls.session.song_markers
    markers.markers = [SongMarker(26.02, "standard")]
    desc = RowDescriptor(RowKind.SONG_MARKER_ITEM, marker_index=0)
    view = controls.build_view_state(paused=False)
    choice = row_spec(RowKind.SONG_MARKER_ITEM).choice
    assert choice is not None
    assert choice.labels() == (
        "-",
        "intro",
        "verse",
        "build",
        "chorus",
        "drop",
        "breakdown",
        "bridge",
        "outro",
    )
    assert choice.index(view, desc) == 0

    assert apply_field_choice(controls, desc, 3) is True
    assert markers.markers[0].marker_type == "build"


def test_drop_song_marker_insert_preserves_prior_selection_by_time() -> None:
    """Insert before the selected marker remaps selected_index by prior time."""
    controls = make_controls(("layer_1",))
    markers = controls.session.song_markers
    markers.times = [20.0, 40.0]
    markers.selected_index = 1
    controls.playback.player.seek(10.0)
    controls.song_markers.drop()
    assert markers.times == [10.0, 20.0, 40.0]
    # Prior selection was 40.0 at index 1; after insert it is index 2.
    assert markers.selected_index == 2


def test_drop_song_marker_replace_non_selected_does_not_select_replaced() -> None:
    controls = make_controls(("layer_1",))
    markers = controls.session.song_markers
    markers.times = [10.0, 40.0]
    markers.selected_index = 0
    controls.playback.player.seek(41.0)
    controls.song_markers.drop()
    assert markers.times == [10.0, 41.0]
    assert markers.selected_index == 0


def test_drop_song_marker_replace_selected_keeps_that_slot() -> None:
    controls = make_controls(("layer_1",))
    markers = controls.session.song_markers
    markers.times = [10.0, 40.0]
    markers.selected_index = 1
    controls.playback.player.seek(41.0)
    controls.song_markers.drop()
    assert markers.times == [10.0, 41.0]
    assert markers.selected_index == 1


def test_enter_on_song_marker_seeks() -> None:
    controls = make_controls(("layer_1",))
    controls.session.timeline.panel_open = True
    controls.session.song_markers.times = [10.0, 40.0]
    _focus_inspector_kind(controls, RowKind.SONG_MARKER_ITEM, marker_index=1)
    controls.playback.player.seek(0.0)
    assert _press_focused(controls, keydown(pygame.K_RETURN)) is True
    assert controls.playback.player.audible_position_sec() == 40.0


def test_delete_song_marker_opens_confirm_modal() -> None:
    controls = make_controls(("layer_1",))
    controls.session.timeline.panel_open = True
    markers = controls.session.song_markers
    markers.times = [5.0, 15.0, 25.0]
    markers.selected_index = 1
    _focus_inspector_kind(controls, RowKind.SONG_MARKER_ITEM, marker_index=1)
    assert _press_focused(controls, keydown(pygame.K_DELETE)) is True
    modal_view = controls.modal_host.view_state()
    assert modal_view is not None
    assert modal_view.kind == ModalKind.CONFIRM
    assert modal_view.options == ("Delete marker", "Cancel")
    assert modal_view.message == "Delete song marker 00:15.00?"
    assert markers.times == [5.0, 15.0, 25.0]
    assert markers.selected_index == 1


def test_delete_song_marker_confirm_removes_and_adjusts_selection() -> None:
    controls = make_controls(("layer_1",))
    controls.session.timeline.panel_open = True
    markers = controls.session.song_markers
    markers.times = [5.0, 15.0, 25.0]
    markers.selected_index = 1
    _focus_inspector_kind(controls, RowKind.SONG_MARKER_ITEM, marker_index=1)
    assert _press_focused(controls, keydown(pygame.K_DELETE)) is True
    controls.handle_modal_keydown(keydown(pygame.K_LEFT))
    controls.handle_modal_keydown(keydown(pygame.K_RETURN))
    assert not controls.modal_host.active
    assert markers.times == [5.0, 25.0]
    assert markers.selected_index == 1
    assert controls.shell_focus.inspector_cursor == RowDescriptor(
        RowKind.SONG_MARKER_ITEM, marker_index=1
    )
    view = controls.build_view_state(paused=False)
    assert view.notification_message == "Song marker removed 00:15.00"


def test_delete_song_marker_cancel_leaves_unchanged() -> None:
    controls = make_controls(("layer_1",))
    controls.session.timeline.panel_open = True
    markers = controls.session.song_markers
    markers.times = [5.0, 15.0, 25.0]
    markers.selected_index = 1
    _focus_inspector_kind(controls, RowKind.SONG_MARKER_ITEM, marker_index=1)
    assert _press_focused(controls, keydown(pygame.K_DELETE)) is True
    controls.handle_modal_keydown(keydown(pygame.K_ESCAPE))
    assert not controls.modal_host.active
    assert markers.times == [5.0, 15.0, 25.0]
    assert markers.selected_index == 1
    assert controls.shell_focus.inspector_cursor == RowDescriptor(
        RowKind.SONG_MARKER_ITEM, marker_index=1
    )


def test_up_down_syncs_song_marker_selected_index() -> None:
    controls = make_controls(("layer_1",))
    controls.session.timeline.panel_open = True
    markers = controls.session.song_markers
    markers.times = [5.0, 15.0]
    markers.selected_index = 0
    _focus_inspector_kind(controls, RowKind.SONG_MARKER_ITEM, marker_index=0)
    assert _press_focused(controls, keydown(pygame.K_DOWN)) is True
    assert markers.selected_index == 1
    assert controls.shell_focus.inspector_cursor == RowDescriptor(
        RowKind.SONG_MARKER_ITEM, marker_index=1
    )
    assert _press_focused(controls, keydown(pygame.K_UP)) is True
    assert markers.selected_index == 0


def _song_markers(*times: float) -> tuple[SongMarker, ...]:
    return tuple(SongMarker(t) for t in times)


def _project_with_markers(tmp_path: Path, markers: tuple[float, ...] = ()) -> Path:
    project = tmp_path / "song"
    project.mkdir()
    write_manifest(
        project,
        slug="song",
        mix_filename="song.flac",
        original_path=tmp_path / "source.flac",
        demucs_model="htdemucs",
        song_markers=markers,
    )
    assert load_manifest(project).song_markers == _song_markers(*markers)
    return project


def test_drop_song_marker_does_not_write_project_yaml(tmp_path: Path) -> None:
    project = _project_with_markers(tmp_path, (10.0,))
    controls = make_controls(("layer_1",), project_dir=project)
    controls.session.song_markers.times = [10.0]
    controls.clear_config_dirty()
    controls.playback.player.seek(25.0)
    controls.song_markers.drop()
    assert controls.session.song_markers.times == [10.0, 25.0]
    assert load_manifest(project).song_markers == _song_markers(10.0)
    assert controls.config_dirty


def test_delete_song_marker_does_not_write_project_yaml(tmp_path: Path) -> None:
    project = _project_with_markers(tmp_path, (5.0, 15.0, 25.0))
    controls = make_controls(("layer_1",), project_dir=project)
    markers = controls.session.song_markers
    markers.times = [5.0, 15.0, 25.0]
    markers.selected_index = 1
    controls.clear_config_dirty()
    controls.session.timeline.panel_open = True
    _focus_inspector_kind(controls, RowKind.SONG_MARKER_ITEM, marker_index=1)
    assert _press_focused(controls, keydown(pygame.K_DELETE)) is True
    controls.handle_modal_keydown(keydown(pygame.K_LEFT))
    controls.handle_modal_keydown(keydown(pygame.K_RETURN))
    assert markers.times == [5.0, 25.0]
    assert load_manifest(project).song_markers == _song_markers(5.0, 15.0, 25.0)
    assert controls.config_dirty


def test_marker_only_edit_marks_dirty_and_save_clears(tmp_path: Path) -> None:
    project = _project_with_markers(tmp_path, ())
    controls = make_controls(("layer_1",), project_dir=project)
    assert not controls.config_dirty

    controls.playback.player.seek(12.5)
    controls.song_markers.drop()
    assert controls.config_dirty
    assert load_manifest(project).song_markers == ()

    save_now(controls)

    assert not controls.config_dirty
    assert load_manifest(project).song_markers == _song_markers(0.0, 12.5)


def test_save_flushes_song_markers(tmp_path: Path) -> None:
    project = _project_with_markers(tmp_path, (8.0,))
    launch = project / "cleave-viz.yaml"
    launch.write_text("editor: {}\n", encoding="utf-8")
    writes: list[Path] = []
    controls = make_controls(
        ("layer_1",),
        project_dir=project,
        launch_config_path=launch,
    )
    controls.session.song_markers.times = [8.0]
    controls.clear_config_dirty()
    controls._config_save._on_save_config = (
        lambda path: writes.append(path) or path.name
    )

    controls.playback.player.seek(40.0)
    controls.song_markers.drop()
    assert controls.config_dirty
    assert load_manifest(project).song_markers == _song_markers(8.0)

    save_now(controls)

    assert writes == [launch]
    assert load_manifest(project).song_markers == _song_markers(8.0, 40.0)
    assert not controls.config_dirty


def test_quit_discard_leaves_project_markers_unchanged(tmp_path: Path) -> None:
    project = _project_with_markers(tmp_path, (10.0, 20.0))
    controls = make_controls(("layer_1",), project_dir=project)
    controls.session.song_markers.times = [10.0, 20.0]
    controls.clear_config_dirty()

    controls.playback.player.seek(55.0)
    controls.song_markers.drop()
    assert controls.config_dirty

    assert controls.try_quit() is False
    modal = controls.modal_host.view_state()
    assert modal is not None
    assert modal.kind == ModalKind.UNSAVED_QUIT
    controls.handle_modal_keydown(keydown(pygame.K_RIGHT))
    controls.handle_modal_keydown(keydown(pygame.K_RETURN))
    assert controls.consume_pending_exit() is True
    assert load_manifest(project).song_markers == _song_markers(10.0, 20.0)


def test_save_flushes_markers_to_project_yaml(tmp_path: Path) -> None:
    project = _project_with_markers(tmp_path, ())
    controls = make_controls(("layer_1",), project_dir=project)

    controls.playback.player.seek(3.0)
    controls.song_markers.drop()
    save_now(controls)

    assert load_manifest(project).song_markers == _song_markers(0.0, 3.0)
    assert not controls.config_dirty


def test_song_marker_inspector_open_does_not_mark_dirty() -> None:
    controls = make_controls(("layer_1",))
    assert not controls.config_dirty
    controls.shell_focus.selected_id = "timeline.song_markers"
    assert not controls.config_dirty


def test_no_project_dir_marker_edit_still_marks_dirty() -> None:
    controls = make_controls(("layer_1",), project_dir=None)
    controls.playback.player.seek(1.0)
    controls.song_markers.drop()
    assert controls.config_dirty
    controls.clear_config_dirty()
    assert not controls.config_dirty


def test_drop_song_marker_snaps_to_beat_by_default() -> None:
    controls = make_controls(
        ("layer_1",),
        beat_times=(0.0, 1.0, 2.0),
        bar_times=(0.0, 4.0),
    )
    assert controls.session.timeline.placement_snap == "beat"
    controls.playback.player.seek(0.6)
    controls.song_markers.drop()
    assert controls.session.song_markers.times == [0.0, 1.0]


def test_drop_song_marker_placement_snap_off_keeps_audible_time() -> None:
    controls = make_controls(
        ("layer_1",),
        beat_times=(0.0, 1.0, 2.0),
    )
    controls.session.timeline.placement_snap = "off"
    controls.playback.player.seek(0.6)
    controls.song_markers.drop()
    assert controls.session.song_markers.times == [0.0, 0.6]


def test_drop_song_marker_snaps_to_bar() -> None:
    controls = make_controls(
        ("layer_1",),
        beat_times=(0.0, 1.0, 2.0, 3.0, 4.0),
        bar_times=(0.0, 4.0),
    )
    controls.session.timeline.placement_snap = "bar"
    controls.playback.player.seek(1.5)
    controls.song_markers.drop()
    assert controls.session.song_markers.times == [0.0]


def test_placement_snap_row_steps() -> None:
    controls = make_controls(timeline_enabled=True)
    controls.session.timeline.panel_open = True
    _focus_inspector_kind(controls, RowKind.TIMELINE_PLACEMENT_SNAP)
    view = controls.build_view_state(paused=False)
    row = RowDescriptor(RowKind.TIMELINE_PLACEMENT_SNAP)
    assert controls.session.timeline.placement_snap == "beat"
    assert "beat" in _row_text(view, row)
    assert _press_focused(controls, keydown(pygame.K_RIGHT)) is True
    assert controls.session.timeline.placement_snap == "bar"
    assert _press_focused(controls, keydown(pygame.K_RIGHT)) is True
    assert controls.session.timeline.placement_snap == "bar"
    view = controls.build_view_state(paused=False)
    assert "bar" in _row_text(view, row)
    for _ in range(3):
        assert _press_focused(controls, keydown(pygame.K_LEFT)) is True
    assert controls.session.timeline.placement_snap == "off"


def test_preset_switching_trigger_steps() -> None:
    from tests.support.viz import make_controls, keydown
    import pygame
    from cleave.viz.row_kinds import RowDescriptor, RowKind
    from cleave.viz.focus_nav import MainFocus

    controls = make_controls(("layer_1",))
    layer = controls.session.layers["layer_1"]
    layer.preset_switching = "on"
    layer.preset_switching_trigger = "timer"
    controls.session.timeline.enabled = True
    controls.focus_cursor = MainFocus(
        RowDescriptor(RowKind.TRACK_PRESET_SWITCHING_TRIGGER, slot="layer_1")
    )
    assert layer.preset_switching_trigger == "timer"
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_SWITCHING_TRIGGER, slot="layer_1"), keydown(pygame.K_RIGHT))
    assert layer.preset_switching_trigger == "projectm"
    assert layer.preset_switching == "on"
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_SWITCHING_TRIGGER, slot="layer_1"), keydown(pygame.K_RIGHT))
    assert layer.preset_switching_trigger == "timeline"
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_SWITCHING_TRIGGER, slot="layer_1"), keydown(pygame.K_RIGHT))
    assert layer.preset_switching_trigger == "timeline"
    for _ in range(3):
        press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_SWITCHING_TRIGGER, slot="layer_1"), keydown(pygame.K_LEFT))
    assert layer.preset_switching_trigger == "off"
    assert layer.preset_switching == "off"
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET_SWITCHING_TRIGGER, slot="layer_1"), keydown(pygame.K_LEFT))
    assert layer.preset_switching_trigger == "off"


def test_timeline_trigger_hides_duration_row() -> None:
    controls = make_controls(("layer_1",))
    controls.session.layers["layer_1"].preset_switching = "on"
    controls.session.layers["layer_1"].preset_switching_trigger = "timeline"
    assert RowKind.TRACK_PRESET_DURATION not in _inspector_kinds(controls, "layer_1")


def test_each_clip_while_timeline_off_turns_it_on_and_keeps_the_clip() -> None:
    from tests.support.viz import keydown, noop_layer_bindings
    import pygame
    from cleave.viz.row_kinds import RowDescriptor, RowKind
    from cleave.viz.focus_nav import MainFocus

    controls = make_controls(("layer_1",), duration_sec=120.0)
    controls._layer_bindings = noop_layer_bindings()
    layer = controls.session.layers["layer_1"]
    layer.preset_switching = "on"
    layer.preset_switching_trigger = "projectm"
    layer.preset_duration = 30.0
    layer.preset_list = entries("a.milk", "b.milk")
    controls.session.timeline.enabled = False
    desc = RowDescriptor(RowKind.TRACK_PRESET_SWITCHING_TRIGGER, slot="layer_1")
    controls.focus_cursor = MainFocus(desc)
    press_layer_row(controls, desc, keydown(pygame.K_RIGHT))
    assert layer.preset_switching_trigger == "projectm"
    controls.modal_host.activate_option(0)
    assert layer.preset_switching_trigger == "timeline"
    assert controls.session.timeline.enabled
    cues = controls.session.timeline.lanes["layer_1"].cues
    assert [cue.t for cue in cues] == [0.0]
    assert cues[0].preset.display_name == "a.milk"
    assert [entry.display_name for entry in layer.preset_list] == ["a.milk", "b.milk"]
    assert controls.edit_history.undo() is not None
    assert layer.preset_switching_trigger == "projectm"
    assert not controls.session.timeline.enabled
    assert [entry.display_name for entry in layer.preset_list] == ["a.milk", "b.milk"]


def test_populate_modal_options_keyed_by_timeline_trigger() -> None:
    controls = make_controls(("layer_1",))
    controls.session.layers["layer_1"].preset_switching = "on"
    controls.session.layers["layer_1"].preset_switching_trigger = "timeline"
    controls.session.timeline.enabled = False
    controls.preset_list.project_dir = Path("/tmp/project")
    controls.preset_list.prompt_populate("layer_1")
    view = controls.modal_host.view_state()
    assert view is not None
    assert view.message == "Populate preset list"
    assert view.body == "Gives the layer's clip a new preset."
    labels = list(view.form_rows[0].options)
    assert labels == [
        "shuffled (current directory)",
        "in order (current directory)",
    ]

    controls.modal_host.cancel()
    current = controls.session.layers["layer_1"].playlist.current
    assert current is not None
    current.parent.mkdir(parents=True, exist_ok=True)
    current.write_text("milk", encoding="utf-8")
    controls.session.layers["layer_1"].preset_switching_trigger = "timer"
    controls.session.timeline.enabled = True
    controls.preset_list.prompt_populate("layer_1")
    # 120s song / 30s duration = 4 needed; the browse dir has 1 milk
    view = controls.modal_host.view_state()
    assert view.body == "Replaces the whole list with 1 preset."
    labels = list(view.form_rows[0].options)
    assert labels == [
        "shuffled (current directory)",
        "in order (current directory)",
    ]


def test_step_preset_duration_toasts_when_list_too_short() -> None:
    controls = make_controls(("layer_1",), duration_sec=120.0)
    layer = controls.session.layers["layer_1"]
    layer.preset_switching = "on"
    layer.preset_switching_trigger = "timer"
    layer.preset_duration = 30.0
    layer.preset_list = entries("a.milk", "b.milk", "c.milk", "d.milk")
    noted: list[str] = []
    controls.show_notification = noted.append  # type: ignore[method-assign]
    controls.layer_mutations.step_preset_duration("layer_1", forward=False)
    assert layer.preset_duration == 29.0
    assert noted == ["Layer 1: Preset list may need more presets"]


def test_cycle_preset_switching_trigger_between_list_triggers_is_quiet() -> None:
    controls = make_controls(("layer_1",))
    layer = controls.session.layers["layer_1"]
    layer.preset_switching = "on"
    layer.preset_switching_trigger = "timer"
    layer.preset_list = entries("a.milk")
    noted: list[str] = []
    controls.show_notification = noted.append  # type: ignore[method-assign]
    controls.layer_mutations.step_preset_switching_trigger("layer_1", delta=1)
    assert layer.preset_switching_trigger == "projectm"
    assert noted == []


def test_settings_highlight_new_page_toggles_and_writes_user_config(
    tmp_path: Path,
) -> None:
    user_path = tmp_path / "config.yaml"
    controls = make_controls(("layer_1",))
    controls.cfg.user_config_path = user_path
    assert controls.cfg.editor.highlight_new_page is True
    _expand_settings_ui(controls)
    controls.focus_descriptor = RowDescriptor(RowKind.SETTINGS_UI_HIGHLIGHT_NEW_PAGE)
    _press_focused(controls, keydown(pygame.K_LEFT))
    assert controls.cfg.editor.highlight_new_page is False
    assert not controls.config_dirty
    assert load_user_config(user_path).editor.highlight_new_page is False
    _press_focused(controls, keydown(pygame.K_RIGHT))
    assert controls.cfg.editor.highlight_new_page is True
    assert load_user_config(user_path).editor.highlight_new_page is True


def test_settings_show_tooltips_toggles_gate_and_writes_user_config(
    tmp_path: Path,
) -> None:
    from cleave.viz.tooltips import set_tooltips_enabled, tooltips_enabled

    user_path = tmp_path / "config.yaml"
    controls = make_controls(("layer_1",))
    controls.cfg.user_config_path = user_path
    assert controls.cfg.editor.show_tooltips is True
    _expand_settings_ui(controls)
    controls.focus_descriptor = RowDescriptor(RowKind.SETTINGS_UI_SHOW_TOOLTIPS)
    try:
        _press_focused(controls, keydown(pygame.K_LEFT))
        assert controls.cfg.editor.show_tooltips is False
        assert tooltips_enabled() is False
        assert not controls.config_dirty
        assert load_user_config(user_path).editor.show_tooltips is False
        _press_focused(controls, keydown(pygame.K_RIGHT))
        assert controls.cfg.editor.show_tooltips is True
        assert tooltips_enabled() is True
        assert load_user_config(user_path).editor.show_tooltips is True
    finally:
        set_tooltips_enabled(True)


def test_select_song_marker_opens_its_row_on_the_song_markers_page() -> None:
    controls = make_controls()
    controls.session.song_markers.markers = [SongMarker(10.0), SongMarker(20.0)]
    controls.select_song_marker(1)
    focus = controls.shell_focus
    assert focus.selected_id == "timeline.song_markers"
    assert focus.region is ShellRegion.INSPECTOR
    assert focus.inspector_cursor == RowDescriptor(
        RowKind.SONG_MARKER_ITEM, marker_index=1
    )
    assert controls.session.song_markers.selected_index == 1
    assert controls.session.song_markers.selected_flash_start_ms is not None


def test_applying_a_measured_latency_opens_the_latency_page_on_it(
    tmp_path: Path,
) -> None:
    controls = make_controls(("layer_1",))
    controls.cfg.user_config_path = tmp_path / "config.yaml"
    pairs = (
        (
            controls.av_sync._on_apply_audio_latency,
            RowKind.SETTINGS_AUDIO_LATENCY_MS,
            "audio_latency_ms",
            60,
        ),
        (
            controls.tap_sync._on_apply_tap_latency,
            RowKind.SETTINGS_TAP_LATENCY_MS,
            "tap_latency_ms",
            -20,
        ),
    )
    for apply, kind, field_name, value in pairs:
        controls.navigator.open_page("settings.ui")
        apply(value)
        assert getattr(controls.cfg.editor, field_name) == value
        assert controls.shell_focus.selected_id == "settings.latency"
        assert controls.shell_focus.region is ShellRegion.INSPECTOR
        assert controls.shell_focus.inspector_cursor == RowDescriptor(kind)
        assert controls.shell_focus.inspector_command_id is None


def test_switching_on_keeps_the_layer_preset_and_off_restores_it(
    tmp_path: Path,
) -> None:
    from cleave.preset_playlist import scan_preset_playlist
    from tests.support.preset_list import entries

    pack = tmp_path / "pack"
    pack.mkdir()
    for name in ("a.milk", "b.milk"):
        (pack / name).write_text("milk")
    controls = make_controls(("layer_1",), preset_root=tmp_path)
    layer = controls.session.layers["layer_1"]
    layer.playlist = scan_preset_playlist(pack / "a.milk")
    layer.preset_switching = "off"
    layer.preset_switching_trigger = "off"

    controls.layer_mutations.step_preset_switching_trigger("layer_1", delta=1)
    assert layer.preset_switching_trigger == "timer"
    assert layer.layer_preset == (pack / "a.milk").resolve()

    layer.preset_list = list(entries(str(pack / "a.milk")))
    layer.playlist.next()
    assert layer.playlist.current == (pack / "b.milk").resolve()
    controls.layer_mutations.step_preset_switching_trigger("layer_1", delta=-1)
    assert layer.preset_switching_trigger == "off"
    assert layer.playlist.current == (pack / "a.milk").resolve()


def test_browsing_with_an_empty_list_picks_the_layer_preset(tmp_path: Path) -> None:
    from cleave.config_schema.persist import persisted_session_payload
    from cleave.preset_playlist import scan_preset_playlist
    from tests.support.preset_list import entries

    pack = tmp_path / "pack"
    pack.mkdir()
    for name in ("a.milk", "b.milk", "c.milk"):
        (pack / name).write_text(name)
    controls = make_controls(("layer_1",), preset_root=tmp_path)
    layer = controls.session.layers["layer_1"]
    layer.playlist = scan_preset_playlist(pack / "a.milk")
    layer.layer_preset = layer.playlist.anchor
    layer.preset_switching, layer.preset_switching_trigger = "on", "projectm"

    def saved() -> str:
        payload = persisted_session_payload(controls.cfg, controls.session)
        return payload["layers"]["layer_1"]["preset"]

    controls.layer_mutations.step_preset("layer_1", forward=True, large=False)
    assert saved() == "pack/b.milk"
    # Once a list plays, browsing only previews.
    layer.preset_list = list(entries(str(pack / "a.milk")))
    controls.layer_mutations.step_preset("layer_1", forward=True, large=False)
    assert layer.playlist.current.name == "c.milk"
    assert saved() == "pack/b.milk"


def test_switching_off_goes_back_to_the_tag_the_preset_is_in(tmp_path: Path) -> None:
    from cleave.preset_library import FavouriteTag, PresetLibrary
    from cleave.preset_playlist import playlist_at_collection

    pack = tmp_path / "pack"
    pack.mkdir()
    for name in ("a.milk", "b.milk"):
        (pack / name).write_text(name)
    library = PresetLibrary.in_memory()
    library.index(tmp_path)
    library.add_tag("novelty")
    library.set_tagged(pack / "a.milk", "novelty", True)
    controls = make_controls(("layer_1",), preset_root=tmp_path)
    layer = controls.session.layers["layer_1"]
    layer.playlist = playlist_at_collection(
        FavouriteTag("novelty"), current_dir=pack, catalog=library
    )
    layer.preset_switching = layer.preset_switching_trigger = "off"
    for _ in range(2):
        controls.layer_mutations.step_preset_switching_trigger("layer_1", delta=1)
        controls.layer_mutations.step_preset_switching_trigger("layer_1", delta=-1)
        assert layer.playlist.current == (pack / "a.milk").resolve()
        # The second time the preset has lost the tag, so its own folder shows.
        expected = FavouriteTag("novelty") if library.tags_of(pack / "a.milk") else None
        assert layer.playlist.collection == expected
        library.set_tagged(pack / "a.milk", "novelty", False)


def test_step_stem_cycles_only_the_project_stems() -> None:
    from cleave.stems import stem_sources

    controls = make_controls(("layer_1",))
    layer = controls.session.layers["layer_1"]
    layer.stem = "other"
    controls.layer_mutations.step_stem("layer_1", delta=-1)
    assert layer.stem == "vocals"

    controls.session.stem_sources = stem_sources(6)
    controls.layer_mutations.step_stem("layer_1", delta=1)
    assert layer.stem == "guitar"
    controls.layer_mutations.step_stem("layer_1", delta=1)
    assert layer.stem == "piano"


def test_generate_waits_for_vetted_picks_and_undoes_as_one_step(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    beats = tuple(float(i) for i in range(241))
    controls = make_controls(
        ("layer_1", "layer_2"),
        beat_times=beats,
        bar_times=beats[::4],
        duration_sec=240.0,
    )
    controls.preset_list.project_dir = tmp_path
    prior = copy.deepcopy(controls.session.timeline.lanes)
    pending: list = []
    monkeypatch.setattr(
        controls.pick_vet, "vet", lambda picks, then: pending.append((picks, then))
    )
    _focus_timeline_presets(controls)
    _confirm_timeline_preset(controls)

    # Vetting runs over frames: the edit stays open until it answers.
    assert len(pending) == 1
    assert controls.edit_history.pending
    picks, then = pending[0]
    from cleave.preset_screening.vet import VetResult

    then(VetResult(aligned=[pick.source for pick in picks]))
    assert not controls.edit_history.pending
    assert controls.edit_history.can_undo
    controls.edit_history.undo()
    assert controls.session.timeline.lanes == prior


def test_review_in_curation_opens_the_blacklisted_folder_but_plain_entry_does_not() -> None:
    controls = make_controls(("layer_1",))
    controls.editor_mode.request_enter_curation()
    assert controls.session.settings.editor_mode == "preset_curation"
    assert not controls.preset_browser.active

    controls = make_controls(("layer_1",))
    controls.editor_mode.request_enter_curation(then=controls._browse_curation_blacklist)
    browser = controls.preset_browser.browser
    assert browser is not None
    assert browser.collection == "blacklisted" and browser.blacklist_folder


def test_cancelled_curation_entry_drops_the_follow_up() -> None:
    controls = make_controls(("layer_1",))
    ran: list[bool] = []
    controls._config_save.compute_config_dirty = lambda: True
    controls.editor_mode.request_enter_curation(then=lambda: ran.append(True))
    choose_modal_option(controls, "Cancel")
    assert controls.session.settings.editor_mode != "preset_curation"
    assert ran == []


def test_post_fx_bloom_rows_step_and_clamp() -> None:
    controls = make_controls(("layer_1",))
    bloom = controls.session.post_fx.bloom
    assert bloom.enabled is False
    view = controls.build_view_state(paused=False)

    controls.focus_descriptor = _desc(view, RowDescriptor(RowKind.POST_FX_BLOOM_THRESHOLD))
    threshold = bloom.threshold_pct
    _press_focused(controls, keydown(pygame.K_RIGHT))
    assert bloom.threshold_pct == threshold + 1
    view = controls.build_view_state(paused=False)
    assert view.post_fx.bloom.threshold_pct == bloom.threshold_pct

    controls.focus_descriptor = _desc(view, RowDescriptor(RowKind.POST_FX_BLOOM_RADIUS))
    radius = bloom.radius_pct
    _press_focused(controls, keydown(pygame.K_RIGHT))
    assert bloom.radius_pct == pytest.approx(radius + 0.1)

    controls.post_fx.set_bloom_threshold_pct(140)
    assert bloom.threshold_pct == 100
    controls.post_fx.set_bloom_radius_pct(0.0)
    assert bloom.radius_pct == 0.5
    controls.post_fx.set_bloom_radius_pct(25.0)
    assert bloom.radius_pct == 10.0
    controls.post_fx.set_bloom_strength_pct(-5)
    assert bloom.strength_pct == 0
    controls.post_fx.set_bloom_strength_pct(500)
    assert bloom.strength_pct == 200

    assert bloom.blend == "screen"
    controls.post_fx.step_bloom_blend(delta=1)
    assert bloom.blend == "add"


def test_post_fx_mirror_rows_step_and_clamp() -> None:
    controls = make_controls(("layer_1",))
    mirror = controls.session.post_fx.mirror
    assert mirror.enabled is False
    assert mirror.mode == "horizontal"
    view = controls.build_view_state(paused=False)
    assert view.post_fx.mirror.mode == "horizontal"

    controls.post_fx.step_mirror_mode(delta=1)
    assert mirror.mode == "vertical"
    controls.post_fx.step_mirror_mode(delta=2)
    assert mirror.mode == "kaleidoscope"
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = _desc(view, RowDescriptor(RowKind.POST_FX_MIRROR_SEGMENTS))
    _press_focused(controls, keydown(pygame.K_RIGHT))
    assert mirror.segments == 7

    controls.post_fx.set_mirror_segments(1)
    assert mirror.segments == 2
    controls.post_fx.set_mirror_segments(99)
    assert mirror.segments == 16
    controls.post_fx.set_mirror_rotation_deg(-1)
    assert mirror.rotation_deg == 359
    controls.post_fx.set_mirror_rotation_deg(360)
    assert mirror.rotation_deg == 0
    controls.post_fx.set_mirror_spin_deg_per_sec(-500)
    assert mirror.spin_deg_per_sec == -90
    controls.post_fx.set_mirror_zoom_pct(10)
    assert mirror.zoom_pct == 50
    controls.post_fx.set_mirror_zoom_pct(900)
    assert mirror.zoom_pct == 200
    controls.post_fx.set_mirror_flip(True)
    assert mirror.flip is True


def test_post_fx_mirror_header_toggle_respects_lock() -> None:
    controls = make_controls(("layer_1",))
    pp = controls.session.post_fx
    spec = ROW_SPECS[RowKind.POST_FX_MIRROR_HEADER]
    desc = RowDescriptor(RowKind.POST_FX_MIRROR_HEADER)
    spec.toggle_enabled(controls, desc)
    assert pp.mirror.enabled is True
    pp.locked = True
    spec.toggle_enabled(controls, desc)
    assert pp.mirror.enabled is True


def test_post_fx_colour_rows_step_and_clamp() -> None:
    controls = make_controls(("layer_1",))
    colour = controls.session.post_fx.colour
    assert colour.enabled is False
    assert colour.saturation_pct == 100

    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = _desc(view, RowDescriptor(RowKind.POST_FX_COLOUR_BRIGHTNESS))
    _press_focused(controls, keydown(pygame.K_RIGHT))
    assert colour.brightness_pct == 1
    controls.focus_descriptor = _desc(view, RowDescriptor(RowKind.POST_FX_COLOUR_HUE))
    _press_focused(controls, keydown(pygame.K_LEFT))
    assert colour.hue_deg == -1

    controls.post_fx.set_colour_signed_pct("contrast_pct", 500)
    assert colour.contrast_pct == 100
    controls.post_fx.set_colour_signed_pct("shadows_pct", -500)
    assert colour.shadows_pct == -100
    controls.post_fx.set_colour_saturation_pct(-10)
    assert colour.saturation_pct == 0
    controls.post_fx.set_colour_saturation_pct(999)
    assert colour.saturation_pct == 200
    controls.post_fx.set_colour_hue_deg(400)
    assert colour.hue_deg == 180
    with pytest.raises(ValueError):
        controls.post_fx.set_colour_signed_pct("saturation_pct", 10)


def test_post_fx_colour_temperature_reads_warm_or_cool() -> None:
    controls = make_controls(("layer_1",))
    spec = ROW_SPECS[RowKind.POST_FX_COLOUR_TEMPERATURE]
    desc = RowDescriptor(RowKind.POST_FX_COLOUR_TEMPERATURE)
    view = controls.build_view_state(paused=False)
    assert spec.format_value(view, desc) == "neutral"
    controls.post_fx.set_colour_signed_pct("temperature_pct", 25)
    view = controls.build_view_state(paused=False)
    assert spec.format_value(view, desc) == "warm 25%"
    controls.post_fx.set_colour_signed_pct("temperature_pct", -40)
    view = controls.build_view_state(paused=False)
    assert spec.format_value(view, desc) == "cool 40%"


def test_post_fx_colour_header_toggle_respects_lock() -> None:
    controls = make_controls(("layer_1",))
    pp = controls.session.post_fx
    spec = ROW_SPECS[RowKind.POST_FX_COLOUR_HEADER]
    desc = RowDescriptor(RowKind.POST_FX_COLOUR_HEADER)
    spec.toggle_enabled(controls, desc)
    assert pp.colour.enabled is True
    pp.locked = True
    spec.toggle_enabled(controls, desc)
    assert pp.colour.enabled is True


def test_post_fx_bloom_header_toggle_respects_lock() -> None:
    controls = make_controls(("layer_1",))
    pp = controls.session.post_fx
    spec = ROW_SPECS[RowKind.POST_FX_BLOOM_HEADER]
    desc = RowDescriptor(RowKind.POST_FX_BLOOM_HEADER)
    spec.toggle_enabled(controls, desc)
    assert pp.bloom.enabled is True
    pp.locked = True
    spec.toggle_enabled(controls, desc)
    assert pp.bloom.enabled is True


def test_generate_turns_on_the_clip_cuts_it_uses() -> None:
    beats = tuple(float(i) for i in range(241))
    controls = make_controls(
        ("layer_1", "layer_2"),
        beat_times=beats,
        bar_times=beats[::4],
        duration_sec=240.0,
    )
    tl = controls.session.timeline
    tl.timeline_preset_timeline_cuts = "all soft"
    tl.hard_cut_fades.enabled = False
    tl.soft_cut_fades.enabled = False
    _focus_timeline_presets(controls)
    _confirm_timeline_preset(controls)
    assert tl.soft_cut_fades.enabled is True
    assert tl.hard_cut_fades.enabled is False
    controls.edit_history.undo()
    assert tl.soft_cut_fades.enabled is False


@pytest.mark.parametrize(
    ("cuts", "centred"),
    [("all soft", True), ("mostly soft", True), ("all hard", False), ("none", False)],
)
def test_generate_centres_the_soft_fades_it_uses(cuts: str, centred: bool) -> None:
    beats = tuple(float(i) for i in range(241))
    controls = make_controls(
        ("layer_1", "layer_2"),
        beat_times=beats,
        bar_times=beats[::4],
        duration_sec=240.0,
    )
    tl = controls.session.timeline
    tl.timeline_preset_timeline_cuts = cuts
    tl.soft_cut_fades.crossfade = False
    _focus_timeline_presets(controls)
    _confirm_timeline_preset(controls)
    assert tl.soft_cut_fades.crossfade is centred
    assert tl.hard_cut_fades.crossfade is False
    controls.edit_history.undo()
    assert tl.soft_cut_fades.crossfade is False


def test_generate_by_song_marker_turns_on_both_clip_cuts() -> None:
    beats = tuple(float(i) for i in range(241))
    controls = make_controls(
        ("layer_1", "layer_2"),
        beat_times=beats,
        bar_times=beats[::4],
        duration_sec=240.0,
    )
    controls.session.song_markers.times = [30.0, 90.0]
    tl = controls.session.timeline
    tl.timeline_preset_timeline_cuts = "by song marker"
    tl.hard_cut_fades.enabled = False
    tl.soft_cut_fades.enabled = False
    _focus_timeline_presets(controls)
    _confirm_timeline_preset(controls)
    assert tl.hard_cut_fades.enabled is True
    assert tl.soft_cut_fades.enabled is True


def test_set_cut_type_turns_on_its_clip_cuts() -> None:
    controls = make_controls(("layer_1",))
    tl = controls.session.timeline
    tl.lanes = {"layer_1": _lane(None, (4.0, True), (10.0, False))}
    tl.hard_cut_fades.enabled = False
    tl.soft_cut_fades.enabled = False
    _focus_timeline_set_cut_type(controls)
    _press_focused(controls, keydown(pygame.K_RETURN))
    _set_cut_type(controls, "hard", "all clips")
    assert tl.hard_cut_fades.enabled is True
    assert tl.soft_cut_fades.enabled is False
    controls.edit_history.undo()
    assert tl.hard_cut_fades.enabled is False
