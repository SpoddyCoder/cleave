"""The session's layers as fill budget spans: when each preset shows and leads."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence

from cleave.blend_modes import BlendMode
from cleave.preset_list_entry import PresetListEntry
from cleave.preset_traits import BandOf, FillBand
from cleave.song_markers import resolve_sections
from cleave.timeline import (
    TimelineClip,
    TimelineFadeGroup,
    clip_starts_preset,
    empty_lane,
    fold_lane_baseline,
    lane_clips,
    lane_on_transition_cues,
)
from cleave.timeline_presets.fill_budget import Interval, PresetSpan, plan_fill_bands
from cleave.timeline_presets.frame_fill import FrameFill
from cleave.viz.clip_fades import clip_fade_groups
from cleave.viz.session import TuningSession

# Black in these does not leave the layers beneath alone, so fill says nothing
# about how they stack.
_UNBUDGETED_BLENDS: frozenset[BlendMode] = frozenset({"multiply", "difference"})

SpanKey = tuple[str, int]
"""A layer, and which of its presets: the Nth clip that starts one, or 0 for a
layer that switches by itself."""


def _layer_clips(
    session: TuningSession, slot: str, duration_sec: float
) -> list[TimelineClip]:
    layer = session.layers[slot]
    inherit = 1.0 if layer.enabled else 0.0
    lane = session.timeline.lanes.get(slot) if session.timeline.enabled else None
    return lane_clips(lane or empty_lane(), inherit=inherit, duration_sec=duration_sec)


def _budgeted(session: TuningSession, slot: str, clips: Sequence[TimelineClip]) -> bool:
    layer = session.layers[slot]
    return bool(clips) and not any(
        (clip.blend or layer.blend_mode) in _UNBUDGETED_BLENDS for clip in clips
    )


def _leads(
    session: TuningSession, clips: dict[str, list[TimelineClip]]
) -> dict[str, list[Interval]]:
    """When each layer leads: its lead clips, or without any clip roles (no
    song analysis) whenever its clip is the most opaque."""
    if any(clip.role is not None for row in clips.values() for clip in row):
        return {
            slot: [(clip.start, clip.end) for clip in row if clip.role == "lead"]
            for slot, row in clips.items()
        }
    leads: dict[str, list[Interval]] = {slot: [] for slot in clips}
    edges = sorted({t for row in clips.values() for clip in row for t in (clip.start, clip.end)})
    for start, end in zip(edges, edges[1:]):
        on = [
            (clip.level * session.layers[slot].opacity_pct, slot)
            for slot, row in clips.items()
            for clip in row
            if clip.start <= start < clip.end
        ]
        if on:
            leads[max(on, key=lambda item: item[0])[1]].append((start, end))
    return leads


def _fade_out(clip: TimelineClip, hard: TimelineFadeGroup, soft: TimelineFadeGroup) -> float:
    group = {"hard": hard, "soft": soft}.get(clip.cut_out or "")
    if group is None or not group.enabled:
        return 0.0
    return group.fade_out * clip.level / (2.0 if group.crossfade else 1.0)


def _clipped(leads: Sequence[Interval], start: float, end: float) -> tuple[Interval, ...]:
    return tuple(
        (max(start, a), min(end, b)) for a, b in leads if min(end, b) > max(start, a)
    )


def _each_clip_spans(
    session: TuningSession,
    slot: str,
    clips: Sequence[TimelineClip],
    leads: Sequence[Interval],
    held: Sequence[FillBand | None],
) -> list[PresetSpan]:
    """One span per clip that starts a preset, up to the layer's next preset."""
    layer = session.layers[slot]
    hard, soft = clip_fade_groups(session, slot)
    lane = fold_lane_baseline(
        session.timeline.lanes.get(slot) or empty_lane(), 1.0 if layer.enabled else 0.0
    )
    triggers = [
        t for t, _cue in lane_on_transition_cues(lane, hard_cut_fades=hard, soft_cut_fades=soft)
    ]
    runs: list[list[TimelineClip]] = []
    for clip in clips:
        if clip_starts_preset(clips, clip):
            runs.append([clip])
        elif runs:
            runs[-1].append(clip)
    spans: list[PresetSpan] = []
    for index, run in enumerate(runs):
        start, end = run[0].start, run[-1].end
        shown_from = min(start, triggers[index]) if index < len(triggers) else start
        # The next preset of a touching clip blends in over the soft cut.
        tail = (
            layer.soft_cut_duration if run[-1].butts_next else _fade_out(run[-1], hard, soft)
        )
        spans.append(
            PresetSpan(
                (slot, index),
                shown=((shown_from, end + tail),),
                leads=_clipped(leads, start, end),
                fixed=held[index] if index < len(held) else None,
            )
        )
    return spans


def budget_bands(
    session: TuningSession,
    *,
    duration_sec: float,
    band_of: BandOf,
    frame_fill: FrameFill,
    picked_slots: Collection[str],
    kept: Mapping[str, Sequence[PresetListEntry]],
) -> dict[SpanKey, tuple[FillBand, ...]]:
    """The bands each new pick may draw from; a pick with no entry is free.

    *picked_slots* are the layers getting new presets. *kept* is the listed
    presets a layer will play, before any new picks; a layer it leaves out
    plays on with its own list, or takes only new ones if it is picked. All of
    them count against the budget where they play. Split regions share no
    pixels, so a split layout has no budget. Placed layers sit over the picture
    rather than build it up, so they are left out.
    """
    if session.layout.split:
        return {}
    clips = {
        slot: row
        for slot in session.layer_z_order
        if not session.layers[slot].placed
        and _budgeted(session, slot, row := _layer_clips(session, slot, duration_sec))
    }
    leads = _leads(session, clips)
    lead_time = {slot: sum(b - a for a, b in spans) for slot, spans in leads.items()}
    most_leading = max(lead_time, key=lead_time.__getitem__, default=None)
    spans: list[PresetSpan] = []
    for slot, row in clips.items():
        layer = session.layers[slot]
        switching = layer.preset_switching == "on" and layer.preset_switching_trigger != "off"
        if switching and layer.preset_switching_trigger == "timeline":
            entries = kept.get(slot, () if slot in picked_slots else layer.preset_list)
            held = [band_of(entry.file) for entry in entries]
            spans.extend(_each_clip_spans(session, slot, row, leads[slot], held))
            continue
        shown = tuple((clip.start, clip.end) for clip in row)
        if slot in picked_slots:
            # Its switches are not planned: only the layer that leads most of
            # all may go past mostly black.
            spans.append(
                PresetSpan(
                    (slot, 0),
                    shown=shown,
                    leads=tuple(leads[slot]) if slot == most_leading else (),
                    free_running=True,
                )
            )
            continue
        playing = (
            [band_of(entry.file) for entry in layer.preset_list]
            if switching
            else [band_of(p)] if (p := layer.playlist.current) is not None else []
        )
        bright = next((band for band in playing if band != "mostly black"), None)
        spans.append(PresetSpan((slot, 0), shown=shown, fixed=bright or "mostly black"))
    return plan_fill_bands(
        spans,
        resolve_sections(session.song_markers.markers, duration_sec),
        frame_fill,
    )
