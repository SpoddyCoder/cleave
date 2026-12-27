"""A layer's own colour: hue, saturation, and tint, the same for the whole song."""

from __future__ import annotations

from dataclasses import dataclass

LAYER_TINT_AMOUNT_PCT_MAX = 100


@dataclass(frozen=True)
class LayerColour:
    """How a layer's picture is recoloured before the layers are stacked.

    ``tint`` is None for no tint. ``tint_amount_pct`` is kept either way, so
    it is there when a tint is picked again.
    """

    hue_deg: int = 0
    saturation_pct: int = 100
    tint: tuple[int, int, int] | None = None
    tint_amount_pct: int = LAYER_TINT_AMOUNT_PCT_MAX

    @property
    def neutral(self) -> bool:
        """True when the picture would come out as it went in."""
        return (
            self.hue_deg == 0
            and self.saturation_pct == 100
            and (self.tint is None or self.tint_amount_pct == 0)
        )


NEUTRAL_LAYER_COLOUR = LayerColour()


def clamp_tint_amount_pct(value: float) -> int:
    return max(0, min(LAYER_TINT_AMOUNT_PCT_MAX, int(value)))
