"""Presets > Import Cleave blacklists: pick shipped lists to import.

One checkbox per screening test, under the same Error and Visual screening
headings as Screen presets, and one for the presets the author blacklisted by
hand, plus whether to keep the user's blacklists and
merge or clear them first. The work is :mod:`cleave.default_blacklist`.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from cleave.default_blacklist import (
    DEFAULT_LISTS,
    HAND_PICKED,
    DefaultList,
    DefaultImportPlan,
    DefaultImportResult,
    import_default_blacklists,
    load_default_lists,
    plan_default_import,
)
from cleave.preset_curation import Curation, CurationBackupError
from cleave.preset_library import PresetLibrary
from cleave.preset_screening.checks import (
    CHECK_FINDS,
    CHECK_LABEL,
    CHECK_LOOKS,
    DEFAULT_CHECKS,
    ERROR_CHECKS,
    recommendation,
)
from cleave.viz.modal import FormField, FormSpec, FormValues, ModalHost

DIALOG_TITLE = "Import Cleave blacklists"
CONFIRM_LABEL = "Import"
BODY = (
    "Cleave ships blacklists from screening every preset in the four preset "
    "packs projectM hosts, and one its author picked by hand. Pick the lists to "
    "import."
)
ERROR_SECTION = "Error screening"
VISUAL_SECTION = "Visual screening"
PICKED_SECTION = "Picked by hand"
PICKED_LABEL = "Author's blacklist"
MODE_SECTION = "How to import"
MODE_FIELD = "mode"
MODE_LABEL = "Your blacklists"
MODE_OPTIONS = ("Keep and merge", "Clear first")
HELP = (
    "Milkdrop Original, Cream of the Crop, projectM Classic, and En D were "
    "screened with every test. Each list blacklists the presets one test "
    "failed, with that test as the reason, so you can review and restore them "
    "in preset curation mode.",
    "Error screening lists come from reading each preset without playing it. "
    "Visual screening lists come from playing each one and judging the "
    "picture. The recommended lists start ticked.",
    "Author's blacklist holds presets Cleave's author blacklisted by hand. They "
    "pass the tests, but are not worth using.",
    "Each screening list also carries its test's results, so Screen presets skips those "
    "presets while your projectM and screening settings match the ones Cleave "
    "used. Presets from other packs are not covered.",
    "Your current preset curation is saved to the backups folder first.",
)
_MODE_HELP = (
    "What happens to the presets you have blacklisted already.",
)
_MODE_OPTION_HELP = (
    "Keep and merge: your blacklist stays as it is and the lists add to it. A "
    "preset you blacklisted keeps its reason, one you restored from screening "
    "stays off, and your own screening results are kept.",
    "Clear first: takes every preset off the blacklist, yours included, and "
    "forgets every screening result, then imports the lists.",
)
NOTHING_CHOSEN = "Tick a list to import"
NOTHING_NEW = "Nothing new: you have every preset and result these lists hold"
NOTHING_IMPORTED = "Nothing imported: you have every preset and result these lists hold"
NONE_SHIPPED_TITLE = "No Cleave blacklists"
NONE_SHIPPED_BODY = "Cleave could not find its blacklists. Reinstall Cleave to get them back."
FAILED_TITLE = "Could not import Cleave blacklists"
_OFF_ON = ("Off", "On")


def _presets(count: int) -> str:
    return f"{count:,} preset" if count == 1 else f"{count:,} presets"


def list_label(which: DefaultList, curation: Curation) -> str:
    """Such as ``Too dark (147 presets)``."""
    name = PICKED_LABEL if which == HAND_PICKED else CHECK_LABEL[which]
    return f"{name} ({_presets(sum(entry.blacklisted for entry in curation.entries))})"


def _section(which: DefaultList) -> str:
    if which == HAND_PICKED:
        return PICKED_SECTION
    return ERROR_SECTION if which in ERROR_CHECKS else VISUAL_SECTION


def list_help(which: DefaultList, curation: Curation) -> tuple[str, ...]:
    """Help for one list: what puts a preset on it, how they look, and its size."""
    count = sum(entry.blacklisted for entry in curation.entries)
    if which == HAND_PICKED:
        return (
            "Presets Cleave's author watched and blacklisted by hand. No test "
            "finds them.",
            "They go under Blacklisted by you, where you can review them and "
            "take off any you like. Recommended: on.",
            f"Blacklists {_presets(count)} from the four packs.",
        )
    if count:
        size = f"Blacklists {_presets(count)} from the four packs."
    else:
        size = (
            "No preset in the four packs fails this test, so this list "
            "blacklists nothing; it only marks the packs' presets as screened."
        )
    return (
        CHECK_FINDS[which],
        f"{CHECK_LOOKS[which]} {recommendation(which)}",
        size,
    )


def done_message(result: DefaultImportResult) -> str:
    message = f"Cleave blacklists imported: {result.summary()}"
    if result.safety is not None:
        message += f". Previous curation saved as {result.safety.name}"
    return message


class DefaultBlacklistImportController:
    """The Import Cleave blacklists dialog. It opens on the choices last confirmed."""

    def __init__(
        self,
        library: PresetLibrary,
        modal_host: ModalHost,
        *,
        backups_dir: Callable[[], Path],
        on_notification: Callable[[str], None],
        lists_dir: Path | None = None,
    ) -> None:
        self._library = library
        self._modal = modal_host
        self._backups_dir = backups_dir
        self._notify = on_notification
        self._lists_dir = lists_dir
        self._lists: dict[DefaultList, Curation] | None = None
        self._draft: dict[str, int] = {MODE_FIELD: 0} | {
            which: int(which == HAND_PICKED or which in DEFAULT_CHECKS)
            for which in DEFAULT_LISTS
        }
        self._plans: dict[tuple[tuple[DefaultList, ...], bool], DefaultImportPlan] = {}

    def _shipped(self) -> dict[DefaultList, Curation]:
        if self._lists is None:
            self._lists = load_default_lists(self._lists_dir)
        return self._lists

    def prompt(self) -> None:
        if self._modal.active:
            return
        lists = self._shipped()
        if not lists:
            self._modal.prompt_notice(NONE_SHIPPED_TITLE, body=NONE_SHIPPED_BODY)
            return
        self._plans = {}
        fields = [
            *(
                FormField(
                    which,
                    list_label(which, lists[which]),
                    _OFF_ON,
                    value=self._draft[which],
                    section=_section(which),
                    help=list_help(which, lists[which]),
                    checkbox=True,
                )
                for which in DEFAULT_LISTS
                if which in lists
            ),
            FormField(
                MODE_FIELD,
                MODE_LABEL,
                MODE_OPTIONS,
                value=self._draft[MODE_FIELD],
                section=MODE_SECTION,
                help=_MODE_HELP,
                option_help=_MODE_OPTION_HELP,
            ),
        ]
        self._modal.prompt_form(
            FormSpec(
                title=DIALOG_TITLE,
                fields=tuple(fields),
                confirm_label=CONFIRM_LABEL,
                on_confirm=self._confirm,
                body=BODY,
                info=self._info,
                help=HELP,
            )
        )

    @staticmethod
    def _chosen(values: FormValues) -> tuple[tuple[DefaultList, ...], bool]:
        names = tuple(which for which in DEFAULT_LISTS if values.get(which))
        return names, bool(values.get(MODE_FIELD))

    def _plan(self, values: FormValues) -> DefaultImportPlan:
        key = self._chosen(values)
        plan = self._plans.get(key)
        if plan is None:
            names, clear = key
            plan = plan_default_import(self._library, self._shipped(), names, clear=clear)
            self._plans[key] = plan
        return plan

    def _info(self, values: FormValues) -> str:
        names, _clear = self._chosen(values)
        if not names:
            return NOTHING_CHOSEN
        plan = self._plan(values)
        lines = []
        if plan.cleared:
            lines.append(f"Clears {_presets(plan.cleared)} off the blacklist first")
        if plan.entries:
            lines.append(f"Blacklists {_presets(len(plan.entries))}")
        if plan.verdicts:
            noun = "result" if len(plan.verdicts) == 1 else "results"
            lines.append(f"Adds {len(plan.verdicts):,} screening {noun}")
        return "\n".join(lines) or NOTHING_NEW

    def _confirm(self, values: FormValues) -> None:
        for key in self._draft:
            if key in values:
                self._draft[key] = values[key]
        names, _clear = self._chosen(values)
        if not names:
            self._notify("Nothing imported: no list was ticked")
            return
        plan = self._plan(values)
        if plan.empty:
            self._notify(NOTHING_IMPORTED)
            return
        try:
            result = import_default_blacklists(
                self._library, plan, safety_dir=self._backups_dir()
            )
        except CurationBackupError as exc:
            self._modal.prompt_notice(
                FAILED_TITLE,
                body=f"Your preset curation could not be backed up first, so nothing changed. {exc}",
            )
            return
        self._plans = {}
        self._notify(done_message(result))
