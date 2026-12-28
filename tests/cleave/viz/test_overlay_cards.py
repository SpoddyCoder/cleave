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
)
from cleave.config_schema.render.overlays import (
    DEFAULT_RENDER_OVERLAY_ANIMATION_DURATION,
)
from cleave.placement import CARD_ANCHORS, CardPlacement
from cleave.easing import ease_out_cubic, ease_out_expo, linear, smoothstep
from cleave.viz.overlay_cards import (
    OVERLAY_STAGGER_FRACTION,
    _background_pixel_alpha,
    build_panel_surface,
    composite_overlay,
    composite_overlay_with_alpha,
    live_overlay_alpha,
    overlay_animation_state,
    overlay_visible_alpha,
    panel_position,
    panel_surface_key,
    text_clip_card_config,
)
from cleave.text_layers import TextClip
from tests.support.overlay_cards import (
    card_cfg,
    text_block,
    text_layer,
)


TOP_LEFT = CardPlacement("top-left", 0.05, 0.05)
BOTTOM_LEFT = CardPlacement("bottom-left", 0.05, 0.95)
BOTTOM_RIGHT = CardPlacement("bottom-right", 0.95, 0.95)


def test_overlay_visible_alpha_before_start() -> None:
    cfg = card_cfg(appear_at=10.0, display_time=30.0)
    assert overlay_visible_alpha(9.9, cfg) == 0.0


def test_overlay_visible_alpha_fade_in() -> None:
    cfg = card_cfg(appear_at=10.0, display_time=30.0)
    fade = DEFAULT_RENDER_OVERLAY_ANIMATION_DURATION
    assert overlay_visible_alpha(10.0, cfg) == 0.0
    assert overlay_visible_alpha(10.0 + fade * 0.5, cfg) == pytest.approx(
        ease_out_expo(0.5)
    )
    assert overlay_visible_alpha(10.0 + fade, cfg) == 1.0


def test_overlay_visible_alpha_mid_hold() -> None:
    cfg = card_cfg(appear_at=10.0, display_time=30.0)
    assert overlay_visible_alpha(25.0, cfg) == 1.0


def test_overlay_visible_alpha_fade_out() -> None:
    cfg = card_cfg(appear_at=10.0, display_time=30.0)
    fade = DEFAULT_RENDER_OVERLAY_ANIMATION_DURATION
    end = 10.0 + 30.0
    assert overlay_visible_alpha(end - fade, cfg) == pytest.approx(1.0, abs=1e-2)
    assert overlay_visible_alpha(end - fade * 0.5, cfg) == pytest.approx(
        ease_out_expo(0.5)
    )
    assert overlay_visible_alpha(end, cfg) == 0.0


def test_overlay_visible_alpha_after_window() -> None:
    cfg = card_cfg(appear_at=10.0, display_time=30.0)
    assert overlay_visible_alpha(41.0, cfg) == 0.0


def test_overlay_visible_alpha_disabled() -> None:
    cfg = card_cfg(enabled=False)
    assert overlay_visible_alpha(25.0, cfg) == 0.0


def test_live_overlay_alpha_disabled() -> None:
    cfg = card_cfg(appear_at=10.0, display_time=30.0)
    assert live_overlay_alpha(25.0, cfg, enabled=False, preview=False) == 0.0
    assert live_overlay_alpha(25.0, cfg, enabled=False, preview=True) == 0.0


def test_live_overlay_alpha_preview_always_on() -> None:
    cfg = card_cfg(appear_at=10.0, display_time=30.0)
    assert live_overlay_alpha(0.0, cfg, enabled=True, preview=True) == 1.0
    assert live_overlay_alpha(9.9, cfg, enabled=True, preview=True) == 1.0
    assert live_overlay_alpha(41.0, cfg, enabled=True, preview=True) == 1.0


def test_live_overlay_alpha_timed_window_unchanged() -> None:
    cfg = card_cfg(appear_at=10.0, display_time=30.0)
    for t_sec in (9.9, 10.0, 15.0, 25.0, 40.0, 41.0):
        assert live_overlay_alpha(t_sec, cfg, enabled=True, preview=False) == overlay_visible_alpha(
            t_sec, cfg
        )


def test_a_clip_draws_with_its_title_while_the_layer_shows_titles() -> None:
    clip = TextClip(20.0, 60.0, "Words", "Name")
    layer = text_layer(clip, title=True, align="right")
    cfg = text_clip_card_config(layer, clip, None)
    assert cfg.title is not None and cfg.title.content == "Name"
    assert cfg.title.colour == layer.title.colour
    assert cfg.title.background_colour == layer.title.background_colour
    assert (cfg.title.margin_bottom, cfg.title.align) == (8, "right")
    assert (cfg.body.content, cfg.body.colour) == ("Words", layer.text.colour)
    assert (cfg.animation.appear_at, cfg.animation.display_time) == (20.0, 40.0)
    assert cfg.placement == layer.placement and cfg.background == layer.background
    assert text_clip_card_config(layer, replace(clip, title=""), None).title is None
    assert text_clip_card_config(text_layer(clip), clip, None).title is None


def test_a_card_cascades_its_title_background_in_first() -> None:
    clip = TextClip(0.0, 10.0, "Words", "Name")
    layer = text_layer(clip, title=True, animation_type="cascade", duration=2.0)
    cfg = text_clip_card_config(layer, clip, None)
    layers = overlay_animation_state(1.0, cfg, panel_w=200, panel_h=100).layers
    to_go = {name: abs(part.offset_x) for name, part in layers.items()}
    assert to_go["title_bar"] < to_go["title"] < to_go["body"]


@pytest.mark.parametrize("anchor", CARD_ANCHORS)
def test_panel_position_puts_the_anchor_at_its_point(anchor) -> None:
    cfg = card_cfg(placement=CardPlacement(anchor, 0.5, 0.5))
    x, y = panel_position(cfg, 100, 50, 1280, 720)
    left = {"left": 640, "right": 540}.get(anchor.split("-")[-1], 590)
    top = {"top": 360, "bottom": 310}.get(anchor.split("-")[0], 335)
    assert (x, y) == (left, top)


def test_panel_position_keeps_the_middle_on_the_frame() -> None:
    cfg = card_cfg(placement=CardPlacement("top-left", 3.0, -3.0))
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
    cfg = card_cfg(opacity=0.5, border_width=2)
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
    cfg_no_border = card_cfg(border_width=0)
    cfg_border = card_cfg(border_width=4)
    panel_none = build_panel_surface(cfg_no_border, 1920, 1080)
    panel_border = build_panel_surface(cfg_border, 1920, 1080)
    w0, h0 = panel_none.get_size()
    w1, h1 = panel_border.get_size()
    assert w1 == w0 + 8
    assert h1 == h0 + 8


def test_composite_overlay_noop_before_start() -> None:
    compositor = recording_compositor()
    cfg = card_cfg(appear_at=10.0)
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
    cfg = card_cfg(appear_at=0.0, display_time=30.0)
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
    cfg = card_cfg(appear_at=10.0, display_time=30.0)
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
    cfg = card_cfg(appear_at=0.0, display_time=30.0, placement=BOTTOM_RIGHT)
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
    cfg = card_cfg(appear_at=0.0, display_time=30.0, placement=BOTTOM_RIGHT)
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
    cfg_a = card_cfg(placement=TOP_LEFT)
    cfg_b = card_cfg(placement=BOTTOM_RIGHT)
    assert panel_surface_key(cfg_a, 1920, 1080) == panel_surface_key(
        cfg_b, 1920, 1080
    )


def test_slide_animation_offset_mid_entrance() -> None:
    cfg = card_cfg(animation_type="slide", slide_direction="left", appear_at=0.0)
    panel_w, panel_h = 200, 100
    mid = DEFAULT_RENDER_OVERLAY_ANIMATION_DURATION * 0.5
    state = overlay_animation_state(mid, cfg, panel_w=panel_w, panel_h=panel_h)
    expected_progress = ease_out_expo(0.5)
    assert state.visible is True
    assert state.settled is False
    assert state.panel_offset_x == pytest.approx(-panel_w * (1.0 - expected_progress))
    assert state.panel_offset_y == 0.0


def test_wipe_animation_clip_progress() -> None:
    cfg = card_cfg(animation_type="wipe", slide_direction="left", appear_at=0.0)
    mid = DEFAULT_RENDER_OVERLAY_ANIMATION_DURATION * 0.5
    state = overlay_animation_state(mid, cfg, panel_w=200, panel_h=100)
    expected = ease_out_expo(0.5)
    assert state.layers["background"].wipe_progress == pytest.approx(expected)
    assert state.panel_offset_x == 0.0


def test_cascade_stagger_phases() -> None:
    cfg = card_cfg(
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
    cfg = card_cfg(animation_type="slide", appear_at=10.0, display_time=30.0)
    assert overlay_visible_alpha(9.9, cfg) == 0.0
    assert overlay_visible_alpha(25.0, cfg) == 1.0
    assert overlay_visible_alpha(41.0, cfg) == 0.0


def test_a_clip_past_the_songs_end_leaves_with_the_song() -> None:
    clip = TextClip(70.0, 110.0, "Words", "Credits")
    cfg = text_clip_card_config(text_layer(clip, title=True), clip, 100.0)
    assert overlay_visible_alpha(69.9, cfg) == 0.0
    assert overlay_visible_alpha(85.0, cfg) == 1.0
    assert overlay_visible_alpha(100.0, cfg) == 0.0


@pytest.mark.parametrize(
    ("easing", "fn"),
    [("linear", linear), ("smooth", smoothstep), ("cubic", ease_out_cubic)],
)
def test_slide_uses_chosen_easing_and_duration(easing, fn) -> None:
    cfg = card_cfg(
        animation_type="slide", appear_at=0.0, duration=2.0, easing=easing
    )
    state = overlay_animation_state(0.5, cfg, panel_w=200, panel_h=100)
    assert state.panel_offset_x == pytest.approx(-200.0 * (1.0 - fn(0.25)))
    settled = overlay_animation_state(2.0, cfg, panel_w=200, panel_h=100)
    assert settled.settled is True


def test_fade_uses_chosen_easing_and_duration() -> None:
    cfg = card_cfg(appear_at=0.0, duration=4.0, easing="linear")
    assert overlay_visible_alpha(1.0, cfg) == pytest.approx(0.25)
    assert overlay_visible_alpha(29.0, cfg) == pytest.approx(0.25)


def test_duration_shortens_to_fit_display_time() -> None:
    cfg = card_cfg(
        animation_type="slide",
        appear_at=0.0,
        display_time=2.0,
        duration=5.0,
        easing="linear",
    )
    # Entrance fits in half the window: halfway through it at 0.5s.
    state = overlay_animation_state(0.5, cfg, panel_w=200, panel_h=100)
    assert state.panel_offset_x == pytest.approx(-100.0)


def _slide_draw_x(placement: CardPlacement, direction: str, t_sec: float) -> tuple[int, int, int]:
    """Where a sliding card is drawn: its left edge, width, and full width."""
    pygame.init()
    compositor = recording_compositor()
    compositor.content_width = 1920
    cfg = card_cfg(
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
