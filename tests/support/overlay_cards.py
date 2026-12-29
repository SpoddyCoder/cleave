"""Overlay card config builders shared by overlay card and render tests."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from cleave.config_schema.render.overlays import (
    DEFAULT_RENDER_OVERLAY_ANIMATION_DURATION,
    DEFAULT_RENDER_OVERLAY_PLACEMENT,
    new_card_layer,
)
from cleave.placement import CardPlacement
from cleave.config import (
    RenderOverlayAnimationConfig,
    RenderOverlayBackgroundConfig,
    RenderOverlayBorderConfig,
    RenderOverlayCardConfig,
    RenderOverlayTextBlockConfig,
    RenderTextLayerAnimationConfig,
    RenderTextLayerConfig,
    RenderTextLayerStyleConfig,
    RenderTextLayerTitleConfig,
)
from cleave.text_layers import TextClip
from cleave.viz.overlay_items import (
    find_text_layer,
    swap_text_layer,
    text_layer_look,
    with_look,
)
from cleave.viz.session import TuningSession


def text_block(
    content: str,
    *,
    font: str = "monospace",
    font_size: int = 10,
    colour: tuple[int, int, int] = (255, 170, 0),
    background_colour: tuple[int, int, int] | None = None,
    margin_bottom: int = 0,
) -> RenderOverlayTextBlockConfig:
    return RenderOverlayTextBlockConfig(
        content=content,
        font=font,
        font_size=font_size,
        colour=colour,
        background_colour=background_colour,
        margin_bottom=margin_bottom,
    )


def card_cfg(
    *,
    enabled: bool = True,
    appear_at: float = 10.0,
    display_time: float = 30.0,
    animation_type: str = "fade",
    slide_direction: str = "left",
    duration: float = DEFAULT_RENDER_OVERLAY_ANIMATION_DURATION,
    easing: str = "expo",
    placement: CardPlacement = DEFAULT_RENDER_OVERLAY_PLACEMENT,
    padding: int = 10,
    title_font_size: int = 12,
    body_font_size: int = 10,
    opacity: float = 1.0,
    border_width: int = 2,
    title_background_colour: tuple[int, int, int] | None = None,
) -> RenderOverlayCardConfig:
    return RenderOverlayCardConfig(
        enabled=enabled,
        title=text_block(
            "Title",
            font_size=title_font_size,
            background_colour=title_background_colour,
        ),
        body=text_block("Line one\nLine two", font_size=body_font_size),
        animation=RenderOverlayAnimationConfig(
            type=animation_type,  # type: ignore[arg-type]
            slide_direction=slide_direction,  # type: ignore[arg-type]
            duration=duration,
            easing=easing,  # type: ignore[arg-type]
            appear_at=appear_at,
            display_time=display_time,
        ),
        placement=placement,
        background=RenderOverlayBackgroundConfig(
            padding=padding,
            colour=(34, 51, 68),
            opacity=opacity,
            border=RenderOverlayBorderConfig(colour=(200, 100, 50), width=border_width),
        ),
    )


def card_layer(
    key: str = "card_1", *clips: TextClip, enabled: bool = True
) -> RenderTextLayerConfig:
    """A card as a new project has it: a text layer whose title shows."""
    name = {"card_1": "Card 1", "card_2": "Card 2"}.get(key, key)
    layer = new_card_layer(
        key, name, clips or (TextClip(5.0, 35.0, "Line one\nLine two", "Title"),)
    )
    return replace(layer, enabled=enabled)


def card_layers() -> tuple[RenderTextLayerConfig, ...]:
    """Two cards, front to back."""
    return (
        card_layer("card_1"),
        card_layer("card_2", TextClip(70.0, 100.0, "Words", "Credits")),
    )


CARD_1 = "text_layer:card_1"
CARD_2 = "text_layer:card_2"


def add_cards(session: TuningSession) -> None:
    """Put two cards in front of the text layers in *session*."""
    session.overlays.text_layers[:0] = card_layers()


class CardEdit:
    """A card in *session* as plain attributes: its look, its
    ``animation_type``, and the ``title`` and ``text`` of its first clip. Setting one swaps in a changed layer."""

    def __init__(self, session: TuningSession, layer_id: str) -> None:
        object.__setattr__(self, "_session", session)
        object.__setattr__(self, "_id", layer_id)

    def _layer(self) -> RenderTextLayerConfig:
        layer = find_text_layer(self._session.overlays, self._id)
        assert layer is not None
        return layer

    def __getattr__(self, name: str) -> Any:
        layer = self._layer()
        if name in ("title", "text"):
            return getattr(layer.clips[0], name)
        if name == "animation_type":
            return layer.animation.type
        return getattr(text_layer_look(layer), name)

    def __setattr__(self, name: str, value: Any) -> None:
        layer = self._layer()
        if name in ("title", "text"):
            clip = replace(layer.clips[0], **{name: value})
            layer = replace(layer, clips=(clip, *layer.clips[1:]))
        elif name == "animation_type":
            layer = replace(layer, animation=replace(layer.animation, type=value))
        else:
            layer = with_look(layer, replace(text_layer_look(layer), **{name: value}))
        swap_text_layer(self._session.overlays, layer)


def card(session: TuningSession, layer_id: str = "card_1") -> CardEdit:
    return CardEdit(session, layer_id)


def text_layer(
    *clips: TextClip,
    layer_id: str = "text_1",
    enabled: bool = True,
    align: str = "centre",
    font_size: int = 30,
    animation_type: str = "fade",
    duration: float = 0.5,
    placement: CardPlacement = CardPlacement("bottom", 0.5, 0.9),
    background_colour: tuple[int, int, int] | None = None,
    title: bool = False,
) -> RenderTextLayerConfig:
    return RenderTextLayerConfig(
        id=layer_id,
        type="card" if title else "text",
        name="Lyrics",
        enabled=enabled,
        locked=False,
        title=RenderTextLayerTitleConfig(
            font="monospace",
            font_size=font_size,
            colour=(255, 255, 255),
            background_colour=(80, 40, 20),
            margin_bottom=8,
        ),
        text=RenderTextLayerStyleConfig(
            font="monospace",
            font_size=font_size,
            colour=(255, 170, 0),
            background_colour=background_colour,
            align=align,  # type: ignore[arg-type]
        ),
        animation=RenderTextLayerAnimationConfig(
            type=animation_type,  # type: ignore[arg-type]
            slide_direction="left",
            duration=duration,
            easing="linear",
        ),
        placement=placement,
        background=RenderOverlayBackgroundConfig(
            padding=10,
            colour=(34, 51, 68),
            opacity=0.5,
            border=RenderOverlayBorderConfig(colour=(200, 100, 50), width=2),
        ),
        clips=clips,
    )


def lock_text(session: TuningSession, locked: bool = True, *, ids: tuple[str, ...] = ()) -> None:
    """Lock or unlock the text layers *ids*, or every one."""
    layers = session.overlays.text_layers
    layers[:] = [
        replace(layer, locked=locked) if not ids or layer.id in ids else layer
        for layer in layers
    ]
