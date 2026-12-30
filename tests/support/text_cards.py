"""Text layer and drawn card config builders shared by the tests."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace
from typing import Any

from cleave.config_schema.text_layers import (
    DEFAULT_TEXT_ANIMATION_DURATION,
    DEFAULT_TEXT_PLACEMENT,
    new_credits_look,
    new_text_layer,
)
from cleave.layer_order import complete_layer_order, text_layer_id_of, text_layer_key
from cleave.placement import CardPlacement
from cleave.config import (
    TextAnimationConfig,
    TextBackgroundConfig,
    TextBlockConfig,
    TextBorderConfig,
    TextCardConfig,
    TextLayerAnimationConfig,
    TextLayerConfig,
    TextLayerBodyConfig,
    TextLayerTitleConfig,
)
from cleave.text_layers import TextClip, TextLook
from cleave.viz.navigator import (
    TEXT_PAGES,
    row_node_id,
    text_clip_node_id,
    text_page_node_id,
)
from cleave.viz.session import TuningSession
from cleave.viz.text_items import (
    TextClipGroup,
    find_text_layer,
    swap_text_clips,
    swap_text_layer,
    text_clip_look,
    with_look,
)


def text_block(
    content: str,
    *,
    font: str = "monospace",
    font_size: int = 10,
    colour: tuple[int, int, int] = (255, 170, 0),
    background_colour: tuple[int, int, int] | None = None,
    margin_bottom: int = 0,
) -> TextBlockConfig:
    return TextBlockConfig(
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
    duration: float = DEFAULT_TEXT_ANIMATION_DURATION,
    easing: str = "expo",
    placement: CardPlacement = DEFAULT_TEXT_PLACEMENT,
    padding: int = 10,
    title_font_size: int = 12,
    body_font_size: int = 10,
    opacity: float = 1.0,
    border_width: int = 2,
    title_background_colour: tuple[int, int, int] | None = None,
) -> TextCardConfig:
    return TextCardConfig(
        enabled=enabled,
        title=text_block(
            "Title",
            font_size=title_font_size,
            background_colour=title_background_colour,
        ),
        body=text_block("Line one\nLine two", font_size=body_font_size),
        animation=TextAnimationConfig(
            type=animation_type,  # type: ignore[arg-type]
            slide_direction=slide_direction,  # type: ignore[arg-type]
            duration=duration,
            easing=easing,  # type: ignore[arg-type]
            appear_at=appear_at,
            display_time=display_time,
        ),
        placement=placement,
        background=TextBackgroundConfig(
            padding=padding,
            colour=(34, 51, 68),
            opacity=opacity,
            border=TextBorderConfig(colour=(200, 100, 50), width=border_width),
        ),
    )


def card_layer(
    key: str = "card_1", *clips: TextClip, enabled: bool = True
) -> TextLayerConfig:
    """A text layer with a title, its clips in the look of a new project's credits."""
    name = {"card_1": "Card 1", "card_2": "Card 2"}.get(key, key)
    clips = clips or (text_clip(5.0, 35.0, "Line one\nLine two", "Title"),)
    layer = new_text_layer(
        key, name, tuple(replace(clip, look=new_credits_look()) for clip in clips)
    )
    return replace(layer, enabled=enabled)


def card_layers() -> tuple[TextLayerConfig, ...]:
    """Two layers of titled clips, front to back."""
    return (
        card_layer("card_1"),
        card_layer("card_2", text_clip(70.0, 100.0, "Words", "Credits")),
    )


CARD_1 = "text_layer:card_1"
CARD_2 = "text_layer:card_2"


def text_page_ids(key: str) -> tuple[str, ...]:
    """The page ids of the text layer *key* names: its own, then those under it."""
    return row_node_id(key), *(text_page_node_id(key, page.id) for page in TEXT_PAGES)


def clip_page_ids(key: str) -> tuple[str, ...]:
    """The page ids of the clip on show of the text layer *key* names: its own,
    then those of its look."""
    return text_clip_node_id(key), *(text_clip_node_id(key, page.id) for page in TEXT_PAGES)


def add_cards(session: TuningSession) -> None:
    """Put ``card_layers`` in front of the text layers in *session*."""
    put_text_layers(session, (*card_layers(), *session.text.text_layers))


def put_text_layers(
    session: TuningSession, layers: Iterable[TextLayerConfig]
) -> None:
    """Give *session* the text layers *layers* and no others, in front of the rest."""
    layers = list(layers)
    session.text.text_layers = layers
    session.layer_order = complete_layer_order(
        (key for key in session.layer_order if text_layer_id_of(key) is None),
        (layer.id for layer in layers),
    )


class CardEdit:
    """A text layer in *session* as plain attributes: whether it is ``enabled``,
    and its first clip's look, ``animation_type``, ``title``, and ``body``.
    Setting one swaps in a changed layer."""

    def __init__(self, session: TuningSession, layer_id: str) -> None:
        object.__setattr__(self, "_session", session)
        object.__setattr__(self, "_id", layer_id)

    def _layer(self) -> TextLayerConfig:
        layer = find_text_layer(self._session.text, self._id)
        assert layer is not None
        return layer

    def __getattr__(self, name: str) -> Any:
        layer = self._layer()
        if name == "enabled":
            return layer.enabled
        clip = layer.clips[0]
        if name in ("title", "body"):
            return getattr(clip, name)
        if name == "animation_type":
            return clip.look.animation.type
        return getattr(text_clip_look(clip), name)

    def __setattr__(self, name: str, value: Any) -> None:
        layer = self._layer()
        if name == "enabled":
            swap_text_layer(self._session.text, replace(layer, enabled=value))
            return
        clip = layer.clips[0]
        if name in ("title", "body"):
            clip = replace(clip, **{name: value})
        else:
            if name == "animation_type":
                name, value = "animation", replace(clip.look.animation, type=value)
            clip = with_look(clip, replace(text_clip_look(clip), **{name: value}))
        key = (text_layer_key(layer.id), clip.start)
        swap_text_clips(self._session.text, {key: clip})


def card(session: TuningSession, layer_id: str = "card_1") -> CardEdit:
    return CardEdit(session, layer_id)


def text_look(
    *,
    align: str = "centre",
    font_size: int = 30,
    animation_type: str = "fade",
    duration: float = 0.5,
    placement: CardPlacement = CardPlacement("bottom", 0.5, 0.9),
    background_colour: tuple[int, int, int] | None = None,
) -> TextLook:
    return TextLook(
        title=TextLayerTitleConfig(
            font="monospace",
            font_size=font_size,
            colour=(255, 255, 255),
            background_colour=(80, 40, 20),
            margin_bottom=8,
        ),
        body=TextLayerBodyConfig(
            font="monospace",
            font_size=font_size,
            colour=(255, 170, 0),
            background_colour=background_colour,
            align=align,  # type: ignore[arg-type]
        ),
        background=TextBackgroundConfig(
            padding=10,
            colour=(34, 51, 68),
            opacity=0.5,
            border=TextBorderConfig(colour=(200, 100, 50), width=2),
        ),
        animation=TextLayerAnimationConfig(
            type=animation_type,  # type: ignore[arg-type]
            slide_direction="left",
            duration=duration,
            easing="linear",
        ),
        placement=placement,
    )


def text_clip(
    start: float, end: float, text: str, title: str = "", **look: Any
) -> TextClip:
    """A clip in ``text_look``, changed by *look*."""
    return TextClip(start, end, text, title, look=text_look(**look))


def text_layer(
    *clips: TextClip, layer_id: str = "text_1", enabled: bool = True, **look: Any
) -> TextLayerConfig:
    """A text layer of *clips*, all in ``text_look(**look)`` when *look* is given."""
    if look:
        clips = tuple(replace(clip, look=text_look(**look)) for clip in clips)
    return TextLayerConfig(
        id=layer_id, name="Lyrics", enabled=enabled, locked=False, clips=clips
    )


def lock_text(session: TuningSession, locked: bool = True, *, ids: tuple[str, ...] = ()) -> None:
    """Lock or unlock the text layers *ids*, or every one."""
    layers = session.text.text_layers
    layers[:] = [
        replace(layer, locked=locked) if not ids or layer.id in ids else layer
        for layer in layers
    ]


def one_clip_group(
    layer: TextLayerConfig, clip: TextClip | None = None
) -> TextClipGroup:
    """What the layer's pages edit with nothing selected: *clip*, or its first."""
    clip = clip or layer.clips[0]
    return TextClipGroup(clip, ((layer, clip),), 100.0)
