"""Render overlay row mutations for live tuning."""

from __future__ import annotations

from typing import Any

from cleave.config import RenderOverlayCardConfig
from cleave.viz.card_look_controls import CardLookControls
from cleave.viz.edit_history import EditHistory
from cleave.viz.fonts import step_overlay_font
from cleave.viz.overlay_cards import (
    build_live_overlay_config,
    closing_card_end_time,
)
from cleave.viz.overlay_items import text_layer_id_of
from cleave.viz.session import (
    OverlayCardRuntime,
    OverlayClosingAnimationRuntime,
    TuningSession,
)
from cleave.viz.text_layer_controls import TextLayersControls


class OverlayCardControls(CardLookControls):
    """Edits to the opening or closing card."""

    noun = "card"
    wrap_label = "Wrap card text"

    def _card(self) -> OverlayCardRuntime:
        return getattr(self.session.overlays, self.key)

    def look(self) -> OverlayCardRuntime:
        return self._card()

    def _set(self, **values: Any) -> None:
        card = self._card()
        for name, value in values.items():
            setattr(card, name, value)

    def _set_animation(self, **values: Any) -> None:
        animation = self._card().animation
        for name, value in values.items():
            setattr(animation, name, value)

    def _config(self) -> RenderOverlayCardConfig:
        return build_live_overlay_config(self._card())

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

    @property
    def song_duration(self) -> float:
        return self._duration_sec

    def time(self) -> float:
        """When the opening card appears, or the closing card is gone."""
        anim = self._card().animation
        if isinstance(anim, OverlayClosingAnimationRuntime):
            return closing_card_end_time(anim.ends_at, self._duration_sec)
        return anim.appear_at

    def set_time(self, t_sec: float) -> None:
        """Set ``time``, kept inside the song."""
        t_sec = round(max(0.0, min(self._duration_sec, t_sec)), 3)
        anim = self._card().animation
        if isinstance(anim, OverlayClosingAnimationRuntime):
            anim.ends_at = t_sec
        else:
            anim.appear_at = t_sec

    def set_display_time(self, display_time: float) -> None:
        self._card().animation.display_time = max(0.0, display_time)


class OverlaysControls:
    """Parent overlays section mutations plus per-card controllers."""

    def __init__(
        self,
        session: TuningSession,
        duration_sec: float,
        history: EditHistory | None = None,
        *,
        text_layers: TextLayersControls | None = None,
    ) -> None:
        self.session = session
        self.text_layers = text_layers or TextLayersControls(
            session, duration_sec, history
        )
        self.opening_card = OverlayCardControls(
            session, "opening_card", duration_sec, history
        )
        self.closing_card = OverlayCardControls(
            session, "closing_card", duration_sec, history
        )

    def item(self, key: str) -> CardLookControls:
        """The controls for a card, or for a text layer by its overlay item key."""
        layer_id = text_layer_id_of(key)
        return self.card(key) if layer_id is None else self.text_layers.layer(layer_id)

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
