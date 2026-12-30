"""What layers are called: ``VIZ 1: Drums`` and ``TXT 1: Chorus``.

A visualizer's number is its place in the stack, which is also the key that
opens its page and plays it in a take. Its name is its driving stem's until the
user types one. A text layer's number is its place among the text, counted from
the front. No key goes with it; it keeps the names of both kinds lined up. The
timeline strip has less room, so it shortens the tags: ``V1: Drums`` and
``T1: Chorus``.
"""

from __future__ import annotations

from cleave.stems import StemSource, stem_overlay_header

# The most characters a layer's name takes, so that it fits the strip's row header.
LAYER_NAME_MAX = 9
VISUALIZER_TAG = "VIZ"
TEXT_TAG = "TXT"
STRIP_VISUALIZER_TAG = "V"
STRIP_TEXT_TAG = "T"


def clean_layer_name(name: str) -> str:
    """*name* on one line, and no longer than a name may be."""
    return " ".join(name.split())[:LAYER_NAME_MAX].rstrip()


def shown_layer_name(name: str) -> str:
    """*name* on one line, without the marks that ImGui (``##``) and breadcrumbs
    (``>``) give a meaning. Empty for no name."""
    return " ".join(name.replace("##", "# #").replace(">", "-").split())


def visualizer_name(name: str, stem: StemSource) -> str:
    """A visualizer's own name, or its stem's while it has none."""
    return shown_layer_name(name) or stem_overlay_header(stem)


def own_visualizer_name(name: str, stem: StemSource) -> str:
    """The name to keep for a visualizer when the user types *name*. The stem's
    own name is kept as none, so that it goes on following the stem."""
    name = clean_layer_name(name)
    return "" if name == stem_overlay_header(stem) else name


def visualizer_tag(number: int) -> str:
    """``VIZ 1``, the start of the label."""
    return f"{VISUALIZER_TAG} {number}"


def text_tag(number: int) -> str:
    """``TXT 1``, the start of the label."""
    return f"{TEXT_TAG} {number}"


def visualizer_label(number: int, name: str, stem: StemSource) -> str:
    """``VIZ 1: Drums``, wherever visualizers are listed but the strip."""
    return f"{visualizer_tag(number)}: {visualizer_name(name, stem)}"
