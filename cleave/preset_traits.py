"""Measured preset traits and the fill bands Generate's fill budget reads from them.

``scripts/measure_preset_traits.py`` measures them once, and the results ship
with Cleave. Fill is the mean share of the frame a preset lights up on music.
Bands are worked out here, never stored, so the cut-offs can move without
measuring again.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from functools import lru_cache
from pathlib import Path
from typing import Literal

from cleave.paths import resource_dir

FillBand = Literal["mostly black", "medium", "full"]

FILL_BANDS: tuple[FillBand, ...] = ("mostly black", "medium", "full")
"""From the emptiest frame to the fullest."""

MEDIUM_FILL = 0.45
"""Fill at and above this is medium; below it, mostly black."""

FULL_FILL = 0.75
"""Fill at and above this is full."""

UNKNOWN_BAND: FillBand = "medium"
"""What a preset nobody has measured counts as."""

BandOf = Callable[[Path], FillBand]


def traits_path() -> Path:
    """The traits file that ships with Cleave."""
    return resource_dir() / "assets" / "preset-screening" / "preset-traits.json"


def fill_band(fill: float | None) -> FillBand:
    if fill is None:
        return UNKNOWN_BAND
    if fill >= FULL_FILL:
        return "full"
    return "medium" if fill >= MEDIUM_FILL else "mostly black"


@lru_cache(maxsize=1)
def shipped_fill() -> Mapping[str, float]:
    """Fill by preset content hash, for every preset measured."""
    data = json.loads(traits_path().read_text(encoding="utf-8"))
    column = data["traits"].index("fill")
    return {digest: float(row[column]) for digest, row in data["presets"].items()}


def band_lookup(
    fill: Mapping[str, float], hash_of: Callable[[Path], str | None]
) -> BandOf:
    """Each preset file's band, from the *fill* measured for its content hash."""

    def band(path: Path) -> FillBand:
        digest = hash_of(path)
        return UNKNOWN_BAND if digest is None else fill_band(fill.get(digest))

    return band
