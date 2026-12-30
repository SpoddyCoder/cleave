"""A text layer's own pages, its list of clips, and the pages of one clip."""

from __future__ import annotations

import pygame
import pytest

from cleave.viz.controls import TuningControls
from cleave.viz.inspector import build_inspector_rows, page_command_ids
from cleave.viz.navigator import (
    page_tabs,
    row_node_id,
    text_clip_node_id,
    text_page_node_id,
)
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_spec import apply_field_action, format_row_value, row_label
from cleave.viz.shell_focus import ShellRegion
from cleave.viz.shell_inspector_title import page_title, title_crumb_targets
from cleave.viz.text_items import text_clip_look, text_layer_key
from cleave.viz.timeline_clip_edits import clear_clip_selection, select_clip
from tests.support.text_cards import lock_text, text_clip, text_layer
from tests.support.viz import keydown, make_controls

A = text_layer_key("text_1")
B = text_layer_key("text_2")
LAYER = row_node_id(A)
CLIP = text_clip_node_id(A)
LAYER_STYLE = text_page_node_id(A, "style")
CLIP_STYLE = text_clip_node_id(A, "style")
STARTS = (1.0, 3.0, 20.0)


@pytest.fixture
def controls() -> TuningControls:
    made = make_controls(("layer_1",))
    made.session.text.text_layers.extend(
        [
            text_layer(
                text_clip(1.0, 3.0, "one"),
                text_clip(3.0, 5.0, "two\nlines", "Name"),
                text_clip(20.0, 25.0, "three"),
            ),
            text_layer(text_clip(30.0, 35.0, "far"), layer_id="text_2"),
        ]
    )
    made.navigator.select(LAYER)
    return made


def _view(controls: TuningControls):
    return controls.build_view_state(paused=True)


def _open_id(controls: TuningControls) -> str:
    return controls.shell_focus.selected_id


def _selected(controls: TuningControls) -> set[tuple[str, float]]:
    return set(controls.session.timeline.clip_selection.clips)


def _rows(controls: TuningControls, page: str) -> list[RowDescriptor]:
    return [
        row.descriptor
        for row in build_inspector_rows(_view(controls), page)
        if row.descriptor is not None
    ]


def _sizes(controls: TuningControls) -> list[int]:
    clips = controls.session.text.text_layers[0].clips
    return [text_clip_look(clip).body_font_size for clip in clips]


def test_the_layers_page_lists_its_clips_and_no_clips_settings(controls) -> None:
    view = _view(controls)
    rows = _rows(controls, LAYER)
    listed = [row for row in rows if row.kind is RowKind.TEXT_LAYER_CLIP]
    assert [(row_label(view, row), format_row_value(view, row)) for row in listed] == [
        ("1  00:01.00", "one"),
        ("2  00:03.00", "Name · two lines"),
        ("3  00:20.00", "three"),
    ]
    assert not {row.kind for row in rows} & {
        RowKind.TEXT_CLIP_INDEX,
        RowKind.TEXT_CLIP_TITLE,
        RowKind.TEXT_CLIP_TEXT,
        RowKind.TEXT_CLIP_START,
    }
    assert page_command_ids(view, LAYER) == ("text_layer.add_clip", "text_layer.delete")


@pytest.mark.parametrize("locked", (False, True))
def test_a_listed_clip_opens_its_own_page(controls, locked: bool) -> None:
    lock_text(controls.session, locked)
    row = RowDescriptor(RowKind.TEXT_LAYER_CLIP, text_layer=A, clip_index=1)
    assert apply_field_action(controls, row)
    assert _open_id(controls) == CLIP
    assert controls.shell_focus.region is ShellRegion.INSPECTOR
    assert controls.shell_focus.inspector_cursor.kind is RowKind.TEXT_CLIP_INDEX
    assert _selected(controls) == {(A, 3.0)}
    assert format_row_value(
        _view(controls), RowDescriptor(RowKind.TEXT_CLIP_INDEX, text_layer=A)
    ) == "2 of 3"
    # The page outlives a frame, and Back returns to the layer.
    controls.navigator.reconcile()
    controls.tick(0.1)
    assert _open_id(controls) == CLIP
    controls.navigator.follow_link(LAYER)
    assert _open_id(controls) == LAYER


def test_clip_pages_have_their_own_tabs_and_title(controls) -> None:
    session = controls.session
    select_clip(session, A, 3.0)
    tabs = page_tabs(session, CLIP_STYLE)
    assert [(tab.label, tab.active) for tab in tabs] == [
        ("Main", False),
        ("Style", True),
        ("Placement", False),
        ("Animation", False),
    ]
    assert tabs[0].page_id == CLIP
    title = page_title(session, set(), CLIP_STYLE, 0.0)
    assert title == "Layers > TXT: Lyrics > Clip 2 > Style"
    assert title_crumb_targets(CLIP_STYLE, title) == ("layers", LAYER, CLIP, CLIP_STYLE)
    # With none selected it follows the playhead, as the page does.
    clear_clip_selection(session)
    assert page_title(session, set(), CLIP, 21.0) == "Layers > TXT: Lyrics > Clip 3"
    controls.text_layers.select_all_clips("text_1")
    assert page_title(session, set(), CLIP, 0.0) == "Layers > TXT: Lyrics > 3 clips"
    # The layer's row stands for them in the navigator, and stays closed.
    controls.shell_focus.nav_expanded.discard(LAYER)
    controls.navigator.select(CLIP_STYLE)
    assert controls.navigator.lit_row_id() == LAYER
    assert LAYER not in controls.shell_focus.nav_expanded


@pytest.mark.parametrize("page", ("style", "placement", "animation"))
def test_a_layers_look_page_selects_every_clip(controls, page: str) -> None:
    select_clip(controls.session, B, 30.0)
    controls.navigator.select(text_page_node_id(A, page))
    assert _selected(controls) == {(A, start) for start in STARTS}
    view = _view(controls)
    rows = _rows(controls, text_page_node_id(A, page))
    assert rows[1].kind is RowKind.TEXT_LAYER_EVERY_CLIP
    assert format_row_value(view, rows[1]) == "all 3"
    assert page_command_ids(view, text_page_node_id(A, page)) == ()


def test_an_edit_on_a_layers_look_page_changes_every_clip(controls) -> None:
    before = _sizes(controls)
    controls.navigator.select(LAYER_STYLE)
    controls.text_layers.layer("text_1").step_number("body_font_size", 2)
    assert _sizes(controls) == [size + 2 for size in before]
    controls.undo()
    controls.tick(0.1)
    assert _sizes(controls) == before
    assert _open_id(controls) == LAYER_STYLE


def test_back_to_a_layers_look_page_selects_every_clip_again(controls) -> None:
    controls.navigator.select(LAYER_STYLE)
    controls.open_text_clip(A, 0)
    assert _selected(controls) == {(A, 1.0)}
    controls.navigator.show_in_place(LAYER_STYLE)
    assert _selected(controls) == {(A, start) for start in STARTS}


def test_a_look_page_follows_a_narrower_selection(controls) -> None:
    controls.navigator.select(LAYER_STYLE)
    select_clip(controls.session, A, 3.0)
    controls.tick(0.1)
    assert _open_id(controls) == CLIP_STYLE
    # A selection on the layer's own page leaves it there.
    controls.navigator.select(LAYER)
    select_clip(controls.session, A, 1.0)
    controls.tick(0.1)
    assert _open_id(controls) == LAYER


def test_a_take_holds_the_selection_and_the_page_says_so(controls) -> None:
    controls.session.timeline.recording = True
    controls.navigator.select(LAYER_STYLE)
    controls.tick(0.1)
    assert _selected(controls) == set()
    row = RowDescriptor(RowKind.TEXT_LAYER_EVERY_CLIP, text_layer=A)
    assert format_row_value(_view(controls), row) == "1 of 3"
    controls.session.timeline.recording = False
    controls.tick(0.1)
    assert format_row_value(_view(controls), row) == "all 3"


def test_deleting_the_last_clip_returns_to_the_layer(controls) -> None:
    controls.navigator.select(row_node_id(B))
    controls.open_text_clip(B, 0)
    controls.delete_text_clip(B)
    controls.modal_host.handle_keydown(keydown(pygame.K_LEFT))
    controls.modal_host.handle_keydown(keydown(pygame.K_RETURN))
    assert controls.session.text.text_layers[1].clips == ()
    controls.tick(0.1)
    assert _open_id(controls) == row_node_id(B)
    # With no clips, a look page has only a button to add one.
    page = text_page_node_id(B, "style")
    controls.navigator.select(page)
    controls.tick(0.1)
    assert _open_id(controls) == page
    assert page_command_ids(_view(controls), page) == ("text_layer.add_clip",)
