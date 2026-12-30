"""Config dirty tracking: persisted edits mark dirty; session-only edits do not."""

from __future__ import annotations

from cleave.timeline import whole_song_lane
from collections.abc import Callable
from unittest.mock import patch

from pathlib import Path

import pygame
import pytest

from cleave.viz.commands import command_by_id
from cleave.viz.controls import TuningControls
from cleave.viz.timeline_controls import TimelineControls
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_lanes import give_own_clips
from tests.support.text_cards import CARD_1, add_cards, card_layers
from tests.support.viz import (
    keydown,
    make_controls,
    press_layer_row,
    press_main_row,
    save_now,
    stub_playback_state,
)
from tests.support.timeline import make_timeline_controls


def _expand_layer_1(controls: TuningControls) -> None:
    del controls


def _expand_text_layer(controls: TuningControls) -> None:
    controls.focus_descriptor = RowDescriptor(
        RowKind.TEXT_LAYER_HEADER, text_layer=CARD_1
    )
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _expand_post_fx(controls: TuningControls) -> None:
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.POST_FX_HEADER)
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _mutate_layer_z_order(controls: TuningControls) -> None:
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_HEADER, slot="layer_2")
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_HEADER, slot="layer_2"), keydown(pygame.K_m))
    controls.handle_move_mode_keydown(keydown(pygame.K_UP))
    controls.handle_move_mode_keydown(keydown(pygame.K_m))


def _mutate_stem_enabled(controls: TuningControls) -> None:
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1")
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1"), keydown(pygame.K_e))


def _expand_compositing(controls: TuningControls) -> None:
    del controls


def _mutate_stem_opacity(controls: TuningControls) -> None:
    _expand_layer_1(controls)
    _expand_compositing(controls)
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.MIXER_CHANNEL, slot="layer_1")
    press_layer_row(controls, RowDescriptor(RowKind.MIXER_CHANNEL, slot="layer_1"), keydown(pygame.K_RIGHT))


def _mutate_stem_blend_mode(controls: TuningControls) -> None:
    _expand_layer_1(controls)
    _expand_compositing(controls)
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.MIXER_CHANNEL, slot="layer_1")
    press_layer_row(controls, RowDescriptor(RowKind.MIXER_CHANNEL, slot="layer_1"), keydown(pygame.K_b))


def _mutate_stem_locked(controls: TuningControls) -> None:
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1")
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1"), keydown(pygame.K_l))


def _mutate_stem_audio_gain(controls: TuningControls) -> None:
    _expand_layer_1(controls)
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_AUDIO_GAIN, slot="layer_1")
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_AUDIO_GAIN, slot="layer_1"), keydown(pygame.K_RIGHT))


def _mutate_stem_effects(controls: TuningControls) -> None:
    _expand_layer_1(controls)
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_EFFECT, slot="layer_1", effect_id="pulse", driver_slug="onset")
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_EFFECT, slot="layer_1", effect_id="pulse", driver_slug="onset"), keydown(pygame.K_RIGHT))


def _mutate_preset_path(controls: TuningControls) -> None:
    _expand_layer_1(controls)
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1")
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1"), keydown(pygame.K_RIGHT))


def _mutate_preset_switching(controls: TuningControls) -> None:
    _expand_layer_1(controls)
    controls.focus_descriptor = RowDescriptor(
        RowKind.TRACK_PRESET_SWITCHING_TRIGGER, slot="layer_1"
    )
    press_layer_row(controls, RowDescriptor( RowKind.TRACK_PRESET_SWITCHING_TRIGGER, slot="layer_1" ), keydown(pygame.K_RIGHT))


def test_the_check_for_unsaved_changes_does_not_write_out_every_clip() -> None:
    """It runs every frame, and a song of lyrics has hundreds of clips."""
    controls = make_controls()
    add_cards(controls.session)
    save = controls._config_save
    save.clear_config_dirty()
    with patch("cleave.config_schema.text_layers._dump_text_clip") as dump:
        assert not save.compute_config_dirty()
        controls.text_layers.layer("card_1").set_number("opacity_pct", 12)
        assert save.compute_config_dirty()
        controls.undo()
        assert not save.compute_config_dirty()
    dump.assert_not_called()


def _mutate_text_layer_locked(controls: TuningControls) -> None:
    controls.toggle_text_layer_locked(CARD_1)


def _mutate_post_fx_locked(controls: TuningControls) -> None:
    controls.focus_descriptor = RowDescriptor(RowKind.POST_FX_HEADER)
    press_main_row(controls, keydown(pygame.K_l))


def _mutate_timeline_locked(controls: TuningControls) -> None:
    controls.shell_focus.selected_id = "timeline"
    controls.navigator.handle_hotkey(keydown(pygame.K_l))


def _mutate_text_scale(controls: TuningControls) -> None:
    _expand_text_layer(controls)
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(
        RowKind.TEXT_LAYER_SCALE, text_layer=CARD_1
    )
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _mutate_text_title_font_size(controls: TuningControls) -> None:
    _expand_text_layer(controls)
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(
        RowKind.TEXT_LAYER_TITLE_FONT_SIZE, text_layer=CARD_1
    )
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _mutate_text_title_font(controls: TuningControls) -> None:
    _expand_text_layer(controls)
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(
        RowKind.TEXT_LAYER_TITLE_FONT, text_layer=CARD_1
    )
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _mutate_text_title_margin_bottom(controls: TuningControls) -> None:
    _expand_text_layer(controls)
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(
        RowKind.TEXT_LAYER_TITLE_MARGIN_BOTTOM, text_layer=CARD_1
    )
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _mutate_text_title_content(controls: TuningControls) -> None:
    controls.text_layers.layer("card_1").set_clip_title(
        controls.session.text.text_layers[0].clips[0], "Custom overlay title"
    )


def _mutate_text_title_colour(controls: TuningControls) -> None:
    controls.text_layers.layer("card_1").set_colour("title_colour", (255, 0, 0))


def _mutate_text_body_content(controls: TuningControls) -> None:
    controls.text_layers.layer("card_1").set_clip_body(
        controls.session.text.text_layers[0].clips[0], "Custom overlay body"
    )


def _mutate_text_body_font_size(controls: TuningControls) -> None:
    _expand_text_layer(controls)
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(
        RowKind.TEXT_LAYER_BODY_FONT_SIZE, text_layer=CARD_1
    )
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _mutate_text_body_font(controls: TuningControls) -> None:
    _expand_text_layer(controls)
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(
        RowKind.TEXT_LAYER_BODY_FONT, text_layer=CARD_1
    )
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _mutate_text_opacity(controls: TuningControls) -> None:
    _expand_text_layer(controls)
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(
        RowKind.TEXT_LAYER_OPACITY, text_layer=CARD_1
    )
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _mutate_text_border_width(controls: TuningControls) -> None:
    _expand_text_layer(controls)
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(
        RowKind.TEXT_LAYER_BORDER_WIDTH, text_layer=CARD_1
    )
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _mutate_text_background_padding(controls: TuningControls) -> None:
    _expand_text_layer(controls)
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(
        RowKind.TEXT_LAYER_BACKGROUND_PADDING, text_layer=CARD_1
    )
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _mutate_text_clip_start(controls: TuningControls) -> None:
    _expand_text_layer(controls)
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(
        RowKind.TEXT_CLIP_START, text_layer=CARD_1
    )
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _mutate_text_clip_end(controls: TuningControls) -> None:
    _expand_text_layer(controls)
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(
        RowKind.TEXT_CLIP_END, text_layer=CARD_1
    )
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _mutate_post_fx_fade_enabled(controls: TuningControls) -> None:
    controls.focus_descriptor = RowDescriptor(RowKind.POST_FX_FADE_HEADER)
    press_main_row(controls, keydown(pygame.K_e))


def _expand_post_fx_fade(controls: TuningControls) -> None:
    _expand_post_fx(controls)
    controls.focus_descriptor = RowDescriptor(RowKind.POST_FX_FADE_HEADER)
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _mutate_post_fx_fade_in(controls: TuningControls) -> None:
    _expand_post_fx_fade(controls)
    controls.focus_descriptor = RowDescriptor(RowKind.POST_FX_FADE_IN_HEADER)
    press_main_row(controls, keydown(pygame.K_RIGHT))
    controls.focus_descriptor = RowDescriptor(RowKind.POST_FX_FADE_IN_END)
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _mutate_post_fx_fade_out(controls: TuningControls) -> None:
    _expand_post_fx_fade(controls)
    controls.focus_descriptor = RowDescriptor(RowKind.POST_FX_FADE_OUT_HEADER)
    press_main_row(controls, keydown(pygame.K_RIGHT))
    controls.focus_descriptor = RowDescriptor(RowKind.POST_FX_FADE_OUT_START)
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _expand_stack_highlight_rolloff(controls: TuningControls) -> None:
    controls.focus_descriptor = RowDescriptor(RowKind.STACK_HIGHLIGHT_ROLLOFF_HEADER)
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _mutate_stack_highlight_rolloff_mode(controls: TuningControls) -> None:
    _expand_stack_highlight_rolloff(controls)
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.STACK_HIGHLIGHT_ROLLOFF_MODE)
    press_main_row(controls, keydown(pygame.K_LEFT))


def _mutate_stack_highlight_rolloff_curve(controls: TuningControls) -> None:
    _expand_stack_highlight_rolloff(controls)
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.STACK_HIGHLIGHT_ROLLOFF_CURVE)
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _mutate_stack_highlight_rolloff_threshold(controls: TuningControls) -> None:
    _expand_stack_highlight_rolloff(controls)
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.STACK_HIGHLIGHT_ROLLOFF_THRESHOLD)
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _mutate_stack_highlight_rolloff_ceiling(controls: TuningControls) -> None:
    _expand_stack_highlight_rolloff(controls)
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.STACK_HIGHLIGHT_ROLLOFF_CEILING)
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _mutate_stack_highlight_rolloff_strength(controls: TuningControls) -> None:
    _expand_stack_highlight_rolloff(controls)
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.STACK_HIGHLIGHT_ROLLOFF_STRENGTH)
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _mutate_stack_highlight_rolloff_softness(controls: TuningControls) -> None:
    _expand_stack_highlight_rolloff(controls)
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.STACK_HIGHLIGHT_ROLLOFF_SOFTNESS)
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _expand_stack_chroma_boost(controls: TuningControls) -> None:
    controls.focus_descriptor = RowDescriptor(RowKind.STACK_CHROMA_BOOST_HEADER)
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _mutate_stack_chroma_boost_mode(controls: TuningControls) -> None:
    _expand_stack_chroma_boost(controls)
    controls.session.layout.chroma_boost.enabled = True
    controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.STACK_CHROMA_BOOST_MODE)
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _mutate_stack_chroma_boost_variant(controls: TuningControls) -> None:
    _expand_stack_chroma_boost(controls)
    controls.session.layout.chroma_boost.enabled = True
    controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.STACK_CHROMA_BOOST_VARIANT)
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _mutate_stack_chroma_boost_amount(controls: TuningControls) -> None:
    _expand_stack_chroma_boost(controls)
    controls.session.layout.chroma_boost.enabled = True
    controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.STACK_CHROMA_BOOST_AMOUNT)
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _mutate_stem_sensitivity(controls: TuningControls) -> None:
    controls.focus_descriptor = RowDescriptor(RowKind.TIMELINE_STEM_SENSITIVITY)
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _mutate_follow_stem(controls: TuningControls) -> None:
    give_own_clips(controls.session, "layer_1", whole_song_lane())


def _mutate_full_mix_audio_gain(controls: TuningControls) -> None:
    controls.focus_descriptor = RowDescriptor(RowKind.PROJECT_AUDIO_GAIN_FULL_MIX)
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _mutate_stem_audio_gain_default(controls: TuningControls) -> None:
    controls.focus_descriptor = RowDescriptor(RowKind.PROJECT_AUDIO_GAIN_STEMS)
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _mutate_resolution_width(controls: TuningControls) -> None:
    controls.focus_descriptor = RowDescriptor(RowKind.PROJECT_RESOLUTION_WIDTH)
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _mutate_resolution_height(controls: TuningControls) -> None:
    controls.focus_descriptor = RowDescriptor(RowKind.PROJECT_RESOLUTION_HEIGHT)
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _mutate_render_fps(controls: TuningControls) -> None:
    controls.focus_descriptor = RowDescriptor(RowKind.PROJECT_RENDER_FPS)
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _mutate_render_quality(controls: TuningControls) -> None:
    controls.focus_descriptor = RowDescriptor(RowKind.PROJECT_RENDER_QUALITY)
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _mutate_timeline_cues_via_record() -> None:
    tuning = make_controls(("layer_1",))
    tuning.session.layers["layer_1"].enabled = True
    tuning.clear_config_dirty()
    assert not tuning.config_dirty
    playback = stub_playback_state()
    playback.player.seek(5.0)
    controls = TimelineControls(
        tuning.session,
        playback,
        120.0,
    )
    tuning.session.timeline.armed_slots = {"layer_1"}
    controls.handle_keydown(keydown(pygame.K_r))
    controls.handle_keydown(keydown(pygame.K_1))
    playback.player.seek(10.0)
    controls.handle_keydown(keydown(pygame.K_r))
    assert tuning.config_dirty


_PERSISTED_MUTATIONS: list[
    tuple[str, Callable[[TuningControls], None], tuple[str, ...], dict[str, object]]
] = [
    ("layer_z_order", _mutate_layer_z_order, ("layer_1", "layer_2", "layer_3"), {}),
    ("stem.enabled", _mutate_stem_enabled, ("layer_1",), {}),
    ("stem.opacity", _mutate_stem_opacity, ("layer_1",), {}),
    ("stem.blend_mode", _mutate_stem_blend_mode, ("layer_1",), {}),
    ("stem.locked", _mutate_stem_locked, ("layer_1",), {}),
    ("stem.audio_gain", _mutate_stem_audio_gain, ("layer_1",), {}),
    ("stem.effects", _mutate_stem_effects, ("layer_1",), {}),
    ("stem.preset", _mutate_preset_path, ("layer_1",), {}),
    ("stem.preset_switching", _mutate_preset_switching, ("layer_1",), {}),
    ("post_fx.fade.enabled", _mutate_post_fx_fade_enabled, ("layer_1",), {}),
    ("text_layer.locked", _mutate_text_layer_locked, ("layer_1",), {}),
    ("text_layer.placement", _mutate_text_scale, ("layer_1",), {}),
    ("text_layer.title_font_size", _mutate_text_title_font_size, ("layer_1",), {}),
    ("text_layer.clip_title", _mutate_text_title_content, ("layer_1",), {}),
    ("text_layer.title_colour", _mutate_text_title_colour, ("layer_1",), {}),
    ("text_layer.clip_text", _mutate_text_body_content, ("layer_1",), {}),
    ("text_layer.title_margin_bottom", _mutate_text_title_margin_bottom, ("layer_1",), {}),
    ("text_layer.body_font_size", _mutate_text_body_font_size, ("layer_1",), {}),
    ("text_layer.opacity_pct", _mutate_text_opacity, ("layer_1",), {}),
    ("text_layer.border_width", _mutate_text_border_width, ("layer_1",), {}),
    ("text_layer.background_padding", _mutate_text_background_padding, ("layer_1",), {}),
    ("text_layer.clip_start", _mutate_text_clip_start, ("layer_1",), {}),
    ("text_layer.clip_end", _mutate_text_clip_end, ("layer_1",), {}),
    ("post_fx.locked", _mutate_post_fx_locked, ("layer_1",), {}),
    ("post_fx.fade.fade_in.end", _mutate_post_fx_fade_in, ("layer_1",), {}),
    ("post_fx.fade.fade_out.start", _mutate_post_fx_fade_out, ("layer_1",), {}),
    ("layout.highlight_rolloff.mode", _mutate_stack_highlight_rolloff_mode, ("layer_1",), {}),
    ("layout.highlight_rolloff.curve", _mutate_stack_highlight_rolloff_curve, ("layer_1",), {}),
    ("layout.highlight_rolloff.threshold_pct", _mutate_stack_highlight_rolloff_threshold, ("layer_1",), {}),
    ("layout.highlight_rolloff.ceiling_pct", _mutate_stack_highlight_rolloff_ceiling, ("layer_1",), {}),
    ("layout.highlight_rolloff.strength_pct", _mutate_stack_highlight_rolloff_strength, ("layer_1",), {}),
    ("layout.highlight_rolloff.softness_pct", _mutate_stack_highlight_rolloff_softness, ("layer_1",), {}),
    ("layout.chroma_boost.mode", _mutate_stack_chroma_boost_mode, ("layer_1",), {}),
    ("layout.chroma_boost.variant", _mutate_stack_chroma_boost_variant, ("layer_1",), {}),
    ("layout.chroma_boost.amount_pct", _mutate_stack_chroma_boost_amount, ("layer_1",), {}),
    ("timeline.stem_sensitivity", _mutate_stem_sensitivity, ("layer_1",), {"follow_stem": True}),
    ("stem.follow_stem", _mutate_follow_stem, ("layer_1",), {"follow_stem": True}),
    ("timeline.locked", _mutate_timeline_locked, ("layer_1",), {}),
    ("project.full_mix_audio_gain", _mutate_full_mix_audio_gain, ("layer_1",), {}),
    ("project.stem_audio_gain", _mutate_stem_audio_gain_default, ("layer_1",), {}),
    ("project.resolution.width", _mutate_resolution_width, ("layer_1",), {}),
    ("project.resolution.height", _mutate_resolution_height, ("layer_1",), {}),
    ("project.render.fps", _mutate_render_fps, ("layer_1",), {}),
    ("project.render.quality", _mutate_render_quality, ("layer_1",), {}),
]


@pytest.mark.parametrize(
    "field_id,mutate,stems,make_kwargs",
    _PERSISTED_MUTATIONS,
    ids=[item[0] for item in _PERSISTED_MUTATIONS],
)
def test_persisted_mutation_marks_config_dirty(
    field_id: str,
    mutate: Callable[[TuningControls], None],
    stems: tuple[str, ...],
    make_kwargs: dict[str, object],
) -> None:
    del field_id
    controls = make_controls(stems, text_layers=card_layers(), **make_kwargs)
    assert not controls.config_dirty
    mutate(controls)
    assert controls.config_dirty


@patch("cleave.viz.fonts.text_system_fonts", return_value=["alpha", "bravo"])
@pytest.mark.parametrize(
    "mutate",
    [_mutate_text_title_font, _mutate_text_body_font],
    ids=["text_layer.title_font", "text_layer.body_font"],
)
def test_persisted_font_mutation_marks_config_dirty(
    _mock_fonts: object,
    mutate: Callable[[TuningControls], None],
) -> None:
    controls = make_controls(("layer_1",), text_layers=card_layers())
    assert not controls.config_dirty
    mutate(controls)
    assert controls.config_dirty


def test_persisted_timeline_cue_record_marks_config_dirty() -> None:
    _mutate_timeline_cues_via_record()


def test_text_clip_end_keyboard_regression() -> None:
    controls = make_controls(("layer_1",), text_layers=card_layers())
    assert not controls.config_dirty
    _mutate_text_clip_end(controls)
    assert controls.config_dirty
    assert controls.session.text.text_layers[0].clips[0].end > 35.0


def test_clip_end_mutation_clears_dirty_after_save() -> None:
    controls = make_controls(("layer_1",), text_layers=card_layers())
    _mutate_text_clip_end(controls)
    assert controls.config_dirty

    save_now(controls)
    assert not controls.config_dirty


def _mutate_solo_slot(controls: TuningControls) -> None:
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1")
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1"), keydown(pygame.K_s))


def _mutate_timeline_panel_open(controls: TuningControls) -> None:
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.TIMELINE_HEADER)
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _mutate_text_layer_expanded(controls: TuningControls) -> None:
    _expand_text_layer(controls)


def _mutate_hold_text(controls: TuningControls) -> None:
    controls.focus_descriptor = RowDescriptor(
        RowKind.TEXT_LAYER_HEADER, text_layer=CARD_1
    )
    press_main_row(controls, keydown(pygame.K_v))
    assert controls.session.hold_text


def _mutate_post_fx_expanded(controls: TuningControls) -> None:
    _expand_post_fx(controls)


def _mutate_move_mode_then_cancel(controls: TuningControls) -> None:
    _mutate_move_mode_without_confirm(controls)
    controls.handle_move_mode_keydown(keydown(pygame.K_ESCAPE))
    assert list(controls.session.layer_z_order) == ["layer_1", "layer_2"]


def _mutate_move_mode_without_confirm(controls: TuningControls) -> None:
    view = controls.build_view_state(paused=False)
    controls.focus_descriptor = RowDescriptor(RowKind.TRACK_HEADER, slot="layer_2")
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_HEADER, slot="layer_2"), keydown(pygame.K_m))
    controls.handle_move_mode_keydown(keydown(pygame.K_UP))


def _mutate_help_visible(controls: TuningControls) -> None:
    controls.session.help_visible = True


def _mutate_settings_preview_quality(controls: TuningControls) -> None:
    command_by_id("view.preview_quality.performance").run(controls)


def _mutate_settings_notification_display(controls: TuningControls) -> None:
    controls.focus_descriptor = RowDescriptor(
        RowKind.SETTINGS_UI_NOTIFICATION_DISPLAY
    )
    press_main_row(controls, keydown(pygame.K_RIGHT))


def _mutate_focus_navigation(controls: TuningControls) -> None:
    press_main_row(controls, keydown(pygame.K_DOWN))


def _mutate_timeline_arm(controls: TuningControls) -> None:
    del controls
    timeline_controls, session, _, _, _, _ = make_timeline_controls(
        focus_row=0,
    )
    assert "layer_1" not in session.timeline.armed_slots
    timeline_controls.handle_keydown(keydown(pygame.K_a))
    assert "layer_1" in session.timeline.armed_slots


def _mutate_timeline_recording_start(controls: TuningControls) -> None:
    del controls
    timeline_controls, session, _, _, _, _ = make_timeline_controls(
        focus_row=0,
        armed_slots={"layer_1"},
    )
    timeline_controls.handle_keydown(keydown(pygame.K_r))
    assert session.timeline.recording is True


_SESSION_ONLY_MUTATIONS: list[tuple[str, Callable[[TuningControls], None], tuple[str, ...]]] = [
    ("solo_slot", _mutate_solo_slot, ("layer_1",)),
    ("timeline.panel_open", _mutate_timeline_panel_open, ("layer_1",)),
    ("text_layer.expanded", _mutate_text_layer_expanded, ("layer_1",)),
    ("hold_text", _mutate_hold_text, ("layer_1",)),
    ("post_fx.expanded", _mutate_post_fx_expanded, ("layer_1",)),
    ("move_mode.swap", _mutate_move_mode_without_confirm, ("layer_1", "layer_2")),
    ("move_mode.cancel", _mutate_move_mode_then_cancel, ("layer_1", "layer_2")),
    ("help_visible", _mutate_help_visible, ("layer_1",)),
    ("settings.preview_quality", _mutate_settings_preview_quality, ("layer_1",)),
    ("settings.notification_display_sec", _mutate_settings_notification_display, ("layer_1",)),
    ("focus_navigation", _mutate_focus_navigation, ("layer_1",)),
    ("timeline.armed", _mutate_timeline_arm, ("layer_1",)),
    ("timeline.recording", _mutate_timeline_recording_start, ("layer_1",)),
]


@pytest.mark.parametrize(
    "field_id,mutate,stems",
    _SESSION_ONLY_MUTATIONS,
    ids=[item[0] for item in _SESSION_ONLY_MUTATIONS],
)
def test_session_only_mutation_does_not_mark_config_dirty(
    field_id: str,
    mutate: Callable[[TuningControls], None],
    stems: tuple[str, ...],
) -> None:
    del field_id
    controls = make_controls(stems)
    add_cards(controls.session)
    save_now(controls)
    assert not controls.config_dirty
    mutate(controls)
    assert not controls.config_dirty


def test_commit_save_flushes_audio_gain_to_project_yaml(tmp_path: Path) -> None:
    from datetime import datetime, timezone

    from cleave.project import load_manifest, write_manifest

    write_manifest(
        tmp_path,
        slug="song",
        mix_filename="song.wav",
        original_path=tmp_path / "source.wav",
        demucs_model="htdemucs",
        separated_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    controls = make_controls(("layer_1",), project_dir=tmp_path)
    controls.session.project.full_mix_audio_gain = 1.5
    controls.session.project.stem_audio_gain = 3.5
    assert controls.config_dirty
    controls._config_save._commit_save()
    assert not controls.config_dirty
    manifest = load_manifest(tmp_path)
    assert manifest.audio_gain is not None
    assert manifest.audio_gain.full_mix == pytest.approx(1.5)
    assert manifest.audio_gain.stems == pytest.approx(3.5)


def test_commit_save_flushes_render_to_project_yaml(tmp_path: Path) -> None:
    from datetime import datetime, timezone

    from cleave.project import load_manifest, write_manifest

    write_manifest(
        tmp_path,
        slug="song",
        mix_filename="song.wav",
        original_path=tmp_path / "source.wav",
        demucs_model="htdemucs",
        separated_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    controls = make_controls(("layer_1",), project_dir=tmp_path)
    controls.session.project.resolution.width = 1280
    controls.session.project.resolution.height = 720
    controls.session.project.render.fps = 24
    controls.session.project.render.quality = "high"
    assert controls.config_dirty
    controls._config_save._commit_save()
    assert not controls.config_dirty
    manifest = load_manifest(tmp_path)
    assert manifest.resolution is not None
    assert manifest.resolution.width == 1280
    assert manifest.resolution.height == 720
    assert manifest.render is not None
    assert manifest.render.fps == 24
    assert manifest.render.quality == "high"


def test_config_dirty_builds_payload_once_per_frame() -> None:
    controls = make_controls()
    save = controls._config_save
    controls.tick(1.0 / 60.0)
    with patch.object(
        save, "_persisted_signature", wraps=save._persisted_signature
    ) as signature:
        for _ in range(5):
            assert not controls.config_dirty
        assert signature.call_count == 1
        controls.tick(1.0 / 60.0)
        assert not controls.config_dirty
        assert signature.call_count == 2


def test_config_dirty_sees_edit_after_next_tick() -> None:
    controls = make_controls()
    controls.tick(1.0 / 60.0)
    assert not controls.config_dirty
    _mutate_stem_opacity(controls)
    controls.tick(1.0 / 60.0)
    assert controls.config_dirty


def test_quit_in_same_frame_as_edit_sees_dirty() -> None:
    controls = make_controls()
    save = controls._config_save
    controls.tick(1.0 / 60.0)
    assert not controls.config_dirty
    _mutate_stem_opacity(controls)
    assert save.compute_config_dirty()
    assert not save.try_quit()
    assert controls.modal_host.active


def test_save_in_same_frame_as_edit_clears_dirty() -> None:
    controls = make_controls()
    controls.tick(1.0 / 60.0)
    _mutate_stem_opacity(controls)
    assert controls._config_save.compute_config_dirty()
    assert controls.config_dirty
    save_now(controls)
    assert not controls.config_dirty


def _set_song_markers(session) -> None:
    session.song_markers.times = [12.5]


def _set_full_mix_audio_gain(session) -> None:
    session.project.full_mix_audio_gain += 0.5


def _set_stem_audio_gain(session) -> None:
    session.project.stem_audio_gain += 0.5


def _set_resolution_width(session) -> None:
    session.project.resolution.width += 16


def _set_resolution_height(session) -> None:
    session.project.resolution.height += 16


def _set_render_fps(session) -> None:
    session.project.render.fps += 1


def _set_render_quality(session) -> None:
    session.project.render.quality = "high"


def _set_render_format(session) -> None:
    session.project.render.format = "hdr10"


def _set_render_hdr_peak_nits(session) -> None:
    session.project.render.hdr_peak_nits += 100


def _set_render_sdr_white_nits(session) -> None:
    session.project.render.sdr_white_nits += 1


# One mutator per ProjectSavedState field; the coverage test fails when a
# field is added without one.
_PROJECT_SAVED_STATE_MUTATIONS: dict[str, Callable[..., None]] = {
    "song_markers": _set_song_markers,
    "full_mix_audio_gain": _set_full_mix_audio_gain,
    "stem_audio_gain": _set_stem_audio_gain,
    "resolution_width": _set_resolution_width,
    "resolution_height": _set_resolution_height,
    "render_fps": _set_render_fps,
    "render_quality": _set_render_quality,
    "render_format": _set_render_format,
    "render_hdr_peak_nits": _set_render_hdr_peak_nits,
    "render_sdr_white_nits": _set_render_sdr_white_nits,
}


def test_every_project_saved_state_field_has_a_dirty_test() -> None:
    from dataclasses import fields

    from cleave.viz.config_save import ProjectSavedState

    names = {item.name for item in fields(ProjectSavedState)}
    assert names == set(_PROJECT_SAVED_STATE_MUTATIONS)


@pytest.mark.parametrize(
    "field_name",
    sorted(_PROJECT_SAVED_STATE_MUTATIONS),
)
def test_project_saved_state_field_marks_and_clears_dirty(field_name: str) -> None:
    controls = make_controls(("layer_1",))
    assert not controls.config_dirty
    _PROJECT_SAVED_STATE_MUTATIONS[field_name](controls.session)
    assert controls.config_dirty
    save_now(controls)
    assert not controls.config_dirty


def test_commit_save_flushes_song_markers_to_project_yaml(tmp_path: Path) -> None:
    from datetime import datetime, timezone

    from cleave.project import load_manifest, write_manifest

    write_manifest(
        tmp_path,
        slug="song",
        mix_filename="song.wav",
        original_path=tmp_path / "source.wav",
        demucs_model="htdemucs",
        separated_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    controls = make_controls(("layer_1",), project_dir=tmp_path)
    _set_song_markers(controls.session)
    assert controls.config_dirty
    save_now(controls)
    assert not controls.config_dirty
    manifest = load_manifest(tmp_path)
    assert [marker.time for marker in manifest.song_markers] == [12.5]
