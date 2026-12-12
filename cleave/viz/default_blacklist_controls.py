"""Presets > Import default blacklists: pick shipped per-test lists to import.

One checkbox per screening test, under the same Error and Visual screening
headings as Screen presets, plus whether to keep the user's blacklists and
merge or clear them first. The work is :mod:`cleave.default_blacklist`.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from cleave.default_blacklist import (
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
    SCREENING_ORDER,
    CheckId,
    recommendation,
)
from cleave.viz.modal import FormField, FormSpec, FormValues, ModalHost

DIALOG_TITLE = "Import default blacklists"
CONFIRM_LABEL = "Import"
BODY = (
    "Cleave ships blacklists from screening every preset in the four preset "
    "packs projectM hosts. Pick the lists to import."
)
ERROR_SECTION = "Error screening"
VISUAL_SECTION = "Visual screening"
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
    "Each list also carries its test's results, so Screen presets skips those "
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
NONE_SHIPPED_TITLE = "No default blacklists"
NONE_SHIPPED_BODY = "Cleave could not find its default blacklists. Reinstall Cleave to get them back."
FAILED_TITLE = "Could not import default blacklists"
_OFF_ON = ("Off", "On")


def _presets(count: int) -> str:
    return f"{count:,} preset" if count == 1 else f"{count:,} presets"


def list_help(check: CheckId, curation: Curation) -> tuple[str, ...]:
    """Help for one list: what the test finds, how its finds look, and its size."""
    count = sum(entry.blacklisted for entry in curation.entries)
    if count:
        size = f"Blacklists {_presets(count)} from the four packs."
    else:
        size = (
            "No preset in the four packs fails this test, so this list "
            "blacklists nothing; it only marks the packs' presets as screened."
        )
    return (
        CHECK_FINDS[check],
        f"{CHECK_LOOKS[check]} {recommendation(check)}",
        size,
    )


def done_message(result: DefaultImportResult) -> str:
    message = f"Default blacklists imported: {result.summary()}"
    if result.safety is not None:
        message += f". Previous curation saved as {result.safety.name}"
    return message


class DefaultBlacklistImportController:
    """The Import default blacklists dialog. It opens on the choices last confirmed."""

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
        self._lists: dict[CheckId, Curation] | None = None
        self._draft: dict[str, int] = {MODE_FIELD: 0} | {
            check: int(check in DEFAULT_CHECKS) for check in SCREENING_ORDER
        }
        self._plans: dict[tuple[tuple[CheckId, ...], bool], DefaultImportPlan] = {}

    def _shipped(self) -> dict[CheckId, Curation]:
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
            FormField(
                MODE_FIELD,
                MODE_LABEL,
                MODE_OPTIONS,
                value=self._draft[MODE_FIELD],
                help=_MODE_HELP,
                option_help=_MODE_OPTION_HELP,
            ),
            *(
                FormField(
                    check,
                    f"{CHECK_LABEL[check]} ({_presets(sum(e.blacklisted for e in lists[check].entries))})",
                    _OFF_ON,
                    value=self._draft[check],
                    section=ERROR_SECTION if check in ERROR_CHECKS else VISUAL_SECTION,
                    help=list_help(check, lists[check]),
                    checkbox=True,
                )
                for check in SCREENING_ORDER
                if check in lists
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
    def _chosen(values: FormValues) -> tuple[tuple[CheckId, ...], bool]:
        checks = tuple(check for check in SCREENING_ORDER if values.get(check))
        return checks, bool(values.get(MODE_FIELD))

    def _plan(self, values: FormValues) -> DefaultImportPlan:
        key = self._chosen(values)
        plan = self._plans.get(key)
        if plan is None:
            checks, clear = key
            plan = plan_default_import(self._library, self._shipped(), checks, clear=clear)
            self._plans[key] = plan
        return plan

    def _info(self, values: FormValues) -> str:
        checks, _clear = self._chosen(values)
        if not checks:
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
        checks, _clear = self._chosen(values)
        if not checks:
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
