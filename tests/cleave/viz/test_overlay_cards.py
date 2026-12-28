"""Tests for render-only text overlay drawing."""

from __future__ import annotations

from dataclasses import replace
from unittest.mock import MagicMock

import pytest
import pygame

from tests.support.compositor_mock import recording_compositor

from cleave.config import (
    RenderOverlayAnimationConfig,
    RenderOverlayBackgroundConfig,
    RenderOverlayBorderConfig,
    RenderOverlayCardConfig,
    RenderOverlayClosingAnimationConfig,
    RenderOverlaysConfig,
    RenderOverlayTextBlockConfig,
)
from cleave.config_schema.render.overlays import (
    DEFAULT_RENDER_OVERLAY_ANIMATION_DURATION,
)
from cleave.placement import CARD_ANCHORS, CardPlacement
from cleave.easing import ease_out_cubic, ease_out_expo, linear, smoothstep
from cleave.viz.overlay_cards import (
    OVERLAY_STAGGER_FRACTION,
    _background_pixel_alpha,
    build_live_overlay_config,
    build_panel_surface,
    closing_card_end_time,
    closing_card_last_second,
    closing_card_start_time,
    closing_overlay_visible_alpha,
    composite_overlay,
    composite_overlay_with_alpha,
    live_overlay_alpha,
    overlay_animation_state,
    overlay_visible_alpha,
    panel_position,
    panel_surface_key,
)
from cleave.config_schema.render.overlays import _overlay_card_persist_values
from cleave.viz.session import (
    OverlayAnimationRuntime,
    _card_runtime_from_cfg,
    default_overlay_card_runtime,
)
from cleave.viz.overlay_controls import OverlayCardControls
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_spec import (
    apply_field_horizontal,
    apply_field_travel,
    row_spec,
)
from tests.support.viz import make_controls
from tests.support.overlay_cards import (
    closing_card_cfg,
    opening_card_cfg,
    text_block,
)


TOP_LEFT = CardPlacement("top-left", 0.05, 0.05)
BOTTOM_LEFT = CardPlacement("bottom-left", 0.05, 0.95)
BOTTOM_RIGHT = CardPlacement("bottom-right", 0.95, 0.95)


def test_overlay_visible_alpha_before_start() -> None:
    cfg = opening_card_cfg(appear_at=10.0, display_time=30.0)
    assert overlay_visible_alpha(9.9, cfg) == 0.0


def test_overlay_visible_alpha_fade_in() -> None:
    cfg = opening_card_cfg(appear_at=10.0, display_time=30.0)
    fade = DEFAULT_RENDER_OVERLAY_ANIMATION_DURATION
    assert overlay_visible_alpha(10.0, cfg) == 0.0
    assert overlay_visible_alpha(10.0 + fade * 0.5, cfg) == pytest.approx(
        ease_out_expo(0.5)
    )
    assert overlay_visible_alpha(10.0 + fade, cfg) == 1.0


def test_overlay_visible_alpha_mid_hold() -> None:
    cfg = opening_card_cfg(appear_at=10.0, display_time=30.0)
    assert overlay_visible_alpha(25.0, cfg) == 1.0


def test_overlay_visible_alpha_fade_out() -> None:
    cfg = opening_card_cfg(appear_at=10.0, display_time=30.0)
    fade = DEFAULT_RENDER_OVERLAY_ANIMATION_DURATION
    end = 10.0 + 30.0
    assert overlay_visible_alpha(end - fade, cfg) == pytest.approx(1.0, abs=1e-2)
    assert overlay_visible_alpha(end - fade * 0.5, cfg) == pytest.approx(
        ease_out_expo(0.5)
    )
    assert overlay_visible_alpha(end, cfg) == 0.0


def test_overlay_visible_alpha_after_window() -> None:
    cfg = opening_card_cfg(appear_at=10.0, display_time=30.0)
    assert overlay_visible_alpha(41.0, cfg) == 0.0


def test_overlay_visible_alpha_disabled() -> None:
    cfg = opening_card_cfg(enabled=False)
    assert overlay_visible_alpha(25.0, cfg) == 0.0


def test_live_overlay_alpha_disabled() -> None:
    cfg = opening_card_cfg(appear_at=10.0, display_time=30.0)
    assert live_overlay_alpha(25.0, cfg, enabled=False, preview=False) == 0.0
    assert live_overlay_alpha(25.0, cfg, enabled=False, preview=True) == 0.0


def test_live_overlay_alpha_preview_always_on() -> None:
    cfg = opening_card_cfg(appear_at=10.0, display_time=30.0)
    assert live_overlay_alpha(0.0, cfg, enabled=True, preview=True) == 1.0
    assert live_overlay_alpha(9.9, cfg, enabled=True, preview=True) == 1.0
    assert live_overlay_alpha(41.0, cfg, enabled=True, preview=True) == 1.0


def test_live_overlay_alpha_timed_window_unchanged() -> None:
    cfg = opening_card_cfg(appear_at=10.0, display_time=30.0)
    for t_sec in (9.9, 10.0, 15.0, 25.0, 40.0, 41.0):
        assert live_overlay_alpha(t_sec, cfg, enabled=True, preview=False) == overlay_visible_alpha(
            t_sec, cfg
        )


def test_build_live_overlay_config_overrides_runtime_fields() -> None:
    base = opening_card_cfg(
        enabled=False,
        appear_at=1.0,
        display_time=2.0,
        placement=TOP_LEFT,
        title_font_size=8,
        body_font_size=8,
        opacity=0.25,
        border_width=1,
    )
    runtime = replace(
        default_overlay_card_runtime(),
        enabled=True,
        placement=BOTTOM_RIGHT,
        title_font_size=14,
        title_font="dejavusans",
        title_margin_bottom=6,
        body_font_size=12,
        body_font="dejavuserif",
        opacity_pct=75,
        border_width=4,
        title_content="Live title override",
        body_content="Live body override",
        background_padding=8,
        animation=OverlayAnimationRuntime(
            type="slide",
            slide_direction="right",
            duration=0.8,
            easing="expo",
            appear_at=20.0,
            display_time=40.0,
        ),
    )
    merged = build_live_overlay_config(runtime)
    assert merged.enabled is True
    assert merged.title.content == "Live title override"
    assert merged.title.content != base.title.content
    assert merged.body.content == "Live body override"
    assert merged.body.content != base.body.content
    assert merged.animation.appear_at == 20.0
    assert merged.animation.display_time == 40.0
    assert merged.animation.type == "slide"
    assert merged.animation.slide_direction == "right"
    assert merged.placement == BOTTOM_RIGHT
    assert merged.title.font_size == 14
    assert merged.title.font == "dejavusans"
    assert merged.title.margin_bottom == 6
    assert merged.body.font_size == 12
    assert merged.body.font == "dejavuserif"
    assert merged.title.colour == runtime.title_colour
    assert merged.title.background_colour == runtime.title_background_colour
    assert merged.body.colour == runtime.body_colour
    assert merged.body.background_colour == runtime.body_background_colour
    assert merged.background.padding == 8
    assert merged.background.padding != base.background.padding
    assert merged.background.colour == runtime.background_colour
    assert merged.background.opacity == 0.75
    assert merged.background.border.colour == runtime.border_colour
    assert merged.background.border.width == 4


def test_card_runtime_from_cfg_reads_title_content() -> None:
    base = opening_card_cfg()
    card = replace(base, title=replace(base.title, content="From YAML"))
    runtime = _card_runtime_from_cfg(card)
    assert runtime.title_content == "From YAML"


def test_card_runtime_from_cfg_reads_body_content() -> None:
    base = opening_card_cfg()
    card = replace(base, body=replace(base.body, content="Body from YAML"))
    runtime = _card_runtime_from_cfg(card)
    assert runtime.body_content == "Body from YAML"


def test_overlay_card_persist_values_uses_runtime_title_content() -> None:
    base = opening_card_cfg()
    runtime = _card_runtime_from_cfg(base)
    runtime.title_content = "Persisted title"
    values = _overlay_card_persist_values(runtime)
    assert values["title"]["content"] == "Persisted title"
    assert values["title"]["content"] != base.title.content


def test_overlay_card_persist_values_uses_runtime_body_content() -> None:
    base = opening_card_cfg()
    runtime = _card_runtime_from_cfg(base)
    runtime.body_content = "Persisted body"
    values = _overlay_card_persist_values(runtime)
    assert values["body"]["content"] == "Persisted body"
    assert values["body"]["content"] != base.body.content


def test_card_runtime_from_cfg_reads_colours() -> None:
    base = opening_card_cfg()
    card = replace(
        base,
        title=replace(
            base.title,
            colour=(10, 20, 30),
            background_colour=(40, 50, 60),
        ),
        body=replace(
            base.body,
            colour=(70, 80, 90),
            background_colour=(100, 110, 120),
        ),
        background=replace(
            base.background,
            colour=(130, 140, 150),
            border=replace(base.background.border, colour=(160, 170, 180)),
        ),
    )
    runtime = _card_runtime_from_cfg(card)
    assert runtime.title_colour == (10, 20, 30)
    assert runtime.title_background_colour == (40, 50, 60)
    assert runtime.body_colour == (70, 80, 90)
    assert runtime.body_background_colour == (100, 110, 120)
    assert runtime.background_colour == (130, 140, 150)
    assert runtime.border_colour == (160, 170, 180)


def test_card_runtime_from_cfg_reads_background_padding() -> None:
    base = opening_card_cfg()
    card = replace(
        base,
        background=replace(base.background, padding=7),
    )
    runtime = _card_runtime_from_cfg(card)
    assert runtime.background_padding == 7


def test_overlay_card_persist_values_uses_runtime_colours() -> None:
    base = opening_card_cfg()
    runtime = _card_runtime_from_cfg(base)
    runtime.title_colour = (1, 2, 3)
    runtime.title_background_colour = (4, 5, 6)
    runtime.body_colour = (7, 8, 9)
    runtime.body_background_colour = None
    runtime.background_colour = (11, 12, 13)
    runtime.border_colour = (14, 15, 16)
    values = _overlay_card_persist_values(runtime)
    assert values["title"]["colour"] == (1, 2, 3)
    assert values["title"]["background_colour"] == (4, 5, 6)
    assert values["body"]["colour"] == (7, 8, 9)
    assert values["body"]["background_colour"] is None
    assert values["background"]["colour"] == (11, 12, 13)
    assert values["background"]["border"]["colour"] == (14, 15, 16)
    assert values["title"]["colour"] != base.title.colour
    assert values["background"]["colour"] != base.background.colour
    assert values["background"]["padding"] == runtime.background_padding


def test_build_live_overlay_config_uses_runtime_colours() -> None:
    base = opening_card_cfg()
    runtime = replace(
        default_overlay_card_runtime(),
        title_colour=(9, 8, 7),
        title_background_colour=(6, 5, 4),
        body_colour=(3, 2, 1),
        body_background_colour=None,
        background_colour=(21, 22, 23),
        border_colour=(24, 25, 26),
    )
    merged = build_live_overlay_config(runtime)
    assert merged.title.colour == (9, 8, 7)
    assert merged.title.background_colour == (6, 5, 4)
    assert merged.body.colour == (3, 2, 1)
    assert merged.body.background_colour is None
    assert merged.background.colour == (21, 22, 23)
    assert merged.background.border.colour == (24, 25, 26)
    assert merged.title.colour != base.title.colour
    assert merged.background.colour != base.background.colour
    assert merged.background.padding == runtime.background_padding


def test_overlay_card_persist_values_uses_runtime_padding() -> None:
    base = opening_card_cfg(padding=10)
    runtime = _card_runtime_from_cfg(base)
    runtime.background_padding = 9
    values = _overlay_card_persist_values(runtime)
    assert values["background"]["padding"] == 9
    assert values["background"]["padding"] != base.background.padding


def test_build_live_overlay_config_uses_runtime_padding() -> None:
    runtime = replace(
        default_overlay_card_runtime(),
        background_padding=5,
    )
    merged = build_live_overlay_config(runtime)
    assert merged.background.padding == 5


@pytest.mark.parametrize("anchor", CARD_ANCHORS)
def test_panel_position_puts_the_anchor_at_its_point(anchor) -> None:
    cfg = opening_card_cfg(placement=CardPlacement(anchor, 0.5, 0.5))
    x, y = panel_position(cfg, 100, 50, 1280, 720)
    left = {"left": 640, "right": 540}.get(anchor.split("-")[-1], 590)
    top = {"top": 360, "bottom": 310}.get(anchor.split("-")[0], 335)
    assert (x, y) == (left, top)


def test_panel_position_keeps_the_middle_on_the_frame() -> None:
    cfg = opening_card_cfg(placement=CardPlacement("top-left", 3.0, -3.0))
    assert panel_position(cfg, 100, 50, 1280, 720) == (1230, -25)


def test_text_line_backgrounds_are_tight_to_glyphs() -> None:
    pygame.init()
    cfg = RenderOverlayCardConfig(
        enabled=True,
        title=text_block("Title", font_size=12, background_colour=(51, 51, 255)),
        body=text_block(
            "Line one\nLine two",
            font_size=10,
            background_colour=(255, 51, 51),
        ),
        animation=RenderOverlayAnimationConfig(
            type="fade",
            slide_direction="left",
            duration=0.8,
            easing="expo",
            appear_at=10.0,
            display_time=30.0,
        ),
        placement=BOTTOM_LEFT,
        background=RenderOverlayBackgroundConfig(
            padding=10,
            colour=(34, 51, 68),
            opacity=1.0,
            border=RenderOverlayBorderConfig(colour=(200, 100, 50), width=2),
        ),
    )
    panel = build_panel_surface(cfg, 1920, 1080)
    title_bg = cfg.title.background_colour
    body_bg = cfg.body.background_colour
    panel_bg = cfg.background.colour

    title_bg_pixels = 0
    body_bg_pixels = 0
    panel_bg_pixels = 0
    width, height = panel.get_size()
    for y in range(height):
        for x in range(width):
            r, g, b, a = panel.get_at((x, y))
            if a == 0:
                continue
            if (r, g, b) == title_bg:
                title_bg_pixels += 1
            elif (r, g, b) == body_bg:
                body_bg_pixels += 1
            elif (r, g, b) == panel_bg:
                panel_bg_pixels += 1

    assert title_bg_pixels > 0
    assert body_bg_pixels > 0
    assert panel_bg_pixels > title_bg_pixels + body_bg_pixels


def test_text_line_without_background_skips_tight_rect() -> None:
    pygame.init()
    cfg = RenderOverlayCardConfig(
        enabled=True,
        title=text_block("Title", font_size=12, background_colour=(51, 51, 255)),
        body=text_block("Line one", font_size=10, background_colour=None),
        animation=RenderOverlayAnimationConfig(
            type="fade",
            slide_direction="left",
            duration=0.8,
            easing="expo",
            appear_at=10.0,
            display_time=30.0,
        ),
        placement=BOTTOM_LEFT,
        background=RenderOverlayBackgroundConfig(
            padding=10,
            colour=(34, 51, 68),
            opacity=1.0,
            border=RenderOverlayBorderConfig(colour=(200, 100, 50), width=2),
        ),
    )
    panel = build_panel_surface(cfg, 1920, 1080)
    title_bg = cfg.title.background_colour
    assert title_bg is not None
    stray_bg = (255, 51, 51)
    title_bg_pixels = 0
    stray_pixels = 0
    width, height = panel.get_size()
    for y in range(height):
        for x in range(width):
            r, g, b, a = panel.get_at((x, y))
            if a == 0:
                continue
            if (r, g, b) == title_bg:
                title_bg_pixels += 1
            elif (r, g, b) == stray_bg:
                stray_pixels += 1

    assert title_bg_pixels > 0
    assert stray_pixels == 0


def test_border_alpha_matches_background() -> None:
    pygame.init()
    cfg = opening_card_cfg(opacity=0.5, border_width=2)
    panel = build_panel_surface(cfg, 1920, 1080)
    expected_alpha = _background_pixel_alpha(cfg)

    bg_colour = cfg.background.colour
    found_bg = False
    found_border = False
    border_colour = cfg.background.border.colour
    width, height = panel.get_size()
    border_width = cfg.background.border.width

    for y in range(height):
        for x in range(width):
            r, g, b, a = panel.get_at((x, y))
            if (r, g, b) == bg_colour and a == expected_alpha:
                found_bg = True
            if (r, g, b) == border_colour and a == expected_alpha:
                found_border = True

    assert expected_alpha == int(round(255 * 0.5))
    assert found_bg
    assert found_border
    assert panel.get_at((0, 0))[:3] == border_colour
    assert panel.get_at((border_width, border_width))[:3] == bg_colour


def test_border_grows_outward_not_inward() -> None:
    pygame.init()
    cfg_no_border = opening_card_cfg(border_width=0)
    cfg_border = opening_card_cfg(border_width=4)
    panel_none = build_panel_surface(cfg_no_border, 1920, 1080)
    panel_border = build_panel_surface(cfg_border, 1920, 1080)
    w0, h0 = panel_none.get_size()
    w1, h1 = panel_border.get_size()
    assert w1 == w0 + 8
    assert h1 == h0 + 8


def test_composite_overlay_noop_before_start() -> None:
    compositor = recording_compositor()
    cfg = opening_card_cfg(appear_at=10.0)
    composite_overlay(
        compositor, cfg, 5.0, 1280, 720, panel=MagicMock()
    )
    compositor.upload_overlay_texture.assert_not_called()
    compositor.draw_content_overlay.assert_not_called()
    compositor.draw_overlay.assert_not_called()


def test_composite_overlay_draws_when_visible() -> None:
    pygame.init()
    compositor = recording_compositor()
    compositor.upload_overlay_texture.return_value = 99
    compositor.content_width = 1280
    cfg = opening_card_cfg(appear_at=0.0, display_time=30.0)
    panel = build_panel_surface(cfg, 1920, 1080)

    composite_overlay(compositor, cfg, 15.0, 1280, 720, panel=panel)

    compositor.upload_overlay_texture.assert_called_once()
    compositor.draw_content_overlay.assert_called_once_with(
        99,
        panel_position(cfg, panel.get_width(), panel.get_height(), 1280, 720)[0],
        panel_position(cfg, panel.get_width(), panel.get_height(), 1280, 720)[1],
        panel.get_width(),
        panel.get_height(),
        alpha=1.0,
    )
    compositor.draw_overlay.assert_not_called()


def test_composite_overlay_with_alpha_uses_precomputed_alpha() -> None:
    pygame.init()
    compositor = recording_compositor()
    compositor.upload_overlay_texture.return_value = 42
    cfg = opening_card_cfg(appear_at=10.0, display_time=30.0)
    panel = build_panel_surface(cfg, 1920, 1080)

    composite_overlay_with_alpha(
        compositor, cfg, 0.5, 1280, 720, panel=panel
    )

    compositor.draw_content_overlay.assert_called_once()
    assert compositor.draw_content_overlay.call_args.kwargs["alpha"] == 0.5
    compositor.draw_overlay.assert_not_called()


def test_composite_overlay_uses_content_not_display_target() -> None:
    pygame.init()
    compositor = recording_compositor()
    compositor.upload_overlay_texture.return_value = 7
    cfg = opening_card_cfg(appear_at=0.0, display_time=30.0, placement=BOTTOM_RIGHT)
    panel = build_panel_surface(cfg, 1920, 1080)
    content_w, content_h = 1280, 720
    compositor.content_width = content_w

    composite_overlay_with_alpha(
        compositor, cfg, 1.0, content_w, content_h, panel=panel
    )

    compositor.draw_content_overlay.assert_called_once()
    compositor.draw_overlay.assert_not_called()
    pos = panel_position(cfg, panel.get_width(), panel.get_height(), content_w, content_h)
    compositor.draw_content_overlay.assert_called_with(
        7, pos[0], pos[1], panel.get_width(), panel.get_height(), alpha=1.0
    )


def test_composite_overlay_scales_to_smaller_content() -> None:
    pygame.init()
    compositor = recording_compositor()
    compositor.upload_overlay_texture.return_value = 7
    cfg = opening_card_cfg(appear_at=0.0, display_time=30.0, placement=BOTTOM_RIGHT)
    panel = build_panel_surface(cfg, 1920, 1080)
    output_w, output_h = 1920, 1080
    compositor.content_width = 960

    composite_overlay_with_alpha(
        compositor, cfg, 1.0, output_w, output_h, panel=panel
    )

    pos = panel_position(cfg, panel.get_width(), panel.get_height(), output_w, output_h)
    left = round(pos[0] * 0.5)
    top = round(pos[1] * 0.5)
    right = round((pos[0] + panel.get_width()) * 0.5)
    bottom = round((pos[1] + panel.get_height()) * 0.5)
    compositor.draw_content_overlay.assert_called_once_with(
        7, left, top, right - left, bottom - top, alpha=1.0
    )


def test_panel_surface_key_ignores_position() -> None:
    cfg_a = opening_card_cfg(placement=TOP_LEFT)
    cfg_b = opening_card_cfg(placement=BOTTOM_RIGHT)
    assert panel_surface_key(cfg_a, 1920, 1080) == panel_surface_key(
        cfg_b, 1920, 1080
    )


def test_slide_animation_offset_mid_entrance() -> None:
    cfg = opening_card_cfg(animation_type="slide", slide_direction="left", appear_at=0.0)
    panel_w, panel_h = 200, 100
    mid = DEFAULT_RENDER_OVERLAY_ANIMATION_DURATION * 0.5
    state = overlay_animation_state(mid, cfg, panel_w=panel_w, panel_h=panel_h)
    expected_progress = ease_out_expo(0.5)
    assert state.visible is True
    assert state.settled is False
    assert state.panel_offset_x == pytest.approx(-panel_w * (1.0 - expected_progress))
    assert state.panel_offset_y == 0.0


def test_wipe_animation_clip_progress() -> None:
    cfg = opening_card_cfg(animation_type="wipe", slide_direction="left", appear_at=0.0)
    mid = DEFAULT_RENDER_OVERLAY_ANIMATION_DURATION * 0.5
    state = overlay_animation_state(mid, cfg, panel_w=200, panel_h=100)
    expected = ease_out_expo(0.5)
    assert state.layers["background"].wipe_progress == pytest.approx(expected)
    assert state.panel_offset_x == 0.0


def test_cascade_stagger_phases() -> None:
    cfg = opening_card_cfg(
        animation_type="cascade",
        slide_direction="left",
        duration=0.8,
        easing="expo",
        appear_at=0.0,
        title_background_colour=(10, 20, 30),
    )
    layer_names = ("background", "title_bar", "title", "body")
    # Just after first layer starts, second still at rest.
    t = OVERLAY_STAGGER_FRACTION * DEFAULT_RENDER_OVERLAY_ANIMATION_DURATION * 0.5
    state = overlay_animation_state(
        t, cfg, panel_w=200, panel_h=100, layer_names=layer_names
    )
    assert state.layers["background"].offset_x < 0.0
    assert state.layers["title_bar"].offset_x == pytest.approx(-200.0)
    assert state.layers["title"].offset_x == pytest.approx(-200.0)


def test_non_fade_visible_alpha_is_binary_window() -> None:
    cfg = opening_card_cfg(animation_type="slide", appear_at=10.0, display_time=30.0)
    assert overlay_visible_alpha(9.9, cfg) == 0.0
    assert overlay_visible_alpha(25.0, cfg) == 1.0
    assert overlay_visible_alpha(41.0, cfg) == 0.0


def test_closing_card_start_time_counts_from_song_start() -> None:
    assert closing_card_start_time(
        ends_at=None, display_time=30.0, song_duration=180.0
    ) == 150.0
    assert closing_card_start_time(
        ends_at=95.0, display_time=20.0, song_duration=100.0
    ) == 75.0


def test_closing_card_ends_on_the_last_whole_second_until_set() -> None:
    assert closing_card_last_second(225.7) == 225.0
    assert closing_card_end_time(None, 225.7) == 225.0
    assert closing_card_end_time(226.0, 225.7) == 225.7
    assert closing_card_end_time(200.0, 225.7) == 200.0
    cfg = closing_card_cfg(ends_at=None, display_time=30.0)
    assert closing_overlay_visible_alpha(225.1, cfg, 225.7) == 0.0


def test_closing_overlay_visible_alpha_window() -> None:
    cfg = closing_card_cfg(display_time=30.0)
    song_duration = 100.0
    # Visible from 70..100
    assert closing_overlay_visible_alpha(69.9, cfg, song_duration) == 0.0
    fade = DEFAULT_RENDER_OVERLAY_ANIMATION_DURATION
    assert closing_overlay_visible_alpha(70.0 + fade, cfg, song_duration) == pytest.approx(
        1.0, abs=1e-2
    )
    assert closing_overlay_visible_alpha(85.0, cfg, song_duration) == 1.0
    assert closing_overlay_visible_alpha(100.0, cfg, song_duration) == 0.0
    assert closing_overlay_visible_alpha(100.1, cfg, song_duration) == 0.0


def test_live_overlay_alpha_closing_requires_song_duration() -> None:
    cfg = closing_card_cfg(display_time=30.0)
    assert live_overlay_alpha(85.0, cfg, enabled=True, preview=False) == 0.0
    assert (
        live_overlay_alpha(
            85.0, cfg, enabled=True, preview=False, song_duration=100.0
        )
        == 1.0
    )
    assert live_overlay_alpha(85.0, cfg, enabled=True, preview=True) == 1.0



def test_closing_card_persist_values_ends_at() -> None:
    runtime = _card_runtime_from_cfg(closing_card_cfg(ends_at=None))
    assert _overlay_card_persist_values(runtime)["animation"]["ends_at"] is None
    runtime.animation.ends_at = 120.0
    assert _overlay_card_persist_values(runtime)["animation"]["ends_at"] == 120.0


def _closing_controls(song_duration: float) -> OverlayCardControls:
    session = MagicMock()
    session.overlays.closing_card = _card_runtime_from_cfg(closing_card_cfg())
    return OverlayCardControls(session, "closing_card", song_duration)


def test_closing_card_time_is_a_plain_time_inside_the_song() -> None:
    controls = _closing_controls(225.7)
    assert controls.time() == 225.0
    for typed, kept in ((100.93, 100.93), (300.0, 225.7), (-5.0, 0.0)):
        controls.set_time(typed)
        assert controls.time() == controls._card().animation.ends_at == kept


@pytest.mark.parametrize("card", ("opening_card", "closing_card"))
def test_card_time_rows_step_and_travel_like_a_text_clip(card: str) -> None:
    controls = make_controls(("layer_1",))
    controls.session.timeline.placement_snap = "off"
    desc = RowDescriptor(RowKind.OVERLAY_CARD_TIME, card=card)
    spec = row_spec(desc.kind)

    def shown() -> str:
        return spec.format_value(controls.build_view_state(paused=True), desc)

    spec.numeric.write(controls, desc, 30.0)
    assert shown() == "00:30.00"
    apply_field_horizontal(controls, desc, True, False)
    assert shown() == "00:30.10"
    apply_field_travel(controls, desc, True, 60.0)
    assert spec.numeric.read(controls, desc) == pytest.approx(90.1, abs=0.11)
    apply_field_travel(controls, desc, True, 60.0)
    assert shown() == "02:00.00"
    assert spec.numeric.limits(controls, desc) == (0.0, 120.0)


@pytest.mark.parametrize(
    ("easing", "fn"),
    [("linear", linear), ("smooth", smoothstep), ("cubic", ease_out_cubic)],
)
def test_slide_uses_chosen_easing_and_duration(easing, fn) -> None:
    cfg = opening_card_cfg(
        animation_type="slide", appear_at=0.0, duration=2.0, easing=easing
    )
    state = overlay_animation_state(0.5, cfg, panel_w=200, panel_h=100)
    assert state.panel_offset_x == pytest.approx(-200.0 * (1.0 - fn(0.25)))
    settled = overlay_animation_state(2.0, cfg, panel_w=200, panel_h=100)
    assert settled.settled is True


def test_fade_uses_chosen_easing_and_duration() -> None:
    cfg = opening_card_cfg(appear_at=0.0, duration=4.0, easing="linear")
    assert overlay_visible_alpha(1.0, cfg) == pytest.approx(0.25)
    assert overlay_visible_alpha(29.0, cfg) == pytest.approx(0.25)


def test_duration_shortens_to_fit_display_time() -> None:
    cfg = opening_card_cfg(
        animation_type="slide",
        appear_at=0.0,
        display_time=2.0,
        duration=5.0,
        easing="linear",
    )
    # Entrance fits in half the window: halfway through it at 0.5s.
    state = overlay_animation_state(0.5, cfg, panel_w=200, panel_h=100)
    assert state.panel_offset_x == pytest.approx(-100.0)


def test_controls_set_duration_and_step_easing() -> None:
    from cleave.config_schema.render.overlays import (
        RENDER_OVERLAY_ANIMATION_DURATION_MIN,
    )

    session = MagicMock()
    session.overlays.opening_card = default_overlay_card_runtime(closing=False)
    overlays = session.overlays
    controls = OverlayCardControls(session, "opening_card", 100.0)
    controls.set_animation_duration(0.0)
    assert overlays.opening_card.animation.duration == RENDER_OVERLAY_ANIMATION_DURATION_MIN
    controls.set_animation_duration(1.234)
    assert overlays.opening_card.animation.duration == 1.23
    assert overlays.opening_card.animation.easing == "expo"
    controls.step_easing(delta=1)
    assert overlays.opening_card.animation.easing == "back"
    controls.step_easing(delta=1)
    assert overlays.opening_card.animation.easing == "back"


def _slide_draw_x(placement: CardPlacement, direction: str, t_sec: float) -> tuple[int, int, int]:
    """Where a sliding card is drawn: its left edge, width, and full width."""
    pygame.init()
    compositor = recording_compositor()
    compositor.content_width = 1920
    cfg = opening_card_cfg(
        appear_at=0.0,
        animation_type="slide",
        slide_direction=direction,
        easing="linear",
        duration=1.0,
        placement=placement,
    )
    composite_overlay_with_alpha(compositor, cfg, 1.0, 1920, 1080, t_sec=t_sec)
    full = build_panel_surface(cfg, 1920, 1080).get_width()
    if not compositor.draw_content_overlay.called:
        return 0, 0, full
    _tex, x, _y, w, _h = compositor.draw_content_overlay.call_args.args
    return x, w, full


@pytest.mark.parametrize("direction", ["left", "right"])
def test_a_slide_from_the_middle_starts_off_the_frame(direction: str) -> None:
    middle = CardPlacement("centre", 0.5, 0.5)
    _x, shown, full = _slide_draw_x(middle, direction, 0.01)
    # A hundredth of the way in, only a sliver has crossed the edge.
    assert 0 < shown < full / 4
    x, shown, full = _slide_draw_x(middle, direction, 5.0)
    assert (x, shown) == ((1920 - full) // 2, full)
