"""What the overlay holds: the opening and closing cards, then text layers.

An overlay item is named by a key: a card's name, or ``text_layer:<id>``.
Inspector rows, navigator pages, undo steps, and the box on the preview all
use it, so a card and a text layer share them.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any

from cleave.config import RenderOverlayCardConfig, RenderTextLayerConfig
from cleave.config_schema.render.overlays import (
    DEFAULT_RENDER_TEXT_LAYER_NAME,
    OVERLAY_CARD_NAMES,
    TextAlign,
    new_text_layer,
)
from cleave.placement import CardPlacement
from cleave.text_layers import TextClip, nearest_text_clip, text_clip_at
from cleave.viz.editor_mode_controls import render_sections_active
from cleave.viz.overlay_cards import build_live_overlay_config, text_clip_card_config
from cleave.viz.session import OverlaysRuntime, TuningSession

_TEXT_LAYER_PREFIX = "text_layer:"


def text_layer_key(layer_id: str) -> str:
    return f"{_TEXT_LAYER_PREFIX}{layer_id}"


def text_layer_id_of(key: str | None) -> str | None:
    """The id of the text layer *key* names, or None for a card."""
    if key is None or not key.startswith(_TEXT_LAYER_PREFIX):
        return None
    return key[len(_TEXT_LAYER_PREFIX) :]


def find_text_layer(
    overlays: OverlaysRuntime, layer_id: str
) -> RenderTextLayerConfig | None:
    return next((t for t in overlays.text_layers if t.id == layer_id), None)


def text_layer_label(layer: RenderTextLayerConfig) -> str:
    """The layer's name for a label or breadcrumb: on one line, and without the
    marks that ImGui (``##``) and breadcrumbs (``>``) give a meaning."""
    name = " ".join(layer.name.replace("##", "# #").replace(">", "-").split())
    return name or DEFAULT_RENDER_TEXT_LAYER_NAME


def current_text_clip(
    overlays: OverlaysRuntime, layer: RenderTextLayerConfig, t_sec: float
) -> TextClip | None:
    """The clip the layer's page and box are about: the selected one, else the
    one at the playhead, else the nearest. None on a layer with no clips."""
    selected = overlays.selected_text_clip
    if selected is not None and selected[0] == layer.id:
        for clip in layer.clips:
            if clip.start == selected[1]:
                return clip
    return nearest_text_clip(layer.clips, t_sec)


@dataclass(frozen=True)
class TextLayerLook:
    """A text layer's settings under the names a card's have.

    Its words take the place of a card's body.
    """

    enabled: bool
    placement: CardPlacement
    animation: Any
    body_font: str
    body_font_size: int
    body_colour: tuple[int, int, int]
    body_background_colour: tuple[int, int, int] | None
    align: TextAlign
    background_colour: tuple[int, int, int]
    background_padding: int
    opacity_pct: int
    border_colour: tuple[int, int, int]
    border_width: int


def text_layer_look(layer: RenderTextLayerConfig) -> TextLayerLook:
    text, background = layer.text, layer.background
    return TextLayerLook(
        enabled=layer.enabled,
        placement=layer.placement,
        animation=layer.animation,
        body_font=text.font,
        body_font_size=text.font_size,
        body_colour=text.colour,
        body_background_colour=text.background_colour,
        align=text.align,
        background_colour=background.colour,
        background_padding=background.padding,
        opacity_pct=int(round(background.opacity * 100)),
        border_colour=background.border.colour,
        border_width=background.border.width,
    )


def with_look(layer: RenderTextLayerConfig, look: TextLayerLook) -> RenderTextLayerConfig:
    """*layer* with *look*. Its words, times, and name stay."""
    return replace(
        layer,
        enabled=look.enabled,
        placement=look.placement,
        animation=look.animation,
        text=replace(
            layer.text,
            font=look.body_font,
            font_size=look.body_font_size,
            colour=look.body_colour,
            background_colour=look.body_background_colour,
            align=look.align,
        ),
        background=replace(
            layer.background,
            colour=look.background_colour,
            padding=look.background_padding,
            opacity=look.opacity_pct / 100.0,
            border=replace(
                layer.background.border,
                colour=look.border_colour,
                width=look.border_width,
            ),
        ),
    )


def swap_text_layer(
    overlays: OverlaysRuntime, layer: RenderTextLayerConfig
) -> None:
    """Put *layer* in place of the one with its id. Nothing when that is gone."""
    for index, current in enumerate(overlays.text_layers):
        if current.id == layer.id:
            overlays.text_layers[index] = layer


def blank_text_layer(layer_id: str) -> RenderTextLayerConfig:
    return new_text_layer(layer_id, DEFAULT_RENDER_TEXT_LAYER_NAME, ())


def text_layer_or_blank(
    overlays: OverlaysRuntime, layer_id: str
) -> RenderTextLayerConfig:
    """The layer, or an empty default one for a row that outlives its layer
    by a frame, as when Undo takes it away under a held key."""
    return find_text_layer(overlays, layer_id) or blank_text_layer(
        layer_id
    )


def text_layer_card_config(
    layer: RenderTextLayerConfig, clip: TextClip | None, song_duration: float | None
) -> RenderOverlayCardConfig:
    """What to measure the layer by: *clip*, or no words on an empty layer."""
    return text_clip_card_config(layer, clip or TextClip(0.0, 0.0, ""), song_duration)


def item_card_config(
    session: TuningSession, key: str, now: float, song_duration: float
) -> RenderOverlayCardConfig | None:
    """How the item draws: a card, or a text layer's current clip.

    None for one that has nothing to show: a layer with no clips, or one that
    is gone.
    """
    layer_id = text_layer_id_of(key)
    if layer_id is None:
        return build_live_overlay_config(getattr(session.overlays, key))
    layer = find_text_layer(session.overlays, layer_id)
    if layer is None:
        return None
    clip = current_text_clip(session.overlays, layer, now)
    return None if clip is None else text_clip_card_config(layer, clip, song_duration)


def item_enabled(session: TuningSession, key: str) -> bool:
    layer_id = text_layer_id_of(key)
    if layer_id is None:
        return bool(getattr(session.overlays, key).enabled)
    layer = find_text_layer(session.overlays, layer_id)
    return layer is not None and layer.enabled


def held_text_clip(
    overlays: OverlaysRuntime,
    layer: RenderTextLayerConfig,
    t_sec: float,
    *,
    held: bool,
) -> TextClip | None:
    """The clip *layer* shows at *t_sec*, or its current one while *held*."""
    if held:
        return current_text_clip(overlays, layer, t_sec)
    return text_clip_at(layer.clips, t_sec)


def item_drawn(session: TuningSession, key: str) -> bool:
    """False for an item that is off, and for every one in preset curation."""
    return render_sections_active(session) and item_enabled(session, key)


def overlay_item_keys(overlays: OverlaysRuntime) -> Sequence[str]:
    return (
        *OVERLAY_CARD_NAMES,
        *(text_layer_key(layer.id) for layer in overlays.text_layers),
    )
