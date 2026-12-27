"""Moving, resizing, and snapping a placement box."""

from __future__ import annotations

import pytest

from cleave.placement import (
    FULL_FRAME,
    HANDLES,
    Handle,
    Placement,
    SnapLines,
    move_box,
    resize_box,
    snap_lines,
)

WIDE = 16 / 9
BOX = Placement(0.5, 0.5, 0.4, 0.2)


def _edges(box: Placement) -> tuple[float, float, float, float]:
    return (
        box.x - box.width / 2,
        box.y - box.height / 2,
        box.x + box.width / 2,
        box.y + box.height / 2,
    )


def _lines(*others: Placement, near: float = 0.02) -> SnapLines:
    return snap_lines(others, near, near)


def test_move_shifts_the_centre_and_keeps_it_on_the_frame() -> None:
    assert move_box(BOX, 0.1, -0.2).box == Placement(0.6, 0.3, 0.4, 0.2)
    assert move_box(BOX, 3.0, -3.0).box == Placement(1.0, 0.0, 0.4, 0.2)


@pytest.mark.parametrize("handle", HANDLES)
def test_every_handle_moves_its_own_edges_only(handle: Handle) -> None:
    dx, dy = handle.x * 0.1, handle.y * 0.05
    before = _edges(BOX)
    after = _edges(resize_box(BOX, handle, dx, dy, frame_aspect=WIDE).box)
    # These steps are in the box's own shape, so a corner lands on the pointer.
    moved = (
        dx if handle.x < 0 else 0.0,
        dy if handle.y < 0 else 0.0,
        dx if handle.x > 0 else 0.0,
        dy if handle.y > 0 else 0.0,
    )
    assert after == pytest.approx([b + m for b, m in zip(before, moved)], abs=2e-4)


@pytest.mark.parametrize("handle", [h for h in HANDLES if h.corner])
@pytest.mark.parametrize("delta", [(0.1, 0.0), (0.0, 0.1), (-0.1, 0.03), (2.0, 2.0), (-2.0, -2.0)])
def test_a_corner_keeps_the_shape_and_the_opposite_corner(
    handle: Handle, delta: tuple[float, float]
) -> None:
    after = resize_box(BOX, handle, *delta, frame_aspect=WIDE).box
    assert after.width / after.height == pytest.approx(2.0, rel=5e-3)
    assert after.x - handle.x * after.width / 2 == pytest.approx(
        BOX.x - handle.x * BOX.width / 2, abs=2e-4
    )
    assert after.y - handle.y * after.height / 2 == pytest.approx(
        BOX.y - handle.y * BOX.height / 2, abs=2e-4
    )


def test_resize_stops_at_the_size_limits() -> None:
    right = Handle(1, 0)
    assert resize_box(BOX, right, -9.0, 0.0, frame_aspect=WIDE).box.width == 0.05
    # The left edge is at 0.3, so the centre reaches the frame's edge at 1.4 wide.
    assert resize_box(BOX, right, 9.0, 0.0, frame_aspect=WIDE).box.width == 1.0


def test_resize_keeps_the_centre_on_the_frame() -> None:
    hanging = Placement(0.0, 0.5, 0.4, 0.4)
    # Its left edge is at -0.2: any narrower and the centre leaves the frame.
    assert resize_box(hanging, Handle(1, 0), -0.3, 0.0, frame_aspect=WIDE).box == hanging
    near_right = Placement(0.9, 0.5, 0.2, 0.2)
    grown = resize_box(near_right, Handle(1, 0), 0.9, 0.0, frame_aspect=WIDE).box
    assert grown.x == 1.0
    assert grown.width == pytest.approx(0.4)


def test_move_snaps_edges_to_the_frame_and_the_safe_margin() -> None:
    at_edge = move_box(BOX, -0.29, 0.0, _lines())
    assert at_edge.box.x == pytest.approx(0.2)
    assert at_edge.guide_xs == (0.0,)
    margin = move_box(BOX, 0.24, 0.0, _lines())
    assert margin.box.x == pytest.approx(0.75)
    assert margin.guide_xs == (0.95,)


def test_move_snaps_the_middle_to_the_centre_lines() -> None:
    off = Placement(0.3, 0.3, 0.3, 0.3)
    snapped = move_box(off, 0.19, 0.21, _lines())
    assert (snapped.box.x, snapped.box.y) == (0.5, 0.5)
    assert (snapped.guide_xs, snapped.guide_ys) == ((0.5,), (0.5,))


def test_move_snaps_to_the_edges_of_other_boxes() -> None:
    other = Placement(0.2, 0.2, 0.22, 0.22)  # Right edge at 0.31.
    snapped = move_box(Placement(0.7, 0.7, 0.2, 0.2), -0.28, 0.0, _lines(other))
    assert snapped.box.x == pytest.approx(0.41)
    assert snapped.guide_xs == pytest.approx((0.31,))


def test_without_lines_nothing_snaps_and_no_guide_shows() -> None:
    free = move_box(BOX, -0.29, 0.0)
    assert free.box.x == pytest.approx(0.21)
    assert (free.guide_xs, free.guide_ys) == ((), ())
    side = resize_box(BOX, Handle(1, 0), 0.24, 0.0, frame_aspect=WIDE)
    assert side.box.width == pytest.approx(0.64)
    assert side.guide_xs == ()


def test_a_side_snaps_its_own_edge() -> None:
    snapped = resize_box(BOX, Handle(1, 0), 0.24, 0.0, frame_aspect=WIDE, snap=_lines())
    assert _edges(snapped.box)[2] == pytest.approx(0.95, abs=2e-4)
    assert snapped.guide_xs == (0.95,)
    assert snapped.guide_ys == ()


def test_a_corner_snaps_and_still_keeps_the_shape() -> None:
    snapped = resize_box(
        BOX, Handle(1, 1), 0.24, 0.12, frame_aspect=WIDE, snap=_lines()
    )
    assert _edges(snapped.box)[2] == pytest.approx(0.95, abs=2e-4)
    assert snapped.box.width / snapped.box.height == pytest.approx(2.0, rel=5e-3)


def test_a_full_frame_box_can_be_made_smaller_from_any_corner() -> None:
    for handle in (h for h in HANDLES if h.corner):
        smaller = resize_box(
            FULL_FRAME, handle, -handle.x * 0.5, -handle.y * 0.5, frame_aspect=WIDE
        ).box
        assert (smaller.width, smaller.height) == (0.5, 0.5)
