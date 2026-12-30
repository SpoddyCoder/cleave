"""Dragging, nudging, and setting where a card sits."""

from __future__ import annotations

from dataclasses import replace

import pytest

from cleave.placement import CardPlacement, Handle, Placement
from cleave.viz.controls import TuningControls
from cleave.viz.navigator import layer_node_id
from cleave.viz.timeline_clip_edits import select_clip
from tests.support.text_cards import (
    CARD_1,
    CARD_2,
    add_cards,
    card,
    card_layer,
    lock_text,
    text_clip,
    text_layer,
)
from tests.support.viz import make_controls

START = CardPlacement("bottom-left", 0.3, 0.7)
WIDE = 16 / 9


@pytest.fixture
def controls() -> TuningControls:
    made = make_controls(("layer_1",))
    add_cards(made.session)
    for each in (card(made.session), card(made.session, "card_2")):
        each.placement = START
    card(made.session, "card_2").enabled = False
    card(made.session).body = "Place anything you like here\nLike musician names"
    made.shell_focus.selected_id = f"layers.{CARD_1}"
    return made


def _card(controls: TuningControls) -> CardPlacement:
    return card(controls.session).placement


def _box(controls: TuningControls) -> Placement:
    return controls.text_layers.layer("card_1").box()


def _drag(controls: TuningControls, handle, dx: float, dy: float, near=None) -> None:
    assert controls.placement.begin_drag(handle)
    controls.placement.drag_by(dx, dy, frame_aspect=WIDE, near=near)


def _edges(box: Placement) -> tuple[float, float, float, float]:
    return (
        box.x - box.width / 2,
        box.y - box.height / 2,
        box.x + box.width / 2,
        box.y + box.height / 2,
    )


def test_the_open_card_has_a_box_while_it_is_on(controls: TuningControls) -> None:
    target = controls.placement.target()
    assert target is not None and target.noun == "text"
    assert Handle(0, 1) not in target.handles
    controls.shell_focus.selected_id = "layers"
    assert controls.placement.target() is None
    controls.shell_focus.selected_id = f"layers.{CARD_2}"
    assert controls.placement.target() is None
    controls.session.settings.editor_mode = "preset_curation"
    controls.shell_focus.selected_id = f"layers.{CARD_1}"
    assert controls.placement.target() is None


def test_moving_a_card_keeps_its_size(controls: TuningControls) -> None:
    before = _box(controls)
    _drag(controls, None, 0.1, -0.2)
    controls.placement.end_drag()
    assert _box(controls).x == pytest.approx(before.x + 0.1, abs=2e-4)
    assert _box(controls).y == pytest.approx(before.y - 0.2, abs=2e-4)
    # A small card keeps its size, though a layer's box could not be this short.
    assert _box(controls).height == pytest.approx(before.height)
    assert controls.edit_history.undo_label == "Move text"
    controls.edit_history.undo()
    assert _card(controls) == START


@pytest.mark.parametrize("wrap_width", [None, 0.25])
@pytest.mark.parametrize("handle", [Handle(1, 1), Handle(-1, 1), Handle(1, -1), Handle(-1, -1)])
def test_a_corner_scales_the_card_and_holds_the_opposite_one(
    controls: TuningControls, handle: Handle, wrap_width: float | None
) -> None:
    card(controls.session).placement = replace(
        START, wrap=wrap_width is not None, wrap_width=wrap_width
    )
    before = _box(controls)
    grow = 0.5
    _drag(
        controls, handle, handle.x * before.width * grow, handle.y * before.height * grow
    )
    after = _box(controls)
    assert _card(controls).scale == pytest.approx(1.5, abs=0.01)
    assert after.width / before.width == pytest.approx(1.5, abs=0.02)
    assert after.height / before.height == pytest.approx(1.5, abs=0.02)
    held = [0 if handle.x > 0 else 2, 1 if handle.y > 0 else 3]
    for edge in held:
        assert _edges(after)[edge] == pytest.approx(_edges(before)[edge], abs=2e-4)


def test_scale_stops_at_its_limits(controls: TuningControls) -> None:
    _drag(controls, Handle(1, 1), 9.0, 9.0)
    assert _card(controls).scale <= 4.0
    controls.placement.drag_by(-9.0, -9.0, frame_aspect=WIDE, near=None)
    assert _card(controls).scale == pytest.approx(0.25, abs=0.01)


@pytest.mark.parametrize("side", [-1, 1])
def test_a_side_sets_the_wrap_width(controls: TuningControls, side: int) -> None:
    before = _box(controls)
    _drag(controls, Handle(side, 0), -side * before.width / 2, 0.0)
    after = _box(controls)
    assert _card(controls).scale == 1.0
    assert _card(controls).wrap
    assert _card(controls).wrap_width == pytest.approx(before.width / 2, abs=2e-4)
    assert after.width == pytest.approx(before.width / 2, abs=2e-4)
    opposite = 0 if side > 0 else 2
    assert _edges(after)[opposite] == pytest.approx(_edges(before)[opposite], abs=2e-4)
    # More lines, growing up from the bottom anchor.
    assert after.height > before.height
    assert _edges(after)[3] == pytest.approx(0.7, abs=2e-4)


def test_cancel_puts_every_field_back(controls: TuningControls) -> None:
    for handle in (Handle(1, 0), Handle(1, 1), None):
        _drag(controls, handle, -0.05, -0.05)
        assert _card(controls) != START
        controls.placement.cancel_drag()
        assert _card(controls) == START
        assert not controls.edit_history.can_undo


def test_a_cards_lock_refuses_drags_and_undo(controls: TuningControls) -> None:
    assert controls.placement.nudge(0.1, 0.0)
    lock_text(controls.session)
    moved = _card(controls)
    assert moved != START
    assert not controls.placement.begin_drag(None)
    assert controls.placement.nudge(0.1, 0.0)
    controls.undo()
    assert _card(controls) == moved
    lock_text(controls.session, False)
    controls.undo()
    assert _card(controls) == START


def test_cards_and_layers_line_up_with_each_other(controls: TuningControls) -> None:
    layer = controls.session.layers["layer_1"]
    layer.placed, layer.placement = True, Placement(0.8, 0.8, 0.14, 0.14)
    right = _edges(_box(controls))[2]
    _drag(controls, None, 0.73 - right + 0.01, 0.0, near=(0.02, 0.02))
    controls.placement.end_drag()
    assert _edges(_box(controls))[2] == pytest.approx(0.73, abs=2e-4)

    left = _edges(_box(controls))[0]
    controls.shell_focus.selected_id = layer_node_id("layer_1")
    _drag(controls, None, left - 0.73 + 0.01, 0.0, near=(0.02, 0.02))
    assert _edges(layer.placement)[0] == pytest.approx(left, abs=2e-4)


def test_the_open_card_is_held_but_animates_in_its_own_time(
    controls: TuningControls, monkeypatch: pytest.MonkeyPatch
) -> None:
    placement = controls.placement
    controls.session.text.text_layers[0] = card_layer(
        "card_1", text_clip(10.0, 15.0, "Words", "Title")
    )
    for now, held in ((0.0, "card_1"), (12.0, None), (16.0, "card_1")):
        monkeypatch.setattr(placement, "_now", lambda now=now: now)
        monkeypatch.setattr(placement, "_paused", lambda: False)
        assert placement.held_text_layer() == held
        monkeypatch.setattr(placement, "_paused", lambda: True)
        assert placement.held_text_layer() == "card_1"
    monkeypatch.setattr(placement, "_now", lambda: 12.0)
    monkeypatch.setattr(placement, "_paused", lambda: False)
    placement.begin_drag(None)
    assert placement.held_text_layer() == "card_1"
    placement.end_drag()
    monkeypatch.setattr(placement, "_paused", lambda: True)
    controls.shell_focus.selected_id = "layers"
    assert placement.held_text_layer() is None
    controls.shell_focus.selected_id = f"layers.{CARD_2}"
    assert placement.held_text_layer() is None


def _two_clips(controls: TuningControls) -> None:
    """Two clips on card_1, in different places."""
    first = text_clip(10.0, 15.0, "Words", placement=START)
    second = text_clip(
        20.0, 25.0, "Words", placement=CardPlacement("top-left", 0.55, 0.3)
    )
    controls.session.text.text_layers[0] = text_layer(first, second, layer_id="card_1")


def _places(controls: TuningControls) -> list[CardPlacement]:
    layer = controls.session.text.text_layers[0]
    return [clip.look.placement for clip in layer.clips]


def test_a_drag_moves_and_selects_one_clip(
    controls: TuningControls, monkeypatch: pytest.MonkeyPatch
) -> None:
    _two_clips(controls)
    before = _places(controls)
    placement = controls.placement
    monkeypatch.setattr(placement, "_now", lambda: 12.0)
    assert placement.begin_drag(None)
    # The song plays on into the next clip while it is held.
    monkeypatch.setattr(placement, "_now", lambda: 22.0)
    placement.drag_by(0.1, 0.0, frame_aspect=WIDE, near=None)
    placement.end_drag()
    after = _places(controls)
    assert after[0] != before[0] and after[1] == before[1]
    assert controls.session.timeline.clip_selection.sole_start(CARD_1) == 10.0
    controls.edit_history.undo()
    assert _places(controls) == before


def test_the_box_goes_while_the_song_plays_another_clip(
    controls: TuningControls, monkeypatch: pytest.MonkeyPatch
) -> None:
    _two_clips(controls)
    placement = controls.placement
    select_clip(controls.session, CARD_1, 10.0)

    def shown(now: float, *, paused: bool) -> bool:
        monkeypatch.setattr(placement, "_now", lambda: now)
        monkeypatch.setattr(placement, "_paused", lambda: paused)
        return placement.shown_target() is not None

    assert shown(12.0, paused=False) and shown(17.0, paused=False)
    assert not shown(22.0, paused=False)
    before = _places(controls)
    assert not placement.begin_drag(None) and not placement.nudge(0.1, 0.0)
    assert _places(controls) == before
    # At rest, or held on screen, the selected clip is the one drawn.
    assert shown(22.0, paused=True)
    controls.session.hold_text = True
    assert shown(22.0, paused=False)


def test_a_clip_lines_up_with_its_neighbours(controls: TuningControls) -> None:
    _two_clips(controls)
    select_clip(controls.session, CARD_1, 20.0)
    box = controls.placement.target().box()
    left = START.x - _edges(box)[0]
    _drag(controls, None, left + 0.01, 0.0, near=(0.02, 0.02))
    controls.placement.end_drag()
    moved = controls.placement.target().box()
    assert _edges(moved)[0] == pytest.approx(START.x, abs=2e-4)


def test_the_timelines_lock_holds_where_a_clip_sits(controls: TuningControls) -> None:
    controls.session.timeline.locked = True
    target = controls.placement.target()
    assert target is not None and target.locked
    assert target.lock_reason == "Unlock the timeline to change clips"
    assert not controls.placement.begin_drag(None)
    controls.text_layers.layer("card_1").set_number("scale", 2.0)
    assert _card(controls) == START


@pytest.mark.parametrize(
    ("x", "y", "anchor", "held"),
    [
        (0.15, 0.1, "top-left", (0, 1)),
        (0.85, 0.9, "bottom-right", (2, 3)),
        (0.85, 0.5, "right", (2,)),
    ],
)
def test_a_card_grows_away_from_the_edges_it_was_moved_near(
    controls: TuningControls, x: float, y: float, anchor: str, held: tuple[int, ...]
) -> None:
    layer = controls.text_layers.layer("card_1")
    layer.set_number("x", x)
    layer.set_number("y", y)
    before = _box(controls)
    assert (before.x, before.y) == pytest.approx((x, y), abs=2e-4)
    assert _card(controls).anchor == anchor
    card(controls.session).body += "\n" + "longer " * 12
    after = _box(controls)
    assert after.height > before.height and after.width > before.width
    for edge in held:
        assert _edges(after)[edge] == pytest.approx(_edges(before)[edge], abs=2e-4)


def test_a_drag_and_a_nudge_change_the_anchor_too(controls: TuningControls) -> None:
    _drag(controls, None, 0.5, -0.6)
    controls.placement.end_drag()
    assert _card(controls).anchor == "top-right"
    controls.placement.nudge(-0.4, 0.0)
    assert _card(controls).anchor == "top"


def test_x_stops_with_the_middle_of_the_card_on_the_frame(
    controls: TuningControls,
) -> None:
    layer = controls.text_layers.layer("card_1")
    layer.set_number("x", 5.0)
    assert _box(controls).x == pytest.approx(1.0, abs=1e-4)
    layer.set_number("x", -5.0)
    assert _box(controls).x == pytest.approx(0.0, abs=1e-4)
    assert _edges(_box(controls))[0] < 0.0


LONG_LINE = "a long line of credits " * 5


def test_wrap_starts_narrow_enough_to_see(controls: TuningControls) -> None:
    card(controls.session).body = LONG_LINE
    before = _box(controls)
    assert before.width > 0.4
    controls.text_layers.layer("card_1").set_wrap(True)
    assert _card(controls).wrap_width == 0.4
    assert _box(controls).width == pytest.approx(0.4, abs=1e-3)
    assert _box(controls).height > before.height


def test_wrap_leaves_the_lines_of_a_narrow_card_whole(controls: TuningControls) -> None:
    overlay = card(controls.session)
    overlay.title, overlay.body = "Artist", "Title"
    before = _box(controls)
    assert before.width < 0.4
    controls.text_layers.layer("card_1").set_wrap(True)
    assert _card(controls).wrap_width == pytest.approx(before.width, abs=1e-4)
    assert _box(controls).height == pytest.approx(before.height)


def test_wrap_comes_back_at_the_width_it_had(controls: TuningControls) -> None:
    layer, before = controls.text_layers.layer("card_1"), _box(controls)
    layer.set_wrap(True)
    layer.set_number("wrap_width", 0.12)
    wrapped = _box(controls)
    assert wrapped.height > before.height
    layer.set_wrap(False)
    assert _box(controls).width == pytest.approx(before.width)
    layer.set_number("wrap_width", 0.3)
    assert _card(controls).wrap_width == 0.12
    layer.set_wrap(True)
    assert _box(controls).width == pytest.approx(wrapped.width)
    assert _box(controls).height == pytest.approx(wrapped.height)


def test_a_corner_scales_the_width_kept_while_wrap_is_off(
    controls: TuningControls,
) -> None:
    card(controls.session).placement = replace(START, wrap_width=0.2)
    before = _box(controls)
    _drag(controls, Handle(1, -1), before.width / 2, -before.height / 2)
    placed = _card(controls)
    assert not placed.wrap
    assert placed.wrap_width == pytest.approx(0.2 * placed.scale, abs=2e-3)


def test_steps_on_the_page_fold_into_one_undo(controls: TuningControls) -> None:
    for step in range(1, 5):
        controls.text_layers.layer("card_1").set_number("x", 0.3 + step / 100)
    controls.edit_history.undo()
    assert _card(controls) == START
