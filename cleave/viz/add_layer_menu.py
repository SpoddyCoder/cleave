"""The Add layer menu: Visualizer, Text, or Credits card.

It opens against the button that asked for it.

The + on the navigator's Layers row and Ctrl+L open it from that row, which may
be scrolled out of view, so ``open_from_row`` only asks: the navigator brings
the row into view as it draws, then calls ``open_asked``. The Layers page's
button opens it at once. No ImGui here.
"""

from __future__ import annotations

from cleave.viz.context_menu import ContextMenuState
from cleave.viz.layer_row_controls import LayerRowControls
from cleave.viz.layer_row_menu import add_items

ButtonRect = tuple[int, int, int, int]


class AddLayerMenu:
    """Where the menu's two buttons are, and whether it waits for the navigator."""

    def __init__(self, menu: ContextMenuState, layers: LayerRowControls) -> None:
        self._menu = menu
        self._layers = layers
        # Screen (x, y, w, h) of each button in the last draw, or None.
        self.row_button: ButtonRect | None = None
        self.page_button: ButtonRect | None = None
        # The menu opens from the Layers row on its next draw.
        self.asked = False
        self._keyboard = False

    def open_from_row(self, *, keyboard: bool = False) -> None:
        """Open from the Layers row's + once it is in view. From the keyboard,
        the first item starts highlighted."""
        self.asked = True
        self._keyboard = keyboard

    def open_asked(self) -> None:
        """The Layers row is in view: open the menu ``open_from_row`` asked for."""
        self.asked = False
        self._menu.open_from_button(
            lambda: add_items(self._layers, "layers.add"),
            lambda: self.row_button,
            keyboard=self._keyboard,
        )

    def open_from_page(self) -> None:
        """Open from the Layers page's Add layer button."""
        self._menu.open_from_button(
            lambda: add_items(self._layers, "layers.add"), lambda: self.page_button
        )
