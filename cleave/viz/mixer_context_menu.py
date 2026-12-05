"""Menu for the Layout > Mixer column headings: Set all to.

A left or right click on the blend mode or opacity heading opens it. Its one
row, Set all to, lists every blend mode or a few opacities; a pick gives
every unlocked layer that value through ``MixerControls``. The value every
layer already shares is checked.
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

SET_ALL_LABEL = "Set all to"
# Low to high, as every list runs.
SET_ALL_OPACITIES: tuple[int, ...] = (0, 25, 33, 50, 66, 75, 100)


class MixerColumn(Enum):
    BLEND = "blend"
    OPACITY = "opacity"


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
