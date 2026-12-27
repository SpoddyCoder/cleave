"""Render overlay card row specs for the live tuning overlay."""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import TYPE_CHECKING

from cleave.config_schema.descriptors import parse_hex_colour, rgb_to_hex
from cleave.config_schema.render import (
    RENDER_OVERLAY_ANIMATION_TYPE_HELP_ENTRIES,
    RENDER_OVERLAY_SLIDE_DIRECTION_HELP_ENTRIES,
)
from cleave.config_schema.render.overlays import (
    RENDER_OVERLAY_ANIMATION_DURATION_MIN,
    RENDER_OVERLAY_ANIMATION_EASING_HELP_ENTRIES,
    RENDER_OVERLAY_ANIMATION_EASINGS,
)
from cleave.placement import (
    CARD_SCALE_MAX,
    CARD_SCALE_MIN,
    CARD_WRAP_WIDTH_MAX,
    CARD_WRAP_WIDTH_MIN,
    card_wrap_width,
)
from cleave.viz.card_placement import runtime_box_at_rest
from cleave.viz.colour_parse import (
    parse_hex_colour_or_none,
    validate_hex_colour,
    validate_optional_hex_colour,
)
from cleave.viz.fonts import overlay_font_display
from cleave.viz.inline_edit import ColourTarget
from cleave.viz.row_kinds import RowAffordance, RowDescriptor, RowKind
from cleave.viz.numeric_entry import NumericEntry, format_entry_number
from cleave.viz.overlay_cards import (
    closing_card_end_time,
    closing_card_last_second,
)
from cleave.viz.row_spec import FieldMutator, FitStrategy, RowPresentStyle, RowSpec
from cleave.viz.row_specs.common import lock_text, on_off_text
from cleave.viz.tuning_view_state import TuningViewState

from cleave.config_schema.render.overlays import RENDER_OVERLAY_ANIMATION_TYPES, RENDER_OVERLAY_SLIDE_DIRECTIONS
from cleave.viz.fonts import overlay_system_fonts
from cleave.viz.row_specs.common import bool_choice, options_choice
if TYPE_CHECKING:
    from cleave.viz.controls import TuningControls

def _overlay_card_block(state: TuningViewState, desc: RowDescriptor):
    assert desc.card is not None
    return getattr(state.overlays, desc.card)

def _overlay_card_controls(controls: TuningControls, desc: RowDescriptor):
    assert desc.card is not None
    return controls.overlays.card(desc.card)

def _overlay_card_block_session(controls: TuningControls, desc: RowDescriptor):
    assert desc.card is not None
    return getattr(controls.session.overlays, desc.card)

def overlay_card_panel_label(kind: RowKind, card: str | None) -> str | None:
    if card is None:
        return None
    if kind == RowKind.OVERLAY_CARD_HEADER:
        return "opening card" if card == "opening_card" else "closing card"
    if kind == RowKind.OVERLAY_CARD_TIME:
        return "appear at" if card == "opening_card" else "disappear at"
    return None

def _format_overlay_card_title_font_size(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return f"{_overlay_card_block(state, desc).runtime.title_font_size}px"

def _format_overlay_card_title_font(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return overlay_font_display(_overlay_card_block(state, desc).runtime.title_font)

def _format_overlay_card_title_margin_bottom(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return f"{_overlay_card_block(state, desc).runtime.title_margin_bottom}px"

def _format_overlay_card_title_content(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    content = _overlay_card_block(state, desc).runtime.title_content
    return content.replace("\n", " ").replace("\r", " ")

def _format_overlay_card_colour(
    state: TuningViewState, desc: RowDescriptor, field: str
) -> str:
    colour = getattr(_overlay_card_block(state, desc).runtime, field)
    if colour is None:
        return "none"
    return rgb_to_hex(colour)

def _format_overlay_card_title_colour(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return _format_overlay_card_colour(state, desc, "title_colour")

def _format_overlay_card_title_background_colour(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return _format_overlay_card_colour(state, desc, "title_background_colour")

def _format_overlay_card_body_font_size(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return f"{_overlay_card_block(state, desc).runtime.body_font_size}px"

def _format_overlay_card_body_font(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return overlay_font_display(_overlay_card_block(state, desc).runtime.body_font)

def _format_overlay_card_body_content(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    content = _overlay_card_block(state, desc).runtime.body_content
    return content.replace("\n", " ").replace("\r", " ")

def _format_overlay_card_body_colour(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return _format_overlay_card_colour(state, desc, "body_colour")

def _format_overlay_card_body_background_colour(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return _format_overlay_card_colour(state, desc, "body_background_colour")

def _format_overlay_card_opacity(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return f"{_overlay_card_block(state, desc).runtime.opacity_pct}%"

def _format_overlay_card_border_width(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return f"{_overlay_card_block(state, desc).runtime.border_width}px"

def _format_overlay_card_background_colour(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return _format_overlay_card_colour(state, desc, "background_colour")

def _format_overlay_card_background_padding(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return f"{_overlay_card_block(state, desc).runtime.background_padding}px"

def _format_overlay_card_border_colour(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return _format_overlay_card_colour(state, desc, "border_colour")

def _format_overlay_card_time(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    anim = _overlay_card_block(state, desc).runtime.animation
    if desc.card == "opening_card":
        return f"{getattr(anim, 'appear_at', 0.0):.1f}s"
    last = closing_card_last_second(state.overlays.song_duration)
    if anim.ends_at is None:
        return f"end ({last:.0f}s)" if math.isfinite(last) else "end"
    return f"{closing_card_end_time(anim.ends_at, state.overlays.song_duration):.0f}s"

def _format_overlay_card_display_time(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return f"{_overlay_card_block(state, desc).runtime.animation.display_time:.1f}s"

def _format_overlay_card_animation_type(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return _overlay_card_block(state, desc).runtime.animation.type

def _format_overlay_card_slide_direction(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return _overlay_card_block(state, desc).runtime.animation.slide_direction

def _format_overlay_card_animation_duration(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return f"{_overlay_card_block(state, desc).runtime.animation.duration:.2f}s"

def _format_overlay_card_easing(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return _overlay_card_block(state, desc).runtime.animation.easing

def _apply_overlay_card_title_font_size(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    step = 10 if large else 1
    delta = step if forward else -step
    card = _overlay_card_block_session(controls, desc)
    _overlay_card_controls(controls, desc).set_title_font_size(
        card.title_font_size + delta
    )

def _apply_overlay_card_title_font(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    _overlay_card_controls(controls, desc).step_title_font(delta=1 if forward else -1)

def _apply_overlay_card_title_margin_bottom(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    step = 10 if large else 1
    delta = step if forward else -step
    card = _overlay_card_block_session(controls, desc)
    _overlay_card_controls(controls, desc).set_title_margin_bottom(
        card.title_margin_bottom + delta
    )

def _apply_overlay_card_title_text_action(
    controls: TuningControls,
    desc: RowDescriptor,
) -> None:
    card_controls = _overlay_card_controls(controls, desc)
    current_title = _overlay_card_block_session(controls, desc).title_content
    controls.inline_edit.begin_text(
        desc, current_title, card_controls.set_title_content
    )



def _colour_target(
    field: str, *, optional: bool = False
) -> Callable[[TuningControls, RowDescriptor], ColourTarget]:
    def target(controls: TuningControls, desc: RowDescriptor) -> ColourTarget:
        return ColourTarget(
            current=getattr(_overlay_card_block_session(controls, desc), field),
            apply=getattr(_overlay_card_controls(controls, desc), f"set_{field}"),
            optional=optional,
        )

    return target


def _colour_action(
    field: str, *, optional: bool = False
) -> Callable[[TuningControls, RowDescriptor], None]:
    """Edit the hex text inline. The swatch opens the picker."""

    def action(controls: TuningControls, desc: RowDescriptor) -> None:
        target = _colour_target(field, optional=optional)(controls, desc)

        def on_commit(draft: str) -> None:
            if optional:
                target.apply(parse_hex_colour_or_none(draft))
            else:
                target.apply(parse_hex_colour(draft, "colour"))

        controls.inline_edit.begin_text(
            desc,
            "" if target.current is None else rgb_to_hex(target.current),
            on_commit,
            validate=(
                validate_optional_hex_colour if optional else validate_hex_colour
            ),
        )

    return action


def _apply_overlay_card_body_font_size(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    step = 10 if large else 1
    delta = step if forward else -step
    card = _overlay_card_block_session(controls, desc)
    _overlay_card_controls(controls, desc).set_body_font_size(
        card.body_font_size + delta
    )

def _apply_overlay_card_body_font(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    _overlay_card_controls(controls, desc).step_body_font(delta=1 if forward else -1)

def _apply_overlay_card_body_text_action(
    controls: TuningControls,
    desc: RowDescriptor,
) -> None:
    card_controls = _overlay_card_controls(controls, desc)
    current_body = _overlay_card_block_session(controls, desc).body_content
    controls.modal_host.prompt_text(
        cta="Edit body text",
        initial=current_body,
        on_confirm=card_controls.set_body_content,
        single_line=False,
    )

def _apply_overlay_card_opacity(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    step = 10 if large else 1
    delta = step if forward else -step
    card = _overlay_card_block_session(controls, desc)
    _overlay_card_controls(controls, desc).set_opacity(card.opacity_pct + delta)

def _apply_overlay_card_border_width(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    step = 10 if large else 1
    delta = step if forward else -step
    card = _overlay_card_block_session(controls, desc)
    _overlay_card_controls(controls, desc).set_border_width(card.border_width + delta)

def _apply_overlay_card_background_padding(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    step = 10 if large else 1
    delta = step if forward else -step
    card = _overlay_card_block_session(controls, desc)
    _overlay_card_controls(controls, desc).set_background_padding(
        card.background_padding + delta
    )

def _apply_overlay_card_time(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    step = 30.0 if large else 1.0
    delta = step if forward else -step
    card_controls = _overlay_card_controls(controls, desc)
    anim = _overlay_card_block_session(controls, desc).animation
    if desc.card == "opening_card":
        card_controls.set_appear_at(getattr(anim, "appear_at", 0.0) + delta)
        return
    card_controls.step_ends_at(delta=delta)

def _apply_overlay_card_display_time(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    step = 30.0 if large else 1.0
    delta = step if forward else -step
    card = _overlay_card_block_session(controls, desc)
    _overlay_card_controls(controls, desc).set_display_time(
        card.animation.display_time + delta
    )

def _apply_overlay_card_animation_type(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    _overlay_card_controls(controls, desc).step_animation_type(delta=1 if forward else -1)

def _apply_overlay_card_slide_direction(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    _overlay_card_controls(controls, desc).step_slide_direction(delta=1 if forward else -1)

def _apply_overlay_card_animation_duration(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    step = 0.25 if large else 0.05
    delta = step if forward else -step
    card = _overlay_card_block_session(controls, desc)
    _overlay_card_controls(controls, desc).set_animation_duration(
        card.animation.duration + delta
    )

def _apply_overlay_card_easing(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    _overlay_card_controls(controls, desc).step_easing(delta=1 if forward else -1)

def _jump_overlay_card_easing(
    controls: TuningControls, desc: RowDescriptor, delta: int
) -> None:
    _overlay_card_controls(controls, desc).step_easing(delta=delta)

def _toggle_overlays_preview(
    controls: TuningControls, _desc: RowDescriptor
) -> None:
    if controls.session.overlay_preview:
        controls.overlays.exit_preview()
    else:
        controls.overlays.enter_preview()


def _format_overlays_preview(state: TuningViewState, _desc: RowDescriptor) -> str:
    return on_off_text(state.overlays.preview)


def _format_overlays_locked(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return lock_text(state.overlays.locked)


def _apply_overlays_preview(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    if controls.session.overlay_preview != forward:
        _toggle_overlays_preview(controls, desc)


def _apply_overlays_locked(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    if controls.session.overlays.locked != forward:
        controls.toggle_overlay_locked()


def _format_overlay_card_enabled(
    state: TuningViewState, desc: RowDescriptor
) -> str:
    return on_off_text(_overlay_card_block(state, desc).runtime.enabled)


def _apply_overlay_card_enabled(
    controls: TuningControls,
    desc: RowDescriptor,
    forward: bool,
    _large: bool,
) -> None:
    _overlay_card_controls(controls, desc).set_enabled(forward)


def _toggle_overlay_card_enabled(
    controls: TuningControls, desc: RowDescriptor
) -> None:
    if controls.session.overlays.locked:
        return
    card = _overlay_card_block_session(controls, desc)
    _overlay_card_controls(controls, desc).set_enabled(not card.enabled)


def _visibility_overlays(
    state: TuningViewState, _desc: RowDescriptor
) -> tuple[bool, bool]:
    block = state.overlays
    any_enabled = (
        block.opening_card.runtime.enabled or block.closing_card.runtime.enabled
    )
    return (any_enabled, block.preview)

def _jump_overlay_card_animation_type(
    controls: TuningControls, desc: RowDescriptor, delta: int
) -> None:
    _overlay_card_controls(controls, desc).step_animation_type(delta=delta)

def _jump_overlay_card_slide_direction(
    controls: TuningControls, desc: RowDescriptor, delta: int
) -> None:
    _overlay_card_controls(controls, desc).step_slide_direction(delta=delta)

def _jump_overlay_card_title_font(
    controls: TuningControls, desc: RowDescriptor, delta: int
) -> None:
    _overlay_card_controls(controls, desc).step_title_font(delta=delta)

def _jump_overlay_card_body_font(
    controls: TuningControls, desc: RowDescriptor, delta: int
) -> None:
    _overlay_card_controls(controls, desc).step_body_font(delta=delta)

def _card_entry(
    field: str,
    *,
    minimum: float,
    maximum: float | None = None,
    unit: str = "px",
) -> NumericEntry:
    """A whole-number card field, written through its ``set_<field>`` control."""
    setter = "set_opacity" if field == "opacity_pct" else f"set_{field}"
    return NumericEntry(
        read=lambda c, d: float(getattr(_overlay_card_block_session(c, d), field)),
        write=lambda c, d, v: getattr(_overlay_card_controls(c, d), setter)(int(v)),
        minimum=minimum,
        maximum=maximum,
        unit=unit,
    )


def _read_card_time(controls: TuningControls, desc: RowDescriptor) -> float:
    if desc.card == "opening_card":
        anim = _overlay_card_block_session(controls, desc).animation
        return float(getattr(anim, "appear_at", 0.0))
    return _overlay_card_controls(controls, desc).ends_at_seconds()


def _write_card_time(
    controls: TuningControls, desc: RowDescriptor, value: float
) -> None:
    card_controls = _overlay_card_controls(controls, desc)
    if desc.card == "opening_card":
        card_controls.set_appear_at(value)
        return
    card_controls.set_ends_at(value)


def _card_time_limits(
    controls: TuningControls, desc: RowDescriptor
) -> tuple[float | None, float | None]:
    if desc.card == "opening_card":
        return 0.0, None
    last = _overlay_card_controls(controls, desc).last_second()
    return 0.0, (last if math.isfinite(last) else None)


def _card_wraps(state: TuningViewState, desc: RowDescriptor) -> bool:
    return _overlay_card_block(state, desc).runtime.placement.wrap


CardRows = tuple[
    Callable[[TuningViewState, RowDescriptor], str], FieldMutator, NumericEntry
]


def _card_percent_rows(
    field: str,
    shown: Callable[[TuningViewState, RowDescriptor], float],
    read: Callable[[TuningControls, RowDescriptor], float],
    minimum: float,
    maximum: float,
) -> CardRows:
    """How the row that sets *field* shows, steps, and types it, in percent.
    *shown*, *read*, and the limits are shares."""

    def read_pct(controls: TuningControls, desc: RowDescriptor) -> float:
        return read(controls, desc) * 100.0

    def write(controls: TuningControls, desc: RowDescriptor, pct: float) -> None:
        getattr(_overlay_card_controls(controls, desc), f"set_{field}")(pct / 100.0)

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


def _card_position_rows(field: str) -> CardRows:
    """The middle of the card, as a layer's x and y are the middle of its box."""

    def shown(state: TuningViewState, desc: RowDescriptor) -> float:
        card = _overlay_card_block(state, desc).runtime
        box = runtime_box_at_rest(card, state.project.width, state.project.height)
        return getattr(box, field)

    return _card_percent_rows(
        field,
        shown,
        lambda c, d: getattr(_overlay_card_controls(c, d).box(), field),
        0.0,
        1.0,
    )


def _card_scale_rows() -> CardRows:
    return _card_percent_rows(
        "scale",
        lambda s, d: _overlay_card_block(s, d).runtime.placement.scale,
        lambda c, d: _overlay_card_block_session(c, d).placement.scale,
        CARD_SCALE_MIN,
        CARD_SCALE_MAX,
    )


def _card_wrap_width_rows() -> CardRows:
    """The width wrap uses, or would once on."""

    def shown(state: TuningViewState, desc: RowDescriptor) -> float:
        card = _overlay_card_block(state, desc).runtime
        project = state.project
        box = runtime_box_at_rest(card, project.width, project.height)
        return card_wrap_width(card.placement, box.width)

    def read(controls: TuningControls, desc: RowDescriptor) -> float:
        placement = _overlay_card_block_session(controls, desc).placement
        return card_wrap_width(
            placement, _overlay_card_controls(controls, desc).size()[0]
        )

    return _card_percent_rows(
        "wrap_width", shown, read, CARD_WRAP_WIDTH_MIN, CARD_WRAP_WIDTH_MAX
    )


_FORMAT_X, _APPLY_X, _X_ENTRY = _card_position_rows("x")
_FORMAT_Y, _APPLY_Y, _Y_ENTRY = _card_position_rows("y")
_FORMAT_SCALE, _APPLY_SCALE, _SCALE_ENTRY = _card_scale_rows()
_FORMAT_WRAP_WIDTH, _APPLY_WRAP_WIDTH, _WRAP_WIDTH_ENTRY = _card_wrap_width_rows()

_TITLE_FONT_SIZE_ENTRY = _card_entry("title_font_size", minimum=1)
_TITLE_MARGIN_BOTTOM_ENTRY = _card_entry("title_margin_bottom", minimum=0)
_BODY_FONT_SIZE_ENTRY = _card_entry("body_font_size", minimum=1)
_CARD_OPACITY_ENTRY = _card_entry("opacity_pct", minimum=0, maximum=100, unit="%")
_BACKGROUND_PADDING_ENTRY = _card_entry("background_padding", minimum=0)
_BORDER_WIDTH_ENTRY = _card_entry("border_width", minimum=0)
_CARD_TIME_ENTRY = NumericEntry(
    read=_read_card_time,
    write=_write_card_time,
    limits=_card_time_limits,
    decimals=1,
    unit="s",
)
_DISPLAY_TIME_ENTRY = NumericEntry(
    read=lambda c, d: _overlay_card_block_session(c, d).animation.display_time,
    write=lambda c, d, v: _overlay_card_controls(c, d).set_display_time(v),
    minimum=0.0,
    decimals=1,
    unit="s",
)

_ANIMATION_DURATION_ENTRY = NumericEntry(
    read=lambda c, d: _overlay_card_block_session(c, d).animation.duration,
    write=lambda c, d, v: _overlay_card_controls(c, d).set_animation_duration(v),
    minimum=RENDER_OVERLAY_ANIMATION_DURATION_MIN,
    decimals=2,
    unit="s",
)


SPECS: dict[RowKind, RowSpec] = {
    RowKind.OVERLAYS_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Overlay",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        visibility_icon=_visibility_overlays,
        help_title="Credits Overlays",
        help_description=(
            "Opening and closing credits cards drawn over the visuals.",
        ),
        toggle_preview=_toggle_overlays_preview,
    ),
    RowKind.OVERLAYS_PREVIEW: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="preview",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_overlays_preview,
        apply_horizontal=_apply_overlays_preview,
        choice=bool_choice(lambda s, _d: s.overlays.preview),
        help_title="Overlay Preview",
        help_description=(
            "Holds the cards on screen regardless of the playhead, so you can style them without seeking. Not saved with the project.",
        ),
        blocked_by_section_lock=False,
    ),
    RowKind.OVERLAYS_LOCKED: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="lock",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_overlays_locked,
        apply_horizontal=_apply_overlays_locked,
        choice=bool_choice(lambda s, _d: s.overlays.locked, lock_text),
        help_title="Overlay Lock",
        help_description=(
            "Protects the overlay settings from accidental edits.",
        ),
        blocked_by_section_lock=False,
    ),
    RowKind.OVERLAY_CARD_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="card",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Credits Card",
        help_entries=(
            ("E", "enable/disable"),
        ),
        help_description=(
            "The opening card appears at the start of the song, the closing card near the end.",
        ),
        toggle_enabled=_toggle_overlay_card_enabled,
        parent_group="overlay",
    ),
    RowKind.OVERLAY_CARD_ENABLED: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="enabled",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_overlay_card_enabled,
        apply_horizontal=_apply_overlay_card_enabled,
        choice=bool_choice(lambda s, d: _overlay_card_block(s, d).runtime.enabled),
        help_title="Card Enabled",
        help_description=(
            "Shows or hides this card in playback and renders.",
        ),
        parent_group="overlay",
        blocked_by_section_lock=True,
    ),
    RowKind.OVERLAY_CARD_ANIMATION_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Animation",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Card Animation",
        help_description=(
            "How the card enters and leaves the screen.",
        ),
        parent_group="overlay",
    ),
    RowKind.OVERLAY_CARD_ANIMATION_TYPE: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="type",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_overlay_card_animation_type,
        apply_horizontal=_apply_overlay_card_animation_type,
        choice=options_choice(RENDER_OVERLAY_ANIMATION_TYPES, lambda s, d: _overlay_card_block(s, d).runtime.animation.type, jump=_jump_overlay_card_animation_type),
        help_title="Animation Type",
        help_entries=(("Left/Right", "choose type"),),
        help_description=(
            "The transition used to bring the card on and take it off.",
        ),
        help_mode_entries=RENDER_OVERLAY_ANIMATION_TYPE_HELP_ENTRIES,
        repeatable=True,
        parent_group="overlay_animation",
    ),
    RowKind.OVERLAY_CARD_ANIMATION_SLIDE_DIRECTION: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="slide direction",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_overlay_card_slide_direction,
        apply_horizontal=_apply_overlay_card_slide_direction,
        choice=options_choice(RENDER_OVERLAY_SLIDE_DIRECTIONS, lambda s, d: _overlay_card_block(s, d).runtime.animation.slide_direction, jump=_jump_overlay_card_slide_direction),
        help_title="Slide Direction",
        help_entries=(("Left/Right", "choose direction"),),
        help_description=(
            "The edge the card slides in from. It exits the same way.",
        ),
        help_mode_entries=RENDER_OVERLAY_SLIDE_DIRECTION_HELP_ENTRIES,
        repeatable=True,
        parent_group="overlay_animation",
    ),
    RowKind.OVERLAY_CARD_ANIMATION_DURATION: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="duration",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_overlay_card_animation_duration,
        apply_horizontal=_apply_overlay_card_animation_duration,
        numeric=_ANIMATION_DURATION_ENTRY,
        help_title="Animation Duration",
        help_description=(
            "How long the card takes to come on, and again to go off, in seconds. In a cascade each part of the card takes this long. Longer than half the display time is shortened to fit.",
        ),
        repeatable=True,
        parent_group="overlay_animation",
    ),
    RowKind.OVERLAY_CARD_ANIMATION_EASING: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="easing",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_overlay_card_easing,
        apply_horizontal=_apply_overlay_card_easing,
        choice=options_choice(RENDER_OVERLAY_ANIMATION_EASINGS, lambda s, d: _overlay_card_block(s, d).runtime.animation.easing, jump=_jump_overlay_card_easing),
        help_title="Animation Easing",
        help_entries=(("Left/Right", "choose easing"),),
        help_description=(
            "How the animation speeds up and slows down. In a cascade the title bar always overshoots a little.",
        ),
        help_mode_entries=RENDER_OVERLAY_ANIMATION_EASING_HELP_ENTRIES,
        repeatable=True,
        parent_group="overlay_animation",
    ),
    RowKind.OVERLAY_CARD_PLACEMENT_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Placement",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Card Placement",
        help_description=(
            "Where the card sits on the frame and how big it is. It covers the same share of the frame in the preview and at any render size.",
            "You can also drag the card on the preview: inside it to move it, a corner to scale it, or its left or right side to set its width. Hold Alt to ignore snap.",
            "The grid button on this heading moves the card to a corner, an edge, or the centre.",
            "When its text or scale changes, the card grows away from the edges it is near, so a card in the bottom right grows up and to the left.",
            "The card stays on screen while this page is open. When the song plays through the card's own time, you see its animation instead.",
        ),
        parent_group="overlay",
    ),
    RowKind.OVERLAY_CARD_X: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="x",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_FORMAT_X,
        apply_horizontal=_APPLY_X,
        numeric=_X_ENTRY,
        help_title="X",
        help_description=(
            "Where the middle of the card sits across the frame: 0% is the left edge, 100% the right. The card can hang off an edge, up to its middle.",
        ),
        repeatable=True,
        parent_group="overlay",
    ),
    RowKind.OVERLAY_CARD_Y: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="y",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_FORMAT_Y,
        apply_horizontal=_APPLY_Y,
        numeric=_Y_ENTRY,
        help_title="Y",
        help_description=(
            "Where the middle of the card sits down the frame: 0% is the top edge, 100% the bottom. The card can hang off an edge, up to its middle.",
        ),
        repeatable=True,
        parent_group="overlay",
    ),
    RowKind.OVERLAY_CARD_SCALE: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="scale",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_FORMAT_SCALE,
        apply_horizontal=_APPLY_SCALE,
        numeric=_SCALE_ENTRY,
        help_title="Scale",
        help_description=(
            "The size of the whole card: its text, padding, and border together. At 100% the sizes on this page are pixels on a 1080p frame, and they grow with the render size.",
        ),
        repeatable=True,
        parent_group="overlay",
    ),
    RowKind.OVERLAY_CARD_WRAP_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Text wrapping",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Text Wrapping",
        help_description=(
            "Whether the card's title and body break into more lines to fit a set width.",
        ),
        parent_group="overlay",
    ),
    RowKind.OVERLAY_CARD_WRAP: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="wrap text",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=lambda s, d: on_off_text(_card_wraps(s, d)),
        apply_horizontal=lambda c, d, forward, _large: _overlay_card_controls(
            c, d
        ).set_wrap(forward),
        choice=bool_choice(_card_wraps),
        help_title="Wrap Text",
        help_description=(
            "On holds the card to a set width and breaks longer lines to fit. Off makes it as wide as its longest line, and keeps the width for when you turn it on again. Dragging the card's side on the preview turns it on.",
        ),
        repeatable=True,
        parent_group="overlay",
    ),
    RowKind.OVERLAY_CARD_WRAP_WIDTH: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="wrap width",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_FORMAT_WRAP_WIDTH,
        apply_horizontal=_APPLY_WRAP_WIDTH,
        numeric=_WRAP_WIDTH_ENTRY,
        available=_card_wraps,
        help_title="Wrap Width",
        help_description=(
            "How much of the frame's width the card covers. Dimmed while wrap text is off.",
        ),
        repeatable=True,
        parent_group="overlay",
    ),
    RowKind.OVERLAY_CARD_TITLE_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Title",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Card Title",
        help_description=(
            "Typography and colour of the card's title line.",
        ),
        parent_group="overlay",
    ),
    RowKind.OVERLAY_CARD_TITLE_FONT_SIZE: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="font size",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_overlay_card_title_font_size,
        apply_horizontal=_apply_overlay_card_title_font_size,
        numeric=_TITLE_FONT_SIZE_ENTRY,
        help_title="Title Font Size",
        help_description=(
            "Title text size.",
        ),
        repeatable=True,
        parent_group="overlay_title",
    ),
    RowKind.OVERLAY_CARD_TITLE_FONT: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="font",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_overlay_card_title_font,
        apply_horizontal=_apply_overlay_card_title_font,
        choice=options_choice(overlay_system_fonts, lambda s, d: _overlay_card_block(s, d).runtime.title_font, jump=_jump_overlay_card_title_font),
        fit_strategy=FitStrategy.NONE,
        help_title="Title Font",
        help_description=(
            "Title typeface.",
        ),
        repeatable=True,
        parent_group="overlay_title",
    ),
    RowKind.OVERLAY_CARD_TITLE_MARGIN_BOTTOM: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="margin bottom",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_overlay_card_title_margin_bottom,
        apply_horizontal=_apply_overlay_card_title_margin_bottom,
        numeric=_TITLE_MARGIN_BOTTOM_ENTRY,
        help_title="Title Margin Bottom",
        help_description=(
            "Gap between the title and the body text.",
        ),
        repeatable=True,
        parent_group="overlay_title",
    ),
    RowKind.OVERLAY_CARD_TITLE_TEXT: RowSpec(
        affordance=RowAffordance.VALUE_TEXT,
        panel_label="text",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_overlay_card_title_content,
        apply_action=_apply_overlay_card_title_text_action,
        help_title="Title Text",
        help_entries=(("Enter", "edit title"),),
        help_description=(
            "The card's title.",
        ),
        parent_group="overlay_title",
        blocked_by_section_lock=True,
    ),
    RowKind.OVERLAY_CARD_TITLE_COLOUR: RowSpec(
        affordance=RowAffordance.VALUE_COLOUR,
        panel_label="colour",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_overlay_card_title_colour,
        apply_action=_colour_action("title_colour"),
        colour_target=_colour_target("title_colour"),
        help_title="Title Colour",
        help_entries=(("Enter", "edit hex value"),),
        help_description=(
            "Title text colour, as a hex value.",
        ),
        parent_group="overlay_title",
        blocked_by_section_lock=True,
    ),
    RowKind.OVERLAY_CARD_TITLE_BACKGROUND_COLOUR: RowSpec(
        affordance=RowAffordance.VALUE_COLOUR,
        panel_label="background",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_overlay_card_title_background_colour,
        apply_action=_colour_action("title_background_colour", optional=True),
        colour_target=_colour_target("title_background_colour", optional=True),
        help_title="Title Background",
        help_entries=(("Enter", "edit hex value"),),
        help_description=(
            "Optional fill behind the title, as a hex value.",
        ),
        parent_group="overlay_title",
        blocked_by_section_lock=True,
    ),
    RowKind.OVERLAY_CARD_BODY_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Body",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Card Body",
        help_description=(
            "Typography and colour of the text under the title.",
        ),
        parent_group="overlay",
    ),
    RowKind.OVERLAY_CARD_BODY_FONT_SIZE: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="font size",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_overlay_card_body_font_size,
        apply_horizontal=_apply_overlay_card_body_font_size,
        numeric=_BODY_FONT_SIZE_ENTRY,
        help_title="Body Font Size",
        help_description=(
            "Body text size.",
        ),
        repeatable=True,
        parent_group="overlay_body",
    ),
    RowKind.OVERLAY_CARD_BODY_FONT: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="font",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_overlay_card_body_font,
        apply_horizontal=_apply_overlay_card_body_font,
        choice=options_choice(overlay_system_fonts, lambda s, d: _overlay_card_block(s, d).runtime.body_font, jump=_jump_overlay_card_body_font),
        fit_strategy=FitStrategy.NONE,
        help_title="Body Font",
        help_description=(
            "Body typeface.",
        ),
        repeatable=True,
        parent_group="overlay_body",
    ),
    RowKind.OVERLAY_CARD_BODY_TEXT: RowSpec(
        affordance=RowAffordance.VALUE_TEXT,
        panel_label="text",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_overlay_card_body_content,
        apply_action=_apply_overlay_card_body_text_action,
        help_title="Body Text",
        help_entries=(("Enter", "edit body"),),
        help_description=(
            "The card's body text, which can span several lines, for example artist, track, and label.",
        ),
        parent_group="overlay_body",
        blocked_by_section_lock=True,
    ),
    RowKind.OVERLAY_CARD_BODY_COLOUR: RowSpec(
        affordance=RowAffordance.VALUE_COLOUR,
        panel_label="colour",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_overlay_card_body_colour,
        apply_action=_colour_action("body_colour"),
        colour_target=_colour_target("body_colour"),
        help_title="Body Colour",
        help_entries=(("Enter", "edit hex value"),),
        help_description=(
            "Body text colour, as a hex value.",
        ),
        parent_group="overlay_body",
        blocked_by_section_lock=True,
    ),
    RowKind.OVERLAY_CARD_BODY_BACKGROUND_COLOUR: RowSpec(
        affordance=RowAffordance.VALUE_COLOUR,
        panel_label="background",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_overlay_card_body_background_colour,
        apply_action=_colour_action("body_background_colour", optional=True),
        colour_target=_colour_target("body_background_colour", optional=True),
        help_title="Body Background",
        help_entries=(("Enter", "edit hex value"),),
        help_description=(
            "Optional fill behind the body text, as a hex value.",
        ),
        parent_group="overlay_body",
        blocked_by_section_lock=True,
    ),
    RowKind.OVERLAY_CARD_BACKGROUND_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Background",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Card Background",
        help_description=(
            "The panel behind the card's text: its colour, opacity, and padding.",
        ),
        parent_group="overlay",
    ),
    RowKind.OVERLAY_CARD_OPACITY: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="opacity",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_overlay_card_opacity,
        apply_horizontal=_apply_overlay_card_opacity,
        numeric=_CARD_OPACITY_ENTRY,
        help_title="Background Opacity",
        help_description=(
            "Opacity of the card's background panel.",
        ),
        repeatable=True,
        parent_group="overlay",
    ),
    RowKind.OVERLAY_CARD_BACKGROUND_COLOUR: RowSpec(
        affordance=RowAffordance.VALUE_COLOUR,
        panel_label="colour",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_overlay_card_background_colour,
        apply_action=_colour_action("background_colour"),
        colour_target=_colour_target("background_colour"),
        help_title="Background Colour",
        help_entries=(("Enter", "edit hex value"),),
        help_description=(
            "Card background colour, as a hex value.",
        ),
        parent_group="overlay",
        blocked_by_section_lock=True,
    ),
    RowKind.OVERLAY_CARD_BACKGROUND_PADDING: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="padding",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_overlay_card_background_padding,
        apply_horizontal=_apply_overlay_card_background_padding,
        numeric=_BACKGROUND_PADDING_ENTRY,
        help_title="Background Padding",
        help_description=(
            "Space between the card's border and its text.",
        ),
        repeatable=True,
        parent_group="overlay",
    ),
    RowKind.OVERLAY_CARD_BORDER_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Border",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Card Border",
        help_description=(
            "The line around the card's background panel.",
            "While you set its width or colour, the card's outline and handles on the preview are hidden so you can see it. Point at the card to bring them back.",
        ),
        parent_group="overlay",
    ),
    RowKind.OVERLAY_CARD_BORDER_WIDTH: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="width",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_overlay_card_border_width,
        apply_horizontal=_apply_overlay_card_border_width,
        numeric=_BORDER_WIDTH_ENTRY,
        help_title="Border Width",
        help_description=(
            "Card border thickness.",
        ),
        repeatable=True,
        parent_group="overlay",
    ),
    RowKind.OVERLAY_CARD_BORDER_COLOUR: RowSpec(
        affordance=RowAffordance.VALUE_COLOUR,
        panel_label="colour",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_overlay_card_border_colour,
        apply_action=_colour_action("border_colour"),
        colour_target=_colour_target("border_colour"),
        help_title="Border Colour",
        help_entries=(("Enter", "edit hex value"),),
        help_description=(
            "Card border colour, as a hex value.",
        ),
        parent_group="overlay",
        blocked_by_section_lock=True,
    ),
    RowKind.OVERLAY_CARD_TIME: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="card time",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_overlay_card_time,
        apply_horizontal=_apply_overlay_card_time,
        numeric=_CARD_TIME_ENTRY,
        help_title="Card Time",
        help_description=(
            "When the card appears (opening card) or is gone (closing card), in seconds from the start of the song. The closing card starts at end, the song's last whole second, so its animation finishes before the audio stops; step past the last second to go back to end.",
        ),
        repeatable=True,
        parent_group="overlay_animation",
    ),
    RowKind.OVERLAY_CARD_DISPLAY_TIME: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="display time",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_overlay_card_display_time,
        apply_horizontal=_apply_overlay_card_display_time,
        numeric=_DISPLAY_TIME_ENTRY,
        help_title="Display Time",
        help_description=(
            "How long the card stays up, in seconds, including its animation. 0 keeps it on screen for good once it appears.",
        ),
        repeatable=True,
        parent_group="overlay_animation",
    ),
}
