"""Inspector row model: the settings rows of one navigator page.

Rows are a pure function of view state and node id. This module does not draw.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from cleave.viz.editor_mode_controls import is_preset_curation_mode
from cleave.viz.navigator import (
    LAYER_PAGE_EFFECTS,
    LAYER_PAGE_MILKDROP_PRESET,
    LAYER_PAGE_PLACEMENT,
    LAYER_PAGE_PRESET_LIST,
    MIXER_ID,
    SPLIT_SCREEN_ANIMATION_ID,
    SPLIT_SCREEN_PAGE_ID,
    TEXT_PAGE_ANIMATION,
    TEXT_PAGE_PLACEMENT,
    TEXT_PAGE_STYLE,
    WASHOUT_GUARDS_ID,
    is_text_clip_page,
    layer_page_of,
    layer_slot_of,
    text_key_of,
    text_page_of,
    timeline_row_slot_of,
)
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_sections import (
    BEAT_BAR_GRID_SECTION,
    CURATION_LAYER_SECTION,
    LAYERS_SECTION,
    MIXER_SECTION,
    POST_FX_BLOOM_SECTION,
    POST_FX_COLOUR_SECTION,
    POST_FX_FADE_SECTION,
    POST_FX_MIRROR_SECTION,
    POST_FX_PAGE_SECTION,
    PRESETS_LIBRARY_SECTION,
    PRESETS_SCREENING_SECTION,
    PROJECT_SETTINGS_SECTION,
    SETTINGS_DEV_TOOLS_SECTION,
    SETTINGS_GENERAL_SECTION,
    SETTINGS_LATENCY_SECTION,
    SETTINGS_UI_SECTION,
    SONG_MARKERS_SECTION,
    SPLIT_SCREEN_ANIMATION_SECTION,
    SPLIT_SCREEN_SECTION,
    TIMELINE_CUTS_SECTION,
    TIMELINE_PAGE_SECTION,
    TIMELINE_ROW_SECTION,
    TRACK_EFFECTS_SECTION,
    TRACK_MILKDROP_PRESET_SECTION,
    TRACK_PLACEMENT_SECTION,
    TRACK_PRESET_LIST_SECTION,
    TRACK_SECTION,
    WASHOUT_GUARDS_SECTION,
    SectionDef,
    SectionNode,
    text_animation_section,
    text_clip_section,
    text_layer_section,
    text_placement_section,
    text_style_section,
)
from cleave.viz.row_spec import row_spec

if TYPE_CHECKING:
    from cleave.viz.tuning_view_state import TuningViewState


@dataclass(frozen=True)
class InspectorRow:
    descriptor: RowDescriptor | None
    is_heading: bool
    depth: int
    navigable: bool
    command_ids: tuple[str, ...] = ()
    # On/off buttons in the page's title, above its tabs, each focused by its
    # own descriptor. ``descriptor`` is the first, or the focused one, and
    # ``status`` a note after them.
    buttons: tuple[RowDescriptor, ...] = ()
    # Every button is on, whatever is selected: the page is about them all.
    all_on: bool = False
    status: str | None = None
    # The last button sits flush right.
    last_right: bool = False
    divider: bool = False
    # A divider drawn as two close rules, setting off what follows.
    double_rule: bool = False
    # A divider that is also the Post-FX line, between two Mixer cards.
    post_fx_line: bool = False
    # A divider inside the Mixer's split screen, indented like the cards it parts.
    in_split: bool = False
    # Drawn in the page's button group, under the divider.
    with_commands: bool = False
    # Buttons that stay where the page lists them.
    in_place: bool = False


# A thin rule between rows. It is not a row: no cursor, no click, and less
# than a row of height.
DIVIDER_ROW = InspectorRow(
    descriptor=None,
    is_heading=False,
    depth=0,
    navigable=False,
    divider=True,
)

# The Post-FX line on the Mixer, where the cards either side are not on one side.
POST_FX_LINE_ROW = replace(DIVIDER_ROW, post_fx_line=True)

# Between the split screen's card on the Mixer and the cards under it.
SPLIT_DIVIDER_ROW = replace(DIVIDER_ROW, in_split=True)

# Two close rules, before a row that sums up the ones above it.
DOUBLE_DIVIDER_ROW = InspectorRow(
    descriptor=None,
    is_heading=False,
    depth=0,
    navigable=False,
    divider=True,
    double_rule=True,
)


_PAGE_SECTIONS: dict[str, SectionDef] = {
    "settings.general": SETTINGS_GENERAL_SECTION,
    "settings.ui": SETTINGS_UI_SECTION,
    "settings.latency": SETTINGS_LATENCY_SECTION,
    "presets.library": PRESETS_LIBRARY_SECTION,
    "presets.screening": PRESETS_SCREENING_SECTION,
    "settings.dev_tools": SETTINGS_DEV_TOOLS_SECTION,
    "project.settings": PROJECT_SETTINGS_SECTION,
    "post_fx": POST_FX_PAGE_SECTION,
    "post_fx.fade": POST_FX_FADE_SECTION,
    "post_fx.bloom": POST_FX_BLOOM_SECTION,
    "post_fx.mirror": POST_FX_MIRROR_SECTION,
    "post_fx.colour": POST_FX_COLOUR_SECTION,
    MIXER_ID: MIXER_SECTION,
    WASHOUT_GUARDS_ID: WASHOUT_GUARDS_SECTION,
    SPLIT_SCREEN_PAGE_ID: SPLIT_SCREEN_SECTION,
    SPLIT_SCREEN_ANIMATION_ID: SPLIT_SCREEN_ANIMATION_SECTION,
    "timeline": TIMELINE_PAGE_SECTION,
    "timeline.grid": BEAT_BAR_GRID_SECTION,
    "timeline.visualizer_cuts": TIMELINE_CUTS_SECTION,
    "timeline.song_markers": SONG_MARKERS_SECTION,
    "layers": LAYERS_SECTION,
}

_LAYER_PAGE_SECTIONS: dict[str, SectionDef] = {
    LAYER_PAGE_MILKDROP_PRESET: TRACK_MILKDROP_PRESET_SECTION,
    LAYER_PAGE_PRESET_LIST: TRACK_PRESET_LIST_SECTION,
    LAYER_PAGE_EFFECTS: TRACK_EFFECTS_SECTION,
    LAYER_PAGE_PLACEMENT: TRACK_PLACEMENT_SECTION,
}

# Built for each text layer, from its row key and whether it has clips.
_TEXT_PAGE_SECTIONS: dict[str, Callable[..., SectionDef]] = {
    TEXT_PAGE_STYLE: text_style_section,
    TEXT_PAGE_PLACEMENT: text_placement_section,
    TEXT_PAGE_ANIMATION: text_animation_section,
}


def page_section(state: TuningViewState, node_id: str) -> SectionDef | None:
    """Section behind a navigator page, or None for a page with no rows."""
    if timeline_row_slot_of(node_id) is not None:
        return TIMELINE_ROW_SECTION
    item = text_key_of(node_id)
    if item is not None:
        track = state.text.text_layers.get(item)
        if track is None:
            return None
        has_clips = track.clip is not None
        on_clip = is_text_clip_page(node_id)
        text_page = text_page_of(node_id)
        if text_page is not None:
            build = _TEXT_PAGE_SECTIONS.get(text_page)
            if build is None:
                return None
            return build(item, has_clips=has_clips)
        if on_clip:
            return text_clip_section(item) if has_clips else None
        return text_layer_section(item)
    if layer_slot_of(node_id) is None:
        return _PAGE_SECTIONS.get(node_id)
    page = layer_page_of(node_id)
    if page is not None:
        return _LAYER_PAGE_SECTIONS.get(page)
    if is_preset_curation_mode(state.settings.editor_mode):
        return CURATION_LAYER_SECTION
    return TRACK_SECTION


def page_command_ids(state: TuningViewState, node_id: str) -> tuple[str, ...]:
    """Every button the page shows, in page order."""
    ids: list[str] = []
    for row in build_inspector_rows(state, node_id):
        ids.extend(command_id for command_id in row.command_ids if command_id not in ids)
    return tuple(ids)


def build_inspector_rows(
    state: TuningViewState,
    node_id: str,
) -> tuple[InspectorRow, ...]:
    """Inspector rows for a navigator node.

    Settings, Project, and an unknown id are empty. A layer or timeline row
    not yet in *state* (added this frame, after the view state was built) is
    empty until the next frame. Button rows, and leaf rows marked
    ``with_commands``, go to the bottom of the page in their page order, under
    a divider when other rows sit above them. A section with
    ``commands_in_place`` keeps its buttons where it lists them. A text page
    starts with its clip buttons, the row that has ``buttons``, which draws in
    the title.
    """
    section = page_section(state, node_id)
    if section is None:
        return ()
    slot = layer_slot_of(node_id) or timeline_row_slot_of(node_id)
    if slot is not None and slot not in state.tracks:
        return ()
    rows: list[InspectorRow] = []
    _append_section_children(rows, section, state, 0, slot)
    clips = _clip_buttons(section, state, node_id)
    return (*clips, *_commands_last(rows))


def _clip_buttons(
    section: SectionDef, state: TuningViewState, node_id: str
) -> tuple[InspectorRow, ...]:
    """The row of a text page that picks which clips it changes: All, then one
    button for each. Empty on a layer with no clips, and with one clip there is
    no All."""
    item = section.text_layer
    if not section.clip_buttons or item is None:
        return ()
    block = state.text.text_layer(item)
    picks = tuple(
        RowDescriptor(RowKind.TEXT_CLIP_PICK, text_layer=item, clip_index=index)
        for index in range(len(block.layer.clips))
    )
    if not picks:
        return ()
    if len(picks) > 1:
        picks = (RowDescriptor(RowKind.TEXT_CLIP_PICK_ALL, text_layer=item), *picks)
    whole_layer = not is_text_clip_page(node_id) and text_page_of(node_id) is None
    elsewhere = 0 if whole_layer else block.elsewhere
    return (
        InspectorRow(
            descriptor=picks[0],
            is_heading=False,
            depth=0,
            navigable=True,
            buttons=picks,
            all_on=whole_layer,
            status=f"+{elsewhere} on other layers" if elsewhere else None,
        ),
    )


def _commands_last(rows: list[InspectorRow]) -> tuple[InspectorRow, ...]:
    fields = [row for row in rows if not _in_command_group(row)]
    commands = [replace(row, depth=0) for row in rows if _in_command_group(row)]
    if fields and commands:
        return (*fields, DIVIDER_ROW, *commands)
    return (*fields, *commands)


def _in_command_group(row: InspectorRow) -> bool:
    return not row.in_place and (bool(row.command_ids) or row.with_commands)


def _inspector_row(
    kind: RowKind,
    *,
    slot: str | None,
    text_layer: str | None,
    depth: int,
    with_commands: bool = False,
) -> InspectorRow:
    return InspectorRow(
        descriptor=RowDescriptor(kind, slot=slot, text_layer=text_layer),
        is_heading=False,
        depth=depth,
        navigable=row_spec(kind).navigable,
        with_commands=with_commands,
    )


def _command_row(
    command_ids: tuple[str, ...],
    depth: int,
    status: str | None = None,
    *,
    last_right: bool = False,
) -> InspectorRow:
    return InspectorRow(
        descriptor=None,
        is_heading=False,
        depth=depth,
        navigable=True,
        command_ids=command_ids,
        status=status,
        last_right=last_right,
    )


def _append_section_children(
    rows: list[InspectorRow],
    section: SectionDef,
    state: TuningViewState,
    depth: int,
    slot: str | None,
) -> None:
    section_slot = slot if section.context == "per_slot" else None
    section_text_layer = section.text_layer
    probe = RowDescriptor(RowKind.TRACK_HEADER, slot=section_slot, text_layer=section_text_layer)
    start = len(rows)
    if section.dynamic_children_first:
        _append_dynamic_rows(rows, section, state, depth, slot)
    _append_nodes(
        rows,
        section.children,
        state,
        depth,
        slot,
        section_slot,
        section_text_layer,
        probe,
    )
    if not section.dynamic_children_first:
        _append_dynamic_rows(rows, section, state, depth, slot)
    if section.commands_in_place:
        rows[start:] = [
            replace(row, in_place=True) if _in_command_group(row) else row
            for row in rows[start:]
        ]


def _append_dynamic_rows(
    rows: list[InspectorRow],
    section: SectionDef,
    state: TuningViewState,
    depth: int,
    slot: str | None,
) -> None:
    if section.append_dynamic_children is None:
        return
    dynamic: list[RowDescriptor] = []
    section.append_dynamic_children(dynamic, state, slot)
    above = [_above_post_fx(state, desc) for desc in dynamic]
    group = state.split_group or ()
    for index, desc in enumerate(dynamic):
        if index and section.divide_dynamic_children:
            if row_spec(desc.kind).double_divider_before:
                rows.append(DOUBLE_DIVIDER_ROW)
            elif desc.slot in group and (
                dynamic[index - 1].kind is RowKind.MIXER_SPLIT
                or dynamic[index - 1].slot in group
            ):
                rows.append(SPLIT_DIVIDER_ROW)
            elif above[index - 1] and not above[index]:
                rows.append(POST_FX_LINE_ROW)
            else:
                rows.append(DIVIDER_ROW)
        rows.append(_dynamic_row(desc, depth))


def _above_post_fx(state: TuningViewState, desc: RowDescriptor) -> bool:
    slot = desc.slot
    if desc.kind is RowKind.MIXER_SPLIT and state.split_group:
        slot = state.split_group[0]
    return slot in state.above_post_fx


def _dynamic_row(desc: RowDescriptor, depth: int) -> InspectorRow:
    return InspectorRow(
        descriptor=desc,
        is_heading=False,
        depth=depth,
        navigable=row_spec(desc.kind).navigable,
    )


def _append_subsection(
    rows: list[InspectorRow],
    section: SectionDef,
    state: TuningViewState,
    depth: int,
    slot: str | None,
) -> None:
    """A heading and its rows, under a divider when rows sit above it.

    A subsection nested in another is set off by its indent alone.
    """
    assert section.header_kind is not None
    if depth == 0 and rows and rows[-1] is not DIVIDER_ROW:
        rows.append(DIVIDER_ROW)
    rows.append(
        InspectorRow(
            descriptor=RowDescriptor(
                section.header_kind,
                slot=slot if section.context == "per_slot" else None,
                text_layer=section.text_layer,
            ),
            is_heading=True,
            depth=depth,
            navigable=False,
        )
    )
    _append_section_children(rows, section, state, depth + 1, slot)


def _append_nodes(
    rows: list[InspectorRow],
    nodes: tuple[SectionNode, ...],
    state: TuningViewState,
    depth: int,
    slot: str | None,
    leaf_slot: str | None,
    leaf_text_layer: str | None,
    probe: RowDescriptor,
) -> None:
    for child in nodes:
        if child.leaf_kind is not None:
            rows.append(
                _inspector_row(
                    child.leaf_kind,
                    slot=leaf_slot,
                    text_layer=leaf_text_layer,
                    depth=depth,
                    with_commands=child.with_commands,
                )
            )
        elif child.commands is not None:
            rows.append(
                _command_row(
                    child.commands, depth, child.status, last_right=child.last_right
                )
            )
        elif child.rows is not None:
            listed: list[RowDescriptor] = []
            child.rows(listed, state, slot)
            rows.extend(_dynamic_row(desc, depth) for desc in listed)
        elif child.divider:
            # Inside a group the rule starts at the group's indent.
            rows.append(replace(DIVIDER_ROW, depth=depth) if depth else DIVIDER_ROW)
        elif child.subsection is not None:
            _append_subsection(rows, child.subsection, state, depth, slot)
        elif child.conditional is not None:
            gated = child.conditional
            if gated.predicate(state, probe):
                _append_nodes(
                    rows,
                    gated.children,
                    state,
                    depth + gated.child_indent_offset,
                    slot,
                    leaf_slot,
                    leaf_text_layer,
                    probe,
                )
