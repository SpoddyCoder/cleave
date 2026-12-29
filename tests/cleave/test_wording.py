"""The words Cleave shows: names it no longer uses are nowhere on screen."""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from pathlib import Path

import cleave

_SOURCE = Path(cleave.__file__).parent
_OVERLAY = re.compile(r"\boverlays?\b", re.IGNORECASE)
_OLD_CUT_NAMES = re.compile(r"\bclip cuts\b|\bset cut type\b", re.IGNORECASE)
_CARD = re.compile(r"\bcards?\b", re.IGNORECASE)
# What still goes by the word: the Mixer's cards, a graphics card, and the one
# menu item, which its help names.
_CARD_ALLOWED = re.compile(r"mixer|graphics card|credits card", re.IGNORECASE)
_CARD_FILES = ("viz/row_specs/mixer.py", "viz/shell_inspector")
# Neither is about text on the picture.
_ALLOWED = (
    "plain overlay; black is see-through",
    "overlay upload skip requires a previously uploaded texture",
)


def _shown_strings(source: str) -> Iterator[str]:
    """Every string that could be read as words: a phrase, or a capitalised
    label. Docstrings and one-word ids are left out."""
    tree = ast.parse(source)
    docstrings = {
        id(node.value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
    }
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and id(node) not in docstrings
            and (" " in node.value or node.value[:1].isupper())
        ):
            yield node.value


def _shown_with(pattern: re.Pattern[str]) -> list[tuple[str, str]]:
    """The file and words of every shown string that *pattern* finds."""
    return [
        (str(path.relative_to(_SOURCE)), text)
        for path in sorted(_SOURCE.rglob("*.py"))
        for text in _shown_strings(path.read_text(encoding="utf-8"))
        if pattern.search(text)
    ]


def test_nothing_on_screen_mentions_the_overlay() -> None:
    found = [
        (path, text)
        for path, text in _shown_with(_OVERLAY)
        if not text.startswith(_ALLOWED)
    ]
    assert found == []


def test_visualizer_cuts_go_by_one_name() -> None:
    assert _shown_with(_OLD_CUT_NAMES) == []


def test_no_text_layer_goes_by_card() -> None:
    found = [
        (path, text)
        for path, text in _shown_with(_CARD)
        if not path.startswith(_CARD_FILES) and not _CARD_ALLOWED.search(text)
    ]
    assert found == []
    named = {path for path, text in _shown_with(re.compile("credits card", re.IGNORECASE))}
    assert named == {"viz/layer_row_menu.py", "viz/row_specs/track.py"}
