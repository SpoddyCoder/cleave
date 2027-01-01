"""Right-click menu for a timeline strip row.

Arm the row for recording, solo its layer, and fill or clear the row. Each item calls the same ``TimelineControls``
path as its key, and a disabled item says why in its hint. With a clip
selected on the row, the menu opens with that clip's items
(``clip_context_menu``); a right-click in a gap opens with Add clip here
instead. Either way the clicked time's items follow (``timeline_time_menu``).
A text row's menu is laid out the same: its clip's items, then its text's on/off,
rename, duplicate, and delete.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from cleave.viz.context_menu import (
    CONTEXT_SEPARATOR,
    ContextMenuEntry,
    ContextMenuItem,
    ContextMenuProvider,
)
from cleave.viz.clip_clipboard import ClipClipboard
from cleave.viz.clip_context_menu import (
    add_clip_entry,
    clip_menu_entries,
    clipboard_entries,
    text_clip_menu_entries,
)
from cleave.viz.row_fill_controls import RowFillController, whole_song_label
from cleave.viz.strip_rows import is_text_key
from cleave.viz.text_layer_controls import TextLayersControls
from cleave.viz.layer_row_controls import LayerRowControls
from cleave.viz.layer_row_menu import rename_item
from cleave.viz.text_layer_menu import text_layer_items
from cleave.viz.timeline_text_edits import TextClipEditor
from cleave.viz.session import TuningSession
from cleave.viz.take_waits import SOLO_LAYER, take_hint
from cleave.viz.timeline_clip_edits import (
    ClipEditor,
)

class TimelineRowMenuActions(Protocol):
    @property
    def clip_editor(self) -> ClipEditor: ...

    @property
    def clip_clipboard(self) -> ClipClipboard: ...

    @property
    def text_layers(self) -> TextLayersControls: ...

    @property
    def layer_rows(self) -> LayerRowControls: ...

    @property
    def row_fill(self) -> RowFillController: ...

    def editor_for(self, key: str) -> ClipEditor | TextClipEditor: ...

    def row_key(self, row: int) -> str | None: ...


    def row_arm_available(self, row: int) -> bool: ...

    def row_solo(self, row: int) -> bool: ...

    def toggle_row_solo(self, row: int) -> None: ...

    def toggle_arm_row(self, row: int) -> None: ...

    def seek_to(self, t_sec: float) -> None: ...

    def add_clip_at(self, slot: str, t_sec: float) -> None: ...

    def split_at_playhead(self) -> None: ...

    def playhead_sec(self) -> float: ...

    def browse_clip_preset(self, slot: str) -> None: ...

    def browse_list_preset(self, slot: str, index: int) -> None: ...

    def convert_to_each_clip(self, slot: str) -> None: ...

    def prompt_rename_visualizer(self, slot: str) -> None: ...


def timeline_row_menu(
    actions: TimelineRowMenuActions,
    session: TuningSession,
    row: int,
    *,
    clip: bool = True,
    time_entries: Callable[[], tuple[ContextMenuEntry, ...]] | None = None,
    add_clip_t: float | None = None,
    split_t: float | None = None,
) -> ContextMenuProvider:
    """Provider for *row*'s menu; empty once the row is gone.

    *clip* False leaves out the selected clip's items; *split_t* is the
    right-clicked time its Split here splits at. *add_clip_t* leads with Add
    clip here at that time. *time_entries* follow, above the row's own
    items.
    """

    def entries() -> tuple[ContextMenuEntry, ...]:
        return timeline_row_menu_entries(
            actions,
            session,
            row,
            clip=clip,
            time_entries=time_entries,
            add_clip_t=add_clip_t,
            split_t=split_t,
        )

    return entries


def timeline_row_menu_entries(
    actions: TimelineRowMenuActions,
    session: TuningSession,
    row: int,
    *,
    clip: bool = True,
    time_entries: Callable[[], tuple[ContextMenuEntry, ...]] | None = None,
    add_clip_t: float | None = None,
    split_t: float | None = None,
) -> tuple[ContextMenuEntry, ...]:
    slot = actions.row_key(row)
    if slot is None:
        return ()

    def lead(clip_entries: tuple[ContextMenuEntry, ...]) -> tuple[ContextMenuEntry, ...]:
        """The clip's, clipboard, and clicked time's items, above the row's own."""
        editor = actions.editor_for(slot)
        add_entries: tuple[ContextMenuEntry, ...] = ()
        if add_clip_t is not None:
            add_entries = (
                add_clip_entry(editor, slot, add_clip_t, actions.add_clip_at),
            )
        copy_entries: tuple[ContextMenuEntry, ...] = ()
        if clip_entries or add_entries:
            copy_entries = clipboard_entries(
                actions.clip_clipboard,
                editor,
                slot,
                clip=bool(clip_entries),
                paste_t=add_clip_t if add_clip_t is not None else split_t,
                playhead_sec=actions.playhead_sec,
            )
        timed = time_entries() if time_entries is not None else ()
        edit_entries = (
            *clip_entries,
            *add_entries,
            *((CONTEXT_SEPARATOR,) if copy_entries else ()),
            *copy_entries,
        )
        entries = (
            *edit_entries,
            *((CONTEXT_SEPARATOR,) if edit_entries and timed else ()),
            *timed,
        )
        return (*entries, *((CONTEXT_SEPARATOR,) if entries else ()))

    if is_text_key(slot):
        return (
            *lead(
                text_clip_menu_entries(
                    actions.editor_for(slot),
                    slot,
                    actions.seek_to,
                    actions.playhead_sec,
                    actions.split_at_playhead,
                    actions.text_layers.prompt_clip_text,
                    actions.text_layers.prompt_fill,
                    split_t,
                )
                if clip
                else ()
            ),
            *text_layer_items(
                actions.text_layers,
                actions.layer_rows,
                slot,
                "timeline.text",
                on_off=True,
            ),
        )
    tl = session.timeline
    armed = slot in tl.armed_slots
    can_arm = actions.row_arm_available(row)
    arm = ContextMenuItem(
        id="timeline.row.arm",
        label="Arm for recording",
        run=lambda: actions.toggle_arm_row(row),
        enabled=can_arm,
        checked=armed,
        shortcut="A",
        hint=None
        if can_arm
        else "Unlock the timeline to arm"
        if tl.locked
        else "Unlock the layer to arm"
        if session.layers[slot].locked
        else "Turn the layer on to arm",
    )
    solo_waits = take_hint(session, SOLO_LAYER)
    solo = ContextMenuItem(
        id="timeline.row.solo",
        label="Solo visualizer",
        run=lambda: actions.toggle_row_solo(row),
        enabled=solo_waits is None,
        checked=actions.row_solo(row),
        hint=solo_waits,
    )

    clip_entries = (
        clip_menu_entries(
            actions.clip_editor,
            slot,
            actions.seek_to,
            actions.playhead_sec,
            actions.split_at_playhead,
            split_t,
            browse_preset=lambda: actions.browse_clip_preset(slot),
            browse_list_preset=lambda index: actions.browse_list_preset(slot, index),
            convert_to_each_clip=lambda: actions.convert_to_each_clip(slot),
        )
        if clip
        else ()
    )
    return (
        *lead(clip_entries),
        arm,
        solo,
        rename_item(
            session,
            slot,
            lambda: actions.prompt_rename_visualizer(slot),
            "timeline.row",
        ),
        CONTEXT_SEPARATOR,
        *_fill_entries(actions.row_fill, session, slot),
    )


def _fill_entries(
    fill: RowFillController, session: TuningSession, slot: str
) -> tuple[ContextMenuEntry, ...]:
    """What fills the row, then the same for every row."""
    state = fill.state(slot)
    free = state.refusal is None
    all_refusal = fill.refusal(session.layer_z_order)
    return (
        ContextMenuItem(
            id="timeline.row.follow",
            label="Follow stem…" if state.follow_asks else "Follow stem",
            run=lambda: fill.toggle_follow(slot),
            enabled=free,
            checked=state.follows,
            hint=state.refusal,
        ),
        ContextMenuItem(
            id="timeline.row.whole_song",
            label=whole_song_label(state),
            run=lambda: fill.prompt_whole_song(slot),
            enabled=free,
            hint=state.refusal,
        ),
        ContextMenuItem(
            id="timeline.row.clear",
            label="Clear row…",
            run=lambda: fill.prompt_clear(slot),
            enabled=free and state.has_clips,
            hint=state.refusal or (None if state.has_clips else "No clips to clear"),
        ),
        ContextMenuItem(
            id="timeline.fill_all_rows",
            label="Fill all rows…",
            run=fill.prompt_fill_all,
            enabled=all_refusal is None,
            hint=all_refusal,
        ),
    )
