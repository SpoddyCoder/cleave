"""Fill a new project's preset lists so switching has presets from the start.

Pygame-free: ``separate`` calls this once, right after the template becomes a
project, and the editor's Populate list shares :func:`needed_preset_count`.
"""

from __future__ import annotations

import json
import math
import random
from collections.abc import Callable
from pathlib import Path

import yaml

from cleave.default_blacklist import default_blacklist, is_blocked
from cleave.config import dump_yaml, load_config, project_viz_config_path
from cleave.paths import config_relative_path, library_db_path
from cleave.preset_library import (
    UNFILTERED_CATALOG,
    PresetCatalog,
    PresetLibrary,
    PresetLibraryError,
    preset_hash,
)
from cleave.preset_screening.vet import Pick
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


def _open_catalog(preset_root: Path) -> tuple[PresetCatalog, PresetLibrary | None]:
    """The preset library, so blacklisted presets stay out, when it is indexed."""
    try:
        library = PresetLibrary.open(library_db_path())
    except (PresetLibraryError, OSError):
        return UNFILTERED_CATALOG, None
    if library.load_index(preset_root):
        return library, library
    library.close()
    return UNFILTERED_CATALOG, None


def _pool(
    folder: Path,
    catalog: PresetCatalog,
    library: PresetLibrary | None,
    defaults: frozenset[str],
) -> list[Path]:
    """*folder*'s presets minus the user's blacklist and the default one."""
    pool = catalog.visible(milk_files_in_dir(folder))
    if not defaults:
        return list(pool)
    return [path for path in pool if not _default_blocked(path, library, defaults)]


def _default_blocked(
    path: Path, library: PresetLibrary | None, defaults: frozenset[str]
) -> bool:
    try:
        digest = library.hash_of(path) if library is not None else preset_hash(path)
    except OSError:
        return False
    return digest is not None and is_blocked(digest, library, defaults)


VET_MESSAGE = "Screening chosen presets…"

ProgressFn = Callable[[str, float | None], None]


def _vet_picks(
    picks: list[list[Pick]],
    library: PresetLibrary,
    texture_paths: tuple[Path, ...],
    on_progress: ProgressFn | None,
) -> list[list[Path]]:
    """Vet each layer's picks with the user's vet settings (see ``cleave.preset_screening.vet``)."""
    from cleave.preset_screening.scan import (
        VET_JOBS,
        CheckRun,
        CheckRunError,
        current_cache_keys,
    )
    from cleave.preset_screening.vet import VetSession, vet_blocking, vetted_checks
    from cleave.user_config import saved_screening_settings

    plain = [[pick.source for pick in layer] for layer in picks]
    settings = saved_screening_settings()
    checks = vetted_checks(settings)
    flat = [pick for layer in picks for pick in layer]
    if not checks or not flat:
        return plain
    keys = current_cache_keys(checks, settings, texture_paths)
    session = VetSession(flat, library, checks, keys)

    def run_round(work):
        collected = []

        def progress(state) -> None:
            if on_progress is not None and state.total:
                on_progress(VET_MESSAGE, state.done / state.total)

        CheckRun(
            work,
            keys,
            texture_paths=[str(p) for p in texture_paths],
            jobs=VET_JOBS,
            settings=settings,
        ).run(
            lambda _job, verdicts: collected.extend(verdicts), progress
        )
        return collected

    try:
        result = vet_blocking(session, run_round)
    except (CheckRunError, OSError):
        return plain
    out: list[list[Path]] = []
    aligned = list(result.aligned)
    for layer in picks:
        chunk, aligned = aligned[: len(layer)], aligned[len(layer) :]
        out.append([path for path in chunk if path is not None])
    return out


def fill_new_project_preset_lists(
    project_dir: Path,
    *,
    rng: random.Random | None = None,
    on_progress: ProgressFn | None = None,
) -> list[str]:
    """Fill every empty timer/projectm preset list in a new project.

    Each list gets as many presets as the song needs at the layer's preset
    duration, shuffled from the layer's preset folder, as Populate list does.
    Blacklisted presets, the default blacklist included, stay out.
    With vet on pick on, the picks are checked first and failures swapped
    out. Presets are copied into the project like any list preset. Returns
    the slots filled.
    """
    duration = _song_duration_sec(project_dir)
    if duration is None:
        return []
    cfg = load_config(project_root=project_dir)
    preset_root = cfg.paths.preset_root
    rng = rng or random.Random()
    catalog, library = _open_catalog(preset_root)
    defaults = default_blacklist()
    filled: dict[str, list[dict[str, str]]] = {}
    planned: dict[str, list[Pick]] = {}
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
            pool = _pool(folder, catalog, library, defaults)
            if not pool:
                continue
            count = needed_preset_count(
                song_duration_sec=duration,
                preset_duration=layer.preset_duration,
                trigger=layer.preset_switching_trigger,
            )
            pool_tuple = tuple(pool)
            planned[slot] = [
                Pick(src, pool_tuple) for src in rng.sample(pool, min(count, len(pool)))
            ]
        slots = list(planned)
        if library is not None:
            vetted = _vet_picks(
                [planned[slot] for slot in slots],
                library,
                tuple(cfg.paths.texture_paths),
                on_progress,
            )
        else:
            vetted = [[pick.source for pick in planned[slot]] for slot in slots]
        dest_dir = project_dir / USER_PRESETS_DIRNAME
        for slot, sources in zip(slots, vetted):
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
