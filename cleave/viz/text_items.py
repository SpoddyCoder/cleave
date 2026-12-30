"""Text layers as the rest of the editor names and reads them.

A text layer is named by a key, ``text_layer:<id>``. Inspector rows, navigator
pages, strip rows, undo steps, and the box on the preview all use it.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from cleave.config import (
    TextCardConfig,
    TextLayerAnimationConfig,
    TextLayerConfig,
)
from cleave.config_schema.text_layers import (
    DEFAULT_TEXT_LAYER_NAME,
    TextAlign,
    new_text_layer,
    new_text_look,
)
from cleave.placement import CardPlacement
from cleave.text_layers import TextClip, nearest_text_clip, text_clip_at
from cleave.viz.editor_mode_controls import render_sections_active
from cleave.viz.session import TextLayersRuntime, TuningSession
from cleave.viz.text_cards import text_clip_card_config

_TEXT_LAYER_PREFIX = "text_layer:"
# Marks a text layer in the lists of layers, before its name.
TEXT_LAYER_TAG = "TXT"
# Characters of a clip's words that stand for an unnamed layer in a message.
_FIRST_WORDS_MAX = 24


def text_layer_key(layer_id: str) -> str:
    return f"{_TEXT_LAYER_PREFIX}{layer_id}"


def text_layer_id_of(key: str | None) -> str | None:
    """The id of the text layer *key* names, or None for any other key."""
    if key is None or not key.startswith(_TEXT_LAYER_PREFIX):
        return None
    return key[len(_TEXT_LAYER_PREFIX) :]


def find_text_layer(
    texts: TextLayersRuntime, layer_id: str
) -> TextLayerConfig | None:
    return next((t for t in texts.text_layers if t.id == layer_id), None)


def text_layer_detail(layer: TextLayerConfig) -> str:
    """What tells the layer from the others in a list: its name, or how many
    clips an unnamed one holds. On one line, and without the marks that ImGui
    (``##``) and breadcrumbs (``>``) give a meaning."""
    name = " ".join(layer.name.replace("##", "# #").replace(">", "-").split())
    if name:
        return name
    count = len(layer.clips)
    if count == 0:
        return "no clips"
    return "1 clip" if count == 1 else f"{count} clips"


def text_layer_label(layer: TextLayerConfig) -> str:
    """The layer's label wherever layers are listed, and in breadcrumbs:
    ``TXT: Chorus``, or ``TXT: 3 clips`` with no name."""
    return f"{TEXT_LAYER_TAG}: {text_layer_detail(layer)}"


def first_words(layer: TextLayerConfig) -> str:
    """The words of the layer's first clip on one line, cut short when long.
    Empty with no clips."""
    words = clip_words(layer.clips[0]) if layer.clips else ""
    if len(words) <= _FIRST_WORDS_MAX:
        return words
    return f"{words[: _FIRST_WORDS_MAX - 1].rstrip()}\u2026"


def text_layer_in_words(layer: TextLayerConfig) -> str:
    """The layer in a sentence: its name, or its first words with no name, since
    several may hold the same number of clips."""
    if layer.name.strip():
        return text_layer_detail(layer)
    words = first_words(layer)
    return f'text "{words}"' if words else "text with no clips"


def current_text_clip(
    texts: TextLayersRuntime, layer: TextLayerConfig, t_sec: float
) -> TextClip | None:
    """The clip on show, which the layer's pages and box are about: the selected
    one, else the one at the playhead, else the nearest. None on a layer with no
    clips."""
    selected = texts.selected_text_clip
    if selected is not None and selected[0] == layer.id:
        for clip in layer.clips:
            if clip.start == selected[1]:
                return clip
    return nearest_text_clip(layer.clips, t_sec)


@dataclass(frozen=True)
class TextLayerLook:
    """A text clip's look on one level, as the rows of its layer's pages name it.

    ``body`` is the clip's words, under its title.
    """

    placement: CardPlacement
    animation: TextLayerAnimationConfig
    title_font: str
    title_font_size: int
    title_colour: tuple[int, int, int]
    title_background_colour: tuple[int, int, int] | None
    title_margin_bottom: int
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


def text_clip_look(clip: TextClip) -> TextLayerLook:
    look = clip.look
    title, text, background = look.title, look.text, look.background
    return TextLayerLook(
        placement=look.placement,
        animation=look.animation,
        title_font=title.font,
        title_font_size=title.font_size,
        title_colour=title.colour,
        title_background_colour=title.background_colour,
        title_margin_bottom=title.margin_bottom,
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


def with_look(clip: TextClip, look: TextLayerLook) -> TextClip:
    """*clip* with *look*. Its words and times stay."""
    current = clip.look
    changed = replace(
        current,
        placement=look.placement,
        animation=look.animation,
        title=replace(
            current.title,
            font=look.title_font,
            font_size=look.title_font_size,
            colour=look.title_colour,
            background_colour=look.title_background_colour,
            margin_bottom=look.title_margin_bottom,
        ),
        text=replace(
            current.text,
            font=look.body_font,
            font_size=look.body_font_size,
            colour=look.body_colour,
            background_colour=look.body_background_colour,
            align=look.align,
        ),
        background=replace(
            current.background,
            colour=look.background_colour,
            padding=look.background_padding,
            opacity=look.opacity_pct / 100.0,
            border=replace(
                current.background.border,
                colour=look.border_colour,
                width=look.border_width,
            ),
        ),
    )
    return replace(clip, look=changed)


def swap_text_layer(
    texts: TextLayersRuntime, layer: TextLayerConfig
) -> None:
    """Put *layer* in place of the one with its id. Nothing when that is gone."""
    for index, current in enumerate(texts.text_layers):
        if current.id == layer.id:
            texts.text_layers[index] = layer


def swap_text_clip(
    texts: TextLayersRuntime, layer: TextLayerConfig, clip: TextClip
) -> None:
    """Put *clip* in place of the one on *layer* with its start. Nothing when
    that is gone."""
    swap_text_layer(
        texts,
        replace(
            layer,
            clips=tuple(
                clip if other.start == clip.start else other for other in layer.clips
            ),
        ),
    )


def blank_text_layer(layer_id: str) -> TextLayerConfig:
    return new_text_layer(layer_id, DEFAULT_TEXT_LAYER_NAME, ())


def blank_text_clip() -> TextClip:
    """Stands for the clip on show where a layer has none."""
    return TextClip(0.0, 0.0, "", look=new_text_look())


def text_layer_or_blank(
    texts: TextLayersRuntime, layer_id: str
) -> TextLayerConfig:
    """The layer, or an empty default one for a row that outlives its layer
    by a frame, as when Undo takes it away under a held key."""
    return find_text_layer(texts, layer_id) or blank_text_layer(
        layer_id
    )


def text_layer_card_config(
    layer: TextLayerConfig, clip: TextClip | None, song_duration: float | None
) -> TextCardConfig:
    """What to measure the layer by: *clip*, or no words on an empty layer."""
    return text_clip_card_config(layer, clip or blank_text_clip(), song_duration)


def clip_words(clip: TextClip) -> str:
    """What names *clip* on one line: its title, if it has one, and its words."""
    parts = (clip.title, clip.text)
    return " · ".join(" ".join(part.split()) for part in parts if part.strip())


def held_text_clip(
    texts: TextLayersRuntime,
    layer: TextLayerConfig,
    t_sec: float,
    *,
    held: bool,
) -> TextClip | None:
    """The clip *layer* shows at *t_sec*, or its current one while *held*."""
    if held:
        return current_text_clip(texts, layer, t_sec)
    return text_clip_at(layer.clips, t_sec)


def text_layer_drawn(session: TuningSession, layer: TextLayerConfig) -> bool:
    """False for a layer that is off, and for every one in preset curation."""
    return render_sections_active(session) and layer.enabled
