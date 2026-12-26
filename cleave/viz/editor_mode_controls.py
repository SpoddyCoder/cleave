"""Editor mode transitions for live tuning (visualizer vs preset curation)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from cleave.config import CleaveConfig, load_config, missing_preset_anchor_notification
from cleave.preset_library import UNFILTERED_CATALOG, PresetCatalog
from cleave.preset_playlist import PresetPlaylist, scan_all_layers
from cleave.project import load_manifest
from cleave.viz.config_save import ConfigSaveController
from cleave.viz.live_layer_bindings import LiveLayerBindings
from cleave.viz.modal import ButtonRole, ModalHost, ModalOption
from cleave.viz.session import (
    EditorMode,
    TuningSession,
    session_from_cfg,
    set_layer_stem,
)

if TYPE_CHECKING:
    from cleave.viz.wiring import LayerManager

_ENTER_CURATION_DIRTY_MESSAGE = (
    "Save changes before entering preset curation mode?"
)


def is_preset_curation_mode(editor_mode: str) -> bool:
    return editor_mode == "preset_curation"


def render_sections_active(session: TuningSession) -> bool:
    """False while one preset is judged plainly: in preset curation, and on a
    layer the preset browser borrows. Overlay, post-FX, and timeline must not
    affect output then."""
    return (
        not is_preset_curation_mode(session.settings.editor_mode)
        and session.borrowed_slot is None
    )


def stack_layout_active(session: TuningSession) -> bool:
    """True when layers stack with their own blend mode and base opacity.

    False under the split layout, where each layer fills its own region instead.
    """
    return render_sections_active(session) and session.layout.mode == "stack"


def preset_switching_active(editor_mode: str) -> bool:
    """False in preset curation: auto rotation must not run or notify."""
    return not is_preset_curation_mode(editor_mode)


def curation_focus_slot(session: TuningSession) -> str | None:
    """Layer under curation (first in z-order), or None when not curating."""
    if not is_preset_curation_mode(session.settings.editor_mode) or not session.layer_z_order:
        return None
    return session.layer_z_order[0]


def _replace_cfg(target: CleaveConfig, fresh: CleaveConfig) -> None:
    target.paths = fresh.paths
    target.layers = fresh.layers
    target.editor = fresh.editor
    target.layer_z_order = list(fresh.layer_z_order)
    target.render = fresh.render
    target.timeline = fresh.timeline
    target.mixer_audio_line = fresh.mixer_audio_line
    target.config_path = fresh.config_path
    target.user_config_path = fresh.user_config_path
    target.full_mix_audio_gain = fresh.full_mix_audio_gain
    target.stem_audio_gain = fresh.stem_audio_gain
    target.resolution_width = fresh.resolution_width
    target.resolution_height = fresh.resolution_height
    target.render_fps = fresh.render_fps
    target.render_quality = fresh.render_quality
    target.render_format = fresh.render_format
    target.render_hdr_peak_nits = fresh.render_hdr_peak_nits
    target.render_sdr_white_nits = fresh.render_sdr_white_nits
    target.project_slug = fresh.project_slug


def _merge_session_state(
    target: TuningSession,
    fresh: TuningSession,
    *,
    editor_mode: EditorMode | None = None,
    panel_open: bool | None = None,
) -> None:
    preserve_help = target.help_visible
    preserve_editor_mode = target.settings.editor_mode
    failure_tracker = target.preset_failure_notify_tracker
    log_tracker = target.projectm_log_notify_tracker
    silent_stems = target.silent_stems
    song_tempo = target.song_tempo
    preset_health = target.preset_health

    target.layer_z_order = list(fresh.layer_z_order)
    target.layers = dict(fresh.layers)
    target.solo_slot = fresh.solo_slot
    target.overlays = fresh.overlays
    target.overlay_preview = fresh.overlay_preview
    target.post_fx = fresh.post_fx
    target.post_fx_solo = fresh.post_fx_solo
    target.timeline = fresh.timeline
    target.mixer_audio_line = fresh.mixer_audio_line
    target.project.full_mix_audio_gain = fresh.project.full_mix_audio_gain
    target.project.stem_audio_gain = fresh.project.stem_audio_gain
    target.project.resolution.width = fresh.project.resolution.width
    target.project.resolution.height = fresh.project.resolution.height
    target.project.render.fps = fresh.project.render.fps
    target.project.render.quality = fresh.project.render.quality
    target.project.render.format = fresh.project.render.format
    target.project.render.hdr_peak_nits = fresh.project.render.hdr_peak_nits
    target.project.render.sdr_white_nits = fresh.project.render.sdr_white_nits

    mode = editor_mode if editor_mode is not None else preserve_editor_mode
    target.settings.editor_mode = mode
    target.help_visible = preserve_help
    target.preset_failure_notify_tracker = failure_tracker
    target.projectm_log_notify_tracker = log_tracker
    target.silent_stems = silent_stems
    target.song_tempo = song_tempo
    target.preset_health = preset_health

    if panel_open is not None:
        target.timeline.panel_open = panel_open


class EditorModeController:
    """Coordinates editor mode changes, dirty prompts, and YAML reload."""

    def __init__(
        self,
        session: TuningSession,
        cfg: CleaveConfig,
        config_save: ConfigSaveController,
        modal_host: ModalHost,
        *,
        project_dir: Path | None = None,
        layer_bindings: LiveLayerBindings | None = None,
        layer_manager: LayerManager | None = None,
        catalog: PresetCatalog = UNFILTERED_CATALOG,
        on_mode_changed: Callable[[], None] | None = None,
        on_notification: Callable[[str], None] | None = None,
    ) -> None:
        self.session = session
        self.cfg = cfg
        self._config_save = config_save
        self._modal = modal_host
        self._project_dir = project_dir
        self._layer_bindings = layer_bindings
        self._layer_manager = layer_manager
        self._catalog = catalog
        self._on_mode_changed = on_mode_changed
        self._on_notification = on_notification
        self._enter_curation_after_save = False
        self._after_enter_curation: Callable[[], None] | None = None
        self._config_save.add_on_commit_save(self._on_config_committed)

    def toggle_editor_mode(self) -> None:
        """Switch to the other editor mode (entering curation may ask to save)."""
        if is_preset_curation_mode(self.session.settings.editor_mode):
            self.request_exit_to_visualizer()
        else:
            self.request_enter_curation()

    def request_enter_curation(self, then: Callable[[], None] | None = None) -> None:
        """Enter preset curation, through the unsaved-changes prompt.

        *then* runs once curation mode is on (at once when it already is), and
        not at all when the user cancels.
        """
        self._after_enter_curation = then
        if is_preset_curation_mode(self.session.settings.editor_mode):
            self._run_after_enter_curation()
            return
        if self._config_save.compute_config_dirty():
            self._modal.prompt_buttons(
                _ENTER_CURATION_DIRTY_MESSAGE,
                [
                    ModalOption(
                        "Save", self._enter_curation_via_save, ButtonRole.PRIMARY
                    ),
                    ModalOption("Don't save", self._enter_curation_via_discard),
                    ModalOption("Cancel", self._cancel_enter_curation),
                ],
                on_dismiss=self._cancel_enter_curation,
            )
            return
        self._enter_curation_mode()

    def request_exit_to_visualizer(self) -> None:
        if not is_preset_curation_mode(self.session.settings.editor_mode):
            return
        self._reload_active_config(editor_mode="visualizer")
        self._config_save.clear_config_dirty()
        self._notify_mode_changed()

    def _enter_curation_via_save(self) -> None:
        self._enter_curation_after_save = True
        self._config_save.save()

    def _enter_curation_via_discard(self) -> None:
        self._reload_active_config(editor_mode="preset_curation", panel_open=False)
        self._config_save.clear_config_dirty()
        self._prepare_curation_runtime()
        self._notify_mode_changed()
        self._run_after_enter_curation()

    def _cancel_enter_curation(self) -> None:
        self._enter_curation_after_save = False
        self._after_enter_curation = None

    def _run_after_enter_curation(self) -> None:
        then = self._after_enter_curation
        self._after_enter_curation = None
        if then is not None:
            then()

    def _on_config_committed(self) -> None:
        if not self._enter_curation_after_save:
            return
        self._enter_curation_after_save = False
        if is_preset_curation_mode(self.session.settings.editor_mode):
            return
        self._enter_curation_mode()

    def _enter_curation_mode(self) -> None:
        self.session.settings.editor_mode = "preset_curation"
        self._prepare_curation_runtime()
        self._notify_mode_changed()
        self._run_after_enter_curation()

    def _prepare_curation_runtime(self) -> None:
        """Session-only curation defaults: full-mix focus layer, no solo/auto-switch."""
        self.session.solo_slot = None
        self.session.timeline.panel_open = False
        focus = curation_focus_slot(self.session)
        gain_changed = False
        if focus is not None:
            gain_changed = set_layer_stem(
                self.session.project, self.session.layers[focus], "full_mix"
            )
        bindings = self._layer_bindings
        if bindings is None:
            return
        for slot in self.session.layer_z_order:
            bindings.on_preset_switching_change(slot)
        if focus is not None:
            layer = self.session.layers[focus]
            bindings.on_stem_change(focus, layer.stem)
            if gain_changed:
                bindings.on_audio_gain_change(focus, layer.audio_gain)
        bindings.on_solo_change()

    def _reload_active_config(
        self,
        *,
        editor_mode: EditorMode | None = None,
        panel_open: bool | None = None,
    ) -> None:
        active_path = self._config_save.active_config_path
        if active_path is None:
            return
        fresh_cfg = load_config(active_path, self._project_dir)
        _replace_cfg(self.cfg, fresh_cfg)
        playlists = scan_all_layers(self.cfg, catalog=self._catalog)
        fresh_session = session_from_cfg(self.cfg, playlists)
        _merge_session_state(
            self.session,
            fresh_session,
            editor_mode=editor_mode,
            panel_open=panel_open,
        )
        if self._project_dir is not None:
            self.session.song_markers.markers = list(
                load_manifest(self._project_dir).song_markers
            )
        if self._layer_manager is not None:
            self._layer_manager.playlists.clear()
            self._layer_manager.playlists.update(playlists)
        self._sync_live_layers(playlists)
        self.session.preset_health.check_on_disk(self.session)
        missing_anchor = missing_preset_anchor_notification(
            {
                slot: layer.playlist.current
                for slot, layer in self.session.layers.items()
            },
            self.session.layer_z_order,
        )
        if missing_anchor is not None and self._on_notification is not None:
            self._on_notification(missing_anchor)

    def _sync_live_layers(self, playlists: dict[str, PresetPlaylist]) -> None:
        bindings = self._layer_bindings
        if bindings is None:
            return
        for slot in self.session.layer_z_order:
            layer = self.session.layers[slot]
            playlist = playlists.get(slot, layer.playlist)
            layer.playlist = playlist
            bindings.on_preset_reload(slot, playlist)
            bindings.on_stem_change(slot, layer.stem)
            bindings.on_opacity_change(slot, layer.opacity_pct)
            bindings.on_layer_enabled_change(slot, layer.enabled)
            bindings.on_audio_gain_change(slot, layer.audio_gain)
        bindings.on_solo_change()
        bindings.on_timeline_enabled_change()
        if self._layer_manager is not None:
            self._layer_manager.apply_preview_resolutions()

    def _notify_mode_changed(self) -> None:
        if self._on_mode_changed is not None:
            self._on_mode_changed()
