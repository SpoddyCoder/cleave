"""Edits to text layers, and to the words, times, look, and place of their clips.

A layer is a frozen config, so every edit swaps it for a changed copy. An edit
to a clip acts on the one the layer's pages show, and selects it. Clips, and
which layers there are in what order, go through undo. A layer's name, on/off,
and lock do not. A layer's lock refuses every edit to it here, and the
timeline's lock those to its clips, looks and all, each saying what to unlock.
"""

from __future__ import annotations

import itertools
import re
from collections.abc import Callable, Hashable, Sequence
from contextlib import AbstractContextManager, nullcontext
from dataclasses import replace
from typing import Any

from cleave.choice import step_choice
from cleave.config import TextCardConfig, TextLayerConfig
from cleave.config_schema.text_layers import (
    NEW_TEXT_CLIP_SEC,
    NEW_TEXT_CLIP_TEXT,
    TEXT_ANIMATION_DURATION_MIN,
    TEXT_ANIMATION_EASINGS,
    TEXT_ANIMATION_TYPES,
    TEXT_LAYER_NAME_MAX,
    TEXT_SLIDE_DIRECTIONS,
    TextAlign,
    new_text_layer,
    new_text_look,
)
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
    nearest_text_clip,
    set_text_clip_text,
    set_text_clip_title,
    text_clip_trim_limits,
    trim_text_clip,
)
from cleave.timeline import ClipEdge
from cleave.viz.card_placement import config_box_at_rest, config_size
from cleave.viz.clip_presets import row_lock_reason, text_clips_lock_reason
from cleave.viz.edit_history import (
    TIMELINE_SCOPE,
    EditHistory,
    EditScope,
    EditSnapshot,
    text_layer_scope,
)
from cleave.viz.fonts import step_text_font
from cleave.viz.modal import ModalHost, TextAnswer, TextField
from cleave.viz.session import TuningSession
from cleave.viz.strip_rows import keeping_focus_row
from cleave.viz.text_items import (
    TextLayerLook,
    blank_text_clip,
    current_text_clip,
    find_text_layer,
    swap_text_clip,
    swap_text_layer,
    text_clip_look,
    text_layer_card_config,
    text_layer_in_words,
    text_layer_key,
    text_layer_or_blank,
    with_look,
)
from cleave.viz.timeline_clip_edits import show_text_clip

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
    "body_font": "text font",
    "body_font_size": "text font size",
    "body_colour": "text colour",
    "body_background_colour": "text background",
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


def text_clip_placement_key(layer_id: str, start: float) -> tuple[Hashable, ...]:
    """Names the place of the clip that starts at *start*. Its undo steps merge
    under this and what changed."""
    return ("text_placement", layer_id, start)


def can_hold_text(session: TuningSession) -> bool:
    """Whether any text layer is on, for Hold text on screen to hold."""
    return any(layer.enabled for layer in session.text.text_layers)


def end_empty_hold(session: TuningSession) -> None:
    """Stop holding text on screen once no text layer is on."""
    if not can_hold_text(session):
        session.hold_text = False


def recording_text(
    history: EditHistory | None,
    label: str,
    scope: EditScope,
    merge_key: Hashable | None = None,
) -> AbstractContextManager[object]:
    """One undo step for a text layer edit. A run on one *merge_key* folds into
    one, and an edit made during a take joins the take's."""
    if history is None or history.pending:
        return nullcontext()
    return history.recording(label, merge_key=merge_key, scope=scope)


class TextColourPick:
    """A colour of a clip's look being picked: one undo step from the first
    change to ``done``, however long that takes. None when it ends as it began."""

    def __init__(self, layer: TextLayerControls, field: str) -> None:
        self._layer = layer
        self._field = field
        # The state the step began from, while it is this pick's own.
        self._step: EditSnapshot | None = None

    def apply(self, colour: tuple[int, int, int] | None) -> None:
        history = self._layer.history
        if history is not None and not history.pending and self._layer.clip() is not None:
            self._step = history.begin(
                f"Change {_LOOK_NAMES[self._field]}", scope=TIMELINE_SCOPE
            )
        self._layer.set_colour(self._field, colour)

    def done(self) -> None:
        history, step = self._layer.history, self._step
        self._step = None
        if history is not None and step is not None and history.holds(step):
            history.commit()


class TextLayerControls:
    """Edits to one text layer, and to the clip its pages show. All are ignored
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
        """Whether the timeline's lock or the layer's own holds its clips, and
        so their looks. Says which."""
        return self._refused(text_clips_lock_reason(self.session, (self.key,)))

    def _layer(self) -> TextLayerConfig:
        return text_layer_or_blank(self.session.text, self.layer_id)

    def look(self) -> TextLayerLook:
        """The look of the clip on show, or of a new one on an empty layer."""
        return text_clip_look(self.clip() or blank_text_clip())

    def show_clip(self) -> None:
        """Select the clip on show, so an edit stays with it as the song plays."""
        clip = self.clip()
        if clip is not None:
            show_text_clip(self.session, self.key, clip.start)

    def _write(self, clip: TextClip, **values: Any) -> None:
        look = replace(text_clip_look(clip), **values)
        swap_text_clip(self.session.text, self._layer(), with_look(clip, look))

    def _set(self, name: str, **values: Any) -> None:
        """Change the look of the clip on show, and select it. A run of changes
        to *name*, one of ``_LOOK_NAMES``, undoes as one step."""
        clip = self.clip()
        if clip is None or self.clips_refused():
            return
        with recording_text(
            self.history,
            f"Change {_LOOK_NAMES[name]}",
            TIMELINE_SCOPE,
            ("text_look", self.layer_id, clip.start, name),
        ):
            show_text_clip(self.session, self.key, clip.start)
            self._write(clip, **values)

    def _set_look(self, field: str, value: Any) -> None:
        self._set(field, **{field: value})

    def _set_animation(self, field: str, value: Any) -> None:
        self._set(field, animation=replace(self.look().animation, **{field: value}))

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
        """The text's width and height as shares of the frame."""
        return config_size(self.session, self._config())

    def _place(
        self, label: str, part: Hashable | None, placement: CardPlacement
    ) -> None:
        """Put the clip on show at *placement*, moved back if the text's centre
        would leave the frame, and select it."""
        clip = self.clip()
        if clip is None or self.clips_refused():
            return
        merge_key = (
            None
            if part is None
            else (*text_clip_placement_key(self.layer_id, clip.start), part)
        )
        with recording_text(self.history, label, TIMELINE_SCOPE, merge_key):
            show_text_clip(self.session, self.key, clip.start)
            size = config_size(self.session, self._config(), placement)
            placed = card_in_box(placement, card_box(placement, *size))
            self._write(clip, placement=placed)

    def box(self) -> Placement:
        """The text's box at rest."""
        return config_box_at_rest(self.session, self._config())

    def _move(self, box: Placement) -> None:
        placement = card_moved_to(self.look().placement, clamp_placement(box, ANY_SIZE))
        self._place("Move text", "position", placement)

    def set_x(self, x: float) -> None:
        """Put the middle of the text here across the frame."""
        self._move(replace(self.box(), x=x))

    def set_y(self, y: float) -> None:
        """Put the middle of the text here down the frame."""
        self._move(replace(self.box(), y=y))

    def set_scale(self, scale: float) -> None:
        placement = replace(self.look().placement, scale=clamp_card_scale(scale))
        self._place("Resize text", "size", placement)

    def set_wrap(self, on: bool) -> None:
        """Hold the text to its wrap width, or let it fit its longest line and
        keep the width for next time."""
        placement = self.look().placement
        if on == placement.wrap:
            return
        width = card_wrap_width(placement, self.size()[0])
        self._place(
            "Wrap text", None, replace(placement, wrap=on, wrap_width=width)
        )

    def set_wrap_width(self, width: float) -> None:
        """Does nothing while wrap is off, when the row is dimmed."""
        placement = self.look().placement
        if not placement.wrap:
            return
        placement = replace(placement, wrap_width=clamp_card_wrap_width(width))
        self._place("Resize text", "size", placement)

    def step_animation_type(self, *, delta: int) -> None:
        current = self.look().animation.type
        self._set_animation("type", step_choice(TEXT_ANIMATION_TYPES, current, delta))

    def step_slide_direction(self, *, delta: int) -> None:
        current = self.look().animation.slide_direction
        self._set_animation(
            "slide_direction", step_choice(TEXT_SLIDE_DIRECTIONS, current, delta)
        )

    def set_animation_duration(self, duration: float) -> None:
        self._set_animation(
            "duration", round(max(TEXT_ANIMATION_DURATION_MIN, duration), 2)
        )

    def step_easing(self, *, delta: int) -> None:
        current = self.look().animation.easing
        self._set_animation("easing", step_choice(TEXT_ANIMATION_EASINGS, current, delta))

    def set_colour(self, field: str, colour: tuple[int, int, int] | None) -> None:
        """Set the colour *field* of the look, such as ``border_colour``."""
        self._set_look(field, colour)

    def set_body_font_size(self, size: int) -> None:
        self._set_look("body_font_size", max(1, size))

    def step_body_font(self, *, delta: int) -> None:
        self._set_look("body_font", step_text_font(self.look().body_font, delta=delta))

    def set_background_padding(self, padding: int) -> None:
        self._set_look("background_padding", max(0, padding))

    def set_opacity(self, pct: int) -> None:
        self._set_look("opacity_pct", max(0, min(100, pct)))

    def set_border_width(self, width: int) -> None:
        self._set_look("border_width", max(0, width))

    def set_title_font_size(self, size: int) -> None:
        self._set_look("title_font_size", max(1, size))

    def step_title_font(self, *, delta: int) -> None:
        self._set_look("title_font", step_text_font(self.look().title_font, delta=delta))

    def set_title_margin_bottom(self, margin: int) -> None:
        self._set_look("title_margin_bottom", max(0, margin))

    def set_align(self, align: TextAlign) -> None:
        self._set_look("align", align)

    def clip(self) -> TextClip | None:
        """The clip the layer's pages show. None on a layer with no clips."""
        return current_text_clip(self.session.text, self._layer(), self._now())

    def clips(self) -> TextClips:
        return self._layer().clips

    def set_clip_text(self, clip: TextClip, text: str) -> None:
        """Change the words of *clip*, unless it has gone since they were read."""
        clips = self._layer().clips
        if clip in clips:
            self._edit_clips(
                "Edit text", set_text_clip_text(clips, clip, text), clip.start
            )

    def set_clip_title(self, clip: TextClip, title: str) -> None:
        """Change the title of *clip*, unless it has gone since it was read."""
        clips = self._layer().clips
        if clip in clips:
            self._edit_clips(
                "Edit title", set_text_clip_title(clips, clip, title), clip.start
            )

    def set_clip_words(self, clip: TextClip, title: str, text: str) -> None:
        """Change the title and words of *clip* in one step, unless it has gone."""
        clips = self._layer().clips
        if clip in clips:
            index = clips.index(clip)
            clips = set_text_clip_title(clips, clip, title)
            clips = set_text_clip_text(clips, clips[index], text)
            self._edit_clips("Edit text", clips, clip.start)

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
        with recording_text(self.history, label, TIMELINE_SCOPE, merge_key):
            swap_text_layer(self.session.text, replace(self._layer(), clips=clips))
            if moved_from is not None:
                timeline.clip_selection = timeline.clip_selection.remapped(
                    self.key, {moved_from: selected_start}
                )
            show_text_clip(self.session, self.key, selected_start)


def _clip_fields(
    title: str, text: str, *, heading: str | None = None
) -> tuple[TextField, TextField]:
    """The fields of a dialog for a clip's words, under *heading* if any. It
    opens on ``_WORDS_FIELD``, since most clips have no title."""
    return (
        TextField(
            "title",
            title,
            single_line="\n" not in title,
            optional=True,
            heading=heading,
        ),
        TextField("text", text, tip="Shift+Enter for a new line"),
    )


_WORDS_FIELD = 1


def _clip_words_error(title: str, text: str) -> str | None:
    """Why a clip cannot have this title and these words. It may leave out one
    of the two."""
    if title.strip() or text.strip():
        return None
    return "Type some words or a title"


def _new_layer_error(name: str, title: str, text: str) -> str | None:
    """Why a new layer cannot have this name and these words."""
    if not name.strip():
        return "Type a layer name"
    return _clip_words_error(title, text)


def clip_title_error(clip: TextClip, title: str) -> str | None:
    """Why *clip* cannot have this title. It needs one when it has no words."""
    if title.strip() or clip.text.strip():
        return None
    return "Type a title, since this clip has no words"


def _clean_name(name: str) -> str:
    """*name* on one line, and no longer than a name may be."""
    return " ".join(name.split())[:TEXT_LAYER_NAME_MAX].rstrip()


class TextLayersControls:
    """Adds, names, orders, and removes text layers, and asks for their words."""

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
    ) -> None:
        """``on_open`` shows a layer's page, with its words focused.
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
        self.move_mode_layer: str | None = None
        self._move_mode_order: list[str] = []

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
        """Ask for the name and words of a new text layer, and a title if it is
        to have one, then add it where the playhead is now. The dialog opens on
        the words, with a free name filled in. Its headings set the layer apart
        from the clip, since a layer can hold many. Nothing is added until it
        is confirmed."""
        if self._modal is None:
            return
        at = self._now()

        def add(answer: TextAnswer) -> None:
            name, title, text = answer
            self.add(text, title, name=name, at=at)

        self._modal.prompt_text_fields(
            "Add text layer",
            (
                TextField(
                    "layer name",
                    self._new_name(),
                    single_line=True,
                    max_length=TEXT_LAYER_NAME_MAX,
                    heading="Layer details",
                ),
                *_clip_fields("", NEW_TEXT_CLIP_TEXT, heading="First text clip"),
            ),
            add,
            validate=lambda answer: _new_layer_error(*answer),
            start=1 + _WORDS_FIELD,
            select_all=True,
        )

    def add(
        self,
        text: str = NEW_TEXT_CLIP_TEXT,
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
            clean_clip_text(text),
            clean_clip_title(title),
            look=new_text_look(),
        )
        clips = add_text_clip((), clip, self._duration_sec)
        layer = new_text_layer(self._new_id(), _clean_name(name), clips)
        self._insert("Add text layer", len(self._layers), layer)

    def duplicate(self, layer_id: str) -> None:
        """Add a copy of the layer right after it, unlocked."""
        layer = find_text_layer(self.session.text, layer_id)
        if layer is None:
            return
        copy = replace(
            layer, id=self._new_id(), name=self._free_name(layer.name), locked=False
        )
        self._insert("Duplicate text", self._layers.index(layer) + 1, copy)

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
        self._note_ids()
        index = self._layers.index(layer)
        timeline = self.session.timeline
        with (
            keeping_focus_row(self.session),
            recording_text(self._history, "Delete text layer", text_layer_scope(layer_id)),
        ):
            self._layers.remove(layer)
            timeline.clip_selection = timeline.clip_selection.without_slot(
                text_layer_key(layer_id)
            )
        if self.move_mode_layer == layer_id:
            self.confirm_move_mode()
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
        name = _clean_name(name)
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
            max_length=TEXT_LAYER_NAME_MAX,
        )

    def prompt_clip_text(self, layer_id: str, *, new: bool = False) -> None:
        """Edit the words of the layer's current clip, over several lines, and
        its title. Either may be left empty. The sample words of a *new* clip
        start selected, so typing replaces them."""
        layer = self.layer(layer_id)
        clip = layer.clip()
        if clip is None or self._modal is None or layer.clips_refused():
            return
        self._modal.prompt_text_fields(
            "Edit text",
            _clip_fields(clip.title, clip.text),
            lambda answer: layer.set_clip_words(clip, *answer),
            validate=lambda answer: _clip_words_error(*answer),
            start=_WORDS_FIELD,
            select_all=new,
        )

    def move_to(self, layer_id: str, target: int) -> None:
        """Move the layer to *target* from the front, as one undo step unless
        a drag or move mode holds it. Out of range is ignored. It can pass a
        locked layer, but not be one."""
        order = [layer.id for layer in self._layers]
        if layer_id not in order or not 0 <= target < len(order):
            return
        if self.layer(layer_id).refused("move it"):
            return
        order.remove(layer_id)
        order.insert(target, layer_id)
        if self.move_mode_layer == layer_id:
            self._reorder(order)
            return
        with recording_text(
            self._history, "Reorder text layers", text_layer_scope(layer_id)
        ):
            self._reorder(order)

    def index_of(self, layer_id: str) -> int | None:
        order = [layer.id for layer in self._layers]
        return order.index(layer_id) if layer_id in order else None

    def step(self, layer_id: str, delta: int) -> None:
        index = self.index_of(layer_id)
        if index is not None:
            self.move_to(layer_id, index + delta)

    def enter_move_mode(self, layer_id: str) -> None:
        if self.index_of(layer_id) is None or self.layer(layer_id).refused("move it"):
            return
        self._move_mode_order = [layer.id for layer in self._layers]
        self.move_mode_layer = layer_id

    def confirm_move_mode(self) -> None:
        """Keep the new order, as one undo step."""
        layer_id = self.move_mode_layer
        if layer_id is None:
            return
        self.move_mode_layer = None
        moved = [layer.id for layer in self._layers]
        # The step starts from the order the move began with.
        self._reorder(self._move_mode_order)
        with recording_text(
            self._history, "Reorder text layers", text_layer_scope(layer_id)
        ):
            self._reorder(moved)

    def cancel_move_mode(self) -> None:
        if self.move_mode_layer is None:
            return
        self.move_mode_layer = None
        self._reorder(self._move_mode_order)

    def _reorder(self, order: Sequence[str]) -> None:
        place = {layer_id: index for index, layer_id in enumerate(order)}
        with keeping_focus_row(self.session):
            self._layers.sort(key=lambda layer: place.get(layer.id, len(place)))

    def _insert(self, label: str, index: int, layer: TextLayerConfig) -> None:
        self.confirm_move_mode()
        with (
            keeping_focus_row(self.session),
            recording_text(self._history, label, text_layer_scope(layer.id)),
        ):
            self._layers.insert(index, layer)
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
            numbered = stem[: TEXT_LAYER_NAME_MAX - len(ending)].rstrip() + ending
            if numbered not in taken:
                return numbered
        raise AssertionError("unreachable")
