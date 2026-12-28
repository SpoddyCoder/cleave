"""Edits to the settings an overlay card and a text track share."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Hashable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import replace
from typing import Any, Protocol

from cleave.choice import step_choice
from cleave.config import (
    RENDER_OVERLAY_ANIMATION_TYPES,
    RENDER_OVERLAY_SLIDE_DIRECTIONS,
    RenderOverlayCardConfig,
)
from cleave.config_schema.render.overlays import (
    RENDER_OVERLAY_ANIMATION_DURATION_MIN,
    RENDER_OVERLAY_ANIMATION_EASINGS,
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
from cleave.viz.card_placement import config_box_at_rest, config_size
from cleave.viz.edit_history import OVERLAY_SCOPE, EditHistory
from cleave.viz.fonts import step_overlay_font
from cleave.viz.overlay_items import item_enabled, overlay_item_keys
from cleave.viz.session import TuningSession


def card_placement_key(key: str) -> tuple[str, str]:
    """Names an overlay item's placement. Its undo steps merge under this and
    what changed."""
    return ("card_placement", key)


def end_empty_preview(session: TuningSession) -> None:
    """End preview once nothing in the overlay is on to hold on screen."""
    if not any(
        item_enabled(session, key) for key in overlay_item_keys(session.overlays)
    ):
        session.overlay_preview = False


def recording_overlay(
    history: EditHistory | None, label: str, merge_key: Hashable | None = None
) -> AbstractContextManager[object]:
    """One undo step for an overlay edit. A run on one *merge_key* folds into
    one, and an edit made during a take joins the take's."""
    if history is None or history.pending:
        return nullcontext()
    return history.recording(label, merge_key=merge_key, scope=OVERLAY_SCOPE)


class CardLook(Protocol):
    """The settings a card and a text track share, as their rows read them."""

    @property
    def enabled(self) -> bool: ...

    @property
    def placement(self) -> CardPlacement: ...

    @property
    def animation(self) -> Any: ...

    @property
    def body_font(self) -> str: ...


class CardLookControls(ABC):
    """Edits to the settings a card and a text track share."""

    # What an undo label calls the item.
    noun: str
    wrap_label: str

    def __init__(
        self,
        session: TuningSession,
        key: str,
        duration_sec: float,
        history: EditHistory | None = None,
    ) -> None:
        self.session = session
        self.key = key
        self._history = history
        self._duration_sec = duration_sec

    @abstractmethod
    def look(self) -> CardLook: ...

    @abstractmethod
    def _set(self, **values: Any) -> None:
        """Change fields of ``look``."""

    @abstractmethod
    def _set_animation(self, **values: Any) -> None:
        """Change fields of ``look``'s animation."""

    @abstractmethod
    def _config(self) -> RenderOverlayCardConfig:
        """How the item draws, to measure it."""

    def set_enabled(self, enabled: bool) -> None:
        if self.look().enabled == enabled:
            return
        self._set(enabled=enabled)
        if not enabled:
            end_empty_preview(self.session)

    def size(self) -> tuple[float, float]:
        """The item's width and height as shares of the frame."""
        return config_size(self.session, self._config())

    def _recording(
        self, label: str, merge_key: Hashable | None
    ) -> AbstractContextManager[object]:
        return recording_overlay(self._history, label, merge_key)

    def _place(
        self, label: str, part: Hashable | None, placement: CardPlacement
    ) -> None:
        """Take *placement*, moved back if the item's centre would leave the frame."""
        merge_key = None if part is None else (*card_placement_key(self.key), part)
        with self._recording(label, merge_key):
            self._set(placement=placement)
            box = card_box(placement, *self.size())
            self._set(placement=card_in_box(placement, box))

    def box(self) -> Placement:
        """The item's box at rest."""
        return config_box_at_rest(self.session, self._config())

    def _move(self, box: Placement) -> None:
        placement = card_moved_to(self.look().placement, clamp_placement(box, ANY_SIZE))
        self._place(f"Move {self.noun}", "position", placement)

    def set_x(self, x: float) -> None:
        """Put the middle of the item here across the frame."""
        self._move(replace(self.box(), x=x))

    def set_y(self, y: float) -> None:
        """Put the middle of the item here down the frame."""
        self._move(replace(self.box(), y=y))

    def set_scale(self, scale: float) -> None:
        placement = replace(self.look().placement, scale=clamp_card_scale(scale))
        self._place(f"Resize {self.noun}", "size", placement)

    def set_wrap(self, on: bool) -> None:
        """Hold the item to its wrap width, or let it fit its longest line and
        keep the width for next time."""
        placement = self.look().placement
        if on == placement.wrap:
            return
        width = card_wrap_width(placement, self.size()[0])
        self._place(
            self.wrap_label, None, replace(placement, wrap=on, wrap_width=width)
        )

    def set_wrap_width(self, width: float) -> None:
        """Does nothing while wrap is off, when the row is dimmed."""
        placement = self.look().placement
        if not placement.wrap:
            return
        placement = replace(placement, wrap_width=clamp_card_wrap_width(width))
        self._place(f"Resize {self.noun}", "size", placement)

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
