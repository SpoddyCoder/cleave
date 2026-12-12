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


RepopulatePlan = dict[str, list[Pick] | list[PresetListEntry]]
"""Per layer: new picks, or the layer's own list kept (``"keep"`` mode)."""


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
    ``"keep"`` loops the layer's own list over its clips; on a timer or under
    projectM decides it leaves the list as it is. A layer with an empty list
    gets a shuffled one from its folder instead. Clip roles mean nothing to a
    layer whose presets do not follow its clips, so those layers get a
    shuffled list for ``"cue roles"``, as many presets as the song needs.
    """
    rng = rng or random.Random()
    plan: RepopulatePlan = {}
    for slot in session.layer_z_order:
        runtime = session.layers.get(slot)
        if runtime is None or runtime.preset_switching != "on":
            continue
        trigger = runtime.preset_switching_trigger
        if trigger == "off":
            continue
        each_clip = trigger == "timeline"
        if mode == "keep":
            kept = (
                kept_list_for_clips(
                    runtime.preset_list, on_segment_populate_count(session, slot)
                )
                if each_clip
                else list(runtime.preset_list)
            )
            if kept:
                plan[slot] = kept
                continue
            mode_for_slot = "directory random"
        elif mode == "cue roles" and not each_clip:
            mode_for_slot = "directory random"
        else:
            mode_for_slot = mode
        if mode_for_slot == "cue roles":
            plan[slot] = plan_from_cue_marker_roles(session, slot, catalog=catalog, rng=rng)
            continue
        plan[slot] = plan_from_directory(
            session,
            slot,
            max_count=None
            if each_clip
            else needed_preset_count(
                song_duration_sec=duration_sec,
                preset_duration=runtime.preset_duration,
                trigger=trigger,
            ),
            order="sequential" if mode_for_slot == "directory sequential" else "random",
            rng=rng,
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
    remaining = list(vetted)
    for slot, entries in plan.items():
        if entries and not isinstance(entries[0], Pick):
            out[slot] = entries
            continue
        count = len(entries)
        out[slot] = [Pick(source) for source in remaining[:count] if source is not None]
        remaining = remaining[count:]
    return out


def apply_repopulate(
    session: TuningSession, plan: RepopulatePlan, *, project_dir: Path
) -> None:
    for slot, entries in plan.items():
        if entries and not isinstance(entries[0], Pick):
            session.layers[slot].preset_list = list(entries)  # type: ignore[arg-type]
            continue
        apply_picks(session, slot, project_dir=project_dir, picks=entries)  # type: ignore[arg-type]
