"""Populate a layer's ordered preset_list from directory or timeline role pools.

Each populate is a plan (``plan_*``: which presets, and the pool each came
from) then :func:`apply_picks` (copy them into the project). Vet on pick
runs between the two and swaps out presets that fail checks.
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

from cleave.cue_roles import CUE_ROLES, CueRole
from cleave.preset_screening.vet import Pick
from cleave.preset_library import PresetCatalog
from cleave.preset_list_fill import needed_preset_count
from cleave.preset_playlist import PresetPlaylist, milk_files_in_dir
from cleave.preset_randomize import PresetSource
from cleave.timeline import (
    SlotCue,
    TimelineFadeGroup,
    empty_lane,
    fold_lane_baseline,
    lane_on_transition_cues,
)
from cleave.viz.session import TuningSession
from cleave.preset_list_entry import PresetListEntry
from cleave.viz.user_presets import USER_PRESETS_DIRNAME, copy_with_dedup

DEFAULT_POPULATE_ROLE: CueRole = "bed"

DirectoryOrder = Literal["random", "sequential"]


def _fade_groups(session: TuningSession) -> tuple[TimelineFadeGroup, TimelineFadeGroup]:
    tl = session.timeline
    hard = TimelineFadeGroup(
        enabled=tl.hard_cut_fades.enabled,
        fade_in=tl.hard_cut_fades.fade_in,
        fade_out=tl.hard_cut_fades.fade_out,
        crossfade=tl.hard_cut_fades.crossfade,
    )
    soft = TimelineFadeGroup(
        enabled=tl.soft_cut_fades.enabled,
        fade_in=tl.soft_cut_fades.fade_in,
        fade_out=tl.soft_cut_fades.fade_out,
        crossfade=tl.soft_cut_fades.crossfade,
    )
    return hard, soft


def _switch_cues(session: TuningSession, slot: str) -> list[SlotCue]:
    """Start cues of the layer's clips that start a preset, in time order."""
    hard, soft = _fade_groups(session)
    lane = fold_lane_baseline(
        session.timeline.lanes.get(slot) or empty_lane(),
        1.0 if session.layers[slot].enabled else 0.0,
    )
    return [
        cue
        for _t, cue in lane_on_transition_cues(
            lane, hard_cut_fades=hard, soft_cut_fades=soft
        )
    ]


def on_segment_count(session: TuningSession, slot: str) -> int:
    """How many of the layer's clips start a preset."""
    return len(_switch_cues(session, slot))


def clips_missing_preset_count(session: TuningSession, slot: str) -> int:
    """How many of the layer's clips start a preset but hold none."""
    return sum(1 for cue in _switch_cues(session, slot) if cue.preset is None)


def on_segment_populate_count(session: TuningSession, slot: str) -> int:
    """How many presets timeline populate modes add for ``slot``."""
    return max(1, on_segment_count(session, slot))


def _on_segment_roles(session: TuningSession, slot: str) -> list[CueRole | None]:
    return [cue.role for cue in _switch_cues(session, slot)]


def copy_into_user_presets(
    project_dir: Path,
    sources: Sequence[Path],
) -> list[PresetListEntry]:
    dest_dir = project_dir / USER_PRESETS_DIRNAME
    return [copy_with_dedup(dest_dir, src) for src in sources if src.is_file()]


def browse_pool(playlist: PresetPlaylist) -> tuple[Path, ...]:
    """Presets the layer is browsing (folder or collection), blacklist excluded."""
    if playlist.collection is not None:
        return playlist.catalog.collection_paths(playlist.collection)
    return playlist.catalog.visible(milk_files_in_dir(playlist.current_dir))


def browse_source(playlist: PresetPlaylist) -> PresetSource:
    """Where the layer browses now, with its presets (blacklist excluded)."""
    return PresetSource(
        tuple(browse_pool(playlist)),
        folder=None if playlist.collection is not None else playlist.current_dir,
        collection=playlist.collection,
    )


def catalog_has_role_presets(catalog: PresetCatalog) -> bool:
    """Whether the preset library gives any preset a clip role."""
    return any(catalog.collection_paths(role) for role in CUE_ROLES)


def _pick_random(pool: Sequence[Path], rng: random.Random) -> Path | None:
    if not pool:
        return None
    return rng.choice(list(pool))


def apply_picks(
    session: TuningSession, slot: str, *, project_dir: Path, picks: Sequence[Pick]
) -> list[PresetListEntry]:
    """Replace the layer's ``preset_list`` with copies of *picks*."""
    layer = session.layers[slot]
    layer.preset_list = copy_into_user_presets(project_dir, [pick.source for pick in picks])
    return list(layer.preset_list)


def populate_from_directory(
    session: TuningSession,
    slot: str,
    *,
    project_dir: Path,
    max_count: int | None = None,
    order: DirectoryOrder = "random",
    rng: random.Random | None = None,
) -> list[PresetListEntry]:
    """:func:`plan_from_directory`, then :func:`apply_picks`."""
    picks = plan_from_directory(session, slot, max_count=max_count, order=order, rng=rng)
    return apply_picks(session, slot, project_dir=project_dir, picks=picks)


def plan_from_directory(
    session: TuningSession,
    slot: str,
    *,
    max_count: int | None = None,
    order: DirectoryOrder = "random",
    rng: random.Random | None = None,
) -> list[Pick]:
    """Picks from the layer's browse folder or collection.

    Timeline trigger: one pick per on-segment (from lane cues if any).
    Other triggers: ``*.milk`` in the browse dir (``max_count`` limits the
    selection; ``None`` uses the full pool).

    ``order="random"`` shuffles or samples; ``order="sequential"`` walks the
    sorted directory order (cycling when more picks than files).
    """
    layer = session.layers[slot]
    pool = tuple(browse_pool(layer.playlist))
    if not pool:
        return []
    rng = rng or random.Random()
    if layer.preset_switching_trigger == "timeline":
        count = on_segment_populate_count(session, slot)
        if order == "sequential":
            sources = [pool[i % len(pool)] for i in range(count)]
        else:
            picks = [_pick_random(pool, rng) for _ in range(count)]
            sources = [path for path in picks if path is not None]
    elif order == "sequential":
        sources = list(pool)
        if max_count is not None:
            sources = sources[:max_count]
    elif max_count is None:
        sources = list(pool)
        rng.shuffle(sources)
    else:
        sources = rng.sample(pool, min(max_count, len(pool)))
    return [Pick(source, pool) for source in sources]


def populate_from_cue_marker_roles(
    session: TuningSession,
    slot: str,
    *,
    project_dir: Path,
    catalog: PresetCatalog,
    default_role: CueRole = DEFAULT_POPULATE_ROLE,
    rng: random.Random | None = None,
) -> list[PresetListEntry]:
    """:func:`plan_from_cue_marker_roles`, then :func:`apply_picks`."""
    picks = plan_from_cue_marker_roles(
        session, slot, catalog=catalog, default_role=default_role, rng=rng
    )
    return apply_picks(session, slot, project_dir=project_dir, picks=picks)


def plan_from_cue_marker_roles(
    session: TuningSession,
    slot: str,
    *,
    catalog: PresetCatalog,
    default_role: CueRole = DEFAULT_POPULATE_ROLE,
    rng: random.Random | None = None,
) -> list[Pick]:
    """One pick per on-segment from each cue's role pool, blacklist excluded."""
    roles = _on_segment_roles(session, slot)
    if not roles:
        roles = [default_role]
    rng = rng or random.Random()
    pools: dict[CueRole, tuple[Path, ...]] = {}
    picks: list[Pick] = []
    for role in roles:
        effective = role if role is not None else default_role
        pool = pools.get(effective)
        if pool is None:
            pool = catalog.visible(catalog.collection_paths(effective))
            pools[effective] = pool
        pick = _pick_random(pool, rng)
        if pick is not None:
            picks.append(Pick(pick, pool))
    return picks


def kept_list_for_clips(
    entries: Sequence[PresetListEntry], clip_count: int
) -> list[PresetListEntry]:
    """The layer's own presets, each once, looped to cover *clip_count* clips.

    The list's first appearance order is kept, so a list dealt by an earlier
    Generate comes back as the set it was made from. When the clips are fewer
    than the presets, the rest stay on as spares.
    """
    unique: list[PresetListEntry] = []
    for entry in entries:
        if entry not in unique:
            unique.append(entry)
    if not unique:
        return []
    return [unique[i % len(unique)] for i in range(max(clip_count, len(unique)))]


def repopulate_preset_lists(
    session: TuningSession,
    *,
    mode: str,
    project_dir: Path,
    catalog: PresetCatalog,
    duration_sec: float,
    rng: random.Random | None = None,
) -> None:
    """:func:`plan_repopulate`, then :func:`apply_repopulate`."""
    plan = plan_repopulate(
        session, mode=mode, catalog=catalog, duration_sec=duration_sec, rng=rng
    )
    apply_repopulate(session, plan, project_dir=project_dir)


RepopulatePlan = dict[str, list[Pick | PresetListEntry]]
"""Per layer, its new list: entries it keeps, and new picks to copy in."""

def repopulate_slots(session: TuningSession) -> list[str]:
    """Layers whose lists Generate sets: unlocked, and switching presets."""
    return [
        slot
        for slot in session.layer_z_order
        if (layer := session.layers.get(slot)) is not None
        and not layer.locked
        and layer.preset_switching == "on"
        and layer.preset_switching_trigger != "off"
    ]


def _unique(entries: Sequence[PresetListEntry]) -> list[PresetListEntry]:
    unique: list[PresetListEntry] = []
    for entry in entries:
        if entry not in unique:
            unique.append(entry)
    return unique


def _list_size(session: TuningSession, slot: str, duration_sec: float) -> int:
    """How many presets the layer's list holds after Generate: one per clip
    on each clip, else as many as the song needs."""
    layer = session.layers[slot]
    if layer.preset_switching_trigger == "timeline":
        return on_segment_populate_count(session, slot)
    return needed_preset_count(
        song_duration_sec=duration_sec,
        preset_duration=layer.preset_duration,
        trigger=layer.preset_switching_trigger,
    )


def top_up_count(session: TuningSession, slot: str, duration_sec: float) -> int:
    """How many new presets ``"top up"`` adds to the layer's list."""
    layer = session.layers[slot]
    held = (
        len(_unique(layer.preset_list))
        if layer.preset_switching_trigger == "timeline"
        else len(layer.preset_list)
    )
    return max(0, _list_size(session, slot, duration_sec) - held)


def repopulate_folder_slots(
    session: TuningSession, *, mode: str, duration_sec: float
) -> list[str]:
    """Layers that Generate gives new presets from their folder under *mode*
    (a ``TimelinePresetRepopulate`` value), so the preset folder applies.

    As :func:`plan_repopulate` deals them: a new list from the folder, an
    empty list under either current list choice, a short one under
    ``"top up"``, and a layer off each clip under ``"cue roles"``.
    """
    return [
        slot
        for slot in repopulate_slots(session)
        if _takes_folder_picks(session, slot, mode=mode, duration_sec=duration_sec)
    ]


def _takes_folder_picks(
    session: TuningSession, slot: str, *, mode: str, duration_sec: float
) -> bool:
    layer = session.layers[slot]
    if mode == "keep":
        return not layer.preset_list
    if mode == "top up":
        return not layer.preset_list or top_up_count(session, slot, duration_sec) > 0
    if mode == "cue roles":
        return layer.preset_switching_trigger != "timeline"
    return True


def _plan_top_up(
    session: TuningSession, slot: str, *, duration_sec: float, rng: random.Random
) -> list[Pick | PresetListEntry]:
    """The layer's own list, then new presets from its folder to fill it.

    On each clip, the list's presets once each, then a new one for each
    clip left over (cycling a small folder); otherwise the list as it is,
    then as many new presets as the song still needs, while the folder has
    presets the list does not hold.
    """
    layer = session.layers[slot]
    each_clip = layer.preset_switching_trigger == "timeline"
    kept: list[PresetListEntry] = (
        _unique(layer.preset_list) if each_clip else list(layer.preset_list)
    )
    need = top_up_count(session, slot, duration_sec)
    pool = tuple(browse_pool(layer.playlist))
    if need == 0 or not pool:
        return list(kept)
    held = {Path(entry.source) for entry in kept if entry.source is not None}
    fresh = [path for path in pool if path not in held]
    rng.shuffle(fresh)
    if each_clip:
        cycle = fresh or list(pool)
        sources = [cycle[i % len(cycle)] for i in range(need)]
    else:
        sources = fresh[:need]
    return [*kept, *(Pick(source, pool) for source in sources)]


def plan_repopulate(
    session: TuningSession,
    *,
    mode: str,
    catalog: PresetCatalog,
    duration_sec: float,
    rng: random.Random | None = None,
) -> RepopulatePlan:
    """What Generate timeline gives the preset lists of layers that switch.

    ``mode`` is a ``TimelinePresetRepopulate`` value. On each-clip layers
    ``"keep"`` loops the layer's own list over its clips; on timer or
    projectM it leaves the list as it is. ``"top up"`` keeps the list and
    adds new presets from the folder where it runs short. A layer with an
    empty list gets a shuffled one from its folder under either. Clip roles
    mean nothing to a layer whose presets do not follow its clips, so those
    layers get a shuffled list for ``"cue roles"``, as many presets as the
    song needs. Locked layers keep their lists.
    """
    rng = rng or random.Random()
    plan: RepopulatePlan = {}
    for slot in repopulate_slots(session):
        runtime = session.layers[slot]
        trigger = runtime.preset_switching_trigger
        each_clip = trigger == "timeline"
        if mode in ("keep", "top up") and runtime.preset_list:
            if mode == "top up":
                plan[slot] = _plan_top_up(
                    session, slot, duration_sec=duration_sec, rng=rng
                )
            elif each_clip:
                plan[slot] = list(
                    kept_list_for_clips(
                        runtime.preset_list, on_segment_populate_count(session, slot)
                    )
                )
            else:
                plan[slot] = list(runtime.preset_list)
            continue
        if mode in ("keep", "top up") or (mode == "cue roles" and not each_clip):
            mode_for_slot = "directory random"
        else:
            mode_for_slot = mode
        if mode_for_slot == "cue roles":
            plan[slot] = list(
                plan_from_cue_marker_roles(session, slot, catalog=catalog, rng=rng)
            )
            continue
        plan[slot] = list(
            plan_from_directory(
                session,
                slot,
                max_count=None if each_clip else _list_size(session, slot, duration_sec),
                order="sequential" if mode_for_slot == "directory sequential" else "random",
                rng=rng,
            )
        )
    return plan


def repopulate_picks(plan: RepopulatePlan) -> list[Pick]:
    """Every new pick in *plan*, in layer order (kept lists are not picks)."""
    return [item for entries in plan.values() for item in entries if isinstance(item, Pick)]


def with_vetted_picks(
    plan: RepopulatePlan, vetted: Sequence[Path | None]
) -> RepopulatePlan:
    """*plan* with its picks replaced by *vetted*, one entry per
    :func:`repopulate_picks` pick; None drops that pick."""
    out: RepopulatePlan = {}
    remaining = iter(vetted)
    for slot, entries in plan.items():
        items: list[Pick | PresetListEntry] = []
        for item in entries:
            if not isinstance(item, Pick):
                items.append(item)
                continue
            source = next(remaining, None)
            if source is not None:
                items.append(Pick(source))
        out[slot] = items
    return out


def apply_repopulate(
    session: TuningSession, plan: RepopulatePlan, *, project_dir: Path
) -> None:
    """Give each layer in *plan* its list, copying new picks into the project."""
    for slot, entries in plan.items():
        picks = [item.source for item in entries if isinstance(item, Pick)]
        copies = iter(copy_into_user_presets(project_dir, picks))
        listed: list[PresetListEntry] = []
        for item in entries:
            if not isinstance(item, Pick):
                listed.append(item)
            elif item.source.is_file():
                listed.append(next(copies))
        session.layers[slot].preset_list = listed
