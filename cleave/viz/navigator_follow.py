"""Keeps the navigator tree small: open what is selected, close the rest."""

from __future__ import annotations

from collections.abc import Callable

from cleave.config_schema.editor import NavigatorSections, navigator_follows_selection
from cleave.viz.navigator import ancestor_ids, initial_expanded_ids, open_ids_for
from cleave.viz.editor_mode_controls import is_preset_curation_mode
from cleave.viz.session import TuningSession
from cleave.viz.shell_focus import ShellFocusState

# How long the selection rests after an arrow key before the tree moves, so a
# held key runs down the rows without sections opening and closing under it.
FOLLOW_KEY_PAUSE_SEC = 0.35


class NavigatorFollow:
    """Moves ``nav_expanded`` with the selected page, unless sections stay open.

    ``tick`` compares the selection with the one the tree was last set for, so
    a page opened from anywhere (a click, a tab, Back, the strip) is followed.
    Between changes the user's own opening and closing stands.
    """

    def __init__(
        self,
        focus: ShellFocusState,
        session: Callable[[], TuningSession],
        mode: Callable[[], NavigatorSections],
    ) -> None:
        self._focus = focus
        self._session = session
        self._mode = mode
        self._followed: tuple[str, bool] | None = None
        self._was_following = False
        self._deferred_id: str | None = None
        self._pause_sec = 0.0
        # True while a layer row is being dragged, so no row moves under it.
        self.dragging = False

    @property
    def following(self) -> bool:
        return navigator_follows_selection(self._mode())

    def defer(self) -> None:
        """Wait for the keys to rest before following the current selection."""
        self._deferred_id = self._focus.selected_id
        self._pause_sec = FOLLOW_KEY_PAUSE_SEC

    def skip(self) -> None:
        """Leave the tree as it is for the current selection."""
        self._followed = self._key()

    def apply(self) -> bool:
        """Follow the current selection now. True when the tree changed."""
        if not self.following:
            return False
        self._followed = self._key()
        self._deferred_id = None
        target = set(open_ids_for(self._focus.selected_id))
        if self._curating():
            target.add("layers")
        if target == self._focus.nav_expanded:
            return False
        self._focus.nav_expanded = target
        return True

    def tick(self, dt_sec: float, *, held: bool = False) -> None:
        """Follow a changed selection, unless *held* or a drag is on."""
        if not self.following:
            if self._was_following:
                # Back to sections that stay open: as a project opens.
                self._was_following = False
                self._focus.nav_expanded |= initial_expanded_ids(self._session())
                self._focus.nav_expanded |= ancestor_ids(self._focus.selected_id)
            return
        if not self._was_following:
            self._was_following = True
            self._followed = None
        if self._followed == self._key() or held or self.dragging:
            return
        if self._deferred_id == self._focus.selected_id:
            self._pause_sec -= dt_sec
            if self._pause_sec > 0.0:
                return
        self.apply()

    def _curating(self) -> bool:
        return is_preset_curation_mode(self._session().settings.editor_mode)

    def _key(self) -> tuple[str, bool]:
        return (self._focus.selected_id, self._curating())
