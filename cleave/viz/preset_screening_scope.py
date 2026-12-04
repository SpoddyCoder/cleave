"""Which presets Screen presets looks at.

A ``ScreeningScope`` names a set of presets and gathers their paths when asked,
so the dialog's estimate follows the library as it is when the dialog opens.
``dialog_scope_groups`` lists the choices the Screen presets dialog offers
when it is opened from a menu or button, as groups: the dialog picks a group
(All presets, Layers, Pack, Favourites, Role), then one of its options.
``layer_folder_scope``, ``layer_list_scope``, ``folder_scope``, and
``collection_scope`` are the fixed scopes a right-click opens it on.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from cleave.cue_roles import CUE_ROLES
from cleave.preset_library import (
    FavouriteTag,
    PresetCollection,
    PresetLibrary,
    collection_label,
)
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


def folder_scope(library: PresetLibrary, folder: Path, label: str) -> ScreeningScope:
    """Every indexed preset in *folder* and the folders under it."""
    return ScreeningScope(
        f"dir:{folder.resolve()}", label, lambda: _paths_under(library, folder)
    )


def collection_scope(library: PresetLibrary, collection: PresetCollection) -> ScreeningScope:
    """The presets in a library collection: favourites, a tag, or a role."""
    key = collection.name if isinstance(collection, FavouriteTag) else collection
    return ScreeningScope(
        f"collection:{key}",
        collection_label(collection, full=True),
        lambda: library.collection_paths(collection),
    )


@dataclass(frozen=True)
class ScopeGroup:
    """One choice of the dialog's Presets field, and the options under it.

    ``field_label`` names the second field that picks an option; a group
    without one (All presets, or a fixed scope) has a single option.
    ``options`` pairs each option's name in that field with its scope.
    """

    id: str
    label: str
    options: tuple[tuple[str, ScreeningScope], ...]
    field_label: str | None = None
    help: str = ""


def fixed_scope_group(scope: ScreeningScope) -> ScopeGroup:
    """A dialog opened on one scope: a single group with nothing to pick."""
    return ScopeGroup("fixed", scope.label, ((scope.label, scope),))


def preset_packs(library: PresetLibrary, preset_root: Path) -> tuple[Path, ...]:
    """The top-level folders of the presets folder that hold indexed presets,
    by name ignoring case."""
    root = preset_root.resolve()
    names: set[str] = set()
    for path in library.indexed_paths():
        try:
            parts = path.relative_to(root).parts
        except ValueError:
            continue
        if len(parts) > 1:
            names.add(parts[0])
    return tuple(root / name for name in sorted(names, key=str.casefold))


def dialog_scope_groups(
    session: TuningSession, library: PresetLibrary, preset_root: Path
) -> tuple[ScopeGroup, ...]:
    """All presets; Layers (all, then each); Pack (each top-level folder);
    Favourites (all, then each tag); Role (each). Layers and Pack are left
    out when there are none."""
    groups = [
        ScopeGroup(
            ALL_PRESETS_ID,
            "All presets",
            (("All presets", all_presets_scope(library)),),
            help="Your whole library.",
        )
    ]
    slots = tuple(session.layer_z_order)
    if slots:
        groups.append(
            ScopeGroup(
                "layers",
                "Layers",
                (
                    ("All layers", all_layers_scope(session, library)),
                    *(
                        (_layer_name(session, slot), layer_scope(session, library, slot))
                        for slot in slots
                    ),
                ),
                field_label="Layer",
                help="The folder each layer is browsing and its preset list, "
                "for every layer or one.",
            )
        )
    packs = preset_packs(library, preset_root)
    if packs:
        groups.append(
            ScopeGroup(
                "pack",
                "Pack",
                tuple((pack.name, folder_scope(library, pack, pack.name)) for pack in packs),
                field_label="Pack",
                help="One preset pack: a folder at the top of your presets folder.",
            )
        )
    collections: list[PresetCollection] = [
        "all_favourites",
        *(FavouriteTag(tag) for tag in library.tags()),
    ]
    groups.append(
        ScopeGroup(
            "favourites",
            "Favourites",
            tuple(
                (collection_label(collection), collection_scope(library, collection))
                for collection in collections
            ),
            field_label="Favourites",
            help="Your favourites, all of them or those with one tag.",
        )
    )
    groups.append(
        ScopeGroup(
            "role",
            "Role",
            tuple((role, collection_scope(library, role)) for role in CUE_ROLES),
            field_label="Role",
            help="The presets you gave one role.",
        )
    )
    return tuple(groups)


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
    return _paths_under(library, playlist.current_dir)


def _paths_under(library: PresetLibrary, folder: Path) -> tuple[Path, ...]:
    prefix = os.path.join(str(folder.resolve()), "")
    return tuple(p for p in library.indexed_paths() if str(p).startswith(prefix))


def _list_paths(session: TuningSession, slot: str) -> tuple[Path, ...]:
    return tuple(entry_paths(session.layers[slot].preset_list))


def _unique(paths: Iterable[Path]) -> tuple[Path, ...]:
    return tuple(dict.fromkeys(paths))
