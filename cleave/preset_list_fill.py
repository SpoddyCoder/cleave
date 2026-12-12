"""Fill a new project's preset lists so switching has presets from the start.

Pygame-free: ``separate`` calls this once, right after the template becomes a
project, and the editor's Populate list shares :func:`needed_preset_count`.
"""

from __future__ import annotations

import json
import math
import random
from pathlib import Path

import yaml

from cleave.default_blacklist import default_blacklist, is_blocked
from cleave.config import dump_yaml, load_config, project_viz_config_path
from cleave.paths import config_relative_path, library_db_path
from cleave.preset_library import PresetLibrary, PresetLibraryError, preset_hash
from cleave.preset_playlist import milk_files_in_dir
from cleave.viz.user_presets import USER_PRESETS_DIRNAME, copy_with_dedup

_FILLED_TRIGGERS = ("timer", "projectm")


def needed_preset_count(
    *,
    song_duration_sec: float,
    preset_duration: float,
    trigger: str,
) -> int:
    """How many presets to populate for timer/projectm over the song."""
    duration = max(1e-6, float(preset_duration))
    base = math.ceil(float(song_duration_sec) / duration)
    if trigger == "projectm":
        return max(1, base + 2)
    return max(1, base)


def _song_duration_sec(project_dir: Path) -> float | None:
    path = project_dir / "signals.json"
    try:
        with path.open(encoding="utf-8") as fh:
            return float(json.load(fh)["duration_sec"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _open_library(preset_root: Path) -> PresetLibrary | None:
    """The user's preset library, for their blacklist; None before it exists.

    Its index is loaded when current for *preset_root*, to save hashing; the
    blacklist applies either way, as it does for the splash.
    """
    db = library_db_path()
    if not db.is_file():
        return None
    try:
        library = PresetLibrary.open(db)
    except (PresetLibraryError, OSError):
        return None
    library.load_index(preset_root)
    return library


def _pool(
    folder: Path, library: PresetLibrary | None, defaults: frozenset[str]
) -> list[Path]:
    """*folder*'s presets minus the user's blacklist and the default one."""
    paths = milk_files_in_dir(folder)
    if library is None and not defaults:
        return list(paths)
    return [path for path in paths if not _blocked(path, library, defaults)]


def _blocked(
    path: Path, library: PresetLibrary | None, defaults: frozenset[str]
) -> bool:
    try:
        digest = library.hash_of(path) if library is not None else preset_hash(path)
    except OSError:
        return False
    return digest is not None and is_blocked(digest, library, defaults)


def fill_new_project_preset_lists(
    project_dir: Path,
    *,
    rng: random.Random | None = None,
) -> list[str]:
    """Fill every empty timer/projectm preset list in a new project.

    Each list gets as many presets as the song needs at the layer's preset
    duration, shuffled from the layer's preset folder, as Populate list does.
    The user's blacklist and the default one both keep presets out. The
    picks are not screened: a new project is a starting point, so the screen
    as you go settings do not apply. Presets are copied into the project like
    any list preset. Returns the slots filled.
    """
    duration = _song_duration_sec(project_dir)
    if duration is None:
        return []
    cfg = load_config(project_root=project_dir)
    preset_root = cfg.paths.preset_root
    rng = rng or random.Random()
    library = _open_library(preset_root)
    defaults = default_blacklist()
    filled: dict[str, list[dict[str, str]]] = {}
    planned: dict[str, list[Path]] = {}
    try:
        for slot, layer in cfg.layers.items():
            if layer.preset_switching != "on" or layer.preset_switching_list:
                continue
            if layer.preset_switching_trigger not in _FILLED_TRIGGERS:
                continue
            folder = (
                layer.preset.parent
                if layer.preset.suffix.lower() == ".milk"
                else layer.preset
            )
            pool = _pool(folder, library, defaults)
            if not pool:
                continue
            count = needed_preset_count(
                song_duration_sec=duration,
                preset_duration=layer.preset_duration,
                trigger=layer.preset_switching_trigger,
            )
            planned[slot] = rng.sample(pool, min(count, len(pool)))
        dest_dir = project_dir / USER_PRESETS_DIRNAME
        for slot, sources in planned.items():
            entries = [copy_with_dedup(dest_dir, src) for src in sources]
            filled[slot] = [
                {"path": config_relative_path(entry.file, project_dir)}
                | ({"source": entry.source} if entry.source is not None else {})
                for entry in entries
            ]
    finally:
        if library is not None:
            library.close()
    if not filled:
        return []
    path = project_viz_config_path(project_dir)
    with path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    for slot, entries in filled.items():
        data["layers"][slot]["preset_switching_list"] = entries
    with path.open("w", encoding="utf-8") as fh:
        dump_yaml(data, fh)
    return list(filled)
