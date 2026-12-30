"""Why a layer is or is not on screen: the line, the Mixer card, and the picture agree."""

from __future__ import annotations

from collections.abc import Callable
from types import SimpleNamespace

import pygame
import pytest

from cleave.timeline import empty_lane, whole_song_lane
from cleave.viz import shell_strip
from cleave.viz.frame_finish import _text_cards
from cleave.viz.inspector import build_inspector_rows
from cleave.viz.layer_visibility import build_timeline_view_state
from cleave.viz.navigator import layer_node_id, timeline_row_node_id
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_lanes import give_own_clips
from cleave.viz.row_spec import format_row_value
from cleave.viz.row_present_renderers import inspector_field_colors
from cleave.viz.session import TuningSession
from cleave.viz.shell_inspector_mixer import MixerCards
from cleave.viz.shell_strip import StripPointerRouter, strip_stem_clip_tooltip
from cleave.viz.theme import palette
from cleave.viz.timeline_overlay import TimelineOverlay
from cleave.viz.timeline_panel_cache import timeline_static_signature
from tests.support.following_strip import (
    DURATION,
    FIRST,
    LAST,
    MIDDLE,
    SLOT,
    SLOTS,
    FollowingStrip,
)
from tests.support.stem_signals import BAR_SEC, bar_signals
from tests.support.text_cards import lock_text
from tests.support.timeline_strip import A, LOW, TOP, ComposedStrip

GAP = 2 * BAR_SEC + 1.0
AFTER_LAST = DURATION - 0.5
OTHER = "layer_1"


def _strip(mode: str = "stack") -> FollowingStrip:
    strip = FollowingStrip(mode=mode)
    # Steps, so a gap starts where its clip ends.
    strip.session.timeline.hard_cut_fades.enabled = False
    return strip


def _line(strip: ComposedStrip, slot: str, t_sec: float) -> str:
    """The line, the same on the layer's page and on its row's page."""
    view = strip.controls.build_view_state(paused=True, position_sec=t_sec)
    found = set()
    for page, kind in (
        (layer_node_id(slot), RowKind.TRACK_ON_SCREEN),
        (timeline_row_node_id(slot), RowKind.TIMELINE_ROW_ON_SCREEN),
    ):
        line = RowDescriptor(kind, slot=slot)
        assert line in [row.descriptor for row in build_inspector_rows(view, page)]
        found.add(format_row_value(view, line))
    (text,) = found
    return text


def _cards(
    strip: FollowingStrip, t_sec: float, monkeypatch: pytest.MonkeyPatch
) -> dict[str, tuple[bool, str]]:
    """Each Mixer card as drawn: whether it is dimmed, and what its name says."""
    from cleave.viz.commands import command_context
    from cleave.viz.menu_bar import MenuBarState
    from cleave.viz.shell_host import draw_shell_frame
    from tests.cleave.viz.test_shell_mouse import _host

    controls = strip.controls
    controls.navigator.select("layout.mixer")
    drawn: dict[str, tuple[bool, str]] = {}
    names: list[str] = []
    real_mute = MixerCards._draw_mute

    def tooltip(_self, _left, _right, _y, text: str) -> bool:
        if text.startswith("Not on screen"):
            names.append(text)
        return False

    def mute(self, state, block, slot, *args) -> None:
        drawn[slot] = (bool(names), names.pop() if names else "")
        real_mute(self, state, block, slot, *args)

    monkeypatch.setattr(MixerCards, "_hover_tooltip", tooltip)
    monkeypatch.setattr(MixerCards, "_draw_mute", mute)
    build = controls.build_view_state
    monkeypatch.setattr(
        controls,
        "build_view_state",
        lambda **kwargs: build(**{**kwargs, "position_sec": t_sec}),
    )
    with _host() as host:
        host.context.controls = controls
        host.imgui.display_size = (1280, 720)
        draw_shell_frame(host, MenuBarState(), command_context(controls), 1 / 60)
        draw_shell_frame(host, MenuBarState(), command_context(controls), 1 / 60)
    assert set(drawn) == set(SLOTS)
    return drawn


def _off(session: TuningSession) -> None:
    session.layers[SLOT].enabled = False


def _solo(session: TuningSession) -> None:
    session.solo_slot = OTHER


def _solo_and_off(session: TuningSession) -> None:
    _solo(session)
    _off(session)


def _own_solo_while_off(session: TuningSession) -> None:
    session.solo_slot = SLOT
    _off(session)


def _cleared(session: TuningSession) -> None:
    give_own_clips(session, SLOT, empty_lane())


def _silent(session: TuningSession) -> None:
    session.silent_stems = frozenset({"vocals"})


def _quiet(session: TuningSession) -> None:
    on = [1.0] * 8
    session.signals = bar_signals({"drums": on, "bass": on, "vocals": [0.0] * 8})


def _nothing(_session: TuningSession) -> None:
    return


Change = Callable[[TuningSession], None]
_CASES = (
    (_nothing, MIDDLE + 0.5, "yes"),
    (_off, MIDDLE + 0.5, "no: layer is off"),
    (_solo, MIDDLE + 0.5, "no: VIZ 1: Drums is solo"),
    (_solo_and_off, MIDDLE + 0.5, "no: VIZ 1: Drums is solo"),
    (_own_solo_while_off, GAP, "yes"),
    (_nothing, GAP, "no: next clip at 0:06"),
    (_nothing, AFTER_LAST, "no: no more clips"),
    (_cleared, GAP, "no: row has no clips"),
    (_silent, GAP, "no: stem has no sound"),
    (_quiet, GAP, "no: row has no clips"),
)


@pytest.mark.parametrize("mode", ("stack", "split"))
@pytest.mark.parametrize(("change", "t_sec", "text"), _CASES)
def test_the_line_the_mixer_card_and_the_picture_agree(
    change: Change,
    t_sec: float,
    text: str,
    mode: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    strip = _strip(mode)
    change(strip.session)
    showing = text == "yes"
    assert _line(strip, SLOT, t_sec) == text
    assert strip.picture(t_sec)[SLOT][0] is showing
    reason = "" if showing else f"Not on screen: {text.removeprefix('no: ')}"
    assert _cards(strip, t_sec, monkeypatch)[SLOT] == (not showing, reason)


@pytest.mark.parametrize("mode", ("stack", "split"))
def test_the_line_agrees_with_the_picture_all_through_the_song(mode: str) -> None:
    # Fades on, so a layer is still on screen past the end of its clip.
    strip = FollowingStrip(mode=mode)
    give_own_clips(strip.session, OTHER, whole_song_lane())
    faded = 0
    for t_sec, picture in strip.pictures().items():
        view = strip.controls.build_view_state(paused=True, position_sec=t_sec)
        for slot in SLOTS:
            assert view.tracks[slot].on_screen.showing is picture[slot][0], (slot, t_sec)
        inside = any(start <= t_sec < end for start, end in strip.spans())
        faded += picture[SLOT][0] and not inside
    assert bool(faded) is (mode == "stack")


def test_a_take_that_hides_a_layer_is_the_reason() -> None:
    strip = _strip()
    timeline = strip.session.timeline
    timeline.armed_slots.add(SLOT)
    strip.seek(MIDDLE + 0.5)
    strip.key(pygame.K_r)
    assert _line(strip, SLOT, MIDDLE + 0.5) == "yes"
    strip.seek(MIDDLE + 1.0)
    strip.key(pygame.K_3)
    assert _line(strip, SLOT, MIDDLE + 1.1) == "no: hidden in this take"
    assert strip.picture(MIDDLE + 1.1)[SLOT][0] is False


def test_the_line_stays_readable_on_a_layer_that_is_off_or_locked() -> None:
    strip = _strip()
    strip.layer.enabled = False
    strip.layer.locked = True
    strip.session.timeline.locked = True
    view = strip.controls.build_view_state(paused=True, position_sec=GAP)
    for page, kind in (
        (layer_node_id(SLOT), RowKind.TRACK_ON_SCREEN),
        (timeline_row_node_id(SLOT), RowKind.TIMELINE_ROW_ON_SCREEN),
    ):
        row = next(
            row
            for row in build_inspector_rows(view, page)
            if row.descriptor is not None and row.descriptor.kind is kind
        )
        assert inspector_field_colors(view, row.descriptor)[1] == palette().value


# --- text layers


def test_a_text_layers_line_agrees_with_its_card() -> None:
    strip = ComposedStrip()
    session = strip.session
    # Solo leaves text alone.
    session.solo_slot = OTHER
    layer = session.text.text_layers[0]
    line = RowDescriptor(RowKind.TEXT_LAYER_ON_SCREEN, text_layer=TOP)

    def check(t_sec: float, text: str) -> None:
        view = strip.controls.build_view_state(paused=True, position_sec=t_sec)
        rows = build_inspector_rows(view, f"layers.{TOP}")
        assert line in [row.descriptor for row in rows]
        assert format_row_value(view, line) == text
        cards = _text_cards(
            SimpleNamespace(
                text=SimpleNamespace(text_layers=[session.text.text_layers[0]])
            ),
            t_sec,
            hold_text=False,
            held_layer=None,
            panel_cache=None,
            song_duration=strip.duration,
        )
        assert bool(cards) is (text == "yes")

    check(5.0, "no: next clip at 0:10")
    check(15.0, "yes")
    check(20.0, "yes")
    check(30.0, "no: next clip at 1:00")
    check(75.0, "no: no more clips")
    session.text.text_layers[0] = _with(layer, enabled=False)
    check(15.0, "no: layer is off")
    session.text.text_layers[0] = _with(layer, clips=())
    check(15.0, "no: row has no clips")


def _with(layer, **changes):
    from dataclasses import replace

    return replace(layer, **changes)


# --- the strip


def _state(strip: ComposedStrip):
    return build_timeline_view_state(strip.session, 0.0, strip.duration)


def test_an_empty_row_says_why() -> None:
    strip = _strip()
    session = strip.session
    assert _state(strip).empty_rows == {}
    _silent(session)
    assert _state(strip).empty_rows == {
        SLOT: "The vocals stem has no sound in this song"
    }
    session.silent_stems = frozenset()
    _quiet(session)
    assert _state(strip).empty_rows == {
        SLOT: "No clips. The vocals stem is too quiet for the stem settings on the Timeline page"
    }
    _cleared(session)
    assert _state(strip).empty_rows == {
        SLOT: "No clips. Double-click to add one, or arm the row and record with R"
    }
    strip.layer.locked = True
    assert _state(strip).empty_rows == {SLOT: "No clips"}


def test_an_empty_row_says_nothing_while_a_take_records_over_it() -> None:
    strip = _strip()
    _cleared(strip.session)
    strip.session.timeline.armed_slots.add(SLOT)
    strip.key(pygame.K_r)
    assert strip.session.timeline.recording
    assert _state(strip).empty_rows == {}


def test_an_empty_text_row_says_how_to_add_a_clip() -> None:
    strip = ComposedStrip()
    layers = strip.session.text.text_layers
    layers[1] = _with(layers[1], clips=())
    assert _state(strip).empty_rows[LOW] == "No clips. Double-click to add one"
    assert TOP not in _state(strip).empty_rows
    lock_text(strip.session)
    assert _state(strip).empty_rows[LOW] == "No clips"


def test_the_empty_rows_words_are_drawn_and_redraw_the_strip() -> None:
    strip = _strip()
    _cleared(strip.session)
    said = _state(strip)
    blank = _state(strip)
    blank.empty_rows = {}

    def sign(state):
        return timeline_static_signature(state, panel_w=900, panel_h=200, visibility=1.0)

    assert sign(said) != sign(blank)

    def pixels(state) -> bytes:
        surface = pygame.Surface((1300, 300), pygame.SRCALPHA)
        TimelineOverlay().draw(surface, state)
        return pygame.image.tobytes(surface, "RGBA")

    assert pixels(said) != pixels(blank)


def _hover(strip: ComposedStrip, key: str, t_sec: float, monkeypatch) -> list[str]:
    shown: list[str] = []
    monkeypatch.setattr(shell_strip, "show_tooltip", shown.append)
    monkeypatch.setattr(shell_strip.imgui, "is_any_mouse_down", lambda: False)
    strip.pointer.motion(*strip.at(key, t_sec))
    router = StripPointerRouter(SimpleNamespace(controls=strip.controls), strip.pointer)
    router.show_button_tooltip()
    return shown


def test_hovering_a_stems_clip_names_the_stem(monkeypatch: pytest.MonkeyPatch) -> None:
    strip = _strip()
    assert _hover(strip, SLOT, FIRST + 1.0, monkeypatch) == ["Placed by the vocals stem"]
    assert _hover(strip, SLOT, GAP, monkeypatch) == []
    strip.strip.toggle_row_follow(SLOTS.index(SLOT))
    strip.compose()
    assert _hover(strip, SLOT, LAST + 1.0, monkeypatch) == []


def test_hovering_a_text_clip_still_gives_its_words(monkeypatch: pytest.MonkeyPatch) -> None:
    strip = ComposedStrip()
    assert _hover(strip, TOP, 15.0, monkeypatch) == [A.body]


def test_a_whole_song_clip_says_why_it_was_placed() -> None:
    assert strip_stem_clip_tooltip(stem="full_mix", analysed=True) == (
        "Placed by the full mix"
    )
    assert strip_stem_clip_tooltip(stem="vocals", analysed=False) == (
        "Placed for the whole song, as the song has no analysis"
    )
