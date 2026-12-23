"""The timeline's snap settings: the beat or bar grid, and song markers.

Grid snap (``placement_snap``) moves new clips, song markers, takes, and
dragged clips onto beats or bars. Marker snap (``marker_snap``) pulls a
dragged clip's edges onto a song marker when they come near one. The
inspector rows, the strip's grid button, and the snap key all change them
here, so turning snap back on restores the last choice.
"""

from __future__ import annotations

from collections.abc import Sequence

from cleave.config_schema.timeline import TimelinePlacementSnap
from cleave.viz.session import TimelineRuntime

_GRID_SNAP_NAMES: dict[str, str] = {"beat": "beats", "bar": "bars"}


def _remember(tl: TimelineRuntime) -> None:
    if tl.placement_snap != "off" or tl.marker_snap:
        tl.last_snap = (tl.placement_snap, tl.marker_snap)


def set_placement_snap(tl: TimelineRuntime, mode: TimelinePlacementSnap) -> None:
    _remember(tl)
    tl.placement_snap = mode


def set_marker_snap(tl: TimelineRuntime, on: bool) -> None:
    _remember(tl)
    tl.marker_snap = on


def snap_active(tl: TimelineRuntime, *, has_grid: bool) -> bool:
    """Whether anything snaps. Without detected beats, grid snap does nothing."""
    return tl.marker_snap or (has_grid and tl.placement_snap != "off")


def toggle_snap(tl: TimelineRuntime, *, has_grid: bool) -> bool:
    """Turn all snapping off, or the last choice back on. False when nothing can snap."""
    if snap_active(tl, has_grid=has_grid):
        _remember(tl)
        tl.placement_snap, tl.marker_snap = "off", False
        return True
    mode, marker = tl.last_snap
    if not has_grid and not marker:
        return False
    tl.placement_snap, tl.marker_snap = mode, marker
    return True


def snap_summary(tl: TimelineRuntime, *, has_grid: bool) -> str:
    """What snaps now, such as "Snap: bars, song markers"."""
    names: list[str] = []
    if has_grid and tl.placement_snap != "off":
        names.append(_GRID_SNAP_NAMES[tl.placement_snap])
    if tl.marker_snap:
        names.append("song markers")
    return "Snap: " + (", ".join(names) or "off")


def marker_snap_start(
    start: float,
    offsets: Sequence[float],
    marker_times: Sequence[float],
    tolerance_sec: float,
) -> float | None:
    """*start* moved so one of the points at ``start + offset`` lands on a marker.

    The nearest marker within *tolerance_sec* of any point wins; None when
    none is that close.
    """
    best: tuple[float, float] | None = None
    for offset in offsets:
        for marker in marker_times:
            distance = abs(marker - (start + offset))
            if distance <= tolerance_sec and (best is None or distance < best[0]):
                best = (distance, marker - offset)
    return None if best is None else best[1]
