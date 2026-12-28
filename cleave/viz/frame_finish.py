"""Shared content-frame finish for live play and offline render.

After layer compositing, both paths run the same sequence: the output
display transform (always), optional user highlight rolloff, chroma boost,
the visual limiter's washout sample, post-FX mirror, post-FX bloom, post-FX
colour, post-FX fade, the output dither (16-bit buffers only; 8-bit steps
live, 10-bit steps for a 10-bit render), overlay composite (text tracks,
then the opening and closing cards in front), then present to the display
framebuffer.

An HDR render (``OutputEncoding.hdr``) scales the display transform to its
peak, and ends fade -> overlay -> HDR encode -> 10-bit dither, so the
dither works on code values and the cards sit at SDR white.

Overlay cards and text are built from ``session.overlays``. Config is YAML
bootstrap via ``session_from_cfg``. Offline render uses the frozen bootstrap
session; live play may mutate ``session.overlays`` at runtime.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Protocol

import pygame

from cleave.config import RenderOverlayCardConfig
from cleave.output_encoding import SDR_OUTPUT, OutputEncoding

if TYPE_CHECKING:
    from cleave.viz.app import VisualizerCore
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
from cleave.viz.editor_mode_controls import render_sections_active
from cleave.viz.overlay_cards import (
    OverlayLayerSet,
    build_live_overlay_config,
    build_overlay_layers,
    composite_overlay_with_alpha,
    live_overlay_alpha,
    panel_surface_key,
    text_clip_card_config,
)
from cleave.viz.overlay_items import held_text_clip, text_track_key
from cleave.viz.session import OverlaysRuntime, TuningSession
from cleave.viz.visual_limiter import LimiterFrameState, observe_frame_washout


@dataclass
class OverlayPanelCache:
    panel: pygame.Surface | None = None
    layers: OverlayLayerSet | None = None
    key: tuple | None = None


@dataclass
class OverlaysPanelCache:
    opening: OverlayPanelCache = field(default_factory=OverlayPanelCache)
    closing: OverlayPanelCache = field(default_factory=OverlayPanelCache)
    text_tracks: dict[str, OverlayPanelCache] = field(default_factory=dict)

    def text_track(self, track_id: str) -> OverlayPanelCache:
        return self.text_tracks.setdefault(track_id, OverlayPanelCache())


def ensure_overlay_layers(
    cache: OverlayPanelCache, cfg: RenderOverlayCardConfig, frame_w: int, frame_h: int
) -> OverlayLayerSet:
    key = panel_surface_key(cfg, frame_w, frame_h)
    if cache.layers is not None and cache.key == key:
        return cache.layers
    layers = build_overlay_layers(cfg, frame_w, frame_h)
    cache.layers = layers
    cache.panel = layers.settled_panel
    cache.key = key
    return layers


def ensure_overlay_panel(
    cache: OverlayPanelCache, cfg: RenderOverlayCardConfig, frame_w: int, frame_h: int
) -> pygame.Surface:
    return ensure_overlay_layers(cache, cfg, frame_w, frame_h).settled_panel


@dataclass(frozen=True)
class _TimedCard:
    """One thing the overlay may draw this frame. Its config holds its times."""

    cfg: RenderOverlayCardConfig
    held: bool
    cache: OverlayPanelCache | None


def _text_cards(
    overlays: OverlaysRuntime,
    t_sec: float,
    *,
    overlay_preview: bool,
    held_item: str | None,
    panel_cache: OverlaysPanelCache | None,
    song_duration: float | None,
) -> list[_TimedCard]:
    """The clip each text track shows at *t_sec*, back to front. A held track
    shows its current clip."""
    cards: list[_TimedCard] = []
    for track in reversed(overlays.text_tracks):
        if not track.enabled:
            continue
        held = overlay_preview or held_item == text_track_key(track.id)
        clip = held_text_clip(overlays, track, t_sec, held=held)
        if clip is None:
            continue
        cards.append(
            _TimedCard(
                text_clip_card_config(track, clip, song_duration),
                held=held,
                cache=None if panel_cache is None else panel_cache.text_track(track.id),
            )
        )
    return cards


def _overlay_cards(
    session: TuningSession,
    t_sec: float,
    *,
    overlay_preview: bool,
    held_item: str | None,
    panel_cache: OverlaysPanelCache | None,
    song_duration: float | None,
) -> list[_TimedCard]:
    """What the overlay may draw at *t_sec*, back to front."""
    overlays = session.overlays
    cards = _text_cards(
        overlays,
        t_sec,
        overlay_preview=overlay_preview,
        held_item=held_item,
        panel_cache=panel_cache,
        song_duration=song_duration,
    )
    if overlays.opening_card.enabled:
        cards.append(
            _TimedCard(
                build_live_overlay_config(overlays.opening_card),
                held=overlay_preview or held_item == "opening_card",
                cache=None if panel_cache is None else panel_cache.opening,
            )
        )
    if overlays.closing_card.enabled:
        cards.append(
            _TimedCard(
                build_live_overlay_config(overlays.closing_card),
                held=overlay_preview or held_item == "closing_card",
                cache=None if panel_cache is None else panel_cache.closing,
            )
        )
    return cards


def _composite_overlay(
    core: VisualizerCore,  # noqa: F821 — TYPE_CHECKING import
    t_sec: float,
    session: TuningSession,
    *,
    overlay_preview: bool,
    held_item: str | None,
    panel_cache: OverlaysPanelCache | None,
    song_duration: float | None,
) -> None:
    if not render_sections_active(session):
        return
    resolution = session.project.resolution
    output_size = (resolution.width, resolution.height)
    for card in _overlay_cards(
        session,
        t_sec,
        overlay_preview=overlay_preview,
        held_item=held_item,
        panel_cache=panel_cache,
        song_duration=song_duration,
    ):
        alpha = live_overlay_alpha(
            t_sec,
            card.cfg,
            enabled=True,
            preview=card.held,
            song_duration=song_duration,
        )
        if alpha <= 0.01:
            continue
        layers = None
        if card.cache is not None:
            layers = ensure_overlay_layers(card.cache, card.cfg, *output_size)
        composite_overlay_with_alpha(
            core.compositor,
            card.cfg,
            alpha,
            *output_size,
            layers=layers,
            t_sec=t_sec,
            preview=card.held,
            song_duration=song_duration,
        )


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
    overlay_preview: bool = False,
    held_item: str | None = None,
    panel_cache: OverlaysPanelCache | None = None,
    output_probe: ContentProbe | None = None,
    output: OutputEncoding = SDR_OUTPUT,
) -> None:
    """Apply post-FX mirror, bloom, colour and fade, overlay cards, and present
    content.

    *overlay_preview* holds both cards and each text track on screen at rest, and *held_item* one
    of them. *output_probe* (the live Mixer's light meters) reads the frame
    after the Washout Guards and before Post-FX and the overlay cards. *output* is
    the encoding the frame is written in: SDR at 8 bits live and for SDR
    (H.264) renders; 10 bits, and PQ or HLG for HDR, for the other render
    formats.
    """
    session = core.seed.session if session is None else session
    duration_sec = core.seed.duration_sec if duration_sec is None else duration_sec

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
            and highlight_rolloff_active(session.layout)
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
            and chroma_boost_active(session.layout)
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
        observe_frame_washout(core, t_sec, LimiterFrameState.from_session(session))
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
    if not output.hdr:
        # Last pass on the picture before it is quantised for the window,
        # the render, or a still; the overlay cards draw crisp on top.
        _apply_output_dither(core, output)
    _composite_overlay(
        core,
        t_sec,
        session,
        overlay_preview=overlay_preview,
        held_item=held_item,
        panel_cache=panel_cache,
        song_duration=duration_sec,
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
        _apply_output_dither(core, output)
    core.compositor.present_content()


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
