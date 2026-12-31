"""Per-descriptor letter, Delete, and Backspace keys."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pygame

from cleave.layer_order import SPLIT_SCREEN
from cleave.viz.editor_mode_controls import is_preset_curation_mode
from cleave.viz.key_repeat import (
    add_current_preset_key_pressed,
    delete_key_pressed,
    mod_ctrl,
)
from cleave.viz.navigator import (
    LAYER_PAGE_EFFECTS,
    LAYER_PAGE_MILKDROP_PRESET,
    LAYER_PAGE_PLACEMENT,
    LAYER_PAGE_PRESET_LIST,
    MIXER_ID,
    SPLIT_SCREEN_ID,
    SPLIT_SCREEN_ANIMATION_ID,
    SPLIT_SCREEN_PAGE_ID,
    SWITCHED_CHILD_IDS,
    TEXT_PAGE_ANIMATION,
    TEXT_PAGE_PLACEMENT,
    TEXT_PAGE_STYLE,
    TOGGLE_ENABLED,
    TOGGLE_HOLD,
    TOGGLE_LOCK,
    TOGGLE_NOTICE,
    TOGGLE_PLACED,
    TOGGLE_SOLO,
    TOGGLE_WARN,
    layer_page_node_id,
    layer_page_of,
    layer_slot_of,
    root_id,
    row_node_id,
    is_text_clip_page,
    text_key_of,
    text_page_of,
    WASHOUT_GUARDS_ID,
)
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.shell_focus import ShellRegion
from cleave.viz.row_spec import (
    PRESET_FILE_ROW_KINDS,
    apply_field_toggle_enabled,
    apply_field_toggle_hold_text,
    apply_field_toggle_solo,
    row_spec,
    row_triggers_layer_delete,
    section_lock_blocks_mutation,
)

if TYPE_CHECKING:
    from cleave.viz.controls import TuningControls


_NODE_HEADER_KINDS: dict[str, RowKind] = {
    "settings.general": RowKind.SETTINGS_GENERAL_HEADER,
    "settings.ui": RowKind.SETTINGS_UI_HEADER,
    "settings.latency": RowKind.SETTINGS_LATENCY_HEADER,
    "presets.library": RowKind.PRESETS_LIBRARY_HEADER,
    "presets.screening": RowKind.PRESETS_SCREENING_HEADER,
    "settings.dev_tools": RowKind.SETTINGS_DEV_TOOLS_HEADER,
    "project.settings": RowKind.PROJECT_SETTINGS_HEADER,
    "post_fx": RowKind.POST_FX_HEADER,
    "post_fx.fade": RowKind.POST_FX_FADE_HEADER,
    "post_fx.bloom": RowKind.POST_FX_BLOOM_HEADER,
    "post_fx.mirror": RowKind.POST_FX_MIRROR_HEADER,
    "post_fx.colour": RowKind.POST_FX_COLOUR_HEADER,
    MIXER_ID: RowKind.MIXER_HEADER,
    WASHOUT_GUARDS_ID: RowKind.WASHOUT_GUARDS_HEADER,
    SPLIT_SCREEN_PAGE_ID: RowKind.SPLIT_SCREEN_PAGE_HEADER,
    SPLIT_SCREEN_ANIMATION_ID: RowKind.SPLIT_SCREEN_ANIMATION_HEADER,
    SPLIT_SCREEN_ID: RowKind.SPLIT_SCREEN_HEADER,
    "timeline": RowKind.TIMELINE_HEADER,
    "timeline.grid": RowKind.TIMELINE_BEAT_BAR_GRID_HEADER,
    "timeline.visualizer_cuts": RowKind.TIMELINE_CUTS_HEADER,
    "timeline.song_markers": RowKind.SONG_MARKERS_HEADER,
}

_POST_FX_CHILD_HEADER_KINDS = frozenset(
    {
        RowKind.POST_FX_FADE_HEADER,
        RowKind.POST_FX_BLOOM_HEADER,
        RowKind.POST_FX_MIRROR_HEADER,
        RowKind.POST_FX_COLOUR_HEADER,
    }
)

_MIXER_HEADER_KINDS = frozenset(
    {
        RowKind.MIXER_HEADER,
        RowKind.WASHOUT_GUARDS_HEADER,
        RowKind.STACK_HIGHLIGHT_ROLLOFF_HEADER,
        RowKind.STACK_CHROMA_BOOST_HEADER,
        RowKind.STACK_LIMITER_HEADER,
    }
)

_LAYER_PAGE_HEADER_KINDS: dict[str, RowKind] = {
    LAYER_PAGE_MILKDROP_PRESET: RowKind.TRACK_MILKDROP_PRESET_HEADER,
    LAYER_PAGE_PRESET_LIST: RowKind.TRACK_PRESET_LIST,
    LAYER_PAGE_EFFECTS: RowKind.TRACK_EFFECTS_HEADER,
    LAYER_PAGE_PLACEMENT: RowKind.TRACK_PLACEMENT_HEADER,
}

_TEXT_PAGE_HEADER_KINDS: dict[str, RowKind] = {
    TEXT_PAGE_STYLE: RowKind.TEXT_LAYER_STYLE_HEADER,
    TEXT_PAGE_PLACEMENT: RowKind.TEXT_LAYER_PLACEMENT_HEADER,
    TEXT_PAGE_ANIMATION: RowKind.TEXT_LAYER_ANIMATION_HEADER,
}


def node_header_descriptor(node_id: str) -> RowDescriptor | None:
    """Header row for a navigator page, or None when that node has no header."""
    slot = layer_slot_of(node_id)
    if slot is not None:
        page = layer_page_of(node_id)
        kind = RowKind.TRACK_HEADER if page is None else _LAYER_PAGE_HEADER_KINDS[page]
        return RowDescriptor(kind, slot=slot)
    item = text_key_of(node_id)
    if item is not None:
        page = text_page_of(node_id)
        if page is not None:
            kind = _TEXT_PAGE_HEADER_KINDS[page]
        elif is_text_clip_page(node_id):
            kind = RowKind.TEXT_CLIP_PAGE_HEADER
        else:
            kind = RowKind.TEXT_LAYER_HEADER
        return RowDescriptor(kind, text_layer=item)
    kind = _NODE_HEADER_KINDS.get(node_id)
    return None if kind is None else RowDescriptor(kind)


def node_control_descriptor(node_id: str) -> RowDescriptor | None:
    """Header that owns the navigator icons and E/S/L keys for a page.

    A layer of any type owns the controls of every page under it. A root and
    a child page with its own switch (a Post-FX effect) own theirs, and so does
    the split screen's row, which has the Split Screen page's. Any other
    page uses the controls of its root.
    """
    slot = layer_slot_of(node_id)
    if slot is not None:
        return RowDescriptor(RowKind.TRACK_HEADER, slot=slot)
    item = text_key_of(node_id)
    if item is not None:
        return RowDescriptor(RowKind.TEXT_LAYER_HEADER, text_layer=item)
    if node_id in SWITCHED_CHILD_IDS or node_id == SPLIT_SCREEN_ID:
        return node_header_descriptor(node_id)
    return node_header_descriptor(root_id(node_id))


def toggle_header_locked(controls: TuningControls, desc: RowDescriptor) -> bool:
    """Toggle the section lock for a header row. False when *desc* has none."""
    kind = desc.kind
    if kind == RowKind.TRACK_HEADER:
        slot = desc.slot
        if slot is not None:
            controls.toggle_layer_locked(slot)
        return True
    if kind == RowKind.TEXT_LAYER_HEADER:
        controls.toggle_text_layer_locked(desc.text_layer or "")
        return True
    if kind == RowKind.POST_FX_HEADER or kind in _POST_FX_CHILD_HEADER_KINDS:
        controls.toggle_post_fx_locked()
        return True
    if kind in _MIXER_HEADER_KINDS:
        controls.toggle_mixer_locked()
        return True
    if kind in (RowKind.SPLIT_SCREEN_PAGE_HEADER, RowKind.SPLIT_SCREEN_HEADER):
        controls.toggle_split_screen_locked()
        return True
    if kind == RowKind.TIMELINE_HEADER:
        controls.toggle_timeline_locked()
        return True
    return False


def activate_header_toggle(
    controls: TuningControls, toggle_id: str, desc: RowDescriptor
) -> None:
    """Run the header mutation for a navigator icon click."""
    if toggle_id in (TOGGLE_WARN, TOGGLE_NOTICE):
        if desc.kind == RowKind.TRACK_HEADER and desc.slot is not None:
            controls.show_issue(desc.slot)
        return
    if toggle_id == TOGGLE_HOLD:
        if desc.kind == RowKind.TRACK_HEADER and desc.slot is not None:
            controls.preset_list.resume(desc.slot)
        return
    if toggle_id == TOGGLE_PLACED:
        if desc.kind == RowKind.TRACK_HEADER and desc.slot is not None:
            controls.navigator.follow_link(
                layer_page_node_id(desc.slot, LAYER_PAGE_PLACEMENT)
            )
        return
    if toggle_id == TOGGLE_ENABLED:
        apply_field_toggle_enabled(controls, desc)
        return
    if toggle_id == TOGGLE_SOLO:
        apply_field_toggle_solo(controls, desc)
        return
    if toggle_id == TOGGLE_LOCK:
        toggle_header_locked(controls, desc)


def handle_row_hotkey(
    controls: TuningControls,
    desc: RowDescriptor,
    event: pygame.event.Event,
    *,
    page_desc: RowDescriptor | None = None,
) -> bool:
    """Return True when *desc* or *page_desc* consumes *event*."""
    if _hotkey_for_descriptor(controls, desc, event):
        return True
    if page_desc is not None and page_desc != desc:
        return _hotkey_for_descriptor(controls, page_desc, event)
    return False


def _hotkey_for_descriptor(
    controls: TuningControls,
    desc: RowDescriptor,
    event: pygame.event.Event,
) -> bool:
    kind = desc.kind
    if kind is RowKind.LAYERS_ITEM:
        # A layer in the Layers page's list takes the keys of its navigator row.
        key = desc.text_layer or desc.slot or ""
        if delete_key_pressed(event):
            controls.layer_rows.prompt_delete(key)
            return True
        header = node_header_descriptor(row_node_id(key))
        return header is not None and _hotkey_for_descriptor(controls, header, event)

    if (
        event.key == pygame.K_f
        and not mod_ctrl(event.mod)
        and kind in (RowKind.LAYERS_SPLIT_SCREEN, RowKind.MIXER_SPLIT)
    ):
        if controls.session.split_group:
            in_mixer = kind is RowKind.MIXER_SPLIT
            controls.shell_focus.toggle_split_fold("mixer" if in_mixer else "layers")
        return True

    if kind is RowKind.LAYERS_SPLIT_SCREEN:
        header = RowDescriptor(RowKind.SPLIT_SCREEN_HEADER)
        return _hotkey_for_descriptor(controls, header, event)

    if event.key == pygame.K_BACKSPACE:
        if kind == RowKind.TRACK_PRESET_DIR:
            slot = desc.slot
            if slot is not None:
                if section_lock_blocks_mutation(controls.session, desc):
                    return True
                controls.layer_mutations.parent_directory(slot)
            return True
        return False

    if delete_key_pressed(event):
        if kind == RowKind.SONG_MARKER_ITEM:
            if desc.marker_index is not None:
                if section_lock_blocks_mutation(controls.session, desc):
                    return True
                controls.song_markers.prompt_delete(desc.marker_index)
            return True
        if kind == RowKind.TRACK_PRESET_LIST_ITEM:
            slot = desc.slot
            if slot is not None and desc.preset_index is not None:
                if section_lock_blocks_mutation(controls.session, desc):
                    return True
                controls.preset_list.prompt_remove(slot, desc.preset_index)
            return True
        if kind == RowKind.TEXT_LAYER_HEADER:
            # Only in the navigator: from a settings row it would not be clear
            # what goes.
            if controls.shell_focus.region is not ShellRegion.NAVIGATOR:
                return False
            controls.layer_rows.prompt_delete(desc.text_layer or "")
            return True
        if row_triggers_layer_delete(kind):
            if is_preset_curation_mode(controls.session.settings.editor_mode):
                return True
            slot = desc.slot
            if slot is not None:
                controls.layer_rows.prompt_delete(slot)
            return True
        return False

    if kind == RowKind.MIXER_CHANNEL and desc.slot is not None:
        if event.key == pygame.K_m and not mod_ctrl(event.mod):
            controls.mixer.toggle_mute(desc.slot)
            return True
        if event.key == pygame.K_b and not mod_ctrl(event.mod):
            delta = -1 if event.mod & pygame.KMOD_SHIFT else 1
            controls.mixer.step_blend(desc.slot, delta)
            return True
        if event.key == pygame.K_a and not mod_ctrl(event.mod):
            controls.mixer.toggle_audio_line()
            return True

    if kind == RowKind.MIXER_SPLIT and not mod_ctrl(event.mod):
        if event.key == pygame.K_b:
            delta = -1 if event.mod & pygame.KMOD_SHIFT else 1
            controls.layout.step_split_blend(delta=delta)
            return True
        if event.key == pygame.K_a:
            controls.mixer.toggle_audio_line()
            return True

    if event.key == pygame.K_m:
        if kind in (RowKind.TEXT_LAYER_HEADER, RowKind.TRACK_HEADER):
            controls.layer_rows.enter_move_mode(desc.text_layer or desc.slot or "")
            return True
        if kind == RowKind.SPLIT_SCREEN_HEADER:
            controls.layer_rows.enter_move_mode(SPLIT_SCREEN)
            return True
        if kind == RowKind.TRACK_PRESET_LIST_ITEM:
            slot = desc.slot
            index = desc.preset_index
            if slot is not None and index is not None:
                if section_lock_blocks_mutation(controls.session, desc):
                    return True
                controls.preset_list.enter_move_mode(slot, index)
            return True
        return False

    if event.key == pygame.K_i and not mod_ctrl(event.mod):
        if kind != RowKind.SONG_MARKER_ITEM or desc.marker_index is None:
            return False
        if not section_lock_blocks_mutation(controls.session, desc):
            controls.inspector.open_second_choice(desc)
        return True

    if event.key == pygame.K_l:
        return toggle_header_locked(controls, desc)

    if event.key == pygame.K_e:
        return apply_field_toggle_enabled(controls, desc)

    if event.key == pygame.K_s and not mod_ctrl(event.mod):
        return apply_field_toggle_solo(controls, desc)

    if event.key == pygame.K_v and not mod_ctrl(event.mod):
        return apply_field_toggle_hold_text(controls, desc)

    if add_current_preset_key_pressed(event.key, event.mod):
        slot = desc.slot
        if (
            slot is not None
            and controls.session.layers[slot].preset_switching == "on"
            and row_spec(kind).parent_group == "track"
        ):
            if section_lock_blocks_mutation(controls.session, desc):
                return True
            controls.preset_list.add_current(slot)
            return True
        return False

    if event.key in (pygame.K_f, pygame.K_b, pygame.K_t):
        slot = desc.slot
        if slot is not None and kind in PRESET_FILE_ROW_KINDS:
            if section_lock_blocks_mutation(controls.session, desc):
                return True
            src = controls.preset_list.resolve_file_path(slot, kind, desc)
            if src is None or not src.is_file():
                return True
            if event.key == pygame.K_f:
                controls.preset_curation.toggle_favourite(src)
            elif event.key == pygame.K_b:
                controls.preset_curation.toggle_blacklist(slot, src)
            else:
                controls.preset_curation.prompt_tag(slot, src)
            return True
        return False

    return False
