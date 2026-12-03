"""Which presets Screen presets looks at.

A ``ScreeningScope`` names a set of presets and gathers their paths when asked,
so the dialog's estimate follows the library as it is when the dialog opens.
``dialog_scopes`` lists the choices the Screen presets dialog offers when it
is opened from a menu or button; ``layer_folder_scope`` and
``layer_list_scope`` are the fixed scopes a right-click opens it on. A new
kind of scope (a preset pack, a role, a tag) is another function returning a
``ScreeningScope``, added to ``dialog_scopes`` or to a context menu.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from cleave.preset_library import PresetLibrary, collection_label
from cleave.preset_list_entry import entry_paths
from cleave.stems import stem_control_label

if TYPE_CHECKING:
    from cleave.viz.session import TuningSession

ALL_PRESETS_ID = "all"
ALL_LAYERS_ID = "layers"


@dataclass(frozen=True)
class ScreeningScope:
    """A set of presets to check. ``label`` is how the dialog names it."""

    id: str
    label: str
    paths: Callable[[], tuple[Path, ...]]


def all_presets_scope(library: PresetLibrary) -> ScreeningScope:
    return ScreeningScope(ALL_PRESETS_ID, "All presets", library.indexed_paths)


def all_layers_scope(session: TuningSession, library: PresetLibrary) -> ScreeningScope:
    """Every layer's folder and preset list."""

    def paths() -> tuple[Path, ...]:
        return _unique(
            path
            for slot in session.layer_z_order
            for path in (*_folder_paths(session, library, slot), *_list_paths(session, slot))
        )

    return ScreeningScope(ALL_LAYERS_ID, "All layers: folders and preset lists", paths)


def layer_scope(session: TuningSession, library: PresetLibrary, slot: str) -> ScreeningScope:
    """One layer's folder and preset list."""

    def paths() -> tuple[Path, ...]:
        return _unique((*_folder_paths(session, library, slot), *_list_paths(session, slot)))

    return ScreeningScope(
        f"layer:{slot}", f"{_layer_name(session, slot)}: folder and preset list", paths
    )


def layer_folder_scope(
    session: TuningSession, library: PresetLibrary, slot: str
) -> ScreeningScope:
    """The folder or collection one layer is browsing, and the folders under it."""
    return ScreeningScope(
        f"folder:{slot}",
        f"{_layer_name(session, slot)} folder: {_folder_name(session, slot)}",
        lambda: _folder_paths(session, library, slot),
    )


def layer_list_scope(session: TuningSession, slot: str) -> ScreeningScope:
    """The presets in one layer's preset list."""
    return ScreeningScope(
        f"list:{slot}",
        f"{_layer_name(session, slot)} preset list",
        lambda: _list_paths(session, slot),
    )


def dialog_scopes(session: TuningSession, library: PresetLibrary) -> tuple[ScreeningScope, ...]:
    """The choices the dialog offers: all presets, all layers, then each layer."""
    slots = tuple(session.layer_z_order)
    scopes = [all_presets_scope(library)]
    if slots:
        scopes.append(all_layers_scope(session, library))
        scopes.extend(layer_scope(session, library, slot) for slot in slots)
    return tuple(scopes)


def _layer_name(session: TuningSession, slot: str) -> str:
    number = session.layer_z_order.index(slot) + 1
    return f"Layer {number} ({stem_control_label(session.layers[slot].stem)})"


def _folder_name(session: TuningSession, slot: str) -> str:
    playlist = session.layers[slot].playlist
    if playlist.collection is not None:
        return collection_label(playlist.collection, full=True)
    return playlist.current_dir.name or str(playlist.current_dir)


def _folder_paths(
    session: TuningSession, library: PresetLibrary, slot: str
) -> tuple[Path, ...]:
    playlist = session.layers[slot].playlist
    if playlist.collection is not None:
        return library.collection_paths(playlist.collection)
    prefix = os.path.join(str(playlist.current_dir.resolve()), "")
    return tuple(p for p in library.indexed_paths() if str(p).startswith(prefix))


def _list_paths(session: TuningSession, slot: str) -> tuple[Path, ...]:
    return tuple(entry_paths(session.layers[slot].preset_list))


def _unique(paths: Iterable[Path]) -> tuple[Path, ...]:
    return tuple(dict.fromkeys(paths))
