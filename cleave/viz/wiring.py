"""Wire tuning controls to live layer state."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from cleave.config import CleaveConfig
from cleave.config_schema.layers import (
    MAX_LAYER_COUNT,
    MIN_LAYER_COUNT,
    next_layer_slot,
)
from cleave.effects.runtime import EffectRuntime
from cleave.gl_compositor import GlCompositor
from cleave.gl_masked_compositor import GlMaskedCompositor
from cleave.gl_post_process import GlPostProcess
from cleave.preset_library import UNFILTERED_CATALOG, PresetCatalog, PresetLibrary
from cleave.preset_playlist import PresetPlaylist, scan_single_layer
from cleave.signals import Signals
from cleave.viz.controls import TuningControls
from cleave.viz.project_switch import ProjectSwitchController
from cleave.viz.layer_preview_resolution import preview_layer_size
from cleave.viz.live_layer_binding_factory import (
    LiveLayerBindingContext,
    LiveLayerBindingsFactory,
    sync_mix_player_solo,
)
from cleave.viz.modal import ModalHost
from cleave.viz.overlay_profiler import OverlayProfiler
from cleave.viz.session import (
    TuningSession,
    add_layer_to_session,
    new_layer_runtime,
    remove_layer_from_session,
)
from cleave.viz.timeline_controls import TimelineControls
from cleave.viz.layer import StemLayer
from cleave.viz.layer_pipeline import LayerFramePipeline, apply_effect_modifiers
from cleave.viz.layer_visibility import apply_layer_visibility
from cleave.viz.visualiser_resolution import CanvasSizes
from cleave.viz.mix_player import MixPlayer
from cleave.viz.preset_switching import advance_preset_switching
from cleave.stem_pcm import StemPcmBank
from cleave.stems import StemSource
from cleave.viz.playback import PlaybackState, current_sec, seek


def _discard_timeline_slot(session: TuningSession, slot: str) -> None:
    timeline = session.timeline
    timeline.armed_slots.discard(slot)
    timeline.record_baseline.pop(slot, None)
    timeline.record_slot_start_sec.pop(slot, None)
    timeline.arm_flash_start_ms.pop(slot, None)
    timeline.clip_selection = timeline.clip_selection.without_slot(slot)
    timeline.record_buffer.pop(slot, None)


class LayerManager:
    def __init__(
        self,
        cfg: CleaveConfig,
        session: TuningSession,
        compositor: GlCompositor,
        layers: list[StemLayer],
        layers_by_slot: dict[str, StemLayer],
        playlists: dict[str, PresetPlaylist],
        preset_root: Path,
        project_dir: Path,
        projectm_fps: int,
        texture_paths: list[Path],
        post_process: GlPostProcess | None = None,
        catalog: PresetCatalog = UNFILTERED_CATALOG,
    ) -> None:
        self.cfg = cfg
        self.catalog = catalog
        self.post_process = post_process
        self.session = session
        self.compositor = compositor
        self.layers = layers
        self.layers_by_slot = layers_by_slot
        self.playlists = playlists
        self.preset_root = preset_root
        self.project_dir = project_dir
        self.projectm_fps = projectm_fps
        self.texture_paths = texture_paths

    def can_add(self) -> bool:
        return len(self.session.layer_z_order) < MAX_LAYER_COUNT

    def can_remove(self) -> bool:
        return len(self.session.layer_z_order) > MIN_LAYER_COUNT

    def add_layer(self, stem: StemSource, name: str) -> str:
        """Add a visualizer driven by *stem*, behind the others. An empty
        *name* lets it go by its stem."""
        slot = next_layer_slot(self.session.layer_z_order)
        playlist = scan_single_layer(
            slot, self.preset_root, self.project_dir, catalog=self.catalog
        )
        runtime = new_layer_runtime(
            slot,
            playlist,
            self.preset_root,
            self.session.project.default_audio_gain(stem),
            stem,
            name,
        )
        z_index = len(self.session.layer_z_order)
        width, height = preview_layer_size(
            self.cfg.editor.preview_quality,
            z_index,
            (self.compositor.content_width, self.compositor.content_height),
        )
        stem_layer = LayerFramePipeline.build_single(
            slot,
            runtime,
            self.compositor,
            playlist,
            self.projectm_fps,
            self.texture_paths,
            width=width,
            height=height,
            preset_root=self.preset_root,
        )
        self.layers.append(stem_layer)
        self.layers_by_slot[slot] = stem_layer
        self.playlists[slot] = playlist
        add_layer_to_session(self.session, slot, runtime)
        self.apply_preview_resolutions()
        return slot

    def pending_canvas_sizes(self) -> CanvasSizes:
        """Layers whose canvas is not the size it should be, with that size."""
        return LayerFramePipeline.pending_canvas_sizes(
            self.cfg, self.session, self.layers_by_slot, self.compositor
        )

    def apply_preview_resolutions(self) -> None:
        resized = LayerFramePipeline.apply_preview_resolutions(
            self.cfg,
            self.session,
            self.layers_by_slot,
            self.compositor,
        )
        if resized and self.post_process is not None:
            self.post_process.release_sized_buffers()

    def apply_visualiser_resolution(self, size: tuple[int, int]) -> None:
        """Reallocate the content and layer framebuffers for live content *size*."""
        self.compositor.set_content_size(*size)
        self.apply_preview_resolutions()
        if self.post_process is not None:
            self.post_process.release_sized_buffers()

    def remove_layer(self, slot: str) -> None:
        _discard_timeline_slot(self.session, slot)
        LayerFramePipeline.destroy_single(
            slot, self.layers, self.layers_by_slot, self.compositor
        )
        del self.playlists[slot]
        remove_layer_from_session(self.session, slot)


def make_tuning_controls(
    *,
    session: TuningSession,
    cfg: CleaveConfig,
    preset_root: Path,
    project_dir: Path,
    layers_by_slot: dict[str, StemLayer],
    layers: list[StemLayer],
    playback: PlaybackState,
    duration_sec: float,
    signals: Signals | None,
    effect_runtime: EffectRuntime,
    pcm_bank: StemPcmBank | None = None,
    mix_player: MixPlayer | None = None,
    modal_host: ModalHost | None = None,
    layer_manager: LayerManager | None = None,
    compositor: GlCompositor | None = None,
    post_process: GlPostProcess | None = None,
    masked_compositor: GlMaskedCompositor | None = None,
    library: PresetLibrary | None = None,
    overlay_profiler: OverlayProfiler | None = None,
) -> TuningControls:
    ctx = LiveLayerBindingContext(
        session=session,
        cfg=cfg,
        project_dir=project_dir,
        layers_by_slot=layers_by_slot,
        layers=layers,
        playback=playback,
        duration_sec=duration_sec,
        signals=signals,
        effect_runtime=effect_runtime,
        mix_player=mix_player,
        compositor=compositor,
        post_process=post_process,
    )
    factory = LiveLayerBindingsFactory(ctx)

    beat_times: list[float] = []
    bar_times: list[float] = []
    if signals is not None:
        beat_times = list(signals.beat_times)
        bar_times = list(signals.downbeat_times)

    kwargs: dict = {
        "session": session,
        "cfg": cfg,
        "preset_root": preset_root,
        "project_dir": project_dir,
        "playback": playback,
        "duration_sec": duration_sec,
        "layer_bindings": factory.layer_bindings(),
        "stack_bindings": factory.stack_bindings(),
        "layer_manager": layer_manager,
        "compositor": compositor,
        "post_process": post_process,
        "masked_compositor": masked_compositor,
        "beat_times": beat_times,
        "bar_times": bar_times,
        "signals": signals,
        "on_save_config": factory.on_save_config,
        "launch_config_path": cfg.config_path,
        "library": library,
        "overlay_profiler": overlay_profiler,
    }
    if modal_host is not None:
        kwargs["modal_host"] = modal_host

    controls = TuningControls(**kwargs)
    controls.project_switch = ProjectSwitchController(
        controls.config_save,
        controls.modal_host,
    )
    ctx.notification_sink = controls.show_notification
    if pcm_bank is not None and mix_player is not None:
        mix_player.set_stem_pcm(
            {
                stem: (pcm_bank.pcm(stem), pcm_bank.channels(stem))
                for stem in pcm_bank.sources
            }
        )
        apply_layer_visibility(
            session,
            layers_by_slot,
            current_sec(playback, duration_sec),
        )
        sync_mix_player_solo(session, mix_player)
    return controls


def make_timeline_controls(
    *,
    session: TuningSession,
    playback,
    duration_sec: float,
    layers_by_slot: dict[str, StemLayer],
    layers: list[StemLayer],
    signals: Signals | None,
    effect_runtime: EffectRuntime,
    mix_player: MixPlayer | None = None,
    on_notification: Callable[[str], None] | None = None,
    tuning_controls: TuningControls | None = None,
) -> TimelineControls:
    def on_visibility_change() -> None:
        t_sec = current_sec(playback, duration_sec)
        apply_layer_visibility(session, layers_by_slot, t_sec)
        LayerFramePipeline.flush_pcm(layers)
        apply_effect_modifiers(
            session,
            layers_by_slot,
            effect_runtime,
            signals,
            current_sec(playback, duration_sec),
            update=False,
        )

    def on_exit_submenu() -> None:
        if tuning_controls is not None:
            tuning_controls.exit_timeline_submenu()

    def on_show_strip() -> None:
        if tuning_controls is not None:
            tuning_controls.show_timeline_strip(True)

    def on_before_take() -> None:
        if tuning_controls is not None:
            tuning_controls.confirm_move_mode()

    def on_focus_row(row: int) -> None:
        if tuning_controls is not None:
            tuning_controls.set_timeline_focus_row(row)

    def on_open_row(row: int) -> None:
        if tuning_controls is not None:
            tuning_controls.show_strip_layer(row)

    def on_visit_row(row: int) -> None:
        if tuning_controls is not None:
            tuning_controls.visit_strip_row(row)

    def on_pick_text_clip(key: str) -> None:
        if tuning_controls is not None:
            tuning_controls.show_text_clip_page(key)

    def on_select_song_marker(index: int) -> None:
        if tuning_controls is not None:
            tuning_controls.select_song_marker(index)

    def on_browse_clip_preset(slot: str, t_sec: float | None) -> None:
        if tuning_controls is not None:
            tuning_controls.browse_clip_preset(slot, t_sec)

    def on_browse_list_preset(slot: str, index: int) -> None:
        if tuning_controls is not None:
            tuning_controls.browse_list_preset(slot, index)

    def on_rename_visualizer(slot: str) -> None:
        if tuning_controls is not None:
            tuning_controls.layer_lifecycle.prompt_rename(slot)

    def on_convert_to_each_clip(slot: str) -> None:
        if tuning_controls is not None:
            tuning_controls.convert_to_each_clip(slot)

    def on_seek(delta_sec: float) -> None:
        seek(playback, delta_sec, duration_sec)
        LayerFramePipeline.flush_pcm(layers)
        advance_preset_switching(
            session,
            layers_by_slot,
            current_sec(playback, duration_sec),
        )

    timeline_controls = TimelineControls(
        session,
        playback,
        duration_sec,
        on_visibility_change=on_visibility_change,
        on_exit_submenu=on_exit_submenu,
        on_show_strip=on_show_strip,
        on_before_take=on_before_take,
        on_focus_row=on_focus_row,
        on_open_row=on_open_row,
        on_visit_row=on_visit_row,
        on_pick_text_clip=on_pick_text_clip,
        on_select_song_marker=on_select_song_marker,
        on_seek=on_seek,
        on_browse_clip_preset=on_browse_clip_preset,
        on_browse_list_preset=on_browse_list_preset,
        on_convert_to_each_clip=on_convert_to_each_clip,
        on_rename_visualizer=on_rename_visualizer,
        on_notification=on_notification,
        beat_times=list(signals.beat_times) if signals is not None else (),
        bar_times=list(signals.downbeat_times) if signals is not None else (),
        clip_editor=tuning_controls.clip_editor if tuning_controls is not None else None,
        text_clip_editor=(
            tuning_controls.text_clip_editor if tuning_controls is not None else None
        ),
        text_layers=(
            tuning_controls.text_layers
            if tuning_controls is not None
            else None
        ),
        layer_rows=(
            tuning_controls.layer_rows if tuning_controls is not None else None
        ),
        clip_clipboard=(
            tuning_controls.clip_clipboard if tuning_controls is not None else None
        ),
        layer_mutations=(
            tuning_controls.layer_mutations if tuning_controls is not None else None
        ),
        row_fill=tuning_controls.row_fill if tuning_controls is not None else None,
    )
    if tuning_controls is not None:
        tuning_controls.on_before_seek = timeline_controls.take_seek
        tuning_controls.on_stop_take = timeline_controls.stop_recording
    return timeline_controls
