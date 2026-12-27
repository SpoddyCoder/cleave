"""Render overlay row mutations for live tuning."""

from __future__ import annotations

import math
from collections.abc import Hashable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import replace

from cleave.config import (
    RENDER_OVERLAY_ANIMATION_TYPES,
    RENDER_OVERLAY_SLIDE_DIRECTIONS,
)
from cleave.choice import step_choice
from cleave.config_schema.render.overlays import (
    RENDER_OVERLAY_ANIMATION_DURATION_MIN,
    RENDER_OVERLAY_ANIMATION_EASINGS,
    OverlayCardName,
)
from cleave.placement import (
    CARD_ANCHORS,
    CardAnchor,
    CardPlacement,
    card_at_spot,
    card_box,
    card_in_box,
    clamp_card_scale,
    clamp_card_wrap_width,
)
from cleave.viz.card_placement import card_box_at_rest, live_card_size
from cleave.viz.edit_history import OVERLAY_SCOPE, EditHistory
from cleave.viz.fonts import step_overlay_font
from cleave.viz.overlay_cards import (
    closing_card_end_time,
    closing_card_last_second,
)
from cleave.viz.session import (
    OverlayCardRuntime,
    OverlayClosingAnimationRuntime,
    TuningSession,
)


def card_placement_key(card: OverlayCardName) -> tuple[str, str]:
    """Names a card's placement. Its undo steps merge under this and what changed."""
    return ("card_placement", card)


class OverlayCardControls:
    """Mutations for one overlay card's rows."""

    def __init__(
        self,
        session: TuningSession,
        card: OverlayCardName,
        duration_sec: float,
        history: EditHistory | None = None,
    ) -> None:
        self.session = session
        self._history = history
        self._card_name = card
        self._duration_sec = duration_sec

    def _card(self) -> OverlayCardRuntime:
        return getattr(self.session.overlays, self._card_name)

    def set_enabled(self, enabled: bool) -> None:
        card = self._card()
        if card.enabled == enabled:
            return
        card.enabled = enabled
        if not enabled:
            overlays = self.session.overlays
            if (
                not overlays.opening_card.enabled
                and not overlays.closing_card.enabled
            ):
                self.session.overlay_preview = False

    def size(self) -> tuple[float, float]:
        """The card's width and height as shares of the frame."""
        return live_card_size(self.session, self._card_name)

    def _recording_placement(
        self, label: str, part: Hashable | None
    ) -> AbstractContextManager[object]:
        """One undo step; a run on one *part* folds into one, and an edit made
        during a take joins the take's."""
        history = self._history
        if history is None or history.pending:
            return nullcontext()
        return history.recording(
            label,
            merge_key=(
                None if part is None else (*card_placement_key(self._card_name), part)
            ),
            scope=OVERLAY_SCOPE,
        )

    def _place(
        self, label: str, part: Hashable | None, placement: CardPlacement
    ) -> None:
        """Take *placement*, moved back if the card's centre would leave the frame."""
        with self._recording_placement(label, part):
            card = self._card()
            card.placement = placement
            card.placement = card_in_box(placement, card_box(placement, *self.size()))

    def set_anchor(self, anchor: CardAnchor) -> None:
        """Hold the card by another point. It stays where it is."""
        box = card_box_at_rest(self.session, self._card_name)
        placement = replace(self._card().placement, anchor=anchor)
        self._place("Card anchor", "anchor", card_in_box(placement, box))

    def step_anchor(self, *, delta: int) -> None:
        self.set_anchor(
            step_choice(CARD_ANCHORS, self._card().placement.anchor, delta)
        )

    def set_x(self, x: float) -> None:
        self._place("Move card", "position", replace(self._card().placement, x=x))

    def set_y(self, y: float) -> None:
        self._place("Move card", "position", replace(self._card().placement, y=y))

    def set_scale(self, scale: float) -> None:
        placement = replace(self._card().placement, scale=clamp_card_scale(scale))
        self._place("Resize card", "size", placement)

    def set_wrap(self, on: bool) -> None:
        """Hold the card to a width, starting from the one it has, or let it
        fit its longest line."""
        placement = self._card().placement
        if on == (placement.wrap_width is not None):
            return
        width = clamp_card_wrap_width(self.size()[0]) if on else None
        self._place("Wrap card text", None, replace(placement, wrap_width=width))

    def set_wrap_width(self, width: float) -> None:
        placement = replace(
            self._card().placement, wrap_width=clamp_card_wrap_width(width)
        )
        self._place("Resize card", "size", placement)

    def place_at_spot(self, spot: CardAnchor) -> None:
        """Move the card to a usual spot and anchor it there."""
        self._place("Move card", None, card_at_spot(self._card().placement, spot))

    def step_animation_type(self, *, delta: int) -> None:
        anim = self._card().animation
        anim.type = step_choice(
            RENDER_OVERLAY_ANIMATION_TYPES, anim.type, delta
        )

    def step_slide_direction(self, *, delta: int) -> None:
        anim = self._card().animation
        anim.slide_direction = step_choice(
            RENDER_OVERLAY_SLIDE_DIRECTIONS, anim.slide_direction, delta
        )

    def set_animation_duration(self, duration: float) -> None:
        self._card().animation.duration = round(
            max(RENDER_OVERLAY_ANIMATION_DURATION_MIN, duration), 2
        )

    def step_easing(self, *, delta: int) -> None:
        anim = self._card().animation
        anim.easing = step_choice(
            RENDER_OVERLAY_ANIMATION_EASINGS, anim.easing, delta
        )

    def set_title_font_size(self, size: int) -> None:
        self._card().title_font_size = max(1, size)

    def step_title_font(self, *, delta: int) -> None:
        card = self._card()
        card.title_font = step_overlay_font(card.title_font, delta=delta)

    def set_title_margin_bottom(self, margin: int) -> None:
        self._card().title_margin_bottom = max(0, margin)

    def set_title_content(self, content: str) -> None:
        self._card().title_content = content

    def set_title_colour(self, colour: tuple[int, int, int]) -> None:
        self._card().title_colour = colour

    def set_title_background_colour(
        self, colour: tuple[int, int, int] | None
    ) -> None:
        self._card().title_background_colour = colour

    def set_body_content(self, content: str) -> None:
        self._card().body_content = content

    def set_body_colour(self, colour: tuple[int, int, int]) -> None:
        self._card().body_colour = colour

    def set_body_background_colour(
        self, colour: tuple[int, int, int] | None
    ) -> None:
        self._card().body_background_colour = colour

    def set_background_colour(self, colour: tuple[int, int, int]) -> None:
        self._card().background_colour = colour

    def set_background_padding(self, padding: int) -> None:
        self._card().background_padding = max(0, padding)

    def set_border_colour(self, colour: tuple[int, int, int]) -> None:
        self._card().border_colour = colour

    def set_body_font_size(self, size: int) -> None:
        self._card().body_font_size = max(1, size)

    def step_body_font(self, *, delta: int) -> None:
        card = self._card()
        card.body_font = step_overlay_font(card.body_font, delta=delta)

    def set_opacity(self, pct: int) -> None:
        self._card().opacity_pct = max(0, min(100, pct))

    def set_border_width(self, width: int) -> None:
        self._card().border_width = max(0, width)

    def set_appear_at(self, appear_at: float) -> None:
        anim = self._card().animation
        if isinstance(anim, OverlayClosingAnimationRuntime):
            return
        anim.appear_at = max(0.0, appear_at)

    def ends_at_seconds(self) -> float:
        """The closing card's end time in seconds, with end of song resolved."""
        anim = self._card().animation
        if not isinstance(anim, OverlayClosingAnimationRuntime):
            return 0.0
        return closing_card_end_time(anim.ends_at, self._duration_sec)

    def last_second(self) -> float:
        """The latest a closing card can end: the song's last whole second."""
        return closing_card_last_second(self._duration_sec)

    def set_ends_at(self, ends_at: float) -> None:
        """End the closing card at *ends_at* whole seconds; the last second or
        later means end of song, which follows the song's length."""
        anim = self._card().animation
        if not isinstance(anim, OverlayClosingAnimationRuntime):
            return
        seconds = float(math.floor(max(0.0, ends_at)))
        anim.ends_at = None if seconds >= self.last_second() else seconds

    def step_ends_at(self, *, delta: float) -> None:
        self.set_ends_at(self.ends_at_seconds() + delta)

    def set_display_time(self, display_time: float) -> None:
        self._card().animation.display_time = max(0.0, display_time)


class OverlaysControls:
    """Parent overlays section mutations plus per-card controllers."""

    def __init__(
        self,
        session: TuningSession,
        duration_sec: float,
        history: EditHistory | None = None,
    ) -> None:
        self.session = session
        self.opening_card = OverlayCardControls(
            session, "opening_card", duration_sec, history
        )
        self.closing_card = OverlayCardControls(
            session, "closing_card", duration_sec, history
        )

    def card(self, name: str) -> OverlayCardControls:
        if name == "opening_card":
            return self.opening_card
        if name == "closing_card":
            return self.closing_card
        raise ValueError(f"unknown overlay card {name!r}")

    def set_locked(self, locked: bool) -> None:
        overlays = self.session.overlays
        if overlays.locked == locked:
            return
        overlays.locked = locked

    def toggle_locked(self) -> None:
        overlays = self.session.overlays
        overlays.locked = not overlays.locked

    def enter_preview(self) -> None:
        if self.session.overlay_preview:
            return
        self.session.overlay_preview = True

    def exit_preview(self) -> None:
        if not self.session.overlay_preview:
            return
        self.session.overlay_preview = False
