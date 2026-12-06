"""Inspector value colors and the timeline visibility icon."""

from __future__ import annotations

from functools import lru_cache

import pygame

from cleave.viz.icon_button import icon_box, ink_origin
from cleave.viz.material_icons import (
    VISIBILITY_GLYPH,
    VISIBILITY_OFF_GLYPH,
    material_font,
    visibility_icon_slot_width,
)
from cleave.viz.row_kinds import RowAffordance, RowDescriptor, RowKind
from cleave.viz.row_spec import (
    FitStrategy,
    ROW_SPECS,
    RowPresentStyle,
    row_available,
    row_blocked_by_section_lock,
    row_spec,
    section_lock_blocks_mutation,
    section_locked,
)
from cleave.viz.row_sections import (
    OVERLAY_SECTION_KINDS,
    POST_FX_BLOOM_KINDS,
    POST_FX_FADE_KINDS,
    POST_FX_MIRROR_KINDS,
    POST_FX_COLOUR_KINDS,
    POST_FX_SECTION_KINDS,
    SECTION_SWITCH_KINDS,
    TIMELINE_SECTION_KINDS,
    WASHOUT_GUARDS_KINDS,
)
from cleave.viz.theme import palette
from cleave.viz.tuning_view_state import TuningViewState


def track_disabled(state: TuningViewState, slot: str) -> bool:
    return not state.tracks[slot].visible


def _descriptor_in_move_mode(state: TuningViewState, desc: RowDescriptor) -> bool:
    if desc.slot is not None and state.move_mode_slot == desc.slot:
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

    if kind is RowKind.TIMELINE_CLIP_PRESET:
        # Lit only while this clip is on screen: the playhead is inside it and
        # the layer shows, whether or not Left/Right can step it.
        if locked_blocked:
            return palette().locked
        clip = (
            None
            if desc.slot is None
            else state.timeline.selected_clips.get(desc.slot)
        )
        if (
            clip is None
            or not state.timeline.enabled
            or desc.slot not in state.tracks
            or track_disabled(state, desc.slot)
            or not clip.start <= state.position_sec < clip.end
        ):
            return palette().disabled
        return palette().value

    if kind in TIMELINE_SECTION_KINDS:
        if not state.timeline.enabled or not row_available(state, desc):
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

    if kind in OVERLAY_SECTION_KINDS:
        overlays = state.overlays
        if desc.card is not None and not getattr(overlays, desc.card).runtime.enabled:
            return palette().disabled

    if kind in POST_FX_FADE_KINDS and not state.post_fx.fade.enabled:
        return palette().disabled

    if kind in POST_FX_BLOOM_KINDS and not state.post_fx.bloom.enabled:
        return palette().disabled

    if kind in POST_FX_MIRROR_KINDS and not state.post_fx.mirror.enabled:
        return palette().disabled

    if kind in POST_FX_COLOUR_KINDS and not state.post_fx.colour.enabled:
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


@lru_cache(maxsize=256)
def _glyph_ink(glyph: str, size: int) -> tuple[int, int, int, int]:
    """Painted bounds of *glyph* at font *size*, relative to its draw origin."""
    rects = pygame.mask.from_surface(
        material_font(size).render(glyph, True, (255, 255, 255))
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
    surf.blit(material_font(side).render(glyph, True, color), (int(x), int(y)))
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


def render_visibility_icon(
    *,
    enabled: bool,
    solo: bool = False,
    override: bool = False,
    line_height: int,
) -> pygame.Surface:
    glyph = VISIBILITY_GLYPH if enabled else VISIBILITY_OFF_GLYPH
    if override:
        color = palette().override_glyph if enabled else palette().override_glyph_off
    elif solo:
        color = palette().on_lit_icon
    elif enabled:
        color = palette().value
    else:
        color = palette().disabled
    bg = palette().solo_bg if solo else palette().override_bg if override else None
    return _icon_button_surface(glyph, color, line_height, bg)
