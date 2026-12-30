"""Mouse gestures on the timeline strip, with fake geometry and actions."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from cleave.viz.clip_selection import ClipSelection
from cleave.viz.context_menu import CONTEXT_SEPARATOR, ContextMenuItem
from cleave.viz.row_fill_controls import RowFillState
from cleave.viz.timeline_strip_hit import StripHit
from cleave.viz.timeline_pointer import MIDDLE_BUTTON, TimelinePointer
from cleave.viz.timeline_view import RowsExtent, StripView


class _Geometry:
    def __init__(self, hit: StripHit | None) -> None:
        self.hit = hit
        self.composed_row_offset = 0

    def hit_at(self, x: float, y: float) -> StripHit | None:
        return self.hit

    def time_at_x(self, x: float) -> float | None:
        return x / 10.0

    def view_sec_per_px(self) -> float:
        return 0.1

    def scrollbar_sec_per_px(self) -> float:
        return 0.5

    def wheel_scrolls_rows_at(self, x: float, y: float) -> bool:
        return x < 100

    def row_offset(self) -> int:
        return self.composed_row_offset

    def rows_offset_centred_at(self, y: float) -> float:
        return y

    def rows_px_per_px(self) -> float:
        return 2.0


_LAYERS = ("layer_1", "layer_2")


class _Actions:
    duration_sec = 100.0

    def __init__(self, *, clip_hit: bool = False) -> None:
        self.clip_hit = clip_hit
        # Whether the pressed clip is one of several selected.
        self.multi_member = False
        self.cleared = 0
        self.power_usable = True
        self.calls: list[tuple] = []

    def focus_row(self, row: int) -> None:
        self.calls.append(("focus", row))

    def open_row(self, row: int) -> None:
        self.calls.append(("open_row", row))

    def select_song_marker(self, index: int) -> None:
        self.calls.append(("marker", index))

    def select_clip_at(self, slot: str, t_sec: float) -> bool:
        self.calls.append(("select", slot, t_sec))
        return self.clip_hit

    def toggle_clip_at(self, slot: str, t_sec: float) -> bool:
        self.calls.append(("toggle", slot, t_sec))
        return self.clip_hit

    def extend_clip_selection_at(self, slot: str, t_sec: float) -> bool:
        self.calls.append(("extend", slot, t_sec))
        return self.clip_hit

    def select_only_clip_at(self, slot: str, t_sec: float) -> None:
        self.calls.append(("select_only", slot, t_sec))

    def clip_selected_at(self, slot: str, t_sec: float) -> bool:
        return self.multi_member

    def clear_clip_selection(self) -> None:
        self.cleared += 1

    def seek_to(self, t_sec: float) -> None:
        self.calls.append(("seek", t_sec))

    def add_clip_at(self, slot: str, t_sec: float) -> None:
        self.calls.append(("add", slot, t_sec))

    def toggle_transport(self) -> None:
        self.calls.append(("transport",))

    def snap_summary(self) -> str:
        return "Snap: off"

    def toggle_record(self) -> None:
        self.calls.append(("record",))

    def toggle_arm_row(self, row: int) -> None:
        self.calls.append(("arm", row))

    def toggle_row_enabled(self, row: int) -> None:
        self.calls.append(("power", row))

    def toggle_row_solo(self, row: int) -> None:
        self.calls.append(("solo", row))

    def press_row_number(self, row: int) -> None:
        self.calls.append(("number", row))

    def row_key(self, row: int) -> str | None:
        return _LAYERS[row] if row < len(_LAYERS) else None

    def editor_for(self, key: str) -> SimpleNamespace:
        return SimpleNamespace(
            allowed=True,
            row_allowed=lambda key: True,
            dragging=False,
            session=_session(),
        )

    def open_clip_at(self, key: str, t_sec: float, clip_t: float) -> None:
        self.calls.append(("open", key, t_sec))

    def strip_target_pressable(self, target: str, row: int | None) -> bool:
        return target != "power" or self.power_usable


def _session(panel_open: bool = True, view: StripView | None = None):
    return SimpleNamespace(
        layer_z_order=list(_LAYERS),
        layers={},
        song_markers=SimpleNamespace(markers=[SimpleNamespace(time=30.0)]),
        timeline=SimpleNamespace(
            panel_open=panel_open,
            locked=False,
            recording=False,
            strip_hover=None,
            strip_view=view if view is not None else StripView(),
        ),
    )


def _zoomed_view() -> StripView:
    return StripView(start_sec=40.0, span_sec=20.0)


def test_press_on_clip_selects_and_does_not_scrub() -> None:
    actions = _Actions(clip_hit=True)
    pointer = TimelinePointer(_Geometry(StripHit(1, 5.0, 0.2)), actions, _session())
    assert pointer.press(0, 0) is True
    assert actions.calls == [("focus", 1), ("select", "layer_2", 5.0)]
    assert not pointer.scrubbing


def test_ctrl_and_shift_presses_toggle_and_extend_the_selection() -> None:
    actions = _Actions(clip_hit=True)
    pointer = TimelinePointer(_Geometry(StripHit(1, 5.0, 0.2)), actions, _session())
    assert pointer.press(0, 0, ctrl=True) is True
    assert actions.calls == [("focus", 1), ("toggle", "layer_2", 5.0)]
    pointer.release()
    actions.calls.clear()
    # A fresh pointer, so the second press is not a double-click.
    pointer = TimelinePointer(_Geometry(StripHit(1, 5.0, 0.2)), actions, _session())
    assert pointer.press(0, 0, shift=True) is True
    assert actions.calls == [("focus", 1), ("extend", "layer_2", 5.0)]
    assert actions.cleared == 0


def test_press_in_a_gap_clears_the_selection_unless_ctrl_or_shift() -> None:
    actions = _Actions(clip_hit=False)
    pointer = TimelinePointer(_Geometry(StripHit(1, 5.0, 0.2)), actions, _session())
    pointer.press(0, 0, ctrl=True)
    pointer.release()
    assert actions.cleared == 0
    pointer = TimelinePointer(_Geometry(StripHit(1, 5.0, 0.2)), actions, _session())
    pointer.press(0, 0)
    assert actions.cleared == 1


def test_press_on_a_multi_selection_member_selects_only_it_on_release() -> None:
    actions = _Actions(clip_hit=True)
    actions.multi_member = True
    pointer = TimelinePointer(_Geometry(StripHit(1, 5.0, 0.2)), actions, _session())
    pointer.press(0, 0)
    assert ("select_only", "layer_2", 5.0) not in actions.calls
    pointer.release()
    assert actions.calls[-1] == ("select_only", "layer_2", 5.0)


class _Clock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def test_single_press_on_bar_selects_without_seeking() -> None:
    actions = _Actions()
    pointer = TimelinePointer(_Geometry(StripHit(0, 5.0, 0.2)), actions, _session())
    assert pointer.press(0, 0) is True
    assert actions.calls == [("focus", 0), ("select", "layer_1", 5.0)]
    assert not pointer.scrubbing
    pointer.motion(100, 0)
    pointer.tick()
    assert all(call[0] != "seek" for call in actions.calls)


@pytest.mark.parametrize("clip_hit", (False, True))
def test_double_click_on_a_row_opens_what_is_there_and_does_not_seek(
    clip_hit: bool,
) -> None:
    clock = _Clock()
    actions = _Actions(clip_hit=clip_hit)
    pointer = TimelinePointer(
        _Geometry(StripHit(0, 5.0, 0.2)), actions, _session(), clock=clock
    )
    pointer.press(10, 10)
    pointer.release()
    clock.now += 0.2
    actions.calls.clear()
    pointer.press(12, 11)
    assert actions.calls == [
        ("focus", 0),
        ("select", "layer_1", 5.0),
        ("open", "layer_1", 5.0),
    ]
    assert not pointer.scrubbing
    pointer.motion(100, 0)
    pointer.release()
    assert all(call[0] != "seek" for call in actions.calls)


def test_a_modified_second_press_only_changes_the_selection() -> None:
    clock = _Clock()
    actions = _Actions(clip_hit=True)
    pointer = TimelinePointer(
        _Geometry(StripHit(0, 5.0, 0.2)), actions, _session(), clock=clock
    )
    for _ in range(2):
        pointer.press(10, 10, ctrl=True)
        pointer.release()
        clock.now += 0.1
    assert [call[0] for call in actions.calls] == ["focus", "toggle"] * 2


def test_slow_far_or_other_row_second_press_is_not_a_double_click() -> None:
    clock = _Clock()
    geometry = _Geometry(StripHit(0, 5.0, 0.2))
    actions = _Actions()
    pointer = TimelinePointer(geometry, actions, _session(), clock=clock)

    pointer.press(10, 10)
    clock.now += 0.5
    pointer.press(10, 10)
    pointer.press(30, 10)
    geometry.hit = StripHit(1, 5.0, 0.2)
    pointer.press(30, 10)
    assert all(call[0] != "open" for call in actions.calls)


def test_ruler_press_drags_and_scrubs_once_per_tick() -> None:
    actions = _Actions()
    pointer = TimelinePointer(_Geometry(StripHit(None, 5.0, 0.2)), actions, _session())
    pointer.press(0, 0)
    assert actions.calls == [("seek", 5.0)]
    assert pointer.scrubbing
    actions.calls.clear()
    pointer.motion(100, 0)
    pointer.motion(120, 0)
    pointer.tick()
    pointer.tick()
    assert actions.calls == [("seek", 12.0)]
    pointer.release()
    pointer.motion(200, 0)
    pointer.tick()
    assert actions.calls == [("seek", 12.0)]


def test_press_on_ruler_seeks_without_focusing_a_row() -> None:
    actions = _Actions()
    pointer = TimelinePointer(_Geometry(StripHit(None, 3.0, 0.2)), actions, _session())
    pointer.press(0, 0)
    assert actions.calls == [("seek", 3.0)]
    assert pointer.scrubbing


def test_press_on_prefix_only_focuses_row() -> None:
    actions = _Actions()
    pointer = TimelinePointer(_Geometry(StripHit(1, None, 0.2)), actions, _session())
    assert pointer.press(0, 0) is True
    assert actions.calls == [("focus", 1)]
    assert not pointer.scrubbing


def test_press_miss_does_nothing() -> None:
    actions = _Actions()
    pointer = TimelinePointer(_Geometry(None), actions, _session())
    assert pointer.press(0, 0) is False
    assert actions.calls == []


def test_cancel_and_closed_strip_drop_pending_scrub() -> None:
    actions = _Actions()
    session = _session()
    pointer = TimelinePointer(_Geometry(StripHit(None, 5.0, 0.2)), actions, session)
    pointer.press(0, 0)
    pointer.motion(100, 0)
    pointer.cancel()
    pointer.tick()
    assert actions.calls[-1] == ("seek", 5.0)

    pointer.press(0, 0)
    pointer.motion(100, 0)
    session.timeline.panel_open = False
    pointer.tick()
    assert actions.calls[-1] == ("seek", 5.0)
    assert not pointer.scrubbing


def test_corner_buttons_toggle_transport_and_record() -> None:
    geometry = _Geometry(StripHit(None, None, 0.2, target="play"))
    actions = _Actions()
    pointer = TimelinePointer(geometry, actions, _session())
    assert pointer.press(0, 0) is True
    geometry.hit = StripHit(None, None, 0.2, target="record")
    assert pointer.press(0, 0) is True
    assert actions.calls == [("transport",), ("record",)]
    assert not pointer.scrubbing


def test_label_click_opens_the_layer_and_double_click_does_not_arm() -> None:
    clock = _Clock()
    actions = _Actions()
    pointer = TimelinePointer(
        _Geometry(StripHit(1, None, 0.2, target="label")), actions, _session(), clock=clock
    )
    pointer.press(10, 10)
    clock.now += 0.2
    pointer.press(11, 10)
    assert actions.calls == [("open_row", 1), ("open_row", 1)]


@pytest.mark.parametrize(
    ("target", "call"),
    [("arm", "arm"), ("solo", "solo"), ("power", "power"), ("number", "number")],
)
def test_header_button_acts_on_one_press(target: str, call: str) -> None:
    actions = _Actions()
    pointer = TimelinePointer(
        _Geometry(StripHit(1, None, 0.2, target=target)), actions, _session()
    )
    assert pointer.press(10, 10) is True
    assert actions.calls == [(call, 1)]
    assert not pointer.scrubbing


def test_two_quick_power_presses_are_two_presses() -> None:
    clock = _Clock()
    actions = _Actions()
    pointer = TimelinePointer(
        _Geometry(StripHit(1, None, 0.2, target="power")), actions, _session(), clock=clock
    )
    pointer.press(10, 10)
    clock.now += 0.1
    pointer.press(10, 10)
    assert actions.calls == [("power", 1), ("power", 1)]
    assert not pointer.scrubbing


def test_label_then_bar_press_is_not_a_double_click() -> None:
    clock = _Clock()
    geometry = _Geometry(StripHit(0, None, 0.2, target="label"))
    actions = _Actions()
    pointer = TimelinePointer(geometry, actions, _session(), clock=clock)
    pointer.press(10, 10)
    clock.now += 0.1
    geometry.hit = StripHit(0, 5.0, 0.2)
    pointer.press(12, 10)
    assert all(call[0] not in ("seek", "arm") for call in actions.calls)


def test_hover_tracks_controls_and_clears() -> None:
    geometry = _Geometry(StripHit(2, None, 0.2, target="label"))
    session = _session()
    pointer = TimelinePointer(geometry, _Actions(), session)
    pointer.motion(5, 5)
    assert session.timeline.strip_hover == ("label", 2)
    geometry.hit = StripHit(None, None, 0.2, target="record")
    pointer.motion(5, 5)
    assert session.timeline.strip_hover == ("record", None)
    geometry.hit = StripHit(0, 5.0, 0.2)
    pointer.motion(5, 5)
    assert session.timeline.strip_hover is None
    geometry.hit = StripHit(None, None, 0.2, target="play")
    pointer.motion(5, 5)
    pointer.clear_hover()
    assert session.timeline.strip_hover is None


def test_over_ruler_is_the_time_scale_clear_of_the_corner_buttons() -> None:
    geometry = _Geometry(StripHit(None, 5.0, 0.2))
    pointer = TimelinePointer(geometry, _Actions(), _session())
    assert pointer.over_ruler is False
    pointer.motion(5, 5)
    assert pointer.over_ruler is True
    geometry.hit = StripHit(None, None, 0.2, target="play")
    pointer.motion(5, 5)
    assert pointer.over_ruler is False
    geometry.hit = StripHit(0, 5.0, 0.2)
    pointer.motion(5, 5)
    assert pointer.over_ruler is False
    geometry.hit = StripHit(None, 5.0, 0.2)
    pointer.motion(5, 5)
    pointer.clear_hover()
    assert pointer.over_ruler is False


def test_hovered_power_is_pressable_only_while_it_would_act() -> None:
    geometry = _Geometry(StripHit(1, None, 0.2, target="power"))
    actions = _Actions()
    pointer = TimelinePointer(geometry, actions, _session())
    assert pointer.hover_pressable is False
    pointer.motion(5, 5)
    assert pointer.hover_pressable is True
    actions.power_usable = False
    assert pointer.hover_pressable is False
    geometry.hit = StripHit(1, None, 0.2, target="label")
    pointer.motion(5, 5)
    assert pointer.hover_pressable is True


def test_row_drag_past_threshold_pans_and_does_not_scrub() -> None:
    view = _zoomed_view()
    actions = _Actions()
    pointer = TimelinePointer(_Geometry(StripHit(0, 50.0, 0.2)), actions, _session(view=view))
    pointer.press(500, 10)
    assert not pointer.panning and not view.held
    pointer.motion(502, 10)
    assert not pointer.panning and view.start_sec == 40.0
    pointer.motion(480, 10)
    assert pointer.panning and view.held
    # Dragging left by 20px at 0.1s per pixel shows 2s later.
    assert view.start_sec == pytest.approx(42.0)
    pointer.motion(520, 10)
    assert view.start_sec == pytest.approx(38.0)
    pointer.release()
    assert not pointer.panning and not view.held
    assert not any(call[0] == "seek" for call in actions.calls)
    assert ("focus", 0) in actions.calls


def test_row_drag_does_nothing_at_full_zoom() -> None:
    view = StripView()
    pointer = TimelinePointer(_Geometry(StripHit(0, 50.0, 0.2)), _Actions(), _session(view=view))
    pointer.press(500, 10)
    pointer.motion(400, 10)
    assert not pointer.panning and not view.held
    assert view.span_sec is None


def test_a_pan_does_not_leave_a_double_click_armed() -> None:
    clock = _Clock()
    view = _zoomed_view()
    actions = _Actions()
    pointer = TimelinePointer(
        _Geometry(StripHit(0, 50.0, 0.2)), actions, _session(view=view), clock=clock
    )
    pointer.press(500, 10)
    pointer.motion(490, 10)
    pointer.motion(500, 10)
    pointer.release()
    pointer.press(500, 10)
    assert not any(call[0] == "open" for call in actions.calls)


def test_middle_drag_pans_from_the_ruler_at_once() -> None:
    view = _zoomed_view()
    actions = _Actions()
    pointer = TimelinePointer(_Geometry(StripHit(None, 50.0, 0.2)), actions, _session(view=view))
    assert pointer.press(500, 2, MIDDLE_BUTTON) is True
    assert pointer.panning and not pointer.scrubbing
    pointer.motion(510, 2)
    assert view.start_sec == pytest.approx(39.0)
    pointer.release()
    assert not view.held
    assert actions.calls == []


def test_middle_press_on_a_button_does_nothing() -> None:
    actions = _Actions()
    pointer = TimelinePointer(
        _Geometry(StripHit(None, None, 0.2, target="play")), actions, _session(view=_zoomed_view())
    )
    pointer.press(5, 5, MIDDLE_BUTTON)
    assert actions.calls == [] and not pointer.panning


def test_wheel_zooms_about_the_time_under_the_pointer() -> None:
    view = StripView()
    pointer = TimelinePointer(_Geometry(None), _Actions(), _session(view=view))
    # time_at_x(500) is 50s, the middle of the 100s song.
    pointer.wheel(500, 5, 0.0, 1.0)
    assert view.span_sec == pytest.approx(80.0)
    assert view.start_sec == pytest.approx(10.0)
    pointer.wheel(500, 5, 0.0, -1.0)
    assert view.span_sec is None


def test_shift_or_sideways_wheel_pans_a_tenth_of_the_window() -> None:
    view = _zoomed_view()
    pointer = TimelinePointer(_Geometry(None), _Actions(), _session(view=view))
    pointer.wheel(500, 5, 0.0, 1.0, shift=True)
    assert view.start_sec == pytest.approx(38.0) and view.span_sec == 20.0
    pointer.wheel(500, 5, 0.0, -1.0, shift=True)
    pointer.wheel(500, 5, 1.0, 0.0)
    assert view.start_sec == pytest.approx(42.0) and view.span_sec == 20.0


def test_thumb_drag_moves_the_window_with_the_pointer() -> None:
    view = _zoomed_view()
    actions = _Actions()
    pointer = TimelinePointer(
        _Geometry(StripHit(None, 50.0, 0.2, target="scroll_thumb")),
        actions,
        _session(view=view),
    )
    pointer.press(500, 90)
    assert pointer.scrollbar_active and view.held and not pointer.panning
    pointer.motion(520, 90)
    assert view.start_sec == pytest.approx(50.0)
    pointer.motion(0, 90)
    assert view.start_sec == 0.0
    pointer.release()
    assert not view.held
    assert actions.calls == []


def test_track_press_centres_the_window_then_drags() -> None:
    view = _zoomed_view()
    pointer = TimelinePointer(
        _Geometry(StripHit(None, 80.0, 0.2, target="scroll_track")),
        _Actions(),
        _session(view=view),
    )
    pointer.press(800, 90)
    assert view.start_sec == pytest.approx(70.0)
    pointer.motion(810, 90)
    assert view.start_sec == pytest.approx(75.0)


def test_scrollbar_hover_is_not_a_strip_control_and_needs_zoom() -> None:
    view = StripView()
    session = _session(view=view)
    pointer = TimelinePointer(
        _Geometry(StripHit(None, 50.0, 0.2, target="scroll_thumb")), _Actions(), session
    )
    pointer.motion(5, 5)
    assert session.timeline.strip_hover is None
    assert pointer.scrollbar_active is False and pointer.over_ruler is False
    view.span_sec = 20.0
    assert pointer.scrollbar_active is True
    pointer.clear_hover()
    assert pointer.scrollbar_active is False


def test_scrub_holds_the_view_until_release_or_cancel() -> None:
    view = _zoomed_view()
    pointer = TimelinePointer(_Geometry(StripHit(None, 50.0, 0.2)), _Actions(), _session(view=view))
    pointer.press(500, 2)
    assert pointer.scrubbing and view.held
    pointer.release()
    assert not view.held
    pointer.press(500, 2)
    pointer.cancel()
    assert not view.held


class _MenuGeometry(_Geometry):
    def row_label_rect(self, row: int) -> tuple[int, int, int, int] | None:
        return (10, 200 + row * 20, 40, 18) if row < 2 else None


class _MenuActions(_Actions):
    def row_key(self, row: int) -> str | None:
        return ("layer_1", "layer_2")[row] if 0 <= row < 2 else None

    def row_solo(self, row: int) -> bool:
        return False


def test_context_menu_at_needs_a_layer_row() -> None:
    actions = _MenuActions()
    session = _session()
    assert TimelinePointer(
        _MenuGeometry(StripHit(None, 5.0, 0.2)), actions, session
    ).context_menu_at(0, 0) is None
    assert TimelinePointer(
        _MenuGeometry(StripHit(5, 5.0, 0.2)), actions, session
    ).context_menu_at(0, 0) is None
    assert TimelinePointer(_MenuGeometry(None), actions, session).context_menu_at(
        0, 0
    ) is None
    assert actions.calls == []


def test_context_menu_at_focuses_the_row_and_selects_a_clip_under_the_pointer() -> None:
    actions = _MenuActions(clip_hit=True)
    session = _session()
    provider = TimelinePointer(
        _MenuGeometry(StripHit(1, 5.0, 0.2)), actions, session
    ).context_menu_at(0, 0)
    assert callable(provider)
    assert actions.calls == [("focus", 1), ("select", "layer_2", 5.0)]


def test_context_menu_at_on_a_label_selects_no_clip() -> None:
    actions = _MenuActions(clip_hit=True)
    provider = TimelinePointer(
        _MenuGeometry(StripHit(0, None, 0.2, target="label")), actions, _session()
    ).context_menu_at(0, 0)
    assert callable(provider)
    assert actions.calls == [("focus", 0)]


def test_row_menu_focuses_the_row_and_anchors_under_its_label() -> None:
    actions = _MenuActions()
    pointer = TimelinePointer(_MenuGeometry(None), actions, _session())
    assert callable(pointer.row_menu(1))
    assert actions.calls == [("focus", 1)]
    assert pointer.row_menu_anchor(1) == (10.0, 238.0)
    assert pointer.row_menu_anchor(4) is None


class _TimeMenu:
    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.marker_selected: list[bool] = []

    def entries(
        self,
        t_sec: float,
        tolerance_sec: float,
        *,
        commands: bool,
        marker_index: int | None = None,
        marker_selected: bool = True,
    ):
        self.calls.append((t_sec, tolerance_sec, commands, marker_index))
        self.marker_selected.append(marker_selected)
        return (
            ContextMenuItem(id="time.drop_marker", label="Drop", run=lambda: None),
        )


def _row_menu_actions(**kwargs) -> _MenuActions:
    actions = _MenuActions(**kwargs)
    # The row menu reads these; the pointer tests only check entry order.
    actions.row_arm_available = lambda row: True  # type: ignore[attr-defined]
    editor = SimpleNamespace(
        session=_menu_session(),
        allowed=True,
        row_allowed=lambda key: True,
        targets_lock_reason=lambda key: None,
    )
    actions.clip_editor = editor  # type: ignore[attr-defined]
    actions.editor_for = lambda key: editor  # type: ignore[method-assign]
    actions.playhead_sec = lambda: 0.0  # type: ignore[attr-defined]
    actions.clip_clipboard = SimpleNamespace(  # type: ignore[attr-defined]
        paste_hint=lambda slot: "No clips copied"
    )
    actions.row_fill = SimpleNamespace(  # type: ignore[attr-defined]
        state=lambda slot: RowFillState(True, True, False, False, None),
        refusal=lambda slots: None,
        prompt_fill_all=lambda: None,
    )
    return actions


def _menu_session():
    session = _session()
    session.timeline.recording = False
    session.timeline.armed_slots = set()
    return session


def test_ruler_right_click_opens_time_and_command_items() -> None:
    time_menu = _TimeMenu()
    actions = _MenuActions()
    provider = TimelinePointer(
        _MenuGeometry(StripHit(None, 5.0, 0.2)),
        actions,
        _session(),
        time_menu=time_menu,
    ).context_menu_at(0, 0)
    assert provider is not None
    assert [entry.id for entry in provider()] == ["time.drop_marker"]
    assert time_menu.calls == [(5.0, 0.2, True, None)]
    assert actions.calls == []


def test_ruler_buttons_and_scrollbar_have_no_menu() -> None:
    for target in ("play", "record", "scroll_thumb", "scroll_track"):
        t_sec = 5.0 if target.startswith("scroll") else None
        hit = StripHit(None, t_sec, 0.2, target=target)
        assert TimelinePointer(
            _MenuGeometry(hit), _MenuActions(), _session(), time_menu=_TimeMenu()
        ).context_menu_at(0, 0) is None


def test_row_gap_leads_with_time_items() -> None:
    time_menu = _TimeMenu()
    provider = TimelinePointer(
        _MenuGeometry(StripHit(0, 5.0, 0.2)),
        _row_menu_actions(),
        _menu_session(),
        time_menu=time_menu,
    ).context_menu_at(0, 0)
    assert provider is not None
    entries = provider()
    assert entries[0].id == "timeline.clip.add"
    assert entries[1] is CONTEXT_SEPARATOR
    assert entries[2].id == "timeline.clip.paste_here"
    assert entries[3] is CONTEXT_SEPARATOR
    assert entries[4].id == "time.drop_marker"
    assert entries[5] is CONTEXT_SEPARATOR
    assert entries[6].id == "timeline.row.arm"
    assert time_menu.calls == [(5.0, 0.2, False, None)]


def test_row_on_a_cue_has_no_time_items() -> None:
    time_menu = _TimeMenu()
    provider = TimelinePointer(
        _MenuGeometry(StripHit(0, None, 0.2, target="label")),
        _row_menu_actions(clip_hit=True),
        _menu_session(),
        time_menu=time_menu,
    ).context_menu_at(0, 0)
    assert provider is not None
    assert all(
        entry is CONTEXT_SEPARATOR
        or entry.id.startswith("timeline.row")
        or entry.id == "timeline.fill_all_rows"
        for entry in provider()
    )
    assert time_menu.calls == []


def test_row_on_a_clip_keeps_the_clicked_time_items(monkeypatch) -> None:
    import cleave.viz.timeline_pointer as timeline_pointer

    captured: dict = {}

    def fake_row_menu(actions, session, row, **kwargs):
        captured.update(kwargs)
        return lambda: ()

    monkeypatch.setattr(timeline_pointer, "timeline_row_menu", fake_row_menu)
    time_menu = _TimeMenu()
    actions = _row_menu_actions(clip_hit=True)
    TimelinePointer(
        _MenuGeometry(StripHit(0, 30.0, 0.2, marker_index=0)),
        actions,
        _menu_session(),
        time_menu=time_menu,
    ).context_menu_at(0, 0)
    assert captured["clip"] is True
    assert captured["add_clip_t"] is None
    captured["time_entries"]()
    assert time_menu.calls == [(30.0, 0.2, False, 0)]
    # The clip keeps the selection over a marker, as on a press, so the
    # marker's Delete item shows no key.
    assert time_menu.marker_selected == [False]
    assert ("marker", 0) not in actions.calls


def test_ruler_press_on_a_marker_selects_it_and_seeks_to_it() -> None:
    actions = _Actions()
    pointer = TimelinePointer(
        _Geometry(StripHit(None, 30.2, 0.4, marker_index=0)), actions, _session()
    )
    assert pointer.press(0, 0) is True
    assert actions.calls == [("marker", 0), ("seek", 30.0)]
    assert pointer.scrubbing


def test_row_press_on_a_clip_keeps_the_clip_over_a_marker() -> None:
    actions = _Actions(clip_hit=True)
    pointer = TimelinePointer(
        _Geometry(StripHit(0, 30.0, 0.2, marker_index=0)), actions, _session()
    )
    pointer.press(0, 0)
    assert ("marker", 0) not in actions.calls


def test_row_press_on_a_marker_in_a_gap_selects_it_and_seeks_to_it() -> None:
    actions = _Actions()
    pointer = TimelinePointer(
        _Geometry(StripHit(0, 30.2, 0.4, marker_index=0)), actions, _session()
    )
    pointer.press(0, 0)
    assert actions.calls == [
        ("focus", 0),
        ("select", "layer_1", 30.2),
        ("marker", 0),
        ("seek", 30.0),
    ]
    assert not pointer.scrubbing


def test_row_double_click_on_a_marker_in_a_gap_seeks_to_the_marker() -> None:
    clock = _Clock()
    actions = _Actions()
    pointer = TimelinePointer(
        _Geometry(StripHit(0, 30.2, 0.4, marker_index=0)),
        actions,
        _session(),
        clock=clock,
    )
    pointer.press(10, 10)
    pointer.release()
    clock.now += 0.2
    actions.calls.clear()
    pointer.press(12, 11)
    assert actions.calls[-1] == ("seek", 30.0)
    assert all(call[0] != "open" for call in actions.calls)


def test_row_double_click_on_a_clip_over_a_marker_opens_the_clip() -> None:
    clock = _Clock()
    actions = _Actions(clip_hit=True)
    pointer = TimelinePointer(
        _Geometry(StripHit(0, 30.2, 0.4, marker_index=0)),
        actions,
        _session(),
        clock=clock,
    )
    pointer.press(10, 10)
    pointer.release()
    clock.now += 0.2
    pointer.press(12, 11)
    assert actions.calls[-1] == ("open", "layer_1", 30.2)
    assert ("marker", 0) not in actions.calls


def test_right_click_on_a_marker_selects_it_and_asks_for_its_items() -> None:
    time_menu = _TimeMenu()
    actions = _MenuActions()
    provider = TimelinePointer(
        _MenuGeometry(StripHit(None, 30.0, 0.2, marker_index=0)),
        actions,
        _session(),
        time_menu=time_menu,
    ).context_menu_at(0, 0)
    assert provider is not None
    provider()
    assert actions.calls == [("marker", 0)]
    assert time_menu.calls == [(30.0, 0.2, True, 0)]

    row_menu = _TimeMenu()
    row_actions = _row_menu_actions()
    provider = TimelinePointer(
        _MenuGeometry(StripHit(0, 30.0, 0.2, marker_index=0)),
        row_actions,
        _menu_session(),
        time_menu=row_menu,
    ).context_menu_at(0, 0)
    assert provider is not None
    provider()
    assert ("marker", 0) in row_actions.calls
    assert row_menu.calls == [(30.0, 0.2, False, 0)]


# Clip drags, through real ``TimelineControls`` and its ``ClipEditor``.


def _drag_setup(
    cues: list[tuple[float, float]],
    hit: StripHit,
    *,
    view: StripView | None = None,
    **kwargs,
):
    """A pointer over layer_1's lane. Geometry maps ten pixels to a second."""
    from cleave.timeline import SlotCue, TimelineLane
    from tests.support.timeline import make_timeline_controls

    lane = TimelineLane(baseline=0.0, cues=[SlotCue(t=t, level=lv) for t, lv in cues])
    controls, session, *_ = make_timeline_controls(lanes={"layer_1": lane}, **kwargs)
    if view is not None:
        session.timeline.strip_view = view
    geometry = _Geometry(hit)
    pointer = TimelinePointer(geometry, controls, session)
    return pointer, controls, session, geometry


def _spans(controls) -> list[tuple[float, float]]:
    return [(clip.start, clip.end) for clip in controls.clip_editor.clips("layer_1")]


_ONE_CLIP = [(20.0, 1.0), (30.0, 0.0)]


def test_dragging_a_clip_body_moves_it_as_one_undo_step() -> None:
    pointer, controls, session, _ = _drag_setup(
        _ONE_CLIP, StripHit(0, 24.0, 0.2, clip_start=20.0)
    )
    pointer.press(240, 0)
    assert session.timeline.clip_selection.sole_start("layer_1") == 20.0
    # A small wobble is still a click.
    pointer.motion(242, 0)
    assert _spans(controls) == [(20.0, 30.0)]
    assert controls.clip_editor.dragging is False

    pointer.motion(290, 0)
    assert _spans(controls) == [(25.0, 35.0)]
    assert pointer.clip_gesture == "move"
    assert session.timeline.strip_view.held is True
    pointer.motion(340, 0)
    assert _spans(controls) == [(30.0, 40.0)]
    assert session.timeline.clip_selection.sole_start("layer_1") == 30.0
    history = controls.clip_editor.history
    assert history.can_undo is False  # still pending

    pointer.release()
    assert session.timeline.strip_view.held is False
    assert history.undo() == "Move clip"
    assert _spans(controls) == [(20.0, 30.0)]
    assert session.timeline.clip_selection.sole_start("layer_1") == 20.0
    assert history.can_undo is False


def test_a_dragged_clip_stops_at_its_neighbours() -> None:
    pointer, controls, _, _ = _drag_setup(
        [(5.0, 1.0), (10.0, 0.0), (20.0, 0.5), (30.0, 0.0), (50.0, 1.0), (60.0, 0.0)],
        StripHit(0, 24.0, 0.2, clip_start=20.0),
    )
    pointer.press(240, 0)
    pointer.motion(0, 0)
    assert _spans(controls) == [(5.0, 10.0), (10.0, 20.0), (50.0, 60.0)]
    pointer.motion(900, 0)
    assert _spans(controls) == [(5.0, 10.0), (40.0, 50.0), (50.0, 60.0)]
    pointer.release()
    assert [clip.level for clip in controls.clip_editor.clips("layer_1")] == [
        1.0,
        0.5,
        1.0,
    ]


def test_a_dragged_clip_snaps_to_the_grid() -> None:
    pointer, controls, session, _ = _drag_setup(
        _ONE_CLIP,
        StripHit(0, 24.0, 0.2, clip_start=20.0),
        beat_times=tuple(float(t) for t in range(0, 120, 4)),
        bar_times=tuple(float(t) for t in range(0, 120, 16)),
    )
    session.timeline.placement_snap = "beat"
    pointer.press(240, 0)
    # The pointer is 4 s into the clip, so the start lands near 41.3 s.
    pointer.motion(453, 0)
    assert _spans(controls) == [(40.0, 50.0)]
    pointer.release()


def test_dragging_a_clip_edge_trims_it() -> None:
    pointer, controls, _, geometry = _drag_setup(
        _ONE_CLIP, StripHit(0, 30.2, 0.2, clip_start=20.0, clip_grip="end")
    )
    # The end edge can be pressed from just outside the clip.
    pointer.press(302, 0)
    pointer.motion(350, 0)
    assert _spans(controls) == [(20.0, 35.0)]
    assert pointer.clip_gesture == "trim_end"
    # It keeps a minimum length.
    pointer.motion(0, 0)
    assert _spans(controls) == [(20.0, pytest.approx(20.1))]
    pointer.motion(260, 0)
    pointer.release()
    assert _spans(controls) == [(20.0, 26.0)]
    assert controls.clip_editor.history.undo_label == "Trim clip"

    geometry.hit = StripHit(0, 20.0, 0.2, clip_start=20.0, clip_grip="start")
    pointer.press(200, 0)
    pointer.motion(150, 0)
    pointer.release()
    assert _spans(controls) == [(15.0, 26.0)]
    assert controls.session.timeline.clip_selection.sole_start("layer_1") == 15.0


def test_dragging_a_butted_boundary_rolls_it() -> None:
    pointer, controls, _, _ = _drag_setup(
        [(10.0, 1.0), (20.0, 0.5), (30.0, 0.0)],
        StripHit(0, 20.0, 0.2, clip_start=10.0, clip_grip="roll"),
    )
    pointer.press(200, 0)
    pointer.motion(250, 0)
    assert _spans(controls) == [(10.0, 25.0), (25.0, 30.0)]
    assert pointer.clip_gesture == "roll"
    # Neither clip can be rolled away.
    pointer.motion(900, 0)
    assert _spans(controls) == [(10.0, pytest.approx(29.9)), (pytest.approx(29.9), 30.0)]
    pointer.release()
    assert controls.clip_editor.history.undo_label == "Roll clips"


def test_dragging_inside_a_butted_boundary_trims_one_clip_and_opens_a_gap() -> None:
    pointer, controls, _, geometry = _drag_setup(
        [(10.0, 1.0), (20.0, 0.5), (30.0, 0.0)],
        StripHit(0, 19.6, 0.2, clip_start=10.0, clip_grip="end"),
    )
    pointer.press(196, 0)
    pointer.motion(150, 0)
    assert _spans(controls) == [(10.0, 15.0), (20.0, 30.0)]
    # It cannot push into the next clip; back at the boundary they butt again.
    pointer.motion(250, 0)
    assert _spans(controls) == [(10.0, 20.0), (20.0, 30.0)]
    pointer.motion(150, 0)
    pointer.release()
    assert controls.clip_editor.history.undo_label == "Trim clip"

    controls.clip_editor.history.undo()
    geometry.hit = StripHit(0, 20.4, 0.2, clip_start=20.0, clip_grip="start")
    pointer.press(204, 0)
    pointer.motion(250, 0)
    assert pointer.clip_gesture == "trim_start"
    pointer.release()
    assert _spans(controls) == [(10.0, 20.0), (25.0, 30.0)]
    assert controls.session.timeline.clip_selection.sole_start("layer_1") == 25.0


def test_esc_during_a_drag_restores_the_clip() -> None:
    import pygame

    from tests.support.viz import keydown

    pointer, controls, session, _ = _drag_setup(
        _ONE_CLIP, StripHit(0, 24.0, 0.2, clip_start=20.0)
    )
    before = session.timeline.lanes["layer_1"]
    pointer.press(240, 0)
    pointer.motion(400, 0)
    assert _spans(controls) == [(36.0, 46.0)]

    exits_before = session.timeline.panel_open
    controls.handle_keydown(keydown(pygame.K_ESCAPE))
    assert session.timeline.lanes["layer_1"] == before
    assert session.timeline.clip_selection.sole_start("layer_1") == 20.0
    assert session.timeline.panel_open is exits_before
    # The rest of the gesture does nothing, and nothing is recorded.
    pointer.motion(500, 0)
    pointer.release()
    assert session.timeline.lanes["layer_1"] == before
    assert controls.clip_editor.history.can_undo is False


def test_cancel_during_a_drag_restores_the_clip() -> None:
    pointer, controls, session, _ = _drag_setup(
        _ONE_CLIP, StripHit(0, 24.0, 0.2, clip_start=20.0)
    )
    before = session.timeline.lanes["layer_1"]
    pointer.press(240, 0)
    pointer.motion(400, 0)
    pointer.cancel()
    assert session.timeline.lanes["layer_1"] == before
    assert controls.clip_editor.dragging is False


@pytest.mark.parametrize("blocked", ["locked", "recording"])
def test_a_clip_does_not_drag_where_clips_cannot_be_edited(blocked: str) -> None:
    pointer, controls, session, _ = _drag_setup(
        _ONE_CLIP, StripHit(0, 24.0, 0.2, clip_start=20.0)
    )
    setattr(session.timeline, blocked, True)
    pointer.press(240, 0)
    pointer.motion(400, 0)
    pointer.release()
    assert _spans(controls) == [(20.0, 30.0)]
    assert pointer.clip_gesture is None


def test_zoomed_drag_on_a_clip_moves_it_and_on_a_gap_pans() -> None:
    view = StripView(start_sec=10.0, span_sec=40.0)
    pointer, controls, session, geometry = _drag_setup(
        _ONE_CLIP, StripHit(0, 24.0, 0.2, clip_start=20.0), view=view
    )
    pointer.press(240, 0)
    pointer.motion(290, 0)
    assert _spans(controls) == [(25.0, 35.0)]
    assert not pointer.panning
    pointer.release()
    assert session.timeline.strip_view.start_sec == 10.0

    geometry.hit = StripHit(0, 45.0, 0.2)
    pointer.press(450, 0)
    pointer.motion(400, 0)
    assert pointer.panning
    assert session.timeline.strip_view.start_sec == pytest.approx(15.0)
    assert _spans(controls) == [(25.0, 35.0)]
    pointer.release()


def test_hover_reports_the_clip_gesture() -> None:
    pointer, _controls, session, geometry = _drag_setup(
        _ONE_CLIP, StripHit(0, 24.0, 0.2, clip_start=20.0)
    )
    pointer.motion(240, 0)
    assert session.timeline.strip_hover_clip == (0, 20.0, None)
    assert pointer.clip_gesture == "move"
    geometry.hit = StripHit(0, 30.0, 0.2, clip_start=20.0, clip_grip="end")
    pointer.motion(300, 0)
    assert session.timeline.strip_hover_clip == (0, 20.0, "end")
    assert pointer.clip_gesture == "trim_end"
    geometry.hit = StripHit(0, 20.0, 0.2, clip_start=20.0, clip_grip="start")
    pointer.motion(200, 0)
    assert pointer.clip_gesture == "trim_start"
    geometry.hit = StripHit(0, 30.0, 0.2, clip_start=20.0, clip_grip="roll")
    pointer.motion(300, 0)
    assert pointer.clip_gesture == "roll"
    session.timeline.locked = True
    assert pointer.clip_gesture is None
    session.timeline.locked = False
    geometry.hit = StripHit(0, 50.0, 0.2)
    pointer.motion(500, 0)
    assert session.timeline.strip_hover_clip is None
    assert pointer.clip_gesture is None
    pointer.clear_hover()
    assert session.timeline.strip_hover_clip is None


def _marker_setup(hit: StripHit, times: list[float], **kwargs):
    from cleave.song_markers import SongMarker

    pointer, controls, session, geometry = _drag_setup(_ONE_CLIP, hit, **kwargs)
    session.timeline.placement_snap = "off"
    session.timeline.marker_snap = True
    session.song_markers.markers = [SongMarker(t) for t in times]
    return pointer, controls, session, geometry


def test_a_dragged_edge_catches_on_a_near_song_marker_only() -> None:
    # Eight pixels are 0.8 s here.
    pointer, controls, session, _ = _marker_setup(
        StripHit(0, 30.0, 0.2, clip_start=20.0, clip_grip="end"), [40.3]
    )
    pointer.press(300, 0)
    pointer.motion(410, 0)
    assert _spans(controls) == [(20.0, 40.3)]
    pointer.motion(420, 0)
    assert _spans(controls) == [(20.0, 42.0)]
    session.timeline.marker_snap = False
    pointer.motion(410, 0)
    assert _spans(controls) == [(20.0, 41.0)]


def test_a_moved_clip_catches_markers_by_either_end() -> None:
    pointer, controls, _, _ = _marker_setup(
        StripHit(0, 24.0, 0.2, clip_start=20.0), [40.3, 70.0]
    )
    pointer.press(240, 0)
    pointer.motion(440, 0)
    assert _spans(controls) == [(40.3, 50.3)]
    pointer.motion(645, 0)
    assert _spans(controls) == [(60.0, 70.0)]


def test_a_near_marker_wins_over_the_grid() -> None:
    pointer, controls, session, _ = _marker_setup(
        StripHit(0, 30.0, 0.2, clip_start=20.0, clip_grip="end"),
        [40.3],
        beat_times=tuple(float(t) for t in range(120)),
    )
    session.timeline.placement_snap = "beat"
    pointer.press(300, 0)
    pointer.motion(400, 0)
    assert _spans(controls) == [(20.0, 40.3)]
    pointer.motion(454, 0)
    assert _spans(controls) == [(20.0, 45.0)]


def test_holding_the_bypass_key_ignores_snap_without_moving_the_mouse() -> None:
    _, controls, session, geometry = _drag_setup(
        _ONE_CLIP,
        StripHit(0, 30.0, 0.2, clip_start=20.0, clip_grip="end"),
        beat_times=tuple(float(t) for t in range(0, 120, 4)),
    )
    session.timeline.placement_snap = "beat"
    held = [False]
    pointer = TimelinePointer(
        geometry, controls, session, snap_bypassed=lambda: held[0]
    )
    pointer.press(300, 0)
    pointer.motion(413, 0)
    assert _spans(controls) == [(20.0, 40.0)]
    assert not pointer.ignoring_snap
    held[0] = True
    pointer.tick()
    assert _spans(controls) == [(20.0, pytest.approx(41.3))]
    assert pointer.ignoring_snap
    held[0] = False
    pointer.tick()
    assert _spans(controls) == [(20.0, 40.0)]
    pointer.release()
    assert not pointer.ignoring_snap


def test_grid_button_opens_its_menu_on_either_click() -> None:
    geometry = _Geometry(StripHit(None, None, 0.2, target="grid"))
    geometry.grid_button_rect = lambda: (10, 20, 30, 40)
    opened: list[tuple] = []
    menu = lambda: ()  # noqa: E731
    pointer = TimelinePointer(
        geometry,
        _Actions(),
        _session(),
        grid_menu=menu,
        open_menu=lambda provider, button: opened.append((provider, button())),
    )
    assert pointer.press(12, 22) is True
    assert opened == [(menu, (10, 20, 30, 40))]
    assert pointer.open_button_menu(12, 22) is True
    assert opened == [(menu, (10, 20, 30, 40))] * 2
    geometry = _Geometry(StripHit(None, 5.0, 0.2))
    assert TimelinePointer(geometry, _Actions(), _session()).open_button_menu(0, 0) is False


# Song marker drags, through a real ``SongMarkerController``.

_BEATS = tuple(float(t) for t in range(120))


def _marker_drag_setup(
    hit: StripHit,
    times: list[float],
    *,
    beat_times: tuple[float, ...] = (),
    bar_times: tuple[float, ...] = (),
    snap: str = "off",
    bypassed=lambda: False,
    view: StripView | None = None,
):
    """A pointer over *times*' markers. Geometry maps ten pixels to a second."""
    from cleave.song_markers import SongMarker
    from cleave.viz.modal import ModalHost
    from cleave.viz.song_marker_controls import SongMarkerController
    from tests.support.viz import stub_playback_state

    actions = _Actions()
    _, session, *_ = _controls_session()
    session.timeline.placement_snap = snap
    if view is not None:
        session.timeline.strip_view = view
    session.song_markers.markers = [SongMarker(t) for t in times]
    notes: list[str] = []
    markers = SongMarkerController(
        session,
        ModalHost(),
        beat_times,
        bar_times,
        stub_playback_state(),
        120.0,
        on_notification=notes.append,
    )
    pointer = TimelinePointer(
        _Geometry(hit), actions, session, markers=markers, snap_bypassed=bypassed
    )
    return pointer, actions, session, markers, notes


def _controls_session():
    from tests.support.timeline import make_timeline_controls

    return make_timeline_controls()


@pytest.mark.parametrize("row", [None, 0])
def test_dragging_a_marker_moves_it_without_seeking(row: int | None) -> None:
    pointer, actions, session, _, notes = _marker_drag_setup(
        StripHit(row, 30.2, 0.4, marker_index=1), [0.0, 30.0, 60.0]
    )
    pointer.press(302, 0)
    assert ("marker", 1) in actions.calls
    pointer.motion(304, 0)
    assert session.song_markers.times[1] == 30.0
    pointer.motion(402, 0)
    # The marker keeps its place under the pointer, not its line.
    assert session.song_markers.times == pytest.approx([0.0, 40.0, 60.0])
    assert pointer.dragged_marker == 1
    assert pointer.marker_grabbable
    pointer.release()
    assert session.song_markers.times == pytest.approx([0.0, 40.0, 60.0])
    assert not [call for call in actions.calls if call[0] == "seek"]
    assert notes == ["Song marker moved 00:30.00 -> 00:40.00"]


def test_a_click_on_a_movable_marker_seeks_on_release() -> None:
    pointer, actions, _, _, notes = _marker_drag_setup(
        StripHit(None, 30.2, 0.4, marker_index=1), [0.0, 30.0]
    )
    pointer.press(302, 0)
    assert actions.calls == [("marker", 1)]
    pointer.release()
    assert actions.calls == [("marker", 1), ("seek", 30.0)]
    assert notes == []


def test_a_dragged_marker_snaps_to_the_grid_unless_bypassed() -> None:
    held = [False]
    pointer, _, session, _, _ = _marker_drag_setup(
        StripHit(None, 30.0, 0.4, marker_index=1),
        [0.0, 30.0],
        beat_times=_BEATS,
        bar_times=_BEATS[::4],
        snap="bar",
        bypassed=lambda: held[0],
    )
    pointer.press(300, 0)
    pointer.motion(413, 0)
    assert session.song_markers.times[1] == 40.0
    assert not pointer.ignoring_snap
    held[0] = True
    pointer.tick()
    assert session.song_markers.times[1] == pytest.approx(41.3)
    assert pointer.ignoring_snap
    held[0] = False
    pointer.tick()
    assert session.song_markers.times[1] == 40.0
    session.timeline.placement_snap = "beat"
    pointer.motion(413, 0)
    assert session.song_markers.times[1] == 41.0


def test_a_dragged_marker_stays_between_its_neighbours() -> None:
    pointer, _, session, _, _ = _marker_drag_setup(
        StripHit(None, 30.0, 0.4, marker_index=1), [0.0, 30.0, 40.0]
    )
    pointer.press(300, 0)
    pointer.motion(700, 0)
    assert session.song_markers.times == [0.0, 39.99, 40.0]
    pointer.motion(0, 0)
    assert session.song_markers.times == [0.0, 0.01, 40.0]


def test_a_snapped_marker_stops_on_the_last_grid_point_before_a_neighbour() -> None:
    pointer, _, session, _, _ = _marker_drag_setup(
        StripHit(None, 30.0, 0.4, marker_index=1),
        [0.0, 30.0, 40.0],
        beat_times=_BEATS,
        snap="beat",
    )
    pointer.press(300, 0)
    pointer.motion(700, 0)
    assert session.song_markers.times == [0.0, 39.0, 40.0]


def test_a_snapped_marker_with_no_grid_point_free_stays_put() -> None:
    pointer, _, session, _, _ = _marker_drag_setup(
        StripHit(None, 30.5, 0.4, marker_index=1),
        [30.0, 30.5, 31.0],
        beat_times=_BEATS,
        snap="beat",
    )
    pointer.press(305, 0)
    pointer.motion(309, 0)
    assert session.song_markers.times == [30.0, 30.5, 31.0]


def test_cancel_puts_a_dragged_marker_back() -> None:
    pointer, actions, session, markers, notes = _marker_drag_setup(
        StripHit(None, 30.0, 0.4, marker_index=1), [0.0, 30.0]
    )
    pointer.press(300, 0)
    pointer.motion(400, 0)
    # Esc goes to the controller; the held mouse then moves nothing.
    markers.cancel_drag()
    pointer.motion(450, 0)
    pointer.release()
    assert session.song_markers.times == [0.0, 30.0]
    assert notes == []
    pointer.press(300, 0)
    pointer.motion(400, 0)
    pointer.cancel()
    assert session.song_markers.times == [0.0, 30.0]
    assert not [call for call in actions.calls if call[0] == "seek"]


def test_a_marker_drag_ends_when_another_edit_changes_the_markers() -> None:
    pointer, _, session, markers, _ = _marker_drag_setup(
        StripHit(None, 30.0, 0.4, marker_index=1), [0.0, 30.0, 60.0]
    )
    pointer.press(300, 0)
    pointer.motion(400, 0)
    markers.confirm_delete(1)
    pointer.motion(450, 0)
    pointer.release()
    assert session.song_markers.times == [0.0, 60.0]
    # Both edits are steps: the delete, then the drag up to it.
    assert markers._history.undo() == "Delete song marker"
    assert session.song_markers.times == [0.0, 40.0, 60.0]
    assert markers._history.undo() == "Move song marker"
    assert session.song_markers.times == [0.0, 30.0, 60.0]


def test_a_marker_drag_is_one_undo_step_and_a_cancelled_one_is_none() -> None:
    pointer, _, session, markers, _ = _marker_drag_setup(
        StripHit(None, 30.0, 0.4, marker_index=1), [0.0, 30.0, 60.0]
    )
    history = markers._history
    pointer.press(300, 0)
    pointer.motion(400, 0)
    pointer.motion(450, 0)
    assert history.can_undo is False  # still pending
    pointer.release()
    pointer.press(450, 0)
    pointer.motion(500, 0)
    pointer.cancel()
    assert session.song_markers.times == [0.0, 45.0, 60.0]
    assert history.undo() == "Move song marker"
    assert session.song_markers.times == [0.0, 30.0, 60.0]
    assert history.can_undo is False


def test_a_take_started_mid_drag_keeps_its_own_step() -> None:
    pointer, _, session, markers, _ = _marker_drag_setup(
        StripHit(None, 30.0, 0.4, marker_index=1), [0.0, 30.0, 60.0]
    )
    history = markers._history
    pointer.press(300, 0)
    pointer.motion(400, 0)
    take = history.begin("Record take")
    pointer.motion(450, 0)
    pointer.release()
    assert history.holds(take)
    assert session.song_markers.times == [0.0, 40.0, 60.0]


def test_a_marker_dropped_mid_clip_drag_ends_the_drag_and_keeps_both_steps() -> None:
    pointer, controls, session, _ = _drag_setup(
        _ONE_CLIP, StripHit(0, 24.0, 0.2, clip_start=20.0)
    )
    history = controls.clip_editor.history
    pointer.press(240, 0)
    pointer.motion(340, 0)
    with history.recording("Drop song marker"):
        session.song_markers.times = [5.0]
    assert controls.clip_editor.dragging is False
    pointer.motion(440, 0)
    pointer.release()
    assert _spans(controls) == [(30.0, 40.0)]
    assert history.undo() == "Drop song marker"
    assert history.undo() == "Move clip"
    assert _spans(controls) == [(20.0, 30.0)]


@pytest.mark.parametrize("blocked", ["locked", "recording", "fixed"])
def test_a_marker_that_cannot_move_scrubs_from_the_ruler(blocked: str) -> None:
    index = 0 if blocked == "fixed" else 1
    times = [0.0, 30.0]
    pointer, actions, session, _, _ = _marker_drag_setup(
        StripHit(None, times[index], 0.4, marker_index=index), times
    )
    if blocked != "fixed":
        setattr(session.timeline, blocked, True)
    pointer.motion(300, 0)
    assert session.timeline.strip_hover_marker == index
    assert not pointer.marker_grabbable
    pointer.press(300, 0)
    assert pointer.scrubbing
    pointer.motion(400, 0)
    pointer.tick()
    assert session.song_markers.times == [0.0, 30.0]
    assert actions.calls[-1] == ("seek", 40.0)


def test_zoomed_drag_on_a_marker_in_a_gap_moves_it_and_does_not_pan() -> None:
    pointer, _, session, _, _ = _marker_drag_setup(
        StripHit(0, 50.0, 0.4, marker_index=1), [0.0, 50.0], view=_zoomed_view()
    )
    pointer.press(500, 0)
    pointer.motion(550, 0)
    assert not pointer.panning
    assert session.timeline.strip_view.start_sec == 40.0
    assert session.song_markers.times[1] == 55.0
    pointer.release()
    assert not session.timeline.strip_view.held


def test_a_clip_over_a_marker_hides_the_marker_hover() -> None:
    pointer, _, session, _, _ = _marker_drag_setup(
        StripHit(0, 30.0, 0.4, marker_index=1, clip_start=20.0), [0.0, 30.0]
    )
    pointer.motion(300, 0)
    assert session.timeline.strip_hover_marker is None
    assert not pointer.marker_grabbable


def _scrolling_view() -> StripView:
    view = StripView()
    view.place_rows(RowsExtent(viewport_h=60, content_h=174, row_h=20, row_gap=2))
    return view


def test_wheel_on_the_headers_or_with_ctrl_scrolls_the_rows() -> None:
    view = _scrolling_view()
    pointer = TimelinePointer(_Geometry(None), _Actions(), _session(view=view))
    pointer.wheel(50, 5, 0.0, -1.0)
    assert view.row_offset == 22 and not view.zoomed
    pointer.wheel(500, 5, 0.0, -1.0, ctrl=True)
    assert view.row_offset == 44 and not view.zoomed
    pointer.wheel(500, 5, 0.0, 1.0)
    assert view.row_offset == 44 and view.zoomed


def test_wheel_zooms_everywhere_while_every_row_is_in_view() -> None:
    for x, ctrl in ((50, False), (500, True)):
        view = StripView()
        pointer = TimelinePointer(_Geometry(None), _Actions(), _session(view=view))
        pointer.wheel(x, 5, 0.0, 1.0, ctrl=ctrl)
        assert view.zoomed and view.row_offset == 0


def test_rows_thumb_drag_follows_the_pointer_and_moves_nothing_else() -> None:
    view = _scrolling_view()
    actions = _Actions()
    pointer = TimelinePointer(
        _Geometry(StripHit(None, None, 0.2, target="rows_thumb")),
        actions,
        _session(view=view),
    )
    pointer.press(900, 10)
    assert pointer.rows_scrollbar_active and not pointer.scrollbar_active
    pointer.motion(950, 20)
    assert view.row_offset == 20
    pointer.motion(900, 500)
    assert view.row_offset == 114
    pointer.release()
    assert actions.calls == [] and not view.zoomed


def test_rows_track_press_jumps_there_then_drags() -> None:
    view = _scrolling_view()
    pointer = TimelinePointer(
        _Geometry(StripHit(None, None, 0.2, target="rows_track")),
        _Actions(),
        _session(view=view),
    )
    pointer.press(900, 40)
    assert view.row_offset == 40
    pointer.motion(900, 45)
    assert view.row_offset == 50


def test_hover_is_read_again_when_rows_scroll_under_a_still_pointer() -> None:
    session = _session(view=_scrolling_view())
    geometry = _Geometry(StripHit(0, None, 0.2, target="solo"))
    pointer = TimelinePointer(geometry, _Actions(), session)
    pointer.motion(50, 5)
    geometry.hit = StripHit(1, None, 0.2, target="solo")
    pointer.tick()
    assert session.timeline.strip_hover == ("solo", 0)
    geometry.composed_row_offset = 22
    pointer.tick()
    assert session.timeline.strip_hover == ("solo", 1)
