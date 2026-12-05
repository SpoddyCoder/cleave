"""Right-click menu for a preset row in the inspector or the preset browser.

The directory row offers Browse presets, a Jump to directory submenu of the
library collections (favourites and their tags, roles, blacklisted), and Check
presets in this folder. A preset list entry
offers Audition; Cut, Copy, a Paste submenu (over, before, after), and
Duplicate; Replace with (the browser), a Current preset submenu (replace this
entry, insert after it, add to the end of the list); Populate and Clear list
(after a confirmation); Screen presets in this list; Move up and down, and
Remove; then Favourite, Tags (the
tag picker), Blacklist, and a Role submenu. The layer's current preset row offers Browse
presets, Copy and Paste, Add to preset list, and the same curation items. A
selected clip's preset row offers the strip clip menu's preset items for the
layer's switching, then Copy and the curation items. A
preset in the browser offers Copy and the curation items. A browser folder,
the Favourites folder or one of its tags, or a role folder offers Screen
presets in this folder (blacklisted folders do not). Inside the
browser's Favourites folder, a tag folder offers Rename and Delete, and
anywhere there offers New tag. A right-click on the
Preset List page away from any entry (the only way in while the list is
empty) offers Paste at the end of the list, Add current preset, Populate,
Clear list, and Screen presets in this list. Each item calls the same path as its key, and a disabled item
says why in its hint.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from cleave.cue_roles import CUE_ROLES, CueRole
from cleave.preset_library import (
    FavouriteTag,
    PresetCollection,
    PresetLibrary,
    collection_label,
)

from cleave.viz.commands import COPY, CUT, DUPLICATE, PASTE, PASTE_AFTER
from cleave.viz.context_menu import (
    ContextMenuEntry,
    ContextMenuItem,
    ContextMenuProvider,
    ContextSubmenu,
    join_groups,
)
from cleave.viz.preset_browser import BrowserRow, BrowserRowKind
from cleave.viz.preset_screening_scope import (
    ScreeningScope,
    collection_scope,
    folder_scope,
    layer_folder_scope,
    layer_list_scope,
)
from cleave.viz.preset_curation_controls import NEW_TAG_LABEL, TAGS_LABEL
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.clip_context_menu import (
    clip_edit_hint,
    clip_preset_items,
    timer_preset_entries,
)
from cleave.viz.clip_presets import (
    clip_preset_list,
    clip_preset_lock_reason,
    is_each_clip,
)
from cleave.viz.row_spec import section_lock_blocks_mutation

if TYPE_CHECKING:
    from cleave.viz.controls import TuningControls

PRESET_MENU_KINDS = frozenset(
    {
        RowKind.TRACK_PRESET_DIR,
        RowKind.TRACK_PRESET,
        RowKind.TRACK_PRESET_LIST_ITEM,
        RowKind.TIMELINE_CLIP_PRESET,
    }
)

_LOCK_HINT = "Locked: unlock to change"
_NO_PROJECT_HINT = "No project open"
_JOBS_BUSY_HINT = "Cleave is reading or screening presets"
_EMPTY_LIST_HINT = "The preset list is empty"


def preset_row_menu(controls: TuningControls, desc: RowDescriptor) -> ContextMenuProvider:
    """Provider for the preset row *desc*; empty once the row is gone."""

    def entries() -> tuple[ContextMenuEntry, ...]:
        return preset_row_menu_entries(controls, desc)

    return entries


def preset_row_menu_entries(
    controls: TuningControls, desc: RowDescriptor
) -> tuple[ContextMenuEntry, ...]:
    slot = desc.slot
    if slot is None or slot not in controls.session.layers:
        return ()
    if desc.kind is RowKind.TRACK_PRESET_LIST_ITEM:
        index = desc.preset_index
        presets = controls.session.layers[slot].preset_list
        if index is None or not 0 <= index < len(presets):
            return ()
        return join_groups(
            [
                (_audition_item(controls, slot, index),),
                _clipboard_items(controls, desc, slot, index),
                _fill_items(controls, desc, slot, index),
                _whole_list_items(controls, desc, slot),
                (_screen_list_item(controls, slot),),
                _list_edit_items(controls, desc, slot, index),
                _curate_items(controls, desc, slot),
            ]
        )
    if desc.kind is RowKind.TRACK_PRESET_DIR:
        return join_groups(
            [
                (_browse_item(controls, desc, slot),),
                _jump_items(controls, desc, slot),
                (
                    _screen_item(
                        controls,
                        "preset.screen_folder",
                        "Screen presets in this folder…",
                        layer_folder_scope(controls.session, controls.library, slot),
                    ),
                ),
            ]
        )
    if desc.kind is RowKind.TIMELINE_CLIP_PRESET:
        return _clip_preset_entries(controls, desc, slot)
    if desc.kind is RowKind.TRACK_PRESET:
        return join_groups(
            [
                (_browse_item(controls, desc, slot),),
                _preset_row_clipboard_items(controls, desc, slot),
                (_add_item(controls, desc, slot, label="Add to preset list"),),
                _curate_items(controls, desc, slot),
            ]
        )
    return ()


def _clip_preset_entries(
    controls: TuningControls, desc: RowDescriptor, slot: str
) -> tuple[ContextMenuEntry, ...]:
    """The selected clip's preset: replace it as the layer switches, then curate it."""
    editor = controls.clip_editor
    clip = editor.selected(slot)
    if clip is None:
        return ()
    session = controls.session
    layer = session.layers[slot]
    edit_hint = clip_edit_hint(session)
    actions: tuple[ContextMenuEntry, ...] = ()
    if is_each_clip(session, slot):
        actions = clip_preset_items(
            editor,
            slot,
            clip,
            lambda: controls.browse_clip_preset(slot),
            edit_hint or clip_preset_lock_reason(session, slot),
        )
    elif layer.preset_switching != "on":
        actions = (_browse_item(controls, desc, slot),)
    elif layer.preset_switching_trigger == "timer":
        actions = timer_preset_entries(
            editor,
            slot,
            clip.start,
            lambda index: controls.browse_list_preset(slot, index),
            lambda: controls.convert_to_each_clip(slot),
            edit_hint,
        )
    src = controls.preset_list.resolve_file_path(slot, desc.kind, desc)
    if src is None:
        return actions
    copy = ContextMenuItem(
        id="preset.copy",
        label="Copy",
        run=lambda: controls.preset_clipboard.copy_path(src),
        shortcut=COPY.shortcut,
    )
    return join_groups(
        [actions, (copy,), _curate_path_items(controls, desc, slot, src)]
    )


def preset_list_page_menu(
    controls: TuningControls, slot: str
) -> ContextMenuProvider:
    """Provider for the Preset List page itself, off any entry (or an empty list)."""
    # The heading row ignores the lock; an entry's kind carries the list's.
    desc = RowDescriptor(RowKind.TRACK_PRESET_LIST_ITEM, slot=slot)

    def entries() -> tuple[ContextMenuEntry, ...]:
        if slot not in controls.session.layers:
            return ()
        clipboard = controls.preset_clipboard
        if section_lock_blocks_mutation(controls.session, desc):
            paste_hint: str | None = _LOCK_HINT
        else:
            paste_hint = clipboard.paste_hint()
        return join_groups(
            [
                (
                    ContextMenuItem(
                        id="preset.paste_end",
                        label="Paste",
                        run=lambda: clipboard.paste_at_end(slot),
                        enabled=paste_hint is None,
                        hint=paste_hint,
                    ),
                ),
                (_add_item(controls, desc, slot, label="Add current preset"),),
                _whole_list_items(controls, desc, slot),
                (_screen_list_item(controls, slot),),
            ]
        )

    return entries


def browser_preset_menu(
    controls: TuningControls, slot: str, path: Path
) -> ContextMenuProvider:
    """Provider for a preset listed in the preset browser."""
    desc = RowDescriptor(RowKind.TRACK_PRESET, slot=slot)

    def entries() -> tuple[ContextMenuEntry, ...]:
        if slot not in controls.session.layers:
            return ()
        copy = ContextMenuItem(
            id="preset.copy",
            label="Copy",
            run=lambda: controls.preset_clipboard.copy_path(path),
            shortcut=COPY.shortcut,
        )
        return join_groups([(copy,), _curate_path_items(controls, desc, slot, path)])

    return entries


def browser_tag_menu(controls: TuningControls, tag: str | None) -> ContextMenuProvider:
    """Provider inside the browser's Favourites: Rename and Delete for *tag*, New tag."""

    def entries() -> tuple[ContextMenuEntry, ...]:
        curation = controls.preset_curation
        new = ContextMenuItem(
            id="tag.new", label=NEW_TAG_LABEL, run=lambda: curation.prompt_new_tag()
        )
        if tag is None or tag not in curation.tags():
            return (new,)
        return join_groups(
            [
                (
                    ContextMenuItem(
                        id="tag.rename",
                        label="Rename…",
                        run=lambda: curation.prompt_rename_tag(tag),
                        shortcut="F2",
                    ),
                    ContextMenuItem(
                        id="tag.delete",
                        label="Delete…",
                        run=lambda: curation.prompt_delete_tag(tag),
                        shortcut="Delete",
                    ),
                ),
                (new,),
            ]
        )

    return entries


_SCREENABLE_COLLECTIONS: frozenset[PresetCollection] = frozenset(
    {"all_favourites", *CUE_ROLES}
)


def browser_folder_scope(library: PresetLibrary, row: BrowserRow) -> ScreeningScope | None:
    """What Screen presets in this folder screens for a browser folder row: a
    folder and the folders under it, Favourites or one tag, or a role.
    Blacklisted folders and preset rows have none."""
    if row.kind is BrowserRowKind.FOLDER and row.path is not None:
        return folder_scope(library, row.path, row.path.name)
    if row.kind is not BrowserRowKind.COLLECTION or row.collection is None:
        return None
    collection = "all_favourites" if row.collection == "favourites" else row.collection
    if isinstance(collection, FavouriteTag) or collection in _SCREENABLE_COLLECTIONS:
        return collection_scope(library, collection)
    return None


def browser_folder_menu(
    controls: TuningControls,
    scope: ScreeningScope,
    then: ContextMenuProvider | None = None,
) -> ContextMenuProvider:
    """Provider on a browser folder: Screen presets in this folder, then the
    items of *then* (the tag items inside Favourites)."""

    def entries() -> tuple[ContextMenuEntry, ...]:
        screen = _screen_item(
            controls, "browser.screen_folder", "Screen presets in this folder…", scope
        )
        return join_groups([(screen,), then() if then is not None else ()])

    return entries


def browser_restore_menu(
    controls: TuningControls, folder: PresetCollection
) -> ContextMenuProvider:
    """Provider on a reason folder in curation's Blacklisted: Restore all."""

    def entries() -> tuple[ContextMenuEntry, ...]:
        empty = not controls.library.collection_paths(folder)
        return (
            ContextMenuItem(
                id="blacklist.restore_folder",
                label="Restore all in this folder…",
                run=lambda: controls.preset_curation.prompt_restore_blacklist(folder),
                shortcut="Delete",
                enabled=not empty,
                hint="No presets in this folder" if empty else None,
            ),
        )

    return entries


def _screen_item(
    controls: TuningControls,
    item_id: str,
    label: str,
    scope: ScreeningScope,
    hint: str | None = None,
) -> ContextMenuItem:
    """Open Screen presets on *scope* alone. *hint* disables it, saying why."""
    if hint is None and controls.preset_jobs_busy:
        hint = _JOBS_BUSY_HINT
    return ContextMenuItem(
        id=item_id,
        label=label,
        run=lambda: controls.preset_screening.prompt(scope),
        enabled=hint is None,
        hint=hint,
    )


def _screen_list_item(controls: TuningControls, slot: str) -> ContextMenuItem:
    empty = not controls.session.layers[slot].preset_list
    return _screen_item(
        controls,
        "preset.screen_list",
        "Screen presets in this list…",
        layer_list_scope(controls.session, slot),
        hint=_EMPTY_LIST_HINT if empty else None,
    )


def _browse_item(
    controls: TuningControls, desc: RowDescriptor, slot: str
) -> ContextMenuItem:
    locked = section_lock_blocks_mutation(controls.session, desc)
    return ContextMenuItem(
        id="preset.browse",
        label="Browse presets…",
        run=lambda: controls.preset_browser.open(slot),
        enabled=not locked,
        hint=_LOCK_HINT if locked else None,
    )


def _jump_items(
    controls: TuningControls, desc: RowDescriptor, slot: str
) -> tuple[ContextMenuEntry, ...]:
    """Jump to directory: a submenu of the library collections."""
    playlist = controls.session.layers[slot].playlist
    collections = playlist.catalog.collections()
    if not collections:
        return ()
    locked = section_lock_blocks_mutation(controls.session, desc)
    mutations = controls.layer_mutations
    targets: list[PresetCollection] = []
    for collection in collections:
        targets.append(collection)
        if collection == "favourites":
            targets.extend(playlist.catalog.favourite_collections())
    return (
        ContextSubmenu(
            id="preset.jump",
            label="Jump to directory",
            items=tuple(
                ContextMenuItem(
                    id=(
                        f"preset.jump.{collection}"
                        if isinstance(collection, str)
                        else f"preset.jump.tag.{collection.name}"
                    ),
                    label=collection_label(collection, full=True),
                    run=lambda collection=collection: mutations.jump_to_collection(
                        slot, collection
                    ),
                    checked=playlist.collection == collection,
                )
                for collection in targets
            ),
            enabled=not locked,
            hint=_LOCK_HINT if locked else None,
        ),
    )


def _audition_item(controls: TuningControls, slot: str, index: int) -> ContextMenuItem:
    return ContextMenuItem(
        id="preset.audition",
        label="Audition",
        run=lambda: controls.preset_list.audition(slot, index),
        shortcut="Enter",
    )


def _list_edit_items(
    controls: TuningControls, desc: RowDescriptor, slot: str, index: int
) -> tuple[ContextMenuEntry, ...]:
    locked = section_lock_blocks_mutation(controls.session, desc)
    last = len(controls.session.layers[slot].preset_list) - 1
    preset_list = controls.preset_list
    remove_hint = _take_out_hint(controls, desc, slot, index)

    def move_hint(at_end: bool, end_hint: str) -> str | None:
        if locked:
            return _LOCK_HINT
        return end_hint if at_end else None

    return (
        ContextMenuItem(
            id="preset.move_up",
            label="Move up",
            run=lambda: preset_list.move_item(slot, index, -1),
            enabled=not locked and index > 0,
            hint=move_hint(index <= 0, "Already the first preset"),
        ),
        ContextMenuItem(
            id="preset.move_down",
            label="Move down",
            run=lambda: preset_list.move_item(slot, index, 1),
            enabled=not locked and index < last,
            hint=move_hint(index >= last, "Already the last preset"),
        ),
        ContextMenuItem(
            id="preset.remove",
            label="Remove from list",
            run=lambda: preset_list.remove(slot, index),
            enabled=remove_hint is None,
            shortcut="Delete",
            hint=remove_hint,
        ),
    )


def _take_out_hint(
    controls: TuningControls, desc: RowDescriptor, slot: str, index: int
) -> str | None:
    """Why entry *index* cannot leave the list: a lock on it, or on its clip."""
    if section_lock_blocks_mutation(controls.session, desc):
        return _LOCK_HINT
    held = len(clip_preset_list(controls.session, slot, controls.duration_sec))
    if index >= held:
        return None
    return clip_preset_lock_reason(controls.session, slot)


def _clear_item(
    controls: TuningControls, desc: RowDescriptor, slot: str
) -> ContextMenuItem:
    if section_lock_blocks_mutation(controls.session, desc):
        hint: str | None = _LOCK_HINT
    elif not controls.session.layers[slot].preset_list:
        hint = "The list is already empty"
    else:
        hint = clip_preset_lock_reason(controls.session, slot)
    return ContextMenuItem(
        id="preset.clear",
        label="Clear list…",
        run=lambda: controls.preset_list.prompt_clear(slot),
        enabled=hint is None,
        hint=hint,
    )


def _clipboard_items(
    controls: TuningControls, desc: RowDescriptor, slot: str, index: int
) -> tuple[ContextMenuEntry, ...]:
    """Cut, Copy, a Paste submenu, and Duplicate for list entry *index*."""
    hint = _LOCK_HINT if section_lock_blocks_mutation(controls.session, desc) else None
    cut_hint = _take_out_hint(controls, desc, slot, index)
    clipboard = controls.preset_clipboard
    return (
        ContextMenuItem(
            id="preset.cut",
            label="Cut",
            run=lambda: clipboard.cut_entry(slot, index),
            enabled=cut_hint is None,
            shortcut=CUT.shortcut,
            hint=cut_hint,
        ),
        ContextMenuItem(
            id="preset.copy",
            label="Copy",
            run=lambda: clipboard.copy_entry(slot, index),
            shortcut=COPY.shortcut,
        ),
        _paste_submenu(controls, desc, slot, index),
        ContextMenuItem(
            id="preset.duplicate",
            label="Duplicate",
            run=lambda: controls.preset_list.duplicate(slot, index),
            enabled=hint is None,
            shortcut=DUPLICATE.shortcut,
            hint=hint,
        ),
    )


def _paste_submenu(
    controls: TuningControls, desc: RowDescriptor, slot: str, index: int
) -> ContextSubmenu:
    """Paste over, before, and after list entry *index*."""
    clipboard = controls.preset_clipboard
    if section_lock_blocks_mutation(controls.session, desc):
        hint: str | None = _LOCK_HINT
    else:
        hint = clipboard.paste_hint()
    ready = hint is None
    items = (
        ContextMenuItem(
            id="preset.paste_over",
            label="Over this entry",
            run=lambda: clipboard.paste_over(slot, index),
            enabled=ready,
            shortcut=PASTE.shortcut,
            hint=hint,
        ),
        ContextMenuItem(
            id="preset.paste_before",
            label="Before this entry",
            run=lambda: clipboard.paste_before(slot, index),
            enabled=ready,
            hint=hint,
        ),
        ContextMenuItem(
            id="preset.paste_after",
            label="After this entry",
            run=lambda: clipboard.paste_after(slot, index),
            enabled=ready,
            shortcut=PASTE_AFTER.shortcut,
            hint=hint,
        ),
    )
    return ContextSubmenu(
        id="preset.paste", label="Paste", items=items, enabled=ready, hint=hint
    )


def _fill_items(
    controls: TuningControls, desc: RowDescriptor, slot: str, index: int
) -> tuple[ContextMenuEntry, ...]:
    """Replace with (the browser) and a Current preset submenu."""
    hint = _fill_hint(controls, desc)
    ready = hint is None
    preset_list = controls.preset_list
    current = (
        ContextMenuItem(
            id="preset.replace_current",
            label="Replace this entry",
            run=lambda: preset_list.replace_with_current(slot, index),
            enabled=ready,
            hint=hint,
        ),
        ContextMenuItem(
            id="preset.insert_current",
            label="Insert after this entry",
            run=lambda: preset_list.insert_current_after(slot, index),
            enabled=ready,
            hint=hint,
        ),
        _add_item(controls, desc, slot, label="Add to end of list"),
    )
    return (
        ContextMenuItem(
            id="preset.replace_browse",
            label="Replace with…",
            run=lambda: controls.preset_browser.open(slot, replace_index=index),
            enabled=ready,
            hint=hint,
        ),
        ContextSubmenu(
            id="preset.current",
            label="Current preset",
            items=current,
            enabled=ready,
            hint=hint,
        ),
    )


def _whole_list_items(
    controls: TuningControls, desc: RowDescriptor, slot: str
) -> tuple[ContextMenuEntry, ...]:
    """Populate list, Randomize presets, and Clear list: the items that
    rework the whole list."""
    hint = _fill_hint(controls, desc)
    refusal = controls.preset_randomize.refusal(slot)
    return (
        ContextMenuItem(
            id="preset.populate",
            label="Populate list…",
            run=lambda: controls.preset_list.prompt_populate(slot),
            enabled=hint is None,
            hint=hint,
        ),
        ContextMenuItem(
            id="preset.randomize",
            label="Randomize presets…",
            run=lambda: controls.preset_randomize.prompt(slot),
            enabled=refusal is None,
            hint=None if refusal is None else _LOCK_HINT,
        ),
        _clear_item(controls, desc, slot),
    )


def _preset_row_clipboard_items(
    controls: TuningControls, desc: RowDescriptor, slot: str
) -> tuple[ContextMenuEntry, ...]:
    """Copy the playing preset, or paste one to preview it on the layer."""
    clipboard = controls.preset_clipboard
    if section_lock_blocks_mutation(controls.session, desc):
        hint: str | None = _LOCK_HINT
    else:
        hint = clipboard.paste_hint()
    return (
        ContextMenuItem(
            id="preset.copy",
            label="Copy",
            run=lambda: clipboard.copy_current(slot),
            shortcut=COPY.shortcut,
        ),
        ContextMenuItem(
            id="preset.paste_preview",
            label="Paste",
            run=lambda: clipboard.paste_preview(slot),
            enabled=hint is None,
            shortcut=PASTE.shortcut,
            hint=hint,
        ),
    )


def _add_item(
    controls: TuningControls, desc: RowDescriptor, slot: str, *, label: str
) -> ContextMenuItem:
    hint = _fill_hint(controls, desc)
    if hint is None and controls.session.layers[slot].preset_switching != "on":
        hint = "Turn on preset switching first"
    if hint is None:
        hint = None
    return ContextMenuItem(
        id="preset.add_current",
        label=label,
        run=lambda: controls.preset_list.add_current(slot),
        enabled=hint is None,
        shortcut="P",
        hint=hint,
    )


def _fill_hint(controls: TuningControls, desc: RowDescriptor) -> str | None:
    if section_lock_blocks_mutation(controls.session, desc):
        return _LOCK_HINT
    if controls.preset_list.project_dir is None:
        return _NO_PROJECT_HINT
    return None


def _curate_items(
    controls: TuningControls, desc: RowDescriptor, slot: str
) -> tuple[ContextMenuEntry, ...]:
    """Favourite, Tags, Blacklist, and Role for the row's preset file."""
    src = controls.preset_list.resolve_file_path(slot, desc.kind, desc)
    return _curate_path_items(controls, desc, slot, src)


def _curate_path_items(
    controls: TuningControls, desc: RowDescriptor, slot: str, src: Path | None
) -> tuple[ContextMenuEntry, ...]:
    """Favourite, Tags, Blacklist, and Role for *src*; each one undoes itself."""
    curation = controls.preset_curation
    if section_lock_blocks_mutation(controls.session, desc):
        hint: str | None = _LOCK_HINT
    elif src is None or not src.is_file():
        hint = "Preset file not found"
    else:
        hint = None
    ready = hint is None and src is not None
    favourited = ready and curation.is_favourite(src)
    blacklisted = ready and curation.is_blacklisted(src)
    role = curation.role_of(src) if ready else None

    def act(run_with_src: Callable[[Path], None]) -> None:
        if src is not None:
            run_with_src(src)

    role_options: tuple[CueRole | None, ...] = (*CUE_ROLES, None)
    return (
        ContextMenuItem(
            id="preset.favourite",
            label="Unfavourite" if favourited else "Favourite",
            run=lambda: act(curation.toggle_favourite),
            enabled=ready,
            shortcut="F",
            hint=hint,
        ),
        ContextMenuItem(
            id="preset.tags",
            label=TAGS_LABEL,
            run=lambda: act(lambda path: curation.prompt_tag(slot, path)),
            enabled=ready,
            shortcut="T",
            hint=hint,
        ),
        ContextMenuItem(
            id="preset.blacklist",
            label="Unblacklist" if blacklisted else "Blacklist…",
            run=lambda: act(lambda path: curation.toggle_blacklist(slot, path)),
            enabled=ready,
            shortcut="B",
            hint=hint,
        ),
        ContextSubmenu(
            id="preset.role",
            label="Role",
            items=tuple(
                ContextMenuItem(
                    id=f"preset.role.{option if option is not None else 'none'}",
                    label="None" if option is None else option.capitalize(),
                    run=lambda option=option: act(
                        lambda path: curation.set_role(path, option)
                    ),
                    checked=option == role,
                )
                for option in role_options
            ),
            enabled=ready,
            shortcut="C",
            hint=hint,
        ),
    )
