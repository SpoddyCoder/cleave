"""Measured preset traits and the fill bands Generate's fill budget reads from them.

``scripts/measure_preset_traits.py`` measures them. Fill is the mean share of
the frame a preset lights up on music. Bands are worked out here, never
stored, so the cut-offs can move without measuring again.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Mapping
from functools import lru_cache
from pathlib import Path
from typing import Literal

from cleave.preset_library import preset_hash

FillBand = Literal["mostly black", "medium", "full"]

FILL_BANDS: tuple[FillBand, ...] = ("mostly black", "medium", "full")
"""From the emptiest frame to the fullest."""

MEDIUM_FILL = 0.45
"""Fill at and above this is medium; below it, mostly black."""

FULL_FILL = 0.75
"""Fill at and above this is full."""

UNKNOWN_BAND: FillBand = "medium"
"""What a preset nobody has measured counts as."""

FILL_BUDGET_ENV = "CLEAVE_FILL_BUDGET"
"""Developer switch for the fill budget trial: the path of a traits file. Unset
means Generate has no budget."""

BandOf = Callable[[Path], FillBand]


def fill_band(fill: float | None) -> FillBand:
    if fill is None:
        return UNKNOWN_BAND
    if fill >= FULL_FILL:
        return "full"
    return "medium" if fill >= MEDIUM_FILL else "mostly black"


def load_fill(path: Path) -> dict[str, float]:
    """Fill by preset content hash, from the measuring script's results file.
    Presets it could not measure are left out."""
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    return {row["hash"]: float(row["fill"]) for row in rows if "fill" in row}


@lru_cache(maxsize=None)
def _hash_of(path: Path) -> str | None:
    try:
        return preset_hash(path)
    except OSError:
        return None


def band_lookup(
    fill: Mapping[str, float], tagged: Mapping[str, FillBand] | None = None
) -> BandOf:
    """Each preset file's band: from *tagged* first, else from its *fill*."""

    def band(path: Path) -> FillBand:
        digest = _hash_of(path)
        if digest is None:
            return UNKNOWN_BAND
        if tagged is not None and digest in tagged:
            return tagged[digest]
        return fill_band(fill.get(digest))

    return band


def budget_bands_from_env() -> BandOf | None:
    """The bands to budget with, or None while the developer switch is off."""
    source = os.environ.get(FILL_BUDGET_ENV)
    return band_lookup(load_fill(Path(source))) if source else None
