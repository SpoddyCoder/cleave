"""Edits to text layers: the layers, their words and times, and their look.

A layer is a frozen config, so every edit swaps it for a changed copy. Its
clips, its place, and which layers there are in what order go through undo.
Its look, name, and on/off do not. A card is a text layer whose title shows.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Hashable, Sequence
from contextlib import AbstractContextManager, nullcontext
from dataclasses import replace
from typing import Any

from cleave.choice import step_choice
from cleave.config import RenderOverlayCardConfig, RenderTextLayerConfig
from cleave.config_schema.render.overlays import (
    DEFAULT_RENDER_CARD_NAME,
    DEFAULT_RENDER_TEXT_LAYER_NAME,
    NEW_TEXT_CLIP_SEC,
    NEW_TEXT_CLIP_TEXT,
    NEW_TEXT_CLIP_TITLE,
    RENDER_OVERLAY_ANIMATION_DURATION_MIN,
    RENDER_OVERLAY_ANIMATION_EASINGS,
    RENDER_OVERLAY_ANIMATION_TYPES,
    RENDER_OVERLAY_SLIDE_DIRECTIONS,
    TextAlign,
    new_card_layer,
    new_text_layer,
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
    nearest_text_clip,
    set_text_clip_text,
    set_text_clip_title,
    text_clip_at,
    text_clip_trim_limits,
    trim_text_clip,
)
from cleave.timeline import ClipEdge
from cleave.viz.card_placement import config_box_at_rest, config_size
from cleave.viz.clip_selection import EMPTY_SELECTION
from cleave.viz.edit_history import OVERLAY_SCOPE, EditHistory
from cleave.viz.fonts import step_overlay_font
from cleave.viz.modal import ModalHost
from cleave.viz.overlay_items import (
    TextLayerLook,
    current_text_clip,
    find_text_layer,
    swap_text_layer,
    text_layer_card_config,
    text_layer_key,
    text_layer_label,
    text_layer_look,
    text_layer_or_blank,
    with_look,
)
from cleave.viz.session import TuningSession
from cleave.viz.strip_rows import keeping_focus_row
from cleave.viz.text_layer_names import close_name_gap

# How far an edge steps with no grid to step by.
_FREE_STEP_SEC = 0.1

StepTime = Callable[..., float]


def _free_step(t_sec: float, *, forward: bool, large: bool) -> float:
    step = _FREE_STEP_SEC * (10 if large else 1)
    return t_sec + step if forward else t_sec - step


def text_layer_placement_key(layer_id: str) -> tuple[str, str]:
    """Names a text layer's placement. Its undo steps merge under this and
    what changed."""
    return ("text_placement", layer_id)


def end_empty_preview(session: TuningSession) -> None:
    """End preview once nothing in the overlay is on to hold on screen."""
    if not any(layer.enabled for layer in session.overlays.text_layers):
        session.overlay_preview = False


def recording_overlay(
    history: EditHistory | None, label: str, merge_key: Hashable | None = None
) -> AbstractContextManager[object]:
    """One undo step for an overlay edit. A run on one *merge_key* folds into
    one, and an edit made during a take joins the take's."""
    if history is None or history.pending:
        return nullcontext()
    return history.recording(label, merge_key=merge_key, scope=OVERLAY_SCOPE)


class TextLayerControls:
    """Edits to one text layer. All are ignored once the layer is gone."""

    def __init__(
        self,
        session: TuningSession,
        layer_id: str,
        duration_sec: float,
        history: EditHistory | None = None,
        *,
        now: Callable[[], float] = lambda: 0.0,
        step_time: StepTime = _free_step,
    ) -> None:
        self.session = session
        self.key = text_layer_key(layer_id)
        self.layer_id = layer_id
        self._duration_sec = duration_sec
        self._history = history
        self._now = now
        self._step_time = step_time

    def _layer(self) -> RenderTextLayerConfig:
        return text_layer_or_blank(self.session.overlays, self.layer_id)

    def look(self) -> TextLayerLook:
        return text_layer_look(self._layer())

    def _set(self, **values: Any) -> None:
        layer = self._layer()
        look = replace(text_layer_look(layer), **values)
        swap_text_layer(self.session.overlays, with_look(layer, look))

    def _set_animation(self, **values: Any) -> None:
        self._set(animation=replace(self._layer().animation, **values))

    def _config(self) -> RenderOverlayCardConfig:
        """How the current clip draws, to measure it."""
        return text_layer_card_config(self._layer(), self.clip(), self._duration_sec)

    def set_enabled(self, enabled: bool) -> None:
        if self.look().enabled == enabled:
            return
        self._set(enabled=enabled)
        if not enabled:
            end_empty_preview(self.session)

    def size(self) -> tuple[float, float]:
        """The text's width and height as shares of the frame."""
        return config_size(self.session, self._config())

    def _place(
        self, label: str, part: Hashable | None, placement: CardPlacement
    ) -> None:
        """Take *placement*, moved back if the text's centre would leave the frame."""
        merge_key = None if part is None else (*text_layer_placement_key(self.layer_id), part)
        with recording_overlay(self._history, label, merge_key):
            self._set(placement=placement)
            box = card_box(placement, *self.size())
            self._set(placement=card_in_box(placement, box))

    def box(self) -> Placement:
        """The text's box at rest."""
        return config_box_at_rest(self.session, self._config())

    def _move(self, box: Placement) -> None:
        placement = card_moved_to(self.look().placement, clamp_placement(box, ANY_SIZE))
        self._place("Move text layer", "position", placement)

    def set_x(self, x: float) -> None:
        """Put the middle of the text here across the frame."""
        self._move(replace(self.box(), x=x))

    def set_y(self, y: float) -> None:
        """Put the middle of the text here down the frame."""
        self._move(replace(self.box(), y=y))

    def set_scale(self, scale: float) -> None:
        placement = replace(self.look().placement, scale=clamp_card_scale(scale))
        self._place("Resize text layer", "size", placement)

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
        self._place("Resize text layer", "size", placement)

    def step_animation_type(self, *, delta: int) -> None:
        current = self.look().animation.type
        self._set_animation(
            type=step_choice(RENDER_OVERLAY_ANIMATION_TYPES, current, delta)
        )

    def step_slide_direction(self, *, delta: int) -> None:
        current = self.look().animation.slide_direction
        self._set_animation(
            slide_direction=step_choice(RENDER_OVERLAY_SLIDE_DIRECTIONS, current, delta)
        )

    def set_animation_duration(self, duration: float) -> None:
        self._set_animation(
            duration=round(max(RENDER_OVERLAY_ANIMATION_DURATION_MIN, duration), 2)
        )

    def step_easing(self, *, delta: int) -> None:
        current = self.look().animation.easing
        self._set_animation(
            easing=step_choice(RENDER_OVERLAY_ANIMATION_EASINGS, current, delta)
        )

    def set_body_colour(self, colour: tuple[int, int, int]) -> None:
        self._set(body_colour=colour)

    def set_body_background_colour(
        self, colour: tuple[int, int, int] | None
    ) -> None:
        self._set(body_background_colour=colour)

    def set_body_font_size(self, size: int) -> None:
        self._set(body_font_size=max(1, size))

    def step_body_font(self, *, delta: int) -> None:
        self._set(body_font=step_overlay_font(self.look().body_font, delta=delta))

    def set_background_colour(self, colour: tuple[int, int, int]) -> None:
        self._set(background_colour=colour)

    def set_background_padding(self, padding: int) -> None:
        self._set(background_padding=max(0, padding))

    def set_opacity(self, pct: int) -> None:
        self._set(opacity_pct=max(0, min(100, pct)))

    def set_border_colour(self, colour: tuple[int, int, int]) -> None:
        self._set(border_colour=colour)

    def set_border_width(self, width: int) -> None:
        self._set(border_width=max(0, width))

    def set_title_enabled(self, enabled: bool) -> None:
        """Show or hide the clips' titles. The first time, the clip on the page
        gets a sample one, so there is something to see."""
        if self.look().title_enabled == enabled:
            return
        self._set(title_enabled=enabled)
        clip = self.clip()
        if enabled and clip is not None and not any(c.title for c in self.clips()):
            self.set_clip_title(clip, NEW_TEXT_CLIP_TITLE)

    def set_title_font_size(self, size: int) -> None:
        self._set(title_font_size=max(1, size))

    def step_title_font(self, *, delta: int) -> None:
        self._set(title_font=step_overlay_font(self.look().title_font, delta=delta))

    def set_title_margin_bottom(self, margin: int) -> None:
        self._set(title_margin_bottom=max(0, margin))

    def set_title_colour(self, colour: tuple[int, int, int]) -> None:
        self._set(title_colour=colour)

    def set_title_background_colour(
        self, colour: tuple[int, int, int] | None
    ) -> None:
        self._set(title_background_colour=colour)

    def set_align(self, align: TextAlign) -> None:
        self._set(align=align)

    def clip(self) -> TextClip | None:
        """The clip the layer's page shows. None on a layer with no clips."""
        return current_text_clip(self.session.overlays, self._layer(), self._now())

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
        """Swap in *clips*. With *moved_from*, the clip that started there now
        starts at *selected_start*, and stays selected on the strip if it was."""
        overlays = self.session.overlays
        timeline = self.session.timeline
        merge_key = None if part is None else ("text_clip", self.layer_id, *part)
        with recording_overlay(self._history, label, merge_key):
            swap_text_layer(overlays, replace(self._layer(), clips=clips))
            overlays.selected_text_clip = (self.layer_id, selected_start)
            if moved_from is not None:
                timeline.clip_selection = timeline.clip_selection.remapped(
                    self.key, {moved_from: selected_start}
                )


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
        clip_held: Callable[[], bool] = lambda: False,
    ) -> None:
        """``on_open`` shows a layer's page, with its words focused.
        ``clip_held`` is true while a clip is dragged on the strip.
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
        self._clip_held = clip_held
        self._last_number = 0
        self._seen_at: float | None = None
        self.move_mode_layer: str | None = None
        self._move_mode_order: list[str] = []

    @property
    def locked(self) -> bool:
        return bool(self.session.overlays.locked)

    @property
    def _layers(self) -> list[RenderTextLayerConfig]:
        return self.session.overlays.text_layers

    def layer(self, layer_id: str) -> TextLayerControls:
        return TextLayerControls(
            self.session,
            layer_id,
            self._duration_sec,
            self._history,
            now=self._now,
            step_time=self._step_time,
        )

    def tick(self) -> None:
        """Let go of the selected clip once the playhead moves onto another.

        One picked while the playhead is already on another stays until the
        playhead reaches the next, so a clip can be picked while the song
        plays. The strip lets go of it too when it is the only one selected.
        """
        now, before = self._now(), self._seen_at
        if now == before:
            return
        self._seen_at = now
        overlays = self.session.overlays
        if overlays.selected_text_clip is None or self._clip_held():
            return
        layer_id, start = overlays.selected_text_clip
        layer = find_text_layer(overlays, layer_id)
        clip = None if layer is None else text_clip_at(layer.clips, now)
        if layer is not None:
            if clip is None or clip.start == start:
                return
            if before is not None and text_clip_at(layer.clips, before) == clip:
                return
        overlays.selected_text_clip = None
        timeline = self.session.timeline
        if timeline.clip_selection.sole_start(text_layer_key(layer_id)) == start:
            timeline.clip_selection = EMPTY_SELECTION

    def add(self) -> None:
        """Add a layer with one clip at the playhead, and open its words."""
        if self.locked:
            return
        name = self._next_name(DEFAULT_RENDER_TEXT_LAYER_NAME)
        layer = new_text_layer(self._new_id(), name, self._first_clips())
        self._insert("Add text layer", len(self._layers), layer)
        self.prompt_clip_text(layer.id, select_all=True)

    def add_card(self) -> None:
        """Add a layer with a title, one clip at the playhead, and open its
        title, then its words."""
        if self.locked:
            return
        name = self._next_name(DEFAULT_RENDER_CARD_NAME)
        clips = self._first_clips(NEW_TEXT_CLIP_TITLE)
        layer = new_card_layer(self._new_id(), name, clips)
        self._insert("Add card", len(self._layers), layer)
        self.prompt_new_clip(layer.id)

    def _first_clips(self, title: str = "") -> TextClips:
        # Moved back near the end of the song, so the clip keeps its length.
        latest = max(0.0, self._duration_sec - NEW_TEXT_CLIP_SEC)
        start = round(max(0.0, min(self._now(), latest)), 3)
        clip = TextClip(start, start + NEW_TEXT_CLIP_SEC, NEW_TEXT_CLIP_TEXT, title)
        return add_text_clip((), clip, self._duration_sec)

    def duplicate(self, layer_id: str) -> None:
        """Add a copy of the layer right after it."""
        layer = find_text_layer(self.session.overlays, layer_id)
        if layer is None or self.locked:
            return
        copy = replace(layer, id=self._new_id(), name=self._free_name(layer.name))
        self._insert("Duplicate text layer", self._layers.index(layer) + 1, copy)

    def prompt_delete(self, layer_id: str) -> None:
        """Ask, then delete the layer."""
        layer = find_text_layer(self.session.overlays, layer_id)
        if layer is None or self.locked or self._modal is None:
            return
        self._modal.prompt_confirm(
            f"Delete {text_layer_label(layer)}?",
            "Delete text layer",
            lambda: self.delete(layer_id),
            body="Its clips and settings are removed.",
            destructive=True,
        )

    def delete(self, layer_id: str) -> None:
        """Remove the layer. Texts numbered after it move down by one."""
        layer = find_text_layer(self.session.overlays, layer_id)
        if layer is None or self.locked:
            return
        self._note_ids()
        index = self._layers.index(layer)
        timeline = self.session.timeline
        with (
            keeping_focus_row(self.session),
            recording_overlay(self._history, "Delete text layer"),
        ):
            self._layers.remove(layer)
            self._layers[:] = close_name_gap(self._layers, layer)
            timeline.clip_selection = timeline.clip_selection.without_slot(
                text_layer_key(layer_id)
            )
        if self.move_mode_layer == layer_id:
            self.confirm_move_mode()
        end_empty_preview(self.session)
        if self._on_removed is not None:
            nearest = min(index, len(self._layers) - 1)
            self._on_removed(
                layer_id, None if nearest < 0 else self._layers[nearest].id
            )
        if self._on_notification is not None:
            self._on_notification(f"Deleted {text_layer_label(layer)}")

    def rename(self, layer_id: str, name: str) -> None:
        layer = find_text_layer(self.session.overlays, layer_id)
        name = " ".join(name.split())
        if layer is not None and name and not self.locked:
            swap_text_layer(self.session.overlays, replace(layer, name=name))

    def prompt_rename(self, layer_id: str) -> None:
        layer = find_text_layer(self.session.overlays, layer_id)
        if layer is None or self.locked or self._modal is None:
            return
        self._modal.prompt_text(
            cta="Rename text layer",
            initial=layer.name,
            on_confirm=lambda name: self.rename(layer_id, name),
            single_line=True,
            validate=lambda name: None if name.strip() else "Type a name",
            select_all=True,
        )

    def prompt_new_clip(self, layer_id: str) -> None:
        """Ask for the words of a clip just added: on a card, its title first."""
        if not self.layer(layer_id).look().title_enabled:
            self.prompt_clip_text(layer_id, select_all=True)
            return
        self.prompt_clip_title(
            layer_id,
            select_all=True,
            then=lambda: self.prompt_clip_text(layer_id, select_all=True),
        )

    def prompt_clip_title(
        self,
        layer_id: str,
        *,
        select_all: bool = False,
        then: Callable[[], None] = lambda: None,
    ) -> None:
        """Edit the title of the layer's current clip, then run *then*."""
        layer = self.layer(layer_id)
        clip = layer.clip()
        if clip is None or self.locked or self._modal is None:
            return

        def confirm(title: str) -> None:
            layer.set_clip_title(clip, title)
            then()

        self._modal.prompt_text(
            cta="Edit title",
            initial=clip.title,
            on_confirm=confirm,
            single_line="\n" not in clip.title,
            select_all=select_all,
        )

    def prompt_clip_text(self, layer_id: str, *, select_all: bool = False) -> None:
        """Edit the words of the layer's current clip, over several lines. They
        may be left empty under a title."""
        layer = self.layer(layer_id)
        clip = layer.clip()
        if clip is None or self.locked or self._modal is None:
            return
        titled = layer.look().title_enabled and bool(clip.title.strip())
        self._modal.prompt_text(
            cta="Edit text",
            initial=clip.text,
            on_confirm=lambda text: layer.set_clip_text(clip, text),
            validate=lambda text: (
                None if titled or text.strip() else "Type some words"
            ),
            select_all=select_all,
        )

    def move_to(self, layer_id: str, target: int) -> None:
        """Move the layer to *target* from the front, as one undo step unless
        a drag or move mode holds it. Out of range is ignored."""
        order = [layer.id for layer in self._layers]
        if self.locked or layer_id not in order or not 0 <= target < len(order):
            return
        order.remove(layer_id)
        order.insert(target, layer_id)
        if self.move_mode_layer == layer_id:
            self._reorder(order)
            return
        with recording_overlay(self._history, "Reorder text layers"):
            self._reorder(order)

    @property
    def count(self) -> int:
        return len(self._layers)

    def index_of(self, layer_id: str) -> int | None:
        order = [layer.id for layer in self._layers]
        return order.index(layer_id) if layer_id in order else None

    def step(self, layer_id: str, delta: int) -> None:
        index = self.index_of(layer_id)
        if index is not None:
            self.move_to(layer_id, index + delta)

    def enter_move_mode(self, layer_id: str) -> None:
        if self.locked or self.index_of(layer_id) is None:
            return
        self._move_mode_order = [layer.id for layer in self._layers]
        self.move_mode_layer = layer_id

    def confirm_move_mode(self) -> None:
        """Keep the new order, as one undo step."""
        if self.move_mode_layer is None:
            return
        self.move_mode_layer = None
        moved = [layer.id for layer in self._layers]
        # The step starts from the order the move began with.
        self._reorder(self._move_mode_order)
        with recording_overlay(self._history, "Reorder text layers"):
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

    def _insert(self, label: str, index: int, layer: RenderTextLayerConfig) -> None:
        self.confirm_move_mode()
        with keeping_focus_row(self.session), recording_overlay(self._history, label):
            self._layers.insert(index, layer)
            clip = nearest_text_clip(layer.clips, self._now())
            if clip is not None:
                self.session.overlays.selected_text_clip = (layer.id, clip.start)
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

    def _next_name(self, stem: str) -> str:
        """*stem* and one more than the highest number any layer has after it,
        so new texts count up in the order they are listed."""
        found = (
            re.fullmatch(rf"{re.escape(stem)} (\d+)", layer.name)
            for layer in self._layers
        )
        return f"{stem} {max((int(match[1]) for match in found if match), default=0) + 1}"

    def _free_name(self, name: str) -> str:
        """*name*, with the next free number after it when it is taken."""
        taken = {layer.name for layer in self._layers}
        if name not in taken:
            return name
        stem = re.sub(r"\s+\d+$", "", name)
        number = 2
        while f"{stem} {number}" in taken:
            number += 1
        return f"{stem} {number}"
