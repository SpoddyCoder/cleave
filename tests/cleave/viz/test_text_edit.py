"""Caret, selection, and clipboard editing shared by every text field."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

import pygame
import pytest

from cleave.viz import system_clipboard
from cleave.viz.text_edit import (
    apply_text_edit_key,
    apply_text_shortcut,
    insert_text_at_caret,
    paste_text,
    selected_text,
    selection_range,
    set_caret,
    word_bounds,
    word_left,
    word_right,
)

_SHIFT = pygame.KMOD_SHIFT
_CTRL = pygame.KMOD_CTRL


@dataclass
class _Field:
    draft: str
    caret_index: int = 0
    anchor_index: int | None = None
    editing: bool = True
    error: str | None = None
    caret_blink_sec: float = 0.0
    single_line: bool = True
    max_length: int | None = None


@pytest.fixture
def clipboard() -> Iterator[system_clipboard.MemoryClipboard]:
    board = system_clipboard.MemoryClipboard()
    system_clipboard.set_backend(board)
    yield board
    system_clipboard.set_backend(None)


def test_no_anchor_or_anchor_at_caret_selects_nothing() -> None:
    field = _Field("abc", caret_index=2)
    assert selection_range(field) is None
    field.anchor_index = 2
    assert selection_range(field) is None
    field.anchor_index = 0
    assert selection_range(field) == (0, 2)
    assert selected_text(field) == "ab"


def test_shift_arrows_extend_and_a_plain_arrow_collapses_to_that_side() -> None:
    field = _Field("abcdef", caret_index=2)
    apply_text_edit_key(field, pygame.K_RIGHT, mod=_SHIFT)
    apply_text_edit_key(field, pygame.K_RIGHT, mod=_SHIFT)
    assert selection_range(field) == (2, 4)
    apply_text_edit_key(field, pygame.K_LEFT)
    assert selection_range(field) is None
    assert field.caret_index == 2


def test_home_and_end_extend_with_shift() -> None:
    field = _Field("abcdef", caret_index=3)
    apply_text_edit_key(field, pygame.K_HOME, mod=_SHIFT)
    assert selection_range(field) == (0, 3)
    apply_text_edit_key(field, pygame.K_END)
    assert field.caret_index == 6
    assert selection_range(field) is None


def test_home_and_end_stay_on_the_line_in_a_multi_line_field() -> None:
    field = _Field("one\ntwo\nthree", caret_index=5, single_line=False)
    apply_text_edit_key(field, pygame.K_HOME)
    assert field.caret_index == 4
    apply_text_edit_key(field, pygame.K_END)
    assert field.caret_index == 7
    apply_text_edit_key(field, pygame.K_END, mod=_CTRL)
    assert field.caret_index == len(field.draft)


def test_shift_down_selects_to_the_next_line() -> None:
    field = _Field("one\ntwo", caret_index=1, single_line=False)
    apply_text_edit_key(field, pygame.K_DOWN, mod=_SHIFT)
    assert selection_range(field) == (1, 5)


def test_ctrl_arrows_step_by_word() -> None:
    text = "fade in, slowly"
    assert word_right(text, 0) == 5
    assert word_right(text, 5) == 7
    assert word_left(text, len(text)) == 9
    assert word_left(text, 9) == 7
    field = _Field(text, caret_index=0)
    apply_text_edit_key(field, pygame.K_RIGHT, mod=_CTRL | _SHIFT)
    assert selected_text(field) == "fade "


def test_backspace_and_delete_remove_the_selection_or_one_character() -> None:
    field = _Field("abcdef", caret_index=4, anchor_index=1)
    apply_text_edit_key(field, pygame.K_DELETE)
    assert (field.draft, field.caret_index) == ("aef", 1)
    apply_text_edit_key(field, pygame.K_DELETE)
    assert (field.draft, field.caret_index) == ("af", 1)
    apply_text_edit_key(field, pygame.K_BACKSPACE)
    assert (field.draft, field.caret_index) == ("f", 0)


def test_ctrl_backspace_deletes_a_word() -> None:
    field = _Field("one two", caret_index=7)
    apply_text_edit_key(field, pygame.K_BACKSPACE, mod=_CTRL)
    assert field.draft == "one "


def test_typing_replaces_the_selection() -> None:
    field = _Field("hello world", caret_index=11, anchor_index=6)
    insert_text_at_caret(field, "there")
    assert field.draft == "hello there"
    assert selection_range(field) is None


def test_set_caret_extends_from_where_the_caret_was() -> None:
    field = _Field("abcdef", caret_index=1)
    set_caret(field, 4, extend=True)
    assert selection_range(field) == (1, 4)
    set_caret(field, 2)
    assert selection_range(field) is None


def test_word_bounds_for_a_double_click() -> None:
    assert word_bounds("one two", 5) == (4, 7)
    assert word_bounds("one two", 3) == (3, 4)
    assert word_bounds("a\nbc", 3) == (2, 4)
    assert word_bounds("", 0) == (0, 0)


def test_select_all_copy_and_cut(clipboard: system_clipboard.MemoryClipboard) -> None:
    field = _Field("abc", caret_index=1)
    assert apply_text_shortcut(field, pygame.K_a, _CTRL)
    assert selection_range(field) == (0, 3)
    assert apply_text_shortcut(field, pygame.K_c, _CTRL)
    assert clipboard.text == "abc"
    assert field.draft == "abc"
    assert apply_text_shortcut(field, pygame.K_x, _CTRL)
    assert field.draft == ""


def test_copy_with_nothing_selected_keeps_the_clipboard(
    clipboard: system_clipboard.MemoryClipboard,
) -> None:
    clipboard.text = "kept"
    field = _Field("abc", caret_index=1)
    assert apply_text_shortcut(field, pygame.K_c, _CTRL)
    assert clipboard.text == "kept"


def test_paste_replaces_the_selection(clipboard: system_clipboard.MemoryClipboard) -> None:
    clipboard.text = "XY"
    field = _Field("abcd", caret_index=3, anchor_index=1)
    assert apply_text_shortcut(field, pygame.K_v, _CTRL)
    assert (field.draft, field.caret_index) == ("aXYd", 3)


def test_paste_of_an_empty_clipboard_changes_nothing(
    clipboard: system_clipboard.MemoryClipboard,
) -> None:
    field = _Field("abcd", caret_index=3, anchor_index=1)
    assert apply_text_shortcut(field, pygame.K_v, _CTRL)
    assert field.draft == "abcd"


def test_paste_keeps_line_breaks_only_in_a_multi_line_field() -> None:
    assert paste_text("a\r\nb\tc", single_line=True) == "a b c"
    assert paste_text("a\r\nb", single_line=False) == "a\nb"


def test_letters_without_ctrl_are_not_shortcuts() -> None:
    field = _Field("abc")
    assert not apply_text_shortcut(field, pygame.K_a, 0)
    assert not apply_text_shortcut(field, pygame.K_z, _CTRL)


def test_a_field_takes_no_more_than_its_longest_length() -> None:
    field = _Field("Chorus", 6, max_length=9)
    insert_text_at_caret(field, " two")
    assert (field.draft, field.caret_index) == ("Chorus tw", 9)
    insert_text_at_caret(field, "o")
    assert field.draft == "Chorus tw"
    # Typing over a selection has the room it frees.
    field.anchor_index = 0
    insert_text_at_caret(field, "Verse")
    assert field.draft == "Verse"
