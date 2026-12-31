"""Shared content-frame finish for live play and offline render.

``LayerFramePipeline.composite`` has drawn the layers below the Post-FX line.
Both paths then run the same sequence: the output
display transform (always), optional user highlight rolloff, chroma boost,
the visual limiter's washout sample, post-FX mirror, post-FX bloom, post-FX
colour, post-FX fade, the output dither (16-bit buffers only; 8-bit steps
live, 10-bit steps for a 10-bit render), the layers above the Post-FX line, then
present to the display framebuffer. With a visualizer or the split screen above the
line, the dither
runs after it instead, so its gradients do not band.

An HDR render (``OutputEncoding.hdr``) scales the display transform to its
peak, and ends fade -> layers above the line -> HDR encode -> 10-bit dither, so
the dither works on code values. Those layers draw with 1.0 at SDR white.

Text layers are drawn from ``session.text``. Config is YAML
bootstrap via ``session_from_cfg``. Offline render uses the frozen bootstrap
session; live play may mutate ``session.text`` at runtime.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from cleave.layer_order import SPLIT_SCREEN
from cleave.output_encoding import SDR_OUTPUT, OutputEncoding

if TYPE_CHECKING:
    from cleave.viz.app import VisualizerCore
    from cleave.viz.layer import StemLayer
from cleave.viz.post_fx import (
    apply_display_transform,
    apply_post_fx_bloom,
    apply_post_fx_colour,
    apply_post_fx_mirror,
    post_fx_bloom_active,
    post_fx_colour_active,
    post_fx_mirror_active,
    chroma_boost_active,
    chroma_boost_variant_index,
    highlight_rolloff_active,
    highlight_rolloff_curve_index,
    live_frame_fade_alpha,
)
from cleave.viz.layer_stack import FrameText, draw_layers
from cleave.viz.session import TuningSession, render_sections_active
from cleave.viz.visual_limiter import LimiterFrameState, observe_frame_washout


class ContentProbe(Protocol):
    """Reads the content frame after the Washout Guards, before Post-FX."""

    def __call__(self, texture_id: int, width: int, height: int) -> None: ...


def finish_content_frame(
    core: VisualizerCore,  # noqa: F821 — TYPE_CHECKING import
    t_sec: float,
    *,
    duration_sec: float | None = None,
    session: TuningSession | None = None,
    post_fx_solo: bool = False,
    text: FrameText | None = None,
    blank_visualizers: bool = False,
    output_probe: ContentProbe | None = None,
    output: OutputEncoding = SDR_OUTPUT,
) -> None:
    """Apply post-FX mirror, bloom, colour and fade, draw the layers above the
    Post-FX line, and present content.

    *text* is what the layers below the line were drawn with.
    *blank_visualizers* leaves out the visualizers. *output_probe* (the live
    Mixer's light meters) reads the frame after the Washout Guards and before
    Post-FX and the layers above the line. *output* is the encoding the frame is
    written in: SDR at 8 bits live and for SDR (H.264) renders; 10 bits, and PQ
    or HLG for HDR, for the other render formats.
    """
    session = core.seed.session if session is None else session
    duration_sec = core.seed.duration_sec if duration_sec is None else duration_sec

    text = FrameText(duration_sec) if text is None else text

    compositor = core.compositor
    pp = session.post_fx
    sections_on = render_sections_active(session)
    # The display transform, rolloff, chroma boost, the limiter sample,
    # mirror, bloom and colour are all GlPostProcess passes in a row: one GL
    # state save covers them.
    with core.post_process.batch():
        if output.hdr:
            apply_display_transform(
                core.post_process,
                compositor.content_texture_id,
                compositor.content_width,
                compositor.content_height,
                white=output.display_white,
            )
        else:
            apply_display_transform(
                core.post_process,
                compositor.content_texture_id,
                compositor.content_width,
                compositor.content_height,
            )

        hr = session.layout.highlight_rolloff
        if (
            sections_on
            and highlight_rolloff_active(session)
            and hr.mode == "composite"
        ):
            core.post_process.apply_highlight_rolloff(
                compositor.content_texture_id,
                compositor.content_width,
                compositor.content_height,
                hr.threshold_pct / 100.0,
                hr.ceiling_pct / 100.0,
                hr.strength_pct / 100.0,
                hr.softness_pct / 100.0,
                highlight_rolloff_curve_index(hr.curve),
            )
        cb = session.layout.chroma_boost
        if (
            sections_on
            and chroma_boost_active(session)
            and cb.mode == "composite"
        ):
            core.post_process.apply_chroma_boost(
                compositor.content_texture_id,
                compositor.content_width,
                compositor.content_height,
                cb.amount_pct,
                chroma_boost_variant_index(cb.variant),
            )
        # The limiter reads the frame the guards have finished, as the Mixer's
        # washout lamp does, so it acts on the washout the lamp shows.
        observe_frame_washout(
            core,
            t_sec,
            LimiterFrameState.from_session(session),
            blank_visualizers=blank_visualizers,
        )
        if output_probe is not None:
            output_probe(
                compositor.content_texture_id,
                compositor.content_width,
                compositor.content_height,
            )
        # Mirror before bloom, so the glow follows the mirrored shapes.
        if post_fx_mirror_active(pp.mirror, enabled=sections_on, solo=post_fx_solo):
            apply_post_fx_mirror(
                core.post_process,
                compositor.content_texture_id,
                compositor.content_width,
                compositor.content_height,
                pp.mirror,
                t_sec,
            )
        if post_fx_bloom_active(pp.bloom, enabled=sections_on, solo=post_fx_solo):
            apply_post_fx_bloom(
                core.post_process,
                compositor.content_texture_id,
                compositor.content_width,
                compositor.content_height,
                pp.bloom,
            )
        # Colour after bloom, so the grade takes in the glow too.
        if post_fx_colour_active(pp.colour, enabled=sections_on, solo=post_fx_solo):
            apply_post_fx_colour(
                core.post_process,
                compositor.content_texture_id,
                compositor.content_width,
                compositor.content_height,
                pp.colour,
            )
    frame_fade_alpha = live_frame_fade_alpha(
        t_sec,
        duration_sec,
        pp.fade,
        enabled=sections_on,
        solo=post_fx_solo,
    )
    core.compositor.apply_frame_fade(frame_fade_alpha)
    above = session.drawn_layers(above_post_fx=True)
    visualizers = {} if blank_visualizers else core.layers_by_slot
    split = None if blank_visualizers else compositor.split_picture
    dither_last = output.hdr or any(
        (key == SPLIT_SCREEN and split is not None)
        or (key in visualizers and _on_show(visualizers[key]))
        for key in above
    )
    if not dither_last:
        # Last pass on the picture before it is quantised for the window,
        # the render, or a still; the text layers draw crisp on top.
        _apply_output_dither(core, output)
    draw_layers(
        compositor,
        core.post_process,
        session,
        visualizers,
        above,
        t_sec,
        text,
        split=split,
    )
    if output.hdr:
        # The cards' white lands at SDR white; the dither then breaks up
        # bands in the code values the file stores.
        core.post_process.apply_hdr_encode(
            compositor.content_texture_id,
            compositor.content_width,
            compositor.content_height,
            output,
        )
    if dither_last:
        _apply_output_dither(core, output)
    core.compositor.present_content()


def _on_show(layer: StemLayer) -> bool:
    return bool(layer.fbo.enabled) and layer.fbo.opacity > 0.0


def _apply_output_dither(
    core: VisualizerCore,  # noqa: F821 — TYPE_CHECKING import
    output: OutputEncoding,
) -> None:
    compositor = core.compositor
    core.post_process.apply_output_dither(
        compositor.content_texture_id,
        compositor.content_width,
        compositor.content_height,
        bits=output.bits,
    )
