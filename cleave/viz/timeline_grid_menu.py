"""The menu of the timeline strip's grid button: show the grid, and what snaps.

Its settings keep the menu open, so several can be changed in one visit. Only
the link to the settings page closes it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from cleave.config_schema.timeline import (
    TIMELINE_PLACEMENT_SNAP_OPTIONS,
    TimelinePlacementSnap,
)
from cleave.viz.context_menu import (
    CONTEXT_SEPARATOR,
    ContextMenuEntry,
    ContextMenuItem,
    ContextMenuProvider,
)
from cleave.viz.placement_snap import set_marker_snap, set_placement_snap, snap_active

if TYPE_CHECKING:
    from cleave.viz.controls import TuningControls
    from cleave.viz.timeline_controls import TimelineControls

GRID_PAGE_ID = "timeline.grid"
_SNAP_LABELS: dict[str, str] = {
    "off": "No grid snap",
    "beat": "Snap to beats",
    "bar": "Snap to bars",
}
_LOCKED_HINT = "Unlock the timeline to change this"
_NO_BEATS_HINT = "No beats were detected in this song"


def timeline_grid_menu(
    controls: TuningControls, timeline: TimelineControls
) -> ContextMenuProvider:
    """Show grid, the grid snap choices, the song marker settings, and the page."""

    def entries() -> tuple[ContextMenuEntry, ...]:
        tl = controls.session.timeline
        has_grid = timeline.has_beat_grid
        locked = _LOCKED_HINT if tl.locked else None
        grid_hint = locked or (None if has_grid else _NO_BEATS_HINT)

        def toggle_grid() -> None:
            tl.show_bar_grid = not tl.show_bar_grid

        def toggle_move_clips() -> None:
            tl.markers_move_clips = not tl.markers_move_clips

        def snap_item(mode: TimelinePlacementSnap) -> ContextMenuItem:
            return ContextMenuItem(
                id=f"timeline.grid.snap.{mode}",
                label=_SNAP_LABELS[mode],
                run=lambda: set_placement_snap(tl, mode),
                enabled=grid_hint is None,
                checked=tl.placement_snap == mode,
                hint=grid_hint,
                keeps_open=True,
            )

        return (
            ContextMenuItem(
                id="timeline.grid.show",
                label="Show grid",
                run=toggle_grid,
                enabled=grid_hint is None,
                checked=tl.show_bar_grid,
                hint=grid_hint,
                keeps_open=True,
            ),
            CONTEXT_SEPARATOR,
            *(snap_item(mode) for mode in TIMELINE_PLACEMENT_SNAP_OPTIONS),
            CONTEXT_SEPARATOR,
            ContextMenuItem(
                id="timeline.grid.snap.markers",
                label="Snap to song markers",
                run=lambda: set_marker_snap(tl, not tl.marker_snap),
                enabled=locked is None,
                checked=tl.marker_snap,
                hint=locked,
                keeps_open=True,
            ),
            ContextMenuItem(
                id="timeline.grid.markers_move_clips",
                label="Move clips with song markers",
                run=toggle_move_clips,
                enabled=locked is None,
                checked=tl.markers_move_clips,
                hint=locked,
                keeps_open=True,
            ),
            CONTEXT_SEPARATOR,
            ContextMenuItem(
                id="timeline.grid.toggle_snap",
                label=(
                    "Turn snap off"
                    if snap_active(tl, has_grid=has_grid)
                    else "Turn snap on"
                ),
                run=timeline.toggle_snap,
                enabled=locked is None,
                shortcut="G",
                hint=locked,
                keeps_open=True,
            ),
            ContextMenuItem(
                id="timeline.grid.settings",
                label="Beat / Bar Grid settings",
                run=lambda: controls.navigator.follow_link(GRID_PAGE_ID),
            ),
        )

    return entries
