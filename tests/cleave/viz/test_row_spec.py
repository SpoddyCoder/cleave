"""Tests for the unified RowSpec panel registry."""

from __future__ import annotations

import inspect
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import MagicMock

import pygame
import pytest

from cleave.config_schema.editor import (
    DEFAULT_NOTIFICATION_DISPLAY_SEC,
    DEFAULT_HELP_SIDE,
    DEFAULT_NAVIGATOR_SIDE,
    DEFAULT_UI_SCALE,
    UI_SCALE_MAX,
    UI_SCALE_MIN,
    notification_display_label,
)
from cleave.song_markers import format_marker_time
from cleave.placement import CardPlacement
from cleave.viz.row_kinds import RowAffordance, RowDescriptor, RowKind
from cleave.viz.material_icons import ADD_GLYPH
from cleave.viz.text_items import text_clip_look, with_look
from cleave.viz.theme import (
    set_ui_scale_percent,
    ui_scale_generation,
    ui_scale_percent,
)
from cleave.viz.row_spec import (
    HEADER_ROW_KINDS,
    REPEAT_ROW_KINDS,
    ROW_SPECS,
    TRACK_SUB_ROW_KINDS,
    RowPresentStyle,
    apply_field_action,
    apply_field_horizontal,
    apply_field_toggle_enabled,
    apply_field_toggle_solo,
    apply_field_nav_button,
    format_row_markers,
    format_row_position,
    format_row_value,
    row_label,
    row_dynamic_panel_label,
    row_blocked_by_section_lock,
    row_is_pinned,
    row_is_two_line,
    row_navigable_when_section_locked,
    row_panel_label,
    row_spec,
    row_triggers_layer_delete,
    section_lock_blocks_mutation,
    section_locked,
)
from cleave.viz.tuning_view_state import (
    FadeBlock,
    FadeSideBlock,
    PostFxBlock,
    SettingsBlock,
    TextLayerBlock,
    TextLayersBlock,
    TimelineBlock,
    TimelineFadeGroupBlock,
)
from tests.support.config import TEST_LAYER_STEMS
from tests.support.text_cards import (
    one_clip_group,
    CARD_1,
    CARD_2,
    add_cards,
    card,
    card_layer,
    text_clip,
    text_page_ids,
)
from tests.support.viz import (
    keydown,
    make_controls,
    make_track_block,
    minimal_view_state,
    noop_layer_bindings,
)
from tests.support.preset_list import entries


def _track_lock_state(locked: bool) -> SimpleNamespace:
    return SimpleNamespace(tracks={"layer_1": SimpleNamespace(locked=locked)})

_EXPECTED_REPEAT_ROW_KINDS = frozenset(
    {
        RowKind.SETTINGS_NAVIGATOR_SECTIONS,
        RowKind.SETTINGS_NAVIGATOR_EXPAND_CLICK,
        RowKind.SETTINGS_UI_THEME,
        RowKind.TRACK_PRESET_DIR,
        RowKind.TRACK_PRESET,
        RowKind.TRACK_PRESET_SWITCHING_TRIGGER,
                        RowKind.TRACK_PRESET_DURATION,
        RowKind.TRACK_SOFT_CUT_DURATION,
        RowKind.TRACK_EASTER_EGG,
        RowKind.TRACK_PRESET_START_CLEAN,
                RowKind.TRACK_HARD_CUT_ENABLED,
        RowKind.TRACK_HARD_CUT_DURATION,
        RowKind.TRACK_HARD_CUT_SENSITIVITY,
        RowKind.TRACK_STEM,
        RowKind.MIXER_CHANNEL,
        RowKind.TIMELINE_CLIP_START,
        RowKind.TIMELINE_CLIP_END,
        RowKind.TIMELINE_CLIP_OPACITY,
        RowKind.TRACK_AUDIO_GAIN,
        RowKind.TRACK_MIX_BLEND,
        RowKind.TRACK_COLOUR_HUE,
        RowKind.TRACK_COLOUR_SATURATION,
        RowKind.TRACK_COLOUR_TINT_AMOUNT,
        RowKind.TRACK_EFFECT,
        RowKind.TRACK_PLACED,
        RowKind.TRACK_PLACEMENT_X,
        RowKind.TRACK_PLACEMENT_Y,
        RowKind.TRACK_PLACEMENT_WIDTH,
        RowKind.TRACK_PLACEMENT_HEIGHT,
        RowKind.TRACK_EDGE_SOFTNESS,
        RowKind.TEXT_LAYER_X,
        RowKind.TEXT_LAYER_Y,
        RowKind.TEXT_LAYER_SCALE,
        RowKind.TEXT_LAYER_WRAP,
        RowKind.TEXT_LAYER_WRAP_WIDTH,
        RowKind.TEXT_LAYER_ALIGN,
        RowKind.TEXT_CLIP_START,
        RowKind.TEXT_CLIP_END,
        RowKind.TEXT_LAYER_ANIMATION_TYPE,
        RowKind.TEXT_LAYER_ANIMATION_SLIDE_DIRECTION,
        RowKind.TEXT_LAYER_ANIMATION_DURATION,
        RowKind.TEXT_LAYER_ANIMATION_EASING,
        RowKind.TEXT_LAYER_TITLE_FONT_SIZE,
        RowKind.TEXT_LAYER_TITLE_FONT,
        RowKind.TEXT_LAYER_TITLE_MARGIN_BOTTOM,
        RowKind.TEXT_LAYER_BODY_FONT_SIZE,
        RowKind.TEXT_LAYER_BODY_FONT,
        RowKind.TEXT_LAYER_OPACITY,
        RowKind.TEXT_LAYER_BACKGROUND_PADDING,
        RowKind.TEXT_LAYER_BORDER_WIDTH,
        RowKind.POST_FX_FADE_IN_START,
        RowKind.POST_FX_FADE_IN_END,
        RowKind.POST_FX_FADE_IN_TYPE,
        RowKind.POST_FX_FADE_OUT_START,
        RowKind.POST_FX_FADE_OUT_END,
        RowKind.POST_FX_FADE_OUT_TYPE,
        RowKind.POST_FX_BLOOM_THRESHOLD,
        RowKind.POST_FX_BLOOM_RADIUS,
        RowKind.POST_FX_BLOOM_STRENGTH,
        RowKind.POST_FX_BLOOM_BLEND,
        RowKind.POST_FX_MIRROR_MODE,
        RowKind.POST_FX_MIRROR_SEGMENTS,
        RowKind.POST_FX_MIRROR_ROTATION,
        RowKind.POST_FX_MIRROR_SPIN,
        RowKind.POST_FX_MIRROR_ZOOM,
        RowKind.POST_FX_COLOUR_BRIGHTNESS,
        RowKind.POST_FX_COLOUR_CONTRAST,
        RowKind.POST_FX_COLOUR_SATURATION,
        RowKind.POST_FX_COLOUR_HUE,
        RowKind.POST_FX_COLOUR_TEMPERATURE,
        RowKind.POST_FX_COLOUR_SHADOWS,
        RowKind.POST_FX_COLOUR_MIDTONES,
        RowKind.POST_FX_COLOUR_HIGHLIGHTS,
        RowKind.STACK_HIGHLIGHT_ROLLOFF_MODE,
        RowKind.STACK_HIGHLIGHT_ROLLOFF_CURVE,
        RowKind.STACK_HIGHLIGHT_ROLLOFF_THRESHOLD,
        RowKind.STACK_HIGHLIGHT_ROLLOFF_CEILING,
        RowKind.STACK_HIGHLIGHT_ROLLOFF_STRENGTH,
        RowKind.STACK_HIGHLIGHT_ROLLOFF_SOFTNESS,
        RowKind.STACK_CHROMA_BOOST_MODE,
        RowKind.STACK_CHROMA_BOOST_VARIANT,
        RowKind.STACK_CHROMA_BOOST_AMOUNT,
        RowKind.LAYOUT_PATTERN,
        RowKind.LAYOUT_DENSITY,
        RowKind.LAYOUT_FEATHER,
        RowKind.LAYOUT_INVERT,
        RowKind.LAYOUT_TRANSITION_UNIT,
        RowKind.LAYOUT_TRANSITION,
        RowKind.LAYOUT_SEED,
        RowKind.TIMELINE_STEM_SENSITIVITY,
        RowKind.TIMELINE_STEM_HOLD_BARS,
        RowKind.TIMELINE_STEM_HOLD_SEC,
        RowKind.TIMELINE_STEM_SNAP,
        RowKind.SETTINGS_NAVIGATOR_SIDE,
        RowKind.SETTINGS_HELP_SIDE,
        RowKind.SETTINGS_UI_SCALE,
        RowKind.PRESETS_DARK_THRESHOLD,
        RowKind.PRESETS_WHITEOUT_THRESHOLD,
        RowKind.PRESETS_WHITEOUT_DURATION,
        RowKind.PRESETS_FADED_BRIGHTNESS,
        RowKind.PRESETS_FADED_CONTRAST,
        RowKind.PRESETS_FADED_THRESHOLD,
        RowKind.SETTINGS_UI_NOTIFICATION_DISPLAY,
        RowKind.SETTINGS_AUDIO_LATENCY_MS,
        RowKind.SETTINGS_TAP_LATENCY_MS,
        RowKind.PROJECT_RESOLUTION_WIDTH,
        RowKind.PROJECT_RESOLUTION_HEIGHT,
        RowKind.PROJECT_RENDER_FPS,
        RowKind.PROJECT_RENDER_QUALITY,
        RowKind.PROJECT_RENDER_FORMAT,
        RowKind.PROJECT_RENDER_HDR_PEAK_NITS,
        RowKind.PROJECT_RENDER_SDR_WHITE_NITS,
        RowKind.PROJECT_AUDIO_GAIN_FULL_MIX,
        RowKind.PROJECT_AUDIO_GAIN_STEMS,
        RowKind.TIMELINE_BAR_PHASE,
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
        RowKind.STACK_LIMITER_THRESHOLD,
        RowKind.STACK_LIMITER_RATIO,
        RowKind.STACK_LIMITER_RELEASE,
    }
)


def test_every_row_kind_has_spec() -> None:
    for kind in RowKind:
        assert kind in ROW_SPECS
        assert row_spec(kind) is ROW_SPECS[kind]


def test_header_row_kinds() -> None:
    names = {kind.name for kind in HEADER_ROW_KINDS}
    assert "SETTINGS_HEADER" not in names
    assert "PROJECT_HEADER" not in names
    assert "TRANSPORT" not in names


def test_row_is_pinned() -> None:
    assert row_is_pinned(RowKind.PROJECT_RESOLUTION_HEADER) is True
    assert row_is_pinned(RowKind.PROJECT_RESOLUTION_WIDTH) is True
    assert row_is_pinned(RowKind.SETTINGS_NAVIGATOR_SIDE) is True
    assert row_is_pinned(RowKind.SETTINGS_HELP_SIDE) is True
    assert row_is_pinned(RowKind.SETTINGS_UI_HEADER) is True
    assert row_is_pinned(RowKind.SETTINGS_UI_NOTIFICATION_DISPLAY) is True
    assert row_is_pinned(RowKind.SETTINGS_UI_HIGHLIGHT_NEW_PAGE) is True
    assert row_is_pinned(RowKind.SETTINGS_UI_SHOW_TOOLTIPS) is True
    assert row_is_pinned(RowKind.SETTINGS_GENERAL_ANIMATED_SPLASH) is True
    assert row_is_pinned(RowKind.TRACK_HEADER) is False
    assert row_is_pinned(RowKind.TEXT_LAYER_HEADER) is False


def test_repeat_row_kinds() -> None:
    assert REPEAT_ROW_KINDS == _EXPECTED_REPEAT_ROW_KINDS


def test_text_title_text_is_locked_action() -> None:
    spec = row_spec(RowKind.TEXT_CLIP_TITLE)
    assert spec.affordance == RowAffordance.VALUE_TEXT
    assert spec.present_style == RowPresentStyle.LABELED_VALUE
    assert spec.apply_action is not None
    assert spec.blocked_by_section_lock is True
    assert spec.panel_label == "title"
    assert spec.parent_group == "text_layer"


def test_text_title_colour_is_locked_action() -> None:
    spec = row_spec(RowKind.TEXT_LAYER_TITLE_COLOUR)
    assert spec.affordance == RowAffordance.VALUE_COLOUR
    assert spec.present_style == RowPresentStyle.LABELED_VALUE
    assert spec.apply_action is not None
    assert spec.blocked_by_section_lock is True
    assert spec.panel_label == "colour"
    assert spec.parent_group == "text_layer_title"


def test_text_remaining_colour_rows_are_locked_actions() -> None:
    for kind, label, group in (
        (
            RowKind.TEXT_LAYER_TITLE_BACKGROUND_COLOUR,
            "background",
            "text_layer_title",
        ),
        (
            RowKind.TEXT_LAYER_BODY_COLOUR,
            "colour",
            "text_layer_body",
        ),
        (
            RowKind.TEXT_LAYER_BODY_BACKGROUND_COLOUR,
            "background",
            "text_layer_body",
        ),
        (
            RowKind.TEXT_LAYER_BACKGROUND_COLOUR,
            "colour",
            "text_layer",
        ),
        (
            RowKind.TEXT_LAYER_BORDER_COLOUR,
            "colour",
            "text_layer",
        ),
    ):
        spec = row_spec(kind)
        assert spec.affordance == RowAffordance.VALUE_COLOUR
        assert spec.present_style == RowPresentStyle.LABELED_VALUE
        assert spec.apply_action is not None
        assert spec.blocked_by_section_lock is True
        assert spec.panel_label == label
        assert spec.parent_group == group


def test_text_scale_and_padding_are_value_steps() -> None:
    for kind, label in (
        (RowKind.TEXT_LAYER_SCALE, "scale"),
        (RowKind.TEXT_LAYER_BACKGROUND_PADDING, "padding"),
    ):
        spec = row_spec(kind)
        assert spec.affordance == RowAffordance.VALUE_STEP
        assert spec.present_style == RowPresentStyle.LABELED_VALUE
        assert spec.repeatable is True
        assert spec.format_value is not None
        assert spec.apply_horizontal is not None
        assert spec.panel_label == label
        assert spec.parent_group == "text_layer"


def test_text_body_text_is_locked_action() -> None:
    spec = row_spec(RowKind.TEXT_CLIP_BODY)
    assert spec.affordance == RowAffordance.VALUE_TEXT
    assert spec.present_style == RowPresentStyle.LABELED_VALUE
    assert spec.apply_action is not None
    assert spec.blocked_by_section_lock is True
    assert spec.panel_label == "body"
    assert spec.parent_group == "text_layer"


def test_parent_group_on_row_specs() -> None:
    assert row_spec(RowKind.TRACK_STEM).parent_group == "track"
    assert row_spec(RowKind.TEXT_LAYER_SCALE).parent_group == (
        "text_layer"
    )
    assert row_spec(RowKind.TEXT_LAYER_TITLE_FONT).parent_group == (
        "text_layer_title"
    )
    assert row_spec(RowKind.TEXT_LAYER_TITLE_COLOUR).parent_group == (
        "text_layer_title"
    )
    assert row_spec(RowKind.TEXT_LAYER_TITLE_BACKGROUND_COLOUR).parent_group == (
        "text_layer_title"
    )
    assert row_spec(RowKind.TEXT_LAYER_BODY_FONT).parent_group == (
        "text_layer_body"
    )
    assert row_spec(RowKind.TEXT_CLIP_BODY).parent_group == (
        "text_layer"
    )
    assert row_spec(RowKind.TEXT_LAYER_BODY_COLOUR).parent_group == (
        "text_layer_body"
    )
    assert row_spec(RowKind.TEXT_LAYER_BODY_BACKGROUND_COLOUR).parent_group == (
        "text_layer_body"
    )
    assert row_spec(RowKind.TEXT_LAYER_BACKGROUND_COLOUR).parent_group == (
        "text_layer"
    )
    assert row_spec(RowKind.TEXT_LAYER_BACKGROUND_PADDING).parent_group == (
        "text_layer"
    )
    assert row_spec(RowKind.TEXT_LAYER_BORDER_COLOUR).parent_group == (
        "text_layer"
    )
    assert row_spec(RowKind.POST_FX_FADE_HEADER).parent_group == "post_fx"
    assert row_spec(RowKind.POST_FX_FADE_IN_HEADER).parent_group == (
        "post_fx_fade"
    )
    assert row_spec(RowKind.POST_FX_FADE_IN_START).parent_group == (
        "post_fx_fade_in"
    )
    assert row_spec(RowKind.POST_FX_FADE_OUT_HEADER).parent_group == (
        "post_fx_fade"
    )
    assert row_spec(RowKind.POST_FX_FADE_OUT_END).parent_group == (
        "post_fx_fade_out"
    )
    assert row_spec(RowKind.SETTINGS_AUDIO_LATENCY_MS).parent_group == (
        "settings_latency"
    )
    assert row_spec(RowKind.SETTINGS_LATENCY_HEADER).parent_group == "settings"
    assert row_spec(RowKind.SETTINGS_NAVIGATOR_SIDE).parent_group == "settings_ui"
    assert row_spec(RowKind.SETTINGS_HELP_SIDE).parent_group == "settings_ui"
    assert row_spec(RowKind.TRACK_MIXER_NOTE).affordance == RowAffordance.DISPLAY


def test_track_sub_row_kinds() -> None:
    assert TRACK_SUB_ROW_KINDS == frozenset(
        {
            RowKind.TRACK_ENABLED,
            RowKind.TRACK_SOLO,
            RowKind.TRACK_LOCKED,
            RowKind.TRACK_NAME,
            RowKind.TRACK_ON_SCREEN,
            RowKind.TRACK_IN_SPLIT,
            RowKind.TRACK_POST_FX,
            RowKind.TRACK_MILKDROP_PRESET_HEADER,
            RowKind.TRACK_PRESET_DIR,
            RowKind.TRACK_PRESET,
            RowKind.TRACK_PRESET_SWITCHING_TRIGGER,
            RowKind.TRACK_PRESET_SWITCHING_RESUME,
            RowKind.TRACK_PRESET_SWITCHING_SUMMARY,
            RowKind.TRACK_PRESET_LIST,
            RowKind.TRACK_PRESET_LIST_ITEM,
            RowKind.TRACK_PRESET_DURATION,
            RowKind.TRACK_SOFT_CUT_DURATION,
            RowKind.TRACK_EASTER_EGG,
            RowKind.TRACK_PRESET_START_CLEAN,
            RowKind.TRACK_HARD_CUT_ENABLED,
            RowKind.TRACK_HARD_CUT_DURATION,
            RowKind.TRACK_HARD_CUT_SENSITIVITY,
            RowKind.TRACK_STEM,
            RowKind.TRACK_MIXER_NOTE,
            RowKind.TRACK_AUDIO_GAIN,
            RowKind.TRACK_MIX_BLEND,
            RowKind.TRACK_EFFECTS_HEADER,
            RowKind.TRACK_COLOUR_HUE,
            RowKind.TRACK_COLOUR_SATURATION,
            RowKind.TRACK_COLOUR_TINT,
            RowKind.TRACK_COLOUR_TINT_AMOUNT,
            RowKind.TRACK_EFFECT,
            RowKind.TRACK_PLACEMENT_HEADER,
            RowKind.TRACK_PLACED,
            RowKind.TRACK_PLACEMENT_X,
            RowKind.TRACK_PLACEMENT_Y,
            RowKind.TRACK_PLACEMENT_WIDTH,
            RowKind.TRACK_PLACEMENT_HEIGHT,
            RowKind.TRACK_EDGE_SOFTNESS,
            RowKind.LAYER_MANAGEMENT_DELETE,
        }
    )


def test_locked_navigable_sub_row_kinds() -> None:
    navigable = frozenset(
        k for k in TRACK_SUB_ROW_KINDS if row_navigable_when_section_locked(k)
    )
    assert navigable == frozenset(
        {
            RowKind.TRACK_MILKDROP_PRESET_HEADER,
            RowKind.TRACK_PRESET_LIST,
            RowKind.TRACK_EFFECTS_HEADER,
            RowKind.TRACK_PLACEMENT_HEADER,
            RowKind.LAYER_MANAGEMENT_DELETE,
        }
    )


def test_track_value_rows_blocked_by_section_lock() -> None:
    blocked = frozenset(
        k for k in TRACK_SUB_ROW_KINDS if row_blocked_by_section_lock(k)
    )
    assert blocked == frozenset(
        {
            RowKind.TRACK_ENABLED,
            RowKind.TRACK_NAME,
            RowKind.TRACK_IN_SPLIT,
            RowKind.TRACK_PRESET_DIR,
            RowKind.TRACK_PRESET,
            RowKind.TRACK_PRESET_SWITCHING_TRIGGER,
            RowKind.TRACK_PRESET_DURATION,
            RowKind.TRACK_SOFT_CUT_DURATION,
            RowKind.TRACK_EASTER_EGG,
            RowKind.TRACK_PRESET_START_CLEAN,
            RowKind.TRACK_HARD_CUT_ENABLED,
            RowKind.TRACK_HARD_CUT_DURATION,
            RowKind.TRACK_HARD_CUT_SENSITIVITY,
            RowKind.TRACK_STEM,
            RowKind.TRACK_AUDIO_GAIN,
            RowKind.TRACK_MIX_BLEND,
            RowKind.TRACK_COLOUR_HUE,
            RowKind.TRACK_COLOUR_SATURATION,
            RowKind.TRACK_COLOUR_TINT,
            RowKind.TRACK_COLOUR_TINT_AMOUNT,
            RowKind.TRACK_EFFECT,
            RowKind.TRACK_PLACED,
            RowKind.TRACK_PLACEMENT_X,
            RowKind.TRACK_PLACEMENT_Y,
            RowKind.TRACK_PLACEMENT_WIDTH,
            RowKind.TRACK_PLACEMENT_HEIGHT,
            RowKind.TRACK_EDGE_SOFTNESS,
            RowKind.TRACK_PRESET_LIST_ITEM,
            RowKind.TRACK_PRESET_SWITCHING_RESUME,
        }
    )
    for kind in blocked:
        desc = RowDescriptor(kind, slot="layer_1")
        assert section_lock_blocks_mutation(_track_lock_state(True), desc) is True
        assert section_lock_blocks_mutation(_track_lock_state(False), desc) is False


def test_only_page_headers_navigable_when_section_locked() -> None:
    navigable_when_locked = {
        RowKind.TRACK_MILKDROP_PRESET_HEADER,
        RowKind.TRACK_PRESET_LIST,
        RowKind.TRACK_EFFECTS_HEADER,
        RowKind.TRACK_PLACEMENT_HEADER,
        RowKind.LAYER_MANAGEMENT_DELETE,
    }
    for kind in TRACK_SUB_ROW_KINDS:
        assert row_navigable_when_section_locked(kind) == (kind in navigable_when_locked)


def test_preset_list_actions_are_action_rows() -> None:
    for kind in (
        RowKind.TRACK_PRESET_SWITCHING_RESUME,
    ):
        assert row_spec(kind).affordance == RowAffordance.COMMAND


def _render_lock_state(
    *, text: bool = False, post_fx: bool = False, timeline: bool = False
) -> SimpleNamespace:
    return SimpleNamespace(
        text=SimpleNamespace(
            text_layers=[replace(card_layer("card_1"), locked=text), card_layer("card_2")]
        ),
        post_fx=SimpleNamespace(locked=post_fx),
        timeline=SimpleNamespace(locked=timeline),
    )


def test_render_value_children_blocked_by_section_lock() -> None:
    assert row_blocked_by_section_lock(RowKind.TEXT_LAYER_SCALE) is True
    assert row_blocked_by_section_lock(RowKind.TEXT_LAYER_TITLE_FONT) is True
    assert row_blocked_by_section_lock(RowKind.TEXT_CLIP_TITLE) is True
    assert row_blocked_by_section_lock(RowKind.TEXT_LAYER_TITLE_COLOUR) is True
    assert row_blocked_by_section_lock(
        RowKind.TEXT_LAYER_TITLE_BACKGROUND_COLOUR
    ) is True
    assert row_blocked_by_section_lock(RowKind.TEXT_CLIP_BODY) is True
    assert row_blocked_by_section_lock(RowKind.TEXT_LAYER_BODY_COLOUR) is True
    assert row_blocked_by_section_lock(
        RowKind.TEXT_LAYER_BODY_BACKGROUND_COLOUR
    ) is True
    assert row_blocked_by_section_lock(
        RowKind.TEXT_LAYER_BACKGROUND_COLOUR
    ) is True
    assert row_blocked_by_section_lock(
        RowKind.TEXT_LAYER_BACKGROUND_PADDING
    ) is True
    assert row_blocked_by_section_lock(RowKind.TEXT_LAYER_BORDER_COLOUR) is True
    assert row_blocked_by_section_lock(RowKind.POST_FX_FADE_IN_START) is True
    assert row_blocked_by_section_lock(RowKind.STACK_CHROMA_BOOST_AMOUNT) is True
    assert row_blocked_by_section_lock(RowKind.TIMELINE_GENERATE) is True
    assert row_blocked_by_section_lock(RowKind.TIMELINE_BAR_PHASE) is True
    assert row_blocked_by_section_lock(RowKind.TIMELINE_BAR_PHASE_MOVES) is True
    assert row_blocked_by_section_lock(RowKind.TIMELINE_BAR_PHASE_OFF_GRID) is True
    assert row_blocked_by_section_lock(RowKind.TIMELINE_SNAP_CLIPS) is True
    assert row_blocked_by_section_lock(RowKind.TIMELINE_SNAP_SONG_MARKERS) is True
    assert row_blocked_by_section_lock(RowKind.SONG_MARKER_ITEM) is True
    assert row_blocked_by_section_lock(RowKind.SONG_MARKERS_HEADER) is False
    assert row_blocked_by_section_lock(RowKind.TIMELINE_BEAT_BAR_GRID_HEADER) is False


def test_render_headers_navigable_when_section_locked() -> None:
    for kind in (
        RowKind.TEXT_LAYER_HEADER,
        RowKind.POST_FX_HEADER,
        RowKind.TIMELINE_HEADER,
        RowKind.TEXT_LAYER_TITLE_HEADER,
        RowKind.STACK_CHROMA_BOOST_HEADER,
        RowKind.SONG_MARKERS_HEADER,
        RowKind.TIMELINE_BEAT_BAR_GRID_HEADER,
    ):
        assert row_navigable_when_section_locked(kind) is True
    assert row_navigable_when_section_locked(RowKind.TEXT_LAYER_SCALE) is False
    assert row_navigable_when_section_locked(RowKind.TIMELINE_GENERATE) is False
    assert row_navigable_when_section_locked(RowKind.SONG_MARKER_ITEM) is False


def test_section_locked_resolves_render_sections() -> None:
    text_desc = RowDescriptor(RowKind.TEXT_LAYER_SCALE, text_layer=CARD_1)
    other_desc = RowDescriptor(RowKind.TEXT_LAYER_SCALE, text_layer=CARD_2)
    post_fx_desc = RowDescriptor(RowKind.POST_FX_FADE_IN_START)
    timeline_desc = RowDescriptor(RowKind.TIMELINE_GENERATE)
    assert section_locked(_render_lock_state(text=True), text_desc) is True
    assert section_locked(_render_lock_state(text=True), other_desc) is False
    assert section_locked(_render_lock_state(), text_desc) is False
    assert section_locked(_render_lock_state(post_fx=True), post_fx_desc) is True
    assert section_locked(_render_lock_state(timeline=True), timeline_desc) is True


def test_section_locked_reads_session_timeline_attribute() -> None:
    session_like = SimpleNamespace(
        text=SimpleNamespace(text_layers=[]),
        post_fx=SimpleNamespace(locked=False),
        timeline=SimpleNamespace(locked=True),
    )
    assert section_locked(session_like, RowDescriptor(RowKind.TIMELINE_GENERATE)) is True


def test_section_locked_ignored_in_preset_curation() -> None:
    state = SimpleNamespace(
        settings=SimpleNamespace(editor_mode="preset_curation"),
        tracks={"layer_1": SimpleNamespace(locked=True)},
        text=SimpleNamespace(
            text_layers=[replace(card_layer("card_1"), locked=True)]
        ),
        post_fx=SimpleNamespace(locked=True),
        timeline=SimpleNamespace(locked=True),
    )
    assert (
        section_locked(state, RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1"))
        is False
    )
    assert (
        section_locked(
            state, RowDescriptor(RowKind.TEXT_LAYER_SCALE, text_layer=CARD_1)
        )
        is False
    )


def test_row_triggers_layer_delete_for_track_rows_only() -> None:
    assert row_triggers_layer_delete(RowKind.TRACK_HEADER) is True
    assert row_triggers_layer_delete(RowKind.LAYER_MANAGEMENT_DELETE) is True
    assert row_triggers_layer_delete(RowKind.LAYER_MANAGEMENT_ADD) is False
    assert row_triggers_layer_delete(RowKind.TEXT_LAYER_HEADER) is False


def test_row_panel_label_names_a_track_effect() -> None:
    desc = RowDescriptor(
        RowKind.TRACK_EFFECT,
        slot="layer_1",
        effect_id="kaleido",
        driver_slug="kick",
    )

    assert row_panel_label(desc.kind, desc) == "kaleido (kick)"


def test_row_panel_label_settings_header() -> None:
    assert row_panel_label(RowKind.PROJECT_SETTINGS_HEADER) == "Settings"
    assert row_panel_label(RowKind.PROJECT_RESOLUTION_HEADER) == "Resolution"
    assert row_panel_label(RowKind.PROJECT_AUDIO_GAIN_HEADER) == "Default audio gain"


def test_format_row_value_settings() -> None:
    state = minimal_view_state(
        settings=SettingsBlock(
            navigator_side="right",
            help_side="left",
            notification_display_sec=0,
        ),
    )
    assert (
        format_row_value(state, RowDescriptor(RowKind.SETTINGS_NAVIGATOR_SIDE))
        == "right"
    )
    assert (
        format_row_value(state, RowDescriptor(RowKind.SETTINGS_HELP_SIDE))
        == "left"
    )
    assert (
        format_row_value(state, RowDescriptor(RowKind.SETTINGS_UI_NOTIFICATION_DISPLAY))
        == notification_display_label(0)
    )
    scaled = minimal_view_state(settings=SettingsBlock(ui_scale=120))
    assert (
        format_row_value(scaled, RowDescriptor(RowKind.SETTINGS_UI_SCALE))
        == "120%"
    )


def test_format_row_value_track_and_render() -> None:
    layer = card_layer("card_1", text_clip(1.0, 2.0, "X\nY\rZ", "A\nB\rC"))
    look = replace(
        text_clip_look(layer.clips[0]),
        placement=CardPlacement("left", 0.123, 0.5, 1.5, True, 0.4),
        opacity_pct=80,
        title_colour=(255, 0, 0),
        title_background_colour=(0, 255, 0),
        body_colour=(0, 0, 255),
        body_background_colour=None,
        background_colour=(1, 2, 3),
        border_colour=(4, 5, 6),
        background_padding=20,
    )
    layer = replace(layer, clips=(with_look(layer.clips[0], look),))
    state = minimal_view_state(
        tracks={
            "layer_1": make_track_block(
                stem=TEST_LAYER_STEMS["layer_1"],
                preset_dir_label="dir",
                preset_label="preset.milk",
                blend_mode="add",
                opacity_pct=75,
                audio_gain=1.25,
                effects={},
                preset_switching="on",
                preset_switching_trigger="timer",
                preset_duration=45.0,
            )
        },
        text=TextLayersBlock(
            text_layers={CARD_1: TextLayerBlock(layer, one_clip_group(layer), 100.0)}
        ),
        post_fx=PostFxBlock(
            fade=FadeBlock(fade_in=FadeSideBlock(start=2.5))),
    )
    slot_desc = RowDescriptor(RowKind.TRACK_MIXER_NOTE, slot="layer_1")
    assert format_row_value(state, slot_desc).startswith("add, ")
    mode_desc = RowDescriptor(RowKind.TRACK_PRESET_SWITCHING_TRIGGER, slot="layer_1")
    assert format_row_value(state, mode_desc) == "timer"
    duration_desc = RowDescriptor(RowKind.TRACK_PRESET_DURATION, slot="layer_1")
    assert format_row_value(state, duration_desc) == "45s"
    assert format_row_value(
        state,
        RowDescriptor(RowKind.TEXT_LAYER_SCALE, text_layer=CARD_1),
    ) == "150%"
    assert format_row_value(
        state,
        RowDescriptor(RowKind.TEXT_CLIP_TITLE, text_layer=CARD_1),
    ) == "A B C"
    assert format_row_value(
        state,
        RowDescriptor(RowKind.TEXT_LAYER_TITLE_COLOUR, text_layer=CARD_1),
    ) == "#ff0000"
    assert format_row_value(
        state,
        RowDescriptor(
            RowKind.TEXT_LAYER_TITLE_BACKGROUND_COLOUR, text_layer=CARD_1
        ),
    ) == "#00ff00"
    assert format_row_value(
        state,
        RowDescriptor(RowKind.TEXT_CLIP_BODY, text_layer=CARD_1),
    ) == "X Y Z"
    assert format_row_value(
        state,
        RowDescriptor(RowKind.TEXT_LAYER_BODY_COLOUR, text_layer=CARD_1),
    ) == "#0000ff"
    assert format_row_value(
        state,
        RowDescriptor(
            RowKind.TEXT_LAYER_BODY_BACKGROUND_COLOUR, text_layer=CARD_1
        ),
    ) == "none"
    assert format_row_value(
        state,
        RowDescriptor(
            RowKind.TEXT_LAYER_BACKGROUND_COLOUR, text_layer=CARD_1
        ),
    ) == "#010203"
    assert format_row_value(
        state,
        RowDescriptor(RowKind.TEXT_LAYER_BORDER_COLOUR, text_layer=CARD_1),
    ) == "#040506"
    for kind, value in (
        (RowKind.TEXT_LAYER_X, "32.3%"),
        (RowKind.TEXT_LAYER_Y, "50%"),
        (RowKind.TEXT_LAYER_SCALE, "150%"),
        (RowKind.TEXT_LAYER_WRAP, "on"),
        (RowKind.TEXT_LAYER_WRAP_WIDTH, "40%"),
    ):
        assert (
            format_row_value(state, RowDescriptor(kind, text_layer=CARD_1)) == value
        )
    assert format_row_value(
        state,
        RowDescriptor(
            RowKind.TEXT_LAYER_BACKGROUND_PADDING, text_layer=CARD_1
        ),
    ) == "20px"
    assert (
        format_row_value(
            state,
            RowDescriptor(RowKind.TEXT_LAYER_OPACITY, text_layer=CARD_1),
        )
        == "80%"
    )
    assert format_row_value(
        state, RowDescriptor(RowKind.POST_FX_FADE_IN_START)
    ) == ("2.5s")
    assert format_row_value(
        state, RowDescriptor(RowKind.STACK_HIGHLIGHT_ROLLOFF_THRESHOLD)
    ) == "82%"
    assert format_row_value(
        state, RowDescriptor(RowKind.STACK_HIGHLIGHT_ROLLOFF_MODE)
    ) == "composite"


def test_apply_field_horizontal_display_row_is_not_editable() -> None:
    controls = make_controls()
    assert (
        apply_field_horizontal(
            controls,
            RowDescriptor(RowKind.TRACK_MIXER_NOTE, slot="layer_1"),
            True,
            False,
        )
        is False
    )


def test_apply_field_horizontal_unknown_kind_returns_false() -> None:
    controls = make_controls()
    assert (
        apply_field_horizontal(
            controls, RowDescriptor(RowKind.LAYER_MANAGEMENT_ADD), True, False
        )
        is False
    )


def test_apply_field_horizontal_cycles_column_sides() -> None:
    controls = make_controls()
    navigator = RowDescriptor(RowKind.SETTINGS_NAVIGATOR_SIDE)
    help_side = RowDescriptor(RowKind.SETTINGS_HELP_SIDE)
    assert controls.cfg.editor.navigator_side == DEFAULT_NAVIGATOR_SIDE
    assert controls.cfg.editor.help_side == DEFAULT_HELP_SIDE

    assert apply_field_horizontal(controls, navigator, False, False) is True
    assert controls.cfg.editor.navigator_side == "left"
    assert controls.cfg.editor.help_side == DEFAULT_HELP_SIDE

    apply_field_horizontal(controls, navigator, True, False)
    assert controls.cfg.editor.navigator_side == DEFAULT_NAVIGATOR_SIDE

    assert apply_field_horizontal(controls, help_side, False, False) is True
    assert controls.cfg.editor.help_side == "left"
    assert controls.cfg.editor.navigator_side == DEFAULT_NAVIGATOR_SIDE


def test_apply_field_horizontal_mixer_channel_steps_opacity() -> None:
    controls = make_controls(("layer_1",))
    desc = RowDescriptor(RowKind.MIXER_CHANNEL, slot="layer_1")
    controls.session.layers["layer_1"].opacity_pct = 50

    assert apply_field_horizontal(controls, desc, True, False) is True
    assert controls.session.layers["layer_1"].opacity_pct == 51
    assert apply_field_horizontal(controls, desc, False, True) is True
    assert controls.session.layers["layer_1"].opacity_pct == 41


def test_apply_field_horizontal_text_opacity() -> None:
    controls = make_controls()
    add_cards(controls.session)
    desc = RowDescriptor(RowKind.TEXT_LAYER_OPACITY, text_layer=CARD_1)
    before = card(controls.session).opacity_pct

    assert apply_field_horizontal(controls, desc, True, False) is True
    assert card(controls.session).opacity_pct == before + 1


def test_apply_field_horizontal_text_background_padding() -> None:
    controls = make_controls()
    add_cards(controls.session)
    desc = RowDescriptor(
        RowKind.TEXT_LAYER_BACKGROUND_PADDING, text_layer=CARD_1
    )
    before = card(controls.session).background_padding

    assert apply_field_horizontal(controls, desc, True, False) is True
    assert (
        card(controls.session).background_padding == before + 1
    )


def test_text_cards_share_kinds_and_isolate_runtime() -> None:
    from cleave.viz.inspector import build_inspector_rows

    controls = make_controls()
    add_cards(controls.session)
    view = controls.build_view_state(paused=False)
    first_desc = RowDescriptor(
        RowKind.TEXT_LAYER_SCALE, text_layer=CARD_1
    )
    second_desc = RowDescriptor(
        RowKind.TEXT_LAYER_SCALE, text_layer=CARD_2
    )
    assert first_desc.kind == RowKind.TEXT_LAYER_SCALE
    assert second_desc.kind == RowKind.TEXT_LAYER_SCALE
    assert first_desc.text_layer == CARD_1
    assert second_desc.text_layer == CARD_2
    assert first_desc != second_desc
    cards = {
        row.descriptor.text_layer
        for node_id in (*text_page_ids(CARD_1), *text_page_ids(CARD_2))
        for row in build_inspector_rows(view, node_id)
        if row.descriptor is not None
        and row.descriptor.kind is RowKind.TEXT_LAYER_SCALE
    }
    assert cards == {CARD_1, CARD_2}

    first_before = card(controls.session).placement
    second_before = card(controls.session, "card_2").placement
    assert apply_field_horizontal(controls, first_desc, True, False) is True
    assert card(controls.session).placement != first_before
    assert card(controls.session, "card_2").placement == second_before
    assert apply_field_horizontal(controls, second_desc, True, False) is True
    assert card(controls.session, "card_2").placement != second_before


def test_apply_field_horizontal_adjusts_notification_display() -> None:
    controls = make_controls()
    desc = RowDescriptor(RowKind.SETTINGS_UI_NOTIFICATION_DISPLAY)
    assert (
        controls.cfg.editor.notification_display_sec
        == DEFAULT_NOTIFICATION_DISPLAY_SEC
    )

    apply_field_horizontal(controls, desc, True, False)
    assert (
        controls.cfg.editor.notification_display_sec
        == DEFAULT_NOTIFICATION_DISPLAY_SEC + 1
    )

    apply_field_horizontal(controls, desc, False, True)
    assert (
        controls.cfg.editor.notification_display_sec
        == DEFAULT_NOTIFICATION_DISPLAY_SEC + 1 - 5
    )


def test_apply_field_horizontal_steps_ui_scale_and_applies_live() -> None:
    controls = make_controls()
    desc = RowDescriptor(RowKind.SETTINGS_UI_SCALE)
    generation = ui_scale_generation()
    try:
        apply_field_horizontal(controls, desc, True, False)
        assert controls.cfg.editor.ui_scale == DEFAULT_UI_SCALE + 10
        assert ui_scale_percent() == DEFAULT_UI_SCALE + 10
        assert ui_scale_generation() == generation + 1
        apply_field_horizontal(controls, desc, True, True)
        assert controls.cfg.editor.ui_scale == DEFAULT_UI_SCALE + 60
        for _ in range(10):
            apply_field_horizontal(controls, desc, True, True)
        assert controls.cfg.editor.ui_scale == UI_SCALE_MAX
        for _ in range(20):
            apply_field_horizontal(controls, desc, False, True)
        assert controls.cfg.editor.ui_scale == UI_SCALE_MIN
    finally:
        set_ui_scale_percent(DEFAULT_UI_SCALE)


def test_apply_field_horizontal_via_controls_keydown() -> None:
    from tests.support.viz import press_main_row

    controls = make_controls()
    controls.focus_descriptor = RowDescriptor(RowKind.SETTINGS_NAVIGATOR_SIDE)
    before = controls.cfg.editor.navigator_side

    press_main_row(controls, keydown(pygame.K_LEFT))
    assert controls.cfg.editor.navigator_side != before


def test_format_row_value_timeline_cuts() -> None:
    state = minimal_view_state(
        timeline=TimelineBlock(
            hard_cut_fades=TimelineFadeGroupBlock(
                enabled=True,
                fade_in=1.5,
                fade_out=2.5,
                fade_unit="seconds",
                crossfade=True,
            ),
            soft_cut_fades=TimelineFadeGroupBlock(
                enabled=False, fade_in=0.5, fade_out=3.0, crossfade=False
            ),
        )
    )
    assert format_row_value(
        state, RowDescriptor(RowKind.TIMELINE_HARD_CUTS)
    ) == "on"
    assert format_row_value(
        state, RowDescriptor(RowKind.TIMELINE_SOFT_CUTS)
    ) == "off"
    assert (
        format_row_value(state, RowDescriptor(RowKind.TIMELINE_HARD_CUT_FADE_IN))
        == "1.5s"
    )
    assert (
        format_row_value(state, RowDescriptor(RowKind.TIMELINE_SOFT_CUT_FADE_OUT))
        == "3 beats"
    )
    assert (
        format_row_value(state, RowDescriptor(RowKind.TIMELINE_HARD_CUT_FADE_UNIT))
        == "time"
    )


def test_preset_row_add_button_sits_before_arrows() -> None:
    spec = row_spec(RowKind.TRACK_PRESET)
    assert spec.nav_buttons_before_value is True
    assert [button.glyph for button in spec.nav_buttons] == [ADD_GLYPH]


def test_preset_row_add_button_appends_current_preset() -> None:
    controls = make_controls(("layer_1",))
    desc = RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1")
    calls: list[str] = []
    controls.preset_list.add_current = calls.append
    assert apply_field_nav_button(controls, desc, 0) is True
    assert calls == ["layer_1"]


def test_resume_switching_row_only_while_paused() -> None:
    from cleave.viz.inspector import build_inspector_rows
    from cleave.viz.navigator import layer_page_node_id

    spec = row_spec(RowKind.TRACK_PRESET_SWITCHING_RESUME)
    assert spec.affordance == RowAffordance.COMMAND
    assert spec.panel_label == "Resume switching"
    assert spec.blocked_by_section_lock is True
    assert spec.parent_group == "track"

    def kinds(*, paused: bool) -> list[RowKind]:
        state = minimal_view_state(
            tracks={
                "layer_1": make_track_block(
                    stem=TEST_LAYER_STEMS["layer_1"],
                    preset_dir_label="dir",
                    preset_label="preset.milk",
                    blend_mode="add",
                    opacity_pct=50,
                    audio_gain=1.0,
                    effects={},
                    preset_switching="on",
                    preset_switching_trigger="timer",
                    preset_list=entries("/tmp/a.milk"),
                    switching_paused=paused,
                )
            }
        )
        rows = build_inspector_rows(
            state, layer_page_node_id("layer_1", "milkdrop_preset")
        )
        return rows

    def resume_index(rows) -> int | None:
        for index, row in enumerate(rows):
            if row.command_ids == ("layers.resume_switching",):
                return index
        return None

    assert resume_index(kinds(paused=False)) is None
    shown = kinds(paused=True)
    index = resume_index(shown)
    assert index is not None
    assert shown[index].status == "Previewing presets"


def test_apply_field_horizontal_track_header_solo_and_expand() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    desc = RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1")

    assert apply_field_toggle_solo(controls, desc) is True
    assert controls.session.solo_slot == "layer_1"

    apply_field_toggle_solo(controls, desc)
    assert controls.session.solo_slot is None

    apply_field_toggle_enabled(controls, desc)
    assert controls.session.layers["layer_1"].enabled is False


def test_row_specs_total_over_row_kind() -> None:
    assert set(ROW_SPECS) == set(RowKind)
    assert len(ROW_SPECS) == len(RowKind)


def test_row_spec_apply_horizontal_signatures_match_field_mutator() -> None:
    mismatches: list[str] = []
    for kind, field in ROW_SPECS.items():
        handler = field.apply_horizontal
        if handler is None:
            continue
        param_count = len(inspect.signature(handler).parameters)
        if param_count != 4:
            mismatches.append(
                f"{kind.name} ({handler.__name__}): {param_count} params, expected 4"
            )
    assert not mismatches, "RowSpec apply_horizontal arity mismatches:\n" + "\n".join(mismatches)


def test_row_spec_toggle_mutators_match_action_mutator() -> None:
    mismatches: list[str] = []
    for kind, field in ROW_SPECS.items():
        for attr in ("toggle_enabled", "toggle_solo"):
            handler = getattr(field, attr)
            if handler is None:
                continue
            param_count = len(inspect.signature(handler).parameters)
            if param_count != 2:
                mismatches.append(
                    f"{kind.name}.{attr} ({handler.__name__}): "
                    f"{param_count} params, expected 2"
                )
    assert not mismatches, "RowSpec toggle mutator arity mismatches:\n" + "\n".join(
        mismatches
    )


def test_format_row_value_path_icon() -> None:
    state = minimal_view_state(
        tracks={
            "layer_1": make_track_block(
                stem=TEST_LAYER_STEMS["layer_1"],
                preset_dir_label="presets/wave",
                preset_label="foo.milk",
                blend_mode="add",
                opacity_pct=50,
                audio_gain=1.0,
                effects={},
            )
        },
    )
    slot_desc = RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1")
    assert format_row_value(state, slot_desc) == "presets/wave"
    preset_desc = RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1")
    assert format_row_value(state, preset_desc) == "foo.milk"


def test_track_effect_dynamic_label_and_prefix() -> None:
    state = minimal_view_state(
        tracks={
            "layer_1": make_track_block(
                stem=TEST_LAYER_STEMS["layer_1"],
                preset_dir_label="dir",
                preset_label="preset.milk",
                blend_mode="add",
                opacity_pct=50,
                audio_gain=1.0,
                effects={"pulse": {"onset": 35}},
            )
        },
    )
    desc = RowDescriptor(
        RowKind.TRACK_EFFECT, slot="layer_1", effect_id="pulse", driver_slug="onset"
    )
    assert row_dynamic_panel_label(desc) == "pulse (onset)"
    assert format_row_value(state, desc) == "35%"


def test_apply_field_horizontal_visual_limiter_enabled() -> None:
    controls = make_controls()
    controls.session.layout.limiter.enabled = True
    desc = RowDescriptor(RowKind.STACK_LIMITER_ENABLED)

    apply_field_horizontal(controls, desc, False, False)
    assert controls.session.layout.limiter.enabled is False

    apply_field_horizontal(controls, desc, True, False)
    assert controls.session.layout.limiter.enabled is True


def test_apply_field_horizontal_visual_limiter_header_expands() -> None:
    controls = make_controls()
    desc = RowDescriptor(RowKind.STACK_LIMITER_HEADER)

    apply_field_horizontal(controls, desc, True, False)
    assert controls.session.layout.limiter.enabled is True

    apply_field_horizontal(controls, desc, False, False)
    assert controls.session.layout.limiter.enabled is True


class _RecordingControls:
    """Stub that records private attribute access from RowSpec callbacks."""

    def __init__(self, accessed_private: list[str] | None = None) -> None:
        object.__setattr__(
            self, "_accessed_private", accessed_private if accessed_private is not None else []
        )

    def __getattr__(self, name: str) -> _RecordingControls:
        if name.startswith("_") and not name.startswith("__"):
            self._accessed_private.append(name)
        child = _RecordingControls(self._accessed_private)
        object.__setattr__(self, name, child)
        return child

    def __setattr__(self, name: str, value: object) -> None:
        if name.startswith("_") and not name.startswith("__"):
            self._accessed_private.append(name)
        object.__setattr__(self, name, value)

    def __bool__(self) -> bool:
        return True

    def __call__(self, *args: object, **kwargs: object) -> _RecordingControls:
        del args, kwargs
        return self

    def __getitem__(self, key: object) -> _RecordingControls:
        del key
        return self

    def __setitem__(self, key: object, value: object) -> None:
        del key, value

    def get(self, *args: object, **kwargs: object) -> _RecordingControls:
        del args, kwargs
        return self

    def __len__(self) -> int:
        return 0

    def __iter__(self):
        return iter(())

    def __contains__(self, item: object) -> bool:
        del item
        return False

    def __int__(self) -> int:
        return 0

    def __float__(self) -> float:
        return 0.0

    def __index__(self) -> int:
        return 0

    def __add__(self, other: object) -> object:
        return 0 if not isinstance(other, _RecordingControls) else other

    def __radd__(self, other: object) -> object:
        return other

    def __sub__(self, other: object) -> object:
        del other
        return 0

    def __rsub__(self, other: object) -> object:
        return other


def test_row_spec_callbacks_use_public_controls_api() -> None:
    accessed: list[str] = []
    controls = _RecordingControls(accessed)
    for kind, field in ROW_SPECS.items():
        if field.apply_horizontal is None:
            continue
        desc = RowDescriptor(
            kind,
            slot="layer_1",
            text_layer=CARD_1,
            effect_id="pulse",
            driver_slug="onset",
            marker_index=0,
            preset_index=0,
        )
        for forward, large in (
            (True, False),
            (True, True),
        ):
            try:
                field.apply_horizontal(controls, desc, forward, large)
            except Exception:
                continue
    assert accessed == []


def test_two_line_rows_are_the_preset_path_rows() -> None:
    assert {kind for kind in RowKind if row_is_two_line(kind)} == {
        RowKind.TRACK_PRESET_DIR,
        RowKind.TRACK_PRESET,
        RowKind.TRACK_PRESET_LIST_ITEM,
        RowKind.TIMELINE_CLIP_PRESET,
    }


def test_preset_dir_buttons_follow_the_available_moves() -> None:
    desc = RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1")
    block = SimpleNamespace(preset_dir_can_go_up=True, preset_dir_can_go_down=False)
    state = SimpleNamespace(tracks={"layer_1": block})
    up, down = row_spec(RowKind.TRACK_PRESET_DIR).nav_buttons
    assert up.available(state, desc) is True
    assert down.available(state, desc) is False


def test_nav_buttons_move_up_and_down_the_tree() -> None:
    controls = make_controls(("layer_1",))
    controls.layer_mutations = MagicMock()
    desc = RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1")

    assert apply_field_nav_button(controls, desc, 0) is True
    controls.layer_mutations.parent_directory.assert_called_once_with("layer_1")
    assert apply_field_nav_button(controls, desc, 1) is True
    controls.layer_mutations.enter_directory.assert_called_once_with("layer_1")


def test_section_lock_blocks_nav_buttons() -> None:
    controls = make_controls(("layer_1",))
    controls.layer_mutations = MagicMock()
    controls.session.layers["layer_1"].locked = True
    desc = RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1")

    assert apply_field_nav_button(controls, desc, 0) is False
    controls.layer_mutations.parent_directory.assert_not_called()


def test_preset_list_item_has_no_side_arrows() -> None:
    assert row_spec(RowKind.TRACK_PRESET_LIST_ITEM).apply_horizontal is None


def test_two_line_row_splits_value_position_and_markers() -> None:
    block = SimpleNamespace(
        preset_dir_label="packs/wave/",
        preset_dir_position="2/5",
        preset_label="foo.milk",
        preset_position="3/9",
        preset_markers="[F] [R:B]",
        preset_list_labels=["a.milk", "b.milk"],
        preset_list_markers=["", "[B]"],
        preset_list_clip_starts=(),
        preset_list_first_times=(),
        runtime=SimpleNamespace(preset_switching_trigger="projectm"),
    )
    state = SimpleNamespace(tracks={"layer_1": block})

    directory = RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1")
    assert format_row_value(state, directory) == "packs/wave/"
    assert format_row_position(state, directory) == "2/5"
    assert format_row_markers(state, directory) == ""

    preset = RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1")
    assert format_row_value(state, preset) == "foo.milk"
    assert format_row_position(state, preset) == "3/9"
    assert format_row_markers(state, preset) == "[F] [R:B]"

    item = RowDescriptor(
        RowKind.TRACK_PRESET_LIST_ITEM, slot="layer_1", preset_index=1
    )
    assert format_row_value(state, item) == "b.milk"
    assert format_row_position(state, item) == "2/2"
    block.preset_list_first_times = (0.0, None)
    assert format_row_position(state, item) == "not shown"
    block.preset_list_first_times = (0.0, 30.0)
    assert format_row_position(state, item) == format_marker_time(30.0)
    assert format_row_markers(state, item) == "[B]"
    block.runtime.preset_switching_trigger = "timeline"
    assert format_row_position(state, item) == "spare"


def test_navigator_expand_click_steps_and_writes_user_config(tmp_path) -> None:
    from tests.support.viz import press_main_row

    from cleave.config_schema.editor import DEFAULT_NAVIGATOR_EXPAND_CLICK
    from cleave.user_config import load_user_config

    user_path = tmp_path / "config.yaml"
    controls = make_controls()
    controls.cfg.user_config_path = user_path
    assert controls.cfg.editor.navigator_expand_click == DEFAULT_NAVIGATOR_EXPAND_CLICK
    controls.focus_descriptor = RowDescriptor(RowKind.SETTINGS_NAVIGATOR_EXPAND_CLICK)
    press_main_row(controls, keydown(pygame.K_RIGHT))
    assert controls.cfg.editor.navigator_expand_click == "click-expand"
    press_main_row(controls, keydown(pygame.K_RIGHT))
    assert controls.cfg.editor.navigator_expand_click == "click-toggle"
    assert load_user_config(user_path).editor.navigator_expand_click == "click-toggle"
    press_main_row(controls, keydown(pygame.K_RIGHT))
    press_main_row(controls, keydown(pygame.K_RIGHT))
    assert controls.cfg.editor.navigator_expand_click == "button-only"


def test_preset_row_reads_previewing_while_switching_is_held() -> None:
    from cleave.viz.row_spec import row_label as format_row_label
    from tests.support.viz import make_controls

    controls = make_controls(("layer_1",))
    layer = controls.session.layers["layer_1"]
    desc = RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1")
    layer.preset_switching = "on"
    assert format_row_label(controls.build_view_state(paused=False), desc) == "preset"
    layer.switching_paused = True
    assert format_row_label(controls.build_view_state(paused=False), desc) == "previewing"


def test_song_marker_row_has_an_intensity_dropdown() -> None:
    import pygame

    from cleave.song_markers import SongMarker
    from cleave.viz.row_hotkeys import handle_row_hotkey
    from cleave.viz.row_spec import apply_field_second_choice
    from tests.support.viz import keydown

    controls = make_controls(("layer_1",))
    controls.session.song_markers.markers = [SongMarker(4.0, "drop")]
    desc = RowDescriptor(RowKind.SONG_MARKER_ITEM, marker_index=0)
    choice = row_spec(RowKind.SONG_MARKER_ITEM).second_choice
    assert choice.labels() == ("very calm", "calm", "normal", "intense", "very intense")
    state = controls.build_view_state(paused=False)
    assert choice.index(state, desc) == 2
    assert apply_field_second_choice(controls, desc, 2) is True
    assert controls.session.song_markers.markers == [SongMarker(4.0, "drop", "very intense")]
    controls.session.timeline.locked = True
    assert apply_field_second_choice(controls, desc, -1) is False
    assert controls.session.song_markers.markers[0].intensity == "very intense"
    layer = RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1")
    assert handle_row_hotkey(controls, layer, keydown(pygame.K_i)) is False


def test_i_opens_the_intensity_list_on_the_focused_marker() -> None:
    import pygame

    from cleave.song_markers import SongMarker
    from cleave.viz.row_spec import second_choice_target
    from tests.support.viz import keydown

    controls = make_controls(("layer_1",))
    controls.session.song_markers.markers = [SongMarker(4.0, "drop")]
    controls.navigator.select("timeline.song_markers")
    desc = RowDescriptor(RowKind.SONG_MARKER_ITEM, marker_index=0)
    controls.shell_focus.inspector_cursor = desc
    controls.inspector.handle_hotkey(keydown(pygame.K_i))
    view = controls.inline_edit.choice_view
    assert view is not None and view.target == second_choice_target(desc)
    controls.inline_edit.pick_choice(0)
    assert controls.session.song_markers.markers[0].intensity == "very calm"


def test_library_overview_rows_format_counts() -> None:
    from dataclasses import replace

    from cleave.preset_library import LibraryOverview

    state = replace(
        minimal_view_state(),
        preset_library=LibraryOverview(
            presets=12_345,
            favourites=40,
            tagged=1_034,
            tags={"dark": 1_020, "chill": 25},
            blacklisted={"manual": 2, "load_error": 1_204, "too_dark": 30},
        ),
    )

    def value(kind: RowKind) -> str:
        return format_row_value(state, RowDescriptor(kind))

    assert value(RowKind.PRESETS_LIBRARY_PRESETS_HEADER) == "12,345"
    assert value(RowKind.PRESETS_LIBRARY_FAVOURITES) == "40"
    assert value(RowKind.PRESETS_LIBRARY_TAGGED_HEADER) == "1,034"
    dark = RowDescriptor(RowKind.PRESETS_LIBRARY_TAG, tag="dark")
    assert row_label(state, dark) == "dark"
    assert format_row_value(state, dark) == "1,020"
    deleted = RowDescriptor(RowKind.PRESETS_LIBRARY_TAG, tag="gone")
    assert format_row_value(state, deleted) == "0"
    assert value(RowKind.PRESETS_BLACKLISTED_HEADER) == "1,236"
    assert value(RowKind.PRESETS_BLACKLISTED_MANUAL) == "2"
    assert value(RowKind.PRESETS_BLACKLISTED_LOAD_ERROR) == "1,204"
    assert value(RowKind.PRESETS_BLACKLISTED_TOO_DARK) == "30"
    assert value(RowKind.PRESETS_BLACKLISTED_WHITEOUT) == "0"
    assert row_spec(RowKind.PRESETS_LIBRARY_FAVOURITES).navigable is True
    for heading in (
        RowKind.PRESETS_LIBRARY_PRESETS_HEADER,
        RowKind.PRESETS_LIBRARY_TAGGED_HEADER,
        RowKind.PRESETS_BLACKLISTED_HEADER,
    ):
        assert row_spec(heading).present_style is RowPresentStyle.HEADING_VALUE


def test_library_overview_blacklisted_rows_read_zero_when_empty() -> None:
    state = minimal_view_state()
    for kind in (
        RowKind.PRESETS_BLACKLISTED_HEADER,
        RowKind.PRESETS_BLACKLISTED_MANUAL,
        RowKind.PRESETS_BLACKLISTED_LOAD_ERROR,
        RowKind.PRESETS_BLACKLISTED_TOO_DARK,
        RowKind.PRESETS_BLACKLISTED_WHITEOUT,
    ):
        assert format_row_value(state, RowDescriptor(kind)) == "0"


@pytest.mark.parametrize(
    ("trigger", "expected"),
    [
        ("timer", "timer (43s)"),
        ("projectm", "projectM (43s)"),
        ("timeline", "timeline clip"),
    ],
)
def test_preset_list_page_names_the_switching_in_use(trigger: str, expected: str) -> None:
    state = minimal_view_state(
        tracks={
            "layer_1": make_track_block(
                stem=TEST_LAYER_STEMS["layer_1"],
                preset_switching="on",
                preset_switching_trigger=trigger,
                preset_duration=43.0,
            )
        },
    )
    desc = RowDescriptor(RowKind.TRACK_PRESET_SWITCHING_SUMMARY, slot="layer_1")
    assert format_row_value(state, desc) == expected


def test_preset_switching_summary_opens_the_milkdrop_preset_page() -> None:
    from cleave.viz.navigator import LAYER_PAGE_MILKDROP_PRESET, layer_page_node_id

    controls = make_controls(("layer_1",))
    desc = RowDescriptor(RowKind.TRACK_PRESET_SWITCHING_SUMMARY, slot="layer_1")
    assert apply_field_action(controls, desc) is True
    assert controls.shell_focus.selected_id == layer_page_node_id(
        "layer_1", LAYER_PAGE_MILKDROP_PRESET
    )
    assert controls.shell_focus.inspector_cursor == RowDescriptor(
        RowKind.TRACK_PRESET_SWITCHING_TRIGGER, slot="layer_1"
    )
