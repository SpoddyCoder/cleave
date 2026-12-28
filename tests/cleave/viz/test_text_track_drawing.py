"""Text tracks on the frame: which clip, when, where, and behind what."""

from __future__ import annotations

from dataclasses import replace
from unittest.mock import MagicMock, patch

import pygame
import pytest

from cleave.placement import CardPlacement
from cleave.text_tracks import TextClip
from cleave.viz.frame_finish import OverlaysPanelCache, _composite_overlay
from cleave.viz.overlay_card_layout import card_layout
from cleave.viz.overlay_cards import build_overlay_layers, text_clip_card_config
from cleave.viz.session import TuningSession
from tests.support.compositor_mock import recording_compositor
from tests.support.overlay_cards import text_track

SONG = 60.0
ONE = TextClip(1.0, 3.0, "one")
TWO = TextClip(3.0, 5.0, "two two")


def _session(*tracks, cards: bool = False) -> TuningSession:
    session = TuningSession(layer_z_order=[])
    session.overlays.opening_card.enabled = cards
    session.overlays.closing_card.enabled = cards
    session.overlays.text_tracks = list(tracks)
    return session


def _draw(
    session: TuningSession,
    t_sec: float,
    *,
    cache: OverlaysPanelCache | None = None,
    preview: bool = False,
    held_item: str | None = None,
    content: tuple[int, int] = (1920, 1080),
) -> MagicMock:
    core = MagicMock()
    core.compositor = recording_compositor()
    core.compositor.content_width, core.compositor.content_height = content
    _composite_overlay(
        core,
        t_sec,
        session,
        overlay_preview=preview,
        held_item=held_item,
        panel_cache=cache,
        song_duration=SONG,
    )
    return core.compositor.draw_content_overlay


def _drawn_text(session: TuningSession, t_sec: float, **kwargs) -> list[str]:
    with patch("cleave.viz.frame_finish.composite_overlay_with_alpha") as composite:
        _draw(session, t_sec, **kwargs)
    return [call.args[1].body.content for call in composite.call_args_list]


def test_each_track_draws_the_clip_at_the_time() -> None:
    session = _session(text_track(ONE, TWO))
    shown = {t: _drawn_text(session, t) for t in (0.5, 2.0, 4.0, 5.5)}
    assert shown == {0.5: [], 2.0: ["one"], 4.0: ["two two"], 5.5: []}


def test_touching_clips_hand_over_without_both_on_screen() -> None:
    session = _session(text_track(ONE, TWO, animation_type="wipe"))
    assert _drawn_text(session, 2.999) == ["one"]
    assert _drawn_text(session, 3.0) == ["two two"]


def test_a_track_that_is_off_or_out_of_mode_draws_nothing() -> None:
    session = _session(text_track(ONE, enabled=False))
    with patch("cleave.viz.frame_finish.held_text_clip") as find:
        assert _drawn_text(session, 2.0) == []
        find.assert_not_called()
    session = _session(text_track(ONE))
    session.settings.editor_mode = "preset_curation"
    assert _drawn_text(session, 2.0) == []


def test_tracks_draw_from_the_bottom_of_the_list_with_the_cards_in_front() -> None:
    front = text_track(TextClip(0.0, 9.0, "front"))
    back = text_track(TextClip(0.0, 9.0, "back"), track_id="text_2")
    session = _session(front, back, cards=True)
    session.overlays.opening_card.body_content = "opening"
    session.overlays.closing_card.body_content = "closing"
    assert _drawn_text(session, 4.0, preview=True) == [
        "back",
        "front",
        "opening",
        "closing",
    ]


def test_a_held_track_shows_its_current_clip_at_rest() -> None:
    session = _session(text_track(ONE, TWO), text_track(TWO, track_id="text_2"))
    assert _drawn_text(session, 0.0) == []
    assert _drawn_text(session, 0.0, held_item="text_track:text_1") == ["one"]
    assert _drawn_text(session, 0.0, preview=True) == ["two two", "one"]
    session.overlays.selected_text_clip = ("text_1", TWO.start)
    held = _draw(session, 0.0, held_item="text_track:text_1").call_args
    assert held.kwargs["alpha"] == 1.0
    assert _drawn_text(session, 0.0, held_item="text_track:text_1") == ["two two"]
    # The render holds nothing, whatever the editor has selected.
    assert _drawn_text(session, 2.0) == ["one"]


def test_a_clip_shorter_than_its_animation_still_shows_in_full() -> None:
    short = TextClip(1.0, 1.2, "hey")
    session = _session(text_track(short, duration=2.0))
    coming, middle, going = (
        _draw(session, t).call_args.kwargs["alpha"] for t in (1.05, 1.1, 1.15)
    )
    assert middle == pytest.approx(1.0)
    assert 0.0 < coming < 1.0
    assert going == pytest.approx(coming)


def test_a_clip_past_the_end_of_the_song_animates_out_with_it() -> None:
    session = _session(text_track(TextClip(50.0, 90.0, "last")))
    before, late, last = (
        _draw(session, SONG - left).call_args.kwargs["alpha"]
        for left in (1.0, 0.25, 0.1)
    )
    assert before == 1.0 > late > last > 0.0


def test_a_small_preview_puts_the_text_where_the_render_does() -> None:
    session = _session(text_track(ONE))
    x, y, width, height = _draw(session, 2.0).call_args.args[1:5]
    small = _draw(session, 2.0, content=(960, 540)).call_args.args[1:5]
    assert small == pytest.approx((x / 2, y / 2, width / 2, height / 2), abs=1)


def test_a_line_is_drawn_once_and_a_new_line_draws_again() -> None:
    session = _session(text_track(ONE, TWO))
    cache = OverlaysPanelCache()
    with patch(
        "cleave.viz.frame_finish.build_overlay_layers", wraps=build_overlay_layers
    ) as build:
        for t_sec in (1.5, 2.0, 2.5):
            _draw(session, t_sec, cache=cache)
        assert build.call_count == 1
        for t_sec in (3.5, 4.0):
            _draw(session, t_sec, cache=cache)
        assert build.call_count == 2


def test_the_panel_is_one_block_of_text_high() -> None:
    cfg = text_clip_card_config(text_track(ONE), ONE, SONG)
    layout = card_layout(cfg, 1920, 1080)
    assert layout.title is None
    assert layout.height == pytest.approx(layout.body.height + 2 * (10 + 2))
    layers = build_overlay_layers(cfg, 1920, 1080)
    assert layers.active_layer_names() == ("background", "body")


@pytest.mark.parametrize("text", ["\u200b", "words\n\u200b", "", "\n"])
def test_a_line_with_nothing_to_see_still_draws(text: str) -> None:
    clip = TextClip(0.0, 1.0, text)
    cfg = text_clip_card_config(text_track(clip), clip, SONG)
    assert build_overlay_layers(cfg, 1920, 1080).panel_h > 0


def _ink(surface: pygame.Surface, row_from: int, row_to: int) -> tuple[int, int]:
    """How much room is left and right of what is drawn between two rows."""
    band = surface.subsurface((0, row_from, surface.get_width(), row_to - row_from))
    box = band.get_bounding_rect()
    return box.left, band.get_width() - box.right


@pytest.mark.parametrize("wrap_width", [None, 0.6])
@pytest.mark.parametrize("align", ["left", "centre", "right"])
def test_lines_line_up_by_the_tracks_alignment(align: str, wrap_width) -> None:
    clip = TextClip(0.0, 1.0, "HHHHHHHHHHHH\nHH")
    placement = CardPlacement(
        "bottom", 0.5, 0.9, wrap=wrap_width is not None, wrap_width=wrap_width
    )
    cfg = text_clip_card_config(
        text_track(clip, align=align, placement=placement), clip, SONG
    )
    # Only the words are left to measure.
    cfg = replace(cfg, background=replace(cfg.background, opacity=0.0))
    panel = build_overlay_layers(cfg, 1920, 1080).settled_panel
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
