"""Where each overlay card sits on the frame, from the live session."""

from __future__ import annotations

from dataclasses import replace

from cleave.config_schema.render.overlays import OverlayCardName
from cleave.placement import CardPlacement, Placement
from cleave.viz.editor_mode_controls import render_sections_active
from cleave.viz.overlay_card_layout import card_rest_box, card_size
from cleave.viz.overlay_cards import build_live_overlay_config
from cleave.viz.session import OverlayCardRuntime, TuningSession


def live_card_size(
    session: TuningSession,
    card: OverlayCardName,
    placement: CardPlacement | None = None,
) -> tuple[float, float]:
    """The card's width and height as shares of the frame, from its text.

    *placement* measures it with that scale and wrap width instead of its own.
    """
    resolution = session.project.resolution
    cfg = build_live_overlay_config(getattr(session.overlays, card))
    if placement is not None:
        cfg = replace(cfg, placement=placement)
    return card_size(cfg, resolution.width, resolution.height)


def card_box_at_rest(session: TuningSession, card: OverlayCardName) -> Placement:
    """The card's box once its animation has settled, on or off screen now."""
    resolution = session.project.resolution
    return runtime_box_at_rest(
        getattr(session.overlays, card), resolution.width, resolution.height
    )


def runtime_box_at_rest(
    card: OverlayCardRuntime, frame_width: int, frame_height: int
) -> Placement:
    """``card_box_at_rest`` for a card and output size taken from the view state."""
    return card_rest_box(build_live_overlay_config(card), frame_width, frame_height)


def card_drawn(session: TuningSession, card: OverlayCardName) -> bool:
    """False for a card that is off, and for both in preset curation."""
    return render_sections_active(session) and getattr(session.overlays, card).enabled
