"""Right-click menu for a timeline strip row.

Override the row's visibility, release every override, arm it for
recording, and solo its layer. Each item calls the same ``TimelineControls``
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
from cleave.viz.overlay_items import text_layer_id_of
from cleave.viz.strip_rows import is_text_key
from cleave.viz.text_layer_controls import TextLayersControls
from cleave.viz.text_layer_menu import text_layer_items
from cleave.viz.timeline_text_edits import TextClipEditor
from cleave.viz.session import TuningSession
from cleave.viz.timeline_clip_edits import (
    TIMELINE_OFF_OVERRIDE_REASON,
    TIMELINE_OFF_RECORD_REASON,
    ClipEditor,
)

class TimelineRowMenuActions(Protocol):
    @property
    def clip_editor(self) -> ClipEditor: ...

    @property
    def clip_clipboard(self) -> ClipClipboard: ...

    @property
    def text_layers(self) -> TextLayersControls: ...

    def editor_for(self, key: str) -> ClipEditor | TextClipEditor: ...

    def row_key(self, row: int) -> str | None: ...


    def row_arm_available(self, row: int) -> bool: ...

    def row_solo(self, row: int) -> bool: ...

    def toggle_row_solo(self, row: int) -> None: ...

    def toggle_override(self, slot: str) -> None: ...

    def release_all_overrides(self) -> None: ...

    def toggle_arm_row(self, row: int) -> None: ...

    def seek_to(self, t_sec: float) -> None: ...

    def add_clip_at(self, slot: str, t_sec: float) -> None: ...

    def split_at_playhead(self) -> None: ...

    def playhead_sec(self) -> float: ...

    def browse_clip_preset(self, slot: str) -> None: ...

    def browse_list_preset(self, slot: str, index: int) -> None: ...

    def convert_to_each_clip(self, slot: str) -> None: ...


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
        layer = actions.text_layers.layer(text_layer_id_of(slot) or "")
        return (
            *lead(
                text_clip_menu_entries(
                    actions.editor_for(slot),
                    slot,
                    actions.seek_to,
                    actions.playhead_sec,
                    actions.split_at_playhead,
                    actions.text_layers.prompt_clip_text,
                    actions.text_layers.prompt_clip_title
                    if layer.look().title_enabled
                    else None,
                    split_t,
                )
                if clip
                else ()
            ),
            *text_layer_items(actions.text_layers, slot, "timeline.text", on_off=True),
        )
    tl = session.timeline
    recording = bool(tl.recording)
    # Arms and overrides wait, unseen, while the timeline is off.
    overridden = tl.enabled and slot in tl.override_slots
    armed = tl.enabled and slot in tl.armed_slots
    if recording:
        override_hint: str | None = "Stop recording to change overrides"
    elif not tl.enabled:
        override_hint = TIMELINE_OFF_OVERRIDE_REASON
    elif armed:
        override_hint = "Disarm this row to override it"
    else:
        override_hint = None
    override = ContextMenuItem(
        id="timeline.row.override",
        label="Override visibility",
        run=lambda: actions.toggle_override(slot),
        enabled=override_hint is None,
        checked=overridden,
        shortcut="Shift+Enter",
        hint=override_hint,
    )

    any_override = bool(tl.override_slots)
    if recording:
        release_hint: str | None = "Stop recording to change overrides"
    elif not tl.enabled:
        release_hint = TIMELINE_OFF_OVERRIDE_REASON
    elif not any_override:
        release_hint = "No row is overridden"
    else:
        release_hint = None
    release_all = ContextMenuItem(
        id="timeline.row.release_overrides",
        label="Release all overrides",
        run=actions.release_all_overrides,
        enabled=release_hint is None,
        hint=release_hint,
    )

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
        else TIMELINE_OFF_RECORD_REASON
        if not tl.enabled
        else "Unlock the timeline to arm"
        if tl.locked
        else "Unlock the layer to arm",
    )
    solo = ContextMenuItem(
        id="timeline.row.solo",
        label="Solo layer",
        run=lambda: actions.toggle_row_solo(row),
        checked=actions.row_solo(row),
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
        override,
        release_all,
        CONTEXT_SEPARATOR,
        arm,
        solo,
    )
