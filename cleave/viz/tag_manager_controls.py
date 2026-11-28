"""Settings > Manage preset tags: see every favourite tag and act on one.

One dialog lists the tags, each with how many presets it holds, and three
icons on its right: Rename and Delete open their own dialog, then come back
here; Show presets closes it and opens the preset browser in that tag. New
tag… and Close sit along the bottom. The rename, delete, and new tag dialogs
belong to :class:`PresetCurationController`, shared with the preset
browser's right-click menu.
"""

from __future__ import annotations

from collections.abc import Callable

import pygame

from cleave.preset_library import FavouriteTag, PresetLibrary
from cleave.viz.material_icons import CHEVRON_RIGHT_GLYPH, DELETE_GLYPH, EDIT_GLYPH
from cleave.viz.modal import ButtonRole, ListAction, ListRow, ListSpec, ModalHost, ModalOption
from cleave.viz.preset_curation_controls import NEW_TAG_LABEL, PresetCurationController

MANAGE_TAGS_TITLE = "Manage preset tags"
CLOSE_LABEL = "Close"
NO_TAGS_BODY = (
    "You have no tags yet. Tags sort your favourites into groups of your own. "
    "Make one here, or press T on a preset (or right-click it and open Tags)."
)
RENAME_LABEL = "Rename…"
DELETE_LABEL = "Delete…"
SHOW_LABEL = "Show presets"
# Icons on each row, left to right; the keys start on Show presets.
_RENAME, _DELETE, _SHOW = range(3)


class TagManagerController:
    """Open the Manage preset tags dialog and run the chosen action.

    ``show_tag`` opens the preset browser in a tag.
    """

    def __init__(
        self,
        library: PresetLibrary,
        modal_host: ModalHost,
        curation: PresetCurationController,
        *,
        show_tag: Callable[[FavouriteTag], None],
    ) -> None:
        self._library = library
        self._modal = modal_host
        self._curation = curation
        self._show_tag = show_tag

    def prompt(
        self, *, select: str | None = None, row: int = 0, action: int = _SHOW
    ) -> None:
        """Open the dialog on tag *select* when given, else on *row*."""
        if self._modal.active:
            return
        tags = self._library.tags()
        if select in tags:
            row = tags.index(select)
        self._modal.prompt_list(
            ListSpec(
                title=MANAGE_TAGS_TITLE,
                rows=tuple(
                    ListRow(tag, f"({self._library.tag_count(tag):,})") for tag in tags
                ),
                actions=(
                    ListAction(
                        EDIT_GLYPH,
                        RENAME_LABEL,
                        lambda index: self._rename(tags[index]),
                        key=pygame.K_F2,
                        key_name="F2",
                    ),
                    ListAction(
                        DELETE_GLYPH,
                        DELETE_LABEL,
                        lambda index: self._delete(tags, index),
                        key=pygame.K_DELETE,
                        key_name="Delete",
                    ),
                    ListAction(
                        CHEVRON_RIGHT_GLYPH,
                        SHOW_LABEL,
                        lambda index: self._show_tag(FavouriteTag(tags[index])),
                    ),
                ),
                buttons=(
                    ModalOption(NEW_TAG_LABEL, self._new, ButtonRole.PRIMARY),
                    ModalOption(CLOSE_LABEL, lambda: None),
                ),
                empty=NO_TAGS_BODY,
                focus_row=row,
                focus_action=action,
                help=(
                    "Tags sort your favourites into groups of your own. In the "
                    "preset browser they are folders inside Favourites. Each tag "
                    "shows how many presets it holds.",
                    "Rename and Delete come back here. Show presets opens the "
                    "preset browser in the tag. Deleting a tag takes it off its "
                    "presets; they stay favourites.",
                ),
            )
        )

    def _new(self) -> None:
        before = set(self._library.tags())
        self._curation.prompt_new_tag(
            on_done=lambda: self.prompt(select=self._added(before))
        )

    def _rename(self, tag: str) -> None:
        before = set(self._library.tags())
        self._curation.prompt_rename_tag(
            tag,
            on_done=lambda: self.prompt(
                select=self._added(before) or tag, action=_RENAME
            ),
        )

    def _delete(self, tags: tuple[str, ...], index: int) -> None:
        self._curation.prompt_delete_tag(
            tags[index], on_done=lambda: self.prompt(row=index, action=_DELETE)
        )

    def _added(self, before: set[str]) -> str | None:
        """The tag that is new since *before*, if one is."""
        return next((tag for tag in self._library.tags() if tag not in before), None)
