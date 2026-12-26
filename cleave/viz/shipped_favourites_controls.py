"""Presets > Import Cleave favourites: add the shipped favourites to the user's.

Also announces them once, in a toast, when a list the user has not been told
about holds presets they could import. The work is :mod:`cleave.shipped_favourites`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import yaml

from cleave.preset_curation import Curation, CurationBackupError
from cleave.preset_library import PresetLibrary
from cleave.shipped_favourites import (
    PICKS_TAG,
    FavouritesImportPlan,
    import_favourites,
    load_shipped_favourites,
    plan_favourites_import,
    shipped_fingerprint,
)
from cleave.user_config import persist_first_run_state, saved_first_run_state
from cleave.viz.modal import FormField, FormSpec, FormValues, ModalHost

DIALOG_TITLE = "Import Cleave favourites"
CONFIRM_LABEL = "Import"
BODY = (
    "Adds the presets Cleave's author likes best to your favourites. Your own "
    "favourites, tags, and blacklist stay as they are."
)
TAGS_FIELD = "tags"
TAGS_LABEL = "Import tags too"
HELP = (
    "Cleave ships a list of favourite presets from Cleave Presets, Milkdrop "
    "Original, Cream of the Crop, and projectM Classic. Generate timeline, "
    "Populate list, and Randomize presets can pick from them once they are yours.",
    f"Each one it adds gets the {PICKS_TAG} tag, so you can browse them or "
    "point a layer at them on their own.",
    "Presets from a pack you do not have yet are added too. They show up once "
    "you download the pack.",
    "Later versions of Cleave may ship more. Importing again adds only the new "
    "ones, and any you have unfavourited stay off. Your preset curation is "
    "saved to the backups folder first.",
)
NOTHING_NEW_TITLE = "No new Cleave favourites"
NOTHING_NEW_BODY = "You have already imported every favourite this version of Cleave ships."
NONE_SHIPPED_TITLE = "No Cleave favourites"
NONE_SHIPPED_BODY = "Cleave could not find its favourites. Reinstall Cleave to get them back."
FAILED_TITLE = "Could not import Cleave favourites"


def _favourites(count: int) -> str:
    return f"{count:,} favourite" if count == 1 else f"{count:,} favourites"


def _skipped(count: int) -> str:
    noun = "preset" if count == 1 else "presets"
    return f"Leaves out {count:,} {noun} you have blacklisted"


def announcement(count: int) -> str:
    noun = "favourite" if count == 1 else "favourites"
    return f"{count:,} new Cleave {noun} to import: Presets > Import Cleave favourites"


def import_info(plan: FavouritesImportPlan) -> str:
    """The dialog's yellow lines."""
    count = len(plan.entries)
    lines = [f"Adds {_favourites(count)}"]
    if plan.installed < count:
        lines.append(f"{plan.installed:,} of them in your presets folder now")
    if plan.blacklisted:
        lines.append(_skipped(plan.blacklisted))
    return "\n".join(lines)


def done_message(plan: FavouritesImportPlan, safety: Path | None) -> str:
    message = f"Cleave favourites imported: {_favourites(len(plan.entries))} added"
    if safety is not None:
        message += f". Previous curation saved as {safety.name}"
    return message


class ShippedFavouritesController:
    """The Import Cleave favourites dialog, and the one-time toast about new ones."""

    def __init__(
        self,
        library: PresetLibrary,
        modal_host: ModalHost,
        *,
        backups_dir: Callable[[], Path],
        on_notification: Callable[[str], None],
        list_path: Path | None = None,
    ) -> None:
        self._library = library
        self._modal = modal_host
        self._backups_dir = backups_dir
        self._notify = on_notification
        self._list_path = list_path
        self._list: Curation | None = None
        self._tags = 1

    def _shipped(self) -> Curation:
        if self._list is None:
            self._list = load_shipped_favourites(self._list_path)
        return self._list

    def new_count(self) -> int:
        """How many shipped favourites an import would add."""
        return len(plan_favourites_import(self._library, self._shipped()).entries)

    def announce_new(self) -> None:
        """Say once per shipped list that there are favourites to import."""
        count = self.new_count()
        if not count:
            return
        fingerprint = shipped_fingerprint(self._shipped())
        state = saved_first_run_state()
        if state.favourites_noticed == fingerprint:
            return
        self._notify(announcement(count))
        try:
            persist_first_run_state(replace(state, favourites_noticed=fingerprint))
        except (OSError, ValueError, yaml.YAMLError):
            return

    def prompt(self) -> None:
        if self._modal.active:
            return
        shipped = self._shipped()
        if not shipped.entries:
            self._modal.prompt_notice(NONE_SHIPPED_TITLE, body=NONE_SHIPPED_BODY)
            return
        plan = plan_favourites_import(self._library, shipped)
        if not plan.entries:
            body = _skipped(plan.blacklisted) + "." if plan.blacklisted else NOTHING_NEW_BODY
            self._modal.prompt_notice(NOTHING_NEW_TITLE, body=body)
            return
        info = import_info(plan)
        tag_names = ", ".join(shipped.tags)
        self._modal.prompt_form(
            FormSpec(
                title=DIALOG_TITLE,
                fields=(
                    FormField(
                        TAGS_FIELD,
                        TAGS_LABEL,
                        ("Off", "On"),
                        value=self._tags,
                        help=(
                            f"Adds the author's tags to the new favourites: {tag_names}. "
                            "A tag you already have by the same name is shared, "
                            "so untick this to keep your own tags to yourself.",
                        ),
                        checkbox=True,
                    ),
                ),
                confirm_label=CONFIRM_LABEL,
                on_confirm=lambda values: self._confirm(plan, values),
                body=BODY,
                info=lambda _values: info,
                help=HELP,
            )
        )

    def _confirm(self, plan: FavouritesImportPlan, values: FormValues) -> None:
        self._tags = values[TAGS_FIELD]
        try:
            safety = import_favourites(
                self._library,
                plan,
                tags=bool(self._tags),
                safety_dir=self._backups_dir(),
            )
        except CurationBackupError as exc:
            self._modal.prompt_notice(
                FAILED_TITLE,
                body=f"Your preset curation could not be backed up first, so nothing changed. {exc}",
            )
            return
        self._notify(done_message(plan, safety))
