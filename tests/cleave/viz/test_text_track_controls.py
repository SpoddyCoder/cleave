"""Adding, typing, styling, placing, timing, and removing text tracks, through
the controls the navigator, inspector, and preview use."""

from __future__ import annotations

import os
from dataclasses import replace
from unittest.mock import MagicMock

import pygame
import pytest
from imgui_bundle import imgui

from cleave.config_schema.persist import persisted_session_payload
from cleave.config_schema.render.overlays import parse_render_overlays_section
from cleave.placement import CardPlacement, Handle
from cleave.text_tracks import TextClip
from cleave.viz import imgui_theme, shell_inspector
from cleave.viz.card_placement import card_box_at_rest
from cleave.viz.commands import command_by_id, command_context
from cleave.viz.controls import TuningControls
from cleave.viz.drag_reorder import DRAG_TEXT
from cleave.viz.edit_history import OVERLAY_SCOPE
from cleave.viz.help_content import help_sections_for_stop, sections_for
from cleave.viz.inspector import build_inspector_rows
from cleave.viz.menu_bar import MenuBarState
from cleave.viz.navigator import (
    build_navigator,
    initial_expanded_ids,
    page_subtabs,
    page_tabs,
)
from cleave.viz.navigator_context_menu import navigator_node_menu_entries
from cleave.viz.overlay_items import text_track_key, text_track_label
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_sections import (
    OVERLAY_SECTION_KINDS,
    kinds_in_section,
    text_track_section,
)
from cleave.viz.row_spec import (
    apply_field_choice,
    apply_field_horizontal,
    apply_field_toggle_enabled,
    format_row_value,
    row_spec,
    section_lock_blocks_mutation,
)
from cleave.viz.shell_context import ShellContext, ShellFrame
from cleave.viz.shell_focus import CycleStop, ShellRegion
from cleave.viz.shell_host import draw_shell_frame
from cleave.viz.shell_navigator import NavigatorPanel
from cleave.viz.shell_widgets import RowDrag
from tests.support.overlay_cards import text_track
from tests.support.viz import keydown, make_controls

ONE = TextClip(1.0, 3.0, "one")
TWO = TextClip(3.0, 5.0, "two two")
FAR = TextClip(20.0, 25.0, "far")
WIDE = 16 / 9


@pytest.fixture
def controls() -> TuningControls:
    made = make_controls(("layer_1",))
    made.session.overlays.opening_card.enabled = False
    made.session.overlays.closing_card.enabled = False
    return made


def _tracks(controls: TuningControls):
    return controls.session.overlays.text_tracks


def _ids(controls: TuningControls) -> list[str]:
    return [track.id for track in _tracks(controls)]


def _open(controls: TuningControls, track_id: str = "text_1") -> RowDescriptor:
    controls.navigator.select(f"overlay.{text_track_key(track_id)}")
    return RowDescriptor(RowKind.TEXT_TRACK_HEADER, card=text_track_key(track_id))


def _row(kind: RowKind, track_id: str = "text_1") -> RowDescriptor:
    return RowDescriptor(kind, card=text_track_key(track_id))


def _seek(controls: TuningControls, t_sec: float) -> None:
    controls.playback.player.seek(t_sec)
    controls.overlays.text_tracks.tick()


def _type(controls: TuningControls, words: str) -> None:
    """Replace the open dialog's text and confirm it."""
    controls.modal_host._text_state.draft = words
    controls.modal_host.activate_text_button(0)


def _view(controls: TuningControls):
    return controls.build_view_state(paused=True)


def _kinds(controls: TuningControls) -> list[RowKind]:
    rows = build_inspector_rows(_view(controls), controls.shell_focus.selected_id)
    return [row.descriptor.kind for row in rows if row.descriptor is not None]


def _confirm(controls: TuningControls) -> None:
    """Answer the open question with its action, not Cancel."""
    host = controls.modal_host
    assert host.active
    host.handle_keydown(keydown(pygame.K_LEFT))
    host.handle_keydown(keydown(pygame.K_RETURN))
    assert not host.active


def _menu(controls: TuningControls, node_id: str):
    entries = navigator_node_menu_entries(controls, node_id, lambda _id: None)
    return {entry.id: entry for entry in entries if hasattr(entry, "id")}


# --- adding and typing


def test_add_text_puts_a_clip_at_the_playhead_ready_for_typing(controls) -> None:
    controls.navigator.select("overlay")
    _seek(controls, 12.0)
    command_by_id("overlay.add_text").run(controls)
    (track,) = _tracks(controls)
    (clip,) = track.clips
    assert (clip.start, clip.end) == (12.0, 17.0)
    assert (track.placement.anchor, track.placement.x) == ("centre", 0.5)
    assert controls.shell_focus.selected_id == f"overlay.{text_track_key(track.id)}"
    assert controls.shell_focus.inspector_cursor.kind is RowKind.TEXT_CLIP_TEXT
    state = controls.modal_host._text_state
    # The placeholder is selected, so typing replaces it.
    assert (state.anchor_index, state.caret_index) == (0, len(state.draft))
    _type(controls, "Hello\tthere\nyou")
    assert _tracks(controls)[0].clips[0].text == "Hello there\nyou"
    assert controls.edit_history.undo_label == "Edit text"
    controls.undo()
    controls.undo()
    assert _tracks(controls) == []
    assert controls.shell_focus.selected_id == "overlay"


def test_text_added_near_the_end_keeps_its_length(controls) -> None:
    _seek(controls, 119.95)
    controls.overlays.text_tracks.add()
    (clip,) = _tracks(controls)[0].clips
    assert (clip.start, clip.end) == (115.0, 120.0)


def test_blank_words_are_refused(controls) -> None:
    controls.overlays.text_tracks.add()
    _type(controls, "  \n")
    assert controls.modal_host.active
    assert _tracks(controls)[0].clips[0].text == "Text"


def test_new_text_goes_last_with_a_name_and_id_of_its_own(controls) -> None:
    tracks = controls.overlays.text_tracks
    for _ in range(3):
        tracks.add()
        controls.modal_host.dismiss()
    assert [t.name for t in _tracks(controls)] == ["Text 1", "Text 2", "Text 3"]
    tracks.delete("text_3")
    tracks.add()
    # Undo can bring text_3 back, so its id is not used again.
    assert _ids(controls) == ["text_1", "text_2", "text_4"]
    controls.undo()
    controls.undo()
    assert _ids(controls) == ["text_1", "text_2", "text_3"]


def test_deleting_text_closes_the_gap_in_the_numbers(controls) -> None:
    def named() -> list[tuple[str, str]]:
        return [(track.id, track.name) for track in _tracks(controls)]

    tracks = controls.overlays.text_tracks
    for _ in range(4):
        tracks.add()
        controls.modal_host.dismiss()
    tracks.rename("text_3", "Chorus")
    before = named()
    tracks.delete("text_2")
    one_gone = [("text_1", "Text 1"), ("text_3", "Chorus"), ("text_4", "Text 3")]
    assert named() == one_gone
    tracks.delete("text_1")
    both_gone = [("text_3", "Chorus"), ("text_4", "Text 2")]
    assert named() == both_gone
    controls.undo()
    assert named() == one_gone
    controls.undo()
    assert named() == before
    controls.redo()
    assert named() == one_gone
    controls.redo()
    assert named() == both_gone
    # A name the user typed has no number to close up after.
    tracks.delete("text_3")
    assert named() == [("text_4", "Text 2")]


def test_a_label_survives_a_save(controls) -> None:
    _seek(controls, 1 / 3)
    controls.overlays.text_tracks.add()
    _type(controls, "Line one\nLine two")
    controls.overlays.text_tracks.track("text_1").set_x(0.123)
    controls.overlays.text_tracks.track("text_1").set_opacity(35)
    controls.overlays.text_tracks.track("text_1").set_align("right")
    payload = persisted_session_payload(controls.cfg, controls.session)
    saved = parse_render_overlays_section(payload["render"]["overlays"])
    assert saved.text_tracks == tuple(_tracks(controls))


# --- the clip the page is about


def test_the_current_clip_is_selected_then_at_the_playhead_then_nearest(controls) -> None:
    _tracks(controls).append(text_track(ONE, TWO, FAR))
    track = controls.overlays.text_tracks.track("text_1")
    for t_sec, expected in ((0.0, ONE), (3.0, TWO), (10.0, TWO), (18.0, FAR)):
        _seek(controls, t_sec)
        assert track.clip() == expected
    _seek(controls, 10.0)
    controls.session.overlays.selected_text_clip = ("text_1", ONE.start)
    assert track.clip() == ONE
    # Still in a gap: kept. Onto another clip: let go.
    _seek(controls, 10.5)
    assert track.clip() == ONE
    _seek(controls, 4.0)
    assert track.clip() == TWO
    assert controls.session.overlays.selected_text_clip is None


def test_an_edited_clip_stays_the_current_one(controls) -> None:
    _tracks(controls).append(text_track(ONE, FAR))
    _seek(controls, 19.0)
    track = controls.overlays.text_tracks.track("text_1")
    track.trim_to("start", 24.0)
    assert track.clip() == TextClip(24.0, 25.0, "far")
    controls.undo()
    assert track.clip() == FAR


def test_start_and_end_step_type_and_stop_at_their_neighbours(controls) -> None:
    _tracks(controls).append(text_track(ONE, TWO, FAR))
    _seek(controls, 4.0)
    start, end = _row(RowKind.TEXT_CLIP_START), _row(RowKind.TEXT_CLIP_END)
    apply_field_horizontal(controls, end, True, False)
    clip = _tracks(controls)[0].clips[1]
    assert clip.end > 5.0
    apply_field_horizontal(controls, start, False, False)
    assert _tracks(controls)[0].clips[1].start == 3.0
    entry = row_spec(RowKind.TEXT_CLIP_END).numeric
    assert entry.limits(controls, end) == (pytest.approx(3.1), 20.0)
    entry.write(controls, end, 60.0)
    assert _tracks(controls)[0].clips[1].end == 20.0
    # Close together, so one step.
    assert controls.edit_history.undo_label == "Trim text clip"
    controls.undo()
    assert _tracks(controls)[0].clips == (ONE, TWO, FAR)


# --- the page


def test_the_page_groups_run_in_order_and_share_the_cards_rows(controls) -> None:
    _tracks(controls).append(text_track(ONE))
    _open(controls)
    headings = [kind for kind in _kinds(controls) if kind.name.endswith("_HEADER")]
    assert [row_spec(kind).panel_label for kind in headings] == [
        "General",
        "Clip",
        "Placement",
        "Text wrapping",
        "Animation",
        "Text",
        "Background",
        "Border",
    ]
    kinds = _kinds(controls)
    assert RowKind.OVERLAY_CARD_TIME not in kinds
    assert RowKind.OVERLAY_CARD_ANIMATION_SLIDE_DIRECTION not in kinds
    controls.overlays.text_tracks.track("text_1").step_animation_type(delta=1)
    assert RowKind.OVERLAY_CARD_ANIMATION_SLIDE_DIRECTION in _kinds(controls)
    _tracks(controls)[0] = replace(_tracks(controls)[0], clips=())
    assert RowKind.TEXT_CLIP_TEXT not in _kinds(controls)


def test_every_value_row_shows_steps_and_styles_the_track(controls) -> None:
    _tracks(controls).append(text_track(ONE, animation_type="slide"))
    _open(controls)
    for kind in _kinds(controls):
        spec, desc = row_spec(kind), _row(kind)
        if spec.format_value is None:
            continue
        before = format_row_value(_view(controls), desc)
        if spec.apply_horizontal is None:
            continue
        if kind is RowKind.OVERLAY_CARD_WRAP_WIDTH:
            controls.overlays.text_tracks.track("text_1").set_wrap(True)
            before = format_row_value(_view(controls), desc)
        for forward in (True, False):
            apply_field_horizontal(controls, desc, forward, False)
            if format_row_value(_view(controls), desc) != before:
                break
        assert format_row_value(_view(controls), desc) != before, kind


def test_align_and_colours_reach_the_track(controls) -> None:
    _tracks(controls).append(text_track(ONE))
    apply_field_choice(controls, _row(RowKind.TEXT_TRACK_ALIGN), 1)
    assert _tracks(controls)[0].text.align == "right"
    target = row_spec(RowKind.OVERLAY_CARD_BORDER_COLOUR).colour_target(
        controls, _row(RowKind.OVERLAY_CARD_BORDER_COLOUR)
    )
    target.apply((1, 2, 3))
    assert _tracks(controls)[0].background.border.colour == (1, 2, 3)


def test_help_for_a_text_never_calls_it_a_card() -> None:
    section = text_track_section("text_track:text_1", has_clips=True)
    for kind in kinds_in_section(section):
        lines: list[str] = []
        for part in sections_for(kind, text_track=True):
            lines.append(part.title)
            lines.extend(getattr(part, "lines", ()))
        if kind is not RowKind.TEXT_TRACK_HEADER:
            assert "card" not in " ".join(lines).lower(), kind


def test_help_follows_the_selected_text(controls) -> None:
    _tracks(controls).append(text_track(ONE))
    _open(controls)
    sections = help_sections_for_stop(
        CycleStop.NAVIGATOR, controls.focus_descriptor, shell_focus=controls.shell_focus
    )
    assert sections[0].title == "Text"


# --- navigator


def test_each_track_is_a_row_under_the_cards_with_a_switch(controls) -> None:
    _tracks(controls).extend(
        [replace(text_track(ONE), name="A > B##c"), text_track(ONE, track_id="b")]
    )
    rows = [n for n in build_navigator(controls.session, {"overlay"}) if n.depth]
    assert [(row.label, row.depth) for row in rows] == [
        ("Opening Card", 1),
        ("Closing Card", 1),
        ("A - B# #c", 1),
        ("Lyrics", 1),
    ]
    assert rows[2].draggable and not rows[2].drag_blocked
    closed = {n.id: n for n in build_navigator(controls.session, ())}["overlay"]
    assert closed.label_value == "2 on"
    controls.session.overlays.opening_card.enabled = False
    controls.session.overlays.closing_card.enabled = False
    assert "overlay" in initial_expanded_ids(controls.session)
    controls.navigator.select(rows[2].id)
    assert controls.navigator.handle_hotkey(keydown(pygame.K_e))
    assert not _tracks(controls)[0].enabled
    assert controls.edit_history.undo_label is None


def test_texts_have_their_own_tabs_under_a_lit_text_tab(controls) -> None:
    _tracks(controls).extend(
        [
            replace(text_track(ONE), name="A very long name indeed, too long"),
            text_track(ONE, track_id="b"),
        ]
    )
    session = controls.session
    tabs = page_tabs(session, "overlay.text_track:b")
    assert [tab.label for tab in tabs] == ["Main", "Opening", "Closing", "Text"]
    assert [tab.label for tab in tabs if tab.active] == ["Text"]
    subtabs = page_subtabs(session, "overlay.text_track:b")
    assert [tab.label for tab in subtabs] == ["A very long name indeed…", "Lyrics"]
    assert [tab.label for tab in subtabs if tab.active] == ["Lyrics"]
    # From any other page, Text opens the first one.
    assert page_tabs(session, "overlay")[-1].page_id == "overlay.text_track:text_1"
    assert not page_tabs(session, "overlay")[-1].active
    assert page_subtabs(session, "overlay") == ()
    assert page_subtabs(session, "overlay.opening_card") == ()


def test_overlays_own_page_has_a_text_heading_over_the_add_button(controls) -> None:
    rows = build_inspector_rows(_view(controls), "overlay")
    heading, button = rows[-2:]
    assert heading.is_heading
    assert heading.descriptor.kind is RowKind.OVERLAYS_TEXT_HEADER
    assert button.command_ids == ("overlay.add_text",)


@pytest.mark.parametrize("locked", [False, True])
def test_the_title_adds_text_from_every_overlay_page(
    controls, monkeypatch: pytest.MonkeyPatch, locked: bool
) -> None:
    from tests.cleave.viz.test_shell_mouse import _host

    _tracks(controls).append(text_track(ONE))
    controls.session.overlays.locked = locked
    real = shell_inspector.draw_inspector_title
    seen: list[list[str]] = []
    press = False

    def draw(*args, **kwargs):
        seen.append([button.id for button in args[3]])
        drawn = real(*args, **kwargs)
        return "overlay.add_text" if press else drawn

    monkeypatch.setattr(shell_inspector, "draw_inspector_title", draw)
    # The bold face the host loads goes with its context.
    monkeypatch.setattr(imgui_theme, "_heading_font", None)
    with _host() as host:
        host.context.controls = controls
        host.imgui.display_size = (1280, 720)

        def frame() -> None:
            draw_shell_frame(host, MenuBarState(), command_context(controls), 1 / 60)

        for page_id in ("layout", "post_fx.bloom"):
            controls.navigator.select(page_id)
            frame()
            assert "overlay.add_text" not in seen[-1]
        for page_id in ("overlay", "overlay.opening_card", "overlay.text_track:text_1"):
            controls.navigator.select(page_id)
            frame()
            assert seen[-1][0] == "overlay.add_text"
        press = True
        frame()
    assert len(_tracks(controls)) == (1 if locked else 2)


def test_a_blank_name_still_has_a_label() -> None:
    assert text_track_label(replace(text_track(), name="")) == "Text"


def test_the_overlay_menu_adds_text_and_a_texts_menu_edits_it(controls) -> None:
    assert _menu(controls, "overlay")["navigator.text.add"].enabled
    _tracks(controls).append(text_track(ONE))
    header = _open(controls)
    items = _menu(controls, controls.shell_focus.selected_id)
    assert [item for item in items if not item.startswith("navigator.toggle")] == [
        "navigator.placement_grid",
        "navigator.text.rename",
        "navigator.text.duplicate",
        "navigator.text.move_up",
        "navigator.text.move_down",
        "navigator.text.delete",
    ]
    items["navigator.text.rename"].run()
    _type(controls, " Verse\n one ")
    assert _tracks(controls)[0].name == "Verse one"
    items["navigator.text.duplicate"].run()
    original, copy = _tracks(controls)
    assert copy.name == "Verse one 2"
    assert copy.id != original.id
    assert replace(copy, id=original.id, name=original.name) == original
    assert controls.shell_focus.selected_id == f"overlay.{text_track_key(copy.id)}"
    assert header.card == text_track_key(original.id)


def test_delete_moves_to_the_nearest_text_and_then_overlay(controls) -> None:
    _tracks(controls).extend(text_track(ONE, track_id=name) for name in "abc")
    _open(controls, "c")
    controls.navigator.handle_hotkey(keydown(pygame.K_DELETE))
    _confirm(controls)
    assert controls.shell_focus.selected_id == "overlay.text_track:b"
    # Deleting another one leaves the open page alone.
    controls.overlays.text_tracks.delete("a")
    assert controls.shell_focus.selected_id == "overlay.text_track:b"
    controls.overlays.text_tracks.delete("b")
    assert controls.shell_focus.selected_id == "overlay"
    assert controls.shell_focus.region is ShellRegion.NAVIGATOR


def test_a_texts_page_ends_with_a_delete_button(controls) -> None:
    _tracks(controls).extend(text_track(ONE, track_id=name) for name in "ab")
    _open(controls, "b")
    controls.navigator.activate()
    rows = build_inspector_rows(_view(controls), controls.shell_focus.selected_id)
    assert rows[-1].command_ids == ("overlay.delete_text",)
    delete = command_by_id("overlay.delete_text")
    controls.session.overlays.locked = True
    delete.run(controls)
    assert _ids(controls) == ["a", "b"]
    controls.session.overlays.locked = False
    delete.run(controls)
    assert _ids(controls) == ["a", "b"]
    controls.modal_host.dismiss()
    assert _ids(controls) == ["a", "b"]
    delete.run(controls)
    _confirm(controls)
    assert _ids(controls) == ["a"]
    assert controls.shell_focus.selected_id == "overlay.text_track:a"
    controls.undo()
    assert _ids(controls) == ["a", "b"]
    # Off a text's page there is nothing to delete.
    controls.navigator.select("overlay")
    delete.run(controls)
    assert not controls.modal_host.active


def test_the_menu_and_the_delete_key_ask_too(controls) -> None:
    _tracks(controls).append(text_track(ONE))
    _open(controls)
    page_id = controls.shell_focus.selected_id
    for ask in (
        _menu(controls, page_id)["navigator.text.delete"].run,
        lambda: controls.navigator.handle_hotkey(keydown(pygame.K_DELETE)),
    ):
        ask()
        assert controls.modal_host.active
        controls.modal_host.dismiss()
        assert _ids(controls) == ["text_1"]


def test_delete_on_a_settings_row_keeps_the_text(controls) -> None:
    _tracks(controls).append(text_track(ONE))
    _open(controls)
    controls.navigator.activate()
    assert controls.shell_focus.region is ShellRegion.INSPECTOR
    controls.inspector.handle_hotkey(keydown(pygame.K_DELETE))
    assert _ids(controls) == ["text_1"]


def test_deleting_the_last_thing_on_ends_the_preview(controls) -> None:
    _tracks(controls).append(text_track(ONE))
    controls.overlays.enter_preview()
    controls.session.overlays.opening_card.enabled = True
    controls.overlays.opening_card.set_enabled(False)
    assert controls.session.overlay_preview
    controls.overlays.text_tracks.delete("text_1")
    assert not controls.session.overlay_preview


def test_a_drag_reorders_as_one_step_and_esc_puts_it_back(controls) -> None:
    _tracks(controls).extend(text_track(ONE, track_id=name) for name in "abc")
    tracks = controls.overlays.text_tracks
    tracks.enter_move_mode("a")
    tracks.move_to("a", 1)
    tracks.move_to("a", 2)
    assert _ids(controls) == ["b", "c", "a"]
    assert controls.handle_move_mode_keydown(keydown(pygame.K_ESCAPE))
    assert _ids(controls) == ["a", "b", "c"]
    assert not controls.edit_history.can_undo
    _open(controls, "a")
    controls.navigator.handle_hotkey(keydown(pygame.K_m))
    for key in (pygame.K_DOWN, pygame.K_DOWN, pygame.K_m):
        assert controls.handle_move_mode_keydown(keydown(key))
    assert _ids(controls) == ["b", "c", "a"]
    controls.undo()
    assert _ids(controls) == ["a", "b", "c"]
    controls.redo()
    assert _ids(controls) == ["b", "c", "a"]


# --- preview


def test_the_open_text_has_a_box_measured_from_its_current_clip(controls) -> None:
    _tracks(controls).append(text_track(ONE, TWO))
    _open(controls)
    target = controls.placement.target()
    assert target.noun == "text"
    short = target.box()
    _seek(controls, 4.0)
    long = controls.placement.target().box()
    assert long.width > short.width
    # Anchored at its middle, so both lines keep one centre.
    assert long.x == pytest.approx(short.x)
    _tracks(controls)[0] = replace(_tracks(controls)[0], enabled=False)
    assert controls.placement.target() is None
    _tracks(controls)[0] = replace(_tracks(controls)[0], enabled=True, clips=())
    assert controls.placement.target() is None


def test_drag_nudge_and_grid_place_the_track(controls) -> None:
    _tracks(controls).append(text_track(ONE))
    _open(controls)
    start = _tracks(controls)[0].placement
    before = controls.placement.target().box()
    assert controls.placement.begin_drag(None)
    controls.placement.drag_by(0.0, -0.2, frame_aspect=WIDE, near=None)
    controls.placement.end_drag()
    after = controls.placement.target().box()
    assert after.y == pytest.approx(before.y - 0.2, abs=2e-4)
    assert controls.edit_history.undo_label == "Move text"
    controls.undo()
    assert _tracks(controls)[0].placement == start
    assert controls.placement.begin_drag(Handle(1, 0))
    controls.placement.drag_by(0.1, 0.0, frame_aspect=WIDE, near=None)
    assert _tracks(controls)[0].placement.wrap
    controls.placement.cancel_drag()
    assert _tracks(controls)[0].placement == start
    controls.placement.nudge(0.01, 0.0)
    apply_field_horizontal(controls, _row(RowKind.OVERLAY_CARD_X), True, False)
    controls.undo()
    # The arrow keys and the page's own x are one run.
    assert _tracks(controls)[0].placement == start
    controls.placement.pick_spot("top-left")
    controls.placement.end_pick()
    assert _tracks(controls)[0].placement.anchor == "top-left"


def test_cards_and_text_line_up_with_each_other(controls) -> None:
    controls.session.overlays.opening_card.enabled = True
    controls.session.overlays.opening_card.placement = CardPlacement("centre", 0.4, 0.3)
    _tracks(controls).append(text_track(ONE))
    _open(controls)
    card = card_box_at_rest(controls.session, "opening_card")
    card_left = card.x - card.width / 2
    text = controls.placement.target().box()
    to_line_up = card_left - (text.x - text.width / 2)
    controls.placement.begin_drag(None)
    controls.placement.drag_by(
        to_line_up + 0.003, 0.0, frame_aspect=WIDE, near=(0.004, 0.004)
    )
    text = controls.placement.target().box()
    assert text.x - text.width / 2 == pytest.approx(card_left, abs=2e-4)


def test_the_open_text_is_held_until_playback_runs_through_it(controls) -> None:
    _tracks(controls).append(text_track(ONE, FAR))
    _open(controls)
    held = "text_track:text_1"
    for t_sec, playing in ((0.0, held), (2.0, None), (10.0, held), (22.0, None)):
        _seek(controls, t_sec)
        assert controls.placement.held_item(paused=False) == playing
        assert controls.placement.held_item(paused=True) == held
    controls.placement.begin_drag(None)
    assert controls.placement.held_item(paused=False) == held
    controls.placement.end_drag()
    controls.navigator.select("overlay")
    assert controls.placement.held_item(paused=True) is None


# --- undo


def test_style_is_not_undone_and_does_not_stop_undo(controls) -> None:
    _tracks(controls).append(text_track(ONE))
    track = controls.overlays.text_tracks.track("text_1")
    track.set_y(0.2)
    track.set_body_font_size(77)
    controls.overlays.text_tracks.rename("text_1", "Chorus")
    assert controls.edit_history.undo_scopes == {OVERLAY_SCOPE}
    controls.undo()
    (after,) = _tracks(controls)
    assert after.placement == text_track().placement
    assert (after.text.font_size, after.name) == (77, "Chorus")


def test_a_deleted_track_comes_back_with_its_style(controls) -> None:
    _tracks(controls).append(text_track(ONE))
    tracks = controls.overlays.text_tracks
    tracks.track("text_1").set_body_font_size(77)
    tracks.delete("text_1")
    controls.undo()
    assert _tracks(controls)[0].text.font_size == 77
    # Styled since, then taken away by Redo: the later look is kept.
    tracks.track("text_1").set_body_font_size(55)
    controls.redo()
    assert _tracks(controls) == []
    controls.undo()
    assert _tracks(controls)[0].text.font_size == 55


def test_a_style_set_after_add_survives_undo_and_redo(controls) -> None:
    controls.overlays.text_tracks.add()
    controls.modal_host.dismiss()
    controls.overlays.text_tracks.track("text_1").set_border_width(9)
    controls.undo()
    controls.redo()
    assert _tracks(controls)[0].background.border.width == 9


def test_a_row_that_outlives_its_track_does_nothing(controls) -> None:
    gone = _row(RowKind.OVERLAY_CARD_X, "gone")
    apply_field_horizontal(controls, gone, True, False)
    assert format_row_value(_view(controls), gone)
    assert _tracks(controls) == []


# --- lock


def test_the_overlay_lock_blocks_all_of_it(controls) -> None:
    _tracks(controls).extend([text_track(ONE), text_track(ONE, track_id="b")])
    header = _open(controls)
    controls.overlays.text_tracks.track("text_1").set_y(0.3)
    controls.session.overlays.locked = True
    before = list(_tracks(controls))
    tracks = controls.overlays.text_tracks
    add = command_by_id("overlay.add_text")
    assert not add.enabled(command_context(controls))
    assert add.locked(command_context(controls))
    for edit in (
        lambda: add.run(controls),
        tracks.add,
        lambda: tracks.duplicate("b"),
        lambda: tracks.delete("b"),
        lambda: tracks.prompt_delete("b"),
        lambda: tracks.move_to("b", 0),
        lambda: tracks.rename("b", "x"),
        lambda: tracks.prompt_rename("b"),
        lambda: tracks.prompt_clip_text("b"),
        lambda: tracks.enter_move_mode("b"),
        lambda: apply_field_toggle_enabled(controls, header),
        lambda: controls.placement.nudge(0.1, 0.0),
        controls.undo,
    ):
        edit()
        assert _tracks(controls) == before
        assert not controls.modal_host.active
        assert tracks.move_mode_track is None
    assert not controls.placement.begin_drag(None)
    for kind in _kinds(controls):
        assert kind in OVERLAY_SECTION_KINDS or kind is RowKind.PAGE_GENERAL_HEADER
        if not kind.name.endswith("_HEADER"):
            assert section_lock_blocks_mutation(controls.session, _row(kind)), kind
    items = _menu(controls, controls.shell_focus.selected_id)
    assert not any(item.enabled for name, item in items.items() if ".text." in name)
    rows = build_navigator(controls.session, {"overlay"})
    texts = [row for row in rows if "text_track:" in row.id]
    assert texts and all(row.draggable and row.drag_blocked for row in texts)


# --- drawn


def test_dragging_a_texts_row_moves_it_among_the_texts_only(
    controls, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A bold face an earlier test loaded belongs to a context that is gone.
    monkeypatch.setattr(imgui_theme, "_heading_font", None)
    _tracks(controls).extend(text_track(ONE, track_id=name) for name in "abc")
    _open(controls, "a")
    context = ShellContext(controls, MenuBarState(), MagicMock(modal_active=False))
    row_drag = RowDrag(context)
    panel = NavigatorPanel(context, row_drag)
    handle_x: list[float] = []
    draw_handle = row_drag.draw_handle

    def record_handle(item_id: str, x: float, *args, **kwargs) -> bool:
        if item_id.startswith(f"##drag-{DRAG_TEXT}"):
            handle_x.append(x)
        return draw_handle(item_id, x, *args, **kwargs)

    row_drag.draw_handle = record_handle

    imgui_context = imgui.create_context()
    try:
        io = imgui.get_io()
        io.set_ini_filename(os.devnull)
        io.display_size = imgui.ImVec2(400.0, 900.0)
        io.backend_flags = int(io.backend_flags) | int(
            imgui.BackendFlags_.renderer_has_textures
        )

        def frame() -> None:
            view = _view(controls)
            nodes = controls.navigator.rows()
            imgui.new_frame()
            imgui.set_next_window_pos(imgui.ImVec2(0.0, 0.0))
            imgui.set_next_window_size(imgui.ImVec2(400.0, 900.0))
            imgui.begin("navigator", None, imgui.WindowFlags_.no_title_bar)
            panel.draw(ShellFrame(view, tuple(nodes), command_context(controls)))
            imgui.end()
            imgui.render()

        def middle(node_id: str) -> tuple[float, float]:
            _x, y, _width, height = panel.row_rects[node_id]
            # Past the row's middle, where a drag takes its place.
            return handle_x[-1] + 4.0, y + height * 0.7

        frame()
        frame()
        start, end = middle("overlay.text_track:a"), middle("overlay.text_track:c")
        above = middle("overlay.opening_card")
        io.add_mouse_pos_event(*start)
        frame()
        io.add_mouse_button_event(0, True)
        frame()
        for x, y in ((start[0], (start[1] + end[1]) / 2), end, end):
            io.add_mouse_pos_event(x, y)
            frame()
        assert _ids(controls) == ["b", "c", "a"]
        for _ in range(2):
            io.add_mouse_pos_event(*above)
            frame()
        assert _ids(controls) == ["a", "b", "c"]
        for _ in range(2):
            io.add_mouse_pos_event(*end)
            frame()
        io.add_mouse_button_event(0, False)
        frame()
        frame()
    finally:
        imgui.destroy_context(imgui_context)
    assert _ids(controls) == ["b", "c", "a"]
    assert controls.overlays.text_tracks.move_mode_track is None
    controls.undo()
    assert _ids(controls) == ["a", "b", "c"]
