"""Presets > Library > Reset favourites: clear every favourite, or only the
ones Import Cleave favourites added.

Reset saves the current curation to the backups folder, then clears what was
chosen through :func:`cleave.preset_curation.reset_favourites`.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

from cleave.preset_curation import (
    CurationBackupError,
    FavouritesResetResult,
    reset_favourites,
)
from cleave.preset_library import PresetLibrary
from cleave.shipped_favourites import PICKS_TAG
from cleave.viz.modal import FormField, FormSpec, FormValues, ModalHost

DIALOG_TITLE = "Reset favourites"
CONFIRM_LABEL = "Reset"
SCOPE_FIELD = "scope"
SCOPE_LABEL = "Favourites"
TAGS_FIELD = "tags"
TAGS_LABEL = "Delete tags left empty"
BODY = "Your current preset curation is saved to the backups folder first."
HELP = (
    "Use this to start your favourites over, or to take out the ones Import "
    "Cleave favourites added.",
    "Import Cleave favourites offers its whole list again afterwards, "
    "including any you had unfavourited.",
    "Layers keep the preset they are playing. One browsing a tag this deletes "
    "moves to All favourites.",
    "Your blacklist and screening results are not touched. Restore preset "
    "curation brings the favourites and tags back from the backup.",
)
NOTHING_TITLE = "Nothing to reset"
NOTHING_BODY = "You have no favourites."
FAILED_TITLE = "Could not reset favourites"
_ALL, _PICKS = range(2)


def done_message(result: FavouritesResetResult) -> str:
    message = f"Favourites reset: {result.summary()}"
    if result.safety is not None:
        message += f". Previous curation saved as {result.safety.name}"
    return message


class FavouritesResetController:
    """The Reset favourites dialog. It opens on the choices last confirmed."""

    def __init__(
        self,
        library: PresetLibrary,
        modal_host: ModalHost,
        *,
        backups_dir: Callable[[], Path],
        on_notification: Callable[[str], None],
        on_reset: Callable[[Sequence[str]], None],
    ) -> None:
        """*on_reset* gets the deleted tags, to move layers off them."""
        self._library = library
        self._modal = modal_host
        self._backups_dir = backups_dir
        self._notify = on_notification
        self._on_reset = on_reset
        self._scope = _ALL
        self._tags = 1

    def prompt(self) -> None:
        if self._modal.active:
            return
        total = len(self._library.favourites_to_clear())
        if not total:
            self._modal.prompt_notice(NOTHING_TITLE, body=NOTHING_BODY)
            return
        picks = len(self._library.favourites_to_clear(PICKS_TAG))
        self._modal.prompt_form(
            FormSpec(
                title=DIALOG_TITLE,
                fields=(
                    FormField(
                        SCOPE_FIELD,
                        SCOPE_LABEL,
                        (f"All ({total:,})", f"{PICKS_TAG} ({picks:,})"),
                        value=self._scope if picks else _ALL,
                        locked=not picks,
                        help=(
                            "All clears every favourite you have.",
                            f"{PICKS_TAG} clears only the favourites with that "
                            "tag, which Import Cleave favourites gives the ones "
                            "it adds. Your other favourites stay.",
                        ),
                    ),
                    FormField(
                        TAGS_FIELD,
                        TAGS_LABEL,
                        ("Off", "On"),
                        value=self._tags,
                        help=(
                            "Deletes the tags this leaves with no presets. "
                            "Untick it to keep the names, ready to use again.",
                        ),
                        checkbox=True,
                    ),
                ),
                confirm_label=CONFIRM_LABEL,
                on_confirm=lambda values: self._confirm(values, picks),
                body=BODY,
                info=self._info,
                destructive=True,
                help=HELP,
            )
        )

    @staticmethod
    def _chosen_tag(values: FormValues) -> str | None:
        return PICKS_TAG if values[SCOPE_FIELD] == _PICKS else None

    def _info(self, values: FormValues) -> str:
        tag = self._chosen_tag(values)
        count = len(self._library.favourites_to_clear(tag))
        lines = [f"Clears {count:,} {'favourite' if count == 1 else 'favourites'}"]
        emptied = len(self._library.tags_left_empty(tag)) if values[TAGS_FIELD] else 0
        if emptied:
            lines.append(f"Deletes {emptied:,} {'tag' if emptied == 1 else 'tags'}")
        return "\n".join(lines)

    def _confirm(self, values: FormValues, picks: int) -> None:
        if picks:
            self._scope = values[SCOPE_FIELD]
        self._tags = values[TAGS_FIELD]
        try:
            result = reset_favourites(
                self._library,
                tag=self._chosen_tag(values),
                delete_tags=bool(self._tags),
                safety_dir=self._backups_dir(),
            )
        except CurationBackupError as exc:
            self._modal.prompt_notice(
                FAILED_TITLE,
                body=f"Your preset curation could not be backed up first, so nothing changed. {exc}",
            )
            return
        self._on_reset(result.tags)
        self._notify(done_message(result))
