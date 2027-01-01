"""Adding, typing, styling, placing, timing, and removing text layers, through
the controls the navigator, inspector, and preview use."""

from __future__ import annotations

import os
from dataclasses import replace
from unittest.mock import MagicMock

import pygame
import pytest
from imgui_bundle import imgui

from cleave.config_schema.persist import persisted_session_payload
from cleave.config_schema.descriptors import ParseCtx
from cleave.config_schema.layers import parse_layers_section
from cleave.config_schema.text_layers import new_text_look
from cleave.layer_order import POST_FX_LINE, text_layer_key
from cleave.placement import CardPlacement, Handle
from cleave.viz import imgui_theme
from cleave.viz.choice_list import ChoiceListState
from cleave.viz.commands import command_by_id, command_context
from cleave.viz.controls import TuningControls
from cleave.viz.drag_reorder import DRAG_LAYER
from cleave.viz.edit_history import TIMELINE_SCOPE, text_layer_scope
from cleave.viz.help_content import help_sections_for_stop, sections_for
from cleave.viz.inspector import build_inspector_rows
from cleave.viz.inspector_controls import run_inspector_command
from cleave.viz.menu_bar import MenuBarState
from cleave.viz.modal_layout import text_blocks
from cleave.viz.navigator import (
    build_navigator,
    page_toggles,
    parent_id_of,
    row_node_id,
    text_key_of,
)
from cleave.viz.navigator_context_menu import navigator_node_menu_entries
from cleave.viz.numeric_entry import begin_numeric_entry
from cleave.viz.row_present_renderers import row_value_color_for
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_sections import TEXT_LAYER_SECTION_KINDS
from cleave.viz.row_spec import (
    apply_field_choice,
    apply_field_horizontal,
    apply_field_toggle_enabled,
    format_row_value,
    row_label,
    row_spec,
    section_lock_blocks_mutation,
)
from cleave.viz.shell_context import ShellContext, ShellFrame
from cleave.viz.shell_focus import CycleStop, ShellRegion
from cleave.viz.shell_inspector_title import page_title, title_crumb_targets
from cleave.viz.shell_navigator import NavigatorPanel
from cleave.viz.shell_widgets import RowDrag
from cleave.viz.theme import palette, tuning_ui_metrics
from cleave.viz.text_items import text_layer_label
from tests.support.confirm import confirm
from tests.support.text_cards import (
    put_text_layers,
    card,
    card_layer,
    lock_text,
    text_clip,
    text_layer,
    clip_page_ids,
    text_page_ids,
)
from tests.support.viz import keydown, make_controls

ONE = text_clip(1.0, 3.0, "one")
TITLED = replace(ONE, title="Name")
TWO = text_clip(3.0, 5.0, "two two")
FAR = text_clip(20.0, 25.0, "far")
WIDE = 16 / 9
BODY_LABEL = "body (optional, Shift+Enter for a new line)"


@pytest.fixture
def controls() -> TuningControls:
    made = make_controls(("layer_1",))
    return made


def _layers(controls: TuningControls):
    return controls.session.text.text_layers


def _ids(controls: TuningControls) -> list[str]:
    return [layer.id for layer in _layers(controls)]


def _place(controls: TuningControls) -> CardPlacement:
    """Where the first layer's first clip sits."""
    return _layers(controls)[0].clips[0].look.placement


def _said(layer) -> list[tuple[float, float, str, str]]:
    return [(clip.start, clip.end, clip.body, clip.title) for clip in layer.clips]


def _open(controls: TuningControls, layer_id: str = "text_1") -> RowDescriptor:
    controls.navigator.select(f"layers.{text_layer_key(layer_id)}")
    return RowDescriptor(RowKind.TEXT_LAYER_HEADER, text_layer=text_layer_key(layer_id))


def _row(kind: RowKind, layer_id: str = "text_1") -> RowDescriptor:
    return RowDescriptor(kind, text_layer=text_layer_key(layer_id))


def _seek(controls: TuningControls, t_sec: float) -> None:
    controls.playback.player.seek(t_sec)


def _type(controls: TuningControls, words: str) -> None:
    """Replace the open dialog's text and confirm it."""
    controls.modal_host._text_state.draft = words
    controls.modal_host.activate_text_button(0)


def _view(controls: TuningControls):
    return controls.build_view_state(paused=True)


def _kinds(controls: TuningControls) -> list[RowKind]:
    """Every row on the open text layer's own page, then on its clip's pages."""
    key = text_key_of(controls.shell_focus.selected_id) or ""
    view = _view(controls)
    return [
        row.descriptor.kind
        for page in (row_node_id(key), *clip_page_ids(key))
        for row in build_inspector_rows(view, page)
        if row.descriptor is not None
    ]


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


def _drafts(controls: TuningControls) -> dict[str, str]:
    view = controls.modal_host.view_state()
    return {field.label: field.draft for field in view.text_fields}


def _press(controls: TuningControls, *keys: int, mod: int = 0) -> None:
    for key in keys:
        controls.modal_host.handle_keydown(keydown(key, mod=mod))


def test_add_text_asks_for_the_words_and_adds_them_at_the_playhead(
    controls,
) -> None:
    controls.navigator.select("layers")
    _seek(controls, 12.0)
    controls.layer_rows.add("text")
    # Nothing is added until the dialog is confirmed.
    assert _layers(controls) == []
    view = controls.modal_host.view_state()
    assert (view.cta, view.draft) == ("Add text layer", "")
    controls.modal_host.handle_text_input("Hello\tthere")
    _press(controls, pygame.K_RETURN, mod=pygame.KMOD_SHIFT)
    controls.modal_host.handle_text_input("you")
    _press(controls, pygame.K_RETURN, pygame.K_RETURN)
    assert not controls.modal_host.active
    (layer,) = _layers(controls)
    assert _said(layer) == [(12.0, 17.0, "Hello there\nyou", "")]
    assert layer.name == "Text 1"
    assert (_place(controls).anchor, _place(controls).x) == ("centre", 0.5)
    assert controls.shell_focus.selected_id == f"layers.{text_layer_key(layer.id)}"
    assert controls.shell_focus.inspector_cursor.kind is RowKind.TEXT_LAYER_CLIP
    controls.undo()
    assert _layers(controls) == []
    assert controls.shell_focus.selected_id == "layers"


def test_text_added_near_the_end_keeps_its_length(controls) -> None:
    _seek(controls, 119.95)
    controls.text_layers.add()
    (clip,) = _layers(controls)[0].clips
    assert (clip.start, clip.end) == (115.0, 120.0)


def test_add_text_takes_a_title_and_a_name_too(controls) -> None:
    _seek(controls, 12.0)
    controls.layer_rows.add("text")
    assert list(_drafts(controls).items()) == [
        ("layer name", "Text 1"),
        ("title (optional)", ""),
        (BODY_LABEL, ""),
    ]
    view = controls.modal_host.view_state()
    assert [field.heading for field in view.text_fields] == [
        "Layer details",
        "First text clip",
        None,
    ]
    controls.modal_host.handle_text_input("Live")
    _press(controls, pygame.K_TAB, mod=pygame.KMOD_SHIFT)
    controls.modal_host.handle_text_input("The Band")
    _press(controls, pygame.K_TAB, mod=pygame.KMOD_SHIFT)
    # Typing replaces the name filled in.
    controls.modal_host.handle_text_input("Opening titles")
    # Enter goes on to the title, then to the buttons.
    _press(controls, pygame.K_RETURN, pygame.K_RETURN, pygame.K_RETURN)
    (layer,) = _layers(controls)
    assert _said(layer) == [(12.0, 17.0, "Live", "The Band")]
    # Only as much of the name as fits.
    assert layer.name == "Opening t"
    assert controls.edit_history.undo_label == "Add text layer"
    controls.undo()
    assert _layers(controls) == []


@pytest.mark.parametrize(
    "names,expected",
    (
        ((), "Text 1"),
        (("Credits", ""), "Text 1"),
        (("Text 1", "text 2"), "Text 3"),
        (("Text 1", "Text 3"), "Text 2"),
    ),
)
def test_add_text_fills_in_the_first_free_name(controls, names, expected) -> None:
    for index, name in enumerate(names, 1):
        layer = replace(text_layer(ONE), id=f"text_{index}", name=name)
        put_text_layers(controls.session, [*_layers(controls), layer])
    controls.text_layers.prompt_add()
    assert _drafts(controls)["layer name"] == expected


def test_add_text_shows_several_lines_in_a_small_window(controls) -> None:
    controls.text_layers.prompt_add()
    controls.modal_host.handle_text_input("one\ntwo\nthree")
    view = controls.modal_host.view_state()
    measure = MagicMock()
    measure.size.side_effect = lambda text: (len(text) * 10, 20)
    measure.get_linesize.return_value = 20
    *_, words = text_blocks(
        measure,
        view,
        line_gap=tuning_ui_metrics().line_gap,
        screen_w=1280,
        screen_h=720,
    )
    assert words.visible == ("one", "two", "three")


def test_a_title_does_not_change_the_look_of_new_text(controls) -> None:
    controls.text_layers.add("one")
    controls.text_layers.add("one", "Name")
    plain, titled = _layers(controls)
    assert titled.clips[0].look == plain.clips[0].look


def test_new_text_needs_a_name_and_a_title_or_a_body(controls) -> None:
    controls.text_layers.prompt_add()
    host = controls.modal_host
    name, title, body = host._text_state.fields
    name.draft = " "
    host.activate_text_button(0)
    assert host.view_state().error == "Type a layer name"
    title.draft = body.draft = " \n"
    name.draft = "Chorus"
    host.activate_text_button(0)
    assert host.view_state().error == "Type a title, a body, or both"
    assert _layers(controls) == []
    title.draft = "Name"
    host.activate_text_button(0)
    assert _layers(controls)[0].clips[0].title == "Name"


def test_a_new_clip_can_have_only_a_title(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer()])
    _open(controls)
    controls.add_text_clip("text_layer:text_1")
    _press(controls, pygame.K_TAB, mod=pygame.KMOD_SHIFT)
    controls.modal_host.handle_text_input("Name")
    # Enter does not stop at the body, which is optional.
    _press(controls, pygame.K_RETURN, pygame.K_RETURN)
    assert not controls.modal_host.active
    (clip,) = _layers(controls)[0].clips
    assert (clip.title, clip.body) == ("Name", "")
    # The dialog opens on what the clip has.
    controls.text_layers.prompt_clip_text("text_1")
    assert controls.modal_host.view_state().draft == "Name"


def test_cancel_adds_nothing(controls) -> None:
    controls.text_layers.prompt_add()
    controls.modal_host.activate_text_button(1)
    assert _layers(controls) == []
    assert controls.edit_history.undo_label is None


def _type_title(controls: TuningControls, title: str) -> None:
    """Type *title* into the title row on the page, and press Enter."""
    row = _row(RowKind.TEXT_CLIP_TITLE)
    row_spec(RowKind.TEXT_CLIP_TITLE).apply_action(controls, row)
    controls.inline_edit.handle_keydown(keydown(pygame.K_BACKSPACE))
    controls.inline_edit.handle_text_input(title)
    controls.inline_edit.handle_keydown(keydown(pygame.K_RETURN))


def test_the_title_style_shows_while_the_clip_on_show_has_a_title(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE, FAR)])
    _open(controls)

    def styled() -> bool:
        return RowKind.TEXT_LAYER_TITLE_COLOUR in _kinds(controls)

    look = ONE.look
    assert RowKind.TEXT_CLIP_TITLE in _kinds(controls)
    assert not styled()
    _type_title(controls, "Name")
    assert [clip.title for clip in _layers(controls)[0].clips] == ["Name", ""]
    assert styled()
    controls.text_clip_editor.select_index("text_layer:text_1", 1)
    assert not styled()
    controls.text_clip_editor.select_index("text_layer:text_1", 0)
    assert styled()
    controls.undo()
    assert not styled()
    controls.redo()
    assert styled()
    # Only spaces is no title.
    _type_title(controls, "  ")
    assert [clip.title for clip in _layers(controls)[0].clips] == ["", ""]
    assert not styled()
    assert _layers(controls)[0].clips[0].look == look
    controls.undo()
    assert styled()


def test_a_clip_with_no_body_keeps_its_title(controls) -> None:
    clip = replace(ONE, body="", title="Name")
    put_text_layers(controls.session, [*_layers(controls), text_layer(clip)])
    _open(controls)
    _type_title(controls, " ")
    edit = controls.inline_edit
    assert edit.active and "no body" in edit.text_view().error
    # Clicking away drops it.
    edit.finish()
    assert _layers(controls)[0].clips == (clip,)
    controls.text_layers.prompt_clip_text("text_1")
    fields = controls.modal_host._text_state.fields
    fields[0].draft = ""
    controls.modal_host.activate_text_button(0)
    assert controls.modal_host.view_state().error == "Type a title, a body, or both"
    fields[0].draft = "Other"
    controls.modal_host.activate_text_button(0)
    assert _layers(controls)[0].clips == (replace(clip, title="Other"),)


def test_new_text_goes_last_with_an_id_of_its_own(controls) -> None:
    layers = controls.text_layers
    for _ in range(3):
        layers.add()
        controls.modal_host.dismiss()
    assert _ids(controls) == ["text_1", "text_2", "text_3"]
    layers.delete("text_3")
    layers.add()
    # Undo can bring text_3 back, so its id is not used again.
    assert _ids(controls) == ["text_1", "text_2", "text_4"]
    controls.undo()
    controls.undo()
    assert _ids(controls) == ["text_1", "text_2", "text_3"]


def _type_name(controls: TuningControls, name: str) -> None:
    """Type *name* into the name row on the page, and press Enter."""
    row = _row(RowKind.TEXT_LAYER_NAME)
    row_spec(RowKind.TEXT_LAYER_NAME).apply_action(controls, row)
    controls.inline_edit.handle_keydown(keydown(pygame.K_BACKSPACE))
    controls.inline_edit.handle_text_input(name)
    controls.inline_edit.handle_keydown(keydown(pygame.K_RETURN))


def test_the_name_row_names_the_layer_and_clears_its_name(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), replace(text_layer(ONE, FAR), name="")])
    _open(controls)
    row = _row(RowKind.TEXT_LAYER_NAME)

    def shown() -> tuple[str, str, bool]:
        view = _view(controls)
        label = text_layer_label(1, _layers(controls)[0])
        muted = row_value_color_for(view, row) == palette().muted
        return label, format_row_value(view, row), muted

    assert shown() == ("TXT 1: 2 clips", "optional", True)
    _type_name(controls, "Second  verse")
    assert shown() == ("TXT 1: Second v", "Second v", False)
    _type_name(controls, "")
    assert shown() == ("TXT 1: 2 clips", "optional", True)
    assert controls.edit_history.undo_label is None


def test_a_name_stays_with_its_layer_when_the_order_changes(controls) -> None:
    layers = controls.text_layers
    layers.add("one", name="Verse")
    layers.add("two", name="Chorus")
    controls.layer_rows.move_to(text_layer_key("text_2"), 0)
    assert [(t.name, t.clips[0].body) for t in _layers(controls)] == [
        ("Chorus", "two"),
        ("Verse", "one"),
    ]
    layers.delete("text_2")
    controls.undo()
    assert [t.name for t in _layers(controls)] == ["Chorus", "Verse"]


def test_a_copys_name_fits_and_no_name_stays_none(controls) -> None:
    layers = controls.text_layers
    layers.add(name="Interlude")
    for _ in range(2):
        layers.duplicate("text_1")
    assert sorted(t.name for t in _layers(controls)) == [
        "Interlu 2",
        "Interlu 3",
        "Interlude",
    ]
    layers.add()
    layers.duplicate(_ids(controls)[-1])
    assert [t.name for t in _layers(controls)][-2:] == ["", ""]


def test_messages_name_an_unnamed_layer_by_its_words(controls) -> None:
    long = replace(ONE, body="Midnight drive through the city")
    put_text_layers(controls.session, [*_layers(controls), *(
        replace(text_layer(*clips, layer_id=layer_id), name="")
        for layer_id, clips in (("a", (long,)), ("b", ()))
    )])
    controls.text_layers.prompt_delete("a")
    message = controls.modal_host.view_state().message
    assert message == 'Delete text "Midnight drive through\u2026"?'
    controls.modal_host.cancel()
    controls.text_layers.prompt_delete("b")
    assert controls.modal_host.view_state().message == "Delete text with no clips?"


def test_a_label_survives_a_save(controls) -> None:
    _seek(controls, 1 / 3)
    controls.text_layers.add("Line one\nLine two")
    controls.text_layers.layer("text_1").set_number("x", 0.123)
    controls.text_layers.layer("text_1").set_number("opacity_pct", 35)
    controls.text_layers.layer("text_1").step_option("align", 1)
    payload = persisted_session_payload(controls.cfg, controls.session)
    _visualizers, saved, _order = parse_layers_section(
        payload, ParseCtx(preset_root=controls.cfg.paths.preset_root)
    )
    assert saved == tuple(_layers(controls))


# --- the clip the page is about


def test_the_current_clip_is_selected_then_at_the_playhead_then_nearest(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE, TWO, FAR)])
    layer = controls.text_layers.layer("text_1")
    for t_sec, expected in ((0.0, ONE), (3.0, TWO), (10.0, TWO), (18.0, FAR)):
        _seek(controls, t_sec)
        assert layer.clip() == expected
    _seek(controls, 10.0)
    controls.session.text.selected_text_clip = ("text_1", ONE.start)
    assert layer.clip() == ONE
    # Kept even as the song plays through another.
    _seek(controls, 4.0)
    assert layer.clip() == ONE


def test_an_edit_holds_its_clip_as_the_song_plays_into_the_next(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE, TWO)])
    _open(controls)
    size = _row(RowKind.TEXT_LAYER_BODY_FONT_SIZE)
    _seek(controls, 2.9)
    apply_field_horizontal(controls, size, True, False)
    _seek(controls, 3.1)
    apply_field_horizontal(controls, size, True, False)
    assert _sizes(controls) == [32, 30]
    selection = controls.session.timeline.clip_selection
    assert selection.sole_start("text_layer:text_1") == ONE.start
    # The held key is one step.
    controls.undo()
    assert _sizes(controls) == [30, 30]


@pytest.mark.parametrize("opened", ["number", "list", "colour", "hex"])
def test_a_value_being_entered_goes_to_the_clip_it_was_opened_on(
    controls, opened: str
) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE, TWO)])
    _open(controls)
    _seek(controls, 2.9)
    inline = controls.inline_edit
    if opened == "number":
        size = _row(RowKind.TEXT_LAYER_BODY_FONT_SIZE)
        begin_numeric_entry(controls, size, row_spec(size.kind).numeric)
        inline.handle_text_input("50")
    elif opened == "list":
        align = _row(RowKind.TEXT_LAYER_ALIGN)
        inline.begin_choice(
            ChoiceListState(
                target=align,
                options=("left", "centre", "right"),
                start=1,
                on_pick=lambda index: apply_field_choice(controls, align, index - 1),
            )
        )
    else:
        colour = _row(RowKind.TEXT_LAYER_BODY_COLOUR)
        spec = row_spec(colour.kind)
        if opened == "colour":
            inline.begin_colour(colour, spec.colour_target(controls, colour))
        else:
            spec.apply_action(controls, colour)
            inline.handle_text_input("#010203")
    _seek(controls, 3.1)
    if opened == "list":
        inline.pick_choice(2)
    elif opened == "colour":
        inline.set_colour((1, 2, 3))
        inline.finish()
    else:
        inline.handle_keydown(keydown(pygame.K_RETURN))
    first, second = _layers(controls)[0].clips
    assert first != ONE and second == TWO
    controls.undo()
    assert _layers(controls)[0].clips == (ONE, TWO)


def test_a_picked_colour_is_one_step_however_long_and_escape_leaves_none(
    controls, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = [0.0]
    monkeypatch.setattr(controls.edit_history, "_clock", lambda: clock[0])
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE)])
    _open(controls)
    row = _row(RowKind.TEXT_LAYER_BORDER_COLOUR)

    def pick(*reds: int) -> None:
        target = row_spec(row.kind).colour_target(controls, row)
        controls.inline_edit.begin_colour(row, target)
        for red in reds:
            clock[0] += 10.0
            controls.inline_edit.set_colour((red, 0, 0))

    pick(1, 2, 3)
    controls.inline_edit.handle_keydown(keydown(pygame.K_ESCAPE))
    assert _layers(controls)[0].clips == (ONE,)
    assert not controls.edit_history.can_undo
    pick(1, 2, 3)
    controls.inline_edit.finish()
    assert _layers(controls)[0].clips[0].look.background.border.colour == (3, 0, 0)
    assert controls.edit_history.undo_label == "Change border colour"
    controls.undo()
    assert _layers(controls)[0].clips == (ONE,)
    assert not controls.edit_history.can_undo


def test_an_edited_clip_stays_the_current_one(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE, FAR)])
    _seek(controls, 19.0)
    layer = controls.text_layers.layer("text_1")
    layer.trim_to("start", 24.0)
    assert layer.clip() == replace(FAR, start=24.0)
    controls.undo()
    assert layer.clip() == FAR


def test_start_and_end_step_type_and_stop_at_their_neighbours(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE, TWO, FAR)])
    _seek(controls, 4.0)
    start, end = _row(RowKind.TEXT_CLIP_START), _row(RowKind.TEXT_CLIP_END)
    apply_field_horizontal(controls, end, True, False)
    clip = _layers(controls)[0].clips[1]
    assert clip.end > 5.0
    apply_field_horizontal(controls, start, False, False)
    assert _layers(controls)[0].clips[1].start == 3.0
    entry = row_spec(RowKind.TEXT_CLIP_END).numeric
    assert entry.limits(controls, end) == (pytest.approx(3.1), 20.0)
    entry.write(controls, end, 60.0)
    assert _layers(controls)[0].clips[1].end == 20.0
    # Close together, so one step.
    assert controls.edit_history.undo_label == "Trim text clip"
    controls.undo()
    assert _layers(controls)[0].clips == (ONE, TWO, FAR)


# --- the page


def test_the_page_groups_run_in_order(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer(TITLED)])
    _open(controls)
    headings = [kind for kind in _kinds(controls) if kind.name.endswith("_HEADER")]
    assert [row_spec(kind).panel_label for kind in headings] == [
        "General",
        "Clips",
        "Text",
        "Timing",
        "Title",
        "Body",
        "Background",
        "Border",
        "Placement",
        "Text wrapping",
        "Transition",
        "Speed",
    ]
    kinds = _kinds(controls)
    assert RowKind.TEXT_LAYER_ANIMATION_SLIDE_DIRECTION not in kinds
    controls.text_layers.layer("text_1").step_option("type", 1)
    assert RowKind.TEXT_LAYER_ANIMATION_SLIDE_DIRECTION in _kinds(controls)
    _layers(controls)[0] = replace(_layers(controls)[0], clips=())
    assert RowKind.TEXT_CLIP_BODY not in _kinds(controls)


def test_with_no_clips_the_look_pages_only_add_one(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer()])
    view = _view(controls)
    for page in text_page_ids("text_layer:text_1")[1:]:
        (row,) = build_inspector_rows(view, page)
        assert row.command_ids == ("text_layer.add_clip",)


def test_every_clip_page_has_the_clip_buttons(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE, TWO)])
    _open(controls)
    # With one more clip than one, All leads them.
    leads = [k for k in _kinds(controls) if k is RowKind.TEXT_CLIP_PICK_ALL]
    assert len(leads) == 1 + len(clip_page_ids("text_layer:text_1"))
    _layers(controls)[0] = text_layer(ONE)
    assert RowKind.TEXT_CLIP_PICK_ALL not in _kinds(controls)
    assert _kinds(controls).count(RowKind.TEXT_CLIP_PICK) == len(leads)


def test_every_value_row_shows_steps_and_styles_the_layer(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer(TITLED, FAR, animation_type="slide")])
    _open(controls)
    for kind in _kinds(controls):
        spec, desc = row_spec(kind), _row(kind)
        # Locking it would stop the rows after.
        if spec.format_value is None or kind is RowKind.TEXT_LAYER_LOCKED:
            continue
        if kind is RowKind.TEXT_LAYER_HOLD:
            # Stepping the row above turned the only text off.
            controls.text_layers.layer("text_1").set_enabled(True)
        before = format_row_value(_view(controls), desc)
        if spec.apply_horizontal is None:
            continue
        if kind is RowKind.TEXT_LAYER_WRAP_WIDTH:
            controls.text_layers.layer("text_1").set_wrap(True)
            before = format_row_value(_view(controls), desc)
        for forward in (True, False):
            apply_field_horizontal(controls, desc, forward, False)
            if format_row_value(_view(controls), desc) != before:
                break
        assert format_row_value(_view(controls), desc) != before, kind


def test_align_and_colours_reach_the_layer(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE)])
    apply_field_choice(controls, _row(RowKind.TEXT_LAYER_ALIGN), 1)
    assert _layers(controls)[0].clips[0].look.body.align == "right"
    target = row_spec(RowKind.TEXT_LAYER_BORDER_COLOUR).colour_target(
        controls, _row(RowKind.TEXT_LAYER_BORDER_COLOUR)
    )
    target.apply((1, 2, 3))
    target.done()
    assert _layers(controls)[0].clips[0].look.background.border.colour == (1, 2, 3)


def test_the_pages_help_does_not_speak_of_cards() -> None:
    for kind in TEXT_LAYER_SECTION_KINDS:
        lines: list[str] = []
        for part in sections_for(kind):
            lines.append(part.title)
            lines.extend(getattr(part, "lines", ()))
        assert "card" not in " ".join(lines).lower(), kind


def test_help_follows_the_selected_text(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE)])
    _open(controls)
    sections = help_sections_for_stop(
        CycleStop.NAVIGATOR, controls.focus_descriptor, shell_focus=controls.shell_focus
    )
    assert sections[0].title == "Text Layer"


# --- one layer, many clips


def _sizes(controls: TuningControls) -> list[int]:
    return [clip.look.body.font_size for clip in _layers(controls)[0].clips]


def test_clips_on_one_layer_each_have_their_own_look(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE, TWO, FAR)])
    layer = controls.text_layers.layer("text_1")
    controls.text_clip_editor.select_index("text_layer:text_1", 1)
    layer.set_number("body_font_size", 50)
    layer.set_number("y", 0.2)
    layer.step_option("type", 1)
    first, second, third = _layers(controls)[0].clips
    assert (first, third) == (ONE, FAR)
    assert second.look.body.font_size == 50
    assert second.look.placement != ONE.look.placement
    assert second.look.animation.type == "slide"
    for label in ("Change text animation", "Move text", "Change body font size"):
        assert controls.edit_history.undo_label == label
        controls.undo()
    assert _layers(controls)[0].clips == (ONE, TWO, FAR)


def test_a_new_clip_starts_in_the_look_of_the_one_before(controls) -> None:
    big = text_clip(1.0, 3.0, "one", font_size=70)
    put_text_layers(controls.session, [*_layers(controls), text_layer(big, FAR)])
    _open(controls)
    _seek(controls, 10.0)
    controls.add_text_clip("text_layer:text_1")
    assert _sizes(controls) == [70, 70, 30]


def test_a_layer_keeps_no_look_once_its_last_clip_is_gone(controls) -> None:
    big = text_clip(1.0, 3.0, "one", font_size=70)
    put_text_layers(controls.session, [*_layers(controls), text_layer(big)])
    key = "text_layer:text_1"
    controls.text_clip_editor.select_index(key, 0)
    controls.text_clip_editor.delete_selected(key)
    controls.add_text_clip(key)
    assert _layers(controls)[0].clips[0].look == new_text_look()
    controls.modal_host.dismiss()
    controls.undo()
    controls.undo()
    assert _layers(controls)[0].clips == (big,)


@pytest.mark.parametrize(
    ("playhead", "start"), [(10.0, 10.0), (2.0, 5.0), (19.5, 25.0)]
)
def test_add_clip_uses_the_playhead_or_the_next_gap(
    controls, playhead: float, start: float
) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE, TWO, FAR)])
    _open(controls)
    _seek(controls, playhead)
    command_by_id("text_layer.add_clip").run(controls)
    _type(controls, "new")
    clips = _layers(controls)[0].clips
    assert len(clips) == 4
    (added,) = [clip for clip in clips if clip.body == "new"]
    assert (added.start, added.end) == (start, start + 5.0)
    assert controls.text_layers.layer("text_1").clip() == added
    controls.undo()
    controls.undo()
    assert _layers(controls)[0].clips == (ONE, TWO, FAR)


def test_add_clip_works_on_an_empty_layer_and_says_when_there_is_no_room(
    controls, monkeypatch: pytest.MonkeyPatch
) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer()])
    _open(controls)
    add = command_by_id("text_layer.add_clip")
    add.run(controls)
    assert _drafts(controls) == {"title (optional)": "", BODY_LABEL: ""}
    controls.modal_host.handle_text_input("first")
    _press(controls, pygame.K_RETURN)
    _press(controls, pygame.K_RETURN)
    (added,) = _layers(controls)[0].clips
    assert (added.title, added.body) == ("", "first")
    notes: list[str] = []
    monkeypatch.setattr(controls, "show_notification", notes.append)
    full = text_clip(0.0, controls.duration_sec, "all")
    _layers(controls)[0] = replace(_layers(controls)[0], clips=(full,))
    add.run(controls)
    assert notes == ["No room for a clip after the playhead"]
    assert _layers(controls)[0].clips == (full,)


def test_delete_clip_removes_the_one_shown(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE, TWO, FAR)])
    _open(controls)
    _seek(controls, 4.0)
    delete = command_by_id("text_layer.delete_clip")
    lock_text(controls.session)
    delete.run(controls)
    assert not controls.modal_host.active
    lock_text(controls.session, False)
    delete.run(controls)
    view = controls.modal_host.view_state()
    assert view.message.startswith("Delete clip at ")
    assert view.options == ("Delete clip", "Cancel")
    controls.modal_host.handle_keydown(keydown(pygame.K_RETURN))
    # Cancel is the starting button.
    assert len(_layers(controls)[0].clips) == 3
    delete.run(controls)
    confirm(controls.modal_host)
    assert _layers(controls)[0].clips == (ONE, FAR)
    assert controls.text_layers.layer("text_1").clip() == FAR
    controls.undo()
    assert _layers(controls)[0].clips == (ONE, TWO, FAR)


# --- navigator


def test_each_text_layer_is_a_row_under_layers_with_a_switch(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), *[
            replace(text_layer(ONE), name="A > B##c"),
            text_layer(TITLED, TWO, FAR, layer_id="b"),
        ]])
    session = controls.session
    rows = [n for n in build_navigator(session, {"layers"}) if n.is_text_row]
    assert [(row.label, row.label_value, row.depth) for row in rows] == [
        ("TXT 1", "A - B# #c", 1),
        ("TXT 2", "Lyrics", 1),
    ]
    assert [row.tooltip for row in rows] == ["", ""]
    assert rows[0].draggable and not rows[0].drag_blocked
    controls.navigator.select(rows[0].id)
    assert controls.navigator.handle_hotkey(keydown(pygame.K_e))
    assert not _layers(controls)[0].enabled
    assert controls.edit_history.undo_label is None


def test_a_texts_page_is_under_layers(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE)])
    page = "layers.text_layer:text_1"
    assert title_crumb_targets(page, "Layers > TXT 1: Lyrics") == ("layers", page)
    assert parent_id_of(page) == "layers"
    style = f"{page}:style"
    assert title_crumb_targets(style, "Layers > TXT 1: Lyrics > Style") == (
        "layers",
        page,
        style,
    )
    assert parent_id_of(style) == page
    assert page_title(controls.session, set(), style, 0.0) == "Layers > TXT 1: Lyrics > Style"


def test_a_blank_name_still_has_a_label() -> None:
    unnamed = replace(text_layer(), name="")
    assert text_layer_label(1, unnamed) == "TXT 1: no clips"
    assert text_layer_label(1, replace(unnamed, clips=(ONE,))) == "TXT 1: 1 clip"


def test_a_texts_menu_edits_it(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE)])
    header = _open(controls)
    items = _menu(controls, controls.shell_focus.selected_id)
    assert [item for item in items if not item.startswith("navigator.toggle")] == [
        "navigator.expand",
        "navigator.go_to",
        "navigator.text.hold",
        "navigator.page.text_layer.add_clip",
        "navigator.text.rename",
        "navigator.text.duplicate",
        "navigator.text.select_clips",
        "navigator.text.move_up",
        "navigator.text.move_down",
        "navigator.text.move_below_post_fx",
        "navigator.add",
        "navigator.text.delete",
    ]
    items["navigator.text.rename"].run()
    _type(controls, " Verse\n 1 ")
    assert _layers(controls)[0].name == "Verse 1"
    items["navigator.text.duplicate"].run()
    original, copy = _layers(controls)
    assert copy.name == "Verse 2"
    assert copy.id != original.id
    assert replace(copy, id=original.id, name=original.name) == original
    assert controls.shell_focus.selected_id == f"layers.{text_layer_key(copy.id)}"
    assert header.text_layer == text_layer_key(original.id)


# --- the pages under a text layer

SUB_PAGES = ("style", "placement", "animation")
EVERY_PAGE = pytest.mark.parametrize("page", ("", *(f":{name}" for name in SUB_PAGES)))
PAGE = "layers.text_layer:text_1"


def test_a_text_row_opens_onto_its_pages(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), replace(text_layer(ONE, FAR), name="")])
    session = controls.session
    rows = build_navigator(session, {"layers"})
    row = next(node for node in rows if node.is_text_row)
    assert row.expandable and (row.label_value, row.tooltip) == ("2 clips", "one")
    assert not any(node.parent_id == row.id for node in rows)

    rows = build_navigator(session, {"layers", row.id})
    pages = [node for node in rows if node.parent_id == row.id]
    assert [(node.id, node.label, node.depth) for node in pages] == [
        (f"{PAGE}:style", "Style", 2),
        (f"{PAGE}:placement", "Placement", 2),
        (f"{PAGE}:animation", "Animation", 2),
    ]
    # The layer's own row carries the icons and the drag handle.
    assert not any(node.toggles or node.draggable for node in pages)
    assert next(node for node in rows if node.id == row.id).label_value == "2 clips"
    # The line follows the open pages.
    assert rows[rows.index(pages[-1]) + 1].is_line


def test_right_and_left_open_and_close_a_text_row(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE)])
    _open(controls)
    focus = controls.shell_focus
    for key, selected in (
        (pygame.K_RIGHT, PAGE),
        (pygame.K_RIGHT, f"{PAGE}:style"),
        (pygame.K_LEFT, PAGE),
        (pygame.K_LEFT, PAGE),
    ):
        controls.navigator.handle_keydown(keydown(key))
        assert focus.selected_id == selected
    assert PAGE not in focus.nav_expanded


def test_a_page_of_a_closed_text_row_falls_back_to_the_row(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE)])
    controls.navigator.select(f"{PAGE}:style")
    controls.shell_focus.nav_expanded.discard(PAGE)
    controls.navigator.reconcile()
    assert controls.shell_focus.selected_id == PAGE


@EVERY_PAGE
def test_keys_act_on_the_layer_from_every_page(controls, page: str) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE)])
    controls.navigator.select(PAGE + page)
    assert {
        (owned.toggle.id, owned.owner_id)
        for owned in page_toggles(controls.session, PAGE + page)
    } == {("enabled", PAGE), ("lock", PAGE)}
    for region in (ShellRegion.NAVIGATOR, ShellRegion.INSPECTOR):
        if region is ShellRegion.INSPECTOR:
            controls.navigator.activate()
        assert controls.shell_focus.region is region
        panel = (
            controls.navigator
            if region is ShellRegion.NAVIGATOR
            else controls.inspector
        )
        for key, read in (
            (pygame.K_v, lambda: controls.session.hold_text),
            (pygame.K_e, lambda: _layers(controls)[0].enabled),
            (pygame.K_l, lambda: _layers(controls)[0].locked),
        ):
            before = read()
            assert panel.handle_hotkey(keydown(key))
            assert read() is not before
            assert panel.handle_hotkey(keydown(key))
            assert read() is before


@EVERY_PAGE
def test_the_text_moves_and_stays_on_screen_from_every_page(controls, page: str) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE, FAR)])
    controls.navigator.select(PAGE + page)
    placement = controls.placement
    assert placement.held_text_layer() == "text_1"

    def moved(edit) -> bool:
        before = _place(controls)
        edit()
        return _place(controls) != before

    assert moved(lambda: placement.nudge(0.1, 0.0))
    assert moved(lambda: placement.pick_spot("top-left"))
    placement.end_pick()
    placement.begin_drag(None)
    assert placement.dragging
    placement.end_drag()


def test_changing_page_keeps_the_clip(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE, TWO, FAR)])
    _open(controls)
    controls.text_clip_editor.select_index("text_layer:text_1", 1)
    clip = controls.text_layers.layer("text_1").clip()
    assert clip == TWO
    for name in (*SUB_PAGES, ""):
        controls.navigator.follow_link(f"{PAGE}:{name}" if name else PAGE)
        assert controls.text_layers.layer("text_1").clip() == clip


@EVERY_PAGE
def test_losing_the_layer_leaves_any_of_its_pages(controls, page: str) -> None:
    controls.text_layers.add()
    controls.modal_host.dismiss()
    (layer_id,) = _ids(controls)
    controls.navigator.select(f"layers.{text_layer_key(layer_id)}{page}")
    controls.undo()
    assert _ids(controls) == []
    assert controls.shell_focus.selected_id == "layers"

    put_text_layers(controls.session, [*_layers(controls), *(text_layer(ONE, layer_id=name) for name in "ab")])
    controls.navigator.select(f"layers.text_layer:b{page}")
    controls.text_layers.delete("b")
    assert controls.shell_focus.selected_id == "layers.text_layer:a"


def test_the_strip_opens_a_texts_own_page(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE)])
    controls.show_timeline_strip(True)
    controls.navigator.select("timeline")
    controls.set_shell_region(ShellRegion.TIMELINE)
    controls.set_timeline_focus_row(0)
    assert controls.shell_focus.selected_id == PAGE


def test_help_on_each_page_says_which_clips_it_changes(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE)])
    for name in SUB_PAGES:
        controls.navigator.select(f"{PAGE}:{name}")
        section = help_sections_for_stop(
            CycleStop.NAVIGATOR,
            controls.focus_descriptor,
            shell_focus=controls.shell_focus,
        )[0]
        assert section.title == f"Text {name.title()}"
        assert "changes every clip on it" in " ".join(section.lines)


def test_delete_moves_to_the_nearest_text_and_then_layers(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), *(text_layer(ONE, layer_id=name) for name in "abc")])
    _open(controls, "c")
    controls.navigator.handle_hotkey(keydown(pygame.K_DELETE))
    _confirm(controls)
    assert controls.shell_focus.selected_id == "layers.text_layer:b"
    # Deleting another one leaves the open page alone.
    controls.text_layers.delete("a")
    assert controls.shell_focus.selected_id == "layers.text_layer:b"
    controls.text_layers.delete("b")
    assert controls.shell_focus.selected_id == "layers"
    assert controls.shell_focus.region is ShellRegion.NAVIGATOR


@pytest.mark.parametrize("layer", (text_layer(ONE), card_layer("text_1")))
def test_every_text_layer_is_called_text(controls, layer) -> None:
    put_text_layers(controls.session, [*_layers(controls), layer])
    _open(controls, "text_1")
    delete = command_by_id("text_layer.delete")
    assert delete.label_in(command_context(controls)) == "Delete text layer…"
    delete.run(controls)
    assert "Delete text layer" in controls.modal_host.view_state().options
    _confirm(controls)
    assert controls.edit_history.undo_label == "Delete text layer"


def test_a_texts_page_ends_with_a_delete_button(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), *(text_layer(ONE, layer_id=name) for name in "ab")])
    _open(controls, "b")
    controls.navigator.activate()
    rows = build_inspector_rows(_view(controls), controls.shell_focus.selected_id)
    assert rows[-1].command_ids == ("text_layer.delete",)
    delete = command_by_id("text_layer.delete")
    lock_text(controls.session)
    delete.run(controls)
    assert _ids(controls) == ["a", "b"]
    lock_text(controls.session, False)
    delete.run(controls)
    assert _ids(controls) == ["a", "b"]
    controls.modal_host.dismiss()
    assert _ids(controls) == ["a", "b"]
    delete.run(controls)
    _confirm(controls)
    assert _ids(controls) == ["a"]
    assert controls.shell_focus.selected_id == "layers.text_layer:a"
    controls.undo()
    assert _ids(controls) == ["a", "b"]
    # Off a text's page there is nothing to delete.
    controls.navigator.select("layers")
    delete.run(controls)
    assert not controls.modal_host.active


def test_the_menu_and_the_delete_key_ask_too(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE)])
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
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE)])
    _open(controls)
    controls.navigator.activate()
    assert controls.shell_focus.region is ShellRegion.INSPECTOR
    controls.inspector.handle_hotkey(keydown(pygame.K_DELETE))
    assert _ids(controls) == ["text_1"]


def test_text_is_held_from_the_view_menu_the_row_and_v(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE, FAR)])
    session = controls.session
    view_menu = command_by_id("view.hold_text")
    row = _row(RowKind.TEXT_LAYER_HOLD)
    page_id = _open(controls) and controls.shell_focus.selected_id
    assert row_label(_view(controls), row) == "hold all text"
    for switch in (
        lambda on: view_menu.run(controls),
        lambda on: apply_field_horizontal(controls, row, on, False),
        lambda on: controls.navigator.handle_hotkey(keydown(pygame.K_v)),
        lambda on: _menu(controls, page_id)["navigator.text.hold"].run(),
    ):
        for on in (True, False):
            switch(on)
            assert session.hold_text is on
            assert view_menu.checked(command_context(controls)) is on
            assert format_row_value(_view(controls), row) == ("on" if on else "off")
    # Another page's V does nothing.
    controls.navigator.select("layer:layer_1")
    controls.navigator.handle_hotkey(keydown(pygame.K_v))
    assert not session.hold_text


def test_nothing_on_ends_the_hold_and_refuses_another(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), *[text_layer(ONE), text_layer(ONE, layer_id="b")]])
    layers = controls.text_layers
    layers.set_hold(True)
    layers.layer("b").set_enabled(False)
    assert controls.session.hold_text
    layers.layer("text_1").set_enabled(False)
    assert not controls.session.hold_text
    assert not command_by_id("view.hold_text").enabled(command_context(controls))
    layers.toggle_hold()
    assert not controls.session.hold_text
    said = controls.notification_active().message
    assert said == "Turn on a text layer to hold it on screen"
    layers.layer("text_1").set_enabled(True)
    layers.set_hold(True)
    layers.delete("text_1")
    assert not controls.session.hold_text


def test_undoing_an_added_text_ends_the_hold_and_leaves_its_page(controls) -> None:
    layers = controls.text_layers
    layers.add()
    (added,) = _layers(controls)
    controls.navigator.select(f"layers.{text_layer_key(added.id)}")
    layers.set_hold(True)
    controls.undo()
    assert _layers(controls) == []
    assert not controls.session.hold_text
    controls.navigator.reconcile()
    assert controls.shell_focus.selected_id == "layers"
    assert build_inspector_rows(_view(controls), "layers")


def test_the_move_keys_and_menus_go_past_the_line_and_the_visualizers(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), *(text_layer(ONE, layer_id=name) for name in "ab")])
    rows = controls.layer_rows
    a, b = text_layer_key("a"), text_layer_key("b")
    order = controls.session.layer_order
    assert order == [a, b, POST_FX_LINE, "layer_1"]
    _open(controls, "b")
    controls.navigator.handle_hotkey(keydown(pygame.K_m))
    assert rows.moving == text_layer_key("b")
    for key in (pygame.K_DOWN, pygame.K_DOWN, pygame.K_UP, pygame.K_m):
        assert controls.handle_move_mode_keydown(keydown(key))
    assert rows.moving is None
    # Down past the line, then the visualizer, and back up one.
    assert controls.session.layer_order == [a, POST_FX_LINE, b, "layer_1"]
    rows.step(b, 1)
    items = _menu(controls, f"layers.{b}")
    last = items["navigator.text.move_down"]
    assert (last.enabled, last.hint) == (False, "Already at the back")
    first = _menu(controls, f"layers.{a}")["navigator.text.move_up"]
    assert (first.enabled, first.hint) == (False, "Already at the front")
    items["navigator.text.move_above_post_fx"].run()
    assert controls.session.layer_order == [a, b, POST_FX_LINE, "layer_1"]


def test_a_drag_reorders_as_one_step_and_esc_puts_it_back(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), *(text_layer(ONE, layer_id=name) for name in "abc")])
    rows, a = controls.layer_rows, text_layer_key("a")
    rows.enter_move_mode(a)
    rows.move_to(a, 1)
    rows.move_to(a, 2)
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
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE, TWO)])
    _open(controls)
    target = controls.placement.target()
    assert target.noun == "text"
    short = target.box()
    _seek(controls, 4.0)
    long = controls.placement.target().box()
    assert long.width > short.width
    # Anchored at its middle, so both lines keep one centre.
    assert long.x == pytest.approx(short.x)
    _layers(controls)[0] = replace(_layers(controls)[0], enabled=False)
    assert controls.placement.target() is None
    _layers(controls)[0] = replace(_layers(controls)[0], enabled=True, clips=())
    assert controls.placement.target() is None


def test_drag_nudge_and_grid_place_the_clip(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE)])
    _open(controls)
    start = _place(controls)
    before = controls.placement.target().box()
    assert controls.placement.begin_drag(None)
    controls.placement.drag_by(0.0, -0.2, frame_aspect=WIDE, near=None)
    controls.placement.end_drag()
    after = controls.placement.target().box()
    assert after.y == pytest.approx(before.y - 0.2, abs=2e-4)
    assert controls.edit_history.undo_label == "Move text"
    controls.undo()
    assert _place(controls) == start
    assert controls.placement.begin_drag(Handle(1, 0))
    controls.placement.drag_by(0.1, 0.0, frame_aspect=WIDE, near=None)
    assert _place(controls).wrap
    controls.placement.cancel_drag()
    assert _place(controls) == start
    controls.placement.nudge(0.01, 0.0)
    apply_field_horizontal(controls, _row(RowKind.TEXT_LAYER_X), True, False)
    controls.undo()
    # The arrow keys and the page's own x are one run.
    assert _place(controls) == start
    controls.placement.pick_spot("top-left")
    controls.placement.end_pick()
    assert _place(controls).anchor == "top-left"


def test_text_layers_line_up_with_each_other(controls) -> None:
    placed = CardPlacement("centre", 0.4, 0.3)
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE)])
    put_text_layers(controls.session, [*_layers(controls), text_layer(FAR, layer_id="card_1", placement=placed)])
    _open(controls)
    box = controls.text_layers.layer("card_1").box()
    card_left = box.x - box.width / 2
    text = controls.placement.target().box()
    to_line_up = card_left - (text.x - text.width / 2)
    controls.placement.begin_drag(None)
    controls.placement.drag_by(
        to_line_up + 0.003, 0.0, frame_aspect=WIDE, near=(0.004, 0.004)
    )
    text = controls.placement.target().box()
    assert text.x - text.width / 2 == pytest.approx(card_left, abs=2e-4)


def test_the_open_text_is_held_until_playback_runs_through_it(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE, FAR)])
    _open(controls)
    held = "text_1"
    for t_sec, playing in ((0.0, held), (2.0, None), (10.0, held), (22.0, None)):
        _seek(controls, t_sec)
        controls.playback.paused = False
        assert controls.placement.held_text_layer() == playing
        controls.playback.paused = True
        assert controls.placement.held_text_layer() == held
    controls.playback.paused = False
    controls.placement.begin_drag(None)
    assert controls.placement.held_text_layer() == held
    controls.placement.end_drag()
    controls.playback.paused = True
    controls.navigator.select("layers")
    assert controls.placement.held_text_layer() is None


# --- undo


def test_a_name_and_switch_are_not_undone_and_do_not_stop_undo(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), *[text_layer(ONE), text_layer(TWO, layer_id="b")]])
    layer = controls.text_layers.layer("text_1")
    layer.set_number("body_font_size", 77)
    controls.text_layers.rename("text_1", "Chorus")
    layer.set_enabled(False)
    assert controls.edit_history.undo_scopes == {
        TIMELINE_SCOPE,
        text_layer_scope("text_1"),
    }
    controls.undo()
    after = _layers(controls)[0]
    assert after.clips == (ONE,)
    assert (after.name, after.enabled) == ("Chorus", False)


def test_a_deleted_layer_comes_back_with_its_style(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE)])
    layers = controls.text_layers
    layers.layer("text_1").set_number("body_font_size", 77)
    layers.delete("text_1")
    controls.undo()
    assert _sizes(controls) == [77]
    # Named since, then taken away by Redo: the later name is kept.
    layers.rename("text_1", "Later")
    controls.redo()
    assert _layers(controls) == []
    controls.undo()
    assert _layers(controls)[0].name == "Later"


def test_a_row_that_outlives_its_layer_does_nothing(controls) -> None:
    gone = _row(RowKind.TEXT_LAYER_X, "gone")
    apply_field_horizontal(controls, gone, True, False)
    assert format_row_value(_view(controls), gone)
    assert _layers(controls) == []


# --- lock


def test_a_locked_text_refuses_every_edit_and_says_why(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), *[text_layer(ONE), text_layer(ONE, layer_id="b")]])
    layers = controls.text_layers
    layers.rename("text_1", "Words")
    header = _open(controls)
    layers.layer("text_1").set_number("y", 0.3)
    lock_text(controls.session, ids=("text_1",))
    before = list(_layers(controls))
    clip = layers.layer("text_1").clip()

    def button(command_id: str) -> None:
        run_inspector_command(controls, command_id)

    def key(pressed: int) -> None:
        controls.navigator.handle_hotkey(keydown(pressed))

    for edit in (
        lambda: button("text_layer.delete"),
        lambda: button("text_layer.add_clip"),
        lambda: button("text_layer.delete_clip"),
        lambda: key(pygame.K_DELETE),
        lambda: key(pygame.K_m),
        lambda: key(pygame.K_e),
        lambda: layers.delete("text_1"),
        lambda: layers.prompt_delete("text_1"),
        lambda: controls.layer_rows.move_to(text_layer_key("text_1"), 1),
        lambda: layers.rename("text_1", "x"),
        lambda: layers.prompt_rename("text_1"),
        lambda: layers.prompt_clip_text("text_1"),
        lambda: layers.layer("text_1").set_clip_words(clip, "x", "y"),
        lambda: layers.layer("text_1").trim_to("end", 1.5),
        lambda: layers.layer("text_1").set_number("body_font_size", 9),
        lambda: controls.layer_rows.enter_move_mode(text_layer_key("text_1")),
        lambda: controls.placement.begin_drag(None),
        lambda: apply_field_horizontal(controls, _row(RowKind.TEXT_LAYER_X), True, False),
        lambda: apply_field_horizontal(controls, _row(RowKind.TEXT_CLIP_END), True, False),
        lambda: apply_field_toggle_enabled(controls, header),
        lambda: controls.placement.nudge(0.1, 0.0),
        controls.undo,
    ):
        controls.dismiss_notification()
        edit()
        assert _layers(controls) == before
        assert not controls.modal_host.active
        assert controls.layer_rows.moving is None
        assert not controls.placement.dragging
        said = controls.notification_active().message
        assert said.startswith("Unlock Words to "), said
    for kind in _kinds(controls):
        assert kind in TEXT_LAYER_SECTION_KINDS or kind is RowKind.PAGE_GENERAL_HEADER
        if not kind.name.endswith("_HEADER"):
            blocked = section_lock_blocks_mutation(controls.session, _row(kind))
            # Selecting clips only looks at them, and the on screen now
            # line only tells. Holding text on screen changes nothing saved.
            looks = {
                RowKind.TEXT_LAYER_CLIP,
                RowKind.TEXT_CLIP_PICK,
                RowKind.TEXT_LAYER_ON_SCREEN,
                RowKind.TEXT_LAYER_POST_FX,
                RowKind.TEXT_LAYER_LOCKED,
                RowKind.TEXT_LAYER_HOLD,
            }
            assert blocked == (kind not in looks), kind
    items = _menu(controls, controls.shell_focus.selected_id)
    enabled = [name for name, item in items.items() if ".text." in name and item.enabled]
    assert enabled == [
        "navigator.text.hold",
        "navigator.text.duplicate",
        "navigator.text.select_clips",
    ]
    controls.navigator.select(f"{PAGE}:placement")
    items = _menu(controls, f"{PAGE}:placement")
    assert items["navigator.placement_grid"].hint == "Unlock Words to change its clips"
    rows = build_navigator(controls.session, {"layers"})
    texts = [row for row in rows if "text_layer:" in row.id]
    assert [(row.draggable, row.drag_blocked) for row in texts] == [
        (True, True),
        (True, False),
    ]


def test_another_text_stays_editable_beside_a_locked_one(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), *(text_layer(ONE, layer_id=name) for name in "abc")])
    lock_text(controls.session, ids=("b",))
    layers = controls.text_layers
    # Past the locked one, down and back up.
    controls.layer_rows.move_to(text_layer_key("a"), 2)
    assert _ids(controls) == ["b", "c", "a"]
    controls.undo()
    assert _ids(controls) == ["a", "b", "c"]
    controls.layer_rows.step(text_layer_key("a"), 1)
    assert _ids(controls) == ["b", "a", "c"]
    controls.undo()
    layers.layer("a").set_number("y", 0.3)
    layers.delete("c")
    controls.undo()
    controls.undo()
    assert _place(controls) == ONE.look.placement
    assert [layer.locked for layer in _layers(controls)] == [False, True, False]


def test_a_copy_of_a_locked_text_is_unlocked(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE)])
    lock_text(controls.session)
    controls.text_layers.duplicate("text_1")
    assert [layer.locked for layer in _layers(controls)] == [True, False]


def test_the_timeline_lock_holds_a_texts_clips_and_their_looks(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE)])
    _open(controls)
    controls.session.timeline.locked = True
    layers = controls.text_layers
    of_the_layer = {
        RowKind.TEXT_LAYER_CLIP,
        RowKind.TEXT_CLIP_PICK,
        RowKind.TEXT_LAYER_ENABLED,
        RowKind.TEXT_LAYER_LOCKED,
        RowKind.TEXT_LAYER_HOLD,
        RowKind.TEXT_LAYER_NAME,
        RowKind.TEXT_LAYER_ON_SCREEN,
        RowKind.TEXT_LAYER_POST_FX,
    }
    for kind in _kinds(controls):
        if kind.name.endswith("_HEADER"):
            continue
        for state in (controls.session, _view(controls)):
            blocked = section_lock_blocks_mutation(state, _row(kind))
            assert blocked == (kind not in of_the_layer), kind
    for edit in (
        lambda: layers.prompt_clip_text("text_1"),
        lambda: layers.layer("text_1").trim_to("end", 1.5),
        lambda: run_inspector_command(controls, "text_layer.add_clip"),
        lambda: run_inspector_command(controls, "text_layer.delete_clip"),
        lambda: layers.layer("text_1").set_number("body_font_size", 77),
        lambda: layers.layer("text_1").set_number("y", 0.3),
        lambda: controls.placement.begin_drag(None),
        lambda: controls.placement.nudge(0.1, 0.0),
    ):
        controls.dismiss_notification()
        edit()
        assert not controls.modal_host.active
        assert _layers(controls)[0].clips == (ONE,)
        said = controls.notification_active().message
        assert said == "Unlock the timeline to change clips"
    # The page's own keys are the layer's, and whole layers come and go.
    controls.navigator.select(f"{PAGE}:style")
    controls.navigator.handle_hotkey(keydown(pygame.K_e))
    assert not _layers(controls)[0].enabled
    layers.add()
    layers.delete("text_1")
    controls.undo()
    controls.undo()
    assert _ids(controls) == ["text_1"]


def test_the_lock_is_not_undone(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), *(text_layer(ONE, layer_id=name) for name in "ab")])
    controls.text_layers.layer("a").set_number("y", 0.3)
    lock = _row(RowKind.TEXT_LAYER_LOCKED, "b")
    assert apply_field_horizontal(controls, lock, True, False)
    assert format_row_value(_view(controls), lock) == "locked"
    controls.undo()
    controls.redo()
    assert [layer.locked for layer in _layers(controls)] == [False, True]
    assert apply_field_horizontal(controls, lock, False, False)
    assert not _layers(controls)[1].locked


def test_a_locked_texts_row_still_opens_its_page(controls) -> None:
    put_text_layers(controls.session, [*_layers(controls), text_layer(ONE)])
    lock_text(controls.session)
    controls.navigator.select("layers.text_layer:text_1")
    controls.navigator.activate()
    assert controls.shell_focus.selected_id == "layers.text_layer:text_1"


# --- drawn


def test_a_drag_stops_at_the_rule_between_text_and_visualizers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controls = make_controls(("layer_1", "layer_2"))
    session = controls.session
    # A bold face an earlier test loaded belongs to a context that is gone.
    monkeypatch.setattr(imgui_theme, "_heading_font", None)
    put_text_layers(controls.session, [*_layers(controls), *(text_layer(ONE, layer_id=name) for name in "abc")])
    _open(controls, "a")
    context = ShellContext(controls, MenuBarState(), MagicMock(modal_active=False))
    row_drag = RowDrag(context)
    panel = NavigatorPanel(context, row_drag)
    handle_x: dict[str, float] = {}
    draw_handle = row_drag.draw_handle

    def record_handle(item_id: str, x: float, *args, **kwargs) -> bool:
        handle_x[item_id.removeprefix(f"##drag-{DRAG_LAYER}-")] = x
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

        def middle(node_id: str, share: float = 0.5) -> float:
            _x, y, _width, height = panel.row_rects[node_id]
            return y + height * share

        def grab(key: str) -> None:
            frame()
            frame()
            at = handle_x[key] + 4.0, middle(row_node_id(key))
            io.add_mouse_pos_event(*at)
            frame()
            io.add_mouse_button_event(0, True)
            frame()

        def drag_over(key: str, share: float) -> None:
            x, target = io.mouse_pos.x, middle(row_node_id(key), share)
            for y in ((io.mouse_pos.y + target) / 2, target, target):
                io.add_mouse_pos_event(x, y)
                frame()

        def release() -> None:
            io.add_mouse_button_event(0, False)
            frame()
            frame()
            assert controls.layer_rows.moving is None

        a, c = text_layer_key("a"), text_layer_key("c")
        grab(a)
        drag_over(c, 0.7)
        assert _ids(controls) == ["b", "c", "a"]
        # Far past the rule, onto the last visualizer.
        drag_over("layer_2", 0.9)
        assert _ids(controls) == ["b", "c", "a"]
        assert list(session.layer_z_order) == ["layer_1", "layer_2"]
        release()
        controls.undo()
        assert _ids(controls) == ["a", "b", "c"]

        grab("layer_2")
        drag_over("layer_1", 0.3)
        assert list(session.layer_z_order) == ["layer_2", "layer_1"]
        drag_over(a, 0.1)
        assert list(session.layer_z_order) == ["layer_2", "layer_1"]
        assert _ids(controls) == ["a", "b", "c"]
        release()
    finally:
        imgui.destroy_context(imgui_context)


# --- fill with lyrics


def _fill(controls: TuningControls) -> None:
    run_inspector_command(controls, "text_layer.fill_lyrics")


def test_filling_a_clip_with_lyrics_is_one_step_and_selects_the_lines(controls) -> None:
    put_text_layers(controls.session, [text_layer(replace(TITLED, body="Text"), FAR)])
    _open(controls)
    before = _layers(controls)[0].clips
    _fill(controls)
    view = controls.modal_host.view_state()
    assert view.draft == ""
    assert "title is removed" in view.body
    controls.modal_host.handle_text_input("[Verse]\nfirst\n\nsecond")
    assert controls.modal_host.view_state().text_info == "2 lines, 1.0 seconds each"
    controls.modal_host.activate_text_button(0)
    assert _said(_layers(controls)[0]) == [
        (1.0, 2.0, "first", ""),
        (2.0, 3.0, "second", ""),
        (20.0, 25.0, "far", ""),
    ]
    selection = controls.session.timeline.clip_selection
    assert selection.on_slot("text_layer:text_1") == (1.0, 2.0)
    assert selection.anchor == ("text_layer:text_1", 1.0)
    controls.undo()
    assert _layers(controls)[0].clips == before


def test_lyrics_start_from_the_clips_own_lines_and_cancel_keeps_it(controls) -> None:
    clip = replace(ONE, body="a\nb")
    put_text_layers(controls.session, [text_layer(clip)])
    _open(controls)
    _fill(controls)
    view = controls.modal_host.view_state()
    assert view.draft == "a\nb" and view.selection == (0, 3)
    assert "title" not in view.body
    controls.modal_host.activate_text_button(1)
    assert _layers(controls)[0].clips == (clip,)
    assert controls.edit_history.undo_label is None


def test_lyrics_need_a_second_a_line(controls) -> None:
    put_text_layers(controls.session, [text_layer(ONE)])
    _open(controls)
    _fill(controls)
    host = controls.modal_host
    for words, error in (
        ("a\nb\nc", "3 lines, but this clip has room for 2 lines. "),
        ("[Chorus]\n", "Type or paste at least one line"),
    ):
        _type(controls, words)
        assert host.active
        view = host.view_state()
        assert view.error == view.text_info
        assert view.error.startswith(error)
    assert _layers(controls)[0].clips == (ONE,)
    _type(controls, "a\nb")
    assert not host.active
    assert len(_layers(controls)[0].clips) == 2


def test_lyrics_say_when_the_font_lacks_a_character(controls) -> None:
    clip = replace(ONE, look=with_font(ONE.look, "dejavusansmono"))
    put_text_layers(controls.session, [text_layer(clip)])
    _open(controls)
    _fill(controls)
    host = controls.modal_host
    host.handle_text_input("caf\u00e9")
    assert host.view_state().text_info == "1 line, 2.0 seconds"
    host.handle_text_input(" \u6b4c")
    assert "1 character is missing" in host.view_state().text_info


@pytest.mark.parametrize("why", ("several", "short", "locked", "timeline"))
def test_lyrics_are_refused_with_a_reason(controls, why) -> None:
    short = text_clip(1.0, 1.5, "one")
    put_text_layers(
        controls.session, [text_layer(short if why == "short" else ONE, FAR)]
    )
    _open(controls)
    if why == "several":
        controls.text_layers.select_all_clips("text_1")
    elif why == "locked":
        lock_text(controls.session)
    elif why == "timeline":
        controls.session.timeline.locked = True
    _fill(controls)
    assert not controls.modal_host.active
    said = controls.notification_active().message
    assert said.startswith(
        {
            "several": "Select one clip",
            "short": "Make the clip at least 1 second",
            "locked": "Unlock ",
            "timeline": "Unlock the timeline",
        }[why]
    )


def with_font(look, font: str):
    return replace(look, body=replace(look.body, font=font))
