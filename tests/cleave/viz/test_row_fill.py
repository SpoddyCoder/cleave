"""Follow stem, Fill whole song, Clear row, and Fill all rows."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from cleave.timeline import empty_lane, whole_song_lane
from cleave.viz.commands import command_by_id, command_context
from cleave.viz.row_fill_controls import (
    follow_label,
    row_clips_text,
    whole_song_label,
)
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_spec import format_row_value
from cleave.viz.shell_strip import strip_follow_tooltip
from cleave.viz.timeline_context_menu import timeline_row_menu_entries
from tests.support.confirm import confirm
from tests.support.following_strip import (
    DURATION,
    MIDDLE,
    SLOT,
    SLOTS,
    A,
    B,
    C,
    D,
    FollowingStrip,
)
from tests.support.viz import choose_modal_option

ROW = SLOTS.index(SLOT)


def _own(strip: FollowingStrip) -> None:
    """Give the vocals clips that differ from the stem's."""
    strip.select(MIDDLE)
    strip.editor.delete_selected(SLOT)
    strip.said()


def _modal(strip: FollowingStrip):
    return strip.controls.modal_host.view_state()


def _fill_with(strip: FollowingStrip, fill: str) -> None:
    """Choose *fill* in the open Fill all rows dialog."""
    (row,) = _modal(strip).form_rows
    assert row.label == "fill with"
    strip.controls.modal_host.set_form_value(0, row.options.index(fill))


def _by_header(strip: FollowingStrip, command: str) -> None:
    assert command == "follow"
    x, y, w, h = strip.overlay.layout.header_button_rect(
        "follow", strip.overlay.layout.row_y(ROW)
    )
    left, top = strip.overlay.panel_rect[0], strip.overlay.layout.panel_y
    strip.now += 10.0
    strip.pointer.press(left + x + w / 2, top + y + h / 2)
    strip.pointer.release()


def _by_menu(strip: FollowingStrip, command: str) -> None:
    entries = timeline_row_menu_entries(strip.strip, strip.session, ROW)
    item = next(
        entry
        for entry in entries
        if getattr(entry, "id", None) == f"timeline.row.{command}"
    )
    assert item.enabled
    item.run()


def _by_page(strip: FollowingStrip, command: str) -> None:
    strip.controls.shell_focus.selected_id = f"timeline.row:{SLOT}"
    command_by_id(f"timeline.row.{command}").run(strip.controls)


_WAYS = pytest.mark.parametrize("press", (_by_header, _by_menu, _by_page))
_ROW_WAYS = pytest.mark.parametrize("press", (_by_menu, _by_page))
Press = Callable[[FollowingStrip, str], None]


@_WAYS
@pytest.mark.parametrize("mode", ("stack", "split"))
def test_follow_stem_keeps_a_following_rows_clips(press: Press, mode: str) -> None:
    strip = FollowingStrip(mode=mode)
    before, pictures, spans = strip.state(), strip.pictures(), strip.spans()
    press(strip, "follow")
    assert _modal(strip) is None
    assert not strip.layer.follow_stem
    assert strip.spans() == spans
    assert strip.pictures() == pictures
    assert strip.said() == "VIZ 3: Vocals now has its own clips"
    # They match the stem's, so nothing would be lost: no question on the way back.
    press(strip, "follow")
    assert _modal(strip) is None
    assert strip.layer.follow_stem
    assert strip.state() == before
    assert strip.said() == "VIZ 3: Vocals now follows its stem"


@_WAYS
def test_follow_stem_asks_before_your_own_clips_go(press: Press) -> None:
    strip = FollowingStrip()
    _own(strip)
    before = strip.state()
    press(strip, "follow")
    assert _modal(strip).message == "Replace 2 clips on VIZ 3: Vocals?"
    assert strip.state() == before
    confirm(strip.controls.modal_host)
    assert strip.layer.follow_stem
    assert SLOT not in strip.session.timeline.lanes
    strip.controls.undo()
    assert strip.state() == before


def test_follow_stem_does_not_ask_on_an_empty_row() -> None:
    strip = FollowingStrip()
    strip.controls.row_fill.prompt_clear(SLOT)
    confirm(strip.controls.modal_host)
    strip.strip.toggle_row_follow(ROW)
    assert _modal(strip) is None
    assert strip.layer.follow_stem


@_ROW_WAYS
def test_fill_whole_song_asks_before_any_clips_go(press: Press) -> None:
    strip = FollowingStrip()
    before = strip.state()
    assert whole_song_label(strip.controls.row_fill.state(SLOT)).endswith("\u2026")
    press(strip, "whole_song")
    assert _modal(strip).message == "Replace 3 clips on VIZ 3: Vocals?"
    assert strip.state() == before
    confirm(strip.controls.modal_host)
    assert not strip.layer.follow_stem
    assert strip.spans() == [(0.0, DURATION)]
    assert strip.said() == "VIZ 3: Vocals now has one clip for the whole song"
    # Already filled, so there is nothing to lose and nothing to undo.
    press(strip, "whole_song")
    assert _modal(strip) is None
    strip.controls.undo()
    assert strip.state() == before

    _own(strip)
    before = strip.state()
    press(strip, "whole_song")
    assert _modal(strip).message == "Replace 2 clips on VIZ 3: Vocals?"
    confirm(strip.controls.modal_host)
    assert strip.spans() == [(0.0, DURATION)]
    strip.controls.undo()
    assert strip.state() == before


@_ROW_WAYS
@pytest.mark.parametrize("own", (False, True))
def test_clear_row_always_asks(press: Press, own: bool) -> None:
    strip = FollowingStrip()
    if own:
        _own(strip)
    before = strip.state()
    press(strip, "clear")
    assert _modal(strip).message == f"Clear {2 if own else 3} clips from VIZ 3: Vocals?"
    assert strip.state() == before
    confirm(strip.controls.modal_host)
    assert strip.spans() == []
    assert not strip.layer.follow_stem
    assert strip.said() == "VIZ 3: Vocals now has no clips"
    strip.controls.undo()
    assert strip.state() == before
    strip.controls.redo()
    assert strip.spans() == []


def test_an_empty_row_has_nothing_to_clear() -> None:
    strip = FollowingStrip()
    strip.controls.row_fill.prompt_clear(SLOT)
    confirm(strip.controls.modal_host)
    strip.said()
    strip.controls.row_fill.prompt_clear(SLOT)
    assert _modal(strip) is None
    assert strip.said() == "VIZ 3: Vocals has no clips to clear"
    strip.controls.shell_focus.selected_id = f"timeline.row:{SLOT}"
    clear = command_by_id("timeline.row.clear")
    assert not clear.enabled(command_context(strip.controls))


def test_filling_keeps_the_preset_lists_order() -> None:
    strip = FollowingStrip(A, B, C, D)
    fill = strip.controls.row_fill
    fill.prompt_whole_song(SLOT)
    confirm(strip.controls.modal_host)
    assert strip.layer.preset_list == [A, B, C, D]
    assert [clip.preset for clip in strip.lane_clips()] == [A]
    fill.prompt_clear(SLOT)
    confirm(strip.controls.modal_host)
    assert strip.layer.preset_list == [A, B, C, D]
    fill.toggle_follow(SLOT)
    assert [clip.preset for clip in strip.lane_clips()] == [A, B, C]


def test_filling_drops_the_selection_of_clips_that_went() -> None:
    strip = FollowingStrip()
    strip.select(MIDDLE)
    strip.controls.row_fill.prompt_whole_song(SLOT)
    confirm(strip.controls.modal_host)
    assert strip.selection == set()


# --- every row


def _fill_all(strip: FollowingStrip, fill: str) -> None:
    strip.controls.prompt_fill_all_rows()
    _fill_with(strip, fill)
    choose_modal_option(strip.controls, "Fill all rows")


@pytest.mark.parametrize(
    ("fill", "message", "info"),
    [
        ("stems", "Every visualizer now follows its stem", "Replaces 2 of your own clips"),
        (
            "whole song",
            "Every visualizer now has one clip for the whole song",
            "Replaces 2 of your own clips",
        ),
        ("nothing", "Every visualizer now has no clips", "Removes 2 of your own clips"),
    ],
)
def test_fill_all_rows(fill: str, message: str, info: str) -> None:
    strip = FollowingStrip()
    _own(strip)
    before = strip.state()
    strip.controls.prompt_fill_all_rows()
    _fill_with(strip, fill)
    assert _modal(strip).form_info == info
    choose_modal_option(strip.controls, "Fill all rows")
    session = strip.session
    if fill == "stems":
        assert all(layer.follow_stem for layer in session.layers.values())
        assert session.timeline.lanes == {}
    else:
        assert not any(layer.follow_stem for layer in session.layers.values())
        spans = [] if fill == "nothing" else [(0.0, DURATION)]
        for slot in SLOTS:
            assert [(c.start, c.end) for c in strip.lane_clips(slot)] == spans
    assert strip.said() == message
    strip.controls.undo()
    assert strip.state() == before


@pytest.mark.parametrize("fill", ("stems", "whole song", "nothing"))
def test_filling_leaves_layers_off_and_says_so(fill: str) -> None:
    strip = FollowingStrip()
    strip.session.layers["layer_1"].enabled = False
    _fill_all(strip, fill)
    on = {slot: layer.enabled for slot, layer in strip.session.layers.items()}
    assert on == {"layer_1": False, "layer_2": True, "layer_3": True}
    assert ("; 1 visualizer still off" in strip.said()) is (fill != "nothing")
    strip.layer.enabled = False
    strip.controls.row_fill.prompt_whole_song(SLOT)
    if fill == "stems":
        confirm(strip.controls.modal_host)
    assert strip.said() == (
        "VIZ 3: Vocals now has one clip for the whole song, but is still off"
    )
    assert not strip.layer.enabled


def test_the_dialog_opens_on_the_last_choice_and_counts_only_your_own_clips() -> None:
    strip = FollowingStrip()
    strip.controls.prompt_fill_all_rows()
    assert _modal(strip).form_info == "Replaces none of your own clips"
    choose_modal_option(strip.controls, "Cancel")
    _fill_all(strip, "nothing")
    strip.controls.prompt_fill_all_rows()
    row = _modal(strip).form_rows[0]
    assert row.options[row.value] == "nothing"


# --- what refuses


def _every_command(strip: FollowingStrip) -> list[Callable[[], None]]:
    fill = strip.controls.row_fill
    return [
        lambda: strip.strip.toggle_row_follow(ROW),
        lambda: fill.prompt_whole_song(SLOT),
        lambda: fill.prompt_clear(SLOT),
        strip.controls.prompt_fill_all_rows,
    ]


@pytest.mark.parametrize("why", ("timeline", "layer", "take"))
def test_locks_and_a_take_refuse_every_command(why: str) -> None:
    strip = FollowingStrip()
    timeline = strip.session.timeline
    if why == "timeline":
        timeline.locked = True
        reason = "Unlock the timeline to change clips"
    elif why == "layer":
        strip.layer.locked = True
        reason = "Unlock visualizer 3 to change its clips"
    else:
        timeline.recording = True
        reason = "Stop recording to fill or clear rows"
    before = strip.state()
    for run in _every_command(strip):
        run()
        assert _modal(strip) is None
        assert strip.said() == reason
    assert strip.state() == before
    assert not strip.strip.strip_target_pressable("follow", ROW)
    entries = timeline_row_menu_entries(strip.strip, strip.session, ROW)
    fills = [e for e in entries if getattr(e, "id", "") in _FILL_IDS]
    assert len(fills) == 4
    assert all(not item.enabled and item.hint == reason for item in fills)


_FILL_IDS = {
    "timeline.row.follow",
    "timeline.row.whole_song",
    "timeline.row.clear",
    "timeline.fill_all_rows",
}


def test_another_layers_lock_holds_only_fill_all_rows() -> None:
    strip = FollowingStrip()
    strip.session.layers["layer_1"].locked = True
    assert strip.strip.strip_target_pressable("follow", ROW)
    strip.controls.prompt_fill_all_rows()
    assert strip.said() == "Unlock visualizer 1 to change its clips"


# --- words


def test_labels_end_in_an_ellipsis_only_when_they_ask() -> None:
    strip = FollowingStrip()
    state = strip.controls.row_fill.state
    assert follow_label(state(SLOT)) == "Keep as my own"
    assert whole_song_label(state(SLOT)) == "Fill whole song\u2026"
    strip.strip.toggle_row_follow(ROW)
    assert follow_label(state(SLOT)) == "Follow stem"
    assert whole_song_label(state(SLOT)) == "Fill whole song\u2026"
    _own(strip)
    assert follow_label(state(SLOT)) == "Follow stem\u2026"
    strip.controls.row_fill.prompt_whole_song(SLOT)
    confirm(strip.controls.modal_host)
    assert whole_song_label(state(SLOT)) == "Fill whole song"


def test_the_page_counts_the_rows_clips_and_says_where_they_come_from() -> None:
    strip = FollowingStrip()
    session = strip.session

    def text() -> str:
        return row_clips_text(session, SLOT, DURATION)

    assert text() == "3, from the vocals stem"
    view = strip.controls.build_view_state(paused=True)
    shown = RowDescriptor(RowKind.TIMELINE_ROW_CLIPS, slot=SLOT)
    assert format_row_value(view, shown) == text()
    _own(strip)
    assert text() == "2, your own"
    session.timeline.lanes[SLOT] = empty_lane()
    assert text() == "none"
    session.timeline.lanes[SLOT] = whole_song_lane()
    assert text() == "1, your own"
    strip.layer.follow_stem = True
    strip.layer.stem = "full_mix"
    assert text() == "1, from the full mix"
    session.signals = None
    assert text() == "1, as the song has no analysis"


def test_the_header_button_says_what_a_click_does() -> None:
    strip = FollowingStrip()
    state = strip.controls.row_fill.state

    def tip(stem: str = "vocals") -> str:
        return strip_follow_tooltip(state=state(SLOT), stem=stem)

    assert tip() == "Follows the vocals stem. Click to keep its clips as your own"
    strip.strip.toggle_row_follow(ROW)
    assert tip() == "Follow the vocals stem"
    assert tip("full_mix") == "Follow the full mix"
    strip.layer.locked = True
    assert tip() == "Unlock visualizer 3 to change its clips"
