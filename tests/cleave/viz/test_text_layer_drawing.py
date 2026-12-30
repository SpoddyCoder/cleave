"""Text layers on the frame: which clip, when, where, and behind what."""

from __future__ import annotations

from dataclasses import replace
from unittest.mock import MagicMock, patch

import pygame
import pytest

from cleave.placement import CardPlacement
from cleave.viz.layer_stack import CardPanelCaches, FrameText, draw_layers
from cleave.viz.session import TuningSession
from cleave.viz.text_card_layout import card_layout
from cleave.viz.text_cards import build_card_layers, text_clip_card_config
from tests.support.compositor_mock import recording_compositor
from tests.support.text_cards import put_text_layers, text_clip, text_layer

SONG = 60.0
ONE = text_clip(1.0, 3.0, "one")
TWO = text_clip(3.0, 5.0, "two two")


def _session(*layers) -> TuningSession:
    session = TuningSession(layer_order=[])
    put_text_layers(session, layers)
    return session


def _draw(
    session: TuningSession,
    t_sec: float,
    *,
    cache: CardPanelCaches | None = None,
    preview: bool = False,
    held_layer: str | None = None,
    content: tuple[int, int] = (1920, 1080),
) -> MagicMock:
    core = MagicMock()
    core.compositor = recording_compositor()
    core.compositor.content_width, core.compositor.content_height = content
    draw_layers(
        core.compositor,
        core.post_process,
        session,
        {},
        session.drawn_layers(above_post_fx=True),
        t_sec,
        FrameText(SONG, hold_all=preview, held_layer=held_layer, panel_cache=cache),
    )
    return core.compositor.draw_content_overlay


def _drawn_text(session: TuningSession, t_sec: float, **kwargs) -> list[str]:
    with patch("cleave.viz.layer_stack.composite_card_with_alpha") as composite:
        _draw(session, t_sec, **kwargs)
    return [call.args[1].body.content for call in composite.call_args_list]


def test_each_layer_draws_the_clip_at_the_time() -> None:
    session = _session(text_layer(ONE, TWO))
    shown = {t: _drawn_text(session, t) for t in (0.5, 2.0, 4.0, 5.5)}
    assert shown == {0.5: [], 2.0: ["one"], 4.0: ["two two"], 5.5: []}


def test_touching_clips_hand_over_without_both_on_screen() -> None:
    session = _session(text_layer(ONE, TWO, animation_type="wipe"))
    assert _drawn_text(session, 2.999) == ["one"]
    assert _drawn_text(session, 3.0) == ["two two"]


def _panel_drawn(session: TuningSession, t_sec: float, cache) -> tuple:
    """What was drawn and where, without the texture, new on every draw."""
    call = _draw(session, t_sec, cache=cache).call_args
    return call.args[1:], call.kwargs


def test_touching_clips_each_draw_in_their_own_look() -> None:
    small = text_clip(1.0, 3.0, "HHHH", font_size=20)
    big = text_clip(
        3.0, 5.0, "HHHH", font_size=60, placement=CardPlacement("top-left", 0.1, 0.1)
    )
    session = _session(text_layer(small, big))
    # One cache for the layer, as live, and none, as in a render.
    for cache in (CardPanelCaches(), None):
        first, second, again = (
            _panel_drawn(session, t, cache) for t in (2.0, 4.0, 2.5)
        )
        assert first == again != second
    with patch("cleave.viz.layer_stack.composite_card_with_alpha") as composite:
        _draw(session, 2.0)
        _draw(session, 4.0)
    drawn = [call.args[1] for call in composite.call_args_list]
    assert [cfg.body.font_size for cfg in drawn] == [20, 60]
    assert [cfg.placement for cfg in drawn] == [
        small.look.placement,
        big.look.placement,
    ]


def test_a_layer_that_is_off_or_out_of_mode_draws_nothing() -> None:
    session = _session(text_layer(ONE, enabled=False))
    with patch("cleave.viz.layer_stack.held_text_clip") as find:
        assert _drawn_text(session, 2.0) == []
        find.assert_not_called()
    session = _session(text_layer(ONE))
    session.settings.editor_mode = "preset_curation"
    assert _drawn_text(session, 2.0) == []


def test_layers_draw_from_the_bottom_of_the_list() -> None:
    front = text_layer(text_clip(0.0, 9.0, "front", "Name"))
    back = text_layer(text_clip(0.0, 9.0, "back"), layer_id="text_2")
    assert _drawn_text(_session(front, back), 4.0) == ["back", "front"]


def test_a_held_layer_shows_its_current_clip_at_rest() -> None:
    session = _session(text_layer(ONE, TWO), text_layer(TWO, layer_id="text_2"))
    assert _drawn_text(session, 0.0) == []
    assert _drawn_text(session, 0.0, held_layer="text_1") == ["one"]
    assert _drawn_text(session, 0.0, preview=True) == ["two two", "one"]
    session.text.selected_text_clip = ("text_1", TWO.start)
    held = _draw(session, 0.0, held_layer="text_1").call_args
    assert held.kwargs["alpha"] == 1.0
    assert _drawn_text(session, 0.0, held_layer="text_1") == ["two two"]
    # The render holds nothing, whatever the editor has selected.
    assert _drawn_text(session, 2.0) == ["one"]


def test_a_clip_shorter_than_its_animation_still_shows_in_full() -> None:
    short = text_clip(1.0, 1.2, "hey")
    session = _session(text_layer(short, duration=2.0))
    coming, middle, going = (
        _draw(session, t).call_args.kwargs["alpha"] for t in (1.05, 1.1, 1.15)
    )
    assert middle == pytest.approx(1.0)
    assert 0.0 < coming < 1.0
    assert going == pytest.approx(coming)


def test_a_clip_past_the_end_of_the_song_animates_out_with_it() -> None:
    session = _session(text_layer(text_clip(50.0, 90.0, "last")))
    before, late, last = (
        _draw(session, SONG - left).call_args.kwargs["alpha"]
        for left in (1.0, 0.25, 0.1)
    )
    assert before == 1.0 > late > last > 0.0


def test_a_small_preview_puts_the_text_where_the_render_does() -> None:
    session = _session(text_layer(ONE))
    x, y, width, height = _draw(session, 2.0).call_args.args[1:5]
    small = _draw(session, 2.0, content=(960, 540)).call_args.args[1:5]
    assert small == pytest.approx((x / 2, y / 2, width / 2, height / 2), abs=1)


def test_a_line_is_drawn_once_and_a_new_line_draws_again() -> None:
    session = _session(text_layer(ONE, TWO))
    cache = CardPanelCaches()
    with patch(
        "cleave.viz.layer_stack.build_card_layers", wraps=build_card_layers
    ) as build:
        for t_sec in (1.5, 2.0, 2.5):
            _draw(session, t_sec, cache=cache)
        assert build.call_count == 1
        for t_sec in (3.5, 4.0):
            _draw(session, t_sec, cache=cache)
        assert build.call_count == 2


def test_the_panel_is_one_block_of_text_high() -> None:
    cfg = text_clip_card_config(text_layer(ONE), ONE, SONG)
    layout = card_layout(cfg, 1920, 1080)
    assert layout.title is None
    assert layout.height == pytest.approx(layout.body.height + 2 * (10 + 2))
    layers = build_card_layers(cfg, 1920, 1080)
    assert layers.active_layer_names() == ("background", "body")


@pytest.mark.parametrize("wrap_width", [None, 0.3])
@pytest.mark.parametrize("body", ["", " \n"])
def test_a_clip_with_only_a_title_has_no_room_for_a_body(body: str, wrap_width) -> None:
    placement = CardPlacement(
        "bottom", 0.5, 0.9, wrap=wrap_width is not None, wrap_width=wrap_width
    )
    clip = text_clip(0.0, 1.0, body, "Name", placement=placement)
    cfg = text_clip_card_config(text_layer(clip), clip, SONG)
    layout = card_layout(cfg, 1920, 1080)
    assert layout.title is not None
    assert layout.height == pytest.approx(layout.title.height + 2 * (10 + 2))
    layers = build_card_layers(cfg, 1920, 1080)
    assert layers.active_layer_names() == ("background", "title_bar", "title")
    assert layers.panel_h == round(layout.height)
    # As much room above the title as below it.
    title = layers.title.rect
    assert abs(title.top - (layers.panel_h - title.bottom)) <= 1


@pytest.mark.parametrize("text", ["\u200b", "words\n\u200b", "", "\n"])
def test_a_line_with_nothing_to_see_still_draws(text: str) -> None:
    clip = text_clip(0.0, 1.0, text)
    cfg = text_clip_card_config(text_layer(clip), clip, SONG)
    assert build_card_layers(cfg, 1920, 1080).panel_h > 0


def _ink(surface: pygame.Surface, row_from: int, row_to: int) -> tuple[int, int]:
    """How much room is left and right of what is drawn between two rows."""
    band = surface.subsurface((0, row_from, surface.get_width(), row_to - row_from))
    box = band.get_bounding_rect()
    return box.left, band.get_width() - box.right


@pytest.mark.parametrize("wrap_width", [None, 0.6])
@pytest.mark.parametrize("align", ["left", "centre", "right"])
def test_lines_line_up_by_the_tracks_alignment(align: str, wrap_width) -> None:
    placement = CardPlacement(
        "bottom", 0.5, 0.9, wrap=wrap_width is not None, wrap_width=wrap_width
    )
    clip = text_clip(
        0.0, 1.0, "HHHHHHHHHHHH\nHH", align=align, placement=placement
    )
    cfg = text_clip_card_config(text_layer(clip), clip, SONG)
    # Only the words are left to measure.
    cfg = replace(cfg, background=replace(cfg.background, opacity=0.0))
    panel = build_card_layers(cfg, 1920, 1080).settled_panel
    half = panel.get_height() // 2
    long_left, long_right = _ink(panel, 0, half)
    short_left, short_right = _ink(panel, half, panel.get_height())
    if align == "left":
        assert short_left == long_left
        assert long_left <= long_right + 3
    elif align == "right":
        assert short_right == long_right
        assert long_right <= long_left + 3
    else:
        assert short_left == pytest.approx(short_right, abs=3)
        assert long_left == pytest.approx(long_right, abs=3)
    if wrap_width is not None and align != "centre":
        assert abs(long_left - long_right) > 100
