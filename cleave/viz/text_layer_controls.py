"""Edits to text layers, and to the words, times, look, and place of their clips.

A layer is a frozen config, so every edit swaps it for a changed copy. An edit
to a look acts on the clip on show, and selects it. With several clips selected,
as every one on the layer is from its own Style, Placement, and Animation pages,
it acts on them all, on any layers, in one step. Clips, and which
layers there are in what order, go through undo. A layer's name, on/off,
and lock do not. A layer's lock refuses every edit to it here, and the
timeline's lock those to its clips, looks and all, each saying what to unlock.
"""

from __future__ import annotations

import itertools
import re
from collections.abc import Callable, Hashable, Mapping
from dataclasses import replace
from functools import partial
from typing import Any

from cleave.choice import step_choice
from cleave.config import TextCardConfig, TextLayerConfig
from cleave.config_schema.text_layers import (
    NEW_TEXT_CLIP_SEC,
    NEW_TEXT_CLIP_BODY,
    TEXT_ALIGNS,
    TEXT_ANIMATION_DURATION_MIN,
    TEXT_ANIMATION_EASINGS,
    TEXT_ANIMATION_TYPES,
    TEXT_SLIDE_DIRECTIONS,
    TextAlign,
    new_text_layer,
    new_text_look,
)
from cleave.layer_names import LAYER_NAME_MAX, clean_layer_name
from cleave.layer_order import text_layer_key
from cleave.placement import (
    ANY_SIZE,
    CardPlacement,
    Placement,
    card_box,
    card_in_box,
    card_moved_to,
    card_wrap_width,
    clamp_card_scale,
    clamp_card_wrap_width,
    clamp_placement,
)
from cleave.text_layers import (
    TextClip,
    TextClips,
    add_text_clip,
    clean_clip_text,
    clean_clip_title,
    fill_text_clip,
    lyric_lines,
    lyric_room,
    nearest_text_clip,
    set_text_clip_body,
    set_text_clip_title,
    text_clip_trim_limits,
    trim_text_clip,
)
from cleave.timeline import ClipEdge
from cleave.viz.card_placement import config_box_at_rest, config_size
from cleave.viz.clip_presets import row_lock_reason, text_clips_lock_reason
from cleave.viz.clip_selection import ClipKey, ClipSelection
from cleave.viz.edit_history import (
    TIMELINE_SCOPE,
    EditHistory,
    EditSnapshot,
    recording_layer_edit,
    text_layer_scope,
)
from cleave.viz.fonts import step_text_font
from cleave.viz.modal import ModalHost, TextAnswer, TextField
from cleave.viz.session import (
    TuningSession,
    add_text_layer_to_session,
    remove_text_layer_from_session,
)
from cleave.viz.strip_rows import keeping_focus_row
from cleave.viz.take_waits import EDIT_CLIPS, SELECT_CLIPS, waits_for_take
from cleave.viz.text_card_layout import missing_characters
from cleave.viz.text_items import (
    TextClipGroup,
    TextLayerLook,
    blank_text_clip,
    current_text_clip,
    find_text_layer,
    look_value,
    look_with,
    swap_text_clips,
    swap_text_layer,
    text_clip_group,
    text_clip_look,
    text_layer_card_config,
    text_layer_in_words,
    text_layer_or_blank,
    with_look,
)
from cleave.viz.timeline_clip_edits import (
    clip_selection_allowed,
    set_clip_selection,
    show_text_clip,
    toggle_clip_selected,
)

# How far an edge steps with no grid to step by.
_FREE_STEP_SEC = 0.1

StepTime = Callable[..., float]


def _free_step(t_sec: float, *, forward: bool, large: bool) -> float:
    step = _FREE_STEP_SEC * (10 if large else 1)
    return t_sec + step if forward else t_sec - step


# What each part of a look is called in an undo step.
_LOOK_NAMES = {
    "title_font": "title font",
    "title_font_size": "title font size",
    "title_colour": "title colour",
    "title_background_colour": "title background",
    "title_margin_bottom": "title margin",
    "body_font": "body font",
    "body_font_size": "body font size",
    "body_colour": "body colour",
    "body_background_colour": "body background",
    "align": "text align",
    "background_colour": "background colour",
    "background_padding": "background padding",
    "opacity_pct": "background opacity",
    "border_colour": "border colour",
    "border_width": "border width",
    "type": "text animation",
    "slide_direction": "slide direction",
    "duration": "animation duration",
    "easing": "animation easing",
}


def text_clip_placement_key(clips: frozenset[ClipKey]) -> tuple[Hashable, ...]:
    """Names the place of *clips*, by row and start. Its undo steps merge under
    this and what changed."""
    return ("text_placement", clips)


def _at_least(low: int) -> Callable[[float], int]:
    return lambda value: max(low, int(value))


# The numbers of a look, each with what keeps it in range.
_LOOK_NUMBERS: dict[str, Callable[[float], float]] = {
    "title_font_size": _at_least(1),
    "title_margin_bottom": _at_least(0),
    "body_font_size": _at_least(1),
    "background_padding": _at_least(0),
    "opacity_pct": lambda value: max(0, min(100, int(value))),
    "border_width": _at_least(0),
    "duration": lambda value: round(max(TEXT_ANIMATION_DURATION_MIN, value), 2),
}


def _step_align(current: TextAlign, delta: int) -> TextAlign:
    return TEXT_ALIGNS[(TEXT_ALIGNS.index(current) + delta) % len(TEXT_ALIGNS)]


# The choices of a look, each with how it steps.
_LOOK_CHOICES: dict[str, Callable[[Any, int], Any]] = {
    "title_font": lambda current, delta: step_text_font(current, delta=delta),
    "body_font": lambda current, delta: step_text_font(current, delta=delta),
    "align": _step_align,
    "type": partial(step_choice, TEXT_ANIMATION_TYPES),
    "slide_direction": partial(step_choice, TEXT_SLIDE_DIRECTIONS),
    "easing": partial(step_choice, TEXT_ANIMATION_EASINGS),
}


def can_hold_text(session: TuningSession) -> bool:
    """Whether any text layer is on, for Hold text on screen to hold."""
    return any(layer.enabled for layer in session.text.text_layers)


def end_empty_hold(session: TuningSession) -> None:
    """Stop holding text on screen once no text layer is on."""
    if not can_hold_text(session):
        session.hold_text = False


class TextColourPick:
    """A colour of a look being picked: one undo step from the first change to
    ``done``, however long that takes. None when it ends as it began."""

    def __init__(self, layer: TextLayerControls, field: str) -> None:
        self._layer = layer
        self._field = field
        # The state the step began from, while it is this pick's own.
        self._step: EditSnapshot | None = None
        # The clips it has changed, as they were.
        self._before: dict[ClipKey, TextClip] = {}

    def apply(self, colour: tuple[int, int, int] | None) -> None:
        history, group = self._layer.history, self._layer.group()
        if history is not None and not history.pending and group is not None:
            self._step = history.begin(
                f"Change {_LOOK_NAMES[self._field]}", scope=TIMELINE_SCOPE
            )
        if group is not None:
            for layer, clip in group.clips:
                self._before.setdefault((text_layer_key(layer.id), clip.start), clip)
        self._layer.set_colour(self._field, colour)

    def restore(self) -> None:
        """Give every clip back the colour it had."""
        self._layer.restore_colour(self._field, self._before)

    def done(self) -> None:
        history, step = self._layer.history, self._step
        self._step = None
        if history is not None and step is not None and history.holds(step):
            history.commit()


class TextLayerControls:
    """Edits to one text layer, and to the clips its pages edit. All are ignored
    once the layer is gone, and refused while a lock holds what they change."""

    def __init__(
        self,
        session: TuningSession,
        layer_id: str,
        duration_sec: float,
        history: EditHistory | None = None,
        *,
        now: Callable[[], float] = lambda: 0.0,
        step_time: StepTime = _free_step,
        on_notification: Callable[[str], None] | None = None,
    ) -> None:
        self.session = session
        self.key = text_layer_key(layer_id)
        self.layer_id = layer_id
        self.history = history
        self._duration_sec = duration_sec
        self._now = now
        self._step_time = step_time
        self._on_notification = on_notification

    def _refused(self, reason: str | None) -> bool:
        """Say *reason*, when a lock gives one. True when it does."""
        if reason is not None and self._on_notification is not None:
            self._on_notification(reason)
        return reason is not None

    def refused(self, what: str) -> bool:
        """Whether the layer's lock refuses *what*, such as "move it". Says so."""
        return self._refused(row_lock_reason(self.session, self.key, what))

    def clips_refused(self) -> bool:
        """Whether the timeline's lock or the layer's own holds its clips. Says
        which."""
        return self._refused(text_clips_lock_reason(self.session, (self.key,)))

    def _layer(self) -> TextLayerConfig:
        return text_layer_or_blank(self.session.text, self.layer_id)

    def group(self) -> TextClipGroup | None:
        """The clips an edit to a look or a place changes. None with no clips."""
        return text_clip_group(
            self.session, self._layer(), self._now(), self._duration_sec
        )

    def look(self) -> TextLayerLook:
        """The look the pages show, or that of a new clip on an empty layer."""
        group = self.group()
        return text_clip_look(blank_text_clip()) if group is None else group.look

    def mixed(self, field: str) -> bool:
        """Whether the clips an edit changes differ in *field* of their looks."""
        group = self.group()
        return group is not None and group.mixed(field)

    def show_clip(self) -> None:
        """Select the clip on show, so an edit stays with it as the song plays."""
        clip = self.clip()
        if clip is not None:
            show_text_clip(self.session, self.key, clip.start)

    def _change(
        self,
        label: str,
        merge: Callable[[frozenset[ClipKey]], Hashable] | None,
        change: Callable[[TextLayerConfig, TextClip], TextClip],
    ) -> None:
        """Run *change* over every clip the pages edit, as one undo step, and
        select the one on show. Refused whole when a lock holds any of them.
        Steps whose *merge* key is the same fold into one."""
        group = self.group()
        if group is None:
            return
        if self._refused(text_clips_lock_reason(self.session, group.rows)):
            return
        merge_key = None if merge is None else merge(group.keys)
        with recording_layer_edit(self.history, label, TIMELINE_SCOPE, merge_key):
            show_text_clip(self.session, self.key, group.lead.start)
            swap_text_clips(
                self.session.text,
                {
                    (text_layer_key(layer.id), clip.start): change(layer, clip)
                    for layer, clip in group.clips
                },
            )

    def _set(self, field: str, new: Callable[[Any], Any]) -> None:
        """Give *field* of each look what *new* makes of its value now. A run of
        changes to one field undoes as one step."""

        def change(_layer: TextLayerConfig, clip: TextClip) -> TextClip:
            look = text_clip_look(clip)
            value = new(look_value(look, field))
            return with_look(clip, look_with(look, field, value))

        self._change(
            f"Change {_LOOK_NAMES[field]}", lambda keys: ("text_look", keys, field), change
        )

    def _config(self) -> TextCardConfig:
        """How the clip on show draws, to measure it."""
        return text_layer_card_config(self._layer(), self.clip(), self._duration_sec)

    @property
    def enabled(self) -> bool:
        return self._layer().enabled

    def set_enabled(self, enabled: bool) -> None:
        if self.enabled == enabled or self.refused("turn it on or off"):
            return
        swap_text_layer(self.session.text, replace(self._layer(), enabled=enabled))
        if not enabled:
            end_empty_hold(self.session)

    def size(self) -> tuple[float, float]:
        """The width and height of the clip on show, as shares of the frame."""
        return config_size(self.session, self._config())

    def _place(
        self,
        label: str,
        part: Hashable | None,
        move: Callable[[TextClip, TextCardConfig], CardPlacement],
    ) -> None:
        """Put each clip where *move* says, given how it draws now, moved back
        if the text's centre would leave the frame."""

        def change(layer: TextLayerConfig, clip: TextClip) -> TextClip:
            config = text_layer_card_config(layer, clip, self._duration_sec)
            placement = move(clip, config)
            if placement == clip.look.placement:
                return clip
            size = config_size(self.session, config, placement)
            placed = card_in_box(placement, card_box(placement, *size))
            return replace(clip, look=replace(clip.look, placement=placed))

        self._change(
            label,
            None
            if part is None
            else lambda keys: (*text_clip_placement_key(keys), part),
            change,
        )

    def box(self) -> Placement:
        """The box at rest of the clip on show."""
        return config_box_at_rest(self.session, self._config())

    def _set_placement(self, field: str, new: Callable[[float], float]) -> None:
        """Give x, y, scale, or wrap width of each clip what *new* makes of it."""

        def moved(clip: TextClip, config: TextCardConfig) -> CardPlacement:
            box = config_box_at_rest(self.session, config)
            box = replace(box, **{field: new(getattr(box, field))})
            return card_moved_to(clip.look.placement, clamp_placement(box, ANY_SIZE))

        def scaled(clip: TextClip, _config: TextCardConfig) -> CardPlacement:
            placement = clip.look.placement
            return replace(placement, scale=clamp_card_scale(new(placement.scale)))

        def widened(clip: TextClip, config: TextCardConfig) -> CardPlacement:
            placement = clip.look.placement
            if not placement.wrap:
                return placement
            width = new(
                card_wrap_width(placement, config_size(self.session, config)[0])
            )
            return replace(placement, wrap_width=clamp_card_wrap_width(width))

        if field in ("x", "y"):
            self._place("Move text", "position", moved)
        elif field == "scale":
            self._place("Resize text", "size", scaled)
        else:
            self._place("Resize text", "size", widened)

    def set_number(self, field: str, value: float) -> None:
        """Set a number of every look: one of its own, the middle of the text
        (``x``, ``y``), or its ``scale`` or ``wrap_width``, as shares. The last
        does nothing to a clip that does not wrap."""
        self._change_number(field, lambda _now: value)

    def step_number(self, field: str, delta: float) -> None:
        """Move a number of every look by *delta*, each within its range."""
        self._change_number(field, lambda now: now + delta)

    def _change_number(self, field: str, new: Callable[[float], float]) -> None:
        in_range = _LOOK_NUMBERS.get(field)
        if in_range is None:
            self._set_placement(field, new)
        else:
            self._set(field, lambda now: in_range(new(now)))

    def step_option(self, field: str, delta: int) -> None:
        """Give every look the choice *delta* from the one shown."""
        chosen = _LOOK_CHOICES[field](look_value(self.look(), field), delta)
        self._set(field, lambda _now: chosen)

    def set_colour(self, field: str, colour: tuple[int, int, int] | None) -> None:
        """Set the colour *field* of every look, such as ``border_colour``."""
        self._set(field, lambda _now: colour)

    def restore_colour(self, field: str, before: Mapping[ClipKey, TextClip]) -> None:
        """Give each clip the colour *field* it has in *before*."""

        def change(layer: TextLayerConfig, clip: TextClip) -> TextClip:
            was = before.get((text_layer_key(layer.id), clip.start))
            if was is None:
                return clip
            colour = look_value(text_clip_look(was), field)
            return with_look(clip, look_with(text_clip_look(clip), field, colour))

        self._change(f"Change {_LOOK_NAMES[field]}", None, change)

    def set_wrap(self, on: bool) -> None:
        """Hold the text to its wrap width, or let it fit its longest line and
        keep the width for next time."""

        def wrapped(clip: TextClip, config: TextCardConfig) -> CardPlacement:
            placement = clip.look.placement
            if on == placement.wrap:
                return placement
            width = card_wrap_width(placement, config_size(self.session, config)[0])
            return replace(placement, wrap=on, wrap_width=width)

        self._place("Wrap text", None, wrapped)

    def clip(self) -> TextClip | None:
        """The clip the layer's pages show. None on a layer with no clips."""
        return current_text_clip(self.session, self._layer(), self._now())

    def clips(self) -> TextClips:
        return self._layer().clips

    def set_clip_body(self, clip: TextClip, body: str) -> None:
        """Change the body of *clip*, unless it has gone since it was read."""
        clips = self._layer().clips
        if clip in clips:
            self._edit_clips(
                "Edit body", set_text_clip_body(clips, clip, body), clip.start
            )

    def set_clip_title(self, clip: TextClip, title: str) -> None:
        """Change the title of *clip*, unless it has gone since it was read."""
        clips = self._layer().clips
        if clip in clips:
            self._edit_clips(
                "Edit title", set_text_clip_title(clips, clip, title), clip.start
            )

    def set_clip_words(self, clip: TextClip, title: str, body: str) -> None:
        """Change the title and body of *clip* in one step, unless it has gone."""
        clips = self._layer().clips
        if clip in clips:
            index = clips.index(clip)
            clips = set_text_clip_title(clips, clip, title)
            clips = set_text_clip_body(clips, clips[index], body)
            self._edit_clips("Edit text", clips, clip.start)

    def fill_clip(self, clip: TextClip, lines: tuple[str, ...]) -> None:
        """Put a clip for each of *lines* in place of *clip*, and select them
        all. Nothing when it has gone, or has no room for them."""
        clips = self._layer().clips
        if clip not in clips or self.clips_refused():
            return
        filled = fill_text_clip(clips, clip, lines)
        if filled == clips:
            return
        first = clips.index(clip)
        new = filled[first : first + len(lines)]
        with recording_layer_edit(self.history, "Fill with lyrics", TIMELINE_SCOPE):
            swap_text_layer(self.session.text, replace(self._layer(), clips=filled))
            set_clip_selection(
                self.session,
                ClipSelection.of(
                    ((self.key, line.start) for line in new), (self.key, clip.start)
                ),
            )

    def edge(self, edge: ClipEdge) -> float:
        clip = self.clip()
        if clip is None:
            return 0.0
        return clip.start if edge == "start" else clip.end

    def trim_limits(self, edge: ClipEdge) -> tuple[float, float] | None:
        clip = self.clip()
        if clip is None:
            return None
        clips = self._layer().clips
        return text_clip_trim_limits(clips, clip, edge, self._duration_sec)

    def trim_to(self, edge: ClipEdge, t_sec: float) -> None:
        """Start or end the current clip at *t_sec*, stopping at its neighbours."""
        clip = self.clip()
        if clip is None:
            return
        clips = self._layer().clips
        index = clips.index(clip)
        trimmed = trim_text_clip(clips, clip, edge, t_sec, self._duration_sec)
        self._edit_clips(
            "Trim text clip",
            trimmed,
            trimmed[index].start,
            part=("trim", edge),
            moved_from=clip.start,
        )

    def step_edge(self, edge: ClipEdge, *, forward: bool, large: bool) -> None:
        self.trim_to(
            edge, self._step_time(self.edge(edge), forward=forward, large=large)
        )

    def _edit_clips(
        self,
        label: str,
        clips: TextClips,
        selected_start: float,
        *,
        part: tuple[str, ...] | None = None,
        moved_from: float | None = None,
    ) -> None:
        """Swap in *clips*, and select the one that starts at *selected_start*,
        which started at *moved_from* if that is given."""
        if self.clips_refused():
            return
        timeline = self.session.timeline
        merge_key = None if part is None else ("text_clip", self.layer_id, *part)
        with recording_layer_edit(self.history, label, TIMELINE_SCOPE, merge_key):
            swap_text_layer(self.session.text, replace(self._layer(), clips=clips))
            if moved_from is not None:
                timeline.clip_selection = timeline.clip_selection.remapped(
                    self.key, {moved_from: selected_start}
                )
            show_text_clip(self.session, self.key, selected_start)


def _clip_fields(
    title: str, body: str, *, heading: str | None = None
) -> tuple[TextField, TextField]:
    """The fields of a dialog for a clip's text, under *heading* if any. Each
    is optional, since a clip needs only one of the two."""
    return (
        TextField(
            "title",
            title,
            single_line="\n" not in title,
            optional=True,
            heading=heading,
        ),
        TextField("body", body, optional=True, tip="Shift+Enter for a new line"),
    )


_TITLE_FIELD, _BODY_FIELD = 0, 1


def _clip_words_error(title: str, body: str) -> str | None:
    """Why a clip cannot have this title and body. It may leave out one of the
    two."""
    if title.strip() or body.strip():
        return None
    return "Type a title, a body, or both"


_LYRICS_BOX_LINES = 14


def fill_refusal(clip: TextClip, *, several: bool) -> str | None:
    """Why *clip* cannot be filled with lyrics, or None when it can."""
    if several:
        return "Select one clip to fill with lyrics"
    if lyric_room(clip) < 1:
        return "Make the clip at least 1 second long to fill it with lyrics"
    return None


def _lyrics_error(clip: TextClip, text: str) -> str | None:
    """Why *clip* cannot be filled with the lines of *text*."""
    count, room = len(lyric_lines(text)), lyric_room(clip)
    if count == 0:
        return "Type or paste at least one line"
    if count > room:
        lines = "1 line" if room == 1 else f"{room} lines"
        return (
            f"{count} lines, but this clip has room for {lines}. "
            "Use fewer lines or a longer clip."
        )
    return None


def _lyrics_info(clip: TextClip, text: str) -> str:
    """What filling *clip* with *text* will do, for under the text box."""
    lines = lyric_lines(text)
    error = _lyrics_error(clip, text)
    if error is not None:
        return error
    each = (clip.end - clip.start) / len(lines)
    info = f"1 line, {each:.1f} seconds"
    if len(lines) > 1:
        info = f"{len(lines)} lines, {each:.1f} seconds each"
    missing = missing_characters("".join(lines), clip.look.body.font)
    if missing:
        characters = "1 character is" if len(missing) == 1 else f"{len(missing)} characters are"
        info += f"\n{characters} missing from the clip's font, and will show as boxes."
    return info


def _new_layer_error(name: str, title: str, body: str) -> str | None:
    """Why a new layer cannot have this name, title, and body."""
    if not name.strip():
        return "Type a layer name"
    return _clip_words_error(title, body)


def clip_title_error(clip: TextClip, title: str) -> str | None:
    """Why *clip* cannot have this title. It needs one when it has no body."""
    if title.strip() or clip.body.strip():
        return None
    return "Type a title, since this clip has no body"


class TextLayersControls:
    """Adds, names, and removes text layers, and asks for their words.
    ``LayerRowControls`` moves them."""

    def __init__(
        self,
        session: TuningSession,
        duration_sec: float,
        history: EditHistory | None = None,
        *,
        now: Callable[[], float] = lambda: 0.0,
        step_time: StepTime = _free_step,
        modal: ModalHost | None = None,
        on_open: Callable[[str], None] | None = None,
        on_removed: Callable[[str, str | None], None] | None = None,
        on_notification: Callable[[str], None] | None = None,
        before_change: Callable[[], None] = lambda: None,
    ) -> None:
        """``before_change`` runs before a layer comes or goes, so a move under
        way is confirmed first. ``on_open`` shows a layer's page, with its first clip focused.
        ``on_removed`` runs after a delete with the layer's id and that of the
        layer now nearest, or None when it was the last."""
        self.session = session
        self._duration_sec = duration_sec
        self._history = history
        self._now = now
        self._step_time = step_time
        self._modal = modal
        self._on_open = on_open
        self._on_removed = on_removed
        self._on_notification = on_notification
        self._last_number = 0
        self._before_change = before_change

    @property
    def _layers(self) -> list[TextLayerConfig]:
        return self.session.text.text_layers

    def layer(self, layer_id: str) -> TextLayerControls:
        return TextLayerControls(
            self.session,
            layer_id,
            self._duration_sec,
            self._history,
            now=self._now,
            step_time=self._step_time,
            on_notification=self._on_notification,
        )

    def select_all_clips(self, layer_id: str) -> None:
        """Select every clip on the layer, and no other. The one on show stays."""
        layer = self.layer(layer_id)
        shown = layer.clip()
        if shown is None or not clip_selection_allowed(self.session):
            return
        set_clip_selection(
            self.session,
            ClipSelection.of(
                ((layer.key, clip.start) for clip in layer.clips()),
                (layer.key, shown.start),
            ),
        )

    def toggle_clip(self, layer_id: str, index: int) -> None:
        """Select the layer's clip at *index* too, or take it out. One of them
        always stays selected, since the pages are about some clip."""
        layer = self.layer(layer_id)
        shown, clips = layer.clip(), layer.clips()
        if shown is None or index >= len(clips):
            return
        if waits_for_take(self.session, SELECT_CLIPS, self._on_notification):
            return
        start = clips[index].start
        # The clip at the playhead reads as selected before it is.
        if not self.session.timeline.clip_selection.on_slot(layer.key):
            show_text_clip(self.session, layer.key, shown.start)
        if self.session.timeline.clip_selection.on_slot(layer.key) == (start,):
            if self._on_notification is not None:
                self._on_notification("Select another clip before deselecting this one")
            return
        toggle_clip_selected(self.session, layer.key, start)

    def toggle_locked(self, layer_id: str) -> None:
        """Lock or unlock the layer. Not an undo step."""
        layer = find_text_layer(self.session.text, layer_id)
        if layer is not None:
            swap_text_layer(self.session.text, replace(layer, locked=not layer.locked))

    def set_hold(self, on: bool) -> None:
        """Hold every text layer that is on at rest on the preview, whatever
        the playhead, or let them go. A view of the editor alone: it is not
        saved, no lock stops it, and it says why when there is none to hold."""
        if on and not can_hold_text(self.session):
            if self._on_notification is not None:
                self._on_notification("Turn on a text layer to hold it on screen")
            return
        self.session.hold_text = on

    def toggle_hold(self) -> None:
        self.set_hold(not self.session.hold_text)

    def prompt_add(self) -> None:
        """Ask for the name of a new text layer and the title, body, or both of
        its first clip, then add it where the playhead is now. The dialog opens
        on the body, with a free name filled in. Its headings set the layer apart
        from the clip, since a layer can hold many. Nothing is added until it
        is confirmed."""
        if self._modal is None:
            return
        at = self._now()

        def add(answer: TextAnswer) -> None:
            name, title, body = answer
            self.add(body, title, name=name, at=at)

        self._modal.prompt_text_fields(
            "Add text layer",
            (
                TextField(
                    "layer name",
                    self._new_name(),
                    single_line=True,
                    max_length=LAYER_NAME_MAX,
                    heading="Layer details",
                ),
                *_clip_fields("", "", heading="First text clip"),
            ),
            add,
            validate=lambda answer: _new_layer_error(*answer),
            start=1 + _BODY_FIELD,
            select_all=True,
        )

    def add(
        self,
        body: str = NEW_TEXT_CLIP_BODY,
        title: str = "",
        *,
        name: str = "",
        at: float | None = None,
    ) -> None:
        """Add a layer with one clip at *at*, by default the playhead."""
        # Moved back near the end of the song, so the clip keeps its length.
        latest = max(0.0, self._duration_sec - NEW_TEXT_CLIP_SEC)
        start_sec = round(max(0.0, min(self._now() if at is None else at, latest)), 3)
        clip = TextClip(
            start_sec,
            start_sec + NEW_TEXT_CLIP_SEC,
            clean_clip_text(body),
            clean_clip_title(title),
            look=new_text_look(),
        )
        clips = add_text_clip((), clip, self._duration_sec)
        layer = new_text_layer(self._new_id(), clean_layer_name(name), clips)
        self._insert("Add text layer", layer)

    def duplicate(self, layer_id: str) -> None:
        """Add a copy of the layer right after it, unlocked."""
        layer = find_text_layer(self.session.text, layer_id)
        if layer is None:
            return
        copy = replace(
            layer, id=self._new_id(), name=self._free_name(layer.name), locked=False
        )
        self._insert("Duplicate text", copy, behind=text_layer_key(layer_id))

    def prompt_delete(self, layer_id: str) -> None:
        """Ask, then delete the layer."""
        layer = find_text_layer(self.session.text, layer_id)
        if layer is None or self._modal is None:
            return
        if self.layer(layer_id).refused("delete it"):
            return
        self._modal.prompt_confirm(
            f"Delete {text_layer_in_words(layer)}?",
            "Delete text layer",
            lambda: self.delete(layer_id),
            body="Its clips and settings are removed.",
            destructive=True,
        )

    def delete(self, layer_id: str) -> None:
        """Remove the layer."""
        layer = find_text_layer(self.session.text, layer_id)
        if layer is None or self.layer(layer_id).refused("delete it"):
            return
        self._before_change()
        self._note_ids()
        index = self._layers.index(layer)
        timeline = self.session.timeline
        with (
            keeping_focus_row(self.session),
            recording_layer_edit(self._history, "Delete text layer", text_layer_scope(layer_id)),
        ):
            remove_text_layer_from_session(self.session, layer)
            timeline.clip_selection = timeline.clip_selection.without_slot(
                text_layer_key(layer_id)
            )
        end_empty_hold(self.session)
        if self._on_removed is not None:
            nearest = min(index, len(self._layers) - 1)
            self._on_removed(
                layer_id, None if nearest < 0 else self._layers[nearest].id
            )
        if self._on_notification is not None:
            self._on_notification(f"Deleted {text_layer_in_words(layer)}")

    def rename(self, layer_id: str, name: str) -> None:
        """Name the layer, or leave it with no name when *name* is blank."""
        layer = find_text_layer(self.session.text, layer_id)
        if layer is None or name == layer.name:
            return
        name = clean_layer_name(name)
        if name == layer.name:
            return
        if not self.layer(layer_id).refused("rename it"):
            swap_text_layer(self.session.text, replace(layer, name=name))

    def prompt_rename(self, layer_id: str) -> None:
        layer = find_text_layer(self.session.text, layer_id)
        if layer is None or self._modal is None:
            return
        if self.layer(layer_id).refused("rename it"):
            return
        self._modal.prompt_text(
            cta="Rename text",
            initial=layer.name,
            on_confirm=lambda name: self.rename(layer_id, name),
            single_line=True,
            select_all=True,
            max_length=LAYER_NAME_MAX,
        )

    def prompt_clip_text(self, layer_id: str, *, new: bool = False) -> None:
        """Edit the title and body of the layer's current clip. Either may be
        left empty, but not both. It opens on the body, or on the title of a
        clip with only that. A *new* clip starts with both empty, so its sample
        body does not stay under a title."""
        layer = self.layer(layer_id)
        clip = layer.clip()
        if clip is None or self._modal is None or layer.clips_refused():
            return
        title, body = ("", "") if new else (clip.title, clip.body)
        self._modal.prompt_text_fields(
            "Edit text",
            _clip_fields(title, body),
            lambda answer: layer.set_clip_words(clip, *answer),
            validate=lambda answer: _clip_words_error(*answer),
            start=_TITLE_FIELD if title and not body else _BODY_FIELD,
        )

    def prompt_fill(self, layer_id: str) -> None:
        """Ask for lyrics, and turn the layer's current clip into a clip for
        each line. The box starts with the clip's own body, so one that holds
        several lines already can be split as it is."""
        layer = self.layer(layer_id)
        clip = layer.clip()
        if clip is None or self._modal is None or layer.clips_refused():
            return
        if waits_for_take(self.session, EDIT_CLIPS, self._on_notification):
            return
        group = layer.group()
        several = group is not None and group.multiple
        refusal = fill_refusal(clip, several=several)
        if refusal is not None:
            if self._on_notification is not None:
                self._on_notification(refusal)
            return
        body = (
            "Type or paste the words, one line for each clip. The lines share "
            "this clip's time equally and keep its look. Blank lines and "
            "headings such as [Chorus] are skipped."
        )
        if clip.title:
            body += " The clip's title is removed."
        self._modal.prompt_text_fields(
            "Fill with lyrics",
            (
                TextField(
                    "lyrics",
                    "" if clip.body == NEW_TEXT_CLIP_BODY else clip.body,
                    tip="Shift+Enter for a new line",
                    box_lines=_LYRICS_BOX_LINES,
                ),
            ),
            lambda answer: layer.fill_clip(clip, lyric_lines(answer[0])),
            validate=lambda answer: _lyrics_error(clip, answer[0]),
            select_all=True,
            body=body,
            info=lambda answer: _lyrics_info(clip, answer[0]),
        )

    def index_of(self, layer_id: str) -> int | None:
        order = [layer.id for layer in self._layers]
        return order.index(layer_id) if layer_id in order else None

    def _insert(
        self, label: str, layer: TextLayerConfig, *, behind: str | None = None
    ) -> None:
        """Add *layer* just behind the layer the key *behind* names, or by
        default just above the Post-FX line."""
        self._before_change()
        with (
            keeping_focus_row(self.session),
            recording_layer_edit(self._history, label, text_layer_scope(layer.id)),
        ):
            add_text_layer_to_session(self.session, layer, behind=behind)
            clip = nearest_text_clip(layer.clips, self._now())
            if clip is not None:
                show_text_clip(self.session, text_layer_key(layer.id), clip.start)
        if self._on_open is not None:
            self._on_open(layer.id)

    def _note_ids(self) -> None:
        for layer in self._layers:
            match = re.fullmatch(r"text_(\d+)", layer.id)
            if match:
                self._last_number = max(self._last_number, int(match[1]))

    def _new_id(self) -> str:
        """An id no layer has had since the project opened, since undo can
        bring a deleted one back."""
        self._note_ids()
        self._last_number += 1
        return f"text_{self._last_number}"

    def _new_name(self) -> str:
        """``Text 1``, or the first number after it that no layer's name has,
        in any case."""
        taken = {layer.name.casefold() for layer in self._layers}
        return next(
            name
            for name in (f"Text {number}" for number in itertools.count(1))
            if name.casefold() not in taken
        )

    def _free_name(self, name: str) -> str:
        """*name*, with the next free number after it when it is taken, and cut
        short to fit one. No name stays no name."""
        taken = {layer.name for layer in self._layers}
        if not name or name not in taken:
            return name
        stem = re.sub(r"\s+\d+$", "", name)
        for number in itertools.count(2):
            ending = f" {number}"
            numbered = stem[: LAYER_NAME_MAX - len(ending)].rstrip() + ending
            if numbered not in taken:
                return numbered
        raise AssertionError("unreachable")
