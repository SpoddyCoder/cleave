"""Tests for inspector row colors and the visibility icon."""

from __future__ import annotations

from dataclasses import replace

import pygame

from cleave.viz.focus_nav import MainFocus
from cleave.viz.inspector import build_inspector_rows
from cleave.viz.overlay_items import text_layer_key, text_layer_look
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_present_renderers import (
    render_visibility_icon,
    row_value_color_for,
)
from cleave.viz.row_spec import row_panel_label
from cleave.viz.theme import palette
from cleave.viz.tuning_view_state import (
    OverlaysBlock,
    TextLayerBlock,
    TimelineBlock,
    TimelineFadeGroupBlock,
    TuningViewState,
)
from tests.support.overlay_cards import CLOSING, OPENING, card_layers
from tests.support.viz import (
    make_track_block,
    minimal_view_state,
)


def test_solo_visibility_icon_uses_red_background() -> None:
    pygame.init()
    line_h = 17
    soloed = render_visibility_icon(enabled=True, solo=True, line_height=line_h)
    normal = render_visibility_icon(enabled=True, solo=False, line_height=line_h)
    assert soloed.get_height() == line_h
    assert soloed.get_width() == normal.get_width()
    assert soloed.get_at((1, 1))[:3] == palette().solo_bg
    assert normal.get_at((normal.get_width() // 2, line_h // 2))[:3] != palette().solo_bg


def test_solo_visibility_icon_disabled_stem_uses_value_not_disabled() -> None:
    pygame.init()
    line_h = 17
    disabled = render_visibility_icon(enabled=False, solo=False, line_height=line_h)
    soloed_off = render_visibility_icon(enabled=False, solo=True, line_height=line_h)
    assert soloed_off.get_at((0, 0))[:3] == palette().solo_bg
    assert pygame.mask.from_surface(soloed_off).count() != pygame.mask.from_surface(
        disabled
    ).count()


def _track(**kwargs: object):
    defaults: dict[str, object] = {
        "stem": "drums",
        "preset_dir_label": "dir",
        "preset_label": "preset.milk",
        "blend_mode": "screen",
        "opacity_pct": 50,
        "audio_gain": 1.0,
        "effects": {},
    }
    defaults.update(kwargs)
    return make_track_block(**defaults)  # type: ignore[arg-type]


def test_locked_stem_row_uses_locked_color() -> None:
    state = minimal_view_state(tracks={"layer_1": _track(locked=True)})
    stem = RowDescriptor(RowKind.TRACK_STEM, slot="layer_1")
    assert row_value_color_for(state, stem) == palette().locked


def test_action_row_value_color() -> None:
    state = minimal_view_state(
        tracks={
            "layer_1": _track(),
            "layer_2": _track(stem="bass"),
        },
        layer_z_order=("layer_1", "layer_2"),
    )
    add_row = RowDescriptor(RowKind.LAYER_MANAGEMENT_DELETE, slot="layer_2")
    delete_row = RowDescriptor(RowKind.LAYER_MANAGEMENT_DELETE, slot="layer_1")
    assert row_value_color_for(state, add_row) == palette().value
    assert row_value_color_for(state, delete_row) == palette().value


def _card_blocks(animation_type: str = "fade") -> dict[str, TextLayerBlock]:
    """The opening and closing cards as the panel sees them."""
    blocks = {}
    for layer in card_layers():
        layer = replace(layer, animation=replace(layer.animation, type=animation_type))
        blocks[text_layer_key(layer.id)] = TextLayerBlock(
            layer, text_layer_look(layer), layer.clips[0], 100.0
        )
    return blocks


def _inspector_kinds(state, node_id: str) -> list[RowKind]:
    rows = build_inspector_rows(state, node_id)
    return [row.descriptor.kind for row in rows if row.descriptor is not None]


def test_overlay_inspector_includes_header_and_sub_rows_when_expanded() -> None:
    state = minimal_view_state(overlays=OverlaysBlock(text_layers=_card_blocks()))
    opening = _inspector_kinds(state, f"overlay.{OPENING}")
    for kind in (
        RowKind.TEXT_LAYER_ANIMATION_HEADER,
        RowKind.TEXT_LAYER_SCALE,
        RowKind.TEXT_LAYER_TITLE_HEADER,
        RowKind.TEXT_LAYER_TEXT_HEADER,
        RowKind.TEXT_LAYER_OPACITY,
        RowKind.TEXT_LAYER_BACKGROUND_COLOUR,
        RowKind.TEXT_LAYER_BACKGROUND_PADDING,
        RowKind.TEXT_LAYER_BORDER_WIDTH,
        RowKind.TEXT_LAYER_BORDER_COLOUR,
        RowKind.TEXT_LAYER_TITLE_FONT_SIZE,
        RowKind.TEXT_LAYER_BODY_FONT_SIZE,
    ):
        assert kind in opening
    assert RowKind.TEXT_CLIP_START in opening
    assert RowKind.TEXT_CLIP_END in opening


def test_overlay_animation_rows_when_expanded() -> None:
    state = minimal_view_state(
        overlays=OverlaysBlock(
            text_layers=_card_blocks(animation_type="slide")
        ),
    )
    kinds = _inspector_kinds(state, f"overlay.{OPENING}")
    assert RowKind.TEXT_LAYER_ANIMATION_TYPE in kinds
    assert RowKind.TEXT_LAYER_ANIMATION_SLIDE_DIRECTION in kinds


def test_overlay_animation_hides_slide_direction_for_fade() -> None:
    state = minimal_view_state(
        overlays=OverlaysBlock(
            text_layers=_card_blocks(animation_type="fade")
        ),
    )
    kinds = _inspector_kinds(state, f"overlay.{OPENING}")
    assert RowKind.TEXT_LAYER_ANIMATION_TYPE in kinds
    assert RowKind.TEXT_LAYER_ANIMATION_SLIDE_DIRECTION not in kinds


def test_overlay_title_and_body_font_rows_when_expanded() -> None:
    state = minimal_view_state(overlays=OverlaysBlock(text_layers=_card_blocks()))
    kinds = _inspector_kinds(state, f"overlay.{OPENING}")
    for kind in (
        RowKind.TEXT_LAYER_TITLE_FONT_SIZE,
        RowKind.TEXT_LAYER_TITLE_FONT,
        RowKind.TEXT_CLIP_TITLE,
        RowKind.TEXT_LAYER_TITLE_COLOUR,
        RowKind.TEXT_LAYER_TITLE_BACKGROUND_COLOUR,
        RowKind.TEXT_LAYER_TITLE_MARGIN_BOTTOM,
        RowKind.TEXT_LAYER_BODY_FONT_SIZE,
        RowKind.TEXT_LAYER_BODY_FONT,
        RowKind.TEXT_CLIP_TEXT,
        RowKind.TEXT_LAYER_BODY_COLOUR,
        RowKind.TEXT_LAYER_BODY_BACKGROUND_COLOUR,
    ):
        assert kind in kinds


def test_overlay_root_has_switches_and_cards_have_settings() -> None:
    state = minimal_view_state(overlays=OverlaysBlock(text_layers=_card_blocks()))
    opening = _inspector_kinds(state, f"overlay.{OPENING}")
    closing = _inspector_kinds(state, f"overlay.{CLOSING}")
    assert RowKind.TEXT_LAYER_SCALE in opening
    assert RowKind.TEXT_LAYER_SCALE in closing
    assert _inspector_kinds(state, "overlay") == [
        RowKind.PAGE_GENERAL_HEADER,
        RowKind.OVERLAYS_PREVIEW,
        RowKind.OVERLAYS_LOCKED,
        RowKind.TEXT_LAYERS_HEADER,
        RowKind.TEXT_LAYER_ITEM,
        RowKind.TEXT_LAYER_ITEM,
    ]
