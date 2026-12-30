"""Text layers as the rest of the editor names and reads them.

A text layer is named by a key, ``text_layer:<id>``. Inspector rows, navigator
pages, strip rows, undo steps, and the box on the preview all use it.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from functools import cached_property
from typing import Any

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
from cleave.layer_names import STRIP_TEXT_TAG, TEXT_TAG, shown_layer_name
from cleave.placement import CardPlacement, Placement
from cleave.text_layers import TextClip, nearest_text_clip, text_clip_at
from cleave.viz.clip_selection import ClipKey
from cleave.viz.editor_mode_controls import render_sections_active
from cleave.viz.session import TextLayersRuntime, TuningSession
from cleave.viz.text_card_layout import card_rest_box
from cleave.viz.text_cards import text_clip_card_config

_TEXT_LAYER_PREFIX = "text_layer:"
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
    clips an unnamed one holds."""
    name = shown_layer_name(layer.name)
    if name:
        return name
    count = len(layer.clips)
    if count == 0:
        return "no clips"
    return "1 clip" if count == 1 else f"{count} clips"


def text_layer_label(layer: TextLayerConfig) -> str:
    """The layer's label wherever layers are listed but the strip, and in
    breadcrumbs: ``TXT: Chorus``, or ``TXT: 3 clips`` with no name."""
    return f"{TEXT_TAG}: {text_layer_detail(layer)}"


def strip_text_label(layer: TextLayerConfig) -> str:
    """The label on the timeline strip: ``T: Chorus``."""
    return f"{STRIP_TEXT_TAG}: {text_layer_detail(layer)}"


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
    session: TuningSession, layer: TextLayerConfig, t_sec: float
) -> TextClip | None:
    """The clip on show, which the layer's pages and box are about: the one
    selected last, else the one at the playhead, else the nearest. While the
    one selected last is on another layer, only this layer's selected clips
    count, if it has any. None on a layer with no clips."""
    selected = session.text.selected_text_clip
    if selected is not None and selected[0] == layer.id:
        for clip in layer.clips:
            if clip.start == selected[1]:
                return clip
    starts = session.timeline.clip_selection.on_slot(text_layer_key(layer.id))
    chosen = [clip for clip in layer.clips if clip.start in starts]
    return nearest_text_clip(chosen or layer.clips, t_sec)


@dataclass(frozen=True)
class TextLayerLook:
    """A text clip's look on one level, as the rows of its layer's pages name it.

    ``body`` is the text under the title.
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
    title, body, background = look.title, look.body, look.background
    return TextLayerLook(
        placement=look.placement,
        animation=look.animation,
        title_font=title.font,
        title_font_size=title.font_size,
        title_colour=title.colour,
        title_background_colour=title.background_colour,
        title_margin_bottom=title.margin_bottom,
        body_font=body.font,
        body_font_size=body.font_size,
        body_colour=body.colour,
        body_background_colour=body.background_colour,
        align=body.align,
        background_colour=background.colour,
        background_padding=background.padding,
        opacity_pct=int(round(background.opacity * 100)),
        border_colour=background.border.colour,
        border_width=background.border.width,
    )


# The parts of a look that are its animation's.
_ANIMATION_FIELDS = frozenset({"type", "slide_direction", "duration", "easing"})


def look_value(look: TextLayerLook, field: str) -> Any:
    """The part *field* of *look*, one of its own or of its animation."""
    return getattr(look.animation if field in _ANIMATION_FIELDS else look, field)


def look_with(look: TextLayerLook, field: str, value: Any) -> TextLayerLook:
    if field in _ANIMATION_FIELDS:
        return replace(look, animation=replace(look.animation, **{field: value}))
    return replace(look, **{field: value})


def with_look(clip: TextClip, look: TextLayerLook) -> TextClip:
    """*clip* with *look*. Its text and times stay."""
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
        body=replace(
            current.body,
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


def swap_text_clips(
    texts: TextLayersRuntime, clips: Mapping[ClipKey, TextClip]
) -> None:
    """Put each of *clips* in place of the one its key names, by row and start.
    Nothing for one that is gone."""
    rows = {row for row, _ in clips}
    for index, layer in enumerate(texts.text_layers):
        row = text_layer_key(layer.id)
        if row in rows:
            texts.text_layers[index] = replace(
                layer,
                clips=tuple(clips.get((row, clip.start), clip) for clip in layer.clips),
            )


def selected_text_clips(
    session: TuningSession, key: str
) -> list[tuple[TextLayerConfig, TextClip]]:
    """The selected text clips, on any layers and in time order, when one is on
    the layer *key*."""
    selection = session.timeline.clip_selection
    if not selection.on_slot(key):
        return []
    found = [
        (layer, clip)
        for layer in session.text.text_layers
        for clip in layer.clips
        if selection.contains(text_layer_key(layer.id), clip.start)
    ]
    return sorted(found, key=lambda item: (item[1].start, item[0].id))


@dataclass(frozen=True)
class TextClipGroup:
    """The clips an edit on a layer's pages changes: the one on show, with every
    other selected clip when it is one of several."""

    # The one on show. Choices step from its value.
    lead: TextClip
    clips: tuple[tuple[TextLayerConfig, TextClip], ...]
    song_duration: float

    @property
    def multiple(self) -> bool:
        return len(self.clips) > 1

    @cached_property
    def keys(self) -> frozenset[ClipKey]:
        return frozenset(
            (text_layer_key(layer.id), clip.start) for layer, clip in self.clips
        )

    @property
    def rows(self) -> frozenset[str]:
        return frozenset(row for row, _ in self.keys)

    @property
    def has_title(self) -> bool:
        """Whether any of them has a title, whose style then shows."""
        return any(clip.title for _, clip in self.clips)

    @property
    def has_body(self) -> bool:
        """Whether any of them has a body, whose style then shows."""
        return any(clip.body for _, clip in self.clips)

    @property
    def has_title_gap(self) -> bool:
        """Whether any of them has a body under a title, with a gap between."""
        return any(_has_title_gap(clip) for _, clip in self.clips)

    @property
    def animates(self) -> bool:
        """Whether any of them has a transition, whose speed can then be set."""
        return any(_animates(clip) for _, clip in self.clips)

    @property
    def slides(self) -> bool:
        """Whether any of them comes from a side, which can then be set."""
        return any(_slides(clip) for _, clip in self.clips)

    @property
    def wraps(self) -> bool:
        return any(clip.look.placement.wrap for _, clip in self.clips)

    @property
    def mixed_wrap(self) -> bool:
        return len({clip.look.placement.wrap for _, clip in self.clips}) > 1

    @cached_property
    def look(self) -> TextLayerLook:
        """The lead's look. What does not show on it, as the title's style on a
        clip with no title, comes from the first clip where it does."""
        look = text_clip_look(self.lead)
        for fields, shown in (
            (_TITLE_FIELDS, self._first(lambda clip: bool(clip.title))),
            (_BODY_FIELDS, self._first(lambda clip: bool(clip.body))),
            (("title_margin_bottom",), self._first(_has_title_gap)),
            (_SPEED_FIELDS, self._first(_animates)),
            (("slide_direction",), self._first(_slides)),
        ):
            if shown is not None:
                style = text_clip_look(shown)
                for name in fields:
                    look = look_with(look, name, look_value(style, name))
        return look

    def _first(self, shows: Callable[[TextClip], bool]) -> TextClip | None:
        """The first clip that *shows*, or None when the lead does, or none."""
        if shows(self.lead):
            return None
        return next((clip for _, clip in self.clips if shows(clip)), None)

    @cached_property
    def _looks(self) -> tuple[tuple[TextClip, TextLayerLook], ...]:
        return tuple((clip, text_clip_look(clip)) for _, clip in self.clips)

    def mixed(self, field: str) -> bool:
        """Whether the clips that show *field* of a look differ in it."""
        if not self.multiple:
            return False
        values = (
            look_value(look, field)
            for clip, look in self._looks
            if _shows_field(clip, field)
        )
        first = next(values, None)
        return any(value != first for value in values)

    @cached_property
    def _boxes(self) -> dict[tuple[int, int], tuple[Placement, ...]]:
        return {}

    def boxes(self, width: int, height: int) -> tuple[Placement, ...]:
        """Where each clip sits at rest on a frame of this size."""
        if (width, height) not in self._boxes:
            self._boxes[width, height] = tuple(
                card_rest_box(
                    text_clip_card_config(layer, clip, self.song_duration),
                    width,
                    height,
                )
                for layer, clip in self.clips
            )
        return self._boxes[width, height]


# The parts of a look that show only on a clip with a title.
_TITLE_FIELDS = frozenset(
    {
        "title_font",
        "title_font_size",
        "title_colour",
        "title_background_colour",
    }
)
# The parts that show only on a clip with a body. ``align`` is not one: it lines
# up a title too.
_BODY_FIELDS = frozenset(
    {
        "body_font",
        "body_font_size",
        "body_colour",
        "body_background_colour",
    }
)

# The parts that show only on a clip with a transition.
_SPEED_FIELDS = frozenset({"duration", "easing"})


def _shows_field(clip: TextClip, field: str) -> bool:
    """Whether *field* of a look makes a difference on *clip*."""
    if field in _TITLE_FIELDS:
        return bool(clip.title)
    if field in _BODY_FIELDS:
        return bool(clip.body)
    if field == "title_margin_bottom":
        return _has_title_gap(clip)
    if field in _SPEED_FIELDS:
        return _animates(clip)
    return field != "slide_direction" or _slides(clip)


def _has_title_gap(clip: TextClip) -> bool:
    return bool(clip.title and clip.body)


def _animates(clip: TextClip) -> bool:
    return clip.look.animation.type != "none"


def _slides(clip: TextClip) -> bool:
    return clip.look.animation.type not in ("none", "fade")


def text_clip_group(
    session: TuningSession,
    layer: TextLayerConfig,
    t_sec: float,
    song_duration: float,
) -> TextClipGroup | None:
    """What an edit on *layer*'s pages changes. None on a layer with no clips."""
    lead = current_text_clip(session, layer, t_sec)
    if lead is None:
        return None
    key = text_layer_key(layer.id)
    clips = [(layer, lead)]
    # An edit made during a take can show a clip that is not selected.
    if session.timeline.clip_selection.contains(key, lead.start):
        clips = selected_text_clips(session, key)
    return TextClipGroup(lead, tuple(clips), song_duration)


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
    """What names *clip* on one line: its title and its body, whichever it has."""
    parts = (clip.title, clip.body)
    return " · ".join(" ".join(part.split()) for part in parts if part.strip())


def held_text_clip(
    session: TuningSession,
    layer: TextLayerConfig,
    t_sec: float,
    *,
    held: bool,
) -> TextClip | None:
    """The clip *layer* shows at *t_sec*, or its current one while *held*."""
    if held:
        return current_text_clip(session, layer, t_sec)
    return text_clip_at(layer.clips, t_sec)


def text_layer_drawn(session: TuningSession, layer: TextLayerConfig) -> bool:
    """False for a layer that is off, and for every one in preset curation."""
    return render_sections_active(session) and layer.enabled
