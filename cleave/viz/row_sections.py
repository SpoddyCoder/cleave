"""Section composition for inspector pages."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from typing import TYPE_CHECKING, Literal

from cleave.config_schema.project_render import render_format_is_hdr
from cleave.effects.registry import effect_roster
from cleave.layer_order import (
    POST_FX_LINE,
    SPLIT_SCREEN,
    arrangement,
    text_layer_id_of,
)
from cleave.viz.editor_mode_controls import is_preset_curation_mode
from cleave.viz.row_kinds import RowDescriptor, RowKind

if TYPE_CHECKING:
    from cleave.viz.tuning_view_state import TuningViewState


AppendDynamicChildrenFn = Callable[[list[RowDescriptor], "TuningViewState", str | None], None]
PredicateFn = Callable[["TuningViewState", RowDescriptor], bool]


@dataclass(frozen=True)
class ConditionalRowsDef:
    """Value-gated rows.

    By default children share the parent's depth (siblings of the gating
    control). Set ``child_indent_offset`` to nest them visually under that
    control (e.g. seed under shuffle).
    """

    name: str
    predicate: PredicateFn
    children: tuple["SectionNode", ...]
    child_indent_offset: int = 0


@dataclass(frozen=True)
class SectionNode:
    """Tree node: leaf row, headed subsection, conditional group, buttons, list, or divider.

    ``rows`` appends a list of rows found at run time, where the node is.
    ``commands`` is one row of buttons, as ids in the command registry.
    ``status`` is a line of text at the start of that row.
    ``last_right`` sets the row's last button flush right, apart from the rest:
    every reset that shares a row with other buttons does this.
    ``divider`` is a thin rule between rows.
    ``with_commands`` moves a leaf row down to the page's buttons, under the
    divider, for a setting that belongs with the command beside it.
    """

    leaf_kind: RowKind | None = None
    subsection: SectionDef | None = None
    conditional: ConditionalRowsDef | None = None
    commands: tuple[str, ...] | None = None
    rows: AppendDynamicChildrenFn | None = None
    status: str | None = None
    last_right: bool = False
    divider: bool = False
    with_commands: bool = False

    def __post_init__(self) -> None:
        set_count = self.divider + sum(
            x is not None
            for x in (
                self.leaf_kind,
                self.subsection,
                self.conditional,
                self.commands,
                self.rows,
            )
        )
        if set_count != 1:
            raise ValueError("SectionNode requires exactly one child type")
        if self.with_commands and self.leaf_kind is None:
            raise ValueError("with_commands applies only to a leaf row")
        if self.last_right and len(self.commands or ()) < 2:
            raise ValueError("last_right needs a row of two or more buttons")


@dataclass(frozen=True)
class SectionDef:
    """Rows of one inspector page, or of a headed block inside a page.

    A navigator node names the section for its page. A section nested through
    ``SectionNode.subsection`` draws its header as a static heading.
    """

    header_kind: RowKind | None
    context: Literal["global", "per_slot"]
    children: tuple[SectionNode, ...] = ()
    append_dynamic_children: AppendDynamicChildrenFn | None = None
    # True: a divider between each pair of dynamic rows (the Mixer's cards).
    divide_dynamic_children: bool = False
    # True: the dynamic rows go above ``children`` instead of below them.
    dynamic_children_first: bool = False
    text_layer: str | None = None
    # True: a button for each of the text layer's clips goes in the page's
    # title, above its tabs.
    clip_buttons: bool = False
    # True: buttons stay where the page lists them, under the row they act
    # on, instead of moving to the bottom of the page.
    commands_in_place: bool = False


def _append_track_effect_rows(
    row_list: list[RowDescriptor],
    state: TuningViewState,
    slot: str | None,
) -> None:
    if slot is None:
        return
    block = state.tracks[slot]
    for effect_def in effect_roster(block.runtime.stem):
        row_list.append(
            RowDescriptor(
                RowKind.TRACK_EFFECT,
                slot=slot,
                effect_id=effect_def.effect_id,
                driver_slug=effect_def.driver_slug,
            )
        )


@lru_cache(maxsize=64)
def _preset_list_descriptors(slot: str, count: int) -> tuple[RowDescriptor, ...]:
    """The rows of a list of *count* presets, kept because pages build every frame."""
    return tuple(
        RowDescriptor(RowKind.TRACK_PRESET_LIST_ITEM, slot=slot, preset_index=index)
        for index in range(count)
    )


def _append_preset_list_rows(
    row_list: list[RowDescriptor],
    state: TuningViewState,
    slot: str | None,
) -> None:
    if slot is None:
        return
    row_list.extend(
        _preset_list_descriptors(slot, len(state.tracks[slot].runtime.preset_list))
    )


def _append_song_marker_rows(
    row_list: list[RowDescriptor],
    state: TuningViewState,
    _slot: str | None,
) -> None:
    for index in range(len(state.timeline.song_marker_times)):
        row_list.append(
            RowDescriptor(RowKind.SONG_MARKER_ITEM, marker_index=index)
        )


def _append_library_tag_rows(
    row_list: list[RowDescriptor],
    state: TuningViewState,
    _slot: str | None,
) -> None:
    for tag in state.preset_library.tags:
        row_list.append(RowDescriptor(RowKind.PRESETS_LIBRARY_TAG, tag=tag))


def _general_section(
    *rows: RowKind | ConditionalRowsDef,
    context: Literal["global", "per_slot"] = "global",
    text_layer: str | None = None,
    commands: tuple[str, ...] = (),
) -> SectionNode:
    """The General group that heads a page: its switches, then lone settings,
    then a row of buttons for *commands*."""
    return SectionNode(
        subsection=SectionDef(
            header_kind=RowKind.PAGE_GENERAL_HEADER,
            context=context,
            text_layer=text_layer,
            children=(
                *(
                    SectionNode(conditional=row)
                    if isinstance(row, ConditionalRowsDef)
                    else SectionNode(leaf_kind=row)
                    for row in rows
                ),
                *((SectionNode(commands=commands),) if commands else ()),
            ),
        )
    )


SETTINGS_GENERAL_RENDERING_SECTION = SectionDef(
    header_kind=RowKind.SETTINGS_GENERAL_RENDERING_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.SETTINGS_GENERAL_HIGH_PRECISION),
        SectionNode(leaf_kind=RowKind.SETTINGS_GENERAL_SHOW_FPS),
    ),
)

SETTINGS_GENERAL_STARTUP_SECTION = SectionDef(
    header_kind=RowKind.SETTINGS_GENERAL_STARTUP_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.SETTINGS_GENERAL_ANIMATED_SPLASH),
        SectionNode(leaf_kind=RowKind.SETTINGS_GENERAL_SPLASH_PRESET),
        SectionNode(leaf_kind=RowKind.SETTINGS_GENERAL_CHECK_FOR_UPDATES),
    ),
)

SETTINGS_GENERAL_SECTION = SectionDef(
    header_kind=RowKind.SETTINGS_GENERAL_HEADER,
    context="global",
    children=(
        SectionNode(subsection=SETTINGS_GENERAL_RENDERING_SECTION),
        SectionNode(subsection=SETTINGS_GENERAL_STARTUP_SECTION),
    ),
)

# Each latency has its own button, so a divider parts them inside the group.
SETTINGS_LATENCY_TIMING_SECTION = SectionDef(
    header_kind=RowKind.SETTINGS_LATENCY_TIMING_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.SETTINGS_AUDIO_LATENCY_MS),
        SectionNode(commands=("settings.measure_latency",)),
        SectionNode(divider=True),
        SectionNode(leaf_kind=RowKind.SETTINGS_TAP_LATENCY_MS),
        SectionNode(commands=("settings.calibrate_tap_timing",)),
    ),
)

SETTINGS_LATENCY_SECTION = SectionDef(
    header_kind=RowKind.SETTINGS_LATENCY_HEADER,
    context="global",
    children=(
        SectionNode(subsection=SETTINGS_LATENCY_TIMING_SECTION),
    ),
    commands_in_place=True,
)

SETTINGS_UI_APPEARANCE_SECTION = SectionDef(
    header_kind=RowKind.SETTINGS_UI_APPEARANCE_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.SETTINGS_UI_SCALE),
        SectionNode(leaf_kind=RowKind.SETTINGS_UI_THEME),
        SectionNode(commands=("settings.open_themes_folder", "settings.reload_themes")),
    ),
)

SETTINGS_UI_PANELS_SECTION = SectionDef(
    header_kind=RowKind.SETTINGS_UI_PANELS_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.SETTINGS_NAVIGATOR_SECTIONS),
        SectionNode(leaf_kind=RowKind.SETTINGS_NAVIGATOR_EXPAND_CLICK),
        SectionNode(leaf_kind=RowKind.SETTINGS_NAVIGATOR_SIDE),
        SectionNode(leaf_kind=RowKind.SETTINGS_HELP_SIDE),
    ),
)

SETTINGS_UI_MESSAGES_SECTION = SectionDef(
    header_kind=RowKind.SETTINGS_UI_MESSAGES_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.SETTINGS_UI_NOTIFICATION_DISPLAY),
        SectionNode(leaf_kind=RowKind.SETTINGS_UI_HIGHLIGHT_NEW_PAGE),
        SectionNode(leaf_kind=RowKind.SETTINGS_UI_SHOW_TOOLTIPS),
    ),
)

SETTINGS_UI_SECTION = SectionDef(
    header_kind=RowKind.SETTINGS_UI_HEADER,
    context="global",
    children=(
        SectionNode(subsection=SETTINGS_UI_APPEARANCE_SECTION),
        SectionNode(subsection=SETTINGS_UI_PANELS_SECTION),
        SectionNode(subsection=SETTINGS_UI_MESSAGES_SECTION),
    ),
    commands_in_place=True,
)

PRESETS_LIBRARY_PRESETS_SECTION = SectionDef(
    header_kind=RowKind.PRESETS_LIBRARY_PRESETS_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.PRESETS_LIBRARY_FAVOURITES),
    ),
)

PRESETS_LIBRARY_TAGGED_SECTION = SectionDef(
    header_kind=RowKind.PRESETS_LIBRARY_TAGGED_HEADER,
    context="global",
    children=(
        SectionNode(
            commands=("presets.import_favourites", "presets.reset_favourites"),
            last_right=True,
        ),
    ),
    append_dynamic_children=_append_library_tag_rows,
    dynamic_children_first=True,
)

PRESETS_BLACKLISTED_SECTION = SectionDef(
    header_kind=RowKind.PRESETS_BLACKLISTED_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.PRESETS_BLACKLISTED_MANUAL),
        SectionNode(leaf_kind=RowKind.PRESETS_BLACKLISTED_LOAD_ERROR),
        SectionNode(leaf_kind=RowKind.PRESETS_BLACKLISTED_SHADER_ERROR),
        SectionNode(leaf_kind=RowKind.PRESETS_BLACKLISTED_MISSING_TEXTURE),
        SectionNode(leaf_kind=RowKind.PRESETS_BLACKLISTED_COMPILE_ERROR),
        SectionNode(leaf_kind=RowKind.PRESETS_BLACKLISTED_TOO_DARK),
        SectionNode(leaf_kind=RowKind.PRESETS_BLACKLISTED_WHITEOUT),
        SectionNode(leaf_kind=RowKind.PRESETS_BLACKLISTED_FADED),
        SectionNode(
            commands=("presets.import_blacklists", "presets.reset_blacklists"),
            last_right=True,
        ),
    ),
)

PRESETS_LIBRARY_SECTION = SectionDef(
    header_kind=RowKind.PRESETS_LIBRARY_HEADER,
    context="global",
    children=(
        SectionNode(subsection=PRESETS_LIBRARY_PRESETS_SECTION),
        SectionNode(subsection=PRESETS_LIBRARY_TAGGED_SECTION),
        SectionNode(subsection=PRESETS_BLACKLISTED_SECTION),
    ),
    commands_in_place=True,
)

PRESETS_SCREEN_ERRORS_SECTION = SectionDef(
    header_kind=RowKind.PRESETS_SCREEN_ERRORS_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.PRESETS_VET_LOAD_ERRORS),
        SectionNode(leaf_kind=RowKind.PRESETS_VET_SHADER_ERRORS),
        SectionNode(leaf_kind=RowKind.PRESETS_VET_MISSING_TEXTURES),
        SectionNode(leaf_kind=RowKind.PRESETS_VET_COMPILE_ERRORS),
    ),
)

PRESETS_SCREEN_VISUALS_SECTION = SectionDef(
    header_kind=RowKind.PRESETS_SCREEN_VISUALS_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.PRESETS_VET_TOO_DARK),
        SectionNode(leaf_kind=RowKind.PRESETS_VET_WHITEOUT),
        SectionNode(leaf_kind=RowKind.PRESETS_VET_FADED),
    ),
)

PRESETS_TOO_DARK_SECTION = SectionDef(
    header_kind=RowKind.PRESETS_TOO_DARK_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.PRESETS_DARK_LEVEL),
        SectionNode(leaf_kind=RowKind.PRESETS_DARK_THRESHOLD),
    ),
)

PRESETS_WHITEOUT_SECTION = SectionDef(
    header_kind=RowKind.PRESETS_WHITEOUT_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.PRESETS_WHITEOUT_THRESHOLD),
        SectionNode(leaf_kind=RowKind.PRESETS_WHITEOUT_DURATION),
    ),
)

PRESETS_FADED_SECTION = SectionDef(
    header_kind=RowKind.PRESETS_FADED_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.PRESETS_FADED_BRIGHTNESS),
        SectionNode(leaf_kind=RowKind.PRESETS_FADED_CONTRAST),
        SectionNode(leaf_kind=RowKind.PRESETS_FADED_THRESHOLD),
    ),
)

PRESETS_SCREENING_SECTION = SectionDef(
    header_kind=RowKind.PRESETS_SCREENING_HEADER,
    context="global",
    children=(
        SectionNode(
            commands=("presets.screen", "presets.reset_screening"),
            last_right=True,
        ),
        SectionNode(subsection=PRESETS_SCREEN_ERRORS_SECTION),
        SectionNode(subsection=PRESETS_SCREEN_VISUALS_SECTION),
        SectionNode(subsection=PRESETS_TOO_DARK_SECTION),
        SectionNode(subsection=PRESETS_WHITEOUT_SECTION),
        SectionNode(subsection=PRESETS_FADED_SECTION),
    ),
    commands_in_place=True,
)

SETTINGS_DEV_TOOLS_DIAGNOSTICS_SECTION = SectionDef(
    header_kind=RowKind.SETTINGS_DEV_TOOLS_DIAGNOSTICS_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.SETTINGS_DEV_TOOLS_FRAME_TIMER),
        SectionNode(leaf_kind=RowKind.SETTINGS_DEV_TOOLS_CRASH_LOG),
        SectionNode(commands=("settings.open_crash_log_folder",)),
    ),
)

SETTINGS_DEV_TOOLS_TESTING_SECTION = SectionDef(
    header_kind=RowKind.SETTINGS_DEV_TOOLS_TESTING_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.SETTINGS_DEV_TOOLS_HOLD_SPLASH),
        SectionNode(leaf_kind=RowKind.SETTINGS_DEV_TOOLS_SIMULATED_SCREEN),
    ),
)

SETTINGS_DEV_TOOLS_SECTION = SectionDef(
    header_kind=RowKind.SETTINGS_DEV_TOOLS_HEADER,
    context="global",
    children=(
        SectionNode(subsection=SETTINGS_DEV_TOOLS_DIAGNOSTICS_SECTION),
        SectionNode(subsection=SETTINGS_DEV_TOOLS_TESTING_SECTION),
        SectionNode(divider=True),
        SectionNode(commands=("settings.reset_fresh_install",)),
    ),
    commands_in_place=True,
)

PROJECT_RESOLUTION_SECTION = SectionDef(
    header_kind=RowKind.PROJECT_RESOLUTION_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.PROJECT_RESOLUTION_WIDTH),
        SectionNode(leaf_kind=RowKind.PROJECT_RESOLUTION_HEIGHT),
    ),
)

PROJECT_AUDIO_GAIN_SECTION = SectionDef(
    header_kind=RowKind.PROJECT_AUDIO_GAIN_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.PROJECT_AUDIO_GAIN_FULL_MIX),
        SectionNode(leaf_kind=RowKind.PROJECT_AUDIO_GAIN_STEMS),
    ),
)

PROJECT_RENDER_HDR_ROWS = ConditionalRowsDef(
    name="project_render_hdr",
    predicate=lambda state, _desc: render_format_is_hdr(state.project.format),
    children=(
        SectionNode(leaf_kind=RowKind.PROJECT_RENDER_HDR_PEAK_NITS),
        SectionNode(leaf_kind=RowKind.PROJECT_RENDER_SDR_WHITE_NITS),
    ),
)

PROJECT_RENDER_SECTION = SectionDef(
    header_kind=RowKind.PROJECT_RENDER_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.PROJECT_RENDER_FPS),
        SectionNode(leaf_kind=RowKind.PROJECT_RENDER_QUALITY),
        SectionNode(leaf_kind=RowKind.PROJECT_RENDER_FORMAT),
        SectionNode(conditional=PROJECT_RENDER_HDR_ROWS),
        SectionNode(commands=("project.render",)),
    ),
)

PROJECT_SETTINGS_SECTION = SectionDef(
    header_kind=RowKind.PROJECT_SETTINGS_HEADER,
    context="global",
    children=(
        SectionNode(subsection=PROJECT_RESOLUTION_SECTION),
        SectionNode(subsection=PROJECT_RENDER_SECTION),
        SectionNode(subsection=PROJECT_AUDIO_GAIN_SECTION),
    ),
    commands_in_place=True,
)


def _append_layer_rows(
    row_list: list[RowDescriptor],
    state: TuningViewState,
    _slot: str | None,
) -> None:
    group = state.split_group or ()
    folded = "layers" in state.folded_split
    for key in arrangement(state.layer_order, state.split_group).listed():
        if folded and key in group:
            continue
        if key == POST_FX_LINE:
            row_list.append(RowDescriptor(RowKind.LAYERS_POST_FX_LINE))
        elif key == SPLIT_SCREEN:
            row_list.append(RowDescriptor(RowKind.LAYERS_SPLIT_SCREEN))
        elif text_layer_id_of(key) is not None:
            row_list.append(RowDescriptor(RowKind.LAYERS_ITEM, text_layer=key))
        else:
            row_list.append(RowDescriptor(RowKind.LAYERS_ITEM, slot=key))


LAYERS_VISUALIZERS_SECTION = SectionDef(
    header_kind=RowKind.LAYERS_VISUALIZERS_HEADER,
    context="global",
    children=(SectionNode(commands=("layers.randomize_presets", "layers.mixer")),),
)

# Preset curation works on one visualizer, so its page is empty.
LAYERS_IN_EDITOR = ConditionalRowsDef(
    name="layers_in_editor",
    predicate=lambda state, _desc: not is_preset_curation_mode(
        state.settings.editor_mode
    ),
    children=(
        SectionNode(commands=("layers.add",)),
        SectionNode(rows=_append_layer_rows),
        SectionNode(subsection=LAYERS_VISUALIZERS_SECTION),
    ),
)

# The Layers page: every layer, front to back, with the Post-FX line and the
# split screen among them.
LAYERS_SECTION = SectionDef(
    header_kind=None,
    context="global",
    children=(SectionNode(conditional=LAYERS_IN_EDITOR),),
    commands_in_place=True,
)

TRACK_PRESET_SECTION = SectionDef(
    header_kind=RowKind.TRACK_PRESET_HEADER,
    context="per_slot",
    children=(
        SectionNode(leaf_kind=RowKind.TRACK_PRESET_DIR),
        SectionNode(leaf_kind=RowKind.TRACK_PRESET),
    ),
)

TRACK_AUDIO_SECTION = SectionDef(
    header_kind=RowKind.TRACK_AUDIO_HEADER,
    context="per_slot",
    children=(
        SectionNode(leaf_kind=RowKind.TRACK_STEM),
        SectionNode(leaf_kind=RowKind.TRACK_AUDIO_GAIN),
        SectionNode(leaf_kind=RowKind.TRACK_MIX_BLEND),
    ),
)

CURATION_LAYER_SECTION = SectionDef(
    header_kind=RowKind.TRACK_HEADER,
    context="per_slot",
    children=(
        SectionNode(subsection=TRACK_PRESET_SECTION),
        SectionNode(subsection=TRACK_AUDIO_SECTION),
    ),
)

def _text_item_section(item: str, header: RowKind, *rows: RowKind) -> SectionNode:
    """A headed group on a text layer's page."""
    return SectionNode(
        subsection=SectionDef(
            header_kind=header,
            context="global",
            text_layer=item,
            children=tuple(SectionNode(leaf_kind=row) for row in rows),
        )
    )


def _text_page(item: str, header: RowKind, *groups: SectionNode) -> SectionDef:
    """A page of the text layer with the row key *item*."""
    return SectionDef(
        header_kind=header,
        context="global",
        text_layer=item,
        children=groups,
        commands_in_place=True,
        clip_buttons=True,
    )


def _any_has_title(state: TuningViewState, item: str) -> bool:
    group = state.text.text_layer(item).group
    return group is not None and group.has_title


def _any_has_body(state: TuningViewState, item: str) -> bool:
    group = state.text.text_layer(item).group
    return group is not None and group.has_body


def _any_has_title_gap(state: TuningViewState, item: str) -> bool:
    group = state.text.text_layer(item).group
    return group is not None and group.has_title_gap


def _any_animates(state: TuningViewState, item: str) -> bool:
    group = state.text.text_layer(item).group
    return group is not None and group.animates


def _any_slides(state: TuningViewState, item: str) -> bool:
    group = state.text.text_layer(item).group
    return group is not None and group.slides


def _text_look_page(
    item: str, header: RowKind, *groups: SectionNode, has_clips: bool
) -> SectionDef:
    """A page of how clips look. With no clips there is only a button to add
    one."""
    if not has_clips:
        return _text_page(
            item, header, SectionNode(commands=("text_layer.add_clip",))
        )
    return _text_page(item, header, *groups)


def _text_title_section(item: str) -> SectionNode:
    """The title's style, while a clip the page edits has a title. With no body
    section to hold it, how lines line up is here."""
    gap = ConditionalRowsDef(
        name=f"text_{item}_title_gap",
        predicate=lambda state, _desc: _any_has_title_gap(state, item),
        children=(SectionNode(leaf_kind=RowKind.TEXT_LAYER_TITLE_MARGIN_BOTTOM),),
    )
    align = ConditionalRowsDef(
        name=f"text_{item}_title_align",
        predicate=lambda state, _desc: not _any_has_body(state, item),
        children=(SectionNode(leaf_kind=RowKind.TEXT_LAYER_ALIGN),),
    )
    rows = (
        RowKind.TEXT_LAYER_TITLE_COLOUR,
        RowKind.TEXT_LAYER_TITLE_BACKGROUND_COLOUR,
        RowKind.TEXT_LAYER_TITLE_FONT,
        RowKind.TEXT_LAYER_TITLE_FONT_SIZE,
    )
    return SectionNode(
        conditional=ConditionalRowsDef(
            name=f"text_{item}_title",
            predicate=lambda state, _desc: _any_has_title(state, item),
            children=(
                SectionNode(
                    subsection=SectionDef(
                        header_kind=RowKind.TEXT_LAYER_TITLE_HEADER,
                        context="global",
                        text_layer=item,
                        children=(
                            *(SectionNode(leaf_kind=row) for row in rows),
                            SectionNode(conditional=gap),
                            SectionNode(conditional=align),
                        ),
                    )
                ),
            ),
        )
    )


def _text_body_section(item: str) -> SectionNode:
    """The body's style, while a clip the page edits has a body."""
    return SectionNode(
        conditional=ConditionalRowsDef(
            name=f"text_{item}_body",
            predicate=lambda state, _desc: _any_has_body(state, item),
            children=(
                _text_item_section(
                    item,
                    RowKind.TEXT_LAYER_BODY_HEADER,
                    RowKind.TEXT_LAYER_BODY_COLOUR,
                    RowKind.TEXT_LAYER_BODY_BACKGROUND_COLOUR,
                    RowKind.TEXT_LAYER_BODY_FONT,
                    RowKind.TEXT_LAYER_BODY_FONT_SIZE,
                    RowKind.TEXT_LAYER_ALIGN,
                ),
            ),
        )
    )


@lru_cache(maxsize=64)
def text_layer_section(item: str) -> SectionDef:
    """The own page of the text layer with the row key *item*: its settings,
    then its clips, each of which opens its own page."""

    def append_clips(
        rows: list[RowDescriptor], state: TuningViewState, _slot: str | None
    ) -> None:
        rows.extend(
            RowDescriptor(RowKind.TEXT_LAYER_CLIP, text_layer=item, clip_index=index)
            for index in range(len(state.text.text_layer(item).layer.clips))
        )

    clips = SectionDef(
        header_kind=RowKind.TEXT_LAYER_CLIPS_HEADER,
        context="global",
        text_layer=item,
        children=(SectionNode(commands=("text_layer.add_clip",)),),
        append_dynamic_children=append_clips,
        dynamic_children_first=True,
    )
    return _text_page(
        item,
        RowKind.TEXT_LAYER_HEADER,
        _general_section(
            RowKind.TEXT_LAYER_ENABLED,
            RowKind.TEXT_LAYER_LOCKED,
            RowKind.TEXT_LAYER_HOLD,
            RowKind.TEXT_LAYER_NAME,
            RowKind.TEXT_LAYER_ON_SCREEN,
            RowKind.TEXT_LAYER_POST_FX,
            text_layer=item,
        ),
        SectionNode(subsection=clips),
        SectionNode(divider=True),
        SectionNode(commands=("text_layer.delete",)),
    )


@lru_cache(maxsize=64)
def text_clip_section(item: str) -> SectionDef:
    """The own page of the clip on show of the text layer *item*: its text and
    timing, or a line that says to select one clip while several are."""
    several = ConditionalRowsDef(
        name=f"text_{item}_several_clips",
        predicate=lambda state, _desc: state.text.text_layer(item).multiple,
        children=(SectionNode(leaf_kind=RowKind.TEXT_CLIP_SEVERAL_NOTE),),
    )
    one_clip = ConditionalRowsDef(
        name=f"text_{item}_one_clip",
        predicate=lambda state, _desc: not state.text.text_layer(item).multiple,
        children=(
            _text_item_section(
                item,
                RowKind.TEXT_CLIP_TEXT_HEADER,
                RowKind.TEXT_CLIP_TITLE,
                RowKind.TEXT_CLIP_BODY,
            ),
            _text_item_section(
                item,
                RowKind.TEXT_CLIP_TIMING_HEADER,
                RowKind.TEXT_CLIP_START,
                RowKind.TEXT_CLIP_END,
            ),
        ),
    )
    return _text_page(
        item,
        RowKind.TEXT_CLIP_PAGE_HEADER,
        SectionNode(conditional=several),
        SectionNode(conditional=one_clip),
        SectionNode(divider=True),
        SectionNode(
            commands=(
                "text_layer.add_clip",
                "text_layer.fill_lyrics",
                "text_layer.delete_clip",
            )
        ),
    )


@lru_cache(maxsize=64)
def text_style_section(item: str, *, has_clips: bool) -> SectionDef:
    """How the clip's title and body, and the panel behind them, look."""
    return _text_look_page(
        item,
        RowKind.TEXT_LAYER_STYLE_HEADER,
        _text_title_section(item),
        _text_body_section(item),
        _text_item_section(
            item,
            RowKind.TEXT_LAYER_BACKGROUND_HEADER,
            RowKind.TEXT_LAYER_BACKGROUND_COLOUR,
            RowKind.TEXT_LAYER_OPACITY,
            RowKind.TEXT_LAYER_BACKGROUND_PADDING,
        ),
        _text_item_section(
            item,
            RowKind.TEXT_LAYER_BORDER_HEADER,
            RowKind.TEXT_LAYER_BORDER_WIDTH,
            RowKind.TEXT_LAYER_BORDER_COLOUR,
        ),
        has_clips=has_clips,
    )


@lru_cache(maxsize=64)
def text_placement_section(item: str, *, has_clips: bool) -> SectionDef:
    """Where the clip sits, and where its lines break."""
    return _text_look_page(
        item,
        RowKind.TEXT_LAYER_PLACEMENT_HEADER,
        _text_item_section(
            item,
            RowKind.TEXT_LAYER_PLACEMENT_BOX_HEADER,
            RowKind.TEXT_LAYER_X,
            RowKind.TEXT_LAYER_Y,
            RowKind.TEXT_LAYER_SCALE,
        ),
        _text_item_section(
            item,
            RowKind.TEXT_LAYER_WRAP_HEADER,
            RowKind.TEXT_LAYER_WRAP,
            RowKind.TEXT_LAYER_WRAP_WIDTH,
        ),
        has_clips=has_clips,
    )


@lru_cache(maxsize=64)
def text_animation_section(item: str, *, has_clips: bool) -> SectionDef:
    """How the clip comes on and goes off, and how fast while it has a
    transition."""
    slides = ConditionalRowsDef(
        name=f"text_{item}_animation_slide_direction",
        predicate=(
            lambda state, _desc: _any_slides(state, item)
        ),
        children=(
            SectionNode(leaf_kind=RowKind.TEXT_LAYER_ANIMATION_SLIDE_DIRECTION),
        ),
    )
    speed = ConditionalRowsDef(
        name=f"text_{item}_animation_speed",
        predicate=lambda state, _desc: _any_animates(state, item),
        children=(
            _text_item_section(
                item,
                RowKind.TEXT_LAYER_SPEED_HEADER,
                RowKind.TEXT_LAYER_ANIMATION_DURATION,
                RowKind.TEXT_LAYER_ANIMATION_EASING,
            ),
        ),
    )
    return _text_look_page(
        item,
        RowKind.TEXT_LAYER_ANIMATION_HEADER,
        SectionNode(
            subsection=SectionDef(
                header_kind=RowKind.TEXT_LAYER_TRANSITION_HEADER,
                context="global",
                text_layer=item,
                children=(
                    SectionNode(leaf_kind=RowKind.TEXT_LAYER_ANIMATION_TYPE),
                    SectionNode(conditional=slides),
                ),
            )
        ),
        SectionNode(conditional=speed),
        has_clips=has_clips,
    )


STACK_HIGHLIGHT_ROLLOFF_ACTIVE = ConditionalRowsDef(
    name="highlight_rolloff_active",
    predicate=lambda state, _desc: state.layout.highlight_rolloff.enabled,
    children=(
        SectionNode(leaf_kind=RowKind.STACK_HIGHLIGHT_ROLLOFF_MODE),
        SectionNode(leaf_kind=RowKind.STACK_HIGHLIGHT_ROLLOFF_CURVE),
        SectionNode(leaf_kind=RowKind.STACK_HIGHLIGHT_ROLLOFF_THRESHOLD),
        SectionNode(leaf_kind=RowKind.STACK_HIGHLIGHT_ROLLOFF_CEILING),
        SectionNode(leaf_kind=RowKind.STACK_HIGHLIGHT_ROLLOFF_STRENGTH),
        SectionNode(leaf_kind=RowKind.STACK_HIGHLIGHT_ROLLOFF_SOFTNESS),
    ),
)

STACK_HIGHLIGHT_ROLLOFF_SECTION = SectionDef(
    header_kind=RowKind.STACK_HIGHLIGHT_ROLLOFF_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.STACK_HIGHLIGHT_ROLLOFF_ENABLED),
        SectionNode(conditional=STACK_HIGHLIGHT_ROLLOFF_ACTIVE),
    ),
)

STACK_CHROMA_BOOST_ACTIVE = ConditionalRowsDef(
    name="chroma_boost_active",
    predicate=lambda state, _desc: state.layout.chroma_boost.enabled,
    children=(
        SectionNode(leaf_kind=RowKind.STACK_CHROMA_BOOST_MODE),
        SectionNode(leaf_kind=RowKind.STACK_CHROMA_BOOST_VARIANT),
        SectionNode(leaf_kind=RowKind.STACK_CHROMA_BOOST_AMOUNT),
    ),
)

STACK_CHROMA_BOOST_SECTION = SectionDef(
    header_kind=RowKind.STACK_CHROMA_BOOST_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.STACK_CHROMA_BOOST_ENABLED),
        SectionNode(conditional=STACK_CHROMA_BOOST_ACTIVE),
    ),
)

STACK_LIMITER_ACTIVE = ConditionalRowsDef(
    name="visual_limiter_enabled",
    predicate=lambda state, _desc: state.layout.limiter.enabled,
    children=(
        SectionNode(leaf_kind=RowKind.STACK_LIMITER_THRESHOLD),
        SectionNode(leaf_kind=RowKind.STACK_LIMITER_RATIO),
        SectionNode(leaf_kind=RowKind.STACK_LIMITER_RELEASE),
    ),
)

STACK_LIMITER_SECTION = SectionDef(
    header_kind=RowKind.STACK_LIMITER_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.STACK_LIMITER_ENABLED),
        SectionNode(conditional=STACK_LIMITER_ACTIVE),
    ),
)

POST_FX_FADE_IN_SECTION = SectionDef(
    header_kind=RowKind.POST_FX_FADE_IN_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.POST_FX_FADE_IN_START),
        SectionNode(leaf_kind=RowKind.POST_FX_FADE_IN_END),
        SectionNode(leaf_kind=RowKind.POST_FX_FADE_IN_TYPE),
    ),
)

POST_FX_FADE_OUT_SECTION = SectionDef(
    header_kind=RowKind.POST_FX_FADE_OUT_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.POST_FX_FADE_OUT_START),
        SectionNode(leaf_kind=RowKind.POST_FX_FADE_OUT_END),
        SectionNode(leaf_kind=RowKind.POST_FX_FADE_OUT_TYPE),
    ),
)

POST_FX_FADE_SECTION = SectionDef(
    header_kind=RowKind.POST_FX_FADE_HEADER,
    context="global",
    children=(
        _general_section(RowKind.POST_FX_FADE_ENABLED),
        SectionNode(subsection=POST_FX_FADE_IN_SECTION),
        SectionNode(subsection=POST_FX_FADE_OUT_SECTION),
    ),
)

POST_FX_BLOOM_GLOW_SECTION = SectionDef(
    header_kind=RowKind.POST_FX_BLOOM_GLOW_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.POST_FX_BLOOM_THRESHOLD),
        SectionNode(leaf_kind=RowKind.POST_FX_BLOOM_RADIUS),
    ),
)

POST_FX_BLOOM_MIX_SECTION = SectionDef(
    header_kind=RowKind.POST_FX_BLOOM_MIX_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.POST_FX_BLOOM_STRENGTH),
        SectionNode(leaf_kind=RowKind.POST_FX_BLOOM_BLEND),
    ),
)

# The Bloom page: its switch, then what glows and how far, then how the glow
# is laid back over the picture.
POST_FX_BLOOM_SECTION = SectionDef(
    header_kind=RowKind.POST_FX_BLOOM_HEADER,
    context="global",
    children=(
        _general_section(RowKind.POST_FX_BLOOM_ENABLED),
        SectionNode(subsection=POST_FX_BLOOM_GLOW_SECTION),
        SectionNode(subsection=POST_FX_BLOOM_MIX_SECTION),
    ),
)

POST_FX_MIRROR_FLIP_ROWS = ConditionalRowsDef(
    name="post_fx_mirror_flip",
    predicate=lambda state, _desc: state.post_fx.mirror.mode != "kaleidoscope",
    children=(SectionNode(leaf_kind=RowKind.POST_FX_MIRROR_FLIP),),
)

POST_FX_MIRROR_KALEIDOSCOPE_SHAPE_ROWS = ConditionalRowsDef(
    name="post_fx_mirror_kaleidoscope_shape",
    predicate=lambda state, _desc: state.post_fx.mirror.mode == "kaleidoscope",
    children=(
        SectionNode(leaf_kind=RowKind.POST_FX_MIRROR_SEGMENTS),
        SectionNode(leaf_kind=RowKind.POST_FX_MIRROR_ZOOM),
    ),
)

POST_FX_MIRROR_PATTERN_SECTION = SectionDef(
    header_kind=RowKind.POST_FX_MIRROR_PATTERN_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.POST_FX_MIRROR_MODE),
        SectionNode(conditional=POST_FX_MIRROR_FLIP_ROWS),
        SectionNode(conditional=POST_FX_MIRROR_KALEIDOSCOPE_SHAPE_ROWS),
    ),
)

POST_FX_MIRROR_TURN_SECTION = SectionDef(
    header_kind=RowKind.POST_FX_MIRROR_TURN_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.POST_FX_MIRROR_ROTATION),
        SectionNode(leaf_kind=RowKind.POST_FX_MIRROR_SPIN),
    ),
)

POST_FX_MIRROR_TURN_ROWS = ConditionalRowsDef(
    name="post_fx_mirror_turn",
    predicate=lambda state, _desc: state.post_fx.mirror.mode == "kaleidoscope",
    children=(SectionNode(subsection=POST_FX_MIRROR_TURN_SECTION),),
)

# The Mirror page: its switch, then the pattern (the mode, with flip, or the
# kaleidoscope's segments and zoom), then, for the kaleidoscope only, how it
# turns.
POST_FX_MIRROR_SECTION = SectionDef(
    header_kind=RowKind.POST_FX_MIRROR_HEADER,
    context="global",
    children=(
        _general_section(RowKind.POST_FX_MIRROR_ENABLED),
        SectionNode(subsection=POST_FX_MIRROR_PATTERN_SECTION),
        SectionNode(conditional=POST_FX_MIRROR_TURN_ROWS),
    ),
)

POST_FX_COLOUR_LIGHT_SECTION = SectionDef(
    header_kind=RowKind.POST_FX_COLOUR_LIGHT_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.POST_FX_COLOUR_BRIGHTNESS),
        SectionNode(leaf_kind=RowKind.POST_FX_COLOUR_CONTRAST),
    ),
)

POST_FX_COLOUR_COLOUR_SECTION = SectionDef(
    header_kind=RowKind.POST_FX_COLOUR_COLOUR_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.POST_FX_COLOUR_SATURATION),
        SectionNode(leaf_kind=RowKind.POST_FX_COLOUR_HUE),
        SectionNode(leaf_kind=RowKind.POST_FX_COLOUR_TEMPERATURE),
    ),
)

POST_FX_COLOUR_TONES_SECTION = SectionDef(
    header_kind=RowKind.POST_FX_COLOUR_TONES_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.POST_FX_COLOUR_SHADOWS),
        SectionNode(leaf_kind=RowKind.POST_FX_COLOUR_MIDTONES),
        SectionNode(leaf_kind=RowKind.POST_FX_COLOUR_HIGHLIGHTS),
    ),
)

# The Colour page: its switch, then the whole-picture light, the colour, and
# the separate dark, middle, and bright tones, each under its own heading.
POST_FX_COLOUR_SECTION = SectionDef(
    header_kind=RowKind.POST_FX_COLOUR_HEADER,
    context="global",
    children=(
        _general_section(RowKind.POST_FX_COLOUR_ENABLED),
        SectionNode(subsection=POST_FX_COLOUR_LIGHT_SECTION),
        SectionNode(subsection=POST_FX_COLOUR_COLOUR_SECTION),
        SectionNode(subsection=POST_FX_COLOUR_TONES_SECTION),
    ),
)

POST_FX_PAGE_SECTION = SectionDef(
    header_kind=None,
    context="global",
    children=(
        _general_section(RowKind.POST_FX_LOCKED),
    ),
)

POST_FX_SECTION = SectionDef(
    header_kind=RowKind.POST_FX_HEADER,
    context="global",
    children=(
        SectionNode(subsection=POST_FX_FADE_SECTION),
        SectionNode(subsection=POST_FX_COLOUR_SECTION),
        SectionNode(subsection=POST_FX_BLOOM_SECTION),
        SectionNode(subsection=POST_FX_MIRROR_SECTION),
    ),
)

LAYOUT_PLASMA_SEED = ConditionalRowsDef(
    name="layout_plasma_seed",
    predicate=lambda state, _desc: state.layout.pattern == "plasma",
    children=(
        SectionNode(leaf_kind=RowKind.LAYOUT_SEED),
    ),
)

LAYOUT_SHAPE_SECTION = SectionDef(
    header_kind=RowKind.LAYOUT_SHAPE_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.LAYOUT_PATTERN),
        SectionNode(leaf_kind=RowKind.LAYOUT_DENSITY),
        SectionNode(leaf_kind=RowKind.LAYOUT_INVERT),
        SectionNode(conditional=LAYOUT_PLASMA_SEED),
        SectionNode(leaf_kind=RowKind.LAYOUT_FEATHER),
    ),
)

# How long the regions take to wipe.
LAYOUT_TRANSITION_SECTION = SectionDef(
    header_kind=RowKind.LAYOUT_TRANSITION_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.LAYOUT_TRANSITION_UNIT),
        SectionNode(leaf_kind=RowKind.LAYOUT_TRANSITION),
    ),
)

# The Split Screen page: its switch and lock, then the shape of its regions,
# dimmed while it is off.
SPLIT_SCREEN_SECTION = SectionDef(
    header_kind=RowKind.SPLIT_SCREEN_PAGE_HEADER,
    context="global",
    children=(
        _general_section(
            RowKind.SPLIT_SCREEN_ENABLED,
            RowKind.SPLIT_SCREEN_LOCKED,
        ),
        SectionNode(subsection=LAYOUT_SHAPE_SECTION),
    ),
)

# The page under it: how the regions change.
SPLIT_SCREEN_ANIMATION_SECTION = SectionDef(
    header_kind=RowKind.SPLIT_SCREEN_ANIMATION_HEADER,
    context="global",
    children=(SectionNode(subsection=LAYOUT_TRANSITION_SECTION),),
)

# A split screen's regions never add up, so with nothing else for the guards to act
# on, their page only says so.
WASHOUT_GUARDS_NOTICE_ROWS = ConditionalRowsDef(
    name="washout_guards_notice",
    predicate=lambda state, _desc: not state.guards_act,
    children=(SectionNode(leaf_kind=RowKind.WASHOUT_GUARDS_NOTICE),),
)

WASHOUT_GUARDS_ROWS = ConditionalRowsDef(
    name="washout_guards",
    predicate=lambda state, _desc: state.guards_act,
    children=(
        _general_section(RowKind.WASHOUT_GUARDS_ENABLED),
        SectionNode(subsection=STACK_LIMITER_SECTION),
        SectionNode(subsection=STACK_HIGHLIGHT_ROLLOFF_SECTION),
        SectionNode(subsection=STACK_CHROMA_BOOST_SECTION),
    ),
)

# The Washout Guards page: what guards against layers piling up, and the
# chroma boost that wins back the colour those guards take. Enabled heads the
# page; the visual limiter comes first after it, since the Mixer's Output card
# meters it.
WASHOUT_GUARDS_SECTION = SectionDef(
    header_kind=RowKind.WASHOUT_GUARDS_HEADER,
    context="global",
    children=(
        SectionNode(conditional=WASHOUT_GUARDS_NOTICE_ROWS),
        SectionNode(conditional=WASHOUT_GUARDS_ROWS),
    ),
)

def _append_mixer_channel_rows(
    row_list: list[RowDescriptor],
    state: TuningViewState,
    _slot: str | None,
) -> None:
    group = state.split_group or ()
    for slot in state.layer_z_order:
        if slot in group[:1]:
            row_list.append(RowDescriptor(RowKind.MIXER_SPLIT))
        if slot not in group or "mixer" not in state.folded_split:
            row_list.append(RowDescriptor(RowKind.MIXER_CHANNEL, slot=slot))
    row_list.append(RowDescriptor(RowKind.MIXER_OUTPUT))


# The Mixer page, with split screen on or off: one card per layer, in the order the
# navigator lists them, with its blend mode, opacity (both switched off in the
# split screen), solo, and mute, then the Output card's meters. The split screen
# has a card in front of its visualizers', with its own blend mode and opacity, and
# folded it stands for them.
MIXER_SECTION = SectionDef(
    header_kind=RowKind.MIXER_HEADER,
    context="global",
    children=(),
    append_dynamic_children=_append_mixer_channel_rows,
    divide_dynamic_children=True,
)

def _preset_switching_paused(
    state: TuningViewState, desc: RowDescriptor
) -> bool:
    if desc.slot is None:
        return False
    return state.tracks[desc.slot].runtime.switching_paused


def _preset_switching_active(
    state: TuningViewState, desc: RowDescriptor
) -> bool:
    if desc.slot is None:
        return False
    return state.tracks[desc.slot].runtime.preset_switching_trigger != "off"


def _preset_switching_projectm_trigger(
    state: TuningViewState, desc: RowDescriptor
) -> bool:
    if desc.slot is None:
        return False
    return state.tracks[desc.slot].runtime.preset_switching_trigger == "projectm"


def _preset_switching_uses_duration(
    state: TuningViewState, desc: RowDescriptor
) -> bool:
    if desc.slot is None:
        return False
    return state.tracks[desc.slot].runtime.preset_switching_trigger not in (
        "off",
        "timeline",
    )


def _hard_cut_enabled(state: TuningViewState, desc: RowDescriptor) -> bool:
    if desc.slot is None:
        return False
    return state.tracks[desc.slot].runtime.hard_cut_enabled


HARD_CUT_ENABLED = ConditionalRowsDef(
    name="hard_cut_enabled",
    predicate=_hard_cut_enabled,
    children=(
        SectionNode(leaf_kind=RowKind.TRACK_HARD_CUT_DURATION),
        SectionNode(leaf_kind=RowKind.TRACK_HARD_CUT_SENSITIVITY),
    ),
)

# The layer's preset directory, as on the Milkdrop Preset page (the folder
# Populate list fills the list from), and its switching summary.
TRACK_PRESET_LIST_GENERAL_SECTION = SectionDef(
    header_kind=RowKind.PAGE_GENERAL_HEADER,
    context="per_slot",
    children=(
        SectionNode(leaf_kind=RowKind.TRACK_PRESET_DIR),
        SectionNode(leaf_kind=RowKind.TRACK_PRESET_SWITCHING_SUMMARY),
        SectionNode(commands=("layers.populate_presets",)),
    ),
)

TRACK_PRESET_LIST_ENTRIES_SECTION = SectionDef(
    header_kind=RowKind.TRACK_PRESET_LIST_ENTRIES_HEADER,
    context="per_slot",
    append_dynamic_children=_append_preset_list_rows,
)

TRACK_PRESET_LIST_SECTION = SectionDef(
    header_kind=RowKind.TRACK_PRESET_LIST,
    context="per_slot",
    children=(
        SectionNode(subsection=TRACK_PRESET_LIST_GENERAL_SECTION),
        SectionNode(subsection=TRACK_PRESET_LIST_ENTRIES_SECTION),
    ),
    # Populate list sits under the switching summary, above the list it fills.
    commands_in_place=True,
)

PRESET_SWITCHING_USES_DURATION = ConditionalRowsDef(
    name="preset_switching_uses_duration",
    predicate=_preset_switching_uses_duration,
    children=(SectionNode(leaf_kind=RowKind.TRACK_PRESET_DURATION),),
)

PRESET_SWITCHING_PROJECTM_TRIGGER = ConditionalRowsDef(
    name="preset_switching_projectm_trigger",
    predicate=_preset_switching_projectm_trigger,
    children=(
        SectionNode(leaf_kind=RowKind.TRACK_EASTER_EGG),
        SectionNode(leaf_kind=RowKind.TRACK_SOFT_CUT_DURATION),
        SectionNode(divider=True),
        SectionNode(leaf_kind=RowKind.TRACK_HARD_CUT_ENABLED),
        SectionNode(conditional=HARD_CUT_ENABLED),
    ),
)

def _preset_switching_timeline_trigger(
    state: TuningViewState, desc: RowDescriptor
) -> bool:
    if desc.slot is None:
        return False
    return state.tracks[desc.slot].runtime.preset_switching_trigger == "timeline"


def _preset_switching_timer_trigger(
    state: TuningViewState, desc: RowDescriptor
) -> bool:
    if desc.slot is None:
        return False
    return state.tracks[desc.slot].runtime.preset_switching_trigger == "timer"


PRESET_SWITCHING_TIMER_TRIGGER = ConditionalRowsDef(
    name="preset_switching_timer_trigger",
    predicate=_preset_switching_timer_trigger,
    # Each timer switch blends over this length, under its preset duration.
    children=(SectionNode(leaf_kind=RowKind.TRACK_SOFT_CUT_DURATION),),
)

PRESET_SWITCHING_TIMELINE_TRIGGER = ConditionalRowsDef(
    name="preset_switching_timeline_trigger",
    predicate=_preset_switching_timeline_trigger,
    # Soft cut ins between touching clips blend over this length.
    children=(SectionNode(leaf_kind=RowKind.TRACK_SOFT_CUT_DURATION),),
)

PRESET_SWITCHING_PAUSED = ConditionalRowsDef(
    name="preset_switching_paused",
    predicate=_preset_switching_paused,
    children=(
        SectionNode(
            commands=("layers.resume_switching",),
            status="Previewing presets",
        ),
    ),
)

PRESET_SWITCHING_ACTIVE = ConditionalRowsDef(
    name="preset_switching_active",
    predicate=_preset_switching_active,
    # Start clean sits under the trigger, then the trigger's timing rows.
    # A divider parts projectM's hard cut and its rows from the rest.
    children=(
        SectionNode(leaf_kind=RowKind.TRACK_PRESET_START_CLEAN),
        SectionNode(conditional=PRESET_SWITCHING_USES_DURATION),
        SectionNode(conditional=PRESET_SWITCHING_PROJECTM_TRIGGER),
        SectionNode(conditional=PRESET_SWITCHING_TIMER_TRIGGER),
        SectionNode(conditional=PRESET_SWITCHING_TIMELINE_TRIGGER),
    ),
)

TRACK_SWITCHING_SECTION = SectionDef(
    header_kind=RowKind.TRACK_SWITCHING_HEADER,
    context="per_slot",
    children=(
        SectionNode(leaf_kind=RowKind.TRACK_PRESET_SWITCHING_TRIGGER),
        SectionNode(conditional=PRESET_SWITCHING_ACTIVE),
    ),
)

TRACK_MILKDROP_PRESET_SECTION = SectionDef(
    header_kind=RowKind.TRACK_MILKDROP_PRESET_HEADER,
    context="per_slot",
    children=(
        SectionNode(subsection=TRACK_PRESET_SECTION),
        SectionNode(subsection=TRACK_SWITCHING_SECTION),
        SectionNode(conditional=PRESET_SWITCHING_PAUSED),
    ),
)

TRACK_COLOUR_SECTION = SectionDef(
    header_kind=RowKind.TRACK_COLOUR_HEADER,
    context="per_slot",
    children=(
        SectionNode(leaf_kind=RowKind.TRACK_COLOUR_HUE),
        SectionNode(leaf_kind=RowKind.TRACK_COLOUR_SATURATION),
        SectionNode(leaf_kind=RowKind.TRACK_COLOUR_TINT),
        SectionNode(leaf_kind=RowKind.TRACK_COLOUR_TINT_AMOUNT),
    ),
)

TRACK_CLEAVE_EFFECTS_SECTION = SectionDef(
    header_kind=RowKind.TRACK_CLEAVE_EFFECTS_HEADER,
    context="per_slot",
    append_dynamic_children=_append_track_effect_rows,
)

# Blend mode and opacity live on the Mixer; the note row says what they
# are for this layer and opens that page.
TRACK_EFFECTS_SECTION = SectionDef(
    header_kind=RowKind.TRACK_EFFECTS_HEADER,
    context="per_slot",
    children=(
        _general_section(RowKind.TRACK_MIXER_NOTE, context="per_slot"),
        SectionNode(subsection=TRACK_COLOUR_SECTION),
        SectionNode(subsection=TRACK_CLEAVE_EFFECTS_SECTION),
    ),
)

TRACK_PLACEMENT_BOX_SECTION = SectionDef(
    header_kind=RowKind.TRACK_PLACEMENT_BOX_HEADER,
    context="per_slot",
    children=(
        SectionNode(leaf_kind=RowKind.TRACK_PLACEMENT_X),
        SectionNode(leaf_kind=RowKind.TRACK_PLACEMENT_Y),
        SectionNode(leaf_kind=RowKind.TRACK_PLACEMENT_WIDTH),
        SectionNode(leaf_kind=RowKind.TRACK_PLACEMENT_HEIGHT),
    ),
)


def _layer_placed(state: TuningViewState, desc: RowDescriptor) -> bool:
    return desc.slot is not None and state.tracks[desc.slot].runtime.placed


TRACK_PLACED_EDGE_ROWS = ConditionalRowsDef(
    name="track_placed_edge",
    predicate=_layer_placed,
    children=(SectionNode(leaf_kind=RowKind.TRACK_EDGE_SOFTNESS),),
)

TRACK_PLACED_ROWS = ConditionalRowsDef(
    name="track_placed",
    predicate=_layer_placed,
    children=(
        SectionNode(subsection=TRACK_PLACEMENT_BOX_SECTION),
    ),
)

TRACK_PLACEMENT_SECTION = SectionDef(
    header_kind=RowKind.TRACK_PLACEMENT_HEADER,
    context="per_slot",
    children=(
        _general_section(
            RowKind.TRACK_PLACED, TRACK_PLACED_EDGE_ROWS, context="per_slot"
        ),
        SectionNode(conditional=TRACK_PLACED_ROWS),
    ),
)

TRACK_SPLIT_ROWS = ConditionalRowsDef(
    name="track_in_split",
    predicate=lambda state, _desc: state.layout.split,
    children=(SectionNode(leaf_kind=RowKind.TRACK_IN_SPLIT),),
)

TRACK_SECTION = SectionDef(
    header_kind=RowKind.TRACK_HEADER,
    context="per_slot",
    children=(
        _general_section(
            RowKind.TRACK_ENABLED,
            RowKind.TRACK_SOLO,
            RowKind.TRACK_LOCKED,
            RowKind.TRACK_NAME,
            RowKind.TRACK_ON_SCREEN,
            TRACK_SPLIT_ROWS,
            RowKind.TRACK_POST_FX,
            context="per_slot",
        ),
        SectionNode(subsection=TRACK_AUDIO_SECTION),
        SectionNode(commands=("layers.delete",)),
    ),
)

def _timeline_clip_selected(state: TuningViewState, desc: RowDescriptor) -> bool:
    return desc.slot is not None and desc.slot in state.timeline.selected_clips


def _timeline_clip_group(state: TuningViewState, desc: RowDescriptor) -> bool:
    group = state.timeline.clip_group
    return group is not None and desc.slot in group.slots


def _timeline_clip_holds_preset(state: TuningViewState, desc: RowDescriptor) -> bool:
    return desc.slot is not None and desc.slot in state.timeline.selected_clip_presets


# At clip start, on a layer whose presets change on each clip. It stays listed and
# draws disabled on a clip after a gap.
TIMELINE_CLIP_STARTS_ROWS = ConditionalRowsDef(
    name="timeline_clip_starts",
    predicate=_timeline_clip_holds_preset,
    children=(SectionNode(leaf_kind=RowKind.TIMELINE_CLIP_STARTS),),
)

def _clip_layer_stacks(state: TuningViewState, desc: RowDescriptor) -> bool:
    """Whether some layer of the page's clips uses its own blend mode and opacity."""
    if desc.slot is None:
        return False
    group = state.timeline.clip_group
    slots = group.slots if _timeline_clip_group(state, desc) else (desc.slot,)
    return any(not state.layer_in_split(slot) for slot in slots)


TIMELINE_CLIP_TIMING_SECTION = SectionDef(
    header_kind=RowKind.TIMELINE_CLIP_TIMING_HEADER,
    context="per_slot",
    children=(
        SectionNode(leaf_kind=RowKind.TIMELINE_CLIP_START),
        SectionNode(leaf_kind=RowKind.TIMELINE_CLIP_END),
    ),
)

TIMELINE_CLIP_CUTS_SECTION = SectionDef(
    header_kind=RowKind.TIMELINE_CLIP_CUTS_HEADER,
    context="per_slot",
    children=(
        SectionNode(leaf_kind=RowKind.TIMELINE_CLIP_CUT_IN),
        SectionNode(leaf_kind=RowKind.TIMELINE_CLIP_CUT_OUT),
    ),
)

TIMELINE_CLIP_MIX_SECTION = SectionDef(
    header_kind=RowKind.TIMELINE_CLIP_MIX_HEADER,
    context="per_slot",
    children=(
        SectionNode(leaf_kind=RowKind.TIMELINE_CLIP_OPACITY),
        SectionNode(leaf_kind=RowKind.TIMELINE_CLIP_BLEND),
    ),
)

# Clip opacity and blend mode do nothing on a layer in the split.
TIMELINE_CLIP_STACK_ROWS = ConditionalRowsDef(
    name="timeline_clip_stack",
    predicate=_clip_layer_stacks,
    children=(SectionNode(subsection=TIMELINE_CLIP_MIX_SECTION),),
)

TIMELINE_CLIP_PRESET_SECTION = SectionDef(
    header_kind=RowKind.TIMELINE_CLIP_PRESET_HEADER,
    context="per_slot",
    children=(
        SectionNode(leaf_kind=RowKind.TIMELINE_CLIP_PRESET),
        SectionNode(conditional=TIMELINE_CLIP_STARTS_ROWS),
    ),
)

TIMELINE_CLIP_SELECTED = ConditionalRowsDef(
    name="timeline_clip_selected",
    predicate=_timeline_clip_selected,
    children=(
        SectionNode(subsection=TIMELINE_CLIP_PRESET_SECTION),
        SectionNode(subsection=TIMELINE_CLIP_TIMING_SECTION),
        SectionNode(subsection=TIMELINE_CLIP_CUTS_SECTION),
        SectionNode(conditional=TIMELINE_CLIP_STACK_ROWS),
    ),
)

# Several selected clips: the rows that act on all of them. Preset, At clip
# start, Start, and End belong to one clip and are left out.
TIMELINE_CLIP_GROUP = ConditionalRowsDef(
    name="timeline_clip_group",
    predicate=_timeline_clip_group,
    children=(
        SectionNode(subsection=TIMELINE_CLIP_CUTS_SECTION),
        SectionNode(conditional=TIMELINE_CLIP_STACK_ROWS),
    ),
)

# The row itself: whether it is on screen, how many clips it has, who placed them, and what fills it.
# Left out while several clips are selected, which may sit on several rows.
TIMELINE_ROW_FILL = ConditionalRowsDef(
    name="timeline_row_fill",
    predicate=lambda state, desc: not _timeline_clip_group(state, desc),
    children=(
        SectionNode(
            subsection=SectionDef(
                header_kind=RowKind.PAGE_GENERAL_HEADER,
                context="per_slot",
                children=(
                    SectionNode(leaf_kind=RowKind.TIMELINE_ROW_ON_SCREEN),
                    SectionNode(leaf_kind=RowKind.TIMELINE_ROW_CLIPS),
                    SectionNode(
                        commands=(
                            "timeline.row.follow",
                            "timeline.row.whole_song",
                            "timeline.row.clear",
                        ),
                        last_right=True,
                    ),
                ),
            )
        ),
    ),
)

# Page of one timeline strip row, shown while that row is selected. The
# title's second line names the selected clip's span. Cut out stays listed and
# draws disabled on a clip with no end cue of its own.
TIMELINE_ROW_SECTION = SectionDef(
    header_kind=None,
    context="per_slot",
    children=(
        SectionNode(conditional=TIMELINE_ROW_FILL),
        SectionNode(conditional=TIMELINE_CLIP_SELECTED),
        SectionNode(conditional=TIMELINE_CLIP_GROUP),
    ),
    commands_in_place=True,
)

SONG_MARKERS_SECTION = SectionDef(
    header_kind=RowKind.SONG_MARKERS_HEADER,
    context="global",
    children=(SectionNode(commands=("timeline.snap_to_markers",)),),
    append_dynamic_children=_append_song_marker_rows,
)

TIMELINE_GRID_GENERAL_SECTION = SectionDef(
    header_kind=RowKind.PAGE_GENERAL_HEADER,
    context="global",
    children=(SectionNode(leaf_kind=RowKind.TIMELINE_BAR_GRID),),
)

TIMELINE_SNAPPING_SECTION = SectionDef(
    header_kind=RowKind.TIMELINE_SNAPPING_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.TIMELINE_PLACEMENT_SNAP),
        SectionNode(leaf_kind=RowKind.TIMELINE_MARKER_SNAP),
        SectionNode(leaf_kind=RowKind.TIMELINE_MARKERS_MOVE_CLIPS),
    ),
)

TIMELINE_BAR_PHASE_SECTION = SectionDef(
    header_kind=RowKind.TIMELINE_BAR_PHASE_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.TIMELINE_BAR_PHASE),
        SectionNode(leaf_kind=RowKind.TIMELINE_BAR_PHASE_MOVES),
        SectionNode(leaf_kind=RowKind.TIMELINE_BAR_PHASE_OFF_GRID),
    ),
)

BEAT_BAR_GRID_SECTION = SectionDef(
    header_kind=RowKind.TIMELINE_BEAT_BAR_GRID_HEADER,
    context="global",
    children=(
        SectionNode(subsection=TIMELINE_GRID_GENERAL_SECTION),
        SectionNode(subsection=TIMELINE_SNAPPING_SECTION),
        SectionNode(subsection=TIMELINE_BAR_PHASE_SECTION),
        SectionNode(commands=("timeline.snap_clips", "timeline.snap_song_markers")),
    ),
)


def _timeline_hard_cut_fades_enabled(
    state: TuningViewState, _desc: RowDescriptor
) -> bool:
    return state.timeline.hard_cut_fades.enabled


def _timeline_soft_cut_fades_enabled(
    state: TuningViewState, _desc: RowDescriptor
) -> bool:
    return state.timeline.soft_cut_fades.enabled


TIMELINE_HARD_CUTS_ACTIVE = ConditionalRowsDef(
    name="timeline_hard_cut_fades_enabled",
    predicate=_timeline_hard_cut_fades_enabled,
    children=(
        SectionNode(leaf_kind=RowKind.TIMELINE_HARD_CUT_FADE_UNIT),
        SectionNode(leaf_kind=RowKind.TIMELINE_HARD_CUT_FADE_IN),
        SectionNode(leaf_kind=RowKind.TIMELINE_HARD_CUT_FADE_OUT),
        SectionNode(leaf_kind=RowKind.TIMELINE_HARD_CUT_CROSSFADE),
    ),
)

TIMELINE_SOFT_CUTS_ACTIVE = ConditionalRowsDef(
    name="timeline_soft_cut_fades_enabled",
    predicate=_timeline_soft_cut_fades_enabled,
    children=(
        SectionNode(leaf_kind=RowKind.TIMELINE_SOFT_CUT_FADE_UNIT),
        SectionNode(leaf_kind=RowKind.TIMELINE_SOFT_CUT_FADE_IN),
        SectionNode(leaf_kind=RowKind.TIMELINE_SOFT_CUT_FADE_OUT),
        SectionNode(leaf_kind=RowKind.TIMELINE_SOFT_CUT_CROSSFADE),
    ),
)

TIMELINE_HARD_CUTS_SECTION = SectionDef(
    header_kind=RowKind.TIMELINE_HARD_CUTS_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.TIMELINE_HARD_CUTS),
        SectionNode(conditional=TIMELINE_HARD_CUTS_ACTIVE),
    ),
)

TIMELINE_SOFT_CUTS_SECTION = SectionDef(
    header_kind=RowKind.TIMELINE_SOFT_CUTS_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.TIMELINE_SOFT_CUTS),
        SectionNode(conditional=TIMELINE_SOFT_CUTS_ACTIVE),
    ),
)

TIMELINE_GLIDE_SECTION = SectionDef(
    header_kind=RowKind.TIMELINE_GLIDE_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.TIMELINE_GLIDE_UNIT),
        SectionNode(leaf_kind=RowKind.TIMELINE_GLIDE),
    ),
)

# Regions wipe, so with every visualizer in the split screen nothing here applies.
TIMELINE_CUTS_NOTICE_ROWS = ConditionalRowsDef(
    name="timeline_cuts_notice",
    predicate=lambda state, _desc: state.every_layer_in_split,
    children=(SectionNode(leaf_kind=RowKind.TIMELINE_CUTS_NOTICE),),
)

TIMELINE_CUTS_ROWS = ConditionalRowsDef(
    name="timeline_cuts",
    predicate=lambda state, _desc: not state.every_layer_in_split,
    children=(
        SectionNode(subsection=TIMELINE_HARD_CUTS_SECTION),
        SectionNode(subsection=TIMELINE_SOFT_CUTS_SECTION),
        SectionNode(subsection=TIMELINE_GLIDE_SECTION),
        SectionNode(commands=("timeline.set_visualizer_cuts",)),
    ),
)

TIMELINE_CUTS_SECTION = SectionDef(
    header_kind=RowKind.TIMELINE_CUTS_HEADER,
    context="global",
    children=(
        SectionNode(conditional=TIMELINE_CUTS_NOTICE_ROWS),
        SectionNode(conditional=TIMELINE_CUTS_ROWS),
    ),
)

def leaf_kinds_in_section(section: SectionDef) -> frozenset[RowKind]:
    kinds: set[RowKind] = set()
    for child in section.children:
        if child.leaf_kind is not None:
            kinds.add(child.leaf_kind)
        if child.subsection is not None:
            kinds |= leaf_kinds_in_section(child.subsection)
        if child.conditional is not None:
            kinds |= _leaf_kinds_in_nodes(child.conditional.children)
    return frozenset(kinds)


def _leaf_kinds_in_nodes(nodes: tuple[SectionNode, ...]) -> frozenset[RowKind]:
    kinds: set[RowKind] = set()
    for child in nodes:
        if child.leaf_kind is not None:
            kinds.add(child.leaf_kind)
        if child.subsection is not None:
            kinds |= leaf_kinds_in_section(child.subsection)
        if child.conditional is not None:
            kinds |= _leaf_kinds_in_nodes(child.conditional.children)
    return frozenset(kinds)


def kinds_in_section(section: SectionDef) -> frozenset[RowKind]:
    kinds: set[RowKind] = set()
    if section.header_kind is not None:
        kinds.add(section.header_kind)
    for child in section.children:
        if child.leaf_kind is not None:
            kinds.add(child.leaf_kind)
        if child.subsection is not None:
            kinds |= kinds_in_section(child.subsection)
        if child.conditional is not None:
            kinds |= _leaf_kinds_in_nodes(child.conditional.children)
    return frozenset(kinds)


# Change on picks the hold row: in bars on the bar grid, in seconds off it,
# none at markers.
TIMELINE_STEM_HOLD_BARS_ROW = ConditionalRowsDef(
    name="timeline_stem_hold_bars",
    predicate=lambda state, _desc: state.timeline.stem_hold_unit == "bars",
    children=(SectionNode(leaf_kind=RowKind.TIMELINE_STEM_HOLD_BARS),),
)

TIMELINE_STEM_HOLD_SEC_ROW = ConditionalRowsDef(
    name="timeline_stem_hold_sec",
    predicate=lambda state, _desc: state.timeline.stem_hold_unit == "seconds",
    children=(SectionNode(leaf_kind=RowKind.TIMELINE_STEM_HOLD_SEC),),
)

# Where the clips fall on every row that follows its stem.
TIMELINE_STEM_SECTION = SectionDef(
    header_kind=RowKind.TIMELINE_STEM_HEADER,
    context="global",
    children=(
        SectionNode(leaf_kind=RowKind.TIMELINE_STEM_SENSITIVITY),
        SectionNode(leaf_kind=RowKind.TIMELINE_STEM_SNAP),
        SectionNode(conditional=TIMELINE_STEM_HOLD_BARS_ROW),
        SectionNode(conditional=TIMELINE_STEM_HOLD_SEC_ROW),
    ),
)

TIMELINE_PAGE_SECTION = SectionDef(
    header_kind=None,
    context="global",
    children=(
        _general_section(
            RowKind.TIMELINE_LOCKED,
            RowKind.TIMELINE_PRESET_NAMES,
        ),
        SectionNode(subsection=TIMELINE_STEM_SECTION),
        SectionNode(
            commands=("timeline.generate", "timeline.fill_all_rows"),
        ),
    ),
)

_TEXT_LOOK_KINDS = frozenset().union(
    *(
        kinds_in_section(build("", has_clips=True))
        for build in (
            text_style_section,
            text_placement_section,
            text_animation_section,
        )
    )
)
TEXT_LAYER_SECTION_KINDS = (
    kinds_in_section(text_layer_section(""))
    | kinds_in_section(text_clip_section(""))
    | _TEXT_LOOK_KINDS
    | {
        RowKind.TEXT_CLIP_TEXT_HEADER,
        RowKind.TEXT_CLIP_TIMING_HEADER,
        RowKind.TEXT_LAYER_BODY_HEADER,
        RowKind.TEXT_LAYER_SPEED_HEADER,
        RowKind.TEXT_LAYER_CLIP,
        RowKind.TEXT_CLIP_PICK,
        RowKind.TEXT_LAYER_DELETE,
        RowKind.TEXT_CLIP_ADD,
        RowKind.TEXT_CLIP_PICK_ALL,
        RowKind.TEXT_CLIP_FILL,
        RowKind.TEXT_CLIP_DELETE,
    }
)
# The rows that change a text clip, which the timeline's lock holds too. The
# pages' own headings and the rows that pick clips change none.
TEXT_CLIP_EDIT_KINDS = (
    _TEXT_LOOK_KINDS
    - {
        RowKind.TEXT_LAYER_STYLE_HEADER,
        RowKind.TEXT_LAYER_PLACEMENT_HEADER,
        RowKind.TEXT_LAYER_ANIMATION_HEADER,
    }
    | {
        RowKind.TEXT_CLIP_TITLE,
        RowKind.TEXT_CLIP_BODY,
        RowKind.TEXT_CLIP_START,
        RowKind.TEXT_CLIP_END,
        RowKind.TEXT_CLIP_ADD,
        RowKind.TEXT_CLIP_FILL,
        RowKind.TEXT_CLIP_DELETE,
    }
)
POST_FX_SECTION_KINDS = kinds_in_section(POST_FX_SECTION) | kinds_in_section(
    POST_FX_PAGE_SECTION
)
POST_FX_FADE_KINDS = kinds_in_section(POST_FX_FADE_SECTION)
POST_FX_BLOOM_KINDS = kinds_in_section(POST_FX_BLOOM_SECTION)
POST_FX_MIRROR_KINDS = kinds_in_section(POST_FX_MIRROR_SECTION)
POST_FX_COLOUR_KINDS = kinds_in_section(POST_FX_COLOUR_SECTION)
WASHOUT_GUARDS_KINDS = kinds_in_section(WASHOUT_GUARDS_SECTION)
# What the Mixer's lock covers, with its cards (``row_spec.row_lock_section``).
MIXER_SECTION_KINDS = kinds_in_section(MIXER_SECTION) | WASHOUT_GUARDS_KINDS
SPLIT_SCREEN_KINDS = kinds_in_section(SPLIT_SCREEN_SECTION) | kinds_in_section(
    SPLIT_SCREEN_ANIMATION_SECTION
)
TIMELINE_SECTION_KINDS = frozenset(
    {
        RowKind.TIMELINE_HEADER,
        RowKind.TIMELINE_LOCKED,
        RowKind.TIMELINE_PRESET_NAMES,
        RowKind.TIMELINE_STEM_HEADER,
        RowKind.TIMELINE_STEM_SENSITIVITY,
        RowKind.TIMELINE_STEM_SNAP,
        RowKind.TIMELINE_STEM_HOLD_BARS,
        RowKind.TIMELINE_STEM_HOLD_SEC,
        RowKind.SONG_MARKERS_HEADER,
        RowKind.SONG_MARKER_ITEM,
        RowKind.TIMELINE_GENERATE,
        RowKind.TIMELINE_FILL_ALL_ROWS,
        RowKind.TIMELINE_ROW_ON_SCREEN,
        RowKind.TIMELINE_ROW_CLIPS,
        RowKind.TIMELINE_ROW_FOLLOW,
        RowKind.TIMELINE_ROW_WHOLE_SONG,
        RowKind.TIMELINE_ROW_CLEAR,
        RowKind.TIMELINE_BEAT_BAR_GRID_HEADER,
        RowKind.TIMELINE_BAR_GRID,
        RowKind.TIMELINE_PLACEMENT_SNAP,
        RowKind.TIMELINE_MARKER_SNAP,
        RowKind.TIMELINE_MARKERS_MOVE_CLIPS,
        RowKind.TIMELINE_BAR_PHASE,
        RowKind.TIMELINE_BAR_PHASE_MOVES,
        RowKind.TIMELINE_BAR_PHASE_OFF_GRID,
        RowKind.TIMELINE_SNAP_CLIPS,
        RowKind.TIMELINE_SNAP_SONG_MARKERS,
        RowKind.TIMELINE_CUTS_HEADER,
        RowKind.TIMELINE_HARD_CUTS,
        RowKind.TIMELINE_HARD_CUT_FADE_UNIT,
        RowKind.TIMELINE_HARD_CUT_FADE_IN,
        RowKind.TIMELINE_HARD_CUT_FADE_OUT,
        RowKind.TIMELINE_HARD_CUT_CROSSFADE,
        RowKind.TIMELINE_SOFT_CUTS,
        RowKind.TIMELINE_SOFT_CUT_FADE_UNIT,
        RowKind.TIMELINE_SOFT_CUT_FADE_IN,
        RowKind.TIMELINE_SOFT_CUT_FADE_OUT,
        RowKind.TIMELINE_SOFT_CUT_CROSSFADE,
        RowKind.TIMELINE_GLIDE_UNIT,
        RowKind.TIMELINE_GLIDE,
        RowKind.TIMELINE_SET_VISUALIZER_CUTS,
        RowKind.TIMELINE_CLIP_START,
        RowKind.TIMELINE_CLIP_END,
        RowKind.TIMELINE_CLIP_OPACITY,
        RowKind.TIMELINE_CLIP_BLEND,
        RowKind.TIMELINE_CLIP_CUT_IN,
        RowKind.TIMELINE_CLIP_CUT_OUT,
        RowKind.TIMELINE_CLIP_PRESET,
        RowKind.TIMELINE_CLIP_STARTS,
    }
)

# The on screen now line, on each page that has one.
ON_SCREEN_KINDS = frozenset(
    {
        RowKind.TRACK_ON_SCREEN,
        RowKind.TEXT_LAYER_ON_SCREEN,
        RowKind.TIMELINE_ROW_ON_SCREEN,
    }
)

# On/off, solo, and lock rows of a root, layer, or text layer page. They stay readable while their block is off, since they turn it back on.
SECTION_SWITCH_KINDS = frozenset(
    {
        RowKind.TRACK_ENABLED,
        RowKind.TRACK_SOLO,
        RowKind.TRACK_LOCKED,
        RowKind.TEXT_LAYER_ENABLED,
        RowKind.TEXT_LAYER_LOCKED,
        RowKind.TEXT_LAYER_HOLD,
        RowKind.POST_FX_LOCKED,
        RowKind.SPLIT_SCREEN_ENABLED,
        RowKind.SPLIT_SCREEN_LOCKED,
        RowKind.TIMELINE_LOCKED,
    }
)
