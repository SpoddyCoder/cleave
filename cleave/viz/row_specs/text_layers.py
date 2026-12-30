"""Row specs for the text layers: their list, their pages, and their clips."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from cleave.config_schema.descriptors import rgb_to_hex
from cleave.config_schema.text_layers import (
    TEXT_ALIGNS,
    TEXT_ANIMATION_DURATION_MIN,
    TEXT_ANIMATION_EASINGS,
    TEXT_ANIMATION_EASING_HELP_ENTRIES,
    TEXT_ANIMATION_TYPES,
    TEXT_ANIMATION_TYPE_HELP_ENTRIES,
    TEXT_LAYER_NAME_MAX,
    TEXT_SLIDE_DIRECTIONS,
    TEXT_SLIDE_DIRECTION_HELP_ENTRIES,
)
from cleave.placement import (
    CARD_SCALE_MAX,
    CARD_SCALE_MIN,
    CARD_WRAP_WIDTH_MAX,
    CARD_WRAP_WIDTH_MIN,
    Placement,
    card_wrap_width,
)
from cleave.song_markers import format_marker_time
from cleave.timeline import ClipEdge
from cleave.viz.fonts import text_font_display, text_system_fonts
from cleave.viz.inline_edit import ColourTarget
from cleave.viz.numeric_entry import Limits, NumericEntry, format_entry_number
from cleave.viz.row_kinds import RowAffordance, RowDescriptor, RowKind
from cleave.viz.row_spec import FieldMutator, FitStrategy, RowPresentStyle, RowSpec
from cleave.viz.row_specs.common import (
    CLIP_EDGE_HELP_ENTRIES,
    bool_choice,
    clip_step_time,
    colour_edit_action,
    lock_text,
    on_off_text,
    on_screen_row_spec,
    options_choice,
)
from cleave.viz.strip_rows import row_locked
from cleave.viz.text_card_layout import card_rest_box
from cleave.viz.text_items import find_text_layer, text_layer_id_of
from cleave.viz.text_layer_controls import (
    TextColourPick,
    TextLayerControls,
    clip_title_error,
)
from cleave.viz.tuning_view_state import TextLayerBlock, TuningViewState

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
            max_length=TEXT_LAYER_NAME_MAX,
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


def _format_title_font_size(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return f"{_block(state, desc).runtime.title_font_size}px"

def _format_title_font(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return text_font_display(_block(state, desc).runtime.title_font)

def _format_title_margin_bottom(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return f"{_block(state, desc).runtime.title_margin_bottom}px"

def _format_colour(
    state: TuningViewState, desc: RowDescriptor, field: str
) -> str:
    colour = getattr(_block(state, desc).runtime, field)
    if colour is None:
        return "none"
    return rgb_to_hex(colour)

def _format_title_colour(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return _format_colour(state, desc, "title_colour")

def _format_title_background_colour(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return _format_colour(state, desc, "title_background_colour")

def _format_body_font_size(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return f"{_block(state, desc).runtime.body_font_size}px"

def _format_body_font(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return text_font_display(_block(state, desc).runtime.body_font)

def _format_body_colour(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return _format_colour(state, desc, "body_colour")

def _format_body_background_colour(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return _format_colour(state, desc, "body_background_colour")

def _format_opacity(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return f"{_block(state, desc).runtime.opacity_pct}%"

def _format_border_width(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return f"{_block(state, desc).runtime.border_width}px"

def _format_background_colour(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return _format_colour(state, desc, "background_colour")

def _format_background_padding(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return f"{_block(state, desc).runtime.background_padding}px"

def _format_border_colour(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return _format_colour(state, desc, "border_colour")

def _format_animation_type(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return _block(state, desc).runtime.animation.type

def _format_slide_direction(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return _block(state, desc).runtime.animation.slide_direction

def _format_animation_duration(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return f"{_block(state, desc).runtime.animation.duration:.2f}s"

def _format_easing(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return _block(state, desc).runtime.animation.easing

def _apply_title_font_size(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    step = 10 if large else 1
    delta = step if forward else -step
    look = _controls(controls, desc).look()
    _controls(controls, desc).set_title_font_size(
        look.title_font_size + delta
    )

def _apply_title_font(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    _controls(controls, desc).step_title_font(delta=1 if forward else -1)

def _apply_title_margin_bottom(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    step = 10 if large else 1
    delta = step if forward else -step
    look = _controls(controls, desc).look()
    _controls(controls, desc).set_title_margin_bottom(
        look.title_margin_bottom + delta
    )

def _colour_target(
    field: str, *, optional: bool = False
) -> Callable[[TuningControls, RowDescriptor], ColourTarget]:
    def target(controls: TuningControls, desc: RowDescriptor) -> ColourTarget:
        layer = _controls(controls, desc)
        pick = TextColourPick(layer, field)
        return ColourTarget(
            current=getattr(layer.look(), field),
            apply=pick.apply,
            optional=optional,
            done=pick.done,
        )

    return target


def _colour_action(
    field: str, *, optional: bool = False
) -> Callable[[TuningControls, RowDescriptor], None]:
    return colour_edit_action(_colour_target(field, optional=optional))


def _apply_body_font_size(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    step = 10 if large else 1
    delta = step if forward else -step
    look = _controls(controls, desc).look()
    _controls(controls, desc).set_body_font_size(
        look.body_font_size + delta
    )

def _apply_body_font(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    _controls(controls, desc).step_body_font(delta=1 if forward else -1)

def _apply_opacity(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    step = 10 if large else 1
    delta = step if forward else -step
    look = _controls(controls, desc).look()
    _controls(controls, desc).set_opacity(look.opacity_pct + delta)

def _apply_border_width(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    step = 10 if large else 1
    delta = step if forward else -step
    look = _controls(controls, desc).look()
    _controls(controls, desc).set_border_width(look.border_width + delta)

def _apply_background_padding(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    step = 10 if large else 1
    delta = step if forward else -step
    look = _controls(controls, desc).look()
    _controls(controls, desc).set_background_padding(
        look.background_padding + delta
    )

def _apply_animation_type(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    _controls(controls, desc).step_animation_type(delta=1 if forward else -1)

def _apply_slide_direction(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    _controls(controls, desc).step_slide_direction(delta=1 if forward else -1)

def _apply_animation_duration(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    step = 0.25 if large else 0.05
    delta = step if forward else -step
    look = _controls(controls, desc).look()
    _controls(controls, desc).set_animation_duration(
        look.animation.duration + delta
    )

def _apply_easing(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    _controls(controls, desc).step_easing(delta=1 if forward else -1)

def _jump_easing(
    controls: TuningControls, desc: RowDescriptor, delta: int
) -> None:
    _controls(controls, desc).step_easing(delta=delta)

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


def _jump_animation_type(
    controls: TuningControls, desc: RowDescriptor, delta: int
) -> None:
    _controls(controls, desc).step_animation_type(delta=delta)

def _jump_slide_direction(
    controls: TuningControls, desc: RowDescriptor, delta: int
) -> None:
    _controls(controls, desc).step_slide_direction(delta=delta)

def _jump_title_font(
    controls: TuningControls, desc: RowDescriptor, delta: int
) -> None:
    _controls(controls, desc).step_title_font(delta=delta)

def _jump_body_font(
    controls: TuningControls, desc: RowDescriptor, delta: int
) -> None:
    _controls(controls, desc).step_body_font(delta=delta)

def _entry(
    field: str,
    *,
    minimum: float,
    maximum: float | None = None,
    unit: str = "px",
) -> NumericEntry:
    """A whole-number field of the look, written through its ``set_<field>`` control."""
    setter = "set_opacity" if field == "opacity_pct" else f"set_{field}"
    return NumericEntry(
        read=lambda c, d: float(getattr(_controls(c, d).look(), field)),
        write=lambda c, d, v: getattr(_controls(c, d), setter)(int(v)),
        minimum=minimum,
        maximum=maximum,
        unit=unit,
    )


def _wraps(state: TuningViewState, desc: RowDescriptor) -> bool:
    return _block(state, desc).runtime.placement.wrap


LookRows = tuple[
    Callable[[TuningViewState, RowDescriptor], str], FieldMutator, NumericEntry
]


def _percent_rows(
    field: str,
    shown: Callable[[TuningViewState, RowDescriptor], float],
    read: Callable[[TuningControls, RowDescriptor], float],
    minimum: float,
    maximum: float,
) -> LookRows:
    """How the row that sets *field* shows, steps, and types it, in percent.
    *shown*, *read*, and the limits are shares."""

    def read_pct(controls: TuningControls, desc: RowDescriptor) -> float:
        return read(controls, desc) * 100.0

    def write(controls: TuningControls, desc: RowDescriptor, pct: float) -> None:
        getattr(_controls(controls, desc), f"set_{field}")(pct / 100.0)

    def display(state: TuningViewState, desc: RowDescriptor) -> str:
        return f"{format_entry_number(shown(state, desc) * 100.0, 1)}%"

    def step(
        controls: TuningControls, desc: RowDescriptor, forward: bool, large: bool
    ) -> None:
        delta = 10 if large else 1
        write(controls, desc, read_pct(controls, desc) + (delta if forward else -delta))

    entry = NumericEntry(
        read=read_pct,
        write=write,
        minimum=minimum * 100.0,
        maximum=maximum * 100.0,
        decimals=1,
        unit="%",
    )
    return display, step, entry


def _rest_box(state: TuningViewState, desc: RowDescriptor) -> Placement:
    cfg = _block(state, desc).config
    return card_rest_box(cfg, state.project.width, state.project.height)


def _position_rows(field: str) -> LookRows:
    """The middle of the text, as a layer's x and y are the middle of its box."""

    def shown(state: TuningViewState, desc: RowDescriptor) -> float:
        return getattr(_rest_box(state, desc), field)

    return _percent_rows(
        field,
        shown,
        lambda c, d: getattr(_controls(c, d).box(), field),
        0.0,
        1.0,
    )


def _scale_rows() -> LookRows:
    return _percent_rows(
        "scale",
        lambda s, d: _block(s, d).runtime.placement.scale,
        lambda c, d: _controls(c, d).look().placement.scale,
        CARD_SCALE_MIN,
        CARD_SCALE_MAX,
    )


def _wrap_width_rows() -> LookRows:
    """The width wrap uses, or would once on."""

    def shown(state: TuningViewState, desc: RowDescriptor) -> float:
        placement = _block(state, desc).runtime.placement
        return card_wrap_width(placement, _rest_box(state, desc).width)

    def read(controls: TuningControls, desc: RowDescriptor) -> float:
        placement = _controls(controls, desc).look().placement
        return card_wrap_width(
            placement, _controls(controls, desc).size()[0]
        )

    return _percent_rows(
        "wrap_width", shown, read, CARD_WRAP_WIDTH_MIN, CARD_WRAP_WIDTH_MAX
    )


_FORMAT_X, _APPLY_X, _X_ENTRY = _position_rows("x")
_FORMAT_Y, _APPLY_Y, _Y_ENTRY = _position_rows("y")
_FORMAT_SCALE, _APPLY_SCALE, _SCALE_ENTRY = _scale_rows()
_FORMAT_WRAP_WIDTH, _APPLY_WRAP_WIDTH, _WRAP_WIDTH_ENTRY = _wrap_width_rows()

_TITLE_FONT_SIZE_ENTRY = _entry("title_font_size", minimum=1)
_TITLE_MARGIN_BOTTOM_ENTRY = _entry("title_margin_bottom", minimum=0)
_BODY_FONT_SIZE_ENTRY = _entry("body_font_size", minimum=1)
_OPACITY_ENTRY = _entry("opacity_pct", minimum=0, maximum=100, unit="%")
_BACKGROUND_PADDING_ENTRY = _entry("background_padding", minimum=0)
_BORDER_WIDTH_ENTRY = _entry("border_width", minimum=0)
_ANIMATION_DURATION_ENTRY = NumericEntry(
    read=lambda c, d: _controls(c, d).look().animation.duration,
    write=lambda c, d, v: _controls(c, d).set_animation_duration(v),
    minimum=TEXT_ANIMATION_DURATION_MIN,
    decimals=2,
    unit="s",
)


def _step_align(controls: TuningControls, desc: RowDescriptor, delta: int) -> None:
    layer = _controls(controls, desc)
    index = TEXT_ALIGNS.index(layer.look().align) + delta
    layer.set_align(TEXT_ALIGNS[index % len(TEXT_ALIGNS)])


def _format_clip_text(state: TuningViewState, desc: RowDescriptor) -> str:
    clip = _block(state, desc).clip
    return "" if clip is None else " ".join(clip.text.split())


def _format_clip_index(state: TuningViewState, desc: RowDescriptor) -> str:
    block = _block(state, desc)
    clips = block.layer.clips
    if block.clip not in clips:
        return "-"
    return f"{clips.index(block.clip) + 1} of {len(clips)}"


def _step_clip(
    controls: TuningControls, desc: RowDescriptor, forward: bool, _large: bool
) -> None:
    controls.step_text_clip(desc.text_layer or "", 1 if forward else -1)


def _clip_number(controls: TuningControls, desc: RowDescriptor) -> float:
    layer = _controls(controls, desc)
    clip = layer.clip()
    return 0.0 if clip is None else layer.clips().index(clip) + 1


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
    "Everything here changes one clip: the one selected on the timeline strip, or else the one at the playhead or nearest it. Changing a clip selects it. The layer's other clips stay as they are."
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
            "Words on the picture, in one or more clips. This page has the layer's own settings and one clip's words and times; the Style, Placement, and Animation pages have how that clip looks. A clip can have a title above its words. Text always draws in front of the visualizers, and a text layer higher in the list draws in front of those below it.",
            "Add a clip for more words. It starts in the look and place of the clip before it, and can then have its own. Add a text layer for words on screen at the same time as others.",
            "Drag the row to reorder it. Right-click it to rename, duplicate, or delete it. A name is optional: a layer without one shows how many clips it holds.",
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
            f"What this layer is called in the editor, in up to {TEXT_LAYER_NAME_MAX} characters. It never shows on the video; for words that do, use the clip's title. With no name, the layer goes by how many clips it holds.",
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
    RowKind.TEXT_CLIP_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Text clip",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Text Clip",
        help_description=(
            "One clip of this text layer: its words and when they are on screen. The Style, Placement, and Animation pages have how it looks. Nothing here changes the other clips.",
            "This is the clip selected on the timeline strip, or else the one at the playhead or nearest it.",
        ),
        parent_group="text_layer",
    ),
    RowKind.TEXT_CLIP_INDEX: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="clip",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_clip_index,
        apply_horizontal=_step_clip,
        numeric=NumericEntry(
            read=_clip_number,
            write=lambda c, d, value: c.text_clip_editor.select_index(
                d.text_layer or "", int(value) - 1
            ),
            limits=lambda c, d: (1, max(1, len(_controls(c, d).clips()))),
        ),
        # Looking at another clip changes nothing.
        blocked_by_section_lock=False,
        help_title="Clip",
        help_entries=(("Left/Right", "previous/next clip"),),
        help_description=(
            "Which of the layer's clips you are editing, and how many it holds. Step to another to show it on the preview and select it on the timeline strip.",
        ),
        repeatable=True,
        parent_group="text_layer",
    ),
    RowKind.TEXT_CLIP_ADD: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Add clip…",
        present_style=RowPresentStyle.FULL_LINE,
        fit_strategy=FitStrategy.NONE,
        help_title="Add Clip",
        help_entries=(("Enter", "add a clip to this text layer"),),
        help_description=(
            "Adds more words to this text layer, in the look and place of the clip before. The clip starts at the playhead, or in the next gap when another clip is there, with its text open for typing.",
            "You can also double-click a gap in the layer's row on the timeline strip.",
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
        help_description=("Removes the clip shown above, once you confirm. The other clips stay where they are.",),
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
            "How the words and titles look, and the panel and border behind them.",
            _CLIP_ON_SHOW_HELP,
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
            _CLIP_ON_SHOW_HELP,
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
            _CLIP_ON_SHOW_HELP,
        ),
        toggle_enabled=_toggle_enabled,
        toggle_hold_text=_toggle_hold,
        parent_group="text_layer",
    ),
    RowKind.TEXT_CLIP_TEXT: RowSpec(
        affordance=RowAffordance.VALUE_TEXT,
        panel_label="text",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_clip_text,
        apply_action=_edit_clip_text,
        help_title="Clip Text",
        help_entries=(("Enter", "edit the words"),),
        help_description=("The words, which can span several lines, and the title above them. Leave out either one.",),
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
    RowKind.TEXT_LAYER_TEXT_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Text",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Text Style",
        help_description=("The typeface, size, colour, and alignment of the words.",),
        parent_group="text_layer",
    ),
    RowKind.TEXT_LAYER_ALIGN: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="align",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=lambda s, d: _block(s, d).runtime.align,
        apply_horizontal=lambda c, d, forward, _large: _step_align(
            c, d, 1 if forward else -1
        ),
        choice=options_choice(
            TEXT_ALIGNS, lambda s, d: _block(s, d).runtime.align, jump=_step_align
        ),
        help_title="Align",
        help_description=(
            "How lines of different lengths line up with each other: by their left ends, their middles, or their right ends.",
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
        help_description=("The clip's title, above its words. Left empty, the clip shows only its words. A clip with no words needs one.",),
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
    RowKind.TEXT_LAYER_ENTER_EXIT_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Enter and exit",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Enter And Exit",
        help_description=(
            "The transition the clip comes on with and goes off with, how long it takes, and how it speeds up and slows down.",
        ),
        parent_group="text_layer",
    ),
    RowKind.TEXT_LAYER_ANIMATION_TYPE: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="type",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_animation_type,
        apply_horizontal=_apply_animation_type,
        choice=options_choice(TEXT_ANIMATION_TYPES, lambda s, d: _block(s, d).runtime.animation.type, jump=_jump_animation_type),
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
        format_value=_format_slide_direction,
        apply_horizontal=_apply_slide_direction,
        choice=options_choice(TEXT_SLIDE_DIRECTIONS, lambda s, d: _block(s, d).runtime.animation.slide_direction, jump=_jump_slide_direction),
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
        format_value=_format_animation_duration,
        apply_horizontal=_apply_animation_duration,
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
        format_value=_format_easing,
        apply_horizontal=_apply_easing,
        choice=options_choice(TEXT_ANIMATION_EASINGS, lambda s, d: _block(s, d).runtime.animation.easing, jump=_jump_easing),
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
            "You can also drag the text on the preview: inside it to move it, a corner to scale it, or its left or right side to set its width. Hold Alt to ignore snap.",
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
        format_value=lambda s, d: on_off_text(_wraps(s, d)),
        apply_horizontal=lambda c, d, forward, _large: _controls(
            c, d
        ).set_wrap(forward),
        choice=bool_choice(_wraps),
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
        available=_wraps,
        help_title="Wrap Width",
        help_description=(
            "How much of the frame's width the text covers. Dimmed while wrap text is off.",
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
            "A line above the words, in a style of its own. These settings show while the clip has a title, and are kept when it has none.",
            "The title itself is set on the text layer's own page.",
        ),
        parent_group="text_layer",
    ),
    RowKind.TEXT_LAYER_TITLE_FONT_SIZE: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="font size",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_title_font_size,
        apply_horizontal=_apply_title_font_size,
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
        format_value=_format_title_font,
        apply_horizontal=_apply_title_font,
        choice=options_choice(text_system_fonts, lambda s, d: _block(s, d).runtime.title_font, jump=_jump_title_font),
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
        format_value=_format_title_margin_bottom,
        apply_horizontal=_apply_title_margin_bottom,
        numeric=_TITLE_MARGIN_BOTTOM_ENTRY,
        help_title="Title Margin Bottom",
        help_description=(
            "Gap between the title and the words under it.",
        ),
        repeatable=True,
        parent_group="text_layer_title",
    ),
    RowKind.TEXT_LAYER_TITLE_COLOUR: RowSpec(
        affordance=RowAffordance.VALUE_COLOUR,
        panel_label="colour",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_title_colour,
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
        format_value=_format_title_background_colour,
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
        format_value=_format_body_font_size,
        apply_horizontal=_apply_body_font_size,
        numeric=_BODY_FONT_SIZE_ENTRY,
        help_title="Font Size",
        help_description=(
            "The size of the words.",
        ),
        repeatable=True,
        parent_group="text_layer_body",
    ),
    RowKind.TEXT_LAYER_BODY_FONT: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="font",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_body_font,
        apply_horizontal=_apply_body_font,
        choice=options_choice(text_system_fonts, lambda s, d: _block(s, d).runtime.body_font, jump=_jump_body_font),
        fit_strategy=FitStrategy.NONE,
        help_title="Font",
        help_description=(
            "The typeface of the words.",
        ),
        repeatable=True,
        parent_group="text_layer_body",
    ),
    RowKind.TEXT_LAYER_BODY_COLOUR: RowSpec(
        affordance=RowAffordance.VALUE_COLOUR,
        panel_label="colour",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_body_colour,
        apply_action=_colour_action("body_colour"),
        colour_target=_colour_target("body_colour"),
        help_title="Text Colour",
        help_entries=(("Enter", "edit hex value"),),
        help_description=(
            "The colour of the words, as a hex value.",
        ),
        parent_group="text_layer_body",
        blocked_by_section_lock=True,
    ),
    RowKind.TEXT_LAYER_BODY_BACKGROUND_COLOUR: RowSpec(
        affordance=RowAffordance.VALUE_COLOUR,
        panel_label="background",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_body_background_colour,
        apply_action=_colour_action("body_background_colour", optional=True),
        colour_target=_colour_target("body_background_colour", optional=True),
        help_title="Text Background",
        help_entries=(("Enter", "edit hex value"),),
        help_description=(
            "Optional fill close behind the words, as a hex value.",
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
        format_value=_format_opacity,
        apply_horizontal=_apply_opacity,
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
        format_value=_format_background_colour,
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
        format_value=_format_background_padding,
        apply_horizontal=_apply_background_padding,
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
        format_value=_format_border_width,
        apply_horizontal=_apply_border_width,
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
        format_value=_format_border_colour,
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
