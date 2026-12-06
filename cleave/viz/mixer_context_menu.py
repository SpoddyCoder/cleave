"""Menu for the Layout > Mixer column headings: Set all to, and the audio line.

A left or right click on the blend mode or opacity heading opens it. Its one
row, Set all to, lists every blend mode or a few opacities; a pick gives
every unlocked layer that value through ``MixerControls``. The value every
layer already shares is checked. The audio heading's left click shows or
hides the audio line itself; its right-click menu holds that one check.

A right-click on a light meter opens ``light_meter_menu``: reset that
meter's max hold, or every light meter's.
"""

from __future__ import annotations

from enum import Enum
from typing import TYPE_CHECKING

from cleave.blend_modes import BLEND_MODES
from cleave.viz.context_menu import (
    ContextMenuEntry,
    ContextMenuItem,
    ContextMenuLeaf,
    ContextMenuProvider,
    ContextSubmenu,
)

if TYPE_CHECKING:
    from cleave.viz.mixer_controls import MixerControls
    from cleave.viz.mixer_meters import MixerMeters

SET_ALL_LABEL = "Set all to"
AUDIO_LINE_LABEL = "Show audio controls"
AUDIO_LINE_SHORTCUT = "A"
RESET_PEAK_LABEL = "Reset this peak"
RESET_ALL_PEAKS_LABEL = "Reset all peaks"
# Low to high, as every list runs.
SET_ALL_OPACITIES: tuple[int, ...] = (0, 25, 33, 50, 66, 75, 100)


class MixerColumn(Enum):
    BLEND = "blend"
    OPACITY = "opacity"
    AUDIO = "audio"


def _blend_items(mixer: MixerControls) -> tuple[ContextMenuLeaf, ...]:
    shared = mixer.shared_blend()
    return tuple(
        ContextMenuItem(
            f"mixer.set_all.blend.{mode}",
            mode,
            lambda mode=mode: mixer.set_blend_all(mode),
            checked=mode == shared,
        )
        for mode in BLEND_MODES
    )


def _opacity_items(mixer: MixerControls) -> tuple[ContextMenuLeaf, ...]:
    shared = mixer.shared_opacity()
    return tuple(
        ContextMenuItem(
            f"mixer.set_all.opacity.{pct}",
            f"{pct}%",
            lambda pct=pct: mixer.set_opacity_all(pct),
            checked=pct == shared,
        )
        for pct in SET_ALL_OPACITIES
    )


def mixer_heading_menu(mixer: MixerControls, column: MixerColumn) -> ContextMenuProvider:
    """The menu for *column*'s heading on the Mixer page."""

    def items() -> tuple[ContextMenuEntry, ...]:
        if column is MixerColumn.AUDIO:
            return (
                ContextMenuItem(
                    "mixer.audio_line",
                    AUDIO_LINE_LABEL,
                    mixer.toggle_audio_line,
                    checked=mixer.session.mixer_audio_line,
                    shortcut=AUDIO_LINE_SHORTCUT,
                ),
            )
        refusal = mixer.set_all_refusal()
        leaves = _blend_items(mixer) if column is MixerColumn.BLEND else _opacity_items(mixer)
        return (
            ContextSubmenu(
                f"mixer.set_all.{column.value}",
                SET_ALL_LABEL,
                leaves,
                enabled=refusal is None,
                hint=refusal,
            ),
        )

    return items


def light_meter_menu(meters: MixerMeters, slot: str | None) -> ContextMenuProvider:
    """The menu for a light meter: *slot*'s, or the Output card's for None."""

    def reset_one() -> None:
        if slot is None:
            meters.reset_output_light_max()
        else:
            meters.reset_light_max(slot)

    def items() -> tuple[ContextMenuEntry, ...]:
        return (
            ContextMenuItem("mixer.light_max.reset", RESET_PEAK_LABEL, reset_one),
            ContextMenuItem("mixer.light_max.reset_all", RESET_ALL_PEAKS_LABEL, meters.reset_all_light_max),
        )

    return items
