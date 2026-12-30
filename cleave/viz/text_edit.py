"""Caret, selection, and draft editing shared by every text field.

The selection runs from ``anchor_index`` to ``caret_index``; no anchor, or
one at the caret, means nothing is selected.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

import pygame

from cleave.viz import system_clipboard
from cleave.viz.key_repeat import mod_ctrl, mod_shift


@dataclass(frozen=True)
class TextPointer:
    """A press, drag, or double-click inside an open text field.

    *index* is the caret position under the pointer. *extend* keeps the
    selection's other end (Shift+click, or a drag); *word* selects the word.
    """

    index: int
    extend: bool = False
    word: bool = False


class TextEditing(Protocol):
    """State the editing helpers read and write."""

    draft: str
    caret_index: int
    anchor_index: int | None
    editing: bool
    error: str | None
    caret_blink_sec: float

    @property
    def single_line(self) -> bool: ...

    @property
    def max_length(self) -> int | None:
        """The most characters it takes, or None for any number."""


def text_field_lines(
    draft: str,
    *,
    single_line: bool,
    wrap: Callable[[str], list[str]] | None = None,
) -> list[str]:
    """Visual lines for caret movement: wrap when provided, else ``split("\\n")``."""
    if single_line:
        return [draft]
    if wrap is not None:
        lines = wrap(draft)
        return lines if lines else [""]
    return draft.split("\n")


def caret_line_column(
    text: str, lines: list[str], caret_index: int
) -> tuple[int, int]:
    """Map caret_index in *text* to (line, column) in wrapped *lines*.

    Hard newlines sit at the end of the preceding visual line. Spaces dropped
    at wrap points sit at the end of the line before the wrap.
    """
    caret_index = max(0, min(caret_index, len(text)))
    if not lines:
        return 0, 0
    if not text:
        return 0, 0

    src = 0
    last_i = len(lines) - 1
    for line_i, line in enumerate(lines):
        if not line:
            if caret_index <= src:
                return line_i, 0
            if src < len(text) and text[src] == "\n":
                src += 1
                continue
            return line_i, 0

        while (
            src < len(text)
            and text[src].isspace()
            and text[src] != "\n"
            and not text.startswith(line, src)
        ):
            if caret_index == src:
                return line_i, 0
            src += 1

        line_start = src
        if text.startswith(line, src):
            src += len(line)
        else:
            found = text.find(line, src)
            newline = text.find("\n", src)
            if found >= 0 and (newline < 0 or found <= newline):
                line_start = found
                src = found + len(line)
            else:
                src = min(len(text), src + len(line))
        line_end = src

        if line_start <= caret_index <= line_end:
            return line_i, caret_index - line_start

        trail = src
        while (
            trail < len(text)
            and text[trail].isspace()
            and text[trail] != "\n"
        ):
            trail += 1
        if line_end < caret_index < trail:
            return line_i, len(line)

        src = trail
        if src < len(text) and text[src] == "\n":
            if caret_index == src:
                return line_i, len(line)
            src += 1

    return last_i, len(lines[last_i])


def caret_index_for_line_column(
    text: str, lines: list[str], line: int, column: int
) -> int:
    """Source index for *column* on visual *line* in wrapped *lines*."""
    if not lines:
        return 0
    line = max(0, min(line, len(lines) - 1))
    src = 0
    for line_i, line_text in enumerate(lines):
        if not line_text:
            if line_i == line:
                return src
            if src < len(text) and text[src] == "\n":
                src += 1
            continue

        while (
            src < len(text)
            and text[src].isspace()
            and text[src] != "\n"
            and not text.startswith(line_text, src)
        ):
            src += 1

        line_start = src
        if text.startswith(line_text, src):
            src += len(line_text)
        else:
            found = text.find(line_text, src)
            newline = text.find("\n", src)
            if found >= 0 and (newline < 0 or found <= newline):
                line_start = found
                src = found + len(line_text)
            else:
                src = min(len(text), src + len(line_text))
        line_end = src

        if line_i == line:
            return min(line_start + max(0, column), line_end)

        trail = src
        while (
            trail < len(text)
            and text[trail].isspace()
            and text[trail] != "\n"
        ):
            trail += 1
        src = trail
        if src < len(text) and text[src] == "\n":
            src += 1

    return len(text)


def selection_range(state: TextEditing) -> tuple[int, int] | None:
    """The selected span as (start, end), or None when nothing is selected."""
    anchor = state.anchor_index
    if anchor is None or anchor == state.caret_index:
        return None
    return min(anchor, state.caret_index), max(anchor, state.caret_index)


def selected_text(state: TextEditing) -> str:
    span = selection_range(state)
    return "" if span is None else state.draft[span[0] : span[1]]


def set_caret(state: TextEditing, index: int, *, extend: bool = False) -> None:
    """Move the caret. *extend* keeps (or starts) a selection from where it was."""
    index = max(0, min(index, len(state.draft)))
    if extend:
        if state.anchor_index is None:
            state.anchor_index = state.caret_index
    else:
        state.anchor_index = None
    state.caret_index = index
    reset_caret_blink(state)


def select_all(state: TextEditing) -> None:
    state.anchor_index = 0
    state.caret_index = len(state.draft)
    reset_caret_blink(state)


def select_range(state: TextEditing, start: int, end: int) -> None:
    """Select *start* to *end*, caret at *end*."""
    size = len(state.draft)
    state.anchor_index = max(0, min(start, size))
    state.caret_index = max(0, min(end, size))
    reset_caret_blink(state)


def delete_selection(state: TextEditing) -> bool:
    """Remove the selected text. False when nothing was selected."""
    span = selection_range(state)
    state.anchor_index = None
    if span is None:
        return False
    start, end = span
    state.draft = state.draft[:start] + state.draft[end:]
    state.caret_index = start
    state.error = None
    reset_caret_blink(state)
    return True


def _is_word(ch: str) -> bool:
    return ch.isalnum() or ch == "_"


def word_bounds(text: str, index: int) -> tuple[int, int]:
    """The word, or run of spaces or punctuation, at *index*, for a double-click."""
    if not text:
        return 0, 0
    index = max(0, min(index, len(text) - 1))
    if text[index] == "\n":
        return index, index
    kind = _char_kind(text[index])
    start = index
    while start > 0 and text[start - 1] != "\n" and _char_kind(text[start - 1]) == kind:
        start -= 1
    end = index + 1
    while end < len(text) and text[end] != "\n" and _char_kind(text[end]) == kind:
        end += 1
    return start, end


def _char_kind(ch: str) -> int:
    if ch.isspace():
        return 0
    return 1 if _is_word(ch) else 2


def word_left(text: str, index: int) -> int:
    """Start of the word before *index*, skipping spaces first."""
    index = max(0, min(index, len(text)))
    while index > 0 and text[index - 1].isspace():
        index -= 1
    if index > 0 and not _is_word(text[index - 1]):
        return index - 1
    while index > 0 and _is_word(text[index - 1]):
        index -= 1
    return index


def word_right(text: str, index: int) -> int:
    """Start of the next word after *index*."""
    index = max(0, min(index, len(text)))
    if index < len(text) and not text[index].isspace():
        if _is_word(text[index]):
            while index < len(text) and _is_word(text[index]):
                index += 1
        else:
            index += 1
    while index < len(text) and text[index].isspace():
        index += 1
    return index


def _vertical_target(
    state: TextEditing,
    delta: int,
    wrap: Callable[[str], list[str]] | None,
) -> int | None:
    """Caret index one visual line up or down, or None at the edge."""
    if state.single_line:
        return None
    lines = text_field_lines(state.draft, single_line=False, wrap=wrap)
    line, column = caret_line_column(state.draft, lines, state.caret_index)
    target = line + delta
    if target < 0 or target >= len(lines):
        return None
    dest_col = min(column, len(lines[target]))
    return caret_index_for_line_column(state.draft, lines, target, dest_col)


def _line_edge(
    state: TextEditing,
    *,
    end: bool,
    wrap: Callable[[str], list[str]] | None,
) -> int:
    """Start or end of the caret's visual line (the whole field when single-line)."""
    if state.single_line:
        return len(state.draft) if end else 0
    lines = text_field_lines(state.draft, single_line=False, wrap=wrap)
    line, _column = caret_line_column(state.draft, lines, state.caret_index)
    column = len(lines[line]) if end else 0
    return caret_index_for_line_column(state.draft, lines, line, column)


TEXT_EDIT_REPEAT_KEYS = frozenset(
    {
        pygame.K_LEFT,
        pygame.K_RIGHT,
        pygame.K_UP,
        pygame.K_DOWN,
        pygame.K_BACKSPACE,
        pygame.K_DELETE,
    }
)


TEXT_EDIT_KEYS = TEXT_EDIT_REPEAT_KEYS | {pygame.K_HOME, pygame.K_END}


_CARET_BLINK_CYCLE_SEC = 1.0


_CARET_BLINK_VISIBLE_SEC = 0.5


def reset_caret_blink(state: TextEditing) -> None:
    state.caret_blink_sec = 0.0


def text_caret_visible(state: TextEditing) -> bool:
    if not state.editing:
        return False
    return (state.caret_blink_sec % _CARET_BLINK_CYCLE_SEC) < _CARET_BLINK_VISIBLE_SEC


def insert_text_at_caret(state: TextEditing, text: str) -> None:
    """Insert *text* at the caret, replacing any selection. What does not fit
    a field with a longest length is left out."""
    delete_selection(state)
    if state.max_length is not None:
        text = text[: max(0, state.max_length - len(state.draft))]
    caret = state.caret_index
    state.draft = state.draft[:caret] + text + state.draft[caret:]
    state.caret_index = caret + len(text)
    state.error = None
    reset_caret_blink(state)


def apply_text_edit_key(
    state: TextEditing,
    key: int,
    wrap: Callable[[str], list[str]] | None = None,
    *,
    mod: int = 0,
) -> None:
    """A caret move or delete key. Shift extends the selection; Ctrl works by word."""
    reset_caret_blink(state)
    shift = mod_shift(mod)
    by_word = mod_ctrl(mod)
    text = state.draft
    caret = state.caret_index
    if key in (pygame.K_BACKSPACE, pygame.K_DELETE):
        if delete_selection(state):
            return
        if key == pygame.K_BACKSPACE:
            start = word_left(text, caret) if by_word else max(0, caret - 1)
            end = caret
        else:
            start = caret
            end = word_right(text, caret) if by_word else min(len(text), caret + 1)
        if start == end:
            return
        state.draft = text[:start] + text[end:]
        state.caret_index = start
        state.error = None
        return
    span = selection_range(state)
    target: int | None
    if key == pygame.K_LEFT:
        if span is not None and not shift:
            target = span[0]
        else:
            target = word_left(text, caret) if by_word else max(0, caret - 1)
    elif key == pygame.K_RIGHT:
        if span is not None and not shift:
            target = span[1]
        else:
            target = word_right(text, caret) if by_word else min(len(text), caret + 1)
    elif key in (pygame.K_HOME, pygame.K_END):
        end = key == pygame.K_END
        if by_word:
            target = len(text) if end else 0
        else:
            target = _line_edge(state, end=end, wrap=wrap)
    elif key in (pygame.K_UP, pygame.K_DOWN):
        target = _vertical_target(state, -1 if key == pygame.K_UP else 1, wrap)
        if target is None:
            if not shift:
                state.anchor_index = None
            return
    else:
        return
    set_caret(state, target, extend=shift)


def apply_text_shortcut(
    state: TextEditing,
    key: int,
    mod: int,
    *,
    clean: Callable[[str], str] | None = None,
) -> bool:
    """Ctrl+A, Ctrl+X, Ctrl+C, and Ctrl+V. True when *key* was one of them.

    Paste replaces the selection. A single-line field turns line breaks into
    spaces; *clean* then filters what is left (the preset browser drops
    characters it would not take as typing).
    """
    if not mod_ctrl(mod):
        return False
    if key == pygame.K_a:
        select_all(state)
        return True
    if key in (pygame.K_c, pygame.K_x):
        text = selected_text(state)
        if text:
            system_clipboard.put_text(text)
            if key == pygame.K_x:
                delete_selection(state)
        return True
    if key == pygame.K_v:
        pasted = paste_text(system_clipboard.get_text(), single_line=state.single_line)
        if clean is not None:
            pasted = clean(pasted)
        if pasted:
            insert_text_at_caret(state, pasted)
        return True
    return False


def paste_text(text: str, *, single_line: bool) -> str:
    """Clipboard text as a field takes it: one line breaks style, no tabs."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")
    if single_line:
        text = text.replace("\n", " ")
    return text
