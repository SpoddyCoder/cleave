"""Presets > Library > Reset favourites: clear favourites by tag.

One exclude/include field per tag, plus the imported Cleave favourites and the
user's own with no tag. Reset saves
the current curation to the backups folder, then clears what was chosen through
:func:`cleave.preset_curation.reset_favourites`.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

from cleave.preset_curation import (
    CurationBackupError,
    FavouritesResetResult,
    reset_favourites,
)
from cleave.preset_library import FavouriteChoice, PresetLibrary
from cleave.viz.modal import FormField, FormSpec, FormValues, ModalHost

DIALOG_TITLE = "Reset favourites"
CONFIRM_LABEL = "Reset"
CLEAVE_FIELD = "cleave"
CLEAVE_LABEL = "Cleave's favourites"
UNTAGGED_FIELD = "untagged"
UNTAGGED_LABEL = "No tags"
SHARED_FIELD = "shared"
SHARED_LABEL = "Presets also excluded"
VISIBLE_ROWS = 12
BODY = "Your current preset curation is saved to the backups folder first."
HELP = (
    "Use this to start your favourites over, or to clear the ones with certain "
    "tags. Resetting a tag deletes it and takes its presets out of your "
    "favourites.",
    f"To take out only what Import Cleave favourites added, include "
    f"{CLEAVE_LABEL}, exclude the rest, and set {SHARED_LABEL} to Clear.",
    "Import Cleave favourites offers the ones you clear again. Visualizers keep the "
    "preset they are playing, and one browsing a deleted tag moves to All "
    "favourites.",
    "Your blacklist and screening results are not touched. Restore preset "
    "curation brings the favourites and tags back from the backup.",
)
NOTHING_TITLE = "Nothing to reset"
NOTHING_BODY = "You have no favourites or tags."
NOTHING_CHOSEN = "Include something to reset"
FAILED_TITLE = "Could not reset favourites"
_EXCLUDE_INCLUDE = ("Exclude", "Include")
_CLEAVE_HELP = (
    "Favourites on the list you imported from Cleave, including any that were "
    "already yours before you imported it.",
)
_UNTAGGED_HELP = ("Your own favourites that have no tag.",)
_SHARED_HELP = (
    "What to do with a preset that is in something you include and something you exclude.",
)
_SHARED_OPTION_HELP = (
    "it stays a favourite, with the tags you exclude",
    "it goes from your favourites too",
)


def _tag_field(tag: str) -> str:
    return f"tag:{tag}"


def _count(count: int, noun: str) -> str:
    return f"{count:,} {noun}" if count == 1 else f"{count:,} {noun}s"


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
        self._draft: dict[str, int] = {}

    def prompt(self) -> None:
        if self._modal.active:
            return
        tags = self._library.tags()
        untagged = self._library.untagged_favourite_count()
        cleaves = self._library.cleave_favourite_count()
        if not tags and not untagged and not cleaves:
            self._modal.prompt_notice(NOTHING_TITLE, body=NOTHING_BODY)
            return
        fields = [
            FormField(
                _tag_field(tag),
                f"{tag} ({self._library.tag_count(tag):,})",
                _EXCLUDE_INCLUDE,
                value=self._draft.get(_tag_field(tag), 1),
                help=(f"Favourites tagged {tag}. Resetting it deletes the tag too.",),
            )
            for tag in tags
        ]
        if cleaves:
            fields.append(
                FormField(
                    CLEAVE_FIELD,
                    f"{CLEAVE_LABEL} ({cleaves:,})",
                    _EXCLUDE_INCLUDE,
                    value=self._draft.get(CLEAVE_FIELD, 1),
                    help=_CLEAVE_HELP,
                )
            )
        fields.append(
            FormField(
                UNTAGGED_FIELD,
                f"{UNTAGGED_LABEL} ({untagged:,})",
                _EXCLUDE_INCLUDE,
                value=self._draft.get(UNTAGGED_FIELD, 1) if untagged else 0,
                locked=not untagged,
                help=_UNTAGGED_HELP,
            )
        )
        fields.append(
            FormField(
                SHARED_FIELD,
                SHARED_LABEL,
                ("Keep", "Clear"),
                value=self._draft.get(SHARED_FIELD, 0),
                help=_SHARED_HELP,
                option_help=_SHARED_OPTION_HELP,
            )
        )
        self._modal.prompt_form(
            FormSpec(
                title=DIALOG_TITLE,
                fields=tuple(fields),
                confirm_label=CONFIRM_LABEL,
                on_confirm=lambda values: self._confirm(values, bool(untagged)),
                body=BODY,
                info=self._info,
                destructive=True,
                help=HELP,
                visible_rows=VISIBLE_ROWS,
            )
        )

    def _choice(self, values: FormValues) -> FavouriteChoice:
        return FavouriteChoice(
            tags=frozenset(
                tag for tag in self._library.tags() if values.get(_tag_field(tag))
            ),
            untagged=bool(values[UNTAGGED_FIELD]),
            cleave=bool(values.get(CLEAVE_FIELD)),
            shared=bool(values[SHARED_FIELD]),
        )

    def _info(self, values: FormValues) -> str:
        choice = self._choice(values)
        if choice.empty:
            return NOTHING_CHOSEN
        cleared = len(self._library.favourites_to_clear(choice))
        lines = [f"Clears {_count(cleared, 'favourite')}"]
        if choice.tags:
            lines.append(f"Deletes {_count(len(choice.tags), 'tag')}")
        shared = self._library.shared_favourite_count(choice)
        if shared:
            verb = "Includes" if choice.shared else "Keeps"
            lines.append(f"{verb} {_count(shared, 'preset')} you also exclude")
        return "\n".join(lines)

    def _confirm(self, values: FormValues, had_untagged: bool) -> None:
        self._draft.update(
            (key, value)
            for key, value in values.items()
            if had_untagged or key != UNTAGGED_FIELD
        )
        choice = self._choice(values)
        if choice.empty:
            self._notify("Nothing reset: nothing was included")
            return
        try:
            result = reset_favourites(
                self._library, choice, safety_dir=self._backups_dir()
            )
        except CurationBackupError as exc:
            self._modal.prompt_notice(
                FAILED_TITLE,
                body=f"Your preset curation could not be backed up first, so nothing changed. {exc}",
            )
            return
        self._on_reset(result.tags)
        self._notify(done_message(result))
