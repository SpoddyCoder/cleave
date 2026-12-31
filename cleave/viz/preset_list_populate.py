"""Populate a layer's ordered preset_list from the folder or collection it browses.

Each populate is a plan (``plan_*``: which presets, and the pool each came
from) then :func:`apply_picks` (copy them into the project). Vet on pick
runs between the two and swaps out presets that fail checks.
"""

from __future__ import annotations

import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from cleave.default_blacklist import without_default_blacklisted
from cleave.preset_library import in_blacklisted, without_utility
from cleave.preset_screening.vet import Pick
from cleave.preset_list_fill import needed_preset_count
from cleave.preset_playlist import PresetPlaylist, milk_files_in_dir
from cleave.preset_randomize import PresetSource
from cleave.preset_traits import FILL_BANDS, BandOf, FillBand
from cleave.timeline import (
    SlotCue,
    lane_on_transition_cues,
)
from cleave.timeline_presets.frame_fill import DEFAULT_TIMELINE_PRESET_FRAME_FILL, FrameFill
from cleave.viz.clip_fades import clip_fade_groups
from cleave.viz.fill_budget_spans import SpanKey, budget_bands
from cleave.viz.row_lanes import row_lane
from cleave.viz.session import TuningSession
from cleave.preset_list_entry import PresetListEntry
from cleave.viz.user_presets import USER_PRESETS_DIRNAME, copy_with_dedup

DirectoryOrder = Literal["random", "sequential"]


def _switch_cues(session: TuningSession, slot: str) -> list[SlotCue]:
    """Start cues of the layer's clips that start a preset, in time order."""
    hard, soft = clip_fade_groups(session, slot)
    return [
        cue
        for _t, cue in lane_on_transition_cues(
            row_lane(session, slot), hard_cut_fades=hard, soft_cut_fades=soft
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


def copy_into_user_presets(
    project_dir: Path,
    sources: Sequence[Path],
) -> list[PresetListEntry]:
    dest_dir = project_dir / USER_PRESETS_DIRNAME
    return [copy_with_dedup(dest_dir, src) for src in sources if src.is_file()]


def _browses_blacklisted(playlist: PresetPlaylist) -> bool:
    """True on Blacklisted itself or a collection inside it."""
    return playlist.collection == "blacklisted" or in_blacklisted(playlist.collection)


def browse_pool(playlist: PresetPlaylist) -> tuple[Path, ...]:
    """Presets the layer is browsing (folder or collection), blacklist excluded.

    A layer browsing a Blacklisted collection asked for those presets, so it
    gets them.
    """
    if playlist.collection is None:
        return playlist.catalog.visible(milk_files_in_dir(playlist.current_dir))
    paths = playlist.catalog.collection_paths(playlist.collection)
    return paths if _browses_blacklisted(playlist) else playlist.catalog.visible(paths)


def generate_pool(playlist: PresetPlaylist) -> tuple[Path, ...]:
    """:func:`browse_pool` for Generate: the default blacklist and presets
    tagged utility excluded too. A layer pointed at a folder or tag that holds
    only utility presets asked for those, so it gets them."""
    pool = browse_pool(playlist)
    if _browses_blacklisted(playlist):
        return pool
    pool = without_default_blacklisted(pool, playlist.catalog)
    return without_utility(pool, playlist.catalog) or pool


def browse_source(playlist: PresetPlaylist) -> PresetSource:
    """Where the layer browses now, with its presets (blacklist excluded)."""
    return PresetSource(
        browse_pool(playlist),
        folder=None if playlist.collection is not None else playlist.current_dir,
        collection=playlist.collection,
    )


@dataclass(frozen=True)
class FillBudget:
    """The bands each new pick may draw from, by layer and pick.

    A pick with no entry in *bands* draws from the whole folder.
    """

    bands: Mapping[SpanKey, tuple[FillBand, ...]]
    band_of: BandOf

    def pool(
        self, slot: str, index: int, pool: tuple[Path, ...], rng: random.Random
    ) -> tuple[Path, ...]:
        """The part of *pool* the layer's pick *index* may come from.

        One of its bands, picked evenly among those the folder has, so a thin
        band is as likely as a thick one. A folder with none of them gives its
        nearest band, the darker of two.
        """
        wanted = self.bands.get((slot, index), FILL_BANDS)
        if len(wanted) == len(FILL_BANDS) or not pool:
            return pool
        by_band: dict[FillBand, list[Path]] = {}
        for path in pool:
            by_band.setdefault(self.band_of(path), []).append(path)
        held = [band for band in FILL_BANDS if band in by_band]
        offered = [band for band in held if band in wanted]
        if offered:
            return tuple(by_band[rng.choice(offered)])
        places = [FILL_BANDS.index(band) for band in wanted]
        nearest = min(
            held, key=lambda band: min(abs(FILL_BANDS.index(band) - at) for at in places)
        )
        return tuple(by_band[nearest])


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
    budget: FillBudget | None = None,
    pool: tuple[Path, ...] | None = None,
) -> list[Pick]:
    """Picks from *pool*, by default the layer's :func:`browse_pool`.

    Timeline trigger: one pick per on-segment (from lane cues if any).
    Other triggers: the pool's presets (``max_count`` limits the selection;
    ``None`` uses them all).

    ``order="random"`` shuffles or samples; ``order="sequential"`` walks the
    sorted directory order (cycling when more picks than files). A *budget*
    narrows what each random pick may draw from.
    """
    layer = session.layers[slot]
    if pool is None:
        pool = browse_pool(layer.playlist)
    if not pool:
        return []
    rng = rng or random.Random()
    if layer.preset_switching_trigger == "timeline":
        count = on_segment_populate_count(session, slot)
        if order == "sequential":
            sources = [pool[i % len(pool)] for i in range(count)]
        else:
            pools = [
                pool if budget is None else budget.pool(slot, index, pool, rng)
                for index in range(count)
            ]
            return [Pick(rng.choice(part), part) for part in pools]
    elif order == "sequential":
        sources = list(pool)
        if max_count is not None:
            sources = sources[:max_count]
    elif max_count is None:
        sources = list(pool)
        rng.shuffle(sources)
    else:
        if budget is not None:
            pool = budget.pool(slot, 0, pool, rng)
        sources = rng.sample(pool, min(max_count, len(pool)))
    return [Pick(source, pool) for source in sources]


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
    duration_sec: float,
    rng: random.Random | None = None,
) -> None:
    """:func:`plan_repopulate`, then :func:`apply_repopulate`."""
    plan = plan_repopulate(
        session, mode=mode, duration_sec=duration_sec, rng=rng
    )
    apply_repopulate(session, plan, project_dir=project_dir)


RepopulatePlan = dict[str, list[Pick | PresetListEntry]]
"""Per layer, its new list: entries it keeps, and new picks to copy in."""

def generate_slots(session: TuningSession, *, split: bool | None = None) -> list[str]:
    """Layers Generate timeline arranges, as a *split* screen or layered, or as
    split screen is now. One that is placed, or layered above the Post-FX line, is
    not a full picture to lead with, and one outside the split screen has no region
    to give, so Generate leaves it, its clips, and its presets alone."""
    if session.layout.split if split is None else split:
        return list(session.split_members)
    return [slot for slot in session.layer_z_order if not session.stands_apart(slot)]


def repopulate_slots(session: TuningSession) -> list[str]:
    """Layers whose lists Generate sets: unlocked, switching presets, and among
    ``generate_slots``."""
    return [
        slot
        for slot in generate_slots(session)
        if not (layer := session.layers[slot]).locked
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
    empty list under either current list choice, and a short one under
    ``"top up"``.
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
    return True


def _plan_top_up(
    session: TuningSession,
    slot: str,
    *,
    duration_sec: float,
    rng: random.Random,
    budget: FillBudget | None = None,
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
    pool = generate_pool(layer.playlist)
    if need == 0 or not pool:
        return list(kept)
    held = {Path(entry.source) for entry in kept if entry.source is not None}
    if budget is not None and each_clip:
        return [*kept, *_budgeted_top_up(slot, len(kept), need, pool, held, rng, budget)]
    if budget is not None:
        pool = budget.pool(slot, 0, pool, rng)
    fresh = [path for path in pool if path not in held]
    rng.shuffle(fresh)
    if each_clip:
        cycle = fresh or list(pool)
        sources = [cycle[i % len(cycle)] for i in range(need)]
    else:
        sources = fresh[:need]
    return [*kept, *(Pick(source, pool) for source in sources)]


def _budgeted_top_up(
    slot: str,
    first: int,
    need: int,
    pool: tuple[Path, ...],
    held: set[Path],
    rng: random.Random,
    budget: FillBudget,
) -> list[Pick]:
    """New presets for the layer's clips from the *first* on, each from its own
    bands, and none twice while its bands have another."""
    used = set(held)
    picks: list[Pick] = []
    for index in range(first, first + need):
        part = budget.pool(slot, index, pool, rng)
        source = rng.choice([path for path in part if path not in used] or part)
        used.add(source)
        picks.append(Pick(source, part))
    return picks


def _fill_budget(
    session: TuningSession,
    *,
    mode: str,
    duration_sec: float,
    band_of: BandOf,
    frame_fill: FrameFill,
) -> FillBudget:
    kept: dict[str, list[PresetListEntry]] = {}
    for slot in repopulate_slots(session):
        entries = session.layers[slot].preset_list
        each_clip = session.layers[slot].preset_switching_trigger == "timeline"
        if mode == "keep" and each_clip:
            kept[slot] = kept_list_for_clips(
                entries, on_segment_populate_count(session, slot)
            )
        elif mode in ("keep", "top up"):
            kept[slot] = _unique(entries) if each_clip else list(entries)
    bands = budget_bands(
        session,
        duration_sec=duration_sec,
        band_of=band_of,
        frame_fill=frame_fill,
        picked_slots=repopulate_folder_slots(
            session, mode=mode, duration_sec=duration_sec
        ),
        kept=kept,
    )
    return FillBudget(bands, band_of)


def plan_repopulate(
    session: TuningSession,
    *,
    mode: str,
    duration_sec: float,
    rng: random.Random | None = None,
    band_of: BandOf | None = None,
    frame_fill: FrameFill = DEFAULT_TIMELINE_PRESET_FRAME_FILL,
) -> RepopulatePlan:
    """What Generate timeline gives the preset lists of layers that switch.

    ``mode`` is a ``TimelinePresetRepopulate`` value. On each-clip layers
    ``"keep"`` loops the layer's own list over its clips; on timer or
    projectM it leaves the list as it is. ``"top up"`` keeps the list and
    adds new presets from the folder where it runs short. A layer with an
    empty list gets a shuffled one from its folder under either. Locked
    layers, and those Generate does not arrange, keep their lists. New presets come from :func:`generate_pool`.

    With *band_of*, shuffled picks keep to the fill budget for *frame_fill*
    (``cleave.timeline_presets.fill_budget``); picks in folder order do not,
    and ``"anything"`` has no budget.
    """
    rng = rng or random.Random()
    budget = (
        _fill_budget(
            session,
            mode=mode,
            duration_sec=duration_sec,
            band_of=band_of,
            frame_fill=frame_fill,
        )
        if band_of is not None
        and frame_fill != "anything"
        and mode != "directory sequential"
        else None
    )
    plan: RepopulatePlan = {}
    for slot in repopulate_slots(session):
        runtime = session.layers[slot]
        trigger = runtime.preset_switching_trigger
        each_clip = trigger == "timeline"
        if mode in ("keep", "top up") and runtime.preset_list:
            if mode == "top up":
                plan[slot] = _plan_top_up(
                    session, slot, duration_sec=duration_sec, rng=rng, budget=budget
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
        plan[slot] = list(
            plan_from_directory(
                session,
                slot,
                max_count=None if each_clip else _list_size(session, slot, duration_sec),
                order="sequential" if mode == "directory sequential" else "random",
                rng=rng,
                budget=budget,
                pool=generate_pool(runtime.playlist),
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
