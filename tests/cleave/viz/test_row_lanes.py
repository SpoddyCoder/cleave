"""Which clips a row has is one per-layer setting, read through one function."""

from __future__ import annotations

import re
from pathlib import Path

import pygame
import pytest

import cleave
from cleave.config_schema.timeline import STEM_HOLD_SEC_CHOICES
from cleave.stem_presence import STEM_SNAPS
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_lanes import any_row_follows, give_own_clips
from cleave.viz.row_spec import apply_field_horizontal
from cleave.timeline import empty_lane, whole_song_lane
from tests.support.viz import keydown, make_controls, press_main_row

_REMOVED = (
    r"timeline\.enabled",
    r"\btl\.enabled",
    "auto_visibility",
    "AUTO_VISIBILITY",
    "set_timeline_enabled",
    "timeline_enabled",
    "TIMELINE_ENABLED",
    "seed_timeline",
    "timeline_is_empty",
    "stem_presence_applies",
    "strip_lanes",
    "TIMELINE_OFF_",
    r"(session|state|s)\.layout\.stem_",
)


@pytest.mark.parametrize("name", _REMOVED)
def test_the_two_switches_are_gone(name: str) -> None:
    root = Path(cleave.__file__).parent
    found = [
        str(path.relative_to(root))
        for path in root.rglob("*.py")
        if re.search(name, path.read_text(encoding="utf-8"))
    ]
    assert found == []


def test_own_clips_are_a_copy_and_stop_the_row_following() -> None:
    session = make_controls(("layer_1", "layer_2"), follow_stem=True).session
    lane = whole_song_lane()
    give_own_clips(session, "layer_1", lane)
    assert session.timeline.lanes == {"layer_1": lane}
    assert session.timeline.lanes["layer_1"] is not lane
    assert session.layers["layer_1"].follow_stem is False
    assert any_row_follows(session)
    give_own_clips(session, "layer_2", empty_lane())
    assert not any_row_follows(session)


_STEM_ROWS = (
    (RowKind.TIMELINE_STEM_SENSITIVITY, "stem_sensitivity"),
    (RowKind.TIMELINE_STEM_SNAP, "stem_snap"),
    (RowKind.TIMELINE_STEM_HOLD_BARS, "stem_hold_bars"),
    (RowKind.TIMELINE_STEM_HOLD_SEC, "stem_hold_sec"),
)


@pytest.mark.parametrize(("kind", "field"), _STEM_ROWS)
def test_a_stem_setting_steps_while_a_row_follows(kind: RowKind, field: str) -> None:
    for follow, locked, changes in (
        (True, False, True),
        (False, False, False),
        (True, True, False),
    ):
        controls = make_controls(("layer_1",), follow_stem=follow)
        timeline = controls.session.timeline
        timeline.locked = locked
        before = getattr(timeline, field)
        controls.focus_descriptor = RowDescriptor(kind)
        press_main_row(controls, keydown(pygame.K_RIGHT))
        assert (getattr(timeline, field) != before) is changes, (follow, locked)


def test_stem_settings_stop_at_their_ends() -> None:
    controls = make_controls(("layer_1",), follow_stem=True)
    timeline = controls.session.timeline
    for _ in range(10):
        for kind, _field in _STEM_ROWS[1:]:
            apply_field_horizontal(controls, RowDescriptor(kind), True, False)
    assert timeline.stem_snap == STEM_SNAPS[-1]
    assert timeline.stem_hold_sec == STEM_HOLD_SEC_CHOICES[-1]
