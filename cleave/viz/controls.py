"""Editor controller: session, focus, and input routing to the feature controllers."""

from __future__ import annotations

from collections.abc import Callable, Hashable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING

import pygame

from cleave.build_version import running_release_build
from cleave.config import CleaveConfig
from cleave.file_manager import open_folder
from cleave.layer_order import text_layer_id_of, text_layer_key
from cleave.paths import backups_dir
from cleave.signals import Signals
from cleave.preset_library import PresetCollection, PresetLibrary
from cleave.preset_list_entry import PresetListEntry
from cleave.preset_screening.checks import CHECK_IDS
from cleave.preset_screening.scan import current_cache_keys
from cleave.text_layers import TextClip
from cleave.timeline import phased_bar_times
from cleave.viz.clip_presets import (
    TIMELINE_LOCK_REASON,
    ClipPresetPicker,
    clip_preset_view,
    clip_preset_lock_reason,
    edit_refusal,
    is_each_clip,
    layers_label,
    own_clips_message,
    rows_label,
    sync_each_clip_layers,
)
from cleave.viz.preset_schedule import (
    clip_preset_row,
    each_clip_change,
    enter_each_clip,
    label_at,
    row_labels,
    row_presets,
)
from cleave.viz.config_save import ConfigSaveController
from cleave.viz.layer_lifecycle_controls import LayerLifecycleController
from cleave.viz.layer_mutations import LayerMutations
from cleave.viz.layer_problems import layer_issues
from cleave.viz.clip_clipboard import ClipClipboard
from cleave.viz.preset_clipboard import PresetClipboard, PresetEditTarget
from cleave.viz.preset_browser_controls import PresetBrowserControls, FolderActions
from cleave.viz.favourites_reset_controls import FavouritesResetController
from cleave.viz.tag_manager_controls import TagManagerController
from cleave.viz.editor_mode_controls import (
    EditorModeController,
    curation_focus_slot,
    is_preset_curation_mode,
)
from cleave.gl_color_format import render_color_format
from cleave.layer_composite import apply_color_format
from cleave.viz.preset_curation_controls import PresetCurationController
from cleave.viz.preset_list_controls import PresetListController
from cleave.viz.preset_randomize_controls import PresetRandomizeController
from cleave.viz.blacklist_reset_controls import BlacklistResetController
from cleave.viz.default_blacklist_controls import DefaultBlacklistImportController
from cleave.viz.shipped_favourites_controls import ShippedFavouritesController
from cleave.viz.curation_backup_controls import CurationBackupController
from cleave.config_schema.editor import SOFTWARE_RENDERER_PREVIEW_QUALITY
from cleave.config_schema.preset_screening import ScreeningSettings
from cleave.user_config import (
    persist_screening_settings,
    saved_screening_settings,
)
from cleave.viz.pick_vet_controls import PickVetController
from cleave.viz.placement_controls import PlacementControls
from cleave.viz.placement_grid import PlacementGrid
from cleave.viz.preset_screening_scope import dialog_scope_groups
from cleave.viz.preset_screening_controls import PresetScreeningController
from cleave.viz.new_presets_controls import NewPresetsController
from cleave.viz.key_repeat import KeyRepeatController
from cleave.viz.text_items import find_text_layer
from cleave.viz.value_nudge import ValueNudgeHold
from cleave.viz.context_menu import ContextMenuState
from cleave.viz.inline_edit import InlineEditController
from cleave.viz.modal import ModalHost
from cleave.viz.panel_notification import (
    PanelNotificationActive,
    PanelNotificationHost,
)
from cleave.viz.playback import PlaybackState, current_sec, seek, seek_to
from cleave.viz.live_layer_bindings import LiveLayerBindings
from cleave.viz.add_layer_menu import AddLayerMenu
from cleave.viz.layer_row_controls import LayerRowControls
from cleave.viz.overlay_profiler import OverlayProfiler
from cleave.viz.layout_controls import LayoutControls
from cleave.viz.mixer_controls import MixerControls
from cleave.viz.mixer_meters import MixerMeters
from cleave.viz.stack_bindings import StackBindings
from cleave.viz.post_fx_controls import PostFxControls
from cleave.viz.settings_controls import SettingsControls
from cleave.viz.theme_file_controls import ThemeFileControls
from cleave.viz.project_controls import ProjectControls
from cleave.viz.project_backup_controls import ProjectBackupController
from cleave.viz.project_render_controls import ProjectRenderController
from cleave.viz.project_switch import ProjectSwitchController
from cleave.viz.song_marker_controls import SongMarkerController
from cleave.viz.av_sync_controls import AvSyncControls
from cleave.viz.calibration_clicks import CalibrationClicks, CalibrationUiSnapshot
from cleave.viz.latency_setup_controls import LatencySetupFlow
from cleave.viz.preview_quality_setup_controls import PreviewQualitySetupFlow
from cleave.viz.tap_sync_controls import TapSyncControls
from cleave.viz.transport_controls import TransportControls, hold_paused
from cleave.viz.welcome_host import (
    CANCEL_LABEL,
    PACKAGES_COPY,
    PRESET_PACKS_COPY,
    DownloadCopy,
    WelcomeFlow,
)
from cleave.viz.window_controls import WindowControls
from cleave.viz.timeline_phase_controls import TimelinePhaseController
from cleave.viz.edit_history import (
    TIMELINE_SCOPE,
    EditHistory,
    EditScope,
    POST_FX_LINE_SCOPE,
    SPLIT_SCREEN_SCOPE,
    layer_scope_slot,
    scope_text_layer,
)
from cleave.viz.timeline_clip_edits import (
    clear_clip_selection,
    clip_selection_allowed,
    ClipEditor,
    follows_stem,
    row_clips,
    show_text_clip,
)
from cleave.viz.timeline_preset_controls import TimelinePresetController
from cleave.viz.timeline_cut_controls import TimelineCutController
from cleave.viz.timeline_snap_controls import TimelineSnapController
from cleave.viz.focus_nav import (
    FocusCursor,
    MainFocus,
    TimelineFocus,
    cursor_main_descriptor,
)
from cleave.viz.inspector_controls import InspectorControls
from cleave.viz.navigator import (
    LAYER_PAGE_MILKDROP_PRESET,
    LAYER_PAGE_PRESET_LIST,
    build_navigator,
    initial_expanded_ids,
    initial_selected_id,
    issue_target,
    layer_node_id,
    layer_page_node_id,
    layer_slot_of,
    is_text_clip_page,
    row_key_of,
    row_node_id,
    text_key_of,
    text_clip_node_id,
    text_clip_node_ids,
    text_page_of,
    timeline_row_node_id,
    timeline_row_slot_of,
)
from cleave.viz.navigator_controls import NavigatorControls
from cleave.viz.navigator_follow import NavigatorFollow
from cleave.viz.page_history import PageHistory
from cleave.viz.shell_focus import (
    ShellFocusState,
    ShellRegion,
    reconcile_nav_id,
)
from cleave.viz.row_fill_controls import RowFillController
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_sections import TEXT_CLIP_EDIT_KINDS
from cleave.viz.row_spec import section_lock_blocks_mutation
from cleave.viz.session import TuningSession
from cleave.viz.stem_count_prompt import prompt_separate_for
from cleave.viz.strip_rows import (
    is_text_key,
    row_locked,
    row_name,
    strip_row_count,
    strip_row_key,
)
from cleave.viz.take_waits import SELECT_CLIPS, waits_for_take
from cleave.viz.text_layer_controls import TextLayersControls, end_empty_hold
from cleave.viz.timeline_text_edits import TextClipEditor
from cleave.viz.tuning_view_state import TuningViewState, TuningViewStateBuilder
from cleave.viz.visualiser_resolution import (
    LayerCanvasSync,
    VisualiserResolutionSync,
)
from cleave.viz.still_capture import StillCaptureController
from cleave.viz.use_on_layer import ALL_LOCKED_TEXT, use_on_layer_spec
from cleave.viz.update_controls import UpdateNotice
from cleave.viz.user_guide_controls import UserGuideLink

if TYPE_CHECKING:
    from cleave.first_run import FirstRunItem
    from cleave.gl_compositor import GlCompositor
    from cleave.gl_masked_compositor import GlMaskedCompositor
    from cleave.gl_post_process import GlPostProcess
    from cleave.viz.wiring import LayerManager

LATENCY_PAGE_ID = "settings.latency"
NOTIFICATION_TAP_LATENCY_UNCHANGED_TEXT = (
    "Existing marker and clip times unchanged"
)
SEEK_TINY = 2
SEEK_SHORT = 10
SEEK_LONG = 30


class TuningControls:
    """Editor controller: owns the session and focus, and routes input to the ``*_controls`` feature controllers."""

    def __init__(
        self,
        session: TuningSession,
        cfg: CleaveConfig,
        preset_root: Path,
        playback: PlaybackState,
        duration_sec: float,
        *,
        project_dir: Path | None = None,
        layer_bindings: LiveLayerBindings | None = None,
        stack_bindings: StackBindings | None = None,
        on_save_config: Callable[[Path], str | None] | None = None,
        launch_config_path: Path | None = None,
        modal_host: ModalHost | None = None,
        layer_manager: LayerManager | None = None,
        compositor: GlCompositor | None = None,
        post_process: GlPostProcess | None = None,
        masked_compositor: GlMaskedCompositor | None = None,
        beat_times: Sequence[float] = (),
        bar_times: Sequence[float] = (),
        signals: Signals | None = None,
        library: PresetLibrary | None = None,
        overlay_profiler: OverlayProfiler | None = None,
    ) -> None:
        self.session = session
        self.cfg = cfg
        self._screening_settings = saved_screening_settings(cfg.user_config_path)
        self.preset_root = preset_root
        self.library = library if library is not None else PresetLibrary.in_memory()
        self.project_dir = project_dir
        self.playback = playback
        self.duration_sec = duration_sec
        self._layer_bindings = layer_bindings
        self._stack_bindings = stack_bindings
        self._compositor = compositor
        self._post_process = post_process
        self._masked_compositor = masked_compositor
        self._modal_host = modal_host if modal_host is not None else ModalHost()
        self.inline_edit = InlineEditController(
            self._modal_host.start_text_input,
            self._modal_host.stop_text_input,
            self._hold_text_clip,
        )

        self.context_menu = ContextMenuState()
        self.shell_focus = ShellFocusState(
            selected_id=initial_selected_id(session),
            nav_expanded=set(initial_expanded_ids(session)),
        )
        self.navigator_follow = NavigatorFollow(
            self.shell_focus,
            lambda: self.session,
            lambda: self.cfg.editor.navigator_sections,
        )
        self.page_history = PageHistory()
        # Set by the strip's controls, whose take has to hear of every seek.
        self.on_before_seek: Callable[[float], None] | None = None
        self.on_stop_take: Callable[[], None] | None = None
        # The selection the strip's page was last checked against.
        self._synced_selection = session.timeline.clip_selection
        self._focus_cursor: FocusCursor = MainFocus(
            RowDescriptor(RowKind.TIMELINE_HEADER)
        )
        self._notification_host = PanelNotificationHost()
        self._key_repeat = KeyRepeatController()
        self.value_nudge = ValueNudgeHold(self)
        self.window = WindowControls()
        self.transport = TransportControls(
            playback,
            duration_sec,
            lambda: phased_bar_times(
                bar_times, beat_times, session.timeline.bar_phase_offset
            ),
            self.inline_edit,
            self.seek_to,
            before_pause=self.stop_take,
        )
        self.layer_lifecycle = LayerLifecycleController(
            session,
            layer_manager,
            self._modal_host,
            layer_bindings,
            on_rebuild_view=self._rebuild_view,
            on_notification=self.show_notification,
            on_focus_after_add=self._focus_added_layer,
            on_separate_for=lambda stem, slot: prompt_separate_for(self, stem, slot),
            on_focus_after_delete=self._focus_deleted_layer,
            before_change=lambda: self.layer_rows.confirm_move_mode(),
        )
        self._config_save = ConfigSaveController(
            session,
            cfg,
            self._modal_host,
            project_dir=project_dir,
            launch_config_path=launch_config_path,
            on_save_config=on_save_config,
            on_notification=self.show_notification,
            move_mode_order=lambda: self.layer_rows.order_before_move(),
            move_mode_in_split=lambda: self.layer_rows.in_split_before_move(),
        )
        self.project_switch = ProjectSwitchController(
            self._config_save,
            self._modal_host,
        )
        layers_by_slot = (
            layer_manager.layers_by_slot if layer_manager is not None else {}
        )
        self._clip_preset_pick = ClipPresetPicker(session, project_dir)
        self.edit_history = EditHistory(
            session,
            on_preset_list_change=lambda slot: self.preset_list.refresh_switching(slot),
            on_trigger_restored=lambda slot: (
                self.layer_mutations.refresh_preset_switching(slot)
            ),
            on_browse_restored=lambda slot: (
                self.layer_mutations.show_restored_browse(slot)
            ),
            on_song_markers_restored=self._refocus_restored_marker,
            on_layer_order_restored=self.layer_lifecycle.apply_preview_resolutions,
            scope_locked=self._edit_scope_locked,
            before_commit=self._sync_each_clip_layers,
            refuse=lambda before: edit_refusal(session, duration_sec, before),
            on_refused=self.show_notification,
            on_rows_taken=lambda slots: self.show_notification(
                own_clips_message(session, slots)
            ),
        )
        self.song_markers = SongMarkerController(
            session,
            self._modal_host,
            beat_times,
            bar_times,
            playback,
            duration_sec,
            history=self.edit_history,
            on_notification=lambda message: self.show_notification(message),
            on_focus_marker=self._focus_song_marker,
        )
        self.pick_vet = PickVetController(
            self.library,
            self._modal_host,
            settings=self.screening_settings,
            texture_paths=cfg.paths.texture_paths,
        )
        self.preset_list = PresetListController(
            session,
            preset_root,
            project_dir,
            duration_sec,
            self._modal_host,
            layer_bindings,
            on_notification=self.show_notification,
            history=self.edit_history,
            on_focus_preset_item=self._focus_preset_list_item,
            on_move_preset_selection=self._move_preset_list_selection,
            layers_by_slot=layers_by_slot,
            catalog=self.library,
            vetter=self.pick_vet,
        )
        self._preset_curation = PresetCurationController(
            session,
            self._modal_host,
            layer_bindings,
            self.library,
            on_notification=self.show_notification,
        )
        self.user_guide = UserGuideLink(
            self._modal_host, on_notification=self.show_notification
        )
        self.updates = UpdateNotice(
            self._modal_host,
            on_notification=self.show_notification,
            launch_check_enabled=lambda: self.cfg.editor.check_for_updates,
            release_build=running_release_build(),
        )
        self.clip_editor = ClipEditor(
            session,
            self.edit_history,
            duration_sec=duration_sec,
            beat_times=beat_times,
            bar_times=bar_times,
            pick_preset=self._clip_preset_pick,
            modal=self._modal_host,
        )
        self.text_clip_editor = TextClipEditor(self.clip_editor)
        self._timeline_presets = TimelinePresetController(
            session,
            self._modal_host,
            beat_times,
            bar_times,
            signals=signals,
            on_notification=self.show_notification,
            on_repopulate=self.preset_list.repopulate,
            usable_favourites=self.preset_list.usable_favourites,
            new_shipped_favourites=lambda: self.shipped_favourites.new_count(),
            history=self.edit_history,
            on_rows_change=self._refresh_rows,
            on_reordered=lambda: self.layer_lifecycle.apply_preview_resolutions(),
        )
        self.row_fill = RowFillController(
            session,
            self._modal_host,
            self.edit_history,
            duration_sec=duration_sec,
            on_notification=self.show_notification,
            on_rows_change=self._refresh_rows,
        )
        self.timeline_phase = TimelinePhaseController(
            session,
            beat_times,
            bar_times,
            duration_sec=duration_sec,
            on_notification=self.show_notification,
            history=self.edit_history,
        )
        self._timeline_snap = TimelineSnapController(
            session,
            self._modal_host,
            beat_times,
            bar_times,
            duration_sec=duration_sec,
            on_notification=self.show_notification,
            history=self.edit_history,
        )
        self._timeline_cuts = TimelineCutController(
            session,
            self._modal_host,
            on_notification=self.show_notification,
            history=self.edit_history,
        )
        self._view_state = TuningViewStateBuilder(
            session,
            playback,
            duration_sec,
            preset_root,
            self.library,
            get_focus_cursor=lambda: self.focus_cursor,
            get_moving_row=lambda: self.layer_rows.moving,
            get_move_mode_preset=lambda: self.preset_list.move_mode_preset,
            config_save=self._config_save,
            get_notification=self._notification_host.active,
            layers_by_slot=layers_by_slot,
            get_screening_settings=self.screening_settings,
            get_frame_timer=lambda: self.settings.frame_timer,
            get_folded_split=lambda: self.shell_focus.folded_split,
        )
        self.text_layers = TextLayersControls(
            session,
            duration_sec,
            self.edit_history,
            now=self.playhead_sec,
            step_time=self.clip_editor.step_time,
            modal=self._modal_host,
            on_open=self._show_text_layer,
            on_removed=self._leave_text_layer,
            on_notification=self.show_notification,
            before_change=lambda: self.layer_rows.confirm_move_mode(),
        )
        self.layer_rows = LayerRowControls(
            session,
            self.layer_lifecycle,
            self.text_layers,
            self.edit_history,
            on_notification=self.show_notification,
        )
        self.add_layer_menu = AddLayerMenu(self.context_menu, self.layer_rows)
        self.post_fx = PostFxControls(session)
        self.layout = LayoutControls(
            session,
            bindings=stack_bindings,
            history=self.edit_history,
            on_notification=self.show_notification,
            before_change=self.layer_rows.confirm_move_mode,
            on_reordered=self.layer_lifecycle.apply_preview_resolutions,
        )
        self.settings = SettingsControls(
            session,
            cfg,
            on_notification=self.show_notification,
            on_notification_display_changed=self._notification_host.set_display_sec,
            on_high_precision_changed=self._apply_render_color_format,
            screening_settings=self.screening_settings,
            save_screening_settings=self.save_screening_settings,
            overlay_profiler=overlay_profiler,
        )
        self.theme_files = ThemeFileControls(
            cfg,
            self._modal_host,
            on_notification=self.show_notification,
        )
        self.project = ProjectControls(
            session,
            get_layer_bindings=lambda: self._layer_bindings,
        )
        self.visualiser_resolution = VisualiserResolutionSync(
            session,
            cfg,
            on_apply=lambda size: self.layer_lifecycle.apply_visualiser_resolution(
                size
            ),
        )
        self.placement = PlacementControls(
            session,
            self.edit_history,
            selected_id=lambda: self.shell_focus.selected_id,
            now=lambda: current_sec(self.playback, self.duration_sec),
            duration_sec=duration_sec,
            scope_locked=self._edit_scope_locked,
            paused=lambda: self.playback.paused,
        )
        self.placement_grid = PlacementGrid(self.placement)
        self._layer_canvases = LayerCanvasSync(
            self.layer_lifecycle.pending_canvas_sizes,
            self.layer_lifecycle.apply_preview_resolutions,
            held=lambda: self.placement.dragging,
        )
        self.still_capture = StillCaptureController(
            self._modal_host,
            project_dir=project_dir,
            project_slug=cfg.project_slug,
            playhead_sec=lambda: current_sec(self.playback, self.duration_sec),
            on_notification=self.show_notification,
        )
        self.project_render = ProjectRenderController(
            session,
            cfg,
            self._modal_host,
            duration_sec=duration_sec,
            playback=playback,
            project_dir=project_dir,
        )
        self.welcome = WelcomeFlow(self._modal_host)
        self.new_presets = NewPresetsController(
            self.library,
            preset_root,
            self._modal_host,
            hold_playback=lambda: hold_paused(self.playback, self.transport.toggle_pause),
            on_notification=self.show_notification,
        )
        self.preset_screening = PresetScreeningController(
            self.library,
            self._modal_host,
            scopes=lambda: dialog_scope_groups(self.session, self.library, preset_root),
            texture_paths=cfg.paths.texture_paths,
            load_settings=self.screening_settings,
            save_settings=self.save_screening_settings,
            hold_playback=lambda: hold_paused(self.playback, self.transport.toggle_pause),
            on_review=lambda: self.editor_mode.request_enter_curation(
                then=self._browse_curation_blacklist
            ),
        )
        self.curation_backup = CurationBackupController(
            self.library,
            self._modal_host,
            backups_dir=backups_dir,
            prompt_pick_backup=lambda on_accept: (
                self.project_switch.prompt_restore_curation(on_accept)
            ),
            open_folder=open_folder,
            on_notification=self.show_notification,
            check_keys=lambda: current_cache_keys(
                CHECK_IDS, self.screening_settings(), cfg.paths.texture_paths
            ),
        )
        self.project_backup = ProjectBackupController(
            self._modal_host,
            project_dir=project_dir,
            backups_dir=backups_dir,
            # Not the frame's answer: a take may have stopped since.
            config_dirty=self._config_save.compute_config_dirty,
            can_save=lambda: self.session.solo_slot is None,
            save=self.prompt_save_config,
            prompt_pick_backup=lambda on_accept: (
                self.project_switch.prompt_restore_project(on_accept)
            ),
            request_restore=lambda archive, slug: (
                self.project_switch.request_restore(archive, slug)
            ),
            open_folder=open_folder,
            on_notification=self.show_notification,
        )
        self.blacklist_reset = BlacklistResetController(
            self.library,
            self._modal_host,
            backups_dir=backups_dir,
            on_notification=self.show_notification,
        )
        self.favourites_reset = FavouritesResetController(
            self.library,
            self._modal_host,
            backups_dir=backups_dir,
            on_notification=self.show_notification,
            on_reset=self._preset_curation.favourites_reset,
        )
        self.shipped_favourites = ShippedFavouritesController(
            self.library,
            self._modal_host,
            backups_dir=backups_dir,
            on_notification=self.show_notification,
        )
        self.default_blacklists = DefaultBlacklistImportController(
            self.library,
            self._modal_host,
            backups_dir=backups_dir,
            on_notification=self.show_notification,
        )
        self.layer_mutations = LayerMutations(
            session,
            preset_root=preset_root,
            duration_sec=duration_sec,
            get_layer_bindings=lambda: self._layer_bindings,
            on_notification=lambda message: self.show_notification(message),
            history=self.edit_history,
            on_enter_each_clip=self._enter_each_clip,
            confirm_each_clip=self._confirm_each_clip,
        )
        self.preset_randomize = PresetRandomizeController(
            session,
            preset_root,
            project_dir,
            duration_sec,
            self._modal_host,
            layer_bindings,
            self.layer_mutations,
            history=self.edit_history,
            catalog=self.library,
            vetter=self.pick_vet,
            on_notification=self.show_notification,
        )
        self.mixer = MixerControls(session, self.layer_mutations)
        self.mixer_meters = MixerMeters()
        self.preset_browser = PresetBrowserControls(
            session,
            preset_root,
            self.library,
            self.layer_mutations,
            preset_list=self.preset_list,
            start_text_input=self._modal_host.start_text_input,
            stop_text_input=self._modal_host.stop_text_input,
            text_input_shared=lambda: (
                self._modal_host.active or self.inline_edit.text_target is not None
            ),
            folder_actions=FolderActions(
                new_tag=lambda: self._preset_curation.prompt_new_tag(),
                rename_tag=lambda tag: self._preset_curation.prompt_rename_tag(tag),
                delete_tag=lambda tag: self._preset_curation.prompt_delete_tag(tag),
                restore_blacklist=lambda folder: (
                    self._preset_curation.prompt_restore_blacklist(folder)
                ),
            ),
            choose_layer=self._prompt_use_on_layer,
        )
        self.tag_manager = TagManagerController(
            self.library,
            self._modal_host,
            self._preset_curation,
            show_tag=self.browse_library,
        )
        self.clip_clipboard = ClipClipboard(
            self.clip_editor,
            self.text_clip_editor,
            seek_to=self.seek_to,
            on_notification=self.show_notification,
        )
        self.preset_clipboard = PresetClipboard(
            self.preset_list,
            self.layer_mutations,
            on_notification=self.show_notification,
        )
        calibration_clicks = CalibrationClicks(
            playback,
            duration_sec,
            on_ui_begin=self._begin_calibration_ui,
            on_ui_restore=self._restore_calibration_ui,
            on_seek=self.seek_to,
            before_begin=self.stop_take,
        )
        self._tap_sync = TapSyncControls(
            cfg,
            calibration_clicks,
            self._modal_host,
            on_notification=self.show_notification,
            on_apply_tap_latency=self._apply_measured_tap_latency,
        )
        self._av_sync = AvSyncControls(
            cfg,
            calibration_clicks,
            self._modal_host,
            on_notification=self.show_notification,
            on_preview_audio_latency=self._preview_audio_latency,
            on_apply_audio_latency=self._apply_measured_audio_latency,
        )
        self.preview_quality_setup = PreviewQualitySetupFlow(
            self._modal_host,
            set_quality=self._use_software_preview_quality,
            busy=lambda: self.calibrating or self.welcome.active,
        )
        self.latency_setup = LatencySetupFlow(
            self._modal_host,
            measure_audio_latency=lambda done: self._av_sync.prompt_start(
                on_close=done
            ),
            calibrate_tap_timing=lambda done: self._tap_sync.prompt_start(
                on_close=done
            ),
            busy=lambda: self.calibrating or self.welcome.active,
            hold_playback=lambda: hold_paused(
                self.playback, self.transport.toggle_pause
            ),
            on_finish=lambda: self.navigator.select(
                initial_selected_id(self.session)
            ),
        )
        self._apply_latency()
        self.editor_mode = EditorModeController(
            session,
            cfg,
            self._config_save,
            self._modal_host,
            project_dir=project_dir,
            layer_bindings=layer_bindings,
            layer_manager=layer_manager,
            catalog=self.library,
            before_enter_curation=self.stop_take,
            on_mode_changed=self._on_editor_mode_changed,
            on_notification=self.show_notification,
        )
        self.navigator = NavigatorControls(self)
        self.inspector = InspectorControls(self)

    @property
    def tap_sync(self) -> TapSyncControls:
        return self._tap_sync

    @property
    def av_sync(self) -> AvSyncControls:
        return self._av_sync

    @property
    def calibrating(self) -> bool:
        """True while either latency calibration has the preview."""
        return self._tap_sync.active or self._av_sync.active

    @property
    def preset_curation(self) -> PresetCurationController:
        return self._preset_curation

    def _begin_calibration_ui(self) -> CalibrationUiSnapshot:
        snapshot = CalibrationUiSnapshot(
            help_visible=self.session.help_visible,
            timeline_panel_open=self.session.timeline.panel_open,
            focus_cursor=self.focus_cursor,
            shell_region=self.shell_focus.region,
        )
        self.close_help()
        if self.session.timeline.panel_open:
            self.session.timeline.panel_open = False
        if (
            self.shell_focus.region is ShellRegion.TIMELINE
            or isinstance(self.focus_cursor, TimelineFocus)
        ):
            self.exit_timeline_submenu()
        return snapshot

    def _restore_calibration_ui(self, snapshot: CalibrationUiSnapshot) -> None:
        self.session.help_visible = snapshot.help_visible
        self.session.timeline.panel_open = snapshot.timeline_panel_open
        if (
            snapshot.shell_region is ShellRegion.TIMELINE
            and snapshot.timeline_panel_open
        ):
            if isinstance(snapshot.focus_cursor, TimelineFocus):
                self.session.timeline.focus_row = snapshot.focus_cursor.row
            self.set_shell_region(ShellRegion.TIMELINE)
        else:
            self._apply_focus_cursor(snapshot.focus_cursor)
            # Exact snapshot: a saved strip cursor outside Timeline stays put.
            self.shell_focus.region = snapshot.shell_region

    def _apply_latency(self) -> None:
        editor = self.cfg.editor
        player = self.playback.player
        player.set_audio_latency_sec(editor.audio_latency_ms / 1000.0)
        player.set_tap_latency_sec(editor.tap_latency_ms / 1000.0)

    def _preview_audio_latency(self, latency_ms: int) -> None:
        """Try a draft audio latency on the player without saving it."""
        self.playback.player.set_audio_latency_sec(latency_ms / 1000.0)

    def _apply_measured_audio_latency(self, latency_ms: int) -> None:
        self.settings.set_audio_latency_ms(latency_ms)
        self.on_audio_latency_changed()
        self._show_latency_row(RowKind.SETTINGS_AUDIO_LATENCY_MS)

    def _apply_measured_tap_latency(self, latency_ms: int) -> None:
        self.settings.set_tap_latency_ms(latency_ms)
        self.on_tap_latency_changed()
        self._show_latency_row(RowKind.SETTINGS_TAP_LATENCY_MS)

    def show_issue(self, slot: str, index: int = 0) -> None:
        """Open the page for the layer's issue at *index* (problems, then
        notices; 0 is the first), on its row."""
        items = layer_issues(self.session, slot).items()
        if not 0 <= index < len(items):
            return
        target = issue_target(self.session, slot, items[index])
        self._show_page_row(target.page_id, target.row)

    def _show_page_row(self, page_id: str, row: RowDescriptor | None) -> None:
        """Select *page_id* and, when given, focus *row* in the inspector."""
        self.navigator.select(page_id)
        focus = self.shell_focus
        if row is None or focus.selected_id != page_id:
            return
        self._apply_focus_cursor(MainFocus(row))
        focus.inspector_cursor = row
        focus.inspector_command_id = None
        self.set_shell_region(ShellRegion.INSPECTOR)

    def _show_latency_row(self, kind: RowKind) -> None:
        """Open Settings > Latency with the measured value focused."""
        self.navigator.open_page(LATENCY_PAGE_ID)
        focus = self.shell_focus
        if focus.selected_id != LATENCY_PAGE_ID:
            return
        focus.inspector_cursor = RowDescriptor(kind)
        focus.inspector_command_id = None
        self.set_shell_region(ShellRegion.INSPECTOR)

    def on_audio_latency_changed(self) -> None:
        self._apply_latency()

    def on_tap_latency_changed(self) -> None:
        self._apply_latency()
        if self._project_has_markers_or_cues():
            self.show_notification(NOTIFICATION_TAP_LATENCY_UNCHANGED_TEXT)

    def _project_has_markers_or_cues(self) -> bool:
        if self.session.song_markers.times:
            return True
        for lane in self.session.timeline.lanes.values():
            if lane.cues:
                return True
        return False

    @property
    def _in_move_mode(self) -> bool:
        return (
            self.layer_rows.moving is not None
            or self.preset_list.move_mode_preset is not None
        )

    @property
    def config_dirty(self) -> bool:
        return self._config_save.config_dirty

    def clear_config_dirty(self) -> None:
        self._config_save.clear_config_dirty()

    @property
    def modal_host(self) -> ModalHost:
        return self._modal_host

    @property
    def modal_active(self) -> bool:
        return self._modal_host.active

    def handle_modal_keydown(self, event: pygame.event.Event) -> bool:
        """Return True when a modal dialog consumed the event."""
        return self._modal_host.handle_keydown(event)

    @property
    def pending_exit(self) -> bool:
        return self._config_save.pending_exit

    def consume_pending_exit(self) -> bool:
        return self._config_save.consume_pending_exit()

    def consume_pending_switch(self) -> bool:
        return self._config_save.consume_pending_switch()

    @property
    def config_save(self) -> ConfigSaveController:
        return self._config_save

    def stop_take(self) -> None:
        """Stop a running take and keep it, before something that needs the
        project as it will stay: saving, rendering, leaving it, or a mode where
        nothing records."""
        if self.on_stop_take is not None:
            self.on_stop_take()

    def try_quit(self) -> bool:
        self.stop_take()
        if self.project_render.busy:
            self.project_render.abort()
        self.welcome.abort()
        self.new_presets.abort()
        self.preset_screening.abort()
        self.pick_vet.abort()
        return self._config_save.try_quit()

    def request_quit(self) -> None:
        """Quit from the menu.

        A clean project sets pending exit so the loop can leave through
        ``consume_pending_exit``. A dirty project only opens the unsaved
        prompt; that dialog sets the flag after save or discard.
        """
        if self.try_quit():
            self._config_save.mark_pending_exit()

    def screening_settings(self) -> ScreeningSettings:
        """App-wide screening settings (as-you-go switches, learned rates)."""
        return self._screening_settings

    def save_screening_settings(self, settings: ScreeningSettings) -> None:
        self._screening_settings = settings
        try:
            persist_screening_settings(settings, self.cfg.user_config_path)
        except (OSError, ValueError) as exc:
            self.show_notification(f"Could not save screening settings: {exc}")

    def _browse_curation_blacklist(self) -> None:
        """Open the curation layer's preset browser on the Blacklisted folder."""
        slot = curation_focus_slot(self.session)
        if slot is not None:
            self.preset_browser.open(slot, collection="blacklisted")

    @property
    def preset_jobs_busy(self) -> bool:
        """A check for new presets or a screening is running."""
        return self.new_presets.busy or self.preset_screening.busy or self.pick_vet.busy

    def prompt_download_packages(self) -> None:
        """File > Download packages: the missing packages Cleave runs on.

        Everything the welcome step offers except the preset packs.
        """
        from cleave.first_run import PRESET_PACK_IDS, first_run_items, needed_items

        items = tuple(
            item
            for item in needed_items(first_run_items())
            if item.id not in PRESET_PACK_IDS
        )
        self._prompt_downloads(items, PACKAGES_COPY)

    def prompt_download_preset_packs(self) -> None:
        """Presets > Download preset packs: the missing preset packs.

        When a pack was downloaded, Check for new presets runs next.
        """
        from cleave.first_run import PRESET_PACK_IDS, first_run_items, needed_items

        items = tuple(
            item
            for item in needed_items(first_run_items())
            if item.id in PRESET_PACK_IDS
        )
        self._prompt_downloads(items, PRESET_PACKS_COPY)

    def _prompt_downloads(
        self, items: tuple[FirstRunItem, ...], copy: DownloadCopy
    ) -> None:
        """Open the download step on *items*.

        Playback pauses while the step is open and resumes when it closes.
        """
        from cleave.first_run import PRESET_PACK_IDS

        if self.welcome.active:
            return
        resume = hold_paused(self.playback, self.transport.toggle_pause)

        def closed() -> None:
            resume()
            if PRESET_PACK_IDS & self.welcome.downloaded:
                self.new_presets.start()

        self.welcome.start(
            items,
            on_close=closed,
            cancel_label=CANCEL_LABEL,
            copy=copy,
        )

    def prompt_about(self) -> None:
        """Open the About Cleave notice."""
        from cleave.about import ABOUT_TITLE, about_body
        from cleave.viz.brand import Logo

        self._modal_host.prompt_notice(
            ABOUT_TITLE,
            body=about_body(update_line=self.updates.about_line()),
            banner=Logo.FULL,
        )

    def prompt_save_changes(self) -> None:
        """Ask whether to save, from a click on the navigator's title. Ctrl+S
        and File > Save do not ask (``prompt_save_config``)."""
        if self.session.solo_slot is not None:
            return
        self.stop_take()
        self._modal_host.prompt_confirm(
            "Save project",
            "Save",
            self.prompt_save_config,
            body=f"Save the changes to {self.cfg.project_slug}?",
        )

    def prompt_save_config(self) -> None:
        if self.session.solo_slot is not None:
            return
        self.stop_take()
        self._config_save.save()

    def handle_keydown(self, event: pygame.event.Event) -> bool:
        """Keys that no shell region claimed.

        Space pauses. Modals and tap-sync own their keys.
        Navigator, inspector, and the timeline strip handle their own arrows.
        """
        if event.type != pygame.KEYDOWN:
            return True

        if self.handle_modal_keydown(event):
            return True

        if (
            not is_preset_curation_mode(self.session.settings.editor_mode)
            and self._tap_sync.active
        ):
            return self._tap_sync.handle_keydown(event) or True

        if event.key == pygame.K_SPACE:
            self.transport.toggle_pause()
            return True

        return True

    def handle_keyup(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYUP:
            self._key_repeat.on_keyup(event.key)

    def arm_key_repeat(
        self,
        key: int,
        mod: int,
        *,
        on_repeat: Callable[[int, int], None],
        accel: bool = True,
    ) -> None:
        self.value_nudge.release()
        self._key_repeat.on_keydown(key, mod, on_repeat=on_repeat, accel=accel)

    def begin_value_nudge(
        self, desc: RowDescriptor, forward: bool, repeatable: bool
    ) -> None:
        """Capture a side-arrow hold and stop any key repeat."""
        self._key_repeat.disarm()
        self.value_nudge.press(desc, forward, repeatable)

    def disarm_value_nudge(self) -> None:
        self.value_nudge.release()

    @property
    def key_held_sec(self) -> float:
        """How long the repeating key has been down; 0 with none."""
        return self._key_repeat.held_sec

    @property
    def key_repeat_armed(self) -> bool:
        return self._key_repeat.is_armed

    @property
    def value_nudge_armed(self) -> bool:
        return self.value_nudge.armed

    def tick(self, dt_sec: float) -> None:
        if not pygame.mouse.get_pressed()[0] or self._modal_host.active:
            self.value_nudge.release()
        self._key_repeat.tick(dt_sec)
        self._sync_text_page()
        self._sync_strip_page()
        # An open menu hangs off a row, so the rows wait for it to close.
        self.navigator_follow.tick(dt_sec, held=self.context_menu.is_open)
        self._config_save.tick()
        self.page_history.observe(self.shell_focus.page_id, dt_sec)
        self.inline_edit.tick(dt_sec)
        self.project_switch.tick(dt_sec)
        if self.project_switch.active and self.preset_browser.active:
            self.preset_browser.cancel()
        self.preset_browser.tick(dt_sec)
        self.value_nudge.tick(dt_sec)
        self.visualiser_resolution.tick(dt_sec)
        self._layer_canvases.tick(dt_sec)
        self._notification_host.clear_expired()
        self.project_render.tick()
        self.project_backup.tick()
        self.welcome.tick()
        self.new_presets.tick()
        self.preset_screening.tick()
        self.pick_vet.tick()
        self.preview_quality_setup.tick()
        self.latency_setup.tick()
        self.updates.tick()
        # The layout mode can change from its row, Generate, or Undo; per-layer
        # rolloff follows it here (a no-op when nothing changed).
        self.layout.reconcile()

    def browse_library(self, collection: PresetCollection) -> None:
        """Open the preset browser in *collection* with no layer chosen, or on
        the layer being curated."""
        slot = curation_focus_slot(self.session)
        if slot is not None:
            self.preset_browser.open(slot, collection=collection)
        else:
            self.preset_browser.open_library(collection)

    def _prompt_use_on_layer(self, path: Path) -> None:
        """Ask which layer gets *path*, kept in the library browser."""
        spec = use_on_layer_spec(
            self.session,
            lambda slot: self._use_on_layer(slot, path),
            focus=layer_slot_of(self.shell_focus.selected_id),
        )
        if spec is None:
            self.show_notification(ALL_LOCKED_TEXT)
            return
        self._modal_host.prompt_list(spec)

    def _use_on_layer(self, slot: str, path: Path) -> None:
        """Put *path* on *slot* and show where it went: the end of the preset
        list the layer plays, or else the layer's own preset row."""
        if not self.preset_browser.use_on(slot, path):
            return
        layer = self.session.layers[slot]
        index = len(layer.preset_list)
        # It plays as a preview already, and stays on screen as the list grows.
        if layer.plays_list and self.preset_list.insert(
            slot, index, path, label="Add preset", verb="Added"
        ):
            page = LAYER_PAGE_PRESET_LIST
            row = RowDescriptor(
                RowKind.TRACK_PRESET_LIST_ITEM, slot=slot, preset_index=index
            )
        else:
            page = LAYER_PAGE_MILKDROP_PRESET
            row = RowDescriptor(RowKind.TRACK_PRESET, slot=slot)
        self._show_inspector_row(layer_page_node_id(slot, page), row)

    def _show_inspector_row(self, page_id: str, row: RowDescriptor) -> None:
        """Open *page_id* in the inspector with *row* focused."""
        self.navigator.select(page_id)
        if self.shell_focus.selected_id != page_id:
            return
        self.set_shell_region(ShellRegion.INSPECTOR)
        self._apply_focus_cursor(MainFocus(row))
        self.shell_focus.inspector_cursor = row
        self.shell_focus.inspector_command_id = None

    def build_view_state(
        self,
        *,
        paused: bool,
        position_sec: float | None = None,
        fps: float | None = None,
    ) -> TuningViewState:
        return self._view_state.build(
            paused=paused, position_sec=position_sec, fps=fps
        )

    @property
    def focus_descriptor(self) -> RowDescriptor:
        return cursor_main_descriptor(self.focus_cursor)

    @focus_descriptor.setter
    def focus_descriptor(self, descriptor: RowDescriptor) -> None:
        self._apply_focus_cursor(MainFocus(descriptor))

    @property
    def focus_cursor(self) -> FocusCursor:
        # A reorder moves the strip lane with its layer (``keeping_focus_row``).
        if isinstance(self._focus_cursor, TimelineFocus):
            return TimelineFocus(self.session.timeline.focus_row)
        return self._focus_cursor

    @focus_cursor.setter
    def focus_cursor(self, cursor: FocusCursor) -> None:
        self._apply_focus_cursor(cursor)

    def _apply_focus_cursor(self, cursor: FocusCursor) -> None:
        if isinstance(cursor, TimelineFocus):
            self._move_strip_cursor(cursor.row)
            self._select_timeline_row_page(cursor.row)
            return
        self._focus_cursor = cursor
        if isinstance(cursor, MainFocus):
            self.song_markers.sync_focus(cursor.descriptor)

    def _move_strip_cursor(self, row: int) -> None:
        """Put the strip's keys on *row*. The inspector keeps its page."""
        self._focus_cursor = TimelineFocus(row)
        tl = self.session.timeline
        if row != tl.focus_row:
            # Drop in-progress clip flash so returning to a remembered
            # selection shows the settled tick, not a restart blink.
            tl.selected_clip_flash_start_ms = None
        tl.focus_row = row

    def _page_row_key(self) -> str | None:
        """The key of the layer whose page is open, its clips' page included."""
        page_id = self.shell_focus.selected_id
        return row_key_of(page_id) or timeline_row_slot_of(page_id)

    def _select_timeline_row_page(self, row: int) -> None:
        """Show the strip row at *row* in the inspector: its layer's own page,
        or a visualizer's clip page while a clip on it is selected. An open clip
        or look page of a text layer stays, on this row's clip if it was another
        layer's."""
        key = strip_row_key(self.session, row)
        if key is None:
            return
        if is_text_key(key):
            page_id = self._text_row_page(key)
        elif self.session.timeline.clip_selection.on_slot(key):
            page_id = timeline_row_node_id(key)
        else:
            page_id = row_node_id(key)
        self._show_strip_page(page_id)

    def _show_strip_page(self, page_id: str) -> None:
        """Open *page_id* and leave the keys on the strip."""
        self.navigator.open_to(page_id)
        self.shell_focus.selected_id = page_id

    def show_strip_layer(self, row: int) -> None:
        """Move the strip to *row* and open its layer's own page, whichever of
        the layer's pages was open."""
        self.set_timeline_focus_row(row)
        key = strip_row_key(self.session, row)
        if key is not None:
            self._show_strip_page(row_node_id(key))

    def visit_strip_row(self, row: int) -> None:
        """Move the strip to *row* for a button that is pressed in the middle of
        other work, such as solo. An open page of its layer stays, and so do
        selected clips on it. Otherwise it opens the layer's own page."""
        key = strip_row_key(self.session, row)
        if key is None:
            return
        if self._page_row_key() == key:
            if self.shell_focus.region is ShellRegion.TIMELINE:
                self._move_strip_cursor(row)
            else:
                self.session.timeline.focus_row = row
        elif self.session.timeline.clip_selection.on_slot(key):
            self.set_timeline_focus_row(row)
            if is_text_key(key):
                self.show_text_clip_page(key)
        else:
            if clip_selection_allowed(self.session):
                clear_clip_selection(self.session)
            self.show_strip_layer(row)

    def _sync_strip_page(self) -> None:
        """While the strip has the keys, a visualizer's page gives way to its clip
        page once a clip on it becomes selected, however that came about."""
        selection = self.session.timeline.clip_selection
        if selection == self._synced_selection:
            return
        self._synced_selection = selection
        if self.shell_focus.region is not ShellRegion.TIMELINE:
            return
        slot = layer_slot_of(self.shell_focus.selected_id)
        timeline = self.session.timeline
        if (
            slot is not None
            and slot == strip_row_key(self.session, timeline.focus_row)
            and selection.on_slot(slot)
        ):
            self._show_strip_page(timeline_row_node_id(slot))

    def _text_row_page(self, key: str) -> str:
        """The page to show for the text row *key*, given the one open."""
        open_id = self.shell_focus.selected_id
        tab = text_page_of(open_id)
        on_clip = is_text_clip_page(open_id)
        if text_key_of(open_id) == key and (on_clip or tab is not None):
            return open_id
        clip_page = text_clip_node_id(key, tab)
        if (on_clip or tab is not None) and clip_page in text_clip_node_ids(self.session):
            return clip_page
        return row_node_id(key)

    def show_text_clip_page(self, key: str) -> None:
        """Show the page of the clips selected on the text row *key*, on the tab
        that is open. A page for every clip on the layer stays while they are the
        ones selected."""
        open_id = self.shell_focus.selected_id
        tab = text_page_of(open_id)
        if tab is not None and text_key_of(open_id) == key and self._every_clip_selected(key):
            return
        page_id = text_clip_node_id(key, tab)
        self.navigator.open_to(page_id)
        self.shell_focus.selected_id = page_id

    def open_text_clip(self, key: str, index: int) -> None:
        """Select the text layer's clip at *index* and open its page."""
        self.text_clip_editor.select_index(key, index)
        self.navigator.select(text_clip_node_id(key))
        self.navigator.activate()
        self.shell_focus.inspector_cursor = RowDescriptor(
            RowKind.TEXT_CLIP_PICK, text_layer=key, clip_index=index
        )

    def pick_text_clips(self, key: str, index: int | None) -> None:
        """Press a clip button of an open text page: the clip at *index*, or
        with None, All, which goes back to the clip on show once all are.

        The layer's own page is for all its clips, so a press there starts
        from them all, and opens the page of the ones it leaves.
        """
        layer_id = text_layer_id_of(key)
        clips = self.text_clip_editor.clips(key)
        if layer_id is None or not clips:
            return
        if waits_for_take(self.session, SELECT_CLIPS, self.show_notification):
            return
        whole_layer = self.shell_focus.selected_id == row_node_id(key)
        shown = self.text_layers.layer(layer_id).clip()
        if index is None and shown in clips:
            if whole_layer or self._every_clip_selected(key):
                self.text_clip_editor.select_index(key, clips.index(shown))
            else:
                self.text_layers.select_all_clips(layer_id)
        elif index is not None:
            if whole_layer:
                self.text_layers.select_all_clips(layer_id)
            self.text_layers.toggle_clip(layer_id, index)
        if whole_layer and not self._every_clip_selected(key):
            self.show_text_clip_page(key)

    def pick_only_text_clip(self, key: str, index: int) -> None:
        """Select the text layer's clip at *index* and no other, from the number
        on its clip button. The layer's own page gives way to the clip's."""
        if waits_for_take(self.session, SELECT_CLIPS, self.show_notification):
            return
        self.text_clip_editor.select_index(key, index)
        if self.shell_focus.selected_id == row_node_id(key):
            self.show_text_clip_page(key)

    def _every_clip_selected(self, key: str) -> bool:
        """Whether the selection is every clip on the text layer, and no other."""
        clips = {(key, clip.start) for clip in self.text_clip_editor.clips(key)}
        return self.session.timeline.clip_selection.clips == clips

    def select_page_clips(self) -> None:
        """Select every clip on the text layer whose look page is open, since
        that page is for them all. Nothing on any other page."""
        page_id = self.shell_focus.selected_id
        key = text_key_of(page_id)
        if key is None or is_text_clip_page(page_id) or text_page_of(page_id) is None:
            return
        layer_id = text_layer_id_of(key)
        if layer_id is not None and not self._every_clip_selected(key):
            self.text_layers.select_all_clips(layer_id)

    def _sync_text_page(self) -> None:
        """Keep an open text page in step with the clips. A layer's look page
        gives way to its clips' own once only some are selected, as after Undo or
        a new clip, and takes them all again once none is. A clip's page gives
        way to the layer's once it has none, and its Main, which is for one
        clip, once all of several are selected."""
        page_id = self.shell_focus.selected_id
        key = text_key_of(page_id)
        if key is None or is_preset_curation_mode(self.session.settings.editor_mode):
            return
        clips = self.text_clip_editor.clips(key)
        if is_text_clip_page(page_id):
            if not clips:
                self.navigator.show_in_place(row_node_id(key))
            elif (
                text_page_of(page_id) is None
                and len(clips) > 1
                and self._every_clip_selected(key)
            ):
                # The keys stay where they are, on the strip or on a button.
                self.shell_focus.selected_id = row_node_id(key)
        elif text_page_of(page_id) is not None and clips:
            if self.session.timeline.clip_selection.on_slot(key):
                self.show_text_clip_page(key)
            else:
                self.select_page_clips()

    def _follow_strip_rows(self) -> None:
        """Keep a focused strip on its row after an undo or redo moved the rows,
        or on the row that took its place. An open page of its layer stays."""
        if isinstance(self.focus_cursor, TimelineFocus):
            row = self._clamped_timeline_focus_row()
            if self._page_row_key() == strip_row_key(self.session, row):
                self._move_strip_cursor(row)
                return
            self._apply_focus_cursor(TimelineFocus(row))

    def _leave_timeline_row_page(self) -> None:
        """Return a timeline row page to the Timeline page once the strip closes."""
        if timeline_row_slot_of(self.shell_focus.selected_id) is not None:
            self.shell_focus.selected_id = "timeline"

    def _on_editor_mode_changed(self) -> None:
        self._view_state.invalidate_structure()
        if isinstance(self.focus_cursor, TimelineFocus):
            self.exit_timeline_submenu()
        self._normalize_focus_cursor()
        self._focus_curation_preset()

    def _focus_curation_preset(self) -> None:
        """Open the curation layer with its Preset row focused, ready to browse."""
        slot = curation_focus_slot(self.session)
        if slot is None:
            return
        self._show_inspector_row(
            layer_node_id(slot), RowDescriptor(RowKind.TRACK_PRESET, slot=slot)
        )

    def _apply_render_color_format(self) -> None:
        """Reallocate every buffer at the format High precision rendering picks."""
        if self._compositor is None or self._post_process is None:
            return
        apply_color_format(
            render_color_format(self.cfg.editor.high_precision_rendering),
            self._compositor,
            self._post_process,
            self._masked_compositor,
        )

    def _normalize_focus_cursor(self) -> None:
        row_count = strip_row_count(self.session)
        if isinstance(self.focus_cursor, TimelineFocus):
            if row_count == 0:
                self._apply_focus_cursor(TimelineFocus(0))
            elif self.focus_cursor.row >= row_count:
                self._apply_focus_cursor(TimelineFocus(row_count - 1))
            return
        tl = self.session.timeline
        if row_count <= 0:
            tl.focus_row = 0
        elif tl.focus_row >= row_count:
            tl.focus_row = row_count - 1

    def handle_move_mode_keydown(self, event: pygame.event.Event) -> bool:
        """Reorder keys while move mode is active. True when consumed."""
        if not self._in_move_mode:
            return False
        if event.key in (pygame.K_ESCAPE, pygame.K_BACKSPACE):
            self._cancel_move_mode()
            return True
        if event.key == pygame.K_UP:
            self._nudge_move_mode(-1)
            return True
        if event.key == pygame.K_DOWN:
            self._nudge_move_mode(1)
            return True
        if event.key == pygame.K_m:
            self.confirm_move_mode()
            return True
        if event.key in (pygame.K_RETURN, pygame.K_l):
            return True
        return False

    def _nudge_move_mode(self, direction: int) -> None:
        if self.preset_list.move_mode_preset is not None:
            self.preset_list.swap_item(direction)
            return
        moving = self.layer_rows.moving
        if moving is not None:
            self.layer_rows.step(moving, direction)

    def confirm_move_mode(self) -> None:
        self.layer_rows.confirm_move_mode()
        self.preset_list.confirm_move_mode()

    def _cancel_move_mode(self) -> None:
        self.layer_rows.cancel_move_mode()
        self.preset_list.cancel_move_mode()

    def _rebuild_view(self) -> None:
        self.confirm_move_mode()
        self.navigator.reconcile()

    def _focus_layer_inspector(self, node_id: str) -> None:
        self.navigator.select(node_id)
        self.navigator.activate()

    def _hold_text_clip(self, target: Hashable) -> None:
        """Select the text clip whose value is being typed or picked, so what is
        entered goes to it even once the playhead has moved on."""
        if not isinstance(target, RowDescriptor) or target.kind not in TEXT_CLIP_EDIT_KINDS:
            return
        layer_id = text_layer_id_of(target.text_layer)
        if layer_id is not None:
            self.text_layers.layer(layer_id).show_clip()

    def _current_text_clip(self, key: str) -> TextClip | None:
        layer_id = text_layer_id_of(key)
        return (
            None
            if layer_id is None
            else self.text_layers.layer(layer_id).clip()
        )

    def add_text_clip(self, key: str) -> None:
        """Add a clip to the text layer at the playhead, or in the next gap,
        and open its words."""
        layer_id = text_layer_id_of(key)
        if layer_id is None or self.text_clip_editor.refused((key,)):
            return
        if not self.text_clip_editor.add_clip_after(key, self.playhead_sec()):
            self.show_notification("No room for a clip after the playhead")
            return
        self.text_layers.prompt_clip_text(layer_id, new=True)

    def delete_text_clip(self, key: str) -> None:
        """Ask, then remove the clip the text layer's page shows, or every
        selected one when it is one of several."""
        clip = self._current_text_clip(key)
        if clip is None or self.text_clip_editor.refused((key,)):
            return
        show_text_clip(self.session, key, clip.start)
        self.text_clip_editor.prompt_delete_selected(key)

    def _show_text_layer(self, layer_id: str) -> None:
        """Open a text layer's page with its first clip focused."""
        item = text_layer_key(layer_id)
        self._show_inspector_row(
            row_node_id(item),
            RowDescriptor(RowKind.TEXT_LAYER_CLIP, text_layer=item, clip_index=0),
        )

    def _leave_text_layer(self, layer_id: str, nearest: str | None) -> None:
        """Move off any page of a text layer that is gone."""
        if text_key_of(self.shell_focus.selected_id) != text_layer_key(layer_id):
            return
        page = "layers"
        if nearest is not None:
            page = row_node_id(text_layer_key(nearest))
        self.navigator.show_in_place(page)

    def _leave_undone_text_layer(self) -> None:
        """Move off a text layer's pages when Undo or Redo took the layer away,
        and stop holding text once none is left on."""
        end_empty_hold(self.session)
        layer_id = text_layer_id_of(text_key_of(self.shell_focus.selected_id))
        if layer_id is not None and (
            find_text_layer(self.session.text, layer_id) is None
        ):
            self._leave_text_layer(layer_id, None)

    def open_visualizer(self, slot: str) -> None:
        """Open the page of the visualizer *slot*, if there is one."""
        if slot in self.session.layers:
            self._focus_layer_inspector(layer_node_id(slot))

    def _focus_added_layer(self) -> None:
        order = self.session.layer_z_order
        if not order:
            return
        self._focus_layer_inspector(layer_node_id(order[-1]))

    def _focus_deleted_layer(self, slot: str, prior_index: int | None) -> None:
        visible = tuple(
            node.id
            for node in build_navigator(
                self.session, self.shell_focus.nav_expanded | {"layers"}
            )
            if not node.is_line
        )
        target = reconcile_nav_id(
            visible,
            layer_node_id(slot),
            self.session.layer_z_order,
            prior_index=prior_index,
        )
        self.navigator.select(target)
        self.navigator.activate()
        self._clamp_timeline_focus_row()

    def _clamp_timeline_focus_row(self) -> None:
        row_count = strip_row_count(self.session)
        if isinstance(self.focus_cursor, TimelineFocus):
            if row_count <= 0:
                self._apply_focus_cursor(TimelineFocus(0))
                return
            if self.focus_cursor.row >= row_count:
                self._apply_focus_cursor(TimelineFocus(row_count - 1))
            return
        timeline = self.session.timeline
        if row_count <= 0:
            timeline.focus_row = 0
        elif timeline.focus_row >= row_count:
            timeline.focus_row = row_count - 1

    def _move_preset_list_selection(self, slot: str, index: int) -> None:
        """Move a selection already on one of *slot*'s list entries to *index*.

        A selection on any other row or page stays put.
        """
        cursor = self.shell_focus.inspector_cursor
        if (
            cursor is not None
            and cursor.kind is RowKind.TRACK_PRESET_LIST_ITEM
            and cursor.slot == slot
        ):
            self._focus_preset_list_item(slot, index)

    def _focus_preset_list_item(self, slot: str, index: int) -> None:
        """Keep the inspector selection on a preset row as it moves."""
        descriptor = RowDescriptor(
            RowKind.TRACK_PRESET_LIST_ITEM,
            slot=slot,
            preset_index=index,
        )
        self._apply_focus_cursor(MainFocus(descriptor))
        focus = self.shell_focus
        focus.inspector_cursor = descriptor
        focus.inspector_command_id = None

    def select_song_marker(self, index: int) -> None:
        """Select song marker *index* and show it on the Song Markers page."""
        if not 0 <= index < len(self.session.song_markers.markers):
            return
        self.navigator.select("timeline.song_markers")
        if self.shell_focus.selected_id != "timeline.song_markers":
            return
        self.song_markers.select(index)
        self._focus_song_marker(index)

    def _refocus_restored_marker(self) -> None:
        """Keep the Song Markers page's cursor on a marker undo or redo left."""
        focus = self.shell_focus
        cursor = focus.inspector_cursor
        if cursor is None or cursor.kind is not RowKind.SONG_MARKER_ITEM:
            return
        markers = self.session.song_markers
        if (
            markers.selected_index is None
            and markers.markers
            and cursor.marker_index is not None
        ):
            markers.selected_index = min(
                cursor.marker_index, len(markers.markers) - 1
            )
        self._set_song_marker_cursor(markers.selected_index)

    def _focus_song_marker(self, marker_index: int | None) -> None:
        if self.shell_focus.selected_id != "timeline.song_markers":
            return
        self._set_song_marker_cursor(marker_index)
        self.set_shell_region(ShellRegion.INSPECTOR)

    def _set_song_marker_cursor(self, marker_index: int | None) -> None:
        focus = self.shell_focus
        if marker_index is None:
            focus.inspector_cursor = None
            focus.inspector_command_id = None
        else:
            focus.inspector_cursor = RowDescriptor(
                RowKind.SONG_MARKER_ITEM,
                marker_index=marker_index,
            )
            focus.inspector_command_id = None

    def toggle_layer_locked(self, slot: str) -> None:
        session = self.session
        layer = session.layers[slot]
        timeline = session.timeline
        if (
            not layer.locked
            and slot in timeline.armed_slots
            # A take changes the clips, so it could not end on a locked layer.
            and waits_for_take(
                session,
                f"lock {layers_label(session, (slot,))}",
                self.show_notification,
            )
        ):
            return
        layer.locked = not layer.locked

    def toggle_text_layer_locked(self, key: str) -> None:
        self.text_layers.toggle_locked(text_layer_id_of(key) or "")

    def toggle_post_fx_locked(self) -> None:
        post_fx = self.session.post_fx
        post_fx.locked = not post_fx.locked

    def toggle_mixer_locked(self) -> None:
        self.session.mixer_locked = not self.session.mixer_locked

    def toggle_split_screen_locked(self) -> None:
        self.layout.toggle_locked()

    def toggle_timeline_locked(self) -> None:
        timeline = self.session.timeline
        if waits_for_take(
            self.session, "lock the timeline", self.show_notification
        ):
            return
        timeline.locked = not timeline.locked

    def _refresh_rows(self) -> None:
        """Refresh the layers once Generate or a fill has written their rows."""
        if self._layer_bindings is not None:
            self._layer_bindings.on_rows_change()

    def _enter_each_clip(self, slot: str, previous: str) -> None:
        """A layer's presets now change on each clip: give its clips presets.

        Runs inside the trigger change's undo step.
        """
        enter_each_clip(self.session, slot, previous, self.duration_sec)

    def _confirm_each_clip(self, slot: str, apply: Callable[[], None]) -> None:
        """Run ``apply`` to move the layer to each clip, asking first when it
        would change clips or presets the user has set up. A row that follows its
        stem has none."""
        if self.session.timeline.locked and not follows_stem(self.session, slot):
            self.show_notification(TIMELINE_LOCK_REASON)
            return
        change = each_clip_change(self.session, slot, self.duration_sec)
        if not change.destructive:
            apply()
            return
        self._modal_host.prompt_confirm(
            f"Switch {row_name(self.session, slot)} to timeline clip?",
            "Switch",
            apply,
            body=change.summary(),
        )

    def browse_clip_preset(self, slot: str, t_sec: float | None = None) -> None:
        """Open the preset browser to replace what plays during the selected clip.

        Timeline clip: the clip's own preset. Timer: the list entry the timer
        plays at *t_sec*, or as the clip starts. Never, or an empty list: the layer's own preset.
        projectM has nothing to replace.
        """
        clip = self.clip_editor.selected(slot)
        if clip is None:
            return
        if not is_each_clip(self.session, slot):
            row = clip_preset_row(
                self.session, slot, row_clips(self.session, slot, self.duration_sec), clip
            )
            if row.trigger == "off":
                self.preset_browser.open(slot)
            elif row.trigger == "timer" and row.list_index is not None:
                played = (
                    None
                    if t_sec is None
                    else label_at(
                        row_labels(
                            row_clips(self.session, slot, self.duration_sec),
                            row_presets(self.session, slot),
                        ),
                        t_sec,
                    )
                )
                index = None if played is None else played.index
                self.browse_list_preset(slot, row.list_index if index is None else index)
            elif row.trigger == "projectm":
                self.navigator.select(layer_page_node_id(slot, LAYER_PAGE_MILKDROP_PRESET))
                self.navigator.activate()
            return
        reason = clip_preset_lock_reason(self.session, slot)
        if reason is not None:
            self.show_notification(reason)
            return
        # The clip on a row that follows its stem holds what its list deals it:
        # a preset chosen for it makes the row the user's own.
        choose = (
            (lambda path: self._choose_clip_preset(slot, path))
            if self.session.layers[slot].follow_stem
            else None
        )
        view = clip_preset_view(self.session, slot, clip, self.duration_sec)
        if view.empty:
            self.preset_browser.open(
                slot,
                on_choose=lambda path: self._choose_clip_preset(slot, path),
                for_clip=True,
            )
        elif view.list_index is not None:
            self.preset_browser.open(
                slot,
                replace_index=view.list_index,
                on_choose=choose,
                for_clip=True,
            )

    def _choose_clip_preset(self, slot: str, path: Path) -> None:
        entry = self.preset_list.adopt(path)
        if entry is not None:
            self.clip_editor.set_preset(slot, entry)

    def browse_list_preset(self, slot: str, index: int) -> None:
        """Open the preset browser to replace the layer's list entry *index*."""
        self.preset_browser.open(slot, replace_index=index)

    def convert_to_each_clip(self, slot: str) -> None:
        """Cut a timer layer's row into clips and let each hold its preset."""
        self.layer_mutations.set_preset_switching_trigger(slot, "timeline")

    def _sync_each_clip_layers(
        self, before: EditSnapshot, keeps_list_order: bool
    ) -> None:
        for slot in sync_each_clip_layers(
            self.session,
            self.duration_sec,
            before,
            keeps_list_order=keeps_list_order,
        ):
            self.preset_list.refresh_switching(slot)

    def do_seek(self, delta_sec: float) -> None:
        self._tell_take_of_seek(self.playhead_sec() + delta_sec)
        if self._layer_bindings is not None:
            self._layer_bindings.on_seek(delta_sec)
        else:
            seek(self.playback, delta_sec, self.duration_sec)

    @property
    def bar_lane_shown(self) -> bool:
        """True when the timeline strip shows its numbered bar lane."""
        return self.session.timeline.show_bar_grid and self.transport.has_bars

    def playhead_sec(self) -> float:
        return current_sec(self.playback, self.duration_sec)

    def paste_clips_at_playhead(self) -> None:
        """Paste copied clips at the playhead, topmost on the focused strip row (Ctrl+V)."""
        row = self.strip_clip_row()
        if row is not None:
            self.clip_clipboard.paste(row, self.playhead_sec())

    def _tell_take_of_seek(self, target_sec: float) -> None:
        if self.on_before_seek is not None:
            self.on_before_seek(target_sec)

    def seek_to(self, position_sec: float) -> None:
        """Absolute seek; routes through ``on_seek`` (PCM flush + preset re-apply)."""
        target = max(0.0, min(float(position_sec), self.duration_sec))
        current = current_sec(self.playback, self.duration_sec)
        self._tell_take_of_seek(target)
        if self._layer_bindings is not None:
            self._layer_bindings.on_seek(target - current)
        else:
            seek_to(self.playback, target, self.duration_sec)

    def _use_software_preview_quality(self) -> None:
        self.settings.set_preview_quality(SOFTWARE_RENDERER_PREVIEW_QUALITY)
        self.layer_lifecycle.apply_preview_resolutions()

    def show_notification(self, message: str) -> None:
        self._notification_host.show(
            message,
            display_sec=self.cfg.editor.notification_display_sec,
        )

    def dismiss_notification(self) -> None:
        self._notification_host.dismiss()

    def notification_active(self) -> PanelNotificationActive:
        return self._notification_host.active()

    def prompt_generate_timeline(self) -> None:
        self._timeline_presets.prompt(self.duration_sec)

    def prompt_fill_all_rows(self) -> None:
        self.row_fill.prompt_fill_all()

    def prompt_snap_clips(self) -> None:
        self._timeline_snap.prompt_cues()

    def prompt_snap_clips_to_song_markers(self) -> None:
        self._timeline_snap.prompt_song_markers()

    def prompt_snap_song_markers(self) -> None:
        self.song_markers.prompt_snap()

    def prompt_set_visualizer_cuts(self) -> None:
        self._timeline_cuts.prompt()

    def strip_clip_row(self) -> str | None:
        """The focused strip row's key while the strip has the keys, for clip Cut, Copy, and Paste."""
        if self.shell_focus.region is not ShellRegion.TIMELINE:
            return None
        timeline = self.session.timeline
        if not timeline.panel_open or timeline.recording:
            return None
        return strip_row_key(self.session, timeline.focus_row)

    def clip_editor_for(self, row: str | None) -> ClipEditor | TextClipEditor:
        """What edits the clips on strip row *row*: layer clips, or a text's."""
        return self.text_clip_editor if is_text_key(row) else self.clip_editor

    def preset_edit_target(self) -> PresetEditTarget | None:
        """The focused preset list entry or Milkdrop Preset row, for Cut, Copy, and Paste."""
        focus = self.shell_focus
        desc = focus.inspector_cursor
        if focus.region is not ShellRegion.INSPECTOR or desc is None:
            return None
        slot = desc.slot
        if slot is None or slot not in self.session.layers:
            return None
        if desc.kind is RowKind.TRACK_PRESET:
            index = None
        elif desc.kind is RowKind.TRACK_PRESET_LIST_ITEM:
            index = desc.preset_index
            if index is None or not 0 <= index < len(
                self.session.layers[slot].preset_list
            ):
                return None
        else:
            return None
        return PresetEditTarget(
            slot, index, section_lock_blocks_mutation(self.session, desc)
        )

    def _edit_scope_locked(self, scope: EditScope) -> bool:
        """True when the section an undo entry of *scope* changes is locked."""
        session = self.session
        if scope == TIMELINE_SCOPE:
            return bool(session.timeline.locked)
        if scope == POST_FX_LINE_SCOPE:
            return bool(session.post_fx.locked)
        if scope == SPLIT_SCREEN_SCOPE:
            return bool(session.layout.locked)
        text_id = scope_text_layer(scope)
        if text_id is not None:
            # One the step would bring back is not here to be locked.
            return row_locked(session, text_layer_key(text_id))
        slot = layer_scope_slot(scope)
        if slot is None or slot not in session.layers:
            return True
        return section_lock_blocks_mutation(
            session, RowDescriptor(RowKind.TRACK_PRESET_LIST_ITEM, slot=slot)
        )

    def undo(self) -> None:
        if self._notify_locks(self.edit_history.undo_locks, "undo"):
            return
        label = self.edit_history.undo()
        if label is not None:
            self._follow_strip_rows()
            self._leave_undone_text_layer()
            self.show_notification(f"Undid {label}")

    def _notify_locks(self, scopes: frozenset[EditScope], verb: str) -> bool:
        """Name the locks the next undo or redo waits on. True when there are any."""
        if not scopes:
            return False
        names = ["the timeline"] if TIMELINE_SCOPE in scopes else []
        if POST_FX_LINE_SCOPE in scopes:
            names.append("Post-FX")
        if SPLIT_SCREEN_SCOPE in scopes:
            names.append("Split Screen")
        rows = {
            slot
            for scope in scopes
            if (slot := layer_scope_slot(scope)) in self.session.layers
        } | {
            text_layer_key(text_id)
            for scope in scopes
            if (text_id := scope_text_layer(scope)) is not None
        }
        if rows:
            names.append(rows_label(self.session, rows))
        self.show_notification(f"Unlock {' and '.join(names)} to {verb} this step")
        return True

    def redo(self) -> None:
        if self._notify_locks(self.edit_history.redo_locks, "redo"):
            return
        label = self.edit_history.redo()
        if label is not None:
            self._follow_strip_rows()
            self._leave_undone_text_layer()
            self.show_notification(f"Redid {label}")

    def seek_song_marker(self, desc: RowDescriptor) -> None:
        if desc.marker_index is None:
            return
        if section_lock_blocks_mutation(self.session, desc):
            return
        times = self.session.song_markers.times
        if 0 <= desc.marker_index < len(times):
            self.seek_to(times[desc.marker_index])

    def close_help(self) -> None:
        """Hide the help column. Focus stays where it is."""
        self.session.help_visible = False

    def open_placement_grid(self) -> None:
        """Open the placement grid for the selected item. An open text field
        keeps its value first, so a typed position is the one the grid shows."""
        if self.inline_edit.text_target is not None:
            self.inline_edit.finish()
        self.context_menu.close()
        self.placement_grid.open()

    def set_shell_region(self, region: ShellRegion) -> None:
        """Give *region* keyboard scope and keep the strip cursor in sync.

        Entering Timeline selects the stored lane, clamped to the row count.
        Leaving Timeline replaces a ``TimelineFocus`` cursor with the timeline
        header stand-in and leaves the stored lane in place.
        """
        if region is ShellRegion.TIMELINE:
            self.shell_focus.region = ShellRegion.TIMELINE
            self._apply_focus_cursor(
                TimelineFocus(self._clamped_timeline_focus_row())
            )
            return
        if isinstance(self.focus_cursor, TimelineFocus):
            self._apply_focus_cursor(
                MainFocus(RowDescriptor(RowKind.TIMELINE_HEADER))
            )
        self.shell_focus.region = region

    def press_strip(self) -> None:
        """Give the strip the keys for a pointer press on it. What was pressed
        chooses the page, so the open one stays until then."""
        self.shell_focus.region = ShellRegion.TIMELINE
        self._move_strip_cursor(self._clamped_timeline_focus_row())

    def _clamped_timeline_focus_row(self) -> int:
        row_count = strip_row_count(self.session)
        row = self.session.timeline.focus_row
        if row_count <= 0 or row < 0:
            return 0
        if row >= row_count:
            return row_count - 1
        return row

    def set_timeline_focus_row(self, row: int) -> None:
        """Move the strip lane to *row* without granting keyboard scope."""
        if self.shell_focus.region is ShellRegion.TIMELINE:
            self._apply_focus_cursor(TimelineFocus(row))
            return
        self.session.timeline.focus_row = row

    def show_timeline_strip(self, shown: bool) -> None:
        """Show or hide the strip and remember the choice. A take keeps it open."""
        timeline = self.session.timeline
        if not shown and waits_for_take(
            self.session, "hide the timeline strip", self.show_notification
        ):
            return
        timeline.panel_open = shown
        self.settings.set_show_timeline_strip(shown)
        if shown:
            return
        if self.shell_focus.region is ShellRegion.TIMELINE:
            self.set_shell_region(ShellRegion.NAVIGATOR)
        self._leave_timeline_row_page()

    def exit_timeline_submenu(self) -> None:
        if self.shell_focus.region is ShellRegion.TIMELINE:
            self.set_shell_region(ShellRegion.NAVIGATOR)
            return
        if not isinstance(self.focus_cursor, TimelineFocus):
            return
        self._apply_focus_cursor(
            MainFocus(RowDescriptor(RowKind.TIMELINE_HEADER))
        )
