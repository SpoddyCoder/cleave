"""Render overlay row mutations for live tuning."""

from __future__ import annotations

import math
from typing import Literal

from cleave.config import (
    RENDER_OVERLAY_ANIMATION_TYPES,
    RENDER_OVERLAY_POSITIONS,
    RENDER_OVERLAY_SLIDE_DIRECTIONS,
)
from cleave.choice import step_choice
from cleave.config_schema.render.overlays import (
    RENDER_OVERLAY_ANIMATION_DURATION_MIN,
    RENDER_OVERLAY_ANIMATION_EASINGS,
)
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

CardName = Literal["opening_card", "closing_card"]


class OverlayCardControls:
    """Mutations for one overlay card's rows."""

    def __init__(
        self, session: TuningSession, card: CardName, duration_sec: float
    ) -> None:
        self.session = session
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

    def step_position(self, *, delta: int) -> None:
        card = self._card()
        card.position = step_choice(
            RENDER_OVERLAY_POSITIONS, card.position, delta
        )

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

    def set_background_margin(self, margin: int) -> None:
        self._card().background_margin = max(0, margin)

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

    def __init__(self, session: TuningSession, duration_sec: float) -> None:
        self.session = session
        self.opening_card = OverlayCardControls(
            session, "opening_card", duration_sec
        )
        self.closing_card = OverlayCardControls(
            session, "closing_card", duration_sec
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
