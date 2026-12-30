"""Menu bar focus and highlight. Keyboard and mouse both go through this state.

No ImGui and no GL. The shell host only draws what this records.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pygame

from cleave.layer_names import visualizer_name
from cleave.viz.commands import (
    MENUS,
    Command,
    CommandContext,
    Menu,
    MenuItem,
    MenuSeparator,
    MenuSubmenu,
    build_menus,
)

if TYPE_CHECKING:
    from cleave.viz.controls import TuningControls

_NAV_KEYS = frozenset(
    {
        pygame.K_LEFT,
        pygame.K_RIGHT,
        pygame.K_UP,
        pygame.K_DOWN,
        pygame.K_RETURN,
        pygame.K_KP_ENTER,
        pygame.K_ESCAPE,
    }
)


def menu_mnemonic(menu: Menu) -> str:
    """Lowercased Alt+letter mnemonic of a top menu, at ``menu.mnemonic_at``."""
    if not 0 <= menu.mnemonic_at < len(menu.label):
        return ""
    return menu.label[menu.mnemonic_at].lower()


def menu_index_for_mnemonic(
    menus: tuple[Menu, ...] | list[Menu],
    letter: str,
) -> int | None:
    """Index of the menu whose mnemonic matches ``letter``, or None."""
    needle = letter.lower()
    for index, menu in enumerate(menus):
        if menu_mnemonic(menu) == needle:
            return index
    return None


def menus_for_session(session: Any) -> tuple[Menu, ...]:
    """Menus for the live session.

    Layer number shortcuts use this session's z-order. Those commands are
    not menu rows.
    """
    slots = tuple(
        (slot, visualizer_name(session.layers[slot].name, session.layers[slot].stem))
        for slot in session.layer_z_order
    )
    if not slots:
        return MENUS
    return build_menus(slots)


def _command_indices(menu: Menu) -> list[int]:
    return [
        index
        for index, item in enumerate(menu.items)
        if not isinstance(item, MenuSeparator)
    ]


class MenuBarState:
    """Which top menu is current, whether its dropdown is open, and the highlight.

    A dropdown row that is a ``MenuSubmenu`` opens its commands beside it:
    ``submenu_open`` with ``sub_index`` the highlighted one (-1 for none).
    """

    def __init__(self) -> None:
        self.focused = False
        self.menu_index = 0
        self.dropdown_open = False
        self.item_index = 0
        self.submenu_open = False
        self.sub_index = -1
        self._alt_tap_pending = False

    def focus(self) -> bool:
        """Focus the bar without opening a dropdown. True when focus was gained."""
        if self.focused:
            return False
        self.focused = True
        self.menu_index = 0
        self.dropdown_open = False
        self.item_index = 0
        return True

    def blur(self) -> None:
        """Drop bar focus and close the dropdown. Clears a pending Alt tap."""
        self.focused = False
        self.dropdown_open = False
        self.close_submenu()
        self._alt_tap_pending = False

    def toggle_focus(self) -> bool:
        """F10. Return True when the bar is focused after the toggle."""
        if self.focused:
            self.blur()
            return False
        self.focus()
        return True

    def note_alt_keydown(self) -> None:
        self._alt_tap_pending = True

    def cancel_alt_tap(self) -> None:
        self._alt_tap_pending = False

    def complete_alt_tap(self) -> bool:
        """Alt KEYUP. Focus the bar only when no other key arrived since KEYDOWN."""
        if not self._alt_tap_pending:
            return False
        self._alt_tap_pending = False
        return self.focus()

    def highlighted_item(self, menus: tuple[Menu, ...] | list[Menu]) -> MenuItem | None:
        """The dropdown row the highlight is on, or None."""
        if not self.dropdown_open or not menus:
            return None
        menu = menus[self._clamped_menu_index(menus)]
        if self.item_index < 0 or self.item_index >= len(menu.items):
            return None
        return menu.items[self.item_index]

    def open_submenu_items(
        self, menus: tuple[Menu, ...] | list[Menu]
    ) -> tuple[Command, ...]:
        """Commands of the open submenu, or none."""
        item = self.highlighted_item(menus)
        if not self.submenu_open or not isinstance(item, MenuSubmenu):
            return ()
        return item.items

    def highlighted_command(self, menus: tuple[Menu, ...] | list[Menu]) -> Command | None:
        item = self.highlighted_item(menus)
        if isinstance(item, MenuSubmenu):
            sub = self.open_submenu_items(menus)
            if 0 <= self.sub_index < len(sub):
                return sub[self.sub_index]
            return None
        if isinstance(item, MenuSeparator):
            return None
        return item

    def open_submenu(
        self,
        menus: tuple[Menu, ...] | list[Menu],
        ctx: CommandContext | None = None,
    ) -> bool:
        """Open the highlighted row's submenu. True when it is a submenu.

        With *ctx* (the keyboard) the highlight starts on the checked command,
        or the first; without it (the pointer) on none.
        """
        item = self.highlighted_item(menus)
        if not isinstance(item, MenuSubmenu):
            return False
        self.submenu_open = True
        self.sub_index = -1
        if ctx is not None and item.items:
            self.sub_index = next(
                (
                    index
                    for index, command in enumerate(item.items)
                    if command.checked is not None and command.checked(ctx)
                ),
                0,
            )
        return True

    def close_submenu(self) -> None:
        self.submenu_open = False
        self.sub_index = -1

    def handle_keydown(
        self,
        key: int,
        menus: tuple[Menu, ...] | list[Menu],
        ctx: CommandContext,
        controls: TuningControls,
    ) -> bool:
        """Consume arrows, Enter, and Esc while the bar is focused.

        Any other key drops focus and returns False so the existing handlers
        still see it. Enter closes the dropdown before ``run``.
        """
        if not self.focused:
            return False
        if key not in _NAV_KEYS:
            self.blur()
            return False
        if not menus:
            if key == pygame.K_ESCAPE:
                self.blur()
            return True
        self.menu_index = self._clamped_menu_index(menus)
        if key == pygame.K_LEFT:
            if self.submenu_open:
                self.close_submenu()
            else:
                self._move_menu(-1, menus)
        elif key == pygame.K_RIGHT:
            if self.submenu_open or not self.open_submenu(menus, ctx):
                self._move_menu(1, menus)
        elif key == pygame.K_UP:
            self._move_item(-1, menus)
        elif key == pygame.K_DOWN:
            self._move_item(1, menus)
        elif key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            if not self.dropdown_open:
                self._open_dropdown(menus, last=False)
            elif self.submenu_open or not self.open_submenu(menus, ctx):
                self._activate(menus, ctx, controls)
        elif key == pygame.K_ESCAPE:
            if self.submenu_open:
                self.close_submenu()
            elif self.dropdown_open:
                self.dropdown_open = False
            else:
                self.blur()
        return True

    def open_menu(self, index: int, menus: tuple[Menu, ...] | list[Menu]) -> None:
        """Focus the bar and open this menu on its first command.

        A second call leaves the dropdown open. Cancels a pending Alt tap so
        Alt keyup does not treat the chord as a bare Alt tap.
        """
        self.cancel_alt_tap()
        if not menus:
            return
        self.focused = True
        self.menu_index = index % len(menus)
        self._open_dropdown(menus, last=False)

    def click_top(self, index: int, menus: tuple[Menu, ...] | list[Menu]) -> None:
        """Toggle the dropdown under a top label.

        A mouse open focuses the bar and leaves no keyboard row. Arrow keys
        seed the highlight afterwards. A click on the open label closes the
        dropdown.
        """
        if not menus:
            return
        index = index % len(menus)
        self.focused = True
        self.close_submenu()
        if self.dropdown_open and self.menu_index == index:
            self.dropdown_open = False
            return
        self.menu_index = index
        self.dropdown_open = True
        self.item_index = -1

    def hover_top(self, index: int, menus: tuple[Menu, ...] | list[Menu]) -> None:
        """Switch the open dropdown to the top label under the pointer.

        Does nothing while no dropdown is open: only a click opens a menu.
        """
        if not menus or not self.dropdown_open:
            return
        index = index % len(menus)
        if self.menu_index == index:
            return
        self.menu_index = index
        self.item_index = -1
        self.close_submenu()

    def hover_item(
        self, item_index: int | None, menus: tuple[Menu, ...] | list[Menu]
    ) -> None:
        """Highlight the dropdown row the pointer just moved onto.

        None (a disabled row, a separator, or off the rows) clears the
        highlight, like a context menu, unless a submenu is open: the pointer
        is on its way there. A submenu row opens its submenu; any other row
        closes it.
        """
        if not self.dropdown_open:
            return
        if item_index is None:
            if not self.submenu_open:
                self.item_index = -1
            return
        self.item_index = item_index
        self.close_submenu()
        self.open_submenu(menus)

    def hover_sub_item(self, sub_index: int | None) -> None:
        """Highlight the submenu row the pointer just moved onto."""
        if self.submenu_open:
            self.sub_index = -1 if sub_index is None else sub_index

    def click_item(
        self,
        menu_index: int,
        item_index: int,
        menus: tuple[Menu, ...] | list[Menu],
        ctx: CommandContext,
        controls: TuningControls,
    ) -> None:
        """Highlight the row. Enabled rows use the same close-then-run path as Enter."""
        if not menus:
            return
        self.focused = True
        self.menu_index = menu_index % len(menus)
        self.dropdown_open = True
        self.item_index = item_index
        if self.open_submenu(menus):
            return
        self._activate(menus, ctx, controls)

    def click_sub_item(
        self,
        sub_index: int,
        menus: tuple[Menu, ...] | list[Menu],
        ctx: CommandContext,
        controls: TuningControls,
    ) -> None:
        """Run the submenu row like Enter on it."""
        if not self.submenu_open:
            return
        self.sub_index = sub_index
        self._activate(menus, ctx, controls)

    def _clamped_menu_index(self, menus: tuple[Menu, ...] | list[Menu]) -> int:
        if not menus:
            return 0
        return self.menu_index % len(menus)

    def _move_menu(self, delta: int, menus: tuple[Menu, ...] | list[Menu]) -> None:
        count = len(menus)
        self.menu_index = (self.menu_index + delta) % count
        if self.dropdown_open:
            self._open_dropdown(menus, last=False)

    def _move_item(self, delta: int, menus: tuple[Menu, ...] | list[Menu]) -> None:
        if self.submenu_open:
            count = len(self.open_submenu_items(menus))
            if count:
                if self.sub_index < 0:
                    self.sub_index = count - 1 if delta < 0 else 0
                else:
                    self.sub_index = (self.sub_index + delta) % count
            return
        menu = menus[self.menu_index]
        indices = _command_indices(menu)
        if not indices:
            self.dropdown_open = True
            return
        if not self.dropdown_open:
            self._open_dropdown(menus, last=delta < 0)
            return
        if self.item_index not in indices:
            self.item_index = indices[-1] if delta < 0 else indices[0]
            return
        position = indices.index(self.item_index)
        self.item_index = indices[(position + delta) % len(indices)]

    def _open_dropdown(self, menus: tuple[Menu, ...] | list[Menu], *, last: bool) -> None:
        self.dropdown_open = True
        self.close_submenu()
        indices = _command_indices(menus[self.menu_index])
        if not indices:
            self.item_index = 0
            return
        self.item_index = indices[-1] if last else indices[0]

    def _activate(
        self,
        menus: tuple[Menu, ...] | list[Menu],
        ctx: CommandContext,
        controls: TuningControls,
    ) -> None:
        command = self.highlighted_command(menus)
        if command is None:
            return
        # One a take keeps waiting says so when run.
        if not command.enabled(ctx) and command.wait_reason(ctx) is None:
            return
        self.dropdown_open = False
        self.close_submenu()
        self.focused = False
        self._alt_tap_pending = False
        command.run(controls)
