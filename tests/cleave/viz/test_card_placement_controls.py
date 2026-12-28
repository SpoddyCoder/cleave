"""Dragging, nudging, and setting where an overlay card sits."""

from __future__ import annotations

from dataclasses import replace

import pytest

from cleave.placement import CardPlacement, Handle, Placement
from cleave.viz.controls import TuningControls
from cleave.viz.navigator import layer_node_id
from cleave.text_layers import TextClip
from tests.support.overlay_cards import (
    CLOSING,
    OPENING,
    add_cards,
    card,
    card_layer,
)
from tests.support.viz import make_controls

START = CardPlacement("bottom-left", 0.3, 0.7)
WIDE = 16 / 9


@pytest.fixture
def controls() -> TuningControls:
    made = make_controls(("layer_1",))
    add_cards(made.session)
    for each in (card(made.session), card(made.session, "closing_card")):
        each.placement = START
    card(made.session, "closing_card").enabled = False
    card(made.session).text = "Place anything you like here\nLike musician names"
    made.shell_focus.selected_id = f"overlay.{OPENING}"
    return made


def _card(controls: TuningControls) -> CardPlacement:
    return card(controls.session).placement


def _box(controls: TuningControls) -> Placement:
    return controls.overlays.text_layers.layer("opening_card").box()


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
    assert target is not None and target.noun == "text layer"
    assert Handle(0, 1) not in target.handles
    controls.shell_focus.selected_id = "overlay"
    assert controls.placement.target() is None
    controls.shell_focus.selected_id = f"overlay.{CLOSING}"
    assert controls.placement.target() is None
    controls.session.settings.editor_mode = "preset_curation"
    controls.shell_focus.selected_id = f"overlay.{OPENING}"
    assert controls.placement.target() is None


def test_moving_a_card_keeps_its_size(controls: TuningControls) -> None:
    before = _box(controls)
    _drag(controls, None, 0.1, -0.2)
    controls.placement.end_drag()
    assert _box(controls).x == pytest.approx(before.x + 0.1, abs=2e-4)
    assert _box(controls).y == pytest.approx(before.y - 0.2, abs=2e-4)
    # A small card keeps its size, though a layer's box could not be this short.
    assert _box(controls).height == pytest.approx(before.height)
    assert controls.edit_history.undo_label == "Move text layer"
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


def test_the_overlay_lock_refuses_drags_and_undo(controls: TuningControls) -> None:
    assert controls.placement.nudge(0.1, 0.0)
    controls.session.overlays.locked = True
    moved = _card(controls)
    assert moved != START
    assert not controls.placement.begin_drag(None)
    assert controls.placement.nudge(0.1, 0.0)
    controls.undo()
    assert _card(controls) == moved
    controls.session.overlays.locked = False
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
    controls.session.overlays.text_layers[0] = card_layer(
        "opening_card", TextClip(10.0, 15.0, "Words", "Title")
    )
    for now, held in ((0.0, "opening_card"), (12.0, None), (16.0, "opening_card")):
        monkeypatch.setattr(placement, "_now", lambda now=now: now)
        assert placement.held_text_layer(paused=False) == held
        assert placement.held_text_layer(paused=True) == "opening_card"
    monkeypatch.setattr(placement, "_now", lambda: 12.0)
    placement.begin_drag(None)
    assert placement.held_text_layer(paused=False) == "opening_card"
    placement.end_drag()
    controls.shell_focus.selected_id = "overlay"
    assert placement.held_text_layer(paused=True) is None
    controls.shell_focus.selected_id = f"overlay.{CLOSING}"
    assert placement.held_text_layer(paused=True) is None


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
    layer = controls.overlays.text_layers.layer("opening_card")
    layer.set_x(x)
    layer.set_y(y)
    before = _box(controls)
    assert (before.x, before.y) == pytest.approx((x, y), abs=2e-4)
    assert _card(controls).anchor == anchor
    card(controls.session).text += "\n" + "longer " * 12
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
    layer = controls.overlays.text_layers.layer("opening_card")
    layer.set_x(5.0)
    assert _box(controls).x == pytest.approx(1.0, abs=1e-4)
    layer.set_x(-5.0)
    assert _box(controls).x == pytest.approx(0.0, abs=1e-4)
    assert _edges(_box(controls))[0] < 0.0


LONG_LINE = "a long line of credits " * 5


def test_wrap_starts_narrow_enough_to_see(controls: TuningControls) -> None:
    card(controls.session).text = LONG_LINE
    before = _box(controls)
    assert before.width > 0.4
    controls.overlays.text_layers.layer("opening_card").set_wrap(True)
    assert _card(controls).wrap_width == 0.4
    assert _box(controls).width == pytest.approx(0.4, abs=1e-3)
    assert _box(controls).height > before.height


def test_wrap_leaves_the_lines_of_a_narrow_card_whole(controls: TuningControls) -> None:
    overlay = card(controls.session)
    overlay.title, overlay.text = "Artist", "Title"
    before = _box(controls)
    assert before.width < 0.4
    controls.overlays.text_layers.layer("opening_card").set_wrap(True)
    assert _card(controls).wrap_width == pytest.approx(before.width, abs=1e-4)
    assert _box(controls).height == pytest.approx(before.height)


def test_wrap_comes_back_at_the_width_it_had(controls: TuningControls) -> None:
    layer, before = controls.overlays.text_layers.layer("opening_card"), _box(controls)
    layer.set_wrap(True)
    layer.set_wrap_width(0.12)
    wrapped = _box(controls)
    assert wrapped.height > before.height
    layer.set_wrap(False)
    assert _box(controls).width == pytest.approx(before.width)
    layer.set_wrap_width(0.3)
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
        controls.overlays.text_layers.layer("opening_card").set_x(0.3 + step / 100)
    controls.edit_history.undo()
    assert _card(controls) == START
