"""The words Cleave shows: text layers are never called the overlay."""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from pathlib import Path

import cleave

_SOURCE = Path(cleave.__file__).parent
_OVERLAY = re.compile(r"\boverlays?\b", re.IGNORECASE)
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


def test_nothing_on_screen_mentions_the_overlay() -> None:
    found = [
        f"{path.relative_to(_SOURCE)}: {text}"
        for path in sorted(_SOURCE.rglob("*.py"))
        for text in _shown_strings(path.read_text(encoding="utf-8"))
        if _OVERLAY.search(text) and not text.startswith(_ALLOWED)
    ]
    assert found == []
