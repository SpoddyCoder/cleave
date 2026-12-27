"""Where each session layer is drawn: the one reader of its placement."""

from __future__ import annotations

from cleave.placement import Placement
from cleave.viz.editor_mode_controls import stack_layout_active
from cleave.viz.layer import StemLayer
from cleave.viz.session import TuningSession


def placement_at(session: TuningSession, slot: str, t_sec: float) -> Placement | None:
    """*slot*'s box at *t_sec*, or None for the full frame.

    Everything on the frame path asks here instead of reading the layer's
    fields. A layer keeps one box for the whole song, so *t_sec* does not
    matter yet. Presets are always judged full frame, so preset curation and a
    layer the preset browser auditions give None, as does the split layout,
    where each layer fills its region.
    """
    del t_sec
    if session.audition is not None or not stack_layout_active(session):
        return None
    layer = session.layers[slot]
    return layer.placement if layer.placed else None


def apply_layer_placements(
    session: TuningSession, layers_by_slot: dict[str, StemLayer], t_sec: float
) -> None:
    """Give each layer's framebuffer the box it is drawn in this frame."""
    for slot, layer in layers_by_slot.items():
        layer.fbo.placement = placement_at(session, slot, t_sec)
        layer.fbo.edge_softness = session.layers[slot].edge_softness_pct / 100.0
