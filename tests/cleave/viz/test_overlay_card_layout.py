"""Card size and line breaks: the same share of the frame at every resolution."""

from __future__ import annotations

from dataclasses import replace

import pygame
import pytest

from cleave.placement import CardPlacement
from cleave.viz.overlay_card_layout import card_layout, card_rest_box, card_size
from cleave.viz.overlay_cards import build_overlay_layers
from tests.support.overlay_cards import opening_card_cfg, text_block

BASE = CardPlacement("bottom-left", 0.05, 0.95)
LONG = "Artist Name  -  Album Title  -  2026\n  second line, indented"


def _cfg(placement: CardPlacement = BASE, body: str = LONG):
    cfg = opening_card_cfg(
        placement=placement, title_font_size=40, padding=24, border_width=2
    )
    return replace(cfg, body=text_block(body, font_size=26))


@pytest.mark.parametrize("wrap_width", [None, 0.2])
def test_a_card_covers_the_same_share_at_every_resolution(wrap_width) -> None:
    cfg = _cfg(replace(BASE, scale=1.3, wrap=wrap_width is not None, wrap_width=wrap_width))
    lines = card_layout(cfg, 1920, 1080).body.lines
    share = card_size(cfg, 1920, 1080)
    for width, height in ((640, 360), (1280, 720), (3840, 2160)):
        assert card_layout(cfg, width, height).body.lines == lines
        assert card_size(cfg, width, height) == pytest.approx(share)
        layers = build_overlay_layers(cfg, width, height)
        # The drawn panel is that size too, bar what whole-pixel fonts add.
        assert layers.panel_w / width == pytest.approx(share[0], rel=0.03)
        assert layers.panel_h / height == pytest.approx(share[1], rel=0.03)


def test_an_upright_frame_measures_by_its_width() -> None:
    wide = card_layout(_cfg(), 1920, 1080)
    assert card_layout(_cfg(), 1080, 1920).px_per_unit == wide.px_per_unit


def test_wrap_breaks_between_words_and_keeps_the_spaces_in_a_line() -> None:
    assert card_layout(_cfg(), 1920, 1080).body.lines == tuple(LONG.split("\n"))
    lines = card_layout(_cfg(replace(BASE, wrap=True, wrap_width=0.2)), 1920, 1080).body.lines
    assert len(lines) > 2
    assert "  -  " in lines[0]
    assert "".join(lines).replace(" ", "") == LONG.replace(" ", "").replace("\n", "")
    assert any(line.startswith("  second") for line in lines)


def test_a_word_too_long_for_the_card_is_broken() -> None:
    cfg = _cfg(replace(BASE, wrap=True, wrap_width=0.15), body="Donaudampfschifffahrtsgesellschaft")
    lines = card_layout(cfg, 1920, 1080).body.lines
    assert len(lines) > 1
    assert "".join(lines) == "Donaudampfschifffahrtsgesellschaft"


def test_a_wrapped_card_is_as_wide_as_asked_even_with_short_text() -> None:
    cfg = _cfg(replace(BASE, wrap=True, wrap_width=0.5), body="Hi")
    assert card_size(cfg, 1920, 1080)[0] == pytest.approx(0.5)


def test_a_card_narrower_than_a_letter_still_lays_out() -> None:
    cfg = _cfg(replace(BASE, scale=4.0, wrap=True, wrap_width=0.05), body="WW\n\nW")
    layers = build_overlay_layers(cfg, 1920, 1080)
    assert layers.body is not None
    assert layers.body.rect.right <= layers.panel_w


def test_wrapping_at_its_own_width_changes_no_line() -> None:
    cfg = _cfg()
    width, _height = card_size(cfg, 1920, 1080)
    held = _cfg(replace(BASE, wrap=True, wrap_width=round(width, 4)))
    assert card_layout(held, 1920, 1080).body.lines == tuple(LONG.split("\n"))


def test_the_card_grows_away_from_its_anchor() -> None:
    short = card_rest_box(_cfg(body="Hi"), 1920, 1080)
    long = card_rest_box(_cfg(), 1920, 1080)
    assert long.width > short.width
    for box in (short, long):
        assert box.x - box.width / 2 == pytest.approx(0.05)
        assert box.y + box.height / 2 == pytest.approx(0.95)


def test_the_text_sits_inside_the_panel_at_every_scale() -> None:
    pygame.init()
    for scale in (0.25, 0.77, 1.0, 1.41, 3.3):
        for wrap_width in (None, 0.3):
            cfg = _cfg(replace(BASE, scale=scale, wrap=wrap_width is not None, wrap_width=wrap_width))
            layers = build_overlay_layers(cfg, 1920, 1080)
            panel = pygame.Rect(0, 0, layers.panel_w, layers.panel_h)
            assert layers.body is not None
            assert panel.contains(layers.title.rect)
            assert panel.contains(layers.body.rect)
