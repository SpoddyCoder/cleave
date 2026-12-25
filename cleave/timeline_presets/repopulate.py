"""What Generate timeline does with the preset lists of the clips it builds.

Applies to layers whose presets change on each clip: every generated clip
needs a preset of its own, dealt from the layer's preset list. A choice that
picks new presets from a folder takes them from the preset folder Generate
gives each layer (``TimelinePresetDirectory``).
"""

from __future__ import annotations

from typing import Literal

TimelinePresetRepopulate = Literal[
    "directory random",
    "directory sequential",
    "keep",
    "top up",
]

DEFAULT_TIMELINE_PRESET_REPOPULATE: TimelinePresetRepopulate = "directory random"

# The new lists first, then the choices that build on the layer's own list.
TIMELINE_PRESET_REPOPULATE_OPTIONS: tuple[TimelinePresetRepopulate, ...] = (
    "directory random",
    "directory sequential",
    "keep",
    "top up",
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
}


def timeline_preset_repopulate_display(
    mode: TimelinePresetRepopulate,
) -> str:
    """The dialog label for *mode*; an unknown mode shows the default's."""
    return _DISPLAY.get(mode, _DISPLAY[DEFAULT_TIMELINE_PRESET_REPOPULATE])


TimelinePresetDirectory = Literal["library", "favourites", "current"]

DEFAULT_TIMELINE_PRESET_DIRECTORY: TimelinePresetDirectory = "library"

ENOUGH_FAVOURITES = 30
"""From this many usable favourites, preset folder starts on my favourites; a
tag needs as many for Generate to pick it. Fewer would repeat too often."""


def default_timeline_preset_directory(favourites: int) -> TimelinePresetDirectory:
    """The preset folder Generate starts on with *favourites* usable favourites."""
    if favourites >= ENOUGH_FAVOURITES:
        return "favourites"
    return DEFAULT_TIMELINE_PRESET_DIRECTORY


TIMELINE_PRESET_DIRECTORY_OPTIONS: tuple[TimelinePresetDirectory, ...] = (
    "library",
    "favourites",
    "current",
)

_DIRECTORY_DISPLAY: dict[TimelinePresetDirectory, str] = {
    "current": "current directory",
    "library": "anywhere in the library",
    "favourites": "my favourites",
}


def timeline_preset_directory_display(source: TimelinePresetDirectory) -> str:
    """The dialog label for *source*; an unknown source shows the default's."""
    return _DIRECTORY_DISPLAY.get(
        source, _DIRECTORY_DISPLAY[DEFAULT_TIMELINE_PRESET_DIRECTORY]
    )
