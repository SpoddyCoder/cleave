"""The strip's grid button menu, and the snap settings it shares with G."""

from __future__ import annotations

import pygame

from cleave.viz.context_menu import ContextMenuItem
from cleave.viz.placement_snap import (
    set_marker_snap,
    set_placement_snap,
    snap_active,
    snap_summary,
    toggle_snap,
)
from cleave.viz.session import TimelineRuntime
from cleave.viz.timeline_grid_menu import timeline_grid_menu
from tests.support.timeline import make_timeline_controls
from tests.support.viz import make_controls

_BEATS = tuple(float(t) for t in range(60))


def _menu(*, beat_times=_BEATS):
    controls = make_controls()
    timeline, *_ = make_timeline_controls(beat_times=beat_times)
    timeline.session = controls.session
    provider = timeline_grid_menu(controls, timeline)

    def items() -> dict[str, ContextMenuItem]:
        return {
            entry.id.removeprefix("timeline.grid."): entry
            for entry in provider()
            if isinstance(entry, ContextMenuItem)
        }

    return controls, timeline, items


def test_menu_sets_grid_and_snap() -> None:
    controls, _, items = _menu()
    tl = controls.session.timeline
    items()["show"].run()
    assert tl.show_bar_grid is True and items()["show"].checked is True
    for mode in ("off", "bar", "beat"):
        items()[f"snap.{mode}"].run()
        assert tl.placement_snap == mode
        assert [m for m in ("off", "beat", "bar") if items()[f"snap.{m}"].checked] == [
            mode
        ]
    assert items()["snap.markers"].checked is True
    items()["snap.markers"].run()
    assert tl.marker_snap is False and items()["snap.markers"].checked is False
    items()["snap.markers"].run()
    assert tl.marker_snap is True and items()["snap.markers"].checked is True
    assert items()["markers_move_clips"].checked is True
    items()["markers_move_clips"].run()
    assert tl.markers_move_clips is False
    assert items()["markers_move_clips"].checked is False


def test_only_the_settings_link_closes_the_menu() -> None:
    _, _, items = _menu()
    assert [i for i, item in items().items() if not item.keeps_open] == ["settings"]


def test_menu_opens_the_settings_page() -> None:
    controls, _, items = _menu()
    items()["settings"].run()
    assert controls.shell_focus.selected_id == "timeline.grid"


def test_menu_without_beats_greys_the_grid_and_says_why() -> None:
    _, _, items = _menu(beat_times=())
    for item_id in ("show", "snap.off", "snap.beat", "snap.bar"):
        assert items()[item_id].enabled is False
        assert "No beats" in items()[item_id].hint
    assert items()["snap.markers"].enabled is True


def test_locked_menu_leaves_only_settings() -> None:
    controls, _, items = _menu()
    controls.session.timeline.locked = True
    assert [item_id for item_id, item in items().items() if item.enabled] == ["settings"]


def test_toggle_goes_back_to_the_last_choice() -> None:
    tl = TimelineRuntime(placement_snap="off", marker_snap=False)
    assert toggle_snap(tl, has_grid=True)
    # Nothing chosen yet: the defaults.
    assert (tl.placement_snap, tl.marker_snap) == ("beat", True)
    set_placement_snap(tl, "bar")
    set_marker_snap(tl, True)
    toggle_snap(tl, has_grid=True)
    assert (tl.placement_snap, tl.marker_snap) == ("off", False)
    toggle_snap(tl, has_grid=True)
    assert (tl.placement_snap, tl.marker_snap) == ("bar", True)
    # Picking off by hand is remembered the same way.
    set_marker_snap(tl, False)
    set_placement_snap(tl, "off")
    toggle_snap(tl, has_grid=True)
    assert (tl.placement_snap, tl.marker_snap) == ("bar", False)


def test_without_beats_grid_snap_counts_as_off() -> None:
    tl = TimelineRuntime(
        placement_snap="beat", marker_snap=False, last_snap=("beat", False)
    )
    assert not snap_active(tl, has_grid=False)
    assert snap_summary(tl, has_grid=False) == "Snap: off"
    assert not toggle_snap(tl, has_grid=False)
    set_marker_snap(tl, True)
    assert snap_active(tl, has_grid=False)
    assert snap_summary(tl, has_grid=True) == "Snap: beats, song markers"


def test_g_toggles_snap_unless_locked() -> None:
    timeline, session, *_ = make_timeline_controls(beat_times=_BEATS)
    session.timeline.placement_snap = "bar"
    key = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_g, mod=0)
    timeline.handle_keydown(key)
    assert session.timeline.placement_snap == "off"
    timeline.handle_keydown(key)
    assert session.timeline.placement_snap == "bar"
    session.timeline.locked = True
    timeline.handle_keydown(key)
    assert session.timeline.placement_snap == "bar"


def test_record_tooltip_says_what_a_press_does() -> None:
    from cleave.viz.shell_strip import strip_record_tooltip

    def tip(**on: bool) -> str:
        return strip_record_tooltip(
            **{
                "recording": False,
                "armed": False,
                "locked": False,
                "timeline_on": True,
                **on,
            }
        )

    assert tip(recording=True, armed=True) == "Stop recording"
    assert tip(locked=True).startswith("Locked")
    assert tip(timeline_on=False) == "Turn the timeline on to record"
    assert tip() == "Arm a layer to record it"
    assert tip(armed=True) == "Record the armed layers"


def test_strip_state_lights_the_grid_button_while_snap_acts() -> None:
    from cleave.viz.layer_visibility import build_timeline_view_state

    session = make_controls().session
    session.timeline.placement_snap = "beat"
    session.timeline.marker_snap = False
    assert build_timeline_view_state(session, 0.0, 60.0, beat_times=_BEATS).snap_on
    assert not build_timeline_view_state(session, 0.0, 60.0).snap_on
