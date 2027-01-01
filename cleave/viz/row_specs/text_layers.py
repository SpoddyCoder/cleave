"""Row specs for the text layers: their list, their pages, and their clips."""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator, Sequence
from typing import TYPE_CHECKING, Any

from cleave.config_schema.descriptors import rgb_to_hex
from cleave.config_schema.text_layers import (
    TEXT_ALIGNS,
    TEXT_ANIMATION_DURATION_MIN,
    TEXT_ANIMATION_EASINGS,
    TEXT_ANIMATION_EASING_HELP_ENTRIES,
    TEXT_ANIMATION_TYPES,
    TEXT_ANIMATION_TYPE_HELP_ENTRIES,
    TEXT_SLIDE_DIRECTIONS,
    TEXT_SLIDE_DIRECTION_HELP_ENTRIES,
)
from cleave.layer_names import LAYER_NAME_MAX
from cleave.layer_order import text_layer_id_of
from cleave.placement import (
    CARD_SCALE_MAX,
    CARD_SCALE_MIN,
    CARD_WRAP_WIDTH_MAX,
    CARD_WRAP_WIDTH_MIN,
    card_wrap_width,
)
from cleave.song_markers import format_marker_time
from cleave.text_layers import TextClip
from cleave.timeline import ClipEdge
from cleave.viz.fonts import text_font_display, text_system_fonts
from cleave.viz.inline_edit import ColourTarget
from cleave.viz.numeric_entry import Limits, NumericEntry, format_entry_number
from cleave.viz.row_kinds import RowAffordance, RowDescriptor, RowKind
from cleave.viz.row_spec import (
    FieldMutator,
    FitStrategy,
    RowChoice,
    RowPresentStyle,
    RowSpec,
)
from cleave.viz.row_specs.common import (
    CLIP_EDGE_HELP_ENTRIES,
    bool_choice,
    clip_step_time,
    colour_edit_action,
    lock_text,
    on_off_text,
    on_screen_row_spec,
    post_fx_side_row_spec,
    options_choice,
)
from cleave.viz.strip_rows import row_locked
from cleave.viz.text_items import (
    TextClipGroup,
    blank_text_clip,
    blank_text_layer,
    clip_words,
    find_text_layer,
    look_value,
)
from cleave.viz.text_layer_controls import (
    TextColourPick,
    TextLayerControls,
    clip_title_error,
)
from cleave.viz.tuning_view_state import MIXED_VALUE, TextLayerBlock, TuningViewState

if TYPE_CHECKING:
    from cleave.viz.controls import TuningControls


def _block(state: TuningViewState, desc: RowDescriptor) -> TextLayerBlock:
    assert desc.text_layer is not None
    return state.text.text_layer(desc.text_layer)


def _controls(controls: TuningControls, desc: RowDescriptor) -> TextLayerControls:
    layer_id = text_layer_id_of(desc.text_layer)
    assert layer_id is not None
    return controls.text_layers.layer(layer_id)


def _edit_name(controls: TuningControls, desc: RowDescriptor) -> None:
    layer_id = text_layer_id_of(desc.text_layer)
    assert layer_id is not None
    layer = find_text_layer(controls.session.text, layer_id)
    if layer is not None:
        controls.inline_edit.begin_text(
            desc,
            layer.name,
            lambda name: controls.text_layers.rename(layer_id, name),
            max_length=LAYER_NAME_MAX,
        )


def _format_clip_title(state: TuningViewState, desc: RowDescriptor) -> str:
    clip = _block(state, desc).clip
    return "" if clip is None else " ".join(clip.title.split())


def _edit_clip_title(controls: TuningControls, desc: RowDescriptor) -> None:
    layer = _controls(controls, desc)
    clip = layer.clip()
    if clip is not None:
        controls.inline_edit.begin_text(
            desc,
            clip.title,
            lambda title: layer.set_clip_title(clip, title),
            validate=lambda title: clip_title_error(clip, title),
        )


Text = Callable[[TuningViewState, RowDescriptor], str]


def _shown(field: str, display: Callable[[Any], str] = str) -> Text:
    """How the row for *field* of the look shows it."""

    def text(state: TuningViewState, desc: RowDescriptor) -> str:
        if _mixed(field)(state, desc):
            return MIXED_VALUE
        return display(look_value(_block(state, desc).runtime, field))

    return text


def _mixed(field: str) -> Callable[[TuningViewState, RowDescriptor], bool]:
    """Whether the selected clips differ in *field* of their looks."""

    def mixed(state: TuningViewState, desc: RowDescriptor) -> bool:
        group = _block(state, desc).group
        return group is not None and group.mixed(field)

    return mixed


def _px(value: int) -> str:
    return f"{value}px"


def _colour_text(colour: tuple[int, int, int] | None) -> str:
    return "none" if colour is None else rgb_to_hex(colour)


def _colour_target(
    field: str, *, optional: bool = False
) -> Callable[[TuningControls, RowDescriptor], ColourTarget]:
    def target(controls: TuningControls, desc: RowDescriptor) -> ColourTarget:
        layer = _controls(controls, desc)
        pick = TextColourPick(layer, field)
        return ColourTarget(
            current=look_value(layer.look(), field),
            apply=pick.apply,
            optional=optional,
            done=pick.done,
            restore=pick.restore,
            mixed=lambda: layer.mixed(field),
        )

    return target


def _colour_action(
    field: str, *, optional: bool = False
) -> Callable[[TuningControls, RowDescriptor], None]:
    return colour_edit_action(_colour_target(field, optional=optional))


def _number_step(field: str, small: float = 1, large: float = 10) -> FieldMutator:
    """Left/Right move *field* of each clip's look by the same amount."""

    def step(
        controls: TuningControls, desc: RowDescriptor, forward: bool, fast: bool
    ) -> None:
        delta = large if fast else small
        _controls(controls, desc).step_number(field, delta if forward else -delta)

    return step


def _option_step(field: str) -> FieldMutator:
    def step(
        controls: TuningControls, desc: RowDescriptor, forward: bool, _large: bool
    ) -> None:
        _controls(controls, desc).step_option(field, 1 if forward else -1)

    return step


def _option_choice(
    field: str, options: Callable[[], Sequence[str]] | Sequence[str]
) -> RowChoice:
    def jump(controls: TuningControls, desc: RowDescriptor, delta: int) -> None:
        _controls(controls, desc).step_option(field, delta)

    return options_choice(
        options,
        lambda s, d: look_value(_block(s, d).runtime, field),
        jump=jump,
        mixed=_mixed(field),
    )


def _format_enabled(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return on_off_text(_block(state, desc).layer.enabled)


def _apply_enabled(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    _controls(controls, desc).set_enabled(forward)


def _toggle_enabled(
    controls: TuningControls, desc: RowDescriptor
) -> None:
    layer = _controls(controls, desc)
    layer.set_enabled(not layer.enabled)


def _format_locked(state: TuningViewState, desc: RowDescriptor) -> str:
    return lock_text(_block(state, desc).layer.locked)


def _apply_locked(
    controls: TuningControls, desc: RowDescriptor, forward: bool, _large: bool
) -> None:
    key = desc.text_layer or ""
    if row_locked(controls.session, key) != forward:
        controls.toggle_text_layer_locked(key)


def _entry(
    field: str,
    *,
    minimum: float,
    maximum: float | None = None,
    unit: str = "px",
    decimals: int = 0,
) -> NumericEntry:
    """A number of the look, typed to give it to every clip the page edits."""
    return NumericEntry(
        read=lambda c, d: float(look_value(_controls(c, d).look(), field)),
        write=lambda c, d, v: _controls(c, d).set_number(field, v),
        minimum=minimum,
        maximum=maximum,
        decimals=decimals,
        unit=unit,
        mixed=lambda c, d: _controls(c, d).mixed(field),
    )


def _wraps(state: TuningViewState, desc: RowDescriptor) -> bool:
    return _block(state, desc).runtime.placement.wrap


def _wraps_mixed(state: TuningViewState, desc: RowDescriptor) -> bool:
    group = _block(state, desc).group
    return group is not None and group.mixed_wrap


def _any_wraps(state: TuningViewState, desc: RowDescriptor) -> bool:
    group = _block(state, desc).group
    return group is not None and group.wraps


def _jump_wrap(controls: TuningControls, desc: RowDescriptor, delta: int) -> None:
    layer = _controls(controls, desc)
    layer.set_wrap(layer.look().placement.wrap if delta == 0 else delta > 0)


def _percent(share: float) -> str:
    return f"{format_entry_number(share * 100.0, 1)}%"


def _placement_shares(
    group: TextClipGroup | None, field: str, width: int, height: int
) -> Iterator[float]:
    """*field* of each clip's place: the one on show first, and for the wrap
    width only the clips that wrap, if any does."""
    if group is None:
        blank = blank_text_clip()
        layer = blank_text_layer("blank")
        group = TextClipGroup(blank, ((layer, blank),), math.inf)
    boxes = zip(group.clips, group.boxes(width, height), strict=True)
    for (_, clip), box in sorted(boxes, key=lambda item: item[0][1] is not group.lead):
        placement = clip.look.placement
        if field in ("x", "y"):
            yield getattr(box, field)
        elif field == "scale":
            yield placement.scale
        elif placement.wrap or not group.wraps:
            yield card_wrap_width(placement, box.width)


LookRows = tuple[Text, FieldMutator, NumericEntry]


def _placement_rows(field: str, minimum: float, maximum: float) -> LookRows:
    """How the row for *field* of a clip's place shows, steps, and types it, in
    percent. The limits are shares."""

    def display(state: TuningViewState, desc: RowDescriptor) -> str:
        shares = _placement_shares(
            _block(state, desc).group, field, state.project.width, state.project.height
        )
        first = _percent(next(shares))
        if any(_percent(share) != first for share in shares):
            return MIXED_VALUE
        return first

    def shares_now(controls: TuningControls, desc: RowDescriptor) -> list[float]:
        resolution = controls.session.project.resolution
        group = _controls(controls, desc).group()
        return list(
            _placement_shares(group, field, resolution.width, resolution.height)
        )

    entry = NumericEntry(
        read=lambda c, d: shares_now(c, d)[0] * 100.0,
        write=lambda c, d, pct: _controls(c, d).set_number(field, pct / 100.0),
        minimum=minimum * 100.0,
        maximum=maximum * 100.0,
        decimals=1,
        unit="%",
        mixed=lambda c, d: len({_percent(share) for share in shares_now(c, d)}) > 1,
    )
    return display, _number_step(field, 0.01, 0.1), entry


# The middle of the text, as a layer's x and y are the middle of its box.
_FORMAT_X, _APPLY_X, _X_ENTRY = _placement_rows("x", 0.0, 1.0)
_FORMAT_Y, _APPLY_Y, _Y_ENTRY = _placement_rows("y", 0.0, 1.0)
_FORMAT_SCALE, _APPLY_SCALE, _SCALE_ENTRY = _placement_rows(
    "scale", CARD_SCALE_MIN, CARD_SCALE_MAX
)
# The width wrap uses, or would once on.
_FORMAT_WRAP_WIDTH, _APPLY_WRAP_WIDTH, _WRAP_WIDTH_ENTRY = _placement_rows(
    "wrap_width", CARD_WRAP_WIDTH_MIN, CARD_WRAP_WIDTH_MAX
)

_TITLE_FONT_SIZE_ENTRY = _entry("title_font_size", minimum=1)
_TITLE_MARGIN_BOTTOM_ENTRY = _entry("title_margin_bottom", minimum=0)
_BODY_FONT_SIZE_ENTRY = _entry("body_font_size", minimum=1)
_OPACITY_ENTRY = _entry("opacity_pct", minimum=0, maximum=100, unit="%")
_BACKGROUND_PADDING_ENTRY = _entry("background_padding", minimum=0)
_BORDER_WIDTH_ENTRY = _entry("border_width", minimum=0)
_ANIMATION_DURATION_ENTRY = _entry(
    "duration", minimum=TEXT_ANIMATION_DURATION_MIN, unit="s", decimals=2
)


def _format_clip_body(state: TuningViewState, desc: RowDescriptor) -> str:
    clip = _block(state, desc).clip
    return "" if clip is None else " ".join(clip.body.split())


def _clip_at(state: TuningViewState, desc: RowDescriptor) -> TextClip | None:
    """The clip a row of the layer's list is for. None once it has gone."""
    clips = _block(state, desc).layer.clips
    index = desc.clip_index
    return clips[index] if index is not None and index < len(clips) else None


def _list_clip_label(state: TuningViewState, desc: RowDescriptor) -> str:
    clip = _clip_at(state, desc)
    start = "" if clip is None else format_marker_time(clip.start)
    return f"{(desc.clip_index or 0) + 1}  {start}"


def _list_clip_words(state: TuningViewState, desc: RowDescriptor) -> str:
    clip = _clip_at(state, desc)
    return "" if clip is None else clip_words(clip)


def _open_list_clip(controls: TuningControls, desc: RowDescriptor) -> None:
    controls.open_text_clip(desc.text_layer or "", desc.clip_index or 0)


def _pick_label(_state: TuningViewState, desc: RowDescriptor) -> str:
    return str((desc.clip_index or 0) + 1)


def _format_picked(state: TuningViewState, desc: RowDescriptor) -> str:
    """Whether the page changes this clip."""
    clip, group = _clip_at(state, desc), _block(state, desc).group
    if clip is None or group is None:
        return "off"
    return "on" if (desc.text_layer, clip.start) in group.keys else "off"


def _pick_tooltip(state: TuningViewState, desc: RowDescriptor) -> str:
    clip = _clip_at(state, desc)
    return "" if clip is None else f"{format_marker_time(clip.start)}  {clip_words(clip)}"


def _toggle_pick(controls: TuningControls, desc: RowDescriptor) -> None:
    controls.pick_text_clips(desc.text_layer or "", desc.clip_index or 0)


def _format_all_picked(state: TuningViewState, desc: RowDescriptor) -> str:
    """Whether the page changes every clip on the layer."""
    block = _block(state, desc)
    keys = () if block.group is None else block.group.keys
    return on_off_text(
        all((desc.text_layer, clip.start) in keys for clip in block.layer.clips)
    )


def _pick_all_tooltip(state: TuningViewState, desc: RowDescriptor) -> str:
    return f"All {len(_block(state, desc).layer.clips)} clips"


def _edit_clip_text(controls: TuningControls, desc: RowDescriptor) -> None:
    layer_id = text_layer_id_of(desc.text_layer)
    assert layer_id is not None
    controls.text_layers.prompt_clip_text(layer_id)


def _format_edge(edge: ClipEdge, state: TuningViewState, desc: RowDescriptor) -> str:
    clip = _block(state, desc).clip
    if clip is None:
        return "-"
    return format_marker_time(clip.start if edge == "start" else clip.end)


def _edge_step(edge: ClipEdge) -> FieldMutator:
    def step(
        controls: TuningControls, desc: RowDescriptor, forward: bool, large: bool
    ) -> None:
        _controls(controls, desc).step_edge(edge, forward=forward, large=large)

    return step


def _edge_entry(edge: ClipEdge) -> NumericEntry:
    """The clip's start or end, typed as M:SS.cc or seconds."""

    def limits(controls: TuningControls, desc: RowDescriptor) -> Limits:
        return _controls(controls, desc).trim_limits(edge) or (None, None)

    return NumericEntry(
        read=lambda c, d: _controls(c, d).edge(edge),
        write=lambda c, d, value: _controls(c, d).trim_to(edge, value),
        decimals=2,
        unit="s",
        clock=True,
        limits=limits,
    )


def _toggle_hold(controls: TuningControls, _desc: RowDescriptor) -> None:
    controls.text_layers.toggle_hold()


_CLIP_ON_SHOW_HELP = (
    "Opened from the text layer, this page selects and changes every clip on it. Opened from a clip, it changes that clip, or all the clips selected on the timeline strip, on any text layer. The ticked buttons beside Clips, above the tabs, say which, and you can turn clips on and off there.",
    "With several selected, a setting they do not share reads mixed. Changing it changes only that setting, on all of them: a number you step moves each by the same amount, and one you type, or a choice, goes to every clip.",
)

SPECS: dict[RowKind, RowSpec] = {
    RowKind.TEXT_LAYER_DELETE: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Delete text layer…",
        present_style=RowPresentStyle.FULL_LINE,
        apply_action=lambda c, d: c.text_layers.prompt_delete(
            text_layer_id_of(d.text_layer) or ""
        ),
        fit_strategy=FitStrategy.NONE,
        help_title="Delete Text Layer",
        help_entries=(("Enter", "delete this text layer"),),
        help_description=("Removes this text layer and all its clips, once you confirm. Undo brings it back.",),
        parent_group="text_layer",
        blocked_by_section_lock=True,
    ),
    RowKind.TEXT_LAYER_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Text",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Text Layer",
        help_entries=(("E", "enable/disable"), ("L", "lock/unlock")),
        help_description=(
            "Words on the picture, in one or more clips. This page has the layer's own settings and a list of its clips; open one to change it alone. The Style, Placement, and Animation pages beside this one change every clip on the layer at once, so every button beside Clips is ticked. Turn some off to go to the pages of the rest. A layer higher in the list draws in front of those below it, whether it is text or a visualizer.",
            "Add a clip for more words. It starts in the look and place of the clip before it, and can then have its own. Add a text layer for words on screen at the same time as others.",
            "Drag the row to reorder it, past visualizers and the Post-FX line too. Right-click it to rename, duplicate, or delete it. A name is optional: a layer without one shows how many clips it holds.",
        ),
        toggle_enabled=_toggle_enabled,
        toggle_hold_text=_toggle_hold,
        parent_group="text_layer",
    ),
    RowKind.TEXT_LAYER_LOCKED: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="lock",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_locked,
        apply_horizontal=_apply_locked,
        choice=bool_choice(lambda s, d: _block(s, d).layer.locked, lock_text),
        help_title="Text Layer Lock",
        help_description=(
            "Protects this text layer from accidental edits: its settings, its clips and their looks, its place in the order, and deleting it. The Timeline lock holds its clips and their looks too.",
        ),
        parent_group="text_layer",
        blocked_by_section_lock=False,
    ),
    RowKind.TEXT_LAYER_NAME: RowSpec(
        affordance=RowAffordance.VALUE_TEXT,
        panel_label="layer name",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=lambda s, d: " ".join(_block(s, d).layer.name.split()),
        optional=True,
        apply_action=_edit_name,
        help_title="Text Layer Name",
        help_entries=(("Enter", "edit the name"),),
        help_description=(
            f"What this layer is called in the editor, in up to {LAYER_NAME_MAX} characters. It never shows on the video; for words that do, use the clip's title. With no name, the layer goes by how many clips it holds.",
        ),
        parent_group="text_layer",
        blocked_by_section_lock=True,
    ),
    RowKind.TEXT_LAYER_HOLD: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="hold all text",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=lambda s, _d: on_off_text(s.text.hold),
        apply_horizontal=lambda c, _d, forward, _large: (
            c.text_layers.set_hold(forward)
        ),
        choice=bool_choice(lambda s, _d: s.text.hold),
        available=lambda s, _d: s.text.can_hold,
        help_title="Hold Text On Screen",
        help_description=(
            "Keeps every text layer that is on in view, wherever the playhead is, so you can style them without seeking. This is one switch for all of them, also under View > Hold text on screen.",
            "It changes only the preview. It is not saved or rendered, and locks do not stop it.",
        ),
        parent_group="text_layer",
        blocked_by_section_lock=False,
    ),
    RowKind.TEXT_CLIP_TEXT_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Text",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Clip Text",
        help_description=(
            "What this clip says: a title, a body, or both. Left out while several clips are selected, since these belong to one.",
        ),
        parent_group="text_layer",
    ),
    RowKind.TEXT_CLIP_TIMING_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Timing",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Clip Timing",
        help_description=(
            "When this clip is on screen. Left out while several clips are selected, since these belong to one.",
        ),
        parent_group="text_layer",
    ),
    RowKind.TEXT_CLIP_PAGE_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Clip",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Text Clip",
        help_entries=(("E", "enable/disable the layer"), ("L", "lock/unlock the layer")),
        help_description=(
            "One clip of a text layer: its title, its body, and when they are on screen. The Style, Placement, and Animation pages beside this one have how it looks. Nothing here changes the other clips.",
            "This is the clip selected on the timeline strip, or else the one at the playhead or nearest it. With several selected, the pages are for all of them.",
            "The layer's name in the title goes back to the layer and its list of clips.",
        ),
        toggle_enabled=_toggle_enabled,
        toggle_hold_text=_toggle_hold,
        parent_group="text_layer",
    ),
    RowKind.TEXT_LAYER_CLIPS_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Clips",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Clips",
        help_description=(
            "Every clip on this text layer, in the order they play. Open one to change its text, timing, and look.",
        ),
        parent_group="text_layer",
    ),
    RowKind.TEXT_LAYER_CLIP: RowSpec(
        affordance=RowAffordance.DISPLAY,
        panel_label="",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_label=_list_clip_label,
        format_value=_list_clip_words,
        tooltip=_list_clip_words,
        apply_action=_open_list_clip,
        help_title="Clip",
        help_entries=(("Enter", "open the clip"),),
        help_description=(
            "When this clip starts, and its words. Click it to select it and open its own pages.",
        ),
        parent_group="text_layer",
        # Opening a clip changes nothing.
        blocked_by_section_lock=False,
    ),
    RowKind.TEXT_CLIP_PICK: RowSpec(
        affordance=RowAffordance.DISPLAY,
        panel_label="",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_label=_pick_label,
        format_value=_format_picked,
        tooltip=_pick_tooltip,
        apply_action=_toggle_pick,
        # Selecting clips changes nothing.
        blocked_by_section_lock=False,
        help_title="Select Clips",
        help_entries=(
            ("Left/Right", "previous/next clip"),
            ("Enter", "select or deselect the clip"),
        ),
        help_description=(
            "One button for each clip on this text layer, in the order they play. The ticked ones are selected, and take every change to style, placement, and animation. At least one always is.",
            "Click a number to select that clip alone, or a tick box to add its clip or take it out.",
            "Point at a button to see when its clip starts, and its words. The timeline strip outlines the same clips.",
        ),
        parent_group="text_layer",
    ),
    RowKind.TEXT_CLIP_SEVERAL_NOTE: RowSpec(
        affordance=RowAffordance.DISPLAY,
        panel_label="Select one clip to edit its text and timing",
        present_style=RowPresentStyle.FULL_LINE,
        parent_group="text_layer",
        navigable=False,
    ),
    RowKind.TEXT_CLIP_ADD: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Add clip…",
        present_style=RowPresentStyle.FULL_LINE,
        fit_strategy=FitStrategy.NONE,
        help_title="Add Clip",
        help_entries=(("Enter", "add a clip to this text layer"),),
        help_description=(
            "Adds more words to this text layer, in the look and place of the clip before. The clip starts at the playhead, or in the next gap when another clip is there, with a dialog open for its title, body, or both.",
            "You can also double-click a gap in the layer's row on the timeline strip.",
        ),
        parent_group="text_layer",
        blocked_by_section_lock=True,
    ),
    RowKind.TEXT_CLIP_PICK_ALL: RowSpec(
        affordance=RowAffordance.DISPLAY,
        panel_label="All",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_all_picked,
        tooltip=_pick_all_tooltip,
        apply_action=lambda c, d: c.pick_text_clips(d.text_layer or "", None),
        help_title="Select All Clips",
        help_entries=(
            ("Left/Right", "previous/next clip"),
            ("Enter", "select every clip, or one again"),
        ),
        help_description=(
            "Selects every clip on this text layer, so the next change to how they look, where they sit, or how they move applies to them all. While it is ticked, it goes back to one clip.",
            "To pick only some, use the numbered buttons, or Ctrl+click or Shift+click clips on the timeline strip. Ctrl+A there selects the clips on every text layer.",
        ),
        parent_group="text_layer",
        # Selecting clips changes nothing.
        blocked_by_section_lock=False,
    ),
    RowKind.TEXT_CLIP_FILL: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Fill with lyrics…",
        present_style=RowPresentStyle.FULL_LINE,
        fit_strategy=FitStrategy.NONE,
        help_title="Fill With Lyrics",
        help_entries=(("Enter", "type or paste the lines"),),
        help_description=(
            "Turns this clip into a run of clips, one for each line you type or paste. Make the clip as long as the verse first: the lines share its time equally, at least 1 second each, and keep its look and place.",
            "The box starts with the clip's own body, so a clip that already holds several lines can be split as it is.",
        ),
        parent_group="text_layer",
        blocked_by_section_lock=True,
    ),
    RowKind.TEXT_CLIP_DELETE: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Delete clip…",
        present_style=RowPresentStyle.FULL_LINE,
        fit_strategy=FitStrategy.NONE,
        help_title="Delete Clip",
        help_entries=(("Enter", "delete this clip"),),
        help_description=("Removes the clip shown on this page, or every selected clip, once you confirm. The other clips stay where they are.",),
        parent_group="text_layer",
        blocked_by_section_lock=True,
    ),
    RowKind.TEXT_LAYER_STYLE_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Style",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Text Style",
        help_description=(
            "How the title and body look, and the panel and border behind them.",
            *_CLIP_ON_SHOW_HELP,
        ),
        toggle_enabled=_toggle_enabled,
        toggle_hold_text=_toggle_hold,
        parent_group="text_layer",
    ),
    RowKind.TEXT_LAYER_PLACEMENT_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Placement",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Text Placement",
        help_description=(
            "Where the text sits on the frame, how big it is, and where its lines break.",
            *_CLIP_ON_SHOW_HELP,
        ),
        toggle_enabled=_toggle_enabled,
        toggle_hold_text=_toggle_hold,
        parent_group="text_layer",
    ),
    RowKind.TEXT_LAYER_ANIMATION_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Animation",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Text Animation",
        help_description=(
            "How the text comes on screen and goes off again.",
            *_CLIP_ON_SHOW_HELP,
        ),
        toggle_enabled=_toggle_enabled,
        toggle_hold_text=_toggle_hold,
        parent_group="text_layer",
    ),
    RowKind.TEXT_CLIP_BODY: RowSpec(
        affordance=RowAffordance.VALUE_TEXT,
        panel_label="body",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_clip_body,
        optional=True,
        apply_action=_edit_clip_text,
        help_title="Clip Body",
        help_entries=(("Enter", "edit the body and title"),),
        help_description=("The clip's main text, which can span several lines, under its title. Left empty, the clip shows only its title. A clip needs a title, a body, or both.",),
        parent_group="text_layer",
        blocked_by_section_lock=True,
    ),
    RowKind.TEXT_CLIP_START: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="start",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=lambda s, d: _format_edge("start", s, d),
        apply_horizontal=_edge_step("start"),
        numeric=_edge_entry("start"),
        step_time=clip_step_time,
        help_title="Clip Start",
        help_entries=CLIP_EDGE_HELP_ENTRIES,
        help_description=(
            "When the words come on, including their animation. Steps follow Placement Snap.",
        ),
        repeatable=True,
        parent_group="text_layer",
    ),
    RowKind.TEXT_CLIP_END: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="end",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=lambda s, d: _format_edge("end", s, d),
        apply_horizontal=_edge_step("end"),
        numeric=_edge_entry("end"),
        step_time=clip_step_time,
        help_title="Clip End",
        help_entries=CLIP_EDGE_HELP_ENTRIES,
        help_description=(
            "When the words are gone, animation included. Steps follow Placement Snap.",
        ),
        repeatable=True,
        parent_group="text_layer",
    ),
    RowKind.TEXT_LAYER_BODY_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Body",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Body Style",
        help_description=(
            "The typeface, size, and colour of the body, and how lines line up. These settings show while a clip you are editing has a body, and are kept when it has none.",
            "The body itself is set on the clip's own page.",
        ),
        parent_group="text_layer",
    ),
    RowKind.TEXT_LAYER_ALIGN: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="align",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_shown("align"),
        apply_horizontal=_option_step("align"),
        choice=_option_choice("align", TEXT_ALIGNS),
        help_title="Align",
        help_description=(
            "How lines of different lengths, the title's too, line up with each other: by their left ends, their middles, or their right ends.",
        ),
        repeatable=True,
        parent_group="text_layer_body",
    ),
    RowKind.TEXT_CLIP_TITLE: RowSpec(
        affordance=RowAffordance.VALUE_TEXT,
        panel_label="title",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_clip_title,
        optional=True,
        apply_action=_edit_clip_title,
        help_title="Clip Title",
        help_entries=(("Enter", "edit the title"),),
        help_description=("The clip's title, above its body. Left empty, the clip shows only its body. A clip needs a title, a body, or both.",),
        parent_group="text_layer",
        blocked_by_section_lock=True,
    ),
    RowKind.TEXT_LAYER_ENABLED: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="enabled",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_enabled,
        apply_horizontal=_apply_enabled,
        choice=bool_choice(lambda s, d: _block(s, d).layer.enabled),
        help_title="Text Layer Enabled",
        help_description=(
            "Shows or hides every clip of this text layer in playback and renders.",
        ),
        parent_group="text_layer",
        blocked_by_section_lock=True,
    ),
    RowKind.TEXT_LAYER_ON_SCREEN: on_screen_row_spec(
        lambda s, d: _block(s, d).on_screen, parent_group="text_layer"
    ),
    RowKind.TEXT_LAYER_POST_FX: post_fx_side_row_spec(parent_group="text_layer"),
    RowKind.TEXT_LAYER_TRANSITION_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Transition",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Text Transition",
        help_description=(
            "How the clip comes on and goes off again.",
        ),
        parent_group="text_layer",
    ),
    RowKind.TEXT_LAYER_SPEED_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Speed",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Transition Speed",
        help_description=(
            "How long the transition takes, and how it speeds up and slows down. These settings show while a clip you are editing has a transition.",
        ),
        parent_group="text_layer",
    ),
    RowKind.TEXT_LAYER_ANIMATION_TYPE: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="type",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_shown("type"),
        apply_horizontal=_option_step("type"),
        choice=_option_choice("type", TEXT_ANIMATION_TYPES),
        help_title="Animation Type",
        help_entries=(("Left/Right", "choose type"),),
        help_description=(
            "The transition used to bring the text on and take it off.",
        ),
        help_mode_entries=TEXT_ANIMATION_TYPE_HELP_ENTRIES,
        repeatable=True,
        parent_group="text_layer_animation",
    ),
    RowKind.TEXT_LAYER_ANIMATION_SLIDE_DIRECTION: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="slide direction",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_shown("slide_direction"),
        apply_horizontal=_option_step("slide_direction"),
        choice=_option_choice("slide_direction", TEXT_SLIDE_DIRECTIONS),
        help_title="Slide Direction",
        help_entries=(("Left/Right", "choose direction"),),
        help_description=(
            "The edge the text slides in from. It exits the same way.",
        ),
        help_mode_entries=TEXT_SLIDE_DIRECTION_HELP_ENTRIES,
        repeatable=True,
        parent_group="text_layer_animation",
    ),
    RowKind.TEXT_LAYER_ANIMATION_DURATION: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="duration",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_shown("duration", lambda sec: f"{sec:.2f}s"),
        apply_horizontal=_number_step("duration", 0.05, 0.25),
        numeric=_ANIMATION_DURATION_ENTRY,
        help_title="Animation Duration",
        help_description=(
            "How long the text takes to come on, and again to go off, in seconds. In a cascade each part takes this long. Longer than half its time on screen is shortened to fit.",
        ),
        repeatable=True,
        parent_group="text_layer_animation",
    ),
    RowKind.TEXT_LAYER_ANIMATION_EASING: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="easing",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_shown("easing"),
        apply_horizontal=_option_step("easing"),
        choice=_option_choice("easing", TEXT_ANIMATION_EASINGS),
        help_title="Animation Easing",
        help_entries=(("Left/Right", "choose easing"),),
        help_description=(
            "How the animation speeds up and slows down. In a cascade the title's background always overshoots a little.",
        ),
        help_mode_entries=TEXT_ANIMATION_EASING_HELP_ENTRIES,
        repeatable=True,
        parent_group="text_layer_animation",
    ),
    RowKind.TEXT_LAYER_PLACEMENT_BOX_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Placement",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Text Position And Size",
        help_description=(
            "Where the text sits on the frame and how big it is. It covers the same share of the frame in the preview and at any render size.",
            "You can also drag the text on the preview: inside it to move it, a corner to scale it, or its left or right side to set its width. Hold Alt to ignore snap. Several selected clips move and scale together.",
            "The grid button on this heading moves the text to a corner, an edge, or the centre.",
            "When its words or scale change, the text grows away from the edges it is near, so text in the bottom right grows up and to the left.",
            "The text stays on screen while any page of its layer is open. When the song plays through one of the layer's clips, you see that clip and its animation instead. The outline and handles go while the clip is another than the one shown here.",
        ),
        parent_group="text_layer",
    ),
    RowKind.TEXT_LAYER_X: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="x",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_FORMAT_X,
        apply_horizontal=_APPLY_X,
        numeric=_X_ENTRY,
        help_title="X",
        help_description=(
            "Where the middle of the text sits across the frame: 0% is the left edge, 100% the right. The text can hang off an edge, up to its middle.",
        ),
        repeatable=True,
        parent_group="text_layer",
    ),
    RowKind.TEXT_LAYER_Y: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="y",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_FORMAT_Y,
        apply_horizontal=_APPLY_Y,
        numeric=_Y_ENTRY,
        help_title="Y",
        help_description=(
            "Where the middle of the text sits down the frame: 0% is the top edge, 100% the bottom. The text can hang off an edge, up to its middle.",
        ),
        repeatable=True,
        parent_group="text_layer",
    ),
    RowKind.TEXT_LAYER_SCALE: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="scale",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_FORMAT_SCALE,
        apply_horizontal=_APPLY_SCALE,
        numeric=_SCALE_ENTRY,
        help_title="Scale",
        help_description=(
            "The size of the words, padding, and border together. At 100% the sizes on the Style page are pixels on a 1080p frame, and they grow with the render size.",
        ),
        repeatable=True,
        parent_group="text_layer",
    ),
    RowKind.TEXT_LAYER_WRAP_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Text wrapping",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Text Wrapping",
        help_description=(
            "Whether the words break into more lines to fit a set width.",
        ),
        parent_group="text_layer",
    ),
    RowKind.TEXT_LAYER_WRAP: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="wrap text",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=lambda s, d: (
            MIXED_VALUE if _wraps_mixed(s, d) else on_off_text(_wraps(s, d))
        ),
        apply_horizontal=lambda c, d, forward, _large: _controls(
            c, d
        ).set_wrap(forward),
        choice=options_choice(
            (False, True), _wraps, on_off_text, jump=_jump_wrap, mixed=_wraps_mixed
        ),
        help_title="Wrap Text",
        help_description=(
            "On holds the text to a set width and breaks longer lines to fit. Off makes it as wide as its longest line, and keeps the width for when you turn it on again. Dragging the text's side on the preview turns it on.",
        ),
        repeatable=True,
        parent_group="text_layer",
    ),
    RowKind.TEXT_LAYER_WRAP_WIDTH: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="wrap width",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_FORMAT_WRAP_WIDTH,
        apply_horizontal=_APPLY_WRAP_WIDTH,
        numeric=_WRAP_WIDTH_ENTRY,
        available=_any_wraps,
        help_title="Wrap Width",
        help_description=(
            "How much of the frame's width the text covers. Dimmed while wrap text is off. With several clips selected, it changes those that wrap.",
        ),
        repeatable=True,
        parent_group="text_layer",
    ),
    RowKind.TEXT_LAYER_TITLE_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Title",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Title",
        help_description=(
            "The text above the body, in a style of its own. These settings show while a clip you are editing has a title, and are kept when it has none.",
            "The title itself is set on the clip's own page.",
        ),
        parent_group="text_layer",
    ),
    RowKind.TEXT_LAYER_TITLE_FONT_SIZE: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="font size",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_shown("title_font_size", _px),
        apply_horizontal=_number_step("title_font_size"),
        numeric=_TITLE_FONT_SIZE_ENTRY,
        help_title="Title Font Size",
        help_description=(
            "Title text size.",
        ),
        repeatable=True,
        parent_group="text_layer_title",
    ),
    RowKind.TEXT_LAYER_TITLE_FONT: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="font",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_shown("title_font", text_font_display),
        apply_horizontal=_option_step("title_font"),
        choice=_option_choice("title_font", text_system_fonts),
        fit_strategy=FitStrategy.NONE,
        help_title="Title Font",
        help_description=(
            "Title typeface.",
        ),
        repeatable=True,
        parent_group="text_layer_title",
    ),
    RowKind.TEXT_LAYER_TITLE_MARGIN_BOTTOM: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="margin bottom",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_shown("title_margin_bottom", _px),
        apply_horizontal=_number_step("title_margin_bottom"),
        numeric=_TITLE_MARGIN_BOTTOM_ENTRY,
        help_title="Title Margin Bottom",
        help_description=(
            "Gap between the title and the body under it. It shows while a clip you are editing has both.",
        ),
        repeatable=True,
        parent_group="text_layer_title",
    ),
    RowKind.TEXT_LAYER_TITLE_COLOUR: RowSpec(
        affordance=RowAffordance.VALUE_COLOUR,
        panel_label="colour",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_shown("title_colour", _colour_text),
        apply_action=_colour_action("title_colour"),
        colour_target=_colour_target("title_colour"),
        help_title="Title Colour",
        help_entries=(("Enter", "edit hex value"),),
        help_description=(
            "Title text colour, as a hex value.",
        ),
        parent_group="text_layer_title",
        blocked_by_section_lock=True,
    ),
    RowKind.TEXT_LAYER_TITLE_BACKGROUND_COLOUR: RowSpec(
        affordance=RowAffordance.VALUE_COLOUR,
        panel_label="background",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_shown("title_background_colour", _colour_text),
        apply_action=_colour_action("title_background_colour", optional=True),
        colour_target=_colour_target("title_background_colour", optional=True),
        help_title="Title Background",
        help_entries=(("Enter", "edit hex value"),),
        help_description=(
            "Optional fill behind the title, as a hex value.",
        ),
        parent_group="text_layer_title",
        blocked_by_section_lock=True,
    ),
    RowKind.TEXT_LAYER_BODY_FONT_SIZE: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="font size",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_shown("body_font_size", _px),
        apply_horizontal=_number_step("body_font_size"),
        numeric=_BODY_FONT_SIZE_ENTRY,
        help_title="Body Font Size",
        help_description=(
            "The size of the body.",
        ),
        repeatable=True,
        parent_group="text_layer_body",
    ),
    RowKind.TEXT_LAYER_BODY_FONT: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="font",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_shown("body_font", text_font_display),
        apply_horizontal=_option_step("body_font"),
        choice=_option_choice("body_font", text_system_fonts),
        fit_strategy=FitStrategy.NONE,
        help_title="Body Font",
        help_description=(
            "The typeface of the body.",
        ),
        repeatable=True,
        parent_group="text_layer_body",
    ),
    RowKind.TEXT_LAYER_BODY_COLOUR: RowSpec(
        affordance=RowAffordance.VALUE_COLOUR,
        panel_label="colour",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_shown("body_colour", _colour_text),
        apply_action=_colour_action("body_colour"),
        colour_target=_colour_target("body_colour"),
        help_title="Body Colour",
        help_entries=(("Enter", "edit hex value"),),
        help_description=(
            "The colour of the body, as a hex value.",
        ),
        parent_group="text_layer_body",
        blocked_by_section_lock=True,
    ),
    RowKind.TEXT_LAYER_BODY_BACKGROUND_COLOUR: RowSpec(
        affordance=RowAffordance.VALUE_COLOUR,
        panel_label="background",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_shown("body_background_colour", _colour_text),
        apply_action=_colour_action("body_background_colour", optional=True),
        colour_target=_colour_target("body_background_colour", optional=True),
        help_title="Body Background",
        help_entries=(("Enter", "edit hex value"),),
        help_description=(
            "Optional fill close behind the body, as a hex value.",
        ),
        parent_group="text_layer_body",
        blocked_by_section_lock=True,
    ),
    RowKind.TEXT_LAYER_BACKGROUND_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Background",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Background",
        help_description=(
            "The panel behind the words: its colour, opacity, and padding.",
        ),
        parent_group="text_layer",
    ),
    RowKind.TEXT_LAYER_OPACITY: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="opacity",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_shown("opacity_pct", lambda pct: f"{pct}%"),
        apply_horizontal=_number_step("opacity_pct"),
        numeric=_OPACITY_ENTRY,
        help_title="Background Opacity",
        help_description=(
            "Opacity of the panel behind the words. At 0% the words stand alone.",
        ),
        repeatable=True,
        parent_group="text_layer",
    ),
    RowKind.TEXT_LAYER_BACKGROUND_COLOUR: RowSpec(
        affordance=RowAffordance.VALUE_COLOUR,
        panel_label="colour",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_shown("background_colour", _colour_text),
        apply_action=_colour_action("background_colour"),
        colour_target=_colour_target("background_colour"),
        help_title="Background Colour",
        help_entries=(("Enter", "edit hex value"),),
        help_description=(
            "The colour of the panel behind the words, as a hex value.",
        ),
        parent_group="text_layer",
        blocked_by_section_lock=True,
    ),
    RowKind.TEXT_LAYER_BACKGROUND_PADDING: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="padding",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_shown("background_padding", _px),
        apply_horizontal=_number_step("background_padding"),
        numeric=_BACKGROUND_PADDING_ENTRY,
        help_title="Background Padding",
        help_description=(
            "Space between the border and the words.",
        ),
        repeatable=True,
        parent_group="text_layer",
    ),
    RowKind.TEXT_LAYER_BORDER_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Border",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Border",
        help_description=(
            "The line around the background panel.",
            "While you set its width or colour, the text's outline and handles on the preview are hidden so you can see it. Point at the text to bring them back.",
        ),
        parent_group="text_layer",
    ),
    RowKind.TEXT_LAYER_BORDER_WIDTH: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="width",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_shown("border_width", _px),
        apply_horizontal=_number_step("border_width"),
        numeric=_BORDER_WIDTH_ENTRY,
        help_title="Border Width",
        help_description=(
            "Border thickness.",
        ),
        repeatable=True,
        parent_group="text_layer",
    ),
    RowKind.TEXT_LAYER_BORDER_COLOUR: RowSpec(
        affordance=RowAffordance.VALUE_COLOUR,
        panel_label="colour",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_shown("border_colour", _colour_text),
        apply_action=_colour_action("border_colour"),
        colour_target=_colour_target("border_colour"),
        help_title="Border Colour",
        help_entries=(("Enter", "edit hex value"),),
        help_description=(
            "Border colour, as a hex value.",
        ),
        parent_group="text_layer",
        blocked_by_section_lock=True,
    ),
}
