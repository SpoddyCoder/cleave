"""Inspector value colors and the strip rows' header icons."""

from __future__ import annotations

from functools import lru_cache

import pygame

from cleave.viz.icon_button import icon_box, ink_origin
from cleave.viz.material_icons import (
    DRAG_INDICATOR_GLYPH,
    POWER_GLYPH,
    is_letter_icon,
    material_font,
    visibility_icon_slot_width,
)
from cleave.viz.overlay_primitives import overlay_font
from cleave.viz.row_kinds import RowAffordance, RowDescriptor, RowKind
from cleave.viz.row_spec import (
    FitStrategy,
    ROW_SPECS,
    RowPresentStyle,
    row_available,
    row_blocked_by_section_lock,
    row_spec,
    row_unset,
    section_lock_blocks_mutation,
    section_locked,
)
from cleave.viz.row_sections import (
    ON_SCREEN_KINDS,
    POST_FX_BLOOM_KINDS,
    POST_FX_COLOUR_KINDS,
    POST_FX_FADE_KINDS,
    POST_FX_MIRROR_KINDS,
    POST_FX_SECTION_KINDS,
    SECTION_SWITCH_KINDS,
    TEXT_LAYER_SECTION_KINDS,
    TIMELINE_SECTION_KINDS,
    SPLIT_SCREEN_KINDS,
    WASHOUT_GUARDS_KINDS,
)
from cleave.viz.theme import palette, tuning_ui_metrics
from cleave.viz.tuning_view_state import TuningViewState
from cleave.viz.ui_tint import blit_hover


def track_disabled(state: TuningViewState, slot: str) -> bool:
    """Whether the user's own switch keeps *slot* out. A layer the timeline,
    its stem, or another layer's solo hides is not disabled: its
    settings still apply when it next shows."""
    track = state.tracks[slot]
    return track.switched_off and not track.on_screen.showing


def _descriptor_in_move_mode(state: TuningViewState, desc: RowDescriptor) -> bool:
    if desc.slot is not None and state.moving_row == desc.slot:
        return True
    move = state.move_mode_preset
    if move is None:
        return False
    field = ROW_SPECS.get(desc.kind)
    return (
        field is not None
        and field.present_style == RowPresentStyle.PATH_ICON
        and desc.preset_index is not None
        and desc.slot == move[0]
        and desc.preset_index == move[1]
    )


def row_value_color_for(
    state: TuningViewState, desc: RowDescriptor
) -> tuple[int, int, int]:
    """VALUE-role color for *desc*. Shared by the inspector and timeline."""
    kind = desc.kind
    field = ROW_SPECS.get(kind)
    locked_blocked = section_locked(state, desc) and row_blocked_by_section_lock(kind)
    affordance = row_spec(kind).affordance

    if kind in SECTION_SWITCH_KINDS:
        return palette().locked if locked_blocked else palette().value

    if kind in ON_SCREEN_KINDS:
        # It says why the layer is off, so neither that nor a lock dims it.
        return palette().value

    if kind is RowKind.TIMELINE_CLIP_PRESET:
        # Lit whether or not Left/Right can step it: Enter still picks one.
        if locked_blocked:
            return palette().locked
        clip = (
            None
            if desc.slot is None
            else state.timeline.selected_clips.get(desc.slot)
        )
        if clip is None:
            return palette().disabled
        return palette().value

    if kind in TIMELINE_SECTION_KINDS:
        if not row_available(state, desc):
            return palette().disabled
        if affordance != RowAffordance.COMMAND:
            # Cue rows carry a slot, but the layer's live visibility does not
            # dim them.
            return palette().locked if locked_blocked else palette().value

    if affordance == RowAffordance.COMMAND:
        if (
            field is not None
            and field.present_style == RowPresentStyle.PATH_ICON
            and field.fit_strategy == FitStrategy.PATH
            and state.solo_active
        ):
            return palette().disabled
        if locked_blocked:
            return palette().locked
        return palette().value

    stem = desc.slot

    if kind in TEXT_LAYER_SECTION_KINDS:
        texts = state.text
        if desc.text_layer is not None and not texts.text_layer(desc.text_layer).layer.enabled:
            return palette().disabled
        if not locked_blocked and not row_available(state, desc):
            return palette().disabled

    if kind in POST_FX_FADE_KINDS and not state.post_fx.fade.enabled:
        return palette().disabled

    if kind in POST_FX_BLOOM_KINDS and not state.post_fx.bloom.enabled:
        return palette().disabled

    if kind in POST_FX_MIRROR_KINDS and not state.post_fx.mirror.enabled:
        return palette().disabled

    if kind in POST_FX_COLOUR_KINDS and not state.post_fx.colour.enabled:
        return palette().disabled

    if kind in SPLIT_SCREEN_KINDS and not state.layout.split:
        return palette().disabled

    if kind in WASHOUT_GUARDS_KINDS and not state.layout.washout_guards:
        return palette().disabled

    if (
        affordance == RowAffordance.PATH_PRESET
        and desc.preset_index is None
        and stem is not None
        and state.tracks[stem].preset_empty
    ):
        return palette().disabled

    if _descriptor_in_move_mode(state, desc):
        return palette().move_mode

    if locked_blocked:
        return palette().locked

    if stem is not None and track_disabled(state, stem):
        return palette().disabled

    if (
        affordance == RowAffordance.PATH_PRESET
        and stem is not None
        and desc.preset_index is not None
        and state.tracks[stem].active_preset_list_index == desc.preset_index
    ):
        return palette().highlight

    if row_unset(state, desc):
        return palette().muted

    return palette().value


def inspector_field_colors(
    state: TuningViewState, desc: RowDescriptor
) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    """Label and value colors. Locked blocked rows use locked for both."""
    if section_lock_blocks_mutation(state, desc):
        return palette().locked, palette().locked
    spec = row_spec(desc.kind)
    full_line = spec.present_style in (RowPresentStyle.FULL_LINE, RowPresentStyle.LIST_ITEM)
    label = palette().value if full_line else palette().label
    return label, row_value_color_for(state, desc)


# A letter's font size as a share of its box, for the weight of the icons beside it.
_LETTER_ICON_SCALE = 0.82


def _glyph_font(glyph: str, size: int) -> pygame.font.Font:
    """The icon font at *size*, or the bold text face for a letter (S)."""
    if is_letter_icon(glyph):
        return overlay_font(round(size * _LETTER_ICON_SCALE), bold=True)
    return material_font(size)


@lru_cache(maxsize=256)
def _glyph_ink(glyph: str, size: int) -> tuple[int, int, int, int]:
    """Painted bounds of *glyph* in a box *size* tall, relative to its draw origin."""
    rects = pygame.mask.from_surface(
        _glyph_font(glyph, size).render(glyph, True, (255, 255, 255))
    ).get_bounding_rects()
    if not rects:
        return 0, 0, 0, 0
    ink = rects[0].unionall(rects[1:])
    return ink.x, ink.y, ink.w, ink.h


def _icon_button_surface(
    glyph: str,
    color: tuple[int, int, int],
    line_height: int,
    bg: tuple[int, int, int] | None,
) -> pygame.Surface:
    """A square icon box on a row *line_height* tall, *bg* when lit.

    The glyph is drawn one box tall, so it never overhangs, and its ink is
    centred in the box (``ink_origin``), the same rule as the shell's buttons.
    """
    box = icon_box(0, (0, visibility_icon_slot_width(line_height)))
    side = int(box[2])
    surf = pygame.Surface((side, side), pygame.SRCALPHA)
    if bg is not None:
        surf.fill(bg)
    x, y = ink_origin(box, _glyph_ink(glyph, side))
    surf.blit(_glyph_font(glyph, side).render(glyph, True, color), (int(x), int(y)))
    return surf


def render_header_toggle(
    glyph: str,
    *,
    color: tuple[int, int, int],
    line_height: int,
    bg: tuple[int, int, int] | None = None,
) -> pygame.Surface:
    """A timeline row header button: *glyph* centred in its square box, on *bg* when lit."""
    return _icon_button_surface(glyph, color, line_height, bg)


def render_drag_handle(
    *, color: tuple[int, int, int], width: int, line_height: int
) -> pygame.Surface:
    """A strip row's drag dots, centred in a column *width* wide. They are the
    navigator's size, which is that of its text."""
    size = tuning_ui_metrics().font_size
    surf = pygame.Surface((width, line_height), pygame.SRCALPHA)
    ink = _glyph_ink(DRAG_INDICATOR_GLYPH, size)
    x, y = ink_origin((0, 0, width, line_height), ink)
    surf.blit(
        material_font(size).render(DRAG_INDICATOR_GLYPH, True, color), (int(x), int(y))
    )
    return surf


def render_power_icon(
    *, on: bool, hovered: bool = False, line_height: int
) -> pygame.Surface:
    """A strip row's on/off switch, lit as in the navigator while *on*."""
    if not on:
        color = palette().icon_hover_fg if hovered else palette().muted
        return _icon_button_surface(POWER_GLYPH, color, line_height, None)
    surf = _icon_button_surface(
        POWER_GLYPH, palette().on_lit_icon, line_height, palette().nav_on_bg
    )
    if hovered:
        # The lit square covers the wash the row draws under its buttons.
        surf = surf.copy()
        blit_hover(surf, surf.get_rect())
    return surf
