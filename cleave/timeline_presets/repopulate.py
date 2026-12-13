"""What Generate timeline does with the preset lists of the clips it builds.

Applies to layers whose presets change on each clip: every generated clip
needs a preset of its own, dealt from the layer's preset list. A choice that
picks new presets from a folder takes them from the preset folder Generate
gives each layer (``TimelinePresetDirectory``).
"""

from __future__ import annotations

from typing import Literal

TimelinePresetRepopulate = Literal[
    "keep",
    "top up",
    "directory random",
    "directory sequential",
    "cue roles",
]

DEFAULT_TIMELINE_PRESET_REPOPULATE: TimelinePresetRepopulate = "keep"
# The choice the dialog starts on when no layer has a list to keep.
NEW_LIST_TIMELINE_PRESET_REPOPULATE: TimelinePresetRepopulate = "directory random"

TIMELINE_PRESET_REPOPULATE_OPTIONS: tuple[TimelinePresetRepopulate, ...] = (
    "keep",
    "top up",
    "directory random",
    "directory sequential",
    "cue roles",
)

# Choices that build on the layer's own list, offered only when one has a list.
KEEP_LIST_REPOPULATES: frozenset[TimelinePresetRepopulate] = frozenset(
    {"keep", "top up"}
)


_DISPLAY: dict[TimelinePresetRepopulate, str] = {
    "keep": "use current list",
    "top up": "use current list, top up from folder",
    "directory random": "new, shuffled from folder",
    "directory sequential": "new, in order from folder",
    "cue roles": "new, by clip roles",
}


def timeline_preset_repopulate_display(
    mode: TimelinePresetRepopulate,
) -> str:
    """The dialog label for *mode*; an unknown mode shows the default's."""
    return _DISPLAY.get(mode, _DISPLAY[DEFAULT_TIMELINE_PRESET_REPOPULATE])


TimelinePresetDirectory = Literal["current", "inside", "library", "favourites"]

DEFAULT_TIMELINE_PRESET_DIRECTORY: TimelinePresetDirectory = "current"

TIMELINE_PRESET_DIRECTORY_OPTIONS: tuple[TimelinePresetDirectory, ...] = (
    "current",
    "inside",
    "library",
    "favourites",
)

_DIRECTORY_DISPLAY: dict[TimelinePresetDirectory, str] = {
    "current": "current directory",
    "inside": "inside current directory",
    "library": "anywhere in the library",
    "favourites": "my favourites",
}


def timeline_preset_directory_display(source: TimelinePresetDirectory) -> str:
    """The dialog label for *source*; an unknown source shows the default's."""
    return _DIRECTORY_DISPLAY.get(
        source, _DIRECTORY_DISPLAY[DEFAULT_TIMELINE_PRESET_DIRECTORY]
    )
