"""Scan Milkdrop preset anchors into playlists and sync config selections."""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from cleave.config import CleaveConfig
from cleave.paths import config_relative_path
from cleave.preset_library import (
    UNFILTERED_CATALOG,
    FavouriteTag,
    PresetCatalog,
    PresetCollection,
    collection_label,
    in_blacklisted,
    in_favourites,
)

if TYPE_CHECKING:
    from cleave.projectm import ProjectM


def dir_has_presets(path: Path) -> bool:
    """True when any ``.milk`` preset exists anywhere under ``path``."""
    return any(path.rglob("*.milk"))


def list_navigable_dirs(parent: Path) -> tuple[Path, ...]:
    """Sorted immediate subdirectories of ``parent`` that contain presets."""
    if not parent.is_dir():
        return ()
    dirs = [
        child
        for child in parent.iterdir()
        if child.is_dir() and not child.name.startswith(".") and dir_has_presets(child)
    ]
    return tuple(sorted(dirs, key=lambda p: p.name))


def milk_files_in_dir(dir: Path) -> tuple[Path, ...]:
    """Non-recursive ``*.milk`` files directly in ``dir``."""
    return tuple(sorted(dir.glob("*.milk")))


NO_PRESETS_LABEL = "NO PRESETS FOUND"


def _plural(count: int, noun: str) -> str:
    return f"{count:,} {noun}" if count == 1 else f"{count:,} {noun}s"


def empty_folder_label(dir: Path, catalog: PresetCatalog = UNFILTERED_CATALOG) -> str:
    """Preset row text for a folder with no visible presets of its own.

    Points the user at the subfolders below when they hold presets, or says the
    folder's own presets are all blacklisted, instead of a bare dead end.
    """
    children = list_navigable_dirs(dir)
    if children:
        below = len(catalog.visible(p.resolve() for p in dir.rglob("*.milk")))
        if below:
            return (
                f"{_plural(len(children), 'subfolder')} below "
                f"({_plural(below, 'preset')})"
            )
    if dir.is_dir() and milk_files_in_dir(dir):
        return "All presets blacklisted"
    return NO_PRESETS_LABEL


def playlist_at_dir(
    dir: Path,
    *,
    index: int = 0,
    catalog: PresetCatalog = UNFILTERED_CATALOG,
) -> PresetPlaylist:
    """Build a playlist for presets directly in ``dir`` (blacklisted ones hidden)."""
    resolved_dir = dir.resolve()
    paths = catalog.visible(p.resolve() for p in milk_files_in_dir(resolved_dir))
    if not paths:
        return PresetPlaylist(
            current_dir=resolved_dir, paths=(), index=0, catalog=catalog
        )
    clamped = index % len(paths)
    return PresetPlaylist(
        current_dir=resolved_dir, paths=paths, index=clamped, catalog=catalog
    )


def playlist_at_collection(
    collection: PresetCollection,
    *,
    current_dir: Path,
    catalog: PresetCatalog,
) -> PresetPlaylist:
    """Build a playlist over a library collection; ``current_dir`` is kept for exit."""
    return PresetPlaylist(
        current_dir=current_dir.resolve(),
        paths=catalog.collection_paths(collection),
        index=0,
        catalog=catalog,
        collection=collection,
    )


def _listed_with(
    paths: tuple[Path, ...], preset: Path, catalog: PresetCatalog
) -> tuple[Path, ...]:
    """*paths* with *preset* among them, in place of another copy of it."""
    if preset in paths:
        return paths
    digest = catalog.hash_of(preset) if paths else None
    others = (
        path for path in paths if digest is None or catalog.hash_of(path) != digest
    )
    return tuple(sorted((*others, preset)))


def move_playlist_to(playlist: PresetPlaylist, folder: Path | PresetCollection) -> None:
    """Browse *folder* with the preset *playlist* is on still selected, listed
    even when it is not in there, so what the layer plays does not change."""
    current = playlist.current
    if isinstance(folder, Path):
        target = playlist_at_dir(folder, catalog=playlist.catalog)
    else:
        target = playlist_at_collection(
            _known_collection(folder, playlist.catalog),
            current_dir=playlist.current_dir,
            catalog=playlist.catalog,
        )
    if current is not None:
        target.paths = _listed_with(target.paths, current, playlist.catalog)
        target.index = target.paths.index(current)
    playlist.replace_with(target)


def _known_collection(
    collection: PresetCollection, catalog: PresetCatalog
) -> PresetCollection:
    """A saved tag as the library spells it; as saved when it has no such tag."""
    if isinstance(collection, FavouriteTag):
        folded = collection.name.casefold()
        for known in catalog.favourite_collections():
            if isinstance(known, FavouriteTag) and known.name.casefold() == folded:
                return known
    return collection


BrowseEntry = Path | PresetCollection


def top_level_entries(
    preset_root: Path, catalog: PresetCatalog
) -> tuple[BrowseEntry, ...]:
    """Library collections, then preset folders directly under ``preset_root``."""
    return (*catalog.collections(), *list_navigable_dirs(preset_root.resolve()))


def _path_at_or_below(path: Path, root: Path) -> bool:
    resolved = path.resolve()
    resolved_root = root.resolve()
    if resolved == resolved_root:
        return True
    try:
        resolved.relative_to(resolved_root)
        return True
    except ValueError:
        return False


def path_under_preset_root(path: Path, preset_root: Path) -> bool:
    """True when ``path`` is ``preset_root`` or a descendant."""
    return _path_at_or_below(path, preset_root)


def _anchor_directory(anchor: Path) -> Path:
    """Directory for browse/playlist when *anchor* is a file or missing ``.milk``."""
    resolved = anchor.resolve()
    if resolved.is_file() or resolved.suffix.lower() == ".milk":
        return resolved.parent
    return resolved


def preset_browse_floor(anchor: Path, preset_root: Path) -> Path:
    """Lowest directory this layer may ascend to when browsing presets."""
    resolved_root = preset_root.resolve()
    base = _anchor_directory(anchor)
    if not _path_at_or_below(base, resolved_root):
        return resolved_root
    try:
        rel = base.relative_to(resolved_root)
    except ValueError:
        return resolved_root
    if not rel.parts:
        return resolved_root
    return (resolved_root / rel.parts[0]).resolve()


def navigable_parent(current_dir: Path, preset_root: Path) -> Path:
    """Parent directory for sibling listing, never above ``preset_root``."""
    parent = current_dir.parent.resolve()
    if _path_at_or_below(parent, preset_root):
        return parent
    return preset_root.resolve()


def _effective_browse_floor(
    current_dir: Path,
    preset_root: Path,
    *,
    browse_floor: Path | None = None,
) -> Path:
    """Floor for ascent clamps; local pack if ``current_dir`` escaped."""
    resolved_root = preset_root.resolve()
    floor = (
        browse_floor if browse_floor is not None else preset_root
    ).resolve()
    resolved = current_dir.resolve()
    if _path_at_or_below(resolved, floor):
        return floor
    return preset_browse_floor(resolved, resolved_root)


def list_browse_siblings(
    current_dir: Path,
    preset_root: Path,
) -> tuple[Path, ...]:
    """Navigable peer dirs for Left/Right (parent clamped at ``preset_root``)."""
    return list_navigable_dirs(navigable_parent(current_dir, preset_root))


def is_top_level_browse_dir(current_dir: Path, preset_root: Path) -> bool:
    """True when ``current_dir`` is a direct child of ``preset_root``."""
    resolved = current_dir.resolve()
    resolved_root = preset_root.resolve()
    if resolved == resolved_root:
        return False
    return resolved.parent.resolve() == resolved_root


def _can_go_parent(
    current_dir: Path,
    preset_root: Path,
    *,
    browse_floor: Path | None = None,
) -> bool:
    """True when Backspace would ascend (same gate as ``go_parent``)."""
    parent = current_dir.parent
    if parent == current_dir:
        return False
    if not _path_at_or_below(parent, preset_root):
        return False
    floor = _effective_browse_floor(
        current_dir, preset_root, browse_floor=browse_floor
    )
    return _path_at_or_below(parent, floor)


def directory_tree_moves(
    current_dir: Path,
    preset_root: Path,
    *,
    browse_floor: Path | None = None,
) -> tuple[bool, bool]:
    """Whether the directory row can move to a parent, and to a child."""
    can_up = _can_go_parent(
        current_dir, preset_root, browse_floor=browse_floor
    )
    can_down = bool(list_navigable_dirs(current_dir))
    return can_up, can_down


@dataclass(frozen=True)
class DirectoryDisplay:
    """Directory row content: path, sibling position, and available tree moves."""

    path: str
    position: str
    can_go_up: bool
    can_go_down: bool


@dataclass
class PresetPlaylist:
    current_dir: Path
    paths: tuple[Path, ...]
    index: int = 0
    catalog: PresetCatalog = field(default=UNFILTERED_CATALOG, repr=False, compare=False)
    collection: PresetCollection | None = None
    _dir_display_root: Path | None = field(default=None, repr=False)
    _dir_display_floor: Path | None = field(default=None, repr=False)
    _dir_display: DirectoryDisplay | None = field(default=None, repr=False)
    _empty_label: str | None = field(default=None, repr=False)

    @property
    def current(self) -> Path | None:
        if not self.paths:
            return None
        return self.paths[self.index]

    def _invalidate_dir_display(self) -> None:
        self._dir_display_root = None
        self._dir_display_floor = None
        self._dir_display = None
        self._empty_label = None

    def empty_label(self) -> str:
        """Preset row text when nothing is selected; cached until the folder changes."""
        if self._empty_label is None:
            self._empty_label = (
                NO_PRESETS_LABEL
                if self.collection is not None
                else empty_folder_label(self.current_dir, self.catalog)
            )
        return self._empty_label

    def _collection_siblings(
        self, preset_root: Path
    ) -> tuple[BrowseEntry, ...]:
        """Left/Right peers: what Favourites holds for a collection inside it,
        else the top level."""
        if in_favourites(self.collection):
            return self.catalog.favourite_collections()
        if in_blacklisted(self.collection):
            return self.catalog.blacklist_collections()
        return top_level_entries(preset_root, self.catalog)

    def _at_top_level(self, preset_root: Path) -> bool:
        """True when Left/Right steps through collections and top-level folders."""
        if self.collection is not None:
            return True
        resolved_root = preset_root.resolve()
        return navigable_parent(self.current_dir, resolved_root) == resolved_root

    def _entry(self) -> BrowseEntry:
        return self.collection if self.collection is not None else self.current_dir.resolve()

    def _compute_dir_display(
        self,
        preset_root: Path,
        *,
        browse_floor: Path | None = None,
    ) -> DirectoryDisplay:
        if self.collection is not None:
            entries = self._collection_siblings(preset_root)
            try:
                position = entries.index(self.collection) + 1
            except ValueError:
                position = 1
            return DirectoryDisplay(
                collection_label(self.collection, full=True),
                f"{position}/{max(len(entries), 1)}",
                in_favourites(self.collection) or in_blacklisted(self.collection),
                self.collection == "favourites"
                and bool(self.catalog.favourite_collections()),
            )
        rel = config_relative_path(self.current_dir, preset_root).rstrip("/") + "/"
        can_go_up, can_go_down = directory_tree_moves(
            self.current_dir, preset_root, browse_floor=browse_floor
        )
        siblings: tuple[BrowseEntry, ...] = (
            top_level_entries(preset_root, self.catalog)
            if self._at_top_level(preset_root)
            else list_browse_siblings(self.current_dir, preset_root)
        )
        if not siblings:
            return DirectoryDisplay(rel, "1/1", can_go_up, can_go_down)
        current = self._entry()
        try:
            position = siblings.index(current) + 1
        except ValueError:
            position = 1
        return DirectoryDisplay(
            rel, f"{position}/{len(siblings)}", can_go_up, can_go_down
        )

    def directory_display(
        self,
        preset_root: Path,
        *,
        browse_floor: Path | None = None,
    ) -> DirectoryDisplay:
        resolved_root = preset_root.resolve()
        resolved_floor = (
            browse_floor if browse_floor is not None else preset_root
        ).resolve()
        if (
            self._dir_display_root == resolved_root
            and self._dir_display_floor == resolved_floor
            and self._dir_display is not None
        ):
            return self._dir_display
        display = self._compute_dir_display(
            preset_root, browse_floor=browse_floor
        )
        self._dir_display_root = resolved_root
        self._dir_display_floor = resolved_floor
        self._dir_display = display
        return display

    def replace_with(self, other: PresetPlaylist) -> None:
        """Take *other*'s folder or collection, presets, and position."""
        self._apply(other)

    def _apply(self, other: PresetPlaylist) -> None:
        self.current_dir = other.current_dir
        self.paths = other.paths
        self.index = other.index
        self.collection = other.collection
        self._invalidate_dir_display()

    def _playlist_for(self, entry: BrowseEntry) -> PresetPlaylist:
        if isinstance(entry, Path):
            return playlist_at_dir(entry, catalog=self.catalog)
        return playlist_at_collection(
            entry, current_dir=self.current_dir, catalog=self.catalog
        )

    def next(self) -> Path | None:
        if not self.paths:
            return None
        self.index = (self.index + 1) % len(self.paths)
        self._invalidate_dir_display()
        return self.current

    def prev(self) -> Path | None:
        if not self.paths:
            return None
        self.index = (self.index - 1) % len(self.paths)
        self._invalidate_dir_display()
        return self.current

    def remove_preset(self, path: Path) -> bool:
        """Remove path from sibling rotation; adjust index; invalidate dir label."""
        resolved = path.resolve()
        try:
            removed_idx = next(
                i for i, candidate in enumerate(self.paths) if candidate.resolve() == resolved
            )
        except StopIteration:
            return False

        self.paths = tuple(
            candidate for candidate in self.paths if candidate.resolve() != resolved
        )
        if not self.paths:
            self.index = 0
        elif removed_idx < self.index:
            self.index -= 1
        elif removed_idx == self.index:
            self.index = min(self.index, len(self.paths) - 1)
        self._invalidate_dir_display()
        return True

    def is_in(self, collection: PresetCollection) -> bool:
        """True when *collection* holds the current preset, or another copy of it."""
        current = self.current
        if current is None:
            return False
        paths = self.catalog.collection_paths(collection)
        if current in paths:
            return True
        digest = self.catalog.hash_of(current)
        return digest is not None and any(
            self.catalog.hash_of(path) == digest for path in paths
        )

    def refresh_collection(self) -> bool:
        """Re-read a collection's members; the current preset stays selected.

        A current preset that just left the collection stays listed until the
        collection is entered again, so curating it never jumps the layer to a
        different preset. Returns True when the current preset changed. No-op
        for folder browsing.
        """
        if self.collection is None:
            return False
        before = self.current
        paths = self.catalog.collection_paths(self.collection)
        if before is not None and before.is_file():
            paths = _listed_with(paths, before, self.catalog)
        if before is not None and before in paths:
            index = paths.index(before)
        elif paths:
            index = min(self.index, len(paths) - 1)
        else:
            index = 0
        self.paths = paths
        self.index = index
        self._invalidate_dir_display()
        return self.current != before

    def step_by(self, delta: int) -> Path | None:
        if not self.paths:
            return None
        self.index = (self.index + delta) % len(self.paths)
        self._invalidate_dir_display()
        return self.current

    def step_sibling(self, delta: int = 1, *, preset_root: Path) -> bool:
        if self.collection is not None:
            siblings: tuple[BrowseEntry, ...] = self._collection_siblings(preset_root)
        elif self._at_top_level(preset_root):
            siblings = top_level_entries(preset_root, self.catalog)
        else:
            siblings = list_browse_siblings(self.current_dir, preset_root)
        if not siblings:
            return False
        try:
            idx = siblings.index(self._entry())
        except ValueError:
            idx = 0
        new_idx = (idx + delta) % len(siblings)
        self._apply(self._playlist_for(siblings[new_idx]))
        return True

    def enter_collection(self, collection: PresetCollection) -> bool:
        """Browse *collection*; the folder being left is kept for exit."""
        if self.collection == collection:
            return False
        self._apply(
            playlist_at_collection(
                collection, current_dir=self.current_dir, catalog=self.catalog
            )
        )
        return True

    def enter_child(self, preset_root: Path) -> bool:
        """Open the first subfolder, or All favourites from Favourites."""
        if self.collection == "favourites":
            inside = self.catalog.favourite_collections()
            return bool(inside) and self.enter_collection(inside[0])
        if self.collection is not None:
            return False
        children = list_navigable_dirs(self.current_dir)
        if not children:
            return False
        self._apply(playlist_at_dir(children[0], catalog=self.catalog))
        return True

    def go_parent(
        self,
        preset_root: Path,
        *,
        browse_floor: Path | None = None,
    ) -> bool:
        if in_favourites(self.collection):
            return self.enter_collection("favourites")
        if in_blacklisted(self.collection):
            return self.enter_collection("blacklisted")
        if self.collection is not None:
            return False
        if not _can_go_parent(
            self.current_dir, preset_root, browse_floor=browse_floor
        ):
            return False
        parent = self.current_dir.parent
        self._apply(playlist_at_dir(parent, catalog=self.catalog))
        return True

    def load_into(self, pm: ProjectM, smooth: bool = False) -> None:
        if self.current is None:
            return
        pm.load_preset(self.current, smooth=smooth)

    @property
    def anchor(self) -> Path:
        """The real preset file, or the folder when there is none; never a collection."""
        return self.current if self.current is not None else self.current_dir



def scan_single_layer(
    slot: str,
    preset_root: Path,
    project_dir: Path,
    *,
    catalog: PresetCatalog = UNFILTERED_CATALOG,
) -> PresetPlaylist:
    resolved_root = preset_root.resolve()
    paths = list(catalog.visible(resolved_root.rglob("*.milk")))
    if paths:
        anchor = random.choice(paths)
        return scan_preset_playlist(anchor, catalog=catalog)
    return scan_preset_playlist(resolved_root, catalog=catalog)


def scan_preset_playlist(
    anchor: Path,
    *,
    catalog: PresetCatalog = UNFILTERED_CATALOG,
) -> PresetPlaylist:
    """Build a playlist from a .milk file or a directory of presets.

    A missing ``.milk`` anchor stays selected among its folder's presets, so the
    preset row names the missing file and marks it, instead of reading as an
    empty folder. A missing directory yields an empty playlist there, so play
    and render can still open when browse packs are absent (e.g. after
    restore). A blacklisted anchor file stays selected so a saved project still
    opens on it.
    """
    resolved = anchor.resolve()
    if not resolved.exists() and resolved.suffix.lower() == ".milk":
        current_dir = resolved.parent
        present = (
            catalog.visible(p.resolve() for p in milk_files_in_dir(current_dir))
            if current_dir.is_dir()
            else ()
        )
        paths = tuple(sorted((*present, resolved)))
        return PresetPlaylist(
            current_dir=current_dir,
            paths=paths,
            index=paths.index(resolved),
            catalog=catalog,
        )
    if not resolved.exists():
        return PresetPlaylist(
            current_dir=_anchor_directory(anchor),
            paths=(),
            index=0,
            catalog=catalog,
        )

    if resolved.is_file():
        if resolved.suffix.lower() != ".milk":
            raise ValueError(f"preset anchor is not a .milk file: {resolved}")
        current_dir = resolved.parent.resolve()
        paths = catalog.visible(p.resolve() for p in milk_files_in_dir(current_dir))
        if resolved not in paths:
            paths = tuple(sorted((*paths, resolved)))
        return PresetPlaylist(
            current_dir=current_dir,
            paths=paths,
            index=paths.index(resolved),
            catalog=catalog,
        )

    if resolved.is_dir():
        return playlist_at_dir(resolved, index=0, catalog=catalog)

    raise ValueError(f"preset anchor is not a file or directory: {resolved}")


def preset_filename_display(playlist: PresetPlaylist) -> str:
    """Current preset filename, or empty-state label."""
    if playlist.current is None:
        return playlist.empty_label()
    return playlist.current.name


def preset_position_display(playlist: PresetPlaylist) -> str:
    """Position of the current preset in its directory, as ``N/TOTAL``."""
    if playlist.current is None:
        return "0/0"
    return f"{playlist.index + 1}/{len(playlist.paths)}"


def scan_all_layers(
    cfg: CleaveConfig,
    *,
    catalog: PresetCatalog = UNFILTERED_CATALOG,
) -> dict[str, PresetPlaylist]:
    """One playlist per configured layer: on its saved preset, in its saved folder."""
    playlists: dict[str, PresetPlaylist] = {}
    for slot in cfg.layer_z_order:
        if slot not in cfg.layers:
            continue
        layer = cfg.layers[slot]
        playlist = scan_preset_playlist(layer.preset, catalog=catalog)
        if layer.preset_folder is not None:
            move_playlist_to(playlist, layer.preset_folder)
        playlists[slot] = playlist
    return playlists
