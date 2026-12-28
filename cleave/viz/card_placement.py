"""Where each overlay item sits on the frame, from the live session."""

from __future__ import annotations

from dataclasses import replace

from cleave.config import RenderOverlayCardConfig
from cleave.config_schema.render.overlays import OverlayCardName
from cleave.placement import CardPlacement, Placement
from cleave.viz.overlay_card_layout import card_rest_box, card_size
from cleave.viz.overlay_cards import build_live_overlay_config
from cleave.viz.session import TuningSession


def config_size(
    session: TuningSession,
    cfg: RenderOverlayCardConfig,
    placement: CardPlacement | None = None,
) -> tuple[float, float]:
    """The width and height of *cfg*'s card as shares of the frame, from its text.

    *placement* measures it with that scale and wrap width instead of its own.
    """
    resolution = session.project.resolution
    if placement is not None:
        cfg = replace(cfg, placement=placement)
    return card_size(cfg, resolution.width, resolution.height)


def config_box_at_rest(
    session: TuningSession, cfg: RenderOverlayCardConfig
) -> Placement:
    """The card's box once its animation has settled, on or off screen now."""
    resolution = session.project.resolution
    return card_rest_box(cfg, resolution.width, resolution.height)


def card_box_at_rest(session: TuningSession, card: OverlayCardName) -> Placement:
    return config_box_at_rest(
        session, build_live_overlay_config(getattr(session.overlays, card))
    )
