"""The placement grid: a popover of nine squares that moves the selected box.

It opens from the button on a page's Placement heading and stays up until a press
outside it, Esc, or a page with another box. No ImGui here:
``shell_placement_grid.py`` draws it and reads the pointer.
"""

from __future__ import annotations

from typing import Literal

import pygame

from cleave.placement import FULL_FRAME, PLACEMENT_SPOTS, Placement, PlacementSpot
from cleave.viz.key_repeat import mod_alt, mod_ctrl
from cleave.viz.placement_controls import PlacementControls, PlacementTarget

FILL = "full-frame"
GridChoice = PlacementSpot | Literal["full-frame"]

GRID_COLUMNS = 3
_CENTRE = PLACEMENT_SPOTS.index("centre")
_ARROWS = {
    pygame.K_LEFT: (-1, 0),
    pygame.K_RIGHT: (1, 0),
    pygame.K_UP: (0, -1),
    pygame.K_DOWN: (0, 1),
}
# Two boxes closer than this share a place. Saved positions keep four decimals.
_SAME = 0.0005


def _same_place(a: Placement, b: Placement) -> bool:
    return abs(a.x - b.x) < _SAME and abs(a.y - b.y) < _SAME


class PlacementGrid:
    """Whether the grid is open, what is highlighted on it, and what a press does."""

    def __init__(self, placement: PlacementControls) -> None:
        self._placement = placement
        # The item it opened for. None while closed.
        self._key: tuple[str, str] | None = None
        # Counts opens, so the surface can tell a new one from the last.
        self.generation = 0
        self.highlight: GridChoice | None = None
        # Screen (x, y, w, h) of its button in the last draw, or None.
        self.button_rect: tuple[int, int, int, int] | None = None

    @property
    def is_open(self) -> bool:
        """Closes itself once its item is no longer the one shown in a box."""
        if self._key is None:
            return False
        target = self._placement.target()
        if target is None or target.key != self._key:
            self.close()
            return False
        return True

    def open(self) -> None:
        """Open for the selected item, unless it has no box or is locked."""
        target = self._placement.target()
        if target is None or target.locked:
            return
        self._key = target.key
        self.highlight = None
        self.generation += 1

    def close(self) -> None:
        self._placement.end_pick()
        self._key = None
        self.highlight = None

    def _target(self) -> PlacementTarget | None:
        return self._placement.target() if self.is_open else None

    def box(self) -> Placement | None:
        """The item's box, to outline on the grid."""
        target = self._target()
        return None if target is None else target.box()

    @property
    def can_fill_frame(self) -> bool:
        target = self._target()
        return target is not None and target.can_fill_frame

    def live_choices(self) -> frozenset[GridChoice]:
        """What a press can do now. A direction the box already fills has
        nowhere to go, so only its middle line is left."""
        target = self._target()
        if target is None or target.locked:
            return frozenset()
        centre = target.box_of(target.at_spot("centre"))
        corner = target.box_of(target.at_spot("top-left"))
        across = abs(corner.x - centre.x) >= _SAME
        down = abs(corner.y - centre.y) >= _SAME
        live: set[GridChoice] = set()
        if across or down:
            live.update(
                spot
                for index, spot in enumerate(PLACEMENT_SPOTS)
                if (across or index % GRID_COLUMNS == 1)
                and (down or index // GRID_COLUMNS == 1)
            )
        if target.can_fill_frame:
            live.add(FILL)
        return frozenset(live)

    def current(self) -> GridChoice | None:
        """The choice the box already sits at, if any."""
        target = self._target()
        if target is None:
            return None
        box = target.box()
        if target.can_fill_frame and box == FULL_FRAME:
            return FILL
        live = self.live_choices()
        for spot in PLACEMENT_SPOTS:
            if spot in live and _same_place(target.box_of(target.at_spot(spot)), box):
                return spot
        return None

    def preview_box(self) -> Placement | None:
        """Where the highlighted choice would put the box, or None when it is there."""
        choice = self.highlight
        target = self._target()
        if (
            target is None
            or choice is None
            or choice not in self.live_choices()
            or choice == self.current()
        ):
            return None
        return FULL_FRAME if choice == FILL else target.box_of(target.at_spot(choice))

    def pick(self, choice: GridChoice) -> None:
        """Put the box there. Picks up to ``release`` undo as one step."""
        if choice in self.live_choices():
            self._placement.pick_spot(None if choice == FILL else choice)

    def release(self) -> None:
        self._placement.end_pick()

    def handle_keydown(self, event: pygame.event.Event) -> bool:
        """Arrows, Enter, and Esc. Space, Undo, and Redo go on to the editor,
        and every other key is taken while the grid is open; dispatch lets Save
        and Quit past."""
        if not self.is_open:
            return False
        key, mod = event.key, getattr(event, "mod", 0)
        if mod_ctrl(mod):
            return key not in (pygame.K_z, pygame.K_y)
        if key == pygame.K_SPACE:
            return False
        if key == pygame.K_ESCAPE:
            self.close()
        elif key in _ARROWS and not mod_alt(mod):
            self._step(*_ARROWS[key])
        elif key in (pygame.K_RETURN, pygame.K_KP_ENTER) and self.highlight is not None:
            self.pick(self.highlight)
            self.release()
        return True

    def _step(self, across: int, down: int) -> None:
        """Move the highlight to the next live square, or to and from Full frame.

        The first arrow shows where the box is now, or the middle.
        """
        live = self.live_choices()
        if self.highlight is None:
            start = self.current() or "centre"
            self.highlight = start if start in live else FILL if FILL in live else None
            return
        if self.highlight == FILL:
            if down >= 0:
                return
            index = _CENTRE + 2 * GRID_COLUMNS
        else:
            index = PLACEMENT_SPOTS.index(self.highlight)
        column, row = index % GRID_COLUMNS, index // GRID_COLUMNS
        while True:
            column, row = column + across, row + down
            if not (0 <= column < GRID_COLUMNS and 0 <= row < GRID_COLUMNS):
                break
            spot = PLACEMENT_SPOTS[row * GRID_COLUMNS + column]
            if spot in live:
                self.highlight = spot
                return
        if down > 0 and FILL in live:
            self.highlight = FILL
