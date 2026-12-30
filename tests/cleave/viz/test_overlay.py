"""Tests for inspector row colors and the visibility icon."""

from __future__ import annotations

from dataclasses import replace

import pygame

from cleave.layer_order import text_layer_key
from cleave.viz.focus_nav import MainFocus
from cleave.viz.inspector import build_inspector_rows
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_present_renderers import (
    render_power_icon,
    row_value_color_for,
)
from cleave.viz.row_spec import row_panel_label
from cleave.viz.theme import palette
from cleave.viz.tuning_view_state import (
    TextLayerBlock,
    TextLayersBlock,
    TimelineBlock,
    TimelineFadeGroupBlock,
    TuningViewState,
)
from tests.support.text_cards import (
    CARD_1,
    CARD_2,
    card_layers,
    one_clip_group,
    text_look,
    clip_page_ids,
)
from tests.support.viz import (
    make_track_block,
    minimal_view_state,
)


def test_power_icon_is_lit_while_on() -> None:
    pygame.init()
    line_h = 17
    on = render_power_icon(on=True, line_height=line_h)
    off = render_power_icon(on=False, line_height=line_h)
    assert on.get_size() == off.get_size()
    assert on.get_at((1, 1))[:3] == palette().nav_on_bg
    assert off.get_at((1, 1))[3] == 0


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
    """Two cards as the panel sees them."""
    look = text_look(animation_type=animation_type)
    return {
        text_layer_key(layer.id): TextLayerBlock(
            layer, one_clip_group(layer, replace(layer.clips[0], look=look)), 100.0
        )
        for layer in card_layers()
    }


def _inspector_kinds(state, *node_ids: str) -> list[RowKind]:
    return [
        row.descriptor.kind
        for node_id in node_ids
        for row in build_inspector_rows(state, node_id)
        if row.descriptor is not None
    ]


def test_text_inspector_includes_header_and_sub_rows_when_expanded() -> None:
    state = minimal_view_state(text=TextLayersBlock(text_layers=_card_blocks()))
    first = _inspector_kinds(state, *clip_page_ids(CARD_1))
    for kind in (
        RowKind.TEXT_LAYER_TRANSITION_HEADER,
        RowKind.TEXT_LAYER_SPEED_HEADER,
        RowKind.TEXT_LAYER_SCALE,
        RowKind.TEXT_LAYER_TITLE_HEADER,
        RowKind.TEXT_LAYER_BODY_HEADER,
        RowKind.TEXT_LAYER_OPACITY,
        RowKind.TEXT_LAYER_BACKGROUND_COLOUR,
        RowKind.TEXT_LAYER_BACKGROUND_PADDING,
        RowKind.TEXT_LAYER_BORDER_WIDTH,
        RowKind.TEXT_LAYER_BORDER_COLOUR,
        RowKind.TEXT_LAYER_TITLE_FONT_SIZE,
        RowKind.TEXT_LAYER_BODY_FONT_SIZE,
    ):
        assert kind in first
    assert RowKind.TEXT_CLIP_START in first
    assert RowKind.TEXT_CLIP_END in first


def test_text_animation_rows_when_expanded() -> None:
    state = minimal_view_state(
        text=TextLayersBlock(
            text_layers=_card_blocks(animation_type="slide")
        ),
    )
    kinds = _inspector_kinds(state, *clip_page_ids(CARD_1))
    assert RowKind.TEXT_LAYER_ANIMATION_TYPE in kinds
    assert RowKind.TEXT_LAYER_ANIMATION_SLIDE_DIRECTION in kinds


def test_text_animation_hides_slide_direction_for_fade() -> None:
    state = minimal_view_state(
        text=TextLayersBlock(
            text_layers=_card_blocks(animation_type="fade")
        ),
    )
    kinds = _inspector_kinds(state, *clip_page_ids(CARD_1))
    assert RowKind.TEXT_LAYER_ANIMATION_TYPE in kinds
    assert RowKind.TEXT_LAYER_ANIMATION_SLIDE_DIRECTION not in kinds


def test_text_animation_none_shows_only_the_type() -> None:
    state = minimal_view_state(
        text=TextLayersBlock(
            text_layers=_card_blocks(animation_type="none")
        ),
    )
    kinds = _inspector_kinds(state, *clip_page_ids(CARD_1))
    assert RowKind.TEXT_LAYER_ANIMATION_TYPE in kinds
    for kind in (
        RowKind.TEXT_LAYER_ANIMATION_SLIDE_DIRECTION,
        RowKind.TEXT_LAYER_SPEED_HEADER,
        RowKind.TEXT_LAYER_ANIMATION_DURATION,
        RowKind.TEXT_LAYER_ANIMATION_EASING,
    ):
        assert kind not in kinds


def test_text_title_and_body_font_rows_when_expanded() -> None:
    state = minimal_view_state(text=TextLayersBlock(text_layers=_card_blocks()))
    kinds = _inspector_kinds(state, *clip_page_ids(CARD_1))
    for kind in (
        RowKind.TEXT_LAYER_TITLE_FONT_SIZE,
        RowKind.TEXT_LAYER_TITLE_FONT,
        RowKind.TEXT_CLIP_TITLE,
        RowKind.TEXT_LAYER_TITLE_COLOUR,
        RowKind.TEXT_LAYER_TITLE_BACKGROUND_COLOUR,
        RowKind.TEXT_LAYER_TITLE_MARGIN_BOTTOM,
        RowKind.TEXT_LAYER_BODY_FONT_SIZE,
        RowKind.TEXT_LAYER_BODY_FONT,
        RowKind.TEXT_CLIP_BODY,
        RowKind.TEXT_LAYER_BODY_COLOUR,
        RowKind.TEXT_LAYER_BODY_BACKGROUND_COLOUR,
    ):
        assert kind in kinds


def test_a_text_layers_settings_are_on_its_own_pages() -> None:
    state = minimal_view_state(text=TextLayersBlock(text_layers=_card_blocks()))
    first = _inspector_kinds(state, *clip_page_ids(CARD_1))
    second = _inspector_kinds(state, *clip_page_ids(CARD_2))
    assert RowKind.TEXT_LAYER_SCALE in first
    assert RowKind.TEXT_LAYER_SCALE in second
    assert not any(
        kind.name.startswith("TEXT_") for kind in _inspector_kinds(state, "layers")
    )
