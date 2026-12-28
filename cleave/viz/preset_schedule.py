"""What each timeline row shows of its layer's presets, and timer slices as clips.

``timer_slices`` works out which preset an on-a-timer layer plays in each
part of its clips. Slices are never stored: they follow the clips, the preset
list, and the preset duration. ``row_labels`` gives the parts a row names, for
every way a layer can change presets, so the strip and the clip menu agree.
``bake_timer_slices`` turns the slices into clips when a timer layer moves to
"timeline clip".
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from cleave.preset_library import BlacklistReason
from cleave.preset_list_entry import PresetListEntry
from cleave.timeline import (
    MIN_CLIP_SEC,
    TimelineClip,
    clip_butts_previous,
    clip_shown_preset,
    clip_starts_preset,
    empty_lane,
    lane_clips,
    set_clip_preset,
    split_clip,
)
from cleave.viz.clip_presets import (
    CONTINUES_GLYPH,
    clip_preset_list,
    deal_list_onto_clips,
    fill_empty_clips,
    layer_inherit,
    preset_label,
    row_switching_clips,
    seed_timeline,
    spare_preset_count,
    timeline_is_empty,
)
from cleave.viz.session import TuningSession
from cleave.viz.timeline_clip_edits import row_clips, selected_clip

PROJECTM_LABEL = "projectM"


@dataclass(frozen=True)
class TimerSlice:
    """Part of a clip over which a timer layer plays one preset.

    ``index`` is its preset list entry. ``continues`` marks a clip's first
    slice that carries on the preset shown before it.
    """

    clip_start: float
    start: float
    end: float
    index: int
    entry: PresetListEntry
    continues: bool


def timer_slices(
    clips: Sequence[TimelineClip],
    period: float,
    entries: Sequence[PresetListEntry],
) -> list[TimerSlice]:
    """Each clip cut where the timer changes preset, in time order.

    Song time drives the timer, so time spent in gaps counts and a short list
    loops, as playback does. Neighbours with the same preset are one slice.
    """
    if not entries:
        return []
    # Playback's own floor (``_advance_timer_indexed``).
    period = max(0.001, float(period))
    slices: list[TimerSlice] = []
    shown_k: int | None = None
    for clip in clips:
        k = math.floor(clip.start / period)
        start = clip.start
        while start < clip.end:
            end = min(clip.end, (k + 1) * period)
            if end > start:
                index = k % len(entries)
                entry = entries[index]
                last = slices[-1] if slices else None
                if (
                    last is not None
                    and last.clip_start == clip.start
                    and last.entry.file == entry.file
                ):
                    slices[-1] = TimerSlice(
                        last.clip_start,
                        last.start,
                        end,
                        last.index,
                        last.entry,
                        last.continues,
                    )
                else:
                    slices.append(
                        TimerSlice(
                            clip.start,
                            start,
                            end,
                            index,
                            entry,
                            start == clip.start
                            and _same_throughout(entries, shown_k, k),
                        )
                    )
                shown_k = k
            start = max(start, end)
            k += 1
    return slices


def timer_first_times(
    clips: Sequence[TimelineClip],
    period: float,
    entry_count: int,
    *,
    timeline_enabled: bool,
    duration_sec: float,
) -> tuple[float | None, ...]:
    """When the timer first shows each list entry, or None for one it never does.

    With the timeline off the layer may show for the whole song.
    """
    first: list[float | None] = [None] * entry_count
    left = entry_count
    period = max(0.001, float(period))
    spans = (
        [(clip.start, clip.end) for clip in clips]
        if timeline_enabled
        else [(0.0, duration_sec)]
    )
    for start, end in spans:
        k = math.floor(start / period)
        while left and k * period < end:
            index = k % entry_count
            # Rounding can put a period's end on the clip's start.
            if first[index] is None and (k + 1) * period > start:
                first[index] = max(start, k * period)
                left -= 1
            k += 1
    return tuple(first)


def _same_throughout(
    entries: Sequence[PresetListEntry], shown_k: int | None, k: int
) -> bool:
    """Whether the timer kept one preset from period ``shown_k`` through ``k``."""
    if shown_k is None:
        return False
    file = entries[k % len(entries)].file
    first = max(shown_k, k - len(entries))
    return all(entries[j % len(entries)].file == file for j in range(first, k))


@dataclass(frozen=True)
class RowPresets:
    """How a layer's presets change, as its timeline row needs it."""

    trigger: str = "off"
    period: float = 0.0
    entries: tuple[PresetListEntry, ...] = ()
    layer_preset: str | None = None


def row_presets(session: TuningSession, slot: str) -> RowPresets:
    layer = session.layers[slot]
    if not layer.plays_list and not (
        # A clip that should hold a preset says so when the list is empty.
        layer.preset_switching == "on" and layer.preset_switching_trigger == "timeline"
    ):
        current = layer.playlist.current
        return RowPresets(layer_preset=None if current is None else current.name)
    return RowPresets(
        trigger=layer.preset_switching_trigger,
        period=float(layer.preset_duration),
        entries=tuple(layer.preset_list),
    )


def strip_presets(session: TuningSession, slot: str) -> RowPresets:
    """How a layer's presets change on the clips its strip row shows.

    With the timeline off, a layer whose presets change on each clip holds the
    one it is playing, and the clips shown carry none.
    """
    presets = row_presets(session, slot)
    if session.timeline.enabled or presets.trigger != "timeline":
        return presets
    layer = session.layers[slot]
    held = layer.auto_preset_path or layer.playlist.current
    if held is None:
        return RowPresets()
    # A list entry's file is a project copy; the row names its original.
    name = next(
        (e.display_name for e in layer.preset_list if e.file.name == held.name),
        held.name,
    )
    return RowPresets(layer_preset=name)


@dataclass(frozen=True)
class RowLabel:
    """Part of a clip and what the row writes on it.

    ``soft`` draws its start as a faint divider: what plays carries on across
    it, or it is a timer change rather than a clip's own edge. ``empty`` marks
    a clip that should start a preset but holds none. ``index`` is the preset
    list entry of a timer slice.
    """

    clip: TimelineClip
    start: float
    end: float
    text: str
    soft: bool = False
    empty: bool = False
    index: int | None = None


def row_labels(
    clips: Sequence[TimelineClip], presets: RowPresets
) -> list[RowLabel]:
    """What a row writes on its clips."""
    if presets.trigger == "timeline":
        return [_each_clip_label(clips, clip) for clip in clips]
    if presets.trigger == "timer":
        return _timer_labels(clips, presets)
    if presets.trigger == "projectm":
        return _steady_labels(clips, PROJECTM_LABEL) if presets.entries else []
    if presets.layer_preset is None:
        return []
    return _steady_labels(clips, preset_label(presets.layer_preset))


def _each_clip_label(
    clips: Sequence[TimelineClip], clip: TimelineClip
) -> RowLabel:
    if not clip_starts_preset(clips, clip):
        return RowLabel(clip, clip.start, clip.end, CONTINUES_GLYPH, soft=True)
    if clip.preset is None:
        return RowLabel(clip, clip.start, clip.end, CONTINUES_GLYPH, empty=True)
    return RowLabel(
        clip, clip.start, clip.end, preset_label(clip.preset.display_name)
    )


def _steady_labels(clips: Sequence[TimelineClip], text: str) -> list[RowLabel]:
    """One thing plays throughout: the first clip names it, the rest continue it."""
    return [
        RowLabel(
            clip,
            clip.start,
            clip.end,
            text if position == 0 else CONTINUES_GLYPH,
            soft=clip_butts_previous(clips, clip),
        )
        for position, clip in enumerate(clips)
    ]


def _timer_labels(
    clips: Sequence[TimelineClip], presets: RowPresets
) -> list[RowLabel]:
    by_start = {clip.start: clip for clip in clips}
    labels: list[RowLabel] = []
    for part in timer_slices(clips, presets.period, presets.entries):
        clip = by_start[part.clip_start]
        inside = part.start > clip.start
        labels.append(
            RowLabel(
                clip,
                part.start,
                part.end,
                (
                    CONTINUES_GLYPH
                    if part.continues
                    else preset_label(part.entry.display_name)
                ),
                soft=inside or (part.continues and clip_butts_previous(clips, clip)),
                index=part.index,
            )
        )
    return labels


@dataclass(frozen=True)
class ClipPresetRow:
    """The selected clip's preset as the inspector's Preset row shows it.

    ``trigger`` is the layer's switching trigger (``"off"`` while switching is
    off, or has no list to play). ``text`` is the row value. ``file``
    is the preset playing at the clip's start, for curation markers; None when
    projectM or there is none. ``list_index`` is the timer's preset
    list entry at the clip's start. ``position`` is where the preset sits in
    the layer's preset list (empty while switching is off: the row then shows
    its place in the folder). Markers, tags, and blacklist come from the
    preset library, filled in by the view state builder.
    """

    trigger: str
    text: str
    position: str = ""
    file: Path | None = None
    list_index: int | None = None
    markers: str = ""
    tags: tuple[str, ...] = ()
    blacklist: tuple[BlacklistReason, str] | None = None

    @property
    def browsable(self) -> bool:
        """Whether a double-click opens the preset browser to replace it."""
        if self.trigger == "projectm":
            return False
        if self.trigger == "timer":
            return self.list_index is not None
        return True


def clip_preset_row(
    session: TuningSession,
    slot: str,
    clips: Sequence[TimelineClip],
    clip: TimelineClip,
) -> ClipPresetRow:
    """What plays during *clip*, for every way the layer can change presets."""
    presets = row_presets(session, slot)
    if presets.trigger == "projectm":
        return ClipPresetRow(
            "projectm",
            PROJECTM_LABEL,
            position=f"list of {len(presets.entries)}",
        )
    if presets.trigger == "timeline":
        return _each_clip_row(clips, clip, presets.entries)
    if presets.trigger == "timer":
        return _timer_row(clips, clip, presets)
    current = session.layers[slot].playlist.current
    if current is None:
        return ClipPresetRow("off", "none")
    return ClipPresetRow("off", preset_label(current.name), file=current)


def selected_clip_preset_row(
    session: TuningSession, slot: str, duration_sec: float
) -> ClipPresetRow | None:
    """What plays during *slot*'s selected clip, or None with no clip selected."""
    clip = selected_clip(session, slot, duration_sec)
    if clip is None:
        return None
    return clip_preset_row(session, slot, row_clips(session, slot, duration_sec), clip)


def _list_position(index: int, entries: Sequence[PresetListEntry]) -> str:
    return f"{index + 1}/{len(entries)}"


def _each_clip_row(
    clips: Sequence[TimelineClip],
    clip: TimelineClip,
    entries: Sequence[PresetListEntry],
) -> ClipPresetRow:
    shown = clip_shown_preset(clips, clip)
    if shown is None:
        return ClipPresetRow("timeline", "none")
    text = preset_label(shown.display_name)
    if not clip_starts_preset(clips, clip) or clip.preset is None:
        text = f"{CONTINUES_GLYPH} {text}"
    position = (
        _list_position(entries.index(shown), entries) if shown in entries else ""
    )
    return ClipPresetRow("timeline", text, position=position, file=shown.file)


def _timer_row(
    clips: Sequence[TimelineClip], clip: TimelineClip, presets: RowPresets
) -> ClipPresetRow:
    parts = [
        part
        for part in timer_slices(clips, presets.period, presets.entries)
        if part.clip_start == clip.start
    ]
    if not parts:
        return ClipPresetRow("timer", "none")
    first = parts[0]
    text = preset_label(first.entry.display_name)
    if first.continues:
        text = f"{CONTINUES_GLYPH} {text}"
    return ClipPresetRow(
        "timer",
        text,
        position=_list_position(first.index, presets.entries),
        file=first.entry.file,
        list_index=first.index,
    )


def label_at(labels: Sequence[RowLabel], t_sec: float) -> RowLabel | None:
    """The label covering ``t_sec``."""
    return next((lab for lab in labels if lab.start <= t_sec < lab.end), None)


def bake_timer_slices(
    session: TuningSession, slot: str, duration_sec: float
) -> None:
    """Cut the row's clips where the timer changes preset, each part holding its own.

    Clips keep their look, cuts, and the gaps between them. A change too close
    to a clip's edge to leave a clip is dropped: the part takes its
    neighbour's preset. The layer's list becomes the presets in clip order,
    then, as spares, those no clip holds.
    """
    layer = session.layers[slot]
    inherit = layer_inherit(session, slot)
    lane = session.timeline.lanes.get(slot) or empty_lane()
    clips = lane_clips(lane, inherit=inherit, duration_sec=duration_sec)
    slices = timer_slices(clips, layer.preset_duration, layer.preset_list)
    if not slices:
        deal_list_onto_clips(session, slot, duration_sec)
        return
    playing: PresetListEntry | None = None
    for clip in clips:
        parts = [part for part in slices if part.clip_start == clip.start]
        # A sliver at the start takes the next part's preset.
        while len(parts) > 1 and parts[0].end - clip.start < MIN_CLIP_SEC:
            parts.pop(0)
        butted = clip_butts_previous(clips, clip)
        for position, part in enumerate(parts):
            start = clip.start if position == 0 else part.start
            if position > 0:
                if clip.end - start < MIN_CLIP_SEC:
                    break
                holder = next(
                    other
                    for other in lane_clips(
                        lane, inherit=inherit, duration_sec=duration_sec
                    )
                    if other.start <= start < other.end
                )
                lane = split_clip(
                    lane, holder, start, inherit=inherit, duration_sec=duration_sec
                )
            carries_on = (
                position == 0
                and butted
                and playing is not None
                and playing.file == part.entry.file
            )
            lane = set_clip_preset(
                lane,
                start,
                None if carries_on else part.entry,
                inherit=inherit,
                duration_sec=duration_sec,
            )
            playing = part.entry
    session.timeline.lanes[slot] = lane
    held = clip_preset_list(session, slot, duration_sec)
    files = {entry.file for entry in held}
    layer.preset_list[:] = [
        *held,
        *(entry for entry in layer.preset_list if entry.file not in files),
    ]


def enter_each_clip(
    session: TuningSession, slot: str, previous: str, duration_sec: float
) -> None:
    """Give the row's clips presets as the layer moves to "timeline clip".

    From the timer, the row is cut where the timer changes preset. Otherwise
    the clips stay and take the list's presets in order, unless they already
    hold the start of the list. Spares then fill empty clips.
    """
    if previous == "timer":
        bake_timer_slices(session, slot, duration_sec)
        return
    held = clip_preset_list(session, slot, duration_sec)
    if held and session.layers[slot].preset_list[: len(held)] == held:
        fill_empty_clips(session, slot, duration_sec)
    else:
        deal_list_onto_clips(session, slot, duration_sec)


@dataclass(frozen=True)
class EachClipChange:
    """What moving a layer to "timeline clip" would do to what the user has made."""

    turns_timeline_on: bool
    clips_before: int
    clips_after: int
    replaced: int
    spares: int
    empty: int

    @property
    def destructive(self) -> bool:
        """Whether anything already there would change or go."""
        return (
            self.turns_timeline_on
            or self.clips_after != self.clips_before
            or self.replaced > 0
        )

    def summary(self) -> str:
        """One sentence for each thing that would happen."""
        parts: list[str] = []
        if self.turns_timeline_on:
            parts.append(
                "The timeline turns on and decides when every layer shows."
            )
        if self.clips_after != self.clips_before:
            parts.append(
                f"{_count(self.clips_before, 'clip')} on this layer "
                f"{'is' if self.clips_before == 1 else 'are'} cut into "
                f"{self.clips_after}, where the timer changes preset."
            )
        else:
            parts.append("This layer's clips are not cut.")
        if self.replaced:
            parts.append(
                f"{_count(self.replaced, 'clip')} "
                f"{'loses its' if self.replaced == 1 else 'lose their'} "
                "earlier preset."
            )
        if self.spares:
            parts.append(
                f"{_count(self.spares, 'preset')} no clip holds "
                f"{'stays in the list as a spare' if self.spares == 1 else 'stay in the list as spares'}."
            )
        if self.empty:
            parts.append(
                f"{_count(self.empty, 'clip')} "
                f"{'gets' if self.empty == 1 else 'get'} no preset."
            )
        parts.append("Undo puts everything back.")
        return "\n".join(parts)


def _count(count: int, noun: str) -> str:
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def each_clip_change(
    session: TuningSession, slot: str, duration_sec: float
) -> EachClipChange:
    """Try moving the layer to "timeline clip", and put everything back."""
    layer = session.layers[slot]
    timeline = session.timeline
    lanes, entries = timeline.lanes, list(layer.preset_list)

    def clips() -> list[TimelineClip]:
        return lane_clips(
            timeline.lanes.get(slot) or empty_lane(),
            inherit=layer_inherit(session, slot),
            duration_sec=duration_sec,
        )

    timeline.lanes = dict(lanes)
    try:
        if not timeline.enabled and timeline_is_empty(session):
            seed_timeline(session)
        before = clips()
        enter_each_clip(
            session, slot, layer.preset_switching_trigger, duration_sec
        )
        after = clips()
        starts = {clip.start: clip for clip in after}
        return EachClipChange(
            turns_timeline_on=not timeline.enabled,
            clips_before=len(before),
            clips_after=len(after),
            replaced=sum(
                1
                for clip in before
                if clip.preset is not None and starts[clip.start].preset != clip.preset
            ),
            spares=spare_preset_count(session, slot, duration_sec),
            empty=sum(
                1
                for clip in row_switching_clips(session, slot, duration_sec)
                if clip.preset is None
            ),
        )
    finally:
        timeline.lanes = lanes
        layer.preset_list[:] = entries
