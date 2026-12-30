"""Build live layer and post-FX bindings from an explicit context."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from cleave.config import CleaveConfig
from cleave.config_snapshot import write_session_snapshot
from cleave.effects.runtime import EffectRuntime
from cleave.stems import StemSource
from cleave.gl_compositor import GlCompositor
from cleave.gl_post_process import GlPostProcess
from cleave.milk_textures import sync_project_textures
from cleave.preset_playlist import PresetPlaylist
from cleave.signals import Signals
from cleave.viz.editor_mode_controls import preset_switching_active
from cleave.viz.layer import StemLayer
from cleave.viz.layer_pipeline import LayerFramePipeline, apply_effect_modifiers
from cleave.viz.layer_visibility import apply_layer_visibility, effective_layer_enabled
from cleave.viz.live_layer_bindings import LiveLayerBindings
from cleave.viz.mix_player import MixPlayer
from cleave.viz.playback import PlaybackState, current_sec, seek
from cleave.viz.preset_switching import (
    BROWSING_PAUSED_NOTIFICATION,
    SWITCHING_RESUMED_NOTIFICATION,
    EMPTY_PRESET_LIST_NOTIFICATION,
    apply_preset_switching,
    layer_notification,
    load_manual_preset_clean,
    load_preset_clean,
    advance_preset_switching,
    switching_list_index,
)
from cleave.viz.stack_bindings import StackBindings
from cleave.viz.session import TuningSession
from cleave.viz.user_presets import USER_PRESETS_DIRNAME


@dataclass
class LiveLayerBindingContext:
    session: TuningSession
    cfg: CleaveConfig
    project_dir: Path
    layers_by_slot: dict[str, StemLayer]
    layers: list[StemLayer]
    playback: PlaybackState
    duration_sec: float
    signals: Signals | None
    effect_runtime: EffectRuntime
    mix_player: MixPlayer | None = None
    compositor: GlCompositor | None = None
    post_process: GlPostProcess | None = None
    notification_sink: Callable[[str], None] | None = None


def solo_audio_source(session: TuningSession) -> str | None:
    if session.solo_slot is None:
        return None
    return session.layers[session.solo_slot].stem


def sync_mix_player_solo(session: TuningSession, mix_player: MixPlayer) -> None:
    mix_player.set_solo_source(solo_audio_source(session))


class LiveLayerBindingsFactory:
    """Handlers for LiveLayerBindings, StackBindings, and config save."""

    def __init__(self, ctx: LiveLayerBindingContext) -> None:
        self.ctx = ctx

    def layer_bindings(self) -> LiveLayerBindings:
        return LiveLayerBindings(
            on_preset_change=self.on_preset_change,
            on_preset_reload=self.on_preset_reload,
            on_preset_switching_change=self.on_preset_switching_change,
            on_switching_resume=self.on_switching_resume,
            lock_preset_for_modal=self.lock_preset_for_modal,
            unlock_preset_after_modal=self.unlock_preset_after_modal,
            on_stem_change=self.on_stem_change,
            on_opacity_change=self.on_opacity_change,
            on_layer_enabled_change=self.on_layer_enabled_change,
            on_rows_change=self.on_rows_change,
            on_solo_change=self.on_solo_change,
            on_audition_change=self.on_audition_change,
            on_borrow_preset=self.on_borrow_preset,
            on_borrow_end=self.on_borrow_end,
            on_audio_gain_change=self.on_audio_gain_change,
            on_seek=self.on_seek,
        )

    def stack_bindings(self) -> StackBindings:
        return StackBindings(
            on_highlight_rolloff_per_layer_change=(
                self.on_highlight_rolloff_per_layer_change
            ),
            on_chroma_boost_per_layer_change=self.on_chroma_boost_per_layer_change,
            is_paused=self.is_paused,
        )

    def is_paused(self) -> bool:
        return self.ctx.playback.paused

    def on_preset_change(self, slot: str, playlist: PresetPlaylist) -> None:
        ctx = self.ctx
        layer = ctx.layers_by_slot[slot]
        layer.playlist = playlist
        if slot == ctx.session.borrowed_slot:
            # The preset browser's preset is playing; the layer goes back to
            # this one when the browser gives it up.
            return
        runtime = ctx.session.layers[slot]
        # With no list to switch through, browsing picks the layer's own preset
        # rather than previewing over the list.
        mode = self._effective_preset_switching(slot) if runtime.plays_list else "off"
        if playlist.current is None:
            layer.auto_preset_path = None
        if mode != "on" and playlist.current is None:
            layer.switching_paused = False
            return
        entered_pause = mode == "on" and not layer.switching_paused
        if entered_pause:
            layer.resume_list_index = switching_list_index(layer)
        load_manual_preset_clean(
            layer, preset_start_clean=runtime.preset_start_clean
        )
        if mode == "on":
            layer.switching_paused = True
            layer.pm.lock_preset(True)
            layer.pm.set_hard_cut_enabled(False)
            if entered_pause:
                self._notify_layer(slot, BROWSING_PAUSED_NOTIFICATION)
            return
        layer.pm.lock_preset(True)
        layer.switching_paused = False

    def on_preset_reload(self, slot: str, playlist: PresetPlaylist) -> None:
        """Start the layer afresh from a reloaded config: no preview, list
        switching from its start, or the layer's preset when switching is off."""
        layer = self.ctx.layers_by_slot[slot]
        layer.playlist = playlist
        layer.switching_paused = False
        layer.paused_by_borrow = False
        layer.resume_list_index = None
        _clear_switching_schedule(layer)
        if self._effective_preset_switching(slot) != "on":
            load_manual_preset_clean(
                layer,
                preset_start_clean=self.ctx.session.layers[slot].preset_start_clean,
            )
        self._apply_preset_switching(slot)

    def on_preset_switching_change(self, slot: str) -> None:
        if slot == self.ctx.session.borrowed_slot:
            self._pause_for_borrow(slot)
        self._apply_preset_switching(slot)

    def on_switching_resume(self, slot: str) -> None:
        layer = self.ctx.layers_by_slot[slot]
        runtime = self.ctx.session.layers[slot]
        previewing = layer.switching_paused
        if previewing and runtime.resume_browse is not None:
            # Browsing during the preview moved the folder; return to where
            # it was while switching ran.
            runtime.restore_browse(runtime.resume_browse)
            layer.playlist = runtime.playlist
        self._apply_preset_switching(slot, resume=True)
        if previewing:
            self._notify_layer(slot, SWITCHING_RESUMED_NOTIFICATION)

    def lock_preset_for_modal(self, slot: str) -> None:
        self.ctx.layers_by_slot[slot].pm.lock_preset(True)

    def unlock_preset_after_modal(self, slot: str) -> None:
        layer = self.ctx.layers_by_slot[slot]
        if layer.switching_paused:
            layer.pm.lock_preset(True)
            return
        mode = self._effective_preset_switching(slot)
        runtime = self.ctx.session.layers[slot]
        projectm_trigger = (
            mode == "on" and runtime.preset_switching_trigger == "projectm"
        )
        if projectm_trigger:
            layer.pm.lock_preset(False)
        else:
            layer.pm.lock_preset(True)

    def on_stem_change(self, slot: str, stem: StemSource) -> None:
        ctx = self.ctx
        LayerFramePipeline.flush_pcm(ctx.layers)
        if ctx.mix_player is not None:
            sync_mix_player_solo(ctx.session, ctx.mix_player)
        self._apply_effect_modifiers()

    def on_opacity_change(self, slot: str, pct: int) -> None:
        self._apply_effect_modifiers()

    def on_layer_enabled_change(self, slot: str, enabled: bool) -> None:
        ctx = self.ctx
        t_sec = self._song_time()
        apply_layer_visibility(ctx.session, ctx.layers_by_slot, t_sec)
        LayerFramePipeline.flush_pcm(ctx.layers)
        if effective_layer_enabled(ctx.session, slot, t_sec):
            self._apply_effect_modifiers()

    def on_rows_change(self) -> None:
        ctx = self.ctx
        t_sec = self._song_time()
        apply_layer_visibility(ctx.session, ctx.layers_by_slot, t_sec)
        LayerFramePipeline.flush_pcm(ctx.layers)
        self._apply_effect_modifiers()

    def on_solo_change(self) -> None:
        ctx = self.ctx
        t_sec = self._song_time()
        apply_layer_visibility(ctx.session, ctx.layers_by_slot, t_sec)
        if ctx.mix_player is not None:
            sync_mix_player_solo(ctx.session, ctx.mix_player)
        LayerFramePipeline.flush_pcm(ctx.layers)
        self._apply_effect_modifiers()

    def on_audition_change(self) -> None:
        """Redraw for the audition. The full mix keeps playing."""
        ctx = self.ctx
        apply_layer_visibility(ctx.session, ctx.layers_by_slot, self._song_time())
        LayerFramePipeline.flush_pcm(ctx.layers)
        self._apply_effect_modifiers()

    def _pause_for_borrow(self, slot: str) -> None:
        """Hold a borrowed layer's switching, unless a preview already does."""
        layer = self.ctx.layers_by_slot[slot]
        runtime = self.ctx.session.layers[slot]
        if (
            layer.switching_paused
            or not runtime.plays_list
            or self._effective_preset_switching(slot) != "on"
        ):
            return
        layer.resume_list_index = switching_list_index(layer)
        layer.switching_paused = True
        layer.paused_by_borrow = True

    def on_borrow_preset(self, slot: str, path: Path) -> None:
        """Play *path* on a borrowed layer. The layer's playlist and session
        state stay as they are, so there is nothing to save or undo."""
        session = self.ctx.session
        layer = self.ctx.layers_by_slot[slot]
        self._pause_for_borrow(slot)
        layer.pm.lock_preset(True)
        layer.pm.set_hard_cut_enabled(False)
        layer.pm.set_audio_gain(session.project.default_audio_gain("full_mix"))
        load_preset_clean(
            layer,
            path,
            preset_start_clean=session.layers[slot].preset_start_clean,
        )

    def on_borrow_end(self, slot: str, reload: bool) -> None:
        """Give a borrowed layer back its gain, its switching, and its preset.

        Without *reload* the preset on screen stays, for a caller about to
        load another.
        """
        layer = self.ctx.layers_by_slot.get(slot)
        runtime = self.ctx.session.layers.get(slot)
        if layer is None or runtime is None:
            return
        layer.pm.set_audio_gain(runtime.audio_gain)
        layer.pm.flush_pcm()
        held = layer.paused_by_borrow and layer.switching_paused
        layer.paused_by_borrow = False
        if not reload:
            if held:
                layer.switching_paused = False
                layer.resume_list_index = None
            return
        if held:
            self._apply_preset_switching(slot, resume=True)
            return
        load_manual_preset_clean(
            layer, preset_start_clean=runtime.preset_start_clean
        )

    def on_audio_gain_change(self, slot: str, gain: float) -> None:
        if slot == self.ctx.session.borrowed_slot:
            return
        self.ctx.layers_by_slot[slot].pm.set_audio_gain(gain)

    def on_seek(self, delta_sec: float) -> None:
        ctx = self.ctx
        seek(ctx.playback, delta_sec, ctx.duration_sec)
        LayerFramePipeline.flush_pcm(ctx.layers)
        advance_preset_switching(
            ctx.session,
            ctx.layers_by_slot,
            self._song_time(),
        )

    def on_highlight_rolloff_per_layer_change(self, per_layer: bool) -> None:
        ctx = self.ctx
        if ctx.compositor is None or ctx.post_process is None:
            return
        hr = ctx.session.layout.highlight_rolloff
        for layer in ctx.layers:
            if not layer.fbo.enabled or not layer.guarded:
                continue
            fbo = layer.fbo
            if per_layer:
                ctx.compositor.copy_layer_to_rolloff_source(
                    ctx.post_process,
                    layer.slot,
                    fbo.texture_id,
                    fbo.width,
                    fbo.height,
                )
                LayerFramePipeline.apply_layer_highlight_rolloff(
                    layer, ctx.post_process, ctx.compositor, hr
                )
            else:
                ctx.compositor.restore_layer_from_rolloff_source(
                    ctx.post_process,
                    layer.slot,
                    fbo.texture_id,
                    fbo.width,
                    fbo.height,
                )

    def on_chroma_boost_per_layer_change(self, per_layer: bool) -> None:
        ctx = self.ctx
        if ctx.compositor is None or ctx.post_process is None:
            return
        cb = ctx.session.layout.chroma_boost
        for layer in ctx.layers:
            if not layer.fbo.enabled or not layer.guarded:
                continue
            fbo = layer.fbo
            if per_layer:
                ctx.compositor.copy_layer_to_chroma_source(
                    ctx.post_process,
                    layer.slot,
                    fbo.texture_id,
                    fbo.width,
                    fbo.height,
                )
                LayerFramePipeline.apply_layer_chroma_boost(
                    layer, ctx.post_process, ctx.compositor, cb
                )
            else:
                ctx.compositor.restore_layer_from_chroma_source(
                    ctx.post_process,
                    layer.slot,
                    fbo.texture_id,
                    fbo.width,
                    fbo.height,
                )

    def on_save_config(self, path: Path) -> str:
        ctx = self.ctx
        write_session_snapshot(path, cfg=ctx.cfg, session=ctx.session)
        self._sync_project_textures()
        return path.name

    def _effective_preset_switching(self, slot: str) -> str:
        if not preset_switching_active(self.ctx.session.settings.editor_mode):
            return "off"
        return self.ctx.session.layers[slot].preset_switching

    def _notify_empty_preset_list(self, slot: str) -> None:
        if not preset_switching_active(self.ctx.session.settings.editor_mode):
            return
        notify = self.ctx.notification_sink
        if notify is not None:
            notify(
                layer_notification(
                    self.ctx.session.layer_z_order,
                    slot,
                    EMPTY_PRESET_LIST_NOTIFICATION,
                )
            )

    def _notify_layer(self, slot: str, message: str) -> None:
        notify = self.ctx.notification_sink
        if notify is None:
            return
        notify(layer_notification(self.ctx.session.layer_z_order, slot, message))

    def _apply_preset_switching(self, slot: str, *, resume: bool = False) -> None:
        ctx = self.ctx
        layer = ctx.layers_by_slot[slot]
        runtime = ctx.session.layers[slot]
        apply_preset_switching(
            layer,
            mode=self._effective_preset_switching(slot),
            trigger=runtime.preset_switching_trigger,
            preset_list=runtime.preset_list,
            preset_duration=runtime.preset_duration,
            soft_cut_duration=runtime.soft_cut_duration,
            easter_egg=runtime.easter_egg,
            preset_start_clean=runtime.preset_start_clean,
            hard_cut_enabled=runtime.hard_cut_enabled,
            hard_cut_duration=runtime.hard_cut_duration,
            hard_cut_sensitivity=runtime.hard_cut_sensitivity,
            on_empty=lambda: self._notify_empty_preset_list(slot),
            session=ctx.session,
            resume=resume,
        )
        # Browsing while switching runs starts a preview, so the browse
        # position only changes during one: remember it for the resume.
        running = layer.preset_rotation is not None or layer.projectm_playlist is not None
        if running and not layer.switching_paused:
            runtime.resume_browse = runtime.browse_snapshot()
        elif not layer.switching_paused:
            runtime.resume_browse = None

    def _apply_effect_modifiers(self) -> None:
        ctx = self.ctx
        apply_effect_modifiers(
            ctx.session,
            ctx.layers_by_slot,
            ctx.effect_runtime,
            ctx.signals,
            self._song_time(),
            update=False,
        )

    def _song_time(self) -> float:
        return current_sec(self.ctx.playback, self.ctx.duration_sec)

    def _sync_project_textures(self) -> None:
        ctx = self.ctx
        presets_dir = ctx.project_dir / USER_PRESETS_DIRNAME
        milk_paths = (
            sorted(presets_dir.glob("*.milk")) if presets_dir.is_dir() else []
        )
        sync_project_textures(ctx.project_dir, milk_paths, ctx.cfg.paths.texture_paths)


def _clear_switching_schedule(layer: StemLayer) -> None:
    """Drop the running list schedule, so switching next starts from entry 1."""
    if layer.projectm_playlist is not None:
        layer.projectm_playlist.destroy()
        layer.projectm_playlist = None
    layer.preset_rotation = None
    layer.list_switch_index = 0
