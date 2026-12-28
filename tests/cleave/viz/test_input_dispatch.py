"""Unit tests for layered overlay keyboard dispatch."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pygame
import pytest

from cleave.viz.clip_selection import ClipSelection
from cleave.placement import Placement
from cleave.preset_library import PresetLibrary
from cleave.config_schema.layers import DEFAULT_LAYER_SLOTS
from tests.support.config import TEST_LAYER_STEMS
from cleave.stems import FOUR_STEM_NAMES
from cleave.viz.app import LiveVisualizerRuntime, VisualizerSeed
from cleave.timeline import SlotCue, TimelineLane
from cleave.viz.focus_nav import MainFocus, TimelineFocus
from cleave.viz.inspector import InspectorRow
from cleave.viz.navigator import (
    layer_node_id,
    layer_page_node_id,
    visible_top_level_ids,
)
from cleave.viz.input_dispatch import (
    dispatch_keydown,
    dispatch_keyup,
    dispatch_window_event,
    key_handler_for_runtime,
)
from cleave.viz.shell_focus import ShellRegion
from cleave.viz.controls import SEEK_LONG, SEEK_TINY, TuningControls
from cleave.viz.layer_visibility import armed_recording_level
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.song_markers import SongMarker
from cleave.viz.session import LayerRuntime, TuningSession
from cleave.viz.modal import FormField, FormSpec, ModalHost, ModalKind
from cleave.viz.timeline_controls import TimelineControls
from tests.support.compositor_mock import recording_compositor
from tests.support.viz import (
    keydown,
    make_playlist,
    make_test_cfg,
    own_lanes,
    press_layer_row,
    stub_playback_state,
)


def _make_runtime(
    *,
    submenu_focused: bool = True,
    panel_open: bool = True,
    recording: bool = False,
    help_visible: bool = False,
) -> LiveVisualizerRuntime:
    preset_root = Path("/tmp/presets")
    session = TuningSession(
        layer_z_order=list(DEFAULT_LAYER_SLOTS),
        layers={
            slot: LayerRuntime(
                playlist=make_playlist(slot),
                browse_floor=preset_root / slot,
                stem=TEST_LAYER_STEMS[slot],
                follow_stem=False,
            )
            for slot in DEFAULT_LAYER_SLOTS
        },
    )
    session.timeline.lanes = own_lanes(DEFAULT_LAYER_SLOTS)
    session.help_visible = help_visible
    tl = session.timeline
    tl.panel_open = panel_open
    tl.recording = recording
    if recording:
        tl.armed_slots = {"layer_1"}
        tl.record_start_sec = 0.0
        tl.record_baseline = {"layer_1": True}

    seed = VisualizerSeed(
        project_dir=MagicMock(),
        audio_path=MagicMock(),
        width=1280,
        height=720,
        window_title="test",
        session=session,
        cfg=MagicMock(),
        pcm_bank=MagicMock(),
        duration_sec=120.0,
        signals=None,
        effect_runtime=MagicMock(),
        preset_root=preset_root,
        library=PresetLibrary.in_memory(),
        playlists={},
    )
    playback = stub_playback_state()
    compositor = recording_compositor()
    runtime = LiveVisualizerRuntime(
        seed=seed,
        layers=[],
        layers_by_slot={},
        compositor=compositor,
        post_process=MagicMock(),
        masked_compositor=MagicMock(),
        timeline_overlay=MagicMock(),
        overlay_surface=pygame.Surface((2560, 1440), pygame.SRCALPHA),
        controls=MagicMock(),
        timeline_controls=MagicMock(),
        modal_host=ModalHost(),
        mix_player=MagicMock(),
        playback=playback,
    )
    runtime.controls = TuningControls(
        session,
        make_test_cfg(tuple(FOUR_STEM_NAMES), preset_root=preset_root),
        preset_root=preset_root,
        playback=playback,
        duration_sec=120.0,
    )
    if submenu_focused:
        runtime.controls.set_shell_region(ShellRegion.TIMELINE)
    else:
        runtime.controls.focus_cursor = MainFocus(
            RowDescriptor(RowKind.TIMELINE_HEADER)
        )
    runtime.modal_host = runtime.controls.modal_host
    runtime.timeline_controls = TimelineControls(
        session,
        playback,
        120.0,
        on_exit_submenu=runtime.controls.exit_timeline_submenu,
        on_focus_row=runtime.controls.set_timeline_focus_row,
    )
    return runtime


def test_ctrl_s_saves_immediately_from_timeline_context() -> None:
    runtime = _make_runtime()
    assert dispatch_keydown(
        keydown(pygame.K_s, mod=pygame.KMOD_CTRL),
        runtime,
    ) is True
    assert runtime.modal_host.view_state() is None


def test_ctrl_enter_drops_song_marker_from_timeline_context() -> None:
    runtime = _make_runtime()
    prior_focus = runtime.controls.focus_cursor
    runtime.controls.playback.player.seek(12.5)
    assert dispatch_keydown(
        keydown(pygame.K_RETURN, mod=pygame.KMOD_CTRL),
        runtime,
    ) is True
    markers = runtime.seed.session.song_markers
    assert markers.times == [0.0, 12.5]
    assert markers.selected_index is None
    assert runtime.seed.session.timeline.panel_open is True
    assert runtime.controls.focus_cursor == prior_focus


def test_esc_during_a_marker_drag_puts_it_back_and_keeps_focus() -> None:
    runtime = _make_runtime()
    controls = runtime.controls
    markers = runtime.seed.session.song_markers
    markers.markers = [SongMarker(0.0), SongMarker(30.0)]
    # A press on the strip selects the marker, which focuses the inspector.
    controls.select_song_marker(1)
    region = controls.shell_focus.region
    assert region is ShellRegion.INSPECTOR
    assert controls.song_markers.begin_drag(1, 30.0)
    controls.song_markers.update_drag(40.0)
    assert markers.times == [0.0, 40.0]
    assert dispatch_keydown(keydown(pygame.K_ESCAPE), runtime) is True
    assert markers.times == [0.0, 30.0]
    assert controls.song_markers.drag_index is None
    assert controls.shell_focus.region is region


def test_ctrl_enter_refused_while_recording() -> None:
    runtime = _make_runtime(recording=True)
    runtime.controls.playback.player.seek(12.5)
    assert dispatch_keydown(
        keydown(pygame.K_RETURN, mod=pygame.KMOD_CTRL),
        runtime,
    ) is True
    assert runtime.seed.session.song_markers.times == []


def test_ctrl_s_blocked_while_solo_active() -> None:
    runtime = _make_runtime(submenu_focused=False)
    runtime.controls.session.solo_slot = "layer_1"
    assert dispatch_keydown(
        keydown(pygame.K_s, mod=pygame.KMOD_CTRL),
        runtime,
    ) is True
    assert runtime.modal_host.view_state() is None


def test_h_toggles_help_when_timeline_submenu_focused() -> None:
    runtime = _make_runtime(help_visible=False)
    assert dispatch_keydown(keydown(pygame.K_h), runtime) is True
    assert runtime.seed.session.help_visible is True
    assert dispatch_keydown(keydown(pygame.K_h), runtime) is True
    assert runtime.seed.session.help_visible is False


def test_curation_dispatch_allows_help_toggle() -> None:
    runtime = _make_runtime(submenu_focused=False, panel_open=False, help_visible=False)
    runtime.seed.session.settings.editor_mode = "preset_curation"
    assert dispatch_keydown(keydown(pygame.K_h), runtime) is True
    assert runtime.seed.session.help_visible is True
    assert dispatch_keydown(keydown(pygame.K_h), runtime) is True
    assert runtime.seed.session.help_visible is False


def test_curation_dispatch_blocks_global_shortcuts() -> None:
    runtime = _make_runtime(submenu_focused=False, panel_open=False)
    runtime.seed.session.settings.editor_mode = "preset_curation"
    assert dispatch_keydown(
        keydown(pygame.K_s, mod=pygame.KMOD_CTRL),
        runtime,
    ) is True
    assert runtime.modal_host.view_state() is None


def test_ctrl_q_quit_from_timeline_context() -> None:
    runtime = _make_runtime()
    assert (
        dispatch_keydown(
            keydown(pygame.K_q, mod=pygame.KMOD_CTRL),
            runtime,
        )
        is False
    )


def test_ctrl_q_dirty_session_blocks_quit() -> None:
    runtime = _make_runtime()
    runtime.controls.session.layers["layer_1"].opacity_pct = 60
    assert (
        dispatch_keydown(
            keydown(pygame.K_q, mod=pygame.KMOD_CTRL),
            runtime,
        )
        is True
    )
    modal_view = runtime.modal_host.view_state()
    assert modal_view is not None
    assert modal_view.kind == ModalKind.UNSAVED_QUIT


def test_ctrl_q_after_dont_save_exits() -> None:
    runtime = _make_runtime()
    runtime.controls.session.layers["layer_1"].opacity_pct = 60
    dispatch_keydown(keydown(pygame.K_q, mod=pygame.KMOD_CTRL), runtime)
    runtime.controls.handle_modal_keydown(keydown(pygame.K_RIGHT))
    runtime.controls.handle_modal_keydown(keydown(pygame.K_RETURN))
    assert (
        dispatch_keydown(
            keydown(pygame.K_q, mod=pygame.KMOD_CTRL),
            runtime,
        )
        is False
    )


def test_esc_while_recording_stops_take_panel_stays_open() -> None:
    runtime = _make_runtime(recording=True)
    assert dispatch_keydown(keydown(pygame.K_ESCAPE), runtime) is True
    assert runtime.seed.session.timeline.recording is False
    assert runtime.seed.session.timeline.panel_open is True
    assert isinstance(runtime.controls.focus_cursor, TimelineFocus)


def test_second_esc_after_stop_leaves_submenu_and_keeps_strip() -> None:
    runtime = _make_runtime(recording=True)
    dispatch_keydown(keydown(pygame.K_ESCAPE), runtime)
    assert runtime.seed.session.timeline.recording is False

    assert dispatch_keydown(keydown(pygame.K_ESCAPE), runtime) is True
    assert runtime.seed.session.timeline.panel_open is True
    assert runtime.controls.shell_focus.region is ShellRegion.NAVIGATOR
    assert isinstance(runtime.controls.focus_cursor, MainFocus)
    assert (
        runtime.controls.focus_cursor.descriptor.kind
        is RowKind.TIMELINE_HEADER
    )


def test_second_esc_after_stop_keeps_strip_open_on_main() -> None:
    runtime = _make_runtime(submenu_focused=False, panel_open=True, recording=True)
    runtime.controls.shell_focus.region = ShellRegion.NAVIGATOR
    dispatch_keydown(keydown(pygame.K_ESCAPE), runtime)
    assert runtime.seed.session.timeline.recording is False

    assert dispatch_keydown(keydown(pygame.K_ESCAPE), runtime) is True
    assert runtime.seed.session.timeline.panel_open is True


def test_submenu_routing_up_down_to_tuning_enter_to_timeline() -> None:
    runtime = _make_runtime()
    main = runtime.controls
    timeline = runtime.timeline_controls

    assert key_handler_for_runtime(runtime, pygame.K_UP) is timeline
    assert key_handler_for_runtime(runtime, pygame.K_DOWN) is timeline
    assert key_handler_for_runtime(runtime, pygame.K_RETURN) is timeline
    assert main.focus_cursor == TimelineFocus(0)
    assert dispatch_keydown(keydown(pygame.K_DOWN), runtime) is True
    assert isinstance(main.focus_cursor, TimelineFocus)
    assert main.focus_cursor.row == 1


def test_ctrl_arrows_seek_long_from_main_panel() -> None:
    runtime = _make_runtime(submenu_focused=False)
    player = runtime.playback.player
    player.seek(40.0)
    assert dispatch_keydown(
        keydown(pygame.K_RIGHT, mod=pygame.KMOD_CTRL), runtime
    ) is True
    assert player.file_position_sec() == 40.0 + SEEK_LONG
    assert dispatch_keydown(
        keydown(pygame.K_LEFT, mod=pygame.KMOD_CTRL), runtime
    ) is True
    assert player.file_position_sec() == 40.0


def test_shift_arrows_seek_tiny_from_timeline_context() -> None:
    runtime = _make_runtime()
    player = runtime.playback.player
    player.seek(10.0)
    assert dispatch_keydown(
        keydown(pygame.K_RIGHT, mod=pygame.KMOD_SHIFT), runtime
    ) is True
    assert player.file_position_sec() == 10.0 + SEEK_TINY
    assert dispatch_keydown(
        keydown(pygame.K_LEFT, mod=pygame.KMOD_SHIFT), runtime
    ) is True
    assert player.file_position_sec() == 10.0
    assert dispatch_keydown(
        keydown(pygame.K_RIGHT, mod=pygame.KMOD_CTRL), runtime
    ) is True
    assert player.file_position_sec() == 10.0 + SEEK_LONG
    assert runtime.controls.shell_focus.region is ShellRegion.TIMELINE


def test_curation_mode_still_seeks_with_modifiers() -> None:
    runtime = _make_runtime(submenu_focused=False, panel_open=False)
    runtime.seed.session.settings.editor_mode = "preset_curation"
    player = runtime.playback.player
    player.seek(10.0)
    assert dispatch_keydown(
        keydown(pygame.K_RIGHT, mod=pygame.KMOD_CTRL), runtime
    ) is True
    assert player.file_position_sec() == 10.0 + SEEK_LONG


def test_global_seek_arms_repeat_on_main_handler() -> None:
    runtime = _make_runtime(submenu_focused=False)
    dispatch_keydown(keydown(pygame.K_RIGHT, mod=pygame.KMOD_CTRL), runtime)
    assert runtime.controls.key_repeat_armed is True
    dispatch_keyup(
        pygame.event.Event(pygame.KEYUP, key=pygame.K_RIGHT),
        runtime,
    )
    assert runtime.controls.key_repeat_armed is False


def test_global_seek_arms_repeat_on_timeline_handler() -> None:
    runtime = _make_runtime()
    dispatch_keydown(keydown(pygame.K_RIGHT, mod=pygame.KMOD_SHIFT), runtime)
    assert runtime.timeline_controls.key_repeat_armed is True
    dispatch_keyup(
        pygame.event.Event(pygame.KEYUP, key=pygame.K_RIGHT),
        runtime,
    )
    assert runtime.timeline_controls.key_repeat_armed is False


def test_ctrl_arrows_seek_from_value_row_without_changing_value() -> None:
    runtime = _make_runtime(submenu_focused=False)
    runtime.controls.focus_cursor = MainFocus(
        RowDescriptor(RowKind.MIXER_CHANNEL, slot="layer_1")
    )
    before = runtime.controls.session.layers["layer_1"].opacity_pct
    player = runtime.playback.player
    player.seek(40.0)
    assert dispatch_keydown(
        keydown(pygame.K_RIGHT, mod=pygame.KMOD_CTRL), runtime
    ) is True
    assert player.file_position_sec() == 40.0 + SEEK_LONG
    assert runtime.controls.session.layers["layer_1"].opacity_pct == before


def test_shift_arrows_seek_from_track_header() -> None:
    runtime = _make_runtime(submenu_focused=False)
    runtime.controls.focus_cursor = MainFocus(
        RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1")
    )
    player = runtime.playback.player
    player.seek(10.0)
    assert dispatch_keydown(
        keydown(pygame.K_RIGHT, mod=pygame.KMOD_SHIFT), runtime
    ) is True
    assert player.file_position_sec() == 10.0 + SEEK_TINY


def test_global_seek_from_move_mode() -> None:
    runtime = _make_runtime(submenu_focused=False)
    press_layer_row(
        runtime.controls,
        RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1"),
        keydown(pygame.K_m),
        runtime,
    )
    assert runtime.controls.layer_lifecycle.move_mode_slot == "layer_1"
    player = runtime.playback.player
    player.seek(20.0)
    assert dispatch_keydown(
        keydown(pygame.K_RIGHT, mod=pygame.KMOD_CTRL), runtime
    ) is True
    assert player.file_position_sec() == 20.0 + SEEK_LONG
    assert runtime.controls.layer_lifecycle.move_mode_slot == "layer_1"


def test_global_seek_ignored_while_modal_open() -> None:
    runtime = _make_runtime(submenu_focused=False)
    runtime.modal_host.prompt_text(
        "Edit text",
        "ab",
        on_confirm=lambda _s: None,
    )
    player = runtime.playback.player
    player.seek(10.0)
    assert dispatch_keydown(
        keydown(pygame.K_RIGHT, mod=pygame.KMOD_CTRL), runtime
    ) is True
    assert player.file_position_sec() == 10.0


def test_global_seek_while_recording_fills_range() -> None:
    runtime = _make_runtime(submenu_focused=True)
    session = runtime.seed.session
    session.timeline.armed_slots = {"layer_1"}
    session.layers["layer_1"].enabled = True
    player = runtime.playback.player
    player.seek(10.0)
    runtime.timeline_controls.handle_keydown(keydown(pygame.K_r))
    assert session.timeline.recording is True
    active_at_start = armed_recording_level(session, "layer_1", 10.0)
    assert dispatch_keydown(
        keydown(pygame.K_RIGHT, mod=pygame.KMOD_SHIFT), runtime
    ) is True
    assert player.file_position_sec() == 10.0 + SEEK_TINY
    assert armed_recording_level(session, "layer_1", 11.0) == active_at_start


def test_h_does_not_toggle_help_while_text_editing() -> None:
    runtime = _make_runtime(
        submenu_focused=False, panel_open=False, help_visible=False
    )
    runtime.modal_host.prompt_text(
        "Edit text",
        "ab",
        on_confirm=lambda _s: None,
    )
    assert dispatch_keydown(keydown(pygame.K_h), runtime) is True
    assert runtime.seed.session.help_visible is False
    view = runtime.modal_host.view_state()
    assert view is not None
    assert view.editing is True
    assert view.draft == "ab"

    event = pygame.event.Event(pygame.TEXTINPUT, text="h")
    assert runtime.modal_host.handle_text_input(event.text) is True
    view = runtime.modal_host.view_state()
    assert view is not None
    assert view.draft == "abh"
    assert runtime.seed.session.help_visible is False


def test_h_toggles_help_while_form_open() -> None:
    runtime = _make_runtime(
        submenu_focused=False, panel_open=False, help_visible=False
    )
    confirmed: list = []
    runtime.modal_host.prompt_form(
        FormSpec(
            title="Snap clips",
            fields=(FormField("target", "snap to", ("a", "b"), 0),),
            confirm_label="Go",
            on_confirm=confirmed.append,
        )
    )
    assert dispatch_keydown(keydown(pygame.K_h), runtime) is True
    assert runtime.seed.session.help_visible is True
    assert runtime.modal_host.active is True
    assert dispatch_keydown(keydown(pygame.K_h), runtime) is True
    assert runtime.seed.session.help_visible is False
    assert runtime.modal_host.active is True
    assert confirmed == []


def test_ctrl_h_does_not_toggle_help_while_form_open() -> None:
    runtime = _make_runtime(
        submenu_focused=False, panel_open=False, help_visible=False
    )
    runtime.modal_host.prompt_form(
        FormSpec(
            title="Snap clips",
            fields=(FormField("target", "snap to", ("a", "b"), 0),),
            confirm_label="Go",
            on_confirm=lambda _values: None,
        )
    )
    dispatch_keydown(keydown(pygame.K_h, mod=pygame.KMOD_CTRL), runtime)
    assert runtime.seed.session.help_visible is False


def test_h_toggles_help_from_text_dialog_buttons() -> None:
    runtime = _make_runtime(
        submenu_focused=False, panel_open=False, help_visible=False
    )
    runtime.modal_host.prompt_text(
        "Edit text",
        "ab",
        on_confirm=lambda _s: None,
    )
    assert dispatch_keydown(keydown(pygame.K_RETURN), runtime) is True
    assert runtime.modal_host.typing_text is False
    assert dispatch_keydown(keydown(pygame.K_h), runtime) is True
    assert runtime.seed.session.help_visible is True


def test_f10_toggles_bar_focus() -> None:
    runtime = _make_runtime()
    assert dispatch_keydown(keydown(pygame.K_F10), runtime) is True
    assert runtime.menu_bar.focused is True
    assert dispatch_keydown(keydown(pygame.K_F10), runtime) is True
    assert runtime.menu_bar.focused is False


def test_alt_f_opens_file_menu_plain_f_does_not() -> None:
    runtime = _make_runtime()
    dispatch_keydown(
        pygame.event.Event(pygame.KEYDOWN, key=pygame.K_LALT),
        runtime,
    )
    assert dispatch_keydown(
        keydown(pygame.K_f, mod=pygame.KMOD_ALT),
        runtime,
    ) is True
    dispatch_keyup(
        pygame.event.Event(pygame.KEYUP, key=pygame.K_LALT),
        runtime,
    )
    assert runtime.menu_bar.focused is True
    assert runtime.menu_bar.dropdown_open is True
    assert runtime.menu_bar.menu_index == 0
    assert dispatch_keydown(
        keydown(pygame.K_f, mod=pygame.KMOD_ALT),
        runtime,
    ) is True
    assert runtime.menu_bar.focused is True
    assert runtime.menu_bar.dropdown_open is True

    runtime = _make_runtime()
    assert dispatch_keydown(keydown(pygame.K_f), runtime) is True
    assert runtime.menu_bar.focused is False
    assert runtime.menu_bar.dropdown_open is False


def test_alt_tap_focuses_bar() -> None:
    runtime = _make_runtime()
    dispatch_keydown(
        pygame.event.Event(pygame.KEYDOWN, key=pygame.K_LALT),
        runtime,
    )
    assert runtime.menu_bar.focused is False
    dispatch_keyup(
        pygame.event.Event(pygame.KEYUP, key=pygame.K_LALT),
        runtime,
    )
    assert runtime.menu_bar.focused is True


def test_alt_then_another_key_does_not_focus_bar() -> None:
    runtime = _make_runtime()
    dispatch_keydown(
        pygame.event.Event(pygame.KEYDOWN, key=pygame.K_LALT),
        runtime,
    )
    assert dispatch_keydown(keydown(pygame.K_a), runtime) is True
    dispatch_keyup(
        pygame.event.Event(pygame.KEYUP, key=pygame.K_LALT),
        runtime,
    )
    assert runtime.menu_bar.focused is False


def test_focus_loss_cancels_alt_tap() -> None:
    runtime = _make_runtime()
    dispatch_keydown(
        pygame.event.Event(pygame.KEYDOWN, key=pygame.K_LALT),
        runtime,
    )
    dispatch_window_event(
        pygame.event.Event(pygame.WINDOWFOCUSLOST),
        runtime,
    )
    dispatch_keyup(
        pygame.event.Event(pygame.KEYUP, key=pygame.K_LALT),
        runtime,
    )
    assert runtime.menu_bar.focused is False


def test_ctrl_r_runs_render_bare_r_stays_on_timeline() -> None:
    runtime = _make_runtime()
    runtime.seed.session.timeline.armed_slots = {"layer_1"}
    assert dispatch_keydown(
        keydown(pygame.K_r, mod=pygame.KMOD_CTRL),
        runtime,
    ) is True
    modal_view = runtime.modal_host.view_state()
    assert modal_view is not None
    assert modal_view.kind == ModalKind.FORM
    assert runtime.seed.session.timeline.recording is False

    runtime = _make_runtime()
    runtime.seed.session.timeline.armed_slots = {"layer_1"}
    assert dispatch_keydown(keydown(pygame.K_r), runtime) is True
    assert runtime.seed.session.timeline.recording is True
    assert runtime.modal_host.view_state() is None


def test_other_key_while_bar_focused_passes_through() -> None:
    runtime = _make_runtime()
    runtime.seed.session.timeline.armed_slots = {"layer_1"}
    assert dispatch_keydown(keydown(pygame.K_F10), runtime) is True
    assert runtime.menu_bar.focused is True
    assert dispatch_keydown(keydown(pygame.K_r), runtime) is True
    assert runtime.menu_bar.focused is False
    assert runtime.seed.session.timeline.recording is True


def test_menu_opens_in_curation_mode() -> None:
    runtime = _make_runtime(submenu_focused=False, panel_open=False)
    runtime.seed.session.settings.editor_mode = "preset_curation"
    runtime.controls.clear_config_dirty()
    before = runtime.controls.focus_cursor
    assert dispatch_keydown(keydown(pygame.K_F10), runtime) is True
    assert dispatch_keydown(keydown(pygame.K_DOWN), runtime) is True
    assert runtime.menu_bar.focused is True
    assert runtime.menu_bar.dropdown_open is True
    assert runtime.controls.focus_cursor == before
    assert (
        dispatch_keydown(keydown(pygame.K_q, mod=pygame.KMOD_CTRL), runtime)
        is False
    )


def test_tab_cycle_when_strip_open() -> None:
    runtime = _make_runtime(submenu_focused=False, panel_open=True)
    controls = runtime.controls
    controls.shell_focus.region = ShellRegion.NAVIGATOR
    assert dispatch_keydown(keydown(pygame.K_TAB), runtime) is True
    assert controls.shell_focus.region is ShellRegion.INSPECTOR
    assert runtime.menu_bar.focused is False
    assert dispatch_keydown(keydown(pygame.K_TAB), runtime) is True
    assert controls.shell_focus.region is ShellRegion.PREVIEW
    assert dispatch_keydown(keydown(pygame.K_TAB), runtime) is True
    assert isinstance(controls.focus_cursor, TimelineFocus)
    assert dispatch_keydown(keydown(pygame.K_TAB), runtime) is True
    assert runtime.menu_bar.focused is True
    assert dispatch_keydown(keydown(pygame.K_TAB), runtime) is True
    assert runtime.menu_bar.focused is False
    assert controls.shell_focus.region is ShellRegion.NAVIGATOR
    assert not isinstance(controls.focus_cursor, TimelineFocus)


def test_navigator_esc_leaves_the_shell_visible() -> None:
    runtime = _make_runtime(submenu_focused=False, panel_open=False)
    controls = runtime.controls
    controls.shell_focus.region = ShellRegion.NAVIGATOR
    assert dispatch_keydown(keydown(pygame.K_ESCAPE), runtime) is True
    assert controls.shell_focus.region is ShellRegion.NAVIGATOR


def test_navigator_esc_leaves_the_shell_visible_in_preset_curation() -> None:
    runtime = _make_runtime(submenu_focused=False, panel_open=False)
    runtime.seed.session.settings.editor_mode = "preset_curation"
    controls = runtime.controls
    controls.shell_focus.region = ShellRegion.NAVIGATOR
    assert dispatch_keydown(keydown(pygame.K_ESCAPE), runtime) is True
    assert controls.shell_focus.region is ShellRegion.NAVIGATOR


def test_inspector_esc_returns_to_navigator() -> None:
    runtime = _make_runtime(submenu_focused=False, panel_open=False)
    controls = runtime.controls
    controls.shell_focus.region = ShellRegion.INSPECTOR
    assert dispatch_keydown(keydown(pygame.K_ESCAPE), runtime) is True
    assert controls.shell_focus.region is ShellRegion.NAVIGATOR


def test_tab_cycle_skips_timeline_when_strip_closed() -> None:
    runtime = _make_runtime(submenu_focused=False, panel_open=False)
    controls = runtime.controls
    controls.shell_focus.region = ShellRegion.PREVIEW
    assert dispatch_keydown(keydown(pygame.K_TAB), runtime) is True
    assert runtime.menu_bar.focused is True
    assert not isinstance(controls.focus_cursor, TimelineFocus)
    assert dispatch_keydown(keydown(pygame.K_TAB, mod=pygame.KMOD_SHIFT), runtime) is True
    assert runtime.menu_bar.focused is False
    assert controls.shell_focus.region is ShellRegion.PREVIEW


def test_ctrl_up_down_cycles_visible_top_level_ids() -> None:
    runtime = _make_runtime(submenu_focused=False, panel_open=False)
    controls = runtime.controls
    ids = visible_top_level_ids(controls.session)
    assert list(ids) == [
        "layout",
        "layers",
        "timeline",
        "post_fx",
        "overlay",
    ]
    controls.shell_focus.selected_id = ids[0]
    seen = [controls.shell_focus.selected_id]
    leftover = controls.focus_cursor
    for _ in ids:
        assert (
            dispatch_keydown(keydown(pygame.K_DOWN, mod=pygame.KMOD_CTRL), runtime)
            is True
        )
        seen.append(controls.shell_focus.selected_id)
        assert controls.shell_focus.region is ShellRegion.NAVIGATOR
        if controls.shell_focus.selected_id == "render":
            assert controls.focus_cursor == leftover
        leftover = controls.focus_cursor
    assert seen == [*ids, ids[0]]
    assert dispatch_keydown(keydown(pygame.K_UP, mod=pygame.KMOD_CTRL), runtime) is True
    assert controls.shell_focus.selected_id == ids[-1]


def test_ctrl_up_down_do_nothing_while_menu_focused() -> None:
    runtime = _make_runtime(submenu_focused=False, panel_open=False)
    controls = runtime.controls
    assert dispatch_keydown(keydown(pygame.K_F10), runtime) is True
    assert runtime.menu_bar.focused is True
    selected = controls.shell_focus.selected_id
    region = controls.shell_focus.region
    focus = controls.focus_cursor
    assert dispatch_keydown(keydown(pygame.K_DOWN, mod=pygame.KMOD_CTRL), runtime) is True
    assert runtime.menu_bar.focused is True
    assert runtime.menu_bar.dropdown_open is False
    assert runtime.menu_bar.menu_index == 0
    assert controls.shell_focus.selected_id == selected
    assert controls.shell_focus.region is region
    assert controls.focus_cursor == focus
    assert dispatch_keydown(keydown(pygame.K_UP, mod=pygame.KMOD_CTRL), runtime) is True
    assert runtime.menu_bar.focused is True
    assert controls.shell_focus.selected_id == selected


def test_keyup_while_text_editing_disarms_modal_repeat() -> None:
    runtime = _make_runtime(submenu_focused=False, panel_open=False)
    runtime.modal_host.prompt_text(
        "Edit text",
        "hello",
        on_confirm=lambda _s: None,
    )
    assert dispatch_keydown(keydown(pygame.K_BACKSPACE), runtime) is True
    assert runtime.modal_host.text_key_repeat_armed is True
    dispatch_keyup(
        pygame.event.Event(pygame.KEYUP, key=pygame.K_BACKSPACE),
        runtime,
    )
    assert runtime.modal_host.text_key_repeat_armed is False
    assert runtime.controls.key_repeat_armed is False


def test_ctrl_l_adds_on_the_strip_and_digits_jump_except_during_a_take() -> None:
    runtime = _make_runtime(submenu_focused=True, panel_open=True)
    controls = runtime.controls
    controls.shell_focus.selected_id = "settings"
    controls.layer_lifecycle.can_add = lambda: True
    controls.layer_lifecycle.add = MagicMock()
    assert dispatch_keydown(keydown(pygame.K_l, mod=pygame.KMOD_CTRL), runtime) is True
    controls.layer_lifecycle.add.assert_called_once_with()
    assert controls.shell_focus.selected_id == "settings"

    assert dispatch_keydown(keydown(pygame.K_1), runtime) is True
    assert controls.shell_focus.selected_id == layer_node_id("layer_1")

    closed = _make_runtime(submenu_focused=False, panel_open=False, recording=True)
    closed.controls.shell_focus.selected_id = "settings"
    assert dispatch_keydown(keydown(pygame.K_1), closed) is True
    assert closed.controls.shell_focus.selected_id == "settings"


def test_inspector_arrows_step_value_while_strip_is_open() -> None:
    runtime = _make_runtime(submenu_focused=True, panel_open=True)
    session = runtime.seed.session
    session.timeline.lanes["layer_1"] = TimelineLane(
        baseline=0.0,
        cues=[SlotCue(4.0, 1.0), SlotCue(10.0, 0.5)],
    )
    session.timeline.clip_selection = ClipSelection.only("layer_1", 4.0)
    session.layers["layer_1"].opacity_pct = 50
    controls = runtime.controls
    controls.shell_focus.selected_id = "layout.mixer"
    controls.inspector.focus_row(
        InspectorRow(
            descriptor=RowDescriptor(RowKind.MIXER_CHANNEL, slot="layer_1"),
            is_heading=False,
            depth=1,
            navigable=True,
        )
    )
    assert controls.shell_focus.region is ShellRegion.INSPECTOR
    assert isinstance(controls.focus_cursor, MainFocus)
    assert session.timeline.panel_open is True
    assert session.timeline.focus_row == 0
    cues = session.timeline.clip_selection
    assert dispatch_keydown(keydown(pygame.K_RIGHT), runtime) is True
    assert session.layers["layer_1"].opacity_pct == 51
    assert session.timeline.clip_selection == cues

    assert dispatch_keydown(keydown(pygame.K_TAB), runtime) is True
    assert controls.shell_focus.region is ShellRegion.PREVIEW
    assert dispatch_keydown(keydown(pygame.K_TAB), runtime) is True
    assert controls.shell_focus.region is ShellRegion.TIMELINE
    assert controls.focus_cursor == TimelineFocus(0)
    assert dispatch_keydown(keydown(pygame.K_RIGHT), runtime) is True
    assert session.timeline.clip_selection.sole_start("layer_1") == 10.0
    assert session.layers["layer_1"].opacity_pct == 51


def test_layer_digits_jump_from_inspector_while_strip_is_open() -> None:
    runtime = _make_runtime(submenu_focused=True, panel_open=True)
    controls = runtime.controls
    controls.set_shell_region(ShellRegion.INSPECTOR)
    controls.shell_focus.selected_id = "settings"
    assert runtime.seed.session.timeline.panel_open is True
    assert dispatch_keydown(keydown(pygame.K_2), runtime) is True
    assert controls.shell_focus.selected_id == layer_node_id("layer_2")
    assert controls.shell_focus.region is ShellRegion.INSPECTOR

    controls.set_shell_region(ShellRegion.TIMELINE)
    # The strip shows its focused row in the inspector until a digit jumps.
    assert controls.shell_focus.selected_id.startswith("timeline.row:")
    enabled = [layer.enabled for layer in controls.session.layers.values()]
    assert dispatch_keydown(keydown(pygame.K_1), runtime) is True
    assert controls.shell_focus.selected_id == layer_node_id("layer_1")
    assert [layer.enabled for layer in controls.session.layers.values()] == enabled


def test_tab_cycle_skips_help_when_the_column_is_open() -> None:
    runtime = _make_runtime(submenu_focused=False, panel_open=True, help_visible=True)
    controls = runtime.controls
    controls.shell_focus.region = ShellRegion.NAVIGATOR
    assert dispatch_keydown(keydown(pygame.K_TAB), runtime) is True
    assert controls.shell_focus.region is ShellRegion.INSPECTOR
    assert dispatch_keydown(keydown(pygame.K_TAB), runtime) is True
    assert controls.shell_focus.region is ShellRegion.PREVIEW
    assert dispatch_keydown(keydown(pygame.K_TAB), runtime) is True
    assert controls.shell_focus.region is ShellRegion.TIMELINE
    assert isinstance(controls.focus_cursor, TimelineFocus)
    assert runtime.seed.session.help_visible is True
    assert dispatch_keydown(keydown(pygame.K_TAB), runtime) is True
    assert runtime.menu_bar.focused is True
    assert dispatch_keydown(keydown(pygame.K_TAB), runtime) is True
    assert runtime.menu_bar.focused is False
    assert controls.shell_focus.region is ShellRegion.NAVIGATOR


def test_tab_cycle_skips_help_and_a_closed_strip() -> None:
    runtime = _make_runtime(submenu_focused=False, panel_open=False, help_visible=True)
    controls = runtime.controls
    controls.shell_focus.region = ShellRegion.PREVIEW
    assert dispatch_keydown(keydown(pygame.K_TAB), runtime) is True
    assert runtime.menu_bar.focused is True
    assert controls.shell_focus.region is ShellRegion.PREVIEW
    assert dispatch_keydown(keydown(pygame.K_TAB, mod=pygame.KMOD_SHIFT), runtime) is True
    assert runtime.menu_bar.focused is False
    assert controls.shell_focus.region is ShellRegion.PREVIEW
    assert runtime.seed.session.help_visible is True


def test_h_toggle_does_not_move_region() -> None:
    runtime = _make_runtime(submenu_focused=False, panel_open=False, help_visible=False)
    controls = runtime.controls
    controls.set_shell_region(ShellRegion.INSPECTOR)
    assert dispatch_keydown(keydown(pygame.K_h), runtime) is True
    assert runtime.seed.session.help_visible is True
    assert controls.shell_focus.region is ShellRegion.INSPECTOR
    assert dispatch_keydown(keydown(pygame.K_h), runtime) is True
    assert runtime.seed.session.help_visible is False
    assert controls.shell_focus.region is ShellRegion.INSPECTOR


def test_ctrl_down_from_timeline_moves_to_navigator() -> None:
    runtime = _make_runtime(submenu_focused=True, panel_open=True)
    controls = runtime.controls
    controls.shell_focus.selected_id = "timeline"
    assert dispatch_keydown(keydown(pygame.K_DOWN, mod=pygame.KMOD_CTRL), runtime) is True
    assert controls.shell_focus.region is ShellRegion.NAVIGATOR
    assert isinstance(controls.focus_cursor, MainFocus)
    assert controls.shell_focus.selected_id == "post_fx"
    assert runtime.seed.session.timeline.panel_open is True
    assert runtime.seed.session.timeline.focus_row == 0

def test_shift_f10_and_menu_key_open_the_focus_context_menu() -> None:
    runtime = _make_runtime()
    runtime.shell_host = MagicMock()
    assert dispatch_keydown(keydown(pygame.K_F10, mod=pygame.KMOD_SHIFT), runtime)
    assert dispatch_keydown(keydown(pygame.K_MENU), runtime)
    assert runtime.shell_host.open_focus_context_menu.call_count == 2
    assert runtime.menu_bar.focused is False


def test_open_context_menu_takes_every_key_first() -> None:
    from cleave.viz.context_menu import ContextMenuItem

    runtime = _make_runtime()
    ran: list[str] = []
    menu = runtime.controls.context_menu
    menu.open(lambda: (ContextMenuItem("x", "X", lambda: ran.append("x")),), (0, 0))
    assert dispatch_keydown(keydown(pygame.K_h), runtime) is True
    assert runtime.seed.session.help_visible is False
    assert dispatch_keydown(keydown(pygame.K_DOWN), runtime) is True
    assert dispatch_keydown(keydown(pygame.K_RETURN), runtime) is True
    assert ran == ["x"]
    assert not menu.is_open


def _open_popover(runtime: LiveVisualizerRuntime, kind: str):
    from cleave.viz.context_menu import ContextMenuItem

    if kind == "grid":
        popover = runtime.controls.placement_grid
        popover.open()
    else:
        popover = runtime.controls.context_menu
        popover.open(lambda: (ContextMenuItem("x", "X", lambda: None),), (0, 0))
    assert popover.is_open
    return popover


@pytest.mark.parametrize("kind", ("menu", "grid"))
def test_ctrl_s_saves_and_leaves_the_popover_open(kind: str) -> None:
    runtime = _runtime_with_box()
    popover = _open_popover(runtime, kind)
    with patch.object(runtime.controls.config_save, "save") as save:
        assert dispatch_keydown(keydown(pygame.K_s, mod=pygame.KMOD_CTRL), runtime)
    save.assert_called_once_with()
    assert popover.is_open


@pytest.mark.parametrize("kind", ("menu", "grid"))
def test_ctrl_q_closes_the_popover_then_quits(kind: str) -> None:
    quit_key = keydown(pygame.K_q, mod=pygame.KMOD_CTRL)
    runtime = _runtime_with_box()
    runtime.controls.clear_config_dirty()
    popover = _open_popover(runtime, kind)
    assert dispatch_keydown(quit_key, runtime) is False
    assert not popover.is_open

    runtime = _runtime_with_box()
    runtime.controls.session.layers["layer_1"].opacity_pct = 60
    popover = _open_popover(runtime, kind)
    assert dispatch_keydown(quit_key, runtime) is True
    assert not popover.is_open
    assert runtime.modal_host.view_state().kind == ModalKind.UNSAVED_QUIT


@pytest.mark.parametrize("key", (pygame.K_z, pygame.K_v, pygame.K_o, pygame.K_f))
def test_open_context_menu_takes_other_ctrl_shortcuts(key: int) -> None:
    runtime = _runtime_with_box()
    popover = _open_popover(runtime, "menu")
    with patch("cleave.viz.input_dispatch._run_command_shortcut") as run:
        assert dispatch_keydown(keydown(key, mod=pygame.KMOD_CTRL), runtime) is True
    run.assert_not_called()
    assert popover.is_open


def test_play_full_screen_menu_lets_quit_through_but_not_save() -> None:
    runtime = _make_runtime(submenu_focused=False)
    _playing_full_screen(runtime)
    popover = _open_popover(runtime, "menu")
    with patch.object(runtime.controls.config_save, "save") as save:
        assert dispatch_keydown(keydown(pygame.K_s, mod=pygame.KMOD_CTRL), runtime)
    save.assert_not_called()
    assert popover.is_open
    assert dispatch_keydown(keydown(pygame.K_q, mod=pygame.KMOD_CTRL), runtime) is False
    assert not popover.is_open


def test_preview_esc_returns_to_the_navigator() -> None:
    runtime = _make_runtime(submenu_focused=False, panel_open=False)
    controls = runtime.controls
    controls.set_shell_region(ShellRegion.PREVIEW)
    assert dispatch_keydown(keydown(pygame.K_ESCAPE), runtime) is True
    assert controls.shell_focus.region is ShellRegion.NAVIGATOR


def _runtime_with_box() -> LiveVisualizerRuntime:
    runtime = _make_runtime(submenu_focused=False, panel_open=False)
    layer = runtime.seed.session.layers["layer_1"]
    layer.placed, layer.placement = True, Placement(0.5, 0.5, 0.2, 0.2)
    runtime.controls.shell_focus.selected_id = "layer:layer_1"
    runtime.controls.set_shell_region(ShellRegion.PREVIEW)
    return runtime


def test_preview_arrows_nudge_the_box_and_shift_goes_further() -> None:
    runtime = _runtime_with_box()
    layer = runtime.seed.session.layers["layer_1"]
    start = runtime.controls.playback.player.tap_position_sec()
    for key, mod, x, y in (
        (pygame.K_RIGHT, 0, 0.501, 0.5),
        (pygame.K_DOWN, 0, 0.501, 0.501),
        (pygame.K_LEFT, pygame.KMOD_SHIFT, 0.491, 0.501),
        (pygame.K_UP, pygame.KMOD_SHIFT, 0.491, 0.491),
    ):
        assert dispatch_keydown(keydown(key, mod=mod), runtime) is True
        assert (layer.placement.x, layer.placement.y) == pytest.approx((x, y))
    assert runtime.controls.playback.player.tap_position_sec() == start


def test_preview_shift_arrows_still_seek_without_a_box() -> None:
    runtime = _runtime_with_box()
    layer = runtime.seed.session.layers["layer_1"]
    layer.placed = False
    before = layer.placement
    with patch.object(runtime.timeline_controls, "seek_step") as seek:
        dispatch_keydown(keydown(pygame.K_RIGHT, mod=pygame.KMOD_SHIFT), runtime)
    seek.assert_called_once()
    assert layer.placement == before


def test_arrows_elsewhere_leave_the_box() -> None:
    runtime = _runtime_with_box()
    runtime.controls.set_shell_region(ShellRegion.NAVIGATOR)
    layer = runtime.seed.session.layers["layer_1"]
    dispatch_keydown(keydown(pygame.K_RIGHT), runtime)
    assert layer.placement == Placement(0.5, 0.5, 0.2, 0.2)


def test_esc_cancels_a_box_drag_then_leaves_the_preview() -> None:
    runtime = _runtime_with_box()
    controls = runtime.controls
    layer = runtime.seed.session.layers["layer_1"]
    controls.placement.begin_drag(None)
    controls.placement.drag_by(0.2, 0.0, frame_aspect=1.0, near=None)
    assert dispatch_keydown(keydown(pygame.K_ESCAPE), runtime) is True
    assert layer.placement == Placement(0.5, 0.5, 0.2, 0.2)
    assert controls.shell_focus.region is ShellRegion.PREVIEW
    assert dispatch_keydown(keydown(pygame.K_ESCAPE), runtime) is True
    assert controls.shell_focus.region is ShellRegion.NAVIGATOR


def _playing_full_screen(runtime: LiveVisualizerRuntime) -> None:
    runtime.controls.window.request_play_fullscreen(True)
    assert runtime.controls.window.consume_play_fullscreen() is True
    runtime.controls.window.play_fullscreen = True


def test_ctrl_f_requests_play_full_screen() -> None:
    runtime = _make_runtime(submenu_focused=False)
    assert dispatch_keydown(keydown(pygame.K_f, mod=pygame.KMOD_CTRL), runtime) is True
    assert runtime.controls.window.consume_play_fullscreen() is True


def test_esc_and_ctrl_f_leave_play_full_screen() -> None:
    for event in (keydown(pygame.K_ESCAPE), keydown(pygame.K_f, mod=pygame.KMOD_CTRL)):
        runtime = _make_runtime(submenu_focused=False)
        _playing_full_screen(runtime)
        assert dispatch_keydown(event, runtime) is True
        assert runtime.controls.window.consume_play_fullscreen() is False


def test_play_full_screen_keeps_space_and_seek_and_swallows_the_rest() -> None:
    runtime = _make_runtime(submenu_focused=False)
    _playing_full_screen(runtime)
    paused = runtime.playback.paused
    assert dispatch_keydown(keydown(pygame.K_SPACE), runtime) is True
    assert runtime.playback.paused is not paused

    player = runtime.playback.player
    player.seek(40.0)
    dispatch_keydown(keydown(pygame.K_RIGHT, mod=pygame.KMOD_CTRL), runtime)
    assert player.file_position_sec() == 40.0 + SEEK_LONG

    help_visible = runtime.seed.session.help_visible
    region = runtime.controls.shell_focus.region
    for key in (pygame.K_h, pygame.K_TAB, pygame.K_F11, pygame.K_DOWN):
        assert dispatch_keydown(keydown(key), runtime) is True
    assert runtime.seed.session.help_visible is help_visible
    assert runtime.controls.shell_focus.region is region
    assert runtime.controls.window.consume_fullscreen_toggle() is False
    assert runtime.controls.window.play_fullscreen is True


def test_ctrl_q_quits_from_play_full_screen() -> None:
    runtime = _make_runtime(submenu_focused=False)
    _playing_full_screen(runtime)
    assert dispatch_keydown(keydown(pygame.K_q, mod=pygame.KMOD_CTRL), runtime) is False


def test_open_menu_takes_esc_before_play_full_screen() -> None:
    from cleave.viz.context_menu import ContextMenuItem

    runtime = _make_runtime(submenu_focused=False)
    _playing_full_screen(runtime)
    menu = runtime.controls.context_menu
    menu.open(lambda: (ContextMenuItem(id="x", label="X", run=lambda: None),), (0, 0))
    assert dispatch_keydown(keydown(pygame.K_ESCAPE), runtime) is True
    assert menu.is_open is False
    assert runtime.controls.window.consume_play_fullscreen() is None
    assert dispatch_keydown(keydown(pygame.K_ESCAPE), runtime) is True
    assert runtime.controls.window.consume_play_fullscreen() is False
