"""Draws layers of every type over the content frame, in the order the list has them.

``draw_layers`` is the one place a layer reaches the frame outside a split
region. ``LayerFramePipeline.composite`` draws the layers below the Post-FX line
with it, and ``finish_content_frame`` those above, both with the same
:class:`FrameText`, so live play and a render show the same text.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

import pygame

from cleave.config import TextCardConfig
from cleave.gl_compositor import GlCompositor, LayerFbo
from cleave.gl_post_process import GlPostProcess
from cleave.layer_order import SPLIT_SCREEN, text_layer_id_of
from cleave.viz.layer import StemLayer
from cleave.viz.session import TuningSession
from cleave.viz.text_cards import (
    CardLayerSet,
    build_card_layers,
    composite_card_with_alpha,
    live_text_alpha,
    panel_surface_key,
    text_clip_card_config,
)
from cleave.viz.text_items import find_text_layer, held_text_clip


@dataclass
class CardPanelCache:
    panel: pygame.Surface | None = None
    layers: CardLayerSet | None = None
    key: tuple | None = None


@dataclass
class CardPanelCaches:
    text_layers: dict[str, CardPanelCache] = field(default_factory=dict)

    def text_layer(self, layer_id: str) -> CardPanelCache:
        return self.text_layers.setdefault(layer_id, CardPanelCache())


@dataclass(frozen=True)
class FrameText:
    """What drawing a frame's text needs beyond the session.

    *hold_all* holds each text layer on screen at rest, and *held_layer* the one
    with that id.
    """

    song_duration: float | None
    hold_all: bool = False
    held_layer: str | None = None
    panel_cache: CardPanelCaches | None = None

    def holds(self, layer_id: str) -> bool:
        return self.hold_all or self.held_layer == layer_id


@dataclass(frozen=True)
class TimedCard:
    """One text layer's clip that may draw this frame. Its config holds its times."""

    cfg: TextCardConfig
    held: bool
    cache: CardPanelCache | None


def ensure_card_layers(
    cache: CardPanelCache, cfg: TextCardConfig, frame_w: int, frame_h: int
) -> CardLayerSet:
    key = panel_surface_key(cfg, frame_w, frame_h)
    if cache.layers is not None and cache.key == key:
        return cache.layers
    layers = build_card_layers(cfg, frame_w, frame_h)
    cache.layers = layers
    cache.panel = layers.settled_panel
    cache.key = key
    return layers


def text_card(
    session: TuningSession, layer_id: str, t_sec: float, text: FrameText
) -> TimedCard | None:
    """The clip the text layer shows at *t_sec*, if any. A held layer shows its
    current clip."""
    layer = find_text_layer(session.text, layer_id)
    if layer is None or not layer.enabled:
        return None
    held = text.holds(layer_id)
    clip = held_text_clip(session, layer, t_sec, held=held)
    if clip is None:
        return None
    return TimedCard(
        text_clip_card_config(layer, clip, text.song_duration),
        held=held,
        cache=None if text.panel_cache is None else text.panel_cache.text_layer(layer_id),
    )


def _draw_text(
    compositor: GlCompositor,
    session: TuningSession,
    layer_id: str,
    t_sec: float,
    text: FrameText,
) -> None:
    card = text_card(session, layer_id, t_sec, text)
    if card is None:
        return
    alpha = live_text_alpha(t_sec, card.cfg, enabled=True, preview=card.held)
    if alpha <= 0.01:
        return
    resolution = session.project.resolution
    output_size = (resolution.width, resolution.height)
    layers = None
    if card.cache is not None:
        layers = ensure_card_layers(card.cache, card.cfg, *output_size)
    composite_card_with_alpha(
        compositor,
        card.cfg,
        alpha,
        *output_size,
        layers=layers,
        t_sec=t_sec,
        preview=card.held,
    )


def draw_layers(
    compositor: GlCompositor,
    post_process: GlPostProcess,
    session: TuningSession,
    layers_by_slot: Mapping[str, StemLayer],
    keys: Sequence[str],
    t_sec: float,
    text: FrameText,
    *,
    split: LayerFbo | None = None,
) -> None:
    """Draw the layers *keys* names, front to back, over what the frame holds.

    *split* is the split screen's own picture, for its key. It is left out
    without one, as is a visualizer *layers_by_slot* does not have. Not to be called
    inside ``GlPostProcess.batch``: a shader blend saves GL state itself.
    """
    for key in reversed(keys):
        layer_id = text_layer_id_of(key)
        if layer_id is not None:
            _draw_text(compositor, session, layer_id, t_sec, text)
        elif key == SPLIT_SCREEN:
            if split is not None:
                compositor.draw_layer(split, post_process)
        elif key in layers_by_slot:
            compositor.draw_layer(layers_by_slot[key].fbo, post_process)
