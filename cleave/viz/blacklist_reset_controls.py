"""Settings > Dev Tools > Reset blacklists: clear blacklist marks by reason.

One exclude/include field per blacklist reason (yours, and each check's) plus the
presets screening skips. Reset saves the current curation to the backups folder,
then clears what was chosen through :func:`cleave.preset_curation.reset_blacklists`.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from cleave.preset_curation import (
    BlacklistResetResult,
    CurationBackupError,
    reset_blacklists,
)
from cleave.preset_library import (
    BLACKLIST_REASON_COLLECTION,
    BLACKLIST_REASON_LABEL,
    BlacklistReason,
    PresetLibrary,
    collection_label,
)
from cleave.viz.modal import FormField, FormSpec, FormValues, ModalHost

DIALOG_TITLE = "Reset blacklists"
CONFIRM_LABEL = "Reset"
EXEMPT_FIELD = "exempt"
EXEMPT_LABEL = "Restored from screening"
BODY = "Your current preset curation is saved to the backups folder first."
HELP = (
    "Use this when the blacklist no longer fits, for instance after a "
    "projectM update fixes presets that used to fail to load.",
    "Resetting a screening test's list also forgets that test's results, so "
    "the next Screen presets looks at every preset again. Presets that still fail are "
    "blacklisted again.",
    "Favourites, tags, and roles are not touched. Restore preset curation "
    "brings the reset marks back from the backup.",
)
NOTHING_TITLE = "Nothing to reset"
NOTHING_BODY = "No preset is blacklisted, and screening skips none."
NOTHING_CHOSEN = "Turn on a list to reset"
FAILED_TITLE = "Could not reset blacklists"
_EXCLUDE_INCLUDE = ("Exclude", "Include")

_REASON_HELP: dict[BlacklistReason, tuple[str, ...]] = {
    "manual": ("Presets you blacklisted yourself.",),
    "load_error": (
        "Presets Screen presets found failing to load. Also forgets the "
        "load error results, so the next screening looks at every preset again.",
    ),
    "compile_error": (
        "Presets Screen presets found with broken code. Also forgets the "
        "compile error results, so the next screening looks at every preset again.",
    ),
    "shader_error": (
        "Presets Screen presets found with a broken shader. Also forgets the "
        "shader error results, so the next screening looks at every preset again.",
    ),
    "missing_texture": (
        "Presets Screen presets found asking for a missing texture. Also "
        "forgets the missing texture results, so the next screening looks at "
        "every preset again.",
    ),
    "too_dark": (
        "Presets Screen presets found too dark. Also forgets the too dark "
        "results, so the next screening looks at every preset again.",
    ),
    "whiteout": (
        "Presets Screen presets found washing out to white. Also forgets the "
        "whiteout results, so the next screening looks at every preset again.",
    ),
    "faded": (
        "Presets Screen presets found faded: pale, dull, or plain. Also forgets "
        "the faded results, so the next screening looks at every preset again.",
    ),
}
_EXEMPT_HELP = (
    "Presets you took off a screening blacklist, which screening then skips. "
    "Resetting this lets screening look at them again.",
)


def reason_label(reason: BlacklistReason) -> str:
    """Such as ``Blacklisted by you`` or ``Load errors``."""
    return collection_label(BLACKLIST_REASON_COLLECTION[reason])


def done_message(result: BlacklistResetResult) -> str:
    message = f"Blacklists reset: {result.summary()}"
    if result.safety is not None:
        message += f". Previous curation saved as {result.safety.name}"
    return message


class BlacklistResetController:
    """The Reset blacklists dialog. It opens on the choices last confirmed."""

    def __init__(
        self,
        library: PresetLibrary,
        modal_host: ModalHost,
        *,
        backups_dir: Callable[[], Path],
        on_notification: Callable[[str], None],
    ) -> None:
        self._library = library
        self._modal = modal_host
        self._backups_dir = backups_dir
        self._notify = on_notification
        self._draft: dict[str, int] = {
            **{reason: 1 for reason in BLACKLIST_REASON_LABEL},
            EXEMPT_FIELD: 1,
        }
        self._locked: frozenset[str] = frozenset()

    def prompt(self) -> None:
        if self._modal.active:
            return
        counts = self._library.blacklist_counts()
        exempt = self._library.check_exempt_count()
        if not any(counts.values()) and not exempt:
            self._modal.prompt_notice(NOTHING_TITLE, body=NOTHING_BODY)
            return
        self._locked = frozenset(
            [reason for reason, count in counts.items() if not count]
            + ([] if exempt else [EXEMPT_FIELD])
        )
        fields = [
            self._field(reason, reason_label(reason), counts[reason], _REASON_HELP[reason])
            for reason in BLACKLIST_REASON_LABEL
        ]
        fields.append(self._field(EXEMPT_FIELD, EXEMPT_LABEL, exempt, _EXEMPT_HELP))
        self._modal.prompt_form(
            FormSpec(
                title=DIALOG_TITLE,
                fields=tuple(fields),
                confirm_label=CONFIRM_LABEL,
                on_confirm=self._confirm,
                body=BODY,
                info=lambda values: self._info(values, counts, exempt),
                destructive=True,
                help=HELP,
            )
        )

    def _field(
        self, field_id: str, label: str, count: int, help_lines: tuple[str, ...]
    ) -> FormField:
        """An exclude/include field; a list with nothing in it shows Exclude and cannot change."""
        return FormField(
            field_id,
            f"{label} ({count:,})",
            _EXCLUDE_INCLUDE,
            value=self._draft[field_id] if count else 0,
            locked=not count,
            help=help_lines,
        )

    @staticmethod
    def _chosen(values: FormValues) -> tuple[list[BlacklistReason], bool]:
        reasons = [reason for reason in BLACKLIST_REASON_LABEL if values.get(reason)]
        return reasons, bool(values.get(EXEMPT_FIELD))

    def _info(
        self, values: FormValues, counts: dict[BlacklistReason, int], exempt: int
    ) -> str:
        reasons, exemptions = self._chosen(values)
        presets = sum(counts[reason] for reason in reasons)
        lines = []
        if presets:
            noun = "preset" if presets == 1 else "presets"
            lines.append(f"Takes {presets:,} {noun} off the blacklist")
        if exemptions and exempt:
            noun = "preset" if exempt == 1 else "presets"
            lines.append(f"Lets screening look at {exempt:,} {noun} again")
        return "\n".join(lines) or NOTHING_CHOSEN

    def _confirm(self, values: FormValues) -> None:
        for key in self._draft:
            if key in values and key not in self._locked:
                self._draft[key] = values[key]
        reasons, exemptions = self._chosen(values)
        if not reasons and not exemptions:
            self._notify("Nothing reset: no list was turned on")
            return
        try:
            result = reset_blacklists(
                self._library,
                reasons,
                exemptions=exemptions,
                safety_dir=self._backups_dir(),
            )
        except CurationBackupError as exc:
            self._modal.prompt_notice(
                FAILED_TITLE,
                body=f"Your preset curation could not be backed up first, so nothing changed. {exc}",
            )
            return
        self._notify(done_message(result))
