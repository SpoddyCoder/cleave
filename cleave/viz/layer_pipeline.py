"""Per-frame GL pipeline for stem layers."""

from __future__ import annotations

import functools
from dataclasses import dataclass, replace
from pathlib import Path

from collections.abc import Callable, Sequence

from cleave.config import CleaveConfig, project_resolution
from cleave.milk_textures import project_texture_search_paths
from cleave.effects.runtime import EffectRuntime
from cleave.gl_compositor import GlCompositor, LayerFbo
from cleave.gl_masked_compositor import GlMaskedCompositor
from cleave.gl_post_process import BLOOM_BLUR_RADIUS, GlPostProcess
from cleave.gl_state import reset_gl_for_projectm
from cleave.layer_colour import NEUTRAL_LAYER_COLOUR
from cleave.layer_composite import LayerCompositeRequest
from cleave.layer_order import SPLIT_SCREEN
from cleave.split_mask import SplitMaskParams
from cleave.split_transition import MaskTransition
from cleave.song_length import song_length_seconds
from cleave.preset_playlist import PresetPlaylist
from cleave.projectm import ProjectM, pcm_max_samples_per_channel
from cleave.projectm_health import (
    drain_projectm_log_notifications,
    drain_stem_layers_preset_failures,
)
from cleave.signals import Signals
from cleave.stem_pcm import (
    LIVE_PROJECTM_FPS,
    StemPcmBank,
)
from cleave.viz.layer import StemLayer
from cleave.viz.layer_placement import apply_layer_placements
from cleave.viz.layer_stack import FrameText, draw_layers
from cleave.viz.layer_preview_resolution import canvas_sizes_for_session
from cleave.viz.post_fx import (
    chroma_boost_active,
    chroma_boost_variant_index,
    highlight_rolloff_active,
    highlight_rolloff_curve_index,
)
from cleave.viz.preset_switching import apply_preset_switching
from cleave.viz.session import (
    ChromaBoostRuntime,
    HighlightRolloffRuntime,
    LayerRuntime,
    TuningSession,
    render_sections_active,
)
from OpenGL.GL import GL_COLOR_BUFFER_BIT, GL_DEPTH_BUFFER_BIT, glClear, glClearColor, glViewport


def _apply_plain_layer_modifiers(layers_by_slot: dict[str, StemLayer]) -> None:
    """Identity compositing for judging presets: full opacity, no effects or colour,
    screen."""
    for layer in layers_by_slot.values():
        if not layer.fbo.enabled:
            continue
        fbo = layer.fbo
        fbo.opacity = 1.0
        fbo.flash_alpha = 0.0
        fbo.bloom_strength = 0.0
        fbo.hue_rgb = (1.0, 1.0, 1.0)
        fbo.hue_mix = 0.0
        fbo.grit_strength = 0.0
        fbo.aberration_px = 0.0
        fbo.colour = NEUTRAL_LAYER_COLOUR
        fbo.blend_mode = "screen"


def apply_effect_modifiers(
    session: TuningSession,
    layers_by_slot: dict[str, StemLayer],
    effect_runtime: EffectRuntime,
    signals: Signals | None,
    t_sec: float,
    *,
    update: bool = True,
) -> None:
    if not render_sections_active(session):
        _apply_plain_layer_modifiers(layers_by_slot)
        return
    if update:
        effect_runtime.update(session.layers, signals, t_sec)
    modifiers = effect_runtime.modifiers(
        session.layers,
        full_opacity_slots=[
            slot for slot in session.layers if session.layer_in_split(slot)
        ],
    )
    for slot, layer in layers_by_slot.items():
        if not layer.fbo.enabled:
            continue
        mod = modifiers[slot]
        layer.fbo.opacity = mod.opacity * layer.visibility_level * layer.limiter_gain
        layer.fbo.flash_alpha = mod.flash_alpha
        layer.fbo.bloom_strength = mod.bloom_strength
        layer.fbo.hue_rgb = mod.hue_rgb
        layer.fbo.hue_mix = mod.hue_mix
        layer.fbo.grit_strength = mod.grit_strength
        layer.fbo.aberration_px = mod.aberration_px
        layer.fbo.colour = session.layers[slot].colour


@dataclass(frozen=True)
class SplitFrame:
    """What the split screen draws on one frame.

    ``slots`` are its visualizers, front to back, then ``held`` more that have
    left it and show in their regions until the wipe closes them. ``active`` says
    which of them hold a region.
    """

    slots: tuple[str, ...]
    held: int
    active: tuple[bool, ...]
    transition: MaskTransition | None


def split_frame(
    session: TuningSession,
    layers_by_slot: dict[str, StemLayer],
    masked_compositor: GlMaskedCompositor | None,
    song_time_sec: float,
    *,
    paused: bool,
) -> SplitFrame | None:
    """The split screen at *song_time_sec*, or None when it is not drawn."""
    if masked_compositor is None or not session.draws_split:
        return None
    group = session.split_group or ()
    tracker = masked_compositor.transitions
    wiping = masked_compositor.wiping(song_time_sec)
    held = tuple(
        slot
        for slot, held_region in tracker.last_slots
        if slot not in group and slot in layers_by_slot and (held_region or wiping)
    )

    def frame(held: tuple[str, ...]) -> SplitFrame:
        slots = (*group, *held)
        active = tuple(
            slot in group
            and bool(layers_by_slot[slot].fbo.enabled)
            and layers_by_slot[slot].fbo.opacity > 0.0
            for slot in slots
        )
        layout = session.layout
        transition = tracker.peek(
            active,
            song_time_sec=song_time_sec,
            duration=song_length_seconds(
                layout.transition, layout.transition_unit, session.song_tempo
            ),
            mask_type=layout.pattern,
            paused=paused,
            slots=slots,
        )
        return SplitFrame(slots, len(held), active, transition)

    made = frame(held)
    cuts = made.transition is not None and made.transition.kind == "clear"
    # With no wipe to close it, a visualizer that has left is simply gone.
    return frame(()) if held and cuts else made


def _split_draw_fbo(session: TuningSession, layer: StemLayer) -> LayerFbo:
    """*layer*'s framebuffer as the split draws it.

    A layer that has just left the split shows in its region until the wipe
    closes it. Its own blend mode is for where it draws now, so the region draws
    as the others do.
    """
    if session.layer_in_split(layer.slot):
        return layer.fbo
    return replace(layer.fbo, blend_mode="screen")


def _split_hides_the_rest(
    session: TuningSession,
    split: SplitFrame,
    below: Sequence[str],
    masked_compositor: GlMaskedCompositor,
    song_time_sec: float,
) -> bool:
    """Whether nothing shows behind the split screen among *below*, the layers
    below the Post-FX line: it is solid at full opacity, and either there is none
    behind it or its regions fill the frame. A wipe may leave part of it empty."""
    if not session.layout.split_solid or SPLIT_SCREEN not in below:
        return False
    if below[-1] == SPLIT_SCREEN:
        return True
    change = split.transition
    wiping = (
        masked_compositor.wiping(song_time_sec)
        if change is None
        else change.kind != "clear"
    )
    return any(split.active) and not wiping


def _draw_split(
    compositor: GlCompositor,
    masked_compositor: GlMaskedCompositor,
    post_process: GlPostProcess,
    session: TuningSession,
    layers_by_slot: dict[str, StemLayer],
    split: SplitFrame,
    song_time_sec: float,
    *,
    target_fbo_id: int,
    held_as_alpha: bool,
) -> None:
    """Draw the regions of *split* into the target, which it clears first."""
    layout = session.layout
    masked_compositor.set_content_size(
        compositor.content_width, compositor.content_height
    )
    masked_compositor.composite(
        LayerCompositeRequest(
            target_fbo_id=target_fbo_id,
            layers=[
                _split_draw_fbo(session, layers_by_slot[slot]) for slot in split.slots
            ],
            color_format=compositor.color_format,
            mask=SplitMaskParams(
                mask_type=layout.pattern,
                feather_pct=layout.feather_pct,
                density=layout.density,
                invert=layout.invert,
                seed=layout.seed,
            ),
            active_slots=split.active,
            held=split.held,
            song_time_sec=song_time_sec,
            transition=split.transition,
            shader_blend=post_process,
            held_as_alpha=held_as_alpha,
        )
    )
    masked_compositor.transitions.commit(
        split.active, song_time_sec, slots=split.slots, held=split.held
    )


def _split_live_slots(
    session: TuningSession,
    layers_by_slot: dict[str, StemLayer],
    masked_compositor: GlMaskedCompositor | None,
    song_time_sec: float,
    *,
    paused: bool,
) -> dict[str, bool] | None:
    split = split_frame(
        session, layers_by_slot, masked_compositor, song_time_sec, paused=paused
    )
    if split is None or masked_compositor is None:
        return None
    flags = masked_compositor.live_slots(split.active, song_time_sec, split.transition)
    return dict(zip(split.slots, flags, strict=True))


def _slot_should_render(
    layer: StemLayer, live_by_slot: dict[str, bool] | None
) -> bool:
    if layer.fbo.enabled:
        return True
    if live_by_slot is None:
        return False
    return bool(live_by_slot.get(layer.slot, False))


PAUSED_PRESET_WARMUP_FRAMES = 20
"""projectM frames drawn at once when a preset loads while paused.

Most Milkdrop presets build their look over a few frames of feedback, so a
single frame would hold a near-black still.
"""

PAUSED_PRESET_WARMUP_SEC = PAUSED_PRESET_WARMUP_FRAMES / LIVE_PROJECTM_FPS
"""projectM time the paused warm-up spans; the frame clock skips it first."""


def paused_preset_pending(layers: list[StemLayer]) -> bool:
    """True when a paused frame must redraw a layer: it loaded a preset the frame
    has not drawn, or its canvas changed shape."""
    return any(layer.pm.preset_changed or layer.reshaped for layer in layers)


def _feed_layer_pcm(
    layer: StemLayer,
    session: TuningSession,
    pcm_bank: StemPcmBank,
    t_sec: float,
) -> None:
    """Feed the untouched samples from *t_sec* that fill projectM's window.

    The window is the same length at any frame rate, so a moment in the song
    sounds the same to a preset live and in a render.
    """
    runtime = session.layers[layer.slot]
    # A borrowed layer stands for none, so it hears the whole song.
    borrowed = layer.slot == session.borrowed_slot
    stem = "full_mix" if borrowed else runtime.stem
    mix_blend_pct = 0 if borrowed else runtime.mix_blend_pct
    n_samples = pcm_max_samples_per_channel()
    pcm = pcm_bank.layer_feed(stem, mix_blend_pct, t_sec, n_samples)
    layer.pm.feed_pcm(pcm, channels=pcm_bank.channels(stem))


def _warm_up_paused_layer(
    layer: StemLayer,
    session: TuningSession,
    pcm_bank: StemPcmBank,
    t_sec: float,
    pm_time_sec: float,
) -> None:
    """Draw a newly loaded preset up to the held playhead, ending at `pm_time_sec`.

    The audio and projectM time both run up to the held frame, one projectM
    frame apart, so the still shows the preset as it would look there.
    """
    step = 1.0 / LIVE_PROJECTM_FPS
    for k in range(PAUSED_PRESET_WARMUP_FRAMES):
        back = (PAUSED_PRESET_WARMUP_FRAMES - 1 - k) * step
        _feed_layer_pcm(layer, session, pcm_bank, max(0.0, t_sec - back))
        layer.pm.set_frame_time(pm_time_sec - back)
        _render_layer_fbo(layer, layer.pm)
    layer.pm.flush_pcm()


def _render_layer_fbo(layer: StemLayer, pm: ProjectM) -> None:
    fbo = layer.fbo
    with fbo:
        glViewport(0, 0, fbo.width, fbo.height)
        glClearColor(0.0, 0.0, 0.0, 1.0)
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        if pm.load_failed:
            # libprojectM would keep drawing the preset before the broken one.
            return
        reset_gl_for_projectm()
        pm.render_to_fbo(fbo.fbo_id)


def output_px_scale(canvas_width: float, output_width: int) -> float:
    """Factor from output pixels to layer pixels (1 at full output size).

    *canvas_width* spans the whole frame (``LayerFbo.full_frame_width``), so
    effects keep their strength whatever the size of a placed layer's box.
    """
    if output_width <= 0:
        return 1.0
    return canvas_width / output_width


def _apply_layer_bloom(
    layer: StemLayer, post_process: GlPostProcess | None, output_width: int
) -> None:
    if post_process is None:
        return
    fbo = layer.fbo
    if fbo.bloom_strength <= 0.0:
        return
    post_process.apply_bloom(
        fbo.texture_id,
        fbo.width,
        fbo.height,
        fbo.bloom_strength,
        blur_radius=BLOOM_BLUR_RADIUS
        * output_px_scale(fbo.full_frame_width, output_width),
    )


def _apply_layer_grit(
    layer: StemLayer, post_process: GlPostProcess | None, output_width: int
) -> None:
    if post_process is None:
        return
    fbo = layer.fbo
    if fbo.grit_strength <= 0.0 and fbo.aberration_px <= 0.0:
        return
    post_process.apply_grit(
        fbo.texture_id,
        fbo.width,
        fbo.height,
        fbo.grit_strength,
        fbo.aberration_px * output_px_scale(fbo.full_frame_width, output_width),
    )


def _apply_layer_colour(
    layer: StemLayer,
    post_process: GlPostProcess,
    compositor: GlCompositor | None,
    *,
    drawn: bool,
) -> bool:
    """Recolour the layer's picture. True when that changed the texture.

    *drawn* says the texture holds a new frame. While paused it does not, so
    the picture kept from before the last colour is coloured again when the
    setting changes.
    """
    fbo = layer.fbo
    colour = fbo.colour
    if compositor is None:
        return False
    if drawn:
        fbo.drawn_colour = NEUTRAL_LAYER_COLOUR
    if colour == fbo.drawn_colour or (colour.neutral and fbo.drawn_colour.neutral):
        return False
    if fbo.drawn_colour.neutral:
        compositor.copy_layer_to_colour_source(post_process, fbo)
    post_process.apply_layer_colour(
        fbo.texture_id,
        fbo.width,
        fbo.height,
        colour,
        source_texture_id=compositor.colour_source_texture_id(layer.slot),
    )
    fbo.drawn_colour = colour
    return True


def _take_guards_off(
    layer: StemLayer,
    post_process: GlPostProcess,
    compositor: GlCompositor | None,
    *,
    rolloff: bool,
    chroma: bool,
) -> None:
    """Put back the picture from before the per layer Washout Guards. The first
    of them to run kept it."""
    if compositor is None:
        return
    fbo = layer.fbo
    args = (post_process, layer.slot, fbo.texture_id, fbo.width, fbo.height)
    if rolloff:
        compositor.restore_layer_from_rolloff_source(*args)
    elif chroma:
        compositor.restore_layer_from_chroma_source(*args)


def _same_shape(old: tuple[int, int], new: tuple[int, int]) -> bool:
    """True when the sizes share an aspect ratio, give or take pixel rounding."""
    old_w, old_h = old
    new_w, new_h = new
    return abs(old_w * new_h - new_w * old_h) <= max(old_w, old_h) + max(new_w, new_h)


class LayerFramePipeline:
    """Per-frame GL path for stem layers."""

    @staticmethod
    def resize_layer(
        layer: StemLayer,
        compositor: GlCompositor,
        width: int,
        height: int,
    ) -> None:
        layer.pm.set_window_size(width, height)
        compositor.resize_layer_fbo(layer.slot, width, height)

    @staticmethod
    def pending_canvas_sizes(
        cfg: CleaveConfig,
        session: TuningSession,
        layers_by_slot: dict[str, StemLayer],
        compositor: GlCompositor,
    ) -> dict[str, tuple[int, int]]:
        """Layers whose canvas is not the size it should be, with that size.

        The base is the compositor's live content size.
        """
        base = (compositor.content_width, compositor.content_height)
        sizes = canvas_sizes_for_session(cfg.editor.preview_quality, session, base)
        return {
            slot: size
            for slot, size in sizes.items()
            if size != (layers_by_slot[slot].fbo.width, layers_by_slot[slot].fbo.height)
        }

    @staticmethod
    def apply_preview_resolutions(
        cfg: CleaveConfig,
        session: TuningSession,
        layers_by_slot: dict[str, StemLayer],
        compositor: GlCompositor,
    ) -> bool:
        """Resize layers to their preview sizes. True when any layer changed."""
        pending = LayerFramePipeline.pending_canvas_sizes(
            cfg, session, layers_by_slot, compositor
        )
        for slot, (width, height) in pending.items():
            layer = layers_by_slot[slot]
            fbo = layer.fbo
            if not _same_shape((fbo.width, fbo.height), (width, height)):
                layer.reshaped = True
            LayerFramePipeline.resize_layer(layer, compositor, width, height)
        return bool(pending)

    @staticmethod
    def set_projectm_fps(layers: list[StemLayer], fps: int) -> None:
        for layer in layers:
            layer.pm.set_fps(fps)

    @staticmethod
    def build_single(
        slot: str,
        runtime: LayerRuntime,
        compositor: GlCompositor,
        playlist: PresetPlaylist,
        fps: int,
        texture_paths: list[Path],
        *,
        width: int,
        height: int,
        preset_root: Path,
        on_projectm_ready: Callable[[], None] | None = None,
    ) -> StemLayer:
        """Start projectM for *slot* and load its first preset once.

        *on_projectm_ready* runs after projectM starts and before the preset
        loads, so a loading screen can draw a frame between the two.
        """
        w, h = width, height

        pm = ProjectM()
        pm.set_window_size(w, h)
        if texture_paths:
            pm.set_texture_paths(texture_paths)
        pm.set_fps(fps)
        pm.set_audio_gain(runtime.audio_gain)

        fbo = compositor.create_layer_fbo(
            slot,
            w,
            h,
            opacity=runtime.opacity_pct / 100.0,
            blend_mode=runtime.blend_mode,
        )
        fbo.enabled = runtime.enabled
        layer = StemLayer(
            slot=slot,
            pm=pm,
            fbo=fbo,
            playlist=playlist,
        )
        if on_projectm_ready is not None:
            on_projectm_ready()
        apply_preset_switching(
            layer,
            mode=runtime.preset_switching,
            trigger=runtime.preset_switching_trigger,
            preset_list=runtime.preset_list,
            preset_duration=runtime.preset_duration,
            soft_cut_duration=runtime.soft_cut_duration,
            easter_egg=runtime.easter_egg,
            preset_start_clean=runtime.preset_start_clean,
            hard_cut_enabled=runtime.hard_cut_enabled,
            hard_cut_duration=runtime.hard_cut_duration,
            hard_cut_sensitivity=runtime.hard_cut_sensitivity,
        )
        # Switching loads its first list preset itself; loading the browse
        # preset too would compile a second preset's shaders for nothing.
        if layer.auto_preset_path is None:
            playlist.load_into(pm)
        return layer

    @staticmethod
    def destroy_single(
        slot: str,
        layers: list[StemLayer],
        layers_by_slot: dict[str, StemLayer],
        compositor: GlCompositor,
    ) -> None:
        layer = layers_by_slot.pop(slot)
        layers.remove(layer)
        if layer.projectm_playlist is not None:
            layer.projectm_playlist.destroy()
        layer.pm.destroy()
        compositor.remove_layer_fbo(slot)

    @staticmethod
    def build(
        cfg: CleaveConfig,
        compositor: GlCompositor,
        playlists: dict[str, PresetPlaylist],
        session: TuningSession,
        *,
        projectm_fps: int,
        preview_resolutions: bool = True,
        project_dir: Path | None = None,
        on_layer_built: Callable[[float, int], None] | None = None,
    ) -> tuple[list[StemLayer], dict[str, StemLayer]]:
        """Build every layer in z-order.

        *on_layer_built* gets (done, total) after each layer, and a half step
        between a layer's projectM start and its preset load.
        """
        texture_paths = list(cfg.paths.texture_paths)
        if project_dir is not None:
            texture_paths = project_texture_search_paths(project_dir, texture_paths)
        runtimes: list[StemLayer] = []
        z_order = session.layer_z_order

        if preview_resolutions:
            sizes = canvas_sizes_for_session(
                cfg.editor.preview_quality,
                session,
                (compositor.content_width, compositor.content_height),
            )
        else:
            sizes = canvas_sizes_for_session(
                "output", session, project_resolution(cfg)
            )

        preset_root = cfg.paths.preset_root
        for slot in z_order:
            runtime = session.layers[slot]
            width, height = sizes[slot]
            runtimes.append(
                LayerFramePipeline.build_single(
                    slot,
                    runtime,
                    compositor,
                    playlists[slot],
                    projectm_fps,
                    texture_paths,
                    width=width,
                    height=height,
                    preset_root=preset_root,
                    on_projectm_ready=(
                        None
                        if on_layer_built is None
                        else functools.partial(
                            on_layer_built, len(runtimes) + 0.5, len(z_order)
                        )
                    ),
                )
            )
            if on_layer_built is not None:
                on_layer_built(len(runtimes), len(z_order))

        layers_by_slot = {layer.slot: layer for layer in runtimes}
        if preview_resolutions:
            LayerFramePipeline.apply_preview_resolutions(
                cfg, session, layers_by_slot, compositor
            )
        return runtimes, layers_by_slot

    @staticmethod
    def flush_pcm(layers: list[StemLayer]) -> None:
        for layer in layers:
            layer.pm.flush_pcm()

    @staticmethod
    def apply_layer_highlight_rolloff(
        layer: StemLayer,
        post_process: GlPostProcess,
        compositor: GlCompositor,
        hr: HighlightRolloffRuntime,
    ) -> None:
        fbo = layer.fbo
        source_id = compositor.rolloff_source_texture_id(layer.slot)
        if source_id == 0:
            return
        post_process.apply_highlight_rolloff(
            fbo.texture_id,
            fbo.width,
            fbo.height,
            hr.threshold_pct / 100.0,
            hr.ceiling_pct / 100.0,
            hr.strength_pct / 100.0,
            hr.softness_pct / 100.0,
            highlight_rolloff_curve_index(hr.curve),
            source_texture_id=source_id,
        )

    @staticmethod
    def apply_layer_chroma_boost(
        layer: StemLayer,
        post_process: GlPostProcess,
        compositor: GlCompositor,
        cb: ChromaBoostRuntime,
    ) -> None:
        fbo = layer.fbo
        source_id = compositor.chroma_source_texture_id(layer.slot)
        if source_id == 0:
            return
        post_process.apply_chroma_boost(
            fbo.texture_id,
            fbo.width,
            fbo.height,
            cb.amount_pct,
            chroma_boost_variant_index(cb.variant),
            source_texture_id=source_id,
        )

    @staticmethod
    def render_frame(
        session: TuningSession,
        layers: list[StemLayer],
        layers_by_slot: dict[str, StemLayer],
        pcm_bank: StemPcmBank,
        post_process: GlPostProcess,
        effect_runtime: EffectRuntime,
        signals: Signals | None,
        t_sec: float,
        *,
        paused: bool,
        pm_time_sec: float,
        compositor: GlCompositor | None = None,
        masked_compositor: GlMaskedCompositor | None = None,
        on_panel_notification: Callable[[str], None] | None = None,
    ) -> None:
        drain_projectm_log_notifications(
            layers,
            layer_z_order=session.layer_z_order,
            on_notification=on_panel_notification,
            log_notify_tracker=session.projectm_log_notify_tracker,
            unnamed_slot=session.borrowed_slot,
        )
        # After the log lines, so a failed load's own message is the one left
        # showing.
        drain_stem_layers_preset_failures(
            layers,
            layer_z_order=session.layer_z_order,
            on_notification=on_panel_notification,
            failure_notify_tracker=session.preset_failure_notify_tracker,
            unnamed_slot=session.borrowed_slot,
        )

        live_by_slot = _split_live_slots(
            session, layers_by_slot, masked_compositor, t_sec, paused=paused
        )

        apply_layer_placements(session, layers_by_slot, t_sec)

        redraw_paused: set[str] = set()
        for layer in layers:
            if layer.pm.consume_preset_changed() or layer.reshaped:
                redraw_paused.add(layer.slot)
            layer.reshaped = False
        if not paused:
            for layer in layers:
                if not _slot_should_render(layer, live_by_slot):
                    continue
                _feed_layer_pcm(layer, session, pcm_bank, t_sec)
                layer.pm.set_frame_time(pm_time_sec)

        apply_effect_modifiers(
            session,
            layers_by_slot,
            effect_runtime,
            signals,
            t_sec,
        )

        pp = session.post_fx
        output_width = session.project.resolution.width
        sections_on = render_sections_active(session)
        hr = session.layout.highlight_rolloff
        cb = session.layout.chroma_boost
        per_layer_rolloff = (
            sections_on
            and highlight_rolloff_active(session)
            and hr.mode == "per_layer"
            and compositor is not None
        )
        per_layer_chroma = (
            sections_on
            and chroma_boost_active(session)
            and cb.mode == "per_layer"
            and compositor is not None
        )

        rendered = [
            layer for layer in layers if _slot_should_render(layer, live_by_slot)
        ]
        # Paused frames hold each layer's last image, except a layer whose
        # preset or canvas shape just changed, which warms up a new picture.
        drawn = {
            layer.slot
            for layer in rendered
            if not paused or layer.slot in redraw_paused
        }
        # projectM draws every layer before any post pass, so the passes
        # run back to back in one GL state batch. Layers are independent
        # textures, so the order between them does not change the result.
        for layer in rendered:
            if layer.slot not in drawn:
                continue
            if paused:
                _warm_up_paused_layer(layer, session, pcm_bank, t_sec, pm_time_sec)
            else:
                _render_layer_fbo(layer, layer.pm)
        with post_process.batch():
            for layer in rendered:
                if layer.slot in drawn:
                    _apply_layer_bloom(layer, post_process, output_width)
                    _apply_layer_grit(layer, post_process, output_width)
                recoloured = _apply_layer_colour(
                    layer, post_process, compositor, drawn=layer.slot in drawn
                )
                changed = layer.slot in drawn or recoloured
                # The guards stop at the Post-FX line and leave the split's regions
                # alone. A paused picture has them in it, or not, from where the
                # layer was when it was drawn.
                guarded = session.guarded(layer.slot)
                crossed = guarded != layer.guarded
                layer.guarded = guarded
                if not guarded:
                    if crossed and not changed:
                        _take_guards_off(
                            layer,
                            post_process,
                            compositor,
                            rolloff=per_layer_rolloff,
                            chroma=per_layer_chroma,
                        )
                    continue
                changed = changed or crossed
                if per_layer_rolloff:
                    if changed:
                        compositor.copy_layer_to_rolloff_source(
                            post_process,
                            layer.slot,
                            layer.fbo.texture_id,
                            layer.fbo.width,
                            layer.fbo.height,
                        )
                    LayerFramePipeline.apply_layer_highlight_rolloff(
                        layer, post_process, compositor, hr
                    )
                if per_layer_chroma:
                    if changed:
                        compositor.copy_layer_to_chroma_source(
                            post_process,
                            layer.slot,
                            layer.fbo.texture_id,
                            layer.fbo.width,
                            layer.fbo.height,
                        )
                    LayerFramePipeline.apply_layer_chroma_boost(
                        layer, post_process, compositor, cb
                    )

    @staticmethod
    def composite(
        compositor: GlCompositor,
        layers_by_slot: dict[str, StemLayer],
        session: TuningSession,
        post_process: GlPostProcess,
        *,
        masked_compositor: GlMaskedCompositor | None = None,
        song_time_sec: float = 0.0,
        paused: bool = False,
        text: FrameText | None = None,
    ) -> None:
        """Draw the layers below the Post-FX line, on a clear frame.

        The split screen is drawn here on either side of the line. It goes straight
        onto the frame where nothing would show behind it. Otherwise it has a
        buffer of its own that goes over the rest as one layer, which
        ``finish_content_frame`` draws when it is above the line.
        """
        below = session.drawn_layers(above_post_fx=False)
        split = split_frame(
            session, layers_by_slot, masked_compositor, song_time_sec, paused=paused
        )
        compositor.split_picture = None
        straight = False
        if split is not None:
            assert masked_compositor is not None
            straight = _split_hides_the_rest(
                session, split, below, masked_compositor, song_time_sec
            )
            if straight:
                below = below[: below.index(SPLIT_SCREEN)]
                target = compositor.content_fbo_id
            else:
                buffer = compositor.split_buffer()
                buffer.blend_mode = session.layout.split_blend_mode
                buffer.opacity = session.layout.split_opacity_pct / 100.0
                compositor.split_picture = buffer
                target = buffer.fbo_id
            _draw_split(
                compositor,
                masked_compositor,
                post_process,
                session,
                layers_by_slot,
                split,
                song_time_sec,
                target_fbo_id=target,
                held_as_alpha=not straight,
            )
        if not straight:
            # The split clears the frame itself when it goes straight onto it.
            compositor.composite(
                LayerCompositeRequest(
                    target_fbo_id=compositor.content_fbo_id,
                    layers=(),
                    color_format=compositor.color_format,
                    song_time_sec=song_time_sec,
                    shader_blend=post_process,
                )
            )
        draw_layers(
            compositor,
            post_process,
            session,
            layers_by_slot,
            below,
            song_time_sec,
            text if text is not None else FrameText(None),
            split=compositor.split_picture,
        )

    @staticmethod
    def destroy(layers: list[StemLayer], compositor: GlCompositor) -> None:
        """Destroy every layer and drop its FBO from *compositor*.

        The live compositor outlives the session, so a stale FBO left in its
        stack would shadow the next session's layer of the same slot.
        """
        for layer in layers:
            if layer.projectm_playlist is not None:
                layer.projectm_playlist.destroy()
            layer.pm.destroy()
            compositor.remove_layer_fbo(layer.slot)
