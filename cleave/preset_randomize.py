"""Randomize presets: pick new folders and presets for several layers at once.

Pygame-free and session-free: the editor turns each layer into a
:class:`LayerRequest`, and :func:`plan_randomize` answers with a
:class:`LayerPlan` per layer. A preset dealt to one layer is not dealt to
another in the same run while its pool has others left.
"""

from __future__ import annotations

import os
import random
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from cleave.default_blacklist import without_default_blacklisted
from cleave.preset_library import PresetCatalog, PresetCollection, without_utility

RandomizeWhat = Literal["both", "presets", "directory"]
DirectorySource = Literal["library", "inside", "within", "favourites"]

RANDOMIZE_WHATS: tuple[RandomizeWhat, ...] = ("both", "presets", "directory")
DIRECTORY_SOURCES: tuple[DirectorySource, ...] = ("library", "inside", "favourites")


@dataclass(frozen=True)
class PresetSource:
    """Where a layer browses: a folder, or a collection such as a favourite tag."""

    presets: tuple[Path, ...]
    folder: Path | None = None
    collection: PresetCollection | None = None


@dataclass(frozen=True)
class LayerRequest:
    """One layer to randomize.

    ``count`` is how many presets it needs: 1 for a layer that keeps its own
    preset, the list length for one that switches. ``repeat`` lets a short
    pool cycle to reach ``count`` (one preset per clip); otherwise the count
    is capped by the pool. ``current`` is where it browses now, and
    ``avoid`` the preset it shows now, which a single pick steps away from.
    """

    slot: str
    count: int
    current: PresetSource
    repeat: bool = False
    avoid: Path | None = None


@dataclass(frozen=True)
class LayerPlan:
    """What one layer gets. ``source`` is None when it keeps its folder;
    ``presets`` is empty when it keeps its presets."""

    slot: str
    source: PresetSource | None
    presets: tuple[Path, ...]


def preset_folders(paths: Iterable[Path]) -> dict[Path, tuple[Path, ...]]:
    """Folders that hold presets themselves, each with its presets sorted."""
    grouped: dict[Path, list[Path]] = {}
    for path in paths:
        grouped.setdefault(path.parent, []).append(path)
    return {folder: tuple(sorted(found)) for folder, found in sorted(grouped.items())}


def library_preset_folders(
    catalog: PresetCatalog,
    preset_root: Path,
    *,
    skip_defaults: bool = False,
    skip_utility: bool = False,
) -> dict[Path, tuple[Path, ...]]:
    """Every folder under *preset_root* that holds presets, blacklist excluded.

    Reads the library index; with no index (a headless catalog) it walks the
    folders on disk. *skip_defaults* leaves out the default blacklist too, and
    *skip_utility* the presets tagged utility.
    """
    paths = catalog.indexed_paths()
    if not paths:
        paths = tuple(_walk_milk_files(preset_root))
    visible = catalog.visible(paths)
    if skip_defaults:
        visible = without_default_blacklisted(visible, catalog)
    if skip_utility:
        visible = without_utility(visible, catalog)
    return preset_folders(visible)


def _walk_milk_files(root: Path) -> Iterable[Path]:
    for folder, dirs, files in os.walk(root):
        dirs[:] = [name for name in dirs if not name.startswith(".")]
        for name in files:
            if name.lower().endswith(".milk"):
                yield Path(folder) / name


def favourite_sources(
    catalog: PresetCatalog,
    *,
    skip_defaults: bool = False,
    skip_utility: bool = False,
    min_tag_presets: int = 1,
) -> tuple[PresetSource, ...]:
    """All favourites and each favourite tag that holds a visible preset.

    *skip_defaults* leaves out the default blacklist too, and *skip_utility*
    the presets tagged utility. A tag with fewer than *min_tag_presets* of
    the presets left is left out.
    """
    sources: list[PresetSource] = []
    for collection in catalog.favourite_collections():
        presets = catalog.visible(catalog.collection_paths(collection))
        if skip_defaults:
            presets = without_default_blacklisted(presets, catalog)
        if skip_utility:
            presets = without_utility(presets, catalog)
        least = 1 if collection == "all_favourites" else min_tag_presets
        if presets and len(presets) >= least:
            sources.append(PresetSource(presets, collection=collection))
    return tuple(sources)


def _is_inside(folder: Path, parent: Path) -> bool:
    return folder != parent and folder.is_relative_to(parent)


def _sources_within(
    folders: Mapping[Path, tuple[Path, ...]], parent: Path
) -> list[PresetSource]:
    """*parent* and every folder below it that *folders* holds."""
    return [
        PresetSource(presets, folder=folder)
        for folder, presets in folders.items()
        if folder == parent or _is_inside(folder, parent)
    ]


def _same_source(a: PresetSource, b: PresetSource) -> bool:
    if a.collection is not None or b.collection is not None:
        return a.collection == b.collection
    return a.folder == b.folder


def _choose_source(
    candidates: Sequence[PresetSource],
    *,
    count: int,
    current: PresetSource | None,
    rng: random.Random,
    prefer_roomy: bool = True,
) -> PresetSource | None:
    """A random candidate, preferring one other than *current* that holds
    *count* presets (only with *prefer_roomy*), then any other than
    *current*, then any."""
    if not candidates:
        return None
    others = [c for c in candidates if current is None or not _same_source(c, current)]
    roomy = [c for c in others if len(c.presets) >= count] if prefer_roomy else []
    for pool in (roomy, others, list(candidates)):
        if pool:
            return rng.choice(pool)
    return None


def _deal(
    pool: Sequence[Path],
    count: int,
    *,
    repeat: bool,
    used: set[Path],
    avoid: Path | None,
    rng: random.Random,
) -> list[Path]:
    """*count* presets from *pool*: unused ones first, shuffled, then (when
    *repeat* or the unused run short) the rest, cycling only with *repeat*."""
    if not pool or count <= 0:
        return []
    unique = list(dict.fromkeys(pool))
    preferred = [p for p in unique if p not in used and p != avoid]
    fallback = [p for p in unique if p not in preferred]
    rng.shuffle(preferred)
    rng.shuffle(fallback)
    order = preferred + fallback
    if not repeat:
        return order[: min(count, len(order))]
    return [order[i % len(order)] for i in range(count)]


def plan_randomize(
    requests: Sequence[LayerRequest],
    *,
    what: RandomizeWhat,
    source: DirectorySource,
    same_directory: bool,
    folders: Mapping[Path, tuple[Path, ...]],
    within_fallback: Mapping[Path, tuple[Path, ...]] | None = None,
    favourites: Sequence[PresetSource] = (),
    rng: random.Random | None = None,
    prefer_roomy: bool = True,
) -> list[LayerPlan]:
    """A plan per request, in order.

    With the directory randomized, each layer gets a random folder from
    *folders* (``"library"``), from the folders inside its own
    (``"inside"``; it keeps its folder when it has none), from its own
    folder and every folder below it, each as likely as the others, its own
    included (``"within"``; a collection, or a folder with no presets in or
    below it, keeps its source; ``within_fallback`` holds the folders to use
    when *folders* has none there), or a random favourites collection
    (``"favourites"``). ``same_directory`` gives every layer one source (not
    for ``"inside"`` or ``"within"``). With the presets randomized,
    each layer is dealt presets from its new or current source.
    ``prefer_roomy`` favours folders that hold each layer's ``count``
    presets; without it a small folder is as likely as any.
    """
    rng = rng or random.Random()
    used: set[Path] = set()
    library = [PresetSource(presets, folder=folder) for folder, presets in folders.items()]
    shared: PresetSource | None = None
    if what != "presets" and same_directory and source not in ("inside", "within"):
        pool = list(favourites) if source == "favourites" else library
        shared = _choose_source(
            pool,
            count=max((r.count for r in requests), default=1),
            current=requests[0].current if len(requests) == 1 else None,
            rng=rng,
            prefer_roomy=prefer_roomy,
        )
    plans: list[LayerPlan] = []
    for request in requests:
        new_source: PresetSource | None = None
        if what != "presets":
            if shared is not None:
                new_source = shared
            elif source == "within":
                parent = request.current.folder
                within = (
                    []
                    if parent is None or request.current.collection is not None
                    else _sources_within(folders, parent)
                    or _sources_within(within_fallback or {}, parent)
                )
                new_source = rng.choice(within) if within else None
            else:
                if source == "favourites":
                    candidates: Sequence[PresetSource] = favourites
                elif source == "inside":
                    parent = request.current.folder
                    candidates = (
                        []
                        if parent is None or request.current.collection is not None
                        else [c for c in library if c.folder is not None and _is_inside(c.folder, parent)]
                    )
                else:
                    candidates = library
                new_source = _choose_source(
                    candidates,
                    count=request.count,
                    current=request.current,
                    rng=rng,
                    prefer_roomy=prefer_roomy,
                )
        presets: tuple[Path, ...] = ()
        if what != "directory":
            pool = (new_source or request.current).presets
            dealt = _deal(
                pool,
                request.count,
                repeat=request.repeat,
                used=used,
                avoid=request.avoid if request.count == 1 else None,
                rng=rng,
            )
            used.update(dealt)
            presets = tuple(dealt)
        plans.append(LayerPlan(request.slot, new_source, presets))
    return plans
