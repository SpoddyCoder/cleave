"""The dialog that asks which layer gets a preset kept in the preset library."""

from __future__ import annotations

from collections.abc import Callable

from cleave.viz.material_icons import CHEVRON_RIGHT_GLYPH
from cleave.viz.modal import ListAction, ListRow, ListSpec, ModalOption
from cleave.viz.strip_rows import row_name
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_spec import section_lock_blocks_mutation
from cleave.viz.session import TuningSession

USE_ON_LAYER_TITLE = "Use on which visualizer?"
USE_LABEL = "Use on this visualizer"
CANCEL_LABEL = "Cancel"
ALL_LOCKED_TEXT = "Every visualizer is locked"


def use_on_layer_spec(
    session: TuningSession, use: Callable[[str], None], *, focus: str | None
) -> ListSpec | None:
    """The layers a preset can go on, starting on *focus*; *use* gets the slot
    picked. None when every layer is locked."""
    slots = [
        slot
        for slot in session.layer_z_order
        if not section_lock_blocks_mutation(
            session, RowDescriptor(RowKind.TRACK_PRESET, slot=slot)
        )
    ]
    if not slots:
        return None

    def detail(slot: str) -> str:
        layer = session.layers[slot]
        if layer.plays_list:
            count = len(layer.preset_list)
            return f"adds to its preset list ({count})"
        current = layer.playlist.current
        return "none" if current is None else current.stem

    return ListSpec(
        title=USE_ON_LAYER_TITLE,
        rows=tuple(
            ListRow(f"Visualizer {row_name(session, slot)}", detail(slot))
            for slot in slots
        ),
        actions=(
            ListAction(
                CHEVRON_RIGHT_GLYPH, USE_LABEL, lambda index: use(slots[index])
            ),
        ),
        buttons=(ModalOption(CANCEL_LABEL, lambda: None),),
        focus_row=slots.index(focus) if focus in slots else 0,
        help=(
            "Puts the preset you are trying on a visualizer and closes the preset "
            "browser. Each visualizer shows the preset it has now. Locked visualizers are "
            "left out.",
            "On a visualizer that is switching through its preset list, the preset "
            "goes at the end of the list and plays as a preview. The inspector "
            "then shows where it went. Cancel goes back to the browser.",
        ),
    )
