"""Context menu section for a timeline row's selected clip.

On a layer whose presets change on each clip, a Preset submenu chooses the
clip's preset in the browser, picks another, gives it one of the spares, or
sets whether the clip starts
a new preset or continues the one before. On a timer layer, Replace preset
changes the list entry that plays at the clicked time, and Convert to timeline
clip makes the timer's presets clips. Go to the clip's start, split it from a Split submenu (at the playhead or at
the right-clicked time), set its cut in and cut out from submenus, and
delete it. Each
choice calls the same ``ClipEditor`` method as the strip's clip keys and the
inspector's clip rows. Blend is left to the inspector. ``add_clip_entry`` is the row's item for adding a clip at a clicked
time in a gap. Cut out needs an end cue of the clip's own, so it is disabled
on a clip that butts the next one or runs to the song end. With several
clips selected, ``clip_group_menu_entries`` lists only the items that act on
all of them: Split at playhead, Cut in, Cut out, and Delete clips.
``clipboard_entries`` adds Cut, Copy, Duplicate, and Paste here, for layer and
text clips. ``text_clip_menu_entries`` is the text row's list: Edit text in
place of the presets and cuts, which words do not have.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

from cleave.cut_types import CUT_TYPES, CutType
from cleave.timeline import MIN_CLIP_SEC, TimelineClip
from cleave.viz.clip_presets import (
    clip_preset_lock_reason,
    clip_preset_view,
    is_each_clip,
    preset_label,
    spare_presets,
)
from cleave.viz.clip_clipboard import ClipClipboard
from cleave.viz.context_menu import (
    CONTEXT_SEPARATOR,
    ContextMenuEntry,
    ContextMenuItem,
    ContextSubmenu,
)
from cleave.viz.preset_schedule import label_at, row_labels, row_presets
from cleave.viz.overlay_items import text_layer_id_of
from cleave.viz.take_waits import EDIT_CLIPS, take_hint
from cleave.viz.timeline_clip_edits import (
    ClipEditor,
    cut_out_unavailable_hint,
)
from cleave.viz.timeline_text_edits import TextClipEditor

# The most spares the Preset submenu lists; the Preset List page has them all.
MAX_SPARE_ITEMS = 12

T = TypeVar("T")


def clip_menu_entries(
    editor: ClipEditor,
    slot: str,
    seek_to: Callable[[float], None],
    playhead_sec: Callable[[], float],
    split_at_playhead: Callable[[], None],
    split_t: float | None = None,
    browse_preset: Callable[[], None] | None = None,
    browse_list_preset: Callable[[int], None] | None = None,
    convert_to_each_clip: Callable[[], None] | None = None,
) -> tuple[ContextMenuEntry, ...]:
    """Items for *slot*'s selected clip, or () when it has none.

    *split_t* is the right-clicked time Split here splits at; None (a menu
    opened from the keyboard) lists it disabled.
    """
    session = editor.session
    clip = editor.selected(slot)
    if clip is None:
        return clip_group_menu_entries(editor, slot, playhead_sec, split_at_playhead)
    edit_hint = clip_edit_hint(editor, slot)
    editable = edit_hint is None
    cut_out_hint = edit_hint
    if editable and not clip.has_end_cue:
        cut_out_hint = cut_out_unavailable_hint(clip)
    playhead = playhead_sec()
    can_split = _inside(clip.start, clip.end, playhead)
    split_hint = edit_hint
    if editable and not can_split:
        split_hint = "Move the playhead inside this clip"
    can_split_here = split_t is not None and _inside(clip.start, clip.end, split_t)
    split_here_hint = edit_hint
    if editable and not can_split_here:
        split_here_hint = (
            "Right-click inside the clip to split there"
            if split_t is None
            else "Too close to the clip's edge"
        )
    start = clip.start
    preset_entries: tuple[ContextMenuEntry, ...] = ()
    if is_each_clip(session, slot):
        preset_entries = (
            _preset_submenu(
                editor,
                slot,
                clip,
                browse_preset,
                edit_hint or clip_preset_lock_reason(session, slot),
            ),
        )
    elif (
        session.layers[slot].preset_switching_trigger == "timer"
        and browse_list_preset is not None
        and convert_to_each_clip is not None
    ):
        preset_entries = timer_preset_entries(
            editor,
            slot,
            clip.start if split_t is None else split_t,
            browse_list_preset,
            convert_to_each_clip,
            edit_hint,
        )
    return (
        ContextMenuItem(
            id="timeline.clip.go_to",
            label="Go to clip start",
            run=lambda: seek_to(start),
            shortcut="Enter",
        ),
        *preset_entries,
        ContextSubmenu(
            id="timeline.clip.split_menu",
            label="Split",
            items=(
                ContextMenuItem(
                    id="timeline.clip.split",
                    label="At playhead",
                    run=split_at_playhead,
                    enabled=editable and can_split,
                    shortcut="Ctrl+K",
                    hint=split_hint,
                ),
                ContextMenuItem(
                    id="timeline.clip.split_here",
                    label="Here",
                    run=lambda: editor.split_at(slot, split_t)
                    if split_t is not None
                    else None,
                    enabled=editable and can_split_here,
                    hint=split_here_hint,
                ),
            ),
            enabled=editable,
            hint=edit_hint,
        ),
        ContextSubmenu(
            id="timeline.clip.cut_in",
            label="Cut in",
            items=_options(
                "timeline.clip.cut_in",
                CUT_TYPES,
                _cut_value(clip.cut_in),
                _cut_label,
                lambda cut: editor.set_cut_in(slot, cut),
            ),
            enabled=editable,
            shortcut="C",
            hint=edit_hint,
        ),
        ContextSubmenu(
            id="timeline.clip.cut_out",
            label="Cut out",
            items=_options(
                "timeline.clip.cut_out",
                CUT_TYPES,
                _cut_value(clip.cut_out),
                _cut_label,
                lambda cut: editor.set_cut_out(slot, cut),
            ),
            enabled=editable and clip.has_end_cue,
            shortcut="Shift+C",
            hint=cut_out_hint,
        ),
        ContextMenuItem(
            id="timeline.clip.delete",
            label="Delete clip…",
            run=lambda: editor.prompt_delete_selected(slot),
            enabled=editable,
            shortcut="Delete",
            hint=edit_hint,
        ),
    )


def clip_group_menu_entries(
    editor: ClipEditor,
    slot: str,
    playhead_sec: Callable[[], float],
    split_at_playhead: Callable[[], None],
) -> tuple[ContextMenuEntry, ...]:
    """Items that act on every selected clip, when several include one on *slot*.

    Values start from the anchor clip, as the strip keys cycle from it.
    """
    targets = editor.targets(slot)
    lead = editor.lead(slot)
    if len(targets) < 2 or lead is None:
        return ()
    # A lock on any of their layers holds the whole selection.
    edit_hint = clip_edit_hint(editor, slot) or editor.targets_lock_reason(slot)
    editable = edit_hint is None
    playhead = playhead_sec()
    can_split = any(_inside(clip.start, clip.end, playhead) for _, clip in targets)
    split_hint = edit_hint
    if editable and not can_split:
        split_hint = "Move the playhead inside a selected clip"
    any_end_cue = any(clip.has_end_cue for _, clip in targets)
    cut_out_hint = edit_hint
    if editable and not any_end_cue:
        cut_out_hint = "None of these clips has an end of its own"
    return (
        ContextMenuItem(
            id="timeline.clip.split",
            label="Split at playhead",
            run=split_at_playhead,
            enabled=editable and can_split,
            shortcut="Ctrl+K",
            hint=split_hint,
        ),
        ContextSubmenu(
            id="timeline.clip.cut_in",
            label="Cut in",
            items=_options(
                "timeline.clip.cut_in",
                CUT_TYPES,
                _cut_value(lead.cut_in),
                _cut_label,
                lambda cut: editor.set_cut_in(slot, cut),
            ),
            enabled=editable,
            shortcut="C",
            hint=edit_hint,
        ),
        ContextSubmenu(
            id="timeline.clip.cut_out",
            label="Cut out",
            items=_options(
                "timeline.clip.cut_out",
                CUT_TYPES,
                _cut_value(lead.cut_out),
                _cut_label,
                lambda cut: editor.set_cut_out(slot, cut),
            ),
            enabled=editable and any_end_cue,
            shortcut="Shift+C",
            hint=cut_out_hint,
        ),
        ContextMenuItem(
            id="timeline.clip.delete",
            label="Delete clips…",
            run=lambda: editor.prompt_delete_selected(slot),
            enabled=editable,
            shortcut="Delete",
            hint=edit_hint,
        ),
    )


def timer_preset_entries(
    editor: ClipEditor,
    slot: str,
    t_sec: float,
    browse_list_preset: Callable[[int], None],
    convert_to_each_clip: Callable[[], None],
    edit_hint: str | None,
) -> tuple[ContextMenuEntry, ...]:
    """Replace the preset the timer plays at *t_sec*, or make the presets clips."""
    session = editor.session
    label = label_at(
        row_labels(editor.clips(slot), row_presets(session, slot)),
        t_sec,
    )
    index = None if label is None else label.index
    layer_hint = "Unlock the layer first" if session.layers[slot].locked else None
    replace_hint = layer_hint
    if replace_hint is None and index is None:
        replace_hint = "No preset plays here"
    convert_hint = layer_hint if layer_hint is not None else edit_hint
    return (
        ContextMenuItem(
            id="timeline.clip.replace_preset",
            label="Replace preset\u2026",
            run=lambda: browse_list_preset(index) if index is not None else None,
            enabled=replace_hint is None,
            hint=replace_hint,
        ),
        ContextMenuItem(
            id="timeline.clip.convert_to_each_clip",
            label="Convert to timeline clip",
            run=convert_to_each_clip,
            enabled=convert_hint is None,
            hint=convert_hint,
        ),
    )


def _preset_submenu(
    editor: ClipEditor,
    slot: str,
    clip: TimelineClip,
    browse_preset: Callable[[], None] | None,
    edit_hint: str | None,
) -> ContextSubmenu:
    return ContextSubmenu(
        id="timeline.clip.preset",
        label="Preset",
        items=clip_preset_items(editor, slot, clip, browse_preset, edit_hint),
        enabled=edit_hint is None,
        hint=edit_hint,
    )


def clip_preset_items(
    editor: ClipEditor,
    slot: str,
    clip: TimelineClip,
    browse_preset: Callable[[], None] | None,
    edit_hint: str | None,
) -> tuple[ContextMenuEntry, ...]:
    """Choose, pick, a spare, and starts or continues, for an each-clip layer.

    The strip's Preset submenu and the inspector's clip preset row share them.
    """
    view = clip_preset_view(editor.session, slot, clip, editor.duration_sec)
    editable = edit_hint is None
    own_hint = edit_hint
    if editable and not view.starts:
        own_hint = "This clip continues the preset before it"
    starts_hint = edit_hint
    if editable and not view.butted:
        starts_hint = "A clip after a gap always starts a new preset"
    return (
        ContextMenuItem(
            id="timeline.clip.preset.browse",
            label="Choose preset\u2026",
            run=browse_preset if browse_preset is not None else lambda: None,
            enabled=editable and view.starts and browse_preset is not None,
            hint=own_hint,
        ),
        ContextMenuItem(
            id="timeline.clip.preset.pick",
            label="Pick another",
            run=lambda: editor.pick_another_preset(slot),
            enabled=editable and view.starts,
            hint=own_hint,
        ),
        *_spare_items(editor, slot, editable and view.starts, own_hint),
        CONTEXT_SEPARATOR,
        ContextMenuItem(
            id="timeline.clip.preset.starts",
            label="Starts a new preset",
            run=lambda: editor.set_starts_preset(slot, True),
            checked=view.starts,
            enabled=editable and view.butted,
            hint=starts_hint,
        ),
        ContextMenuItem(
            id="timeline.clip.preset.continues",
            label="Continues the clip before",
            run=lambda: editor.set_starts_preset(slot, False),
            checked=not view.starts,
            enabled=editable and view.butted,
            hint=starts_hint,
        ),
    )


def _spare_items(
    editor: ClipEditor, slot: str, enabled: bool, hint: str | None
) -> tuple[ContextMenuEntry, ...]:
    """The presets no clip holds, one item each, to give the clip."""
    by_file = {
        entry.file: entry
        for entry in reversed(spare_presets(editor.session, slot, editor.duration_sec))
    }
    spares = list(reversed(by_file.values()))
    if not spares:
        return ()
    items: list[ContextMenuEntry] = [CONTEXT_SEPARATOR]
    items += [
        ContextMenuItem(
            id=f"timeline.clip.preset.spare.{index}",
            label=f"Use {preset_label(entry.display_name)}",
            run=lambda entry=entry: editor.use_spare(slot, entry),
            enabled=enabled,
            hint=hint,
        )
        for index, entry in enumerate(spares[:MAX_SPARE_ITEMS])
    ]
    more = len(spares) - MAX_SPARE_ITEMS
    if more > 0:
        items.append(
            ContextMenuItem(
                id="timeline.clip.preset.spare.more",
                label=f"{more} more in the Preset List",
                run=lambda: None,
                enabled=False,
            )
        )
    return tuple(items)


def text_clip_menu_entries(
    editor: TextClipEditor,
    key: str,
    seek_to: Callable[[float], None],
    playhead_sec: Callable[[], float],
    split_at_playhead: Callable[[], None],
    edit_words: Callable[[str], None],
    edit_title: Callable[[str], None] | None = None,
    split_t: float | None = None,
) -> tuple[ContextMenuEntry, ...]:
    """Items for the text row *key*'s selected clips, or () when it has none.
    *edit_title* is None for a layer that shows no titles."""
    targets = editor.targets(key)
    layer_id = text_layer_id_of(key)
    if not targets or layer_id is None:
        return ()
    edit_hint = clip_edit_hint(editor, key)
    playhead = playhead_sec()
    split_hint = edit_hint
    if split_hint is None and not any(
        _inside(clip.start, clip.end, playhead) for _, clip in targets
    ):
        split_hint = "Move the playhead inside a selected clip"
    several = len(targets) > 1
    delete = ContextMenuItem(
        id="timeline.clip.delete",
        label="Delete clips…" if several else "Delete clip…",
        run=lambda: editor.prompt_delete_selected(key),
        enabled=edit_hint is None,
        shortcut="Delete",
        hint=edit_hint,
    )
    if several:
        return (
            ContextMenuItem(
                id="timeline.clip.split",
                label="Split at playhead",
                run=split_at_playhead,
                enabled=split_hint is None,
                shortcut="Ctrl+K",
                hint=split_hint,
            ),
            delete,
        )
    clip = targets[0][1]
    here_hint = edit_hint
    if here_hint is None and (
        split_t is None or not _inside(clip.start, clip.end, split_t)
    ):
        here_hint = (
            "Right-click inside the clip to split there"
            if split_t is None
            else "Too close to the clip's edge"
        )
    return (
        *(
            ()
            if edit_title is None
            else (
                ContextMenuItem(
                    id="timeline.clip.edit_title",
                    label="Edit title…",
                    run=lambda: edit_title(layer_id),
                    enabled=edit_hint is None,
                    hint=edit_hint,
                ),
            )
        ),
        ContextMenuItem(
            id="timeline.clip.edit_text",
            label="Edit text\u2026",
            run=lambda: edit_words(layer_id),
            enabled=edit_hint is None,
            hint=edit_hint,
        ),
        ContextMenuItem(
            id="timeline.clip.go_to",
            label="Go to clip start",
            run=lambda: seek_to(clip.start),
            shortcut="Enter",
        ),
        ContextSubmenu(
            id="timeline.clip.split_menu",
            label="Split",
            items=(
                ContextMenuItem(
                    id="timeline.clip.split",
                    label="At playhead",
                    run=split_at_playhead,
                    enabled=split_hint is None,
                    shortcut="Ctrl+K",
                    hint=split_hint,
                ),
                ContextMenuItem(
                    id="timeline.clip.split_here",
                    label="Here",
                    run=lambda: editor.split_at(key, split_t)
                    if split_t is not None
                    else None,
                    enabled=here_hint is None,
                    hint=here_hint,
                ),
            ),
            enabled=edit_hint is None,
            hint=edit_hint,
        ),
        delete,
    )


def clipboard_entries(
    clipboard: ClipClipboard,
    editor: ClipEditor | TextClipEditor,
    slot: str,
    *,
    clip: bool,
    paste_t: float | None,
    playhead_sec: Callable[[], float],
) -> tuple[ContextMenuEntry, ...]:
    """Cut, Copy, and Duplicate for the selected clips (with *clip*), then Paste.

    Paste here pastes at *paste_t*, the right-clicked time; a menu opened
    from the keyboard has none, so it offers Paste at the playhead instead.
    """
    edit_hint = clip_edit_hint(editor, slot)
    has_targets = clip and bool(editor.targets(slot))
    selection_hint = edit_hint
    if selection_hint is None and isinstance(editor, ClipEditor):
        selection_hint = editor.targets_lock_reason(slot)
    items: list[ContextMenuEntry] = []
    if has_targets:
        items += [
            ContextMenuItem(
                id="timeline.clip.cut",
                label="Cut",
                run=lambda: clipboard.cut(slot),
                enabled=selection_hint is None,
                shortcut="Ctrl+X",
                hint=selection_hint,
            ),
            ContextMenuItem(
                id="timeline.clip.copy",
                label="Copy",
                run=lambda: clipboard.copy(slot),
                shortcut="Ctrl+C",
            ),
            ContextMenuItem(
                id="timeline.clip.duplicate",
                label="Duplicate",
                run=lambda: clipboard.duplicate(slot),
                enabled=selection_hint is None,
                shortcut="Ctrl+D",
                hint=selection_hint,
            ),
        ]
    paste_hint = edit_hint or clipboard.paste_hint(slot)
    if paste_t is None:
        items.append(
            ContextMenuItem(
                id="timeline.clip.paste",
                label="Paste",
                run=lambda: clipboard.paste(slot, playhead_sec()),
                enabled=paste_hint is None,
                shortcut="Ctrl+V",
                hint=paste_hint,
            )
        )
    else:
        items.append(
            ContextMenuItem(
                id="timeline.clip.paste_here",
                label="Paste here",
                run=lambda: clipboard.paste(slot, paste_t),
                enabled=paste_hint is None,
                hint=paste_hint,
            )
        )
    return tuple(items)


def add_clip_entry(
    editor: ClipEditor | TextClipEditor,
    slot: str,
    t_sec: float,
    add_clip_at: Callable[[str, float], None],
) -> ContextMenuItem:
    """Item that adds a clip on *slot* from *t_sec*. On a text row it then asks
    for the clip's words."""
    edit_hint = clip_edit_hint(editor, slot)
    return ContextMenuItem(
        id="timeline.clip.add",
        label="Add clip here" if text_layer_id_of(slot) is None else "Add clip here…",
        run=lambda: add_clip_at(slot, t_sec),
        enabled=edit_hint is None,
        hint=edit_hint,
    )


def _inside(start: float, end: float, t_sec: float) -> bool:
    # A split leaves both parts at least MIN_CLIP_SEC long (ClipEditor.split_at).
    return start + MIN_CLIP_SEC <= t_sec <= end - MIN_CLIP_SEC


def clip_edit_hint(editor: ClipEditor | TextClipEditor, key: str) -> str | None:
    """Why the clips on the row *key* cannot be edited now, or None when they can."""
    if editor.row_allowed(key):
        return None
    waits = take_hint(editor.session, EDIT_CLIPS)
    if waits is not None:
        return waits
    if isinstance(editor, TextClipEditor):
        return "Unlock the Overlay to edit text"
    if editor.session.timeline.locked:
        return "Unlock the timeline to edit clips"
    return "Unlock the layer to edit its clips"


def _options(
    id_prefix: str,
    options: tuple[T, ...],
    current: T,
    label: Callable[[T], str],
    write: Callable[[T], None],
) -> tuple[ContextMenuItem, ...]:
    return tuple(
        ContextMenuItem(
            id=f"{id_prefix}.{option if option is not None else 'none'}",
            label=label(option),
            run=lambda option=option: write(option),
            checked=option == current,
        )
        for option in options
    )


def _cut_value(cut: CutType | None) -> CutType:
    return cut if cut in CUT_TYPES else "none"


def _cut_label(cut: CutType) -> str:
    return cut.capitalize()
