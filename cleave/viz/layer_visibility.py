"""Timeline level algebra, layers that follow their stems, and per-frame layer enablement."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from cleave.timeline import (
    LEVEL_EPS,
    SlotCue,
    TimelineFadeGroup,
    TimelineLane,
    copy_lane,
    lane_blend_at,
    lane_level_at,
    lane_level_breakpoints,
    lane_level_envelope,
    levels_equal,
    punch_lane,
    phased_bar_times,
    strip_lane_range,
    whole_song_lane,
)
from cleave.song_length import song_length_seconds
from cleave.viz.clip_fades import clip_fade_groups, clip_glide_seconds
from cleave.viz.placement_snap import snap_active
from cleave.viz.preset_schedule import strip_presets
from cleave.viz.editor_mode_controls import (
    is_preset_curation_mode,
    render_sections_active,
)
from cleave.viz.focus_nav import FocusCursor, TimelineFocus
from cleave.viz.overlay_items import text_layer_key, text_layer_label
from cleave.viz.session import TuningSession
from cleave.viz.strip_rows import text_row_keys
from cleave.viz.timeline_strip_flash import (
    prune_expired_arm_flashes,
    prune_expired_selected_clip_flash,
)
from cleave.viz.timeline_strip_layout import ROW_HEADER_TARGETS
from cleave.viz.timeline_strip_state import TextRow, TimelineViewState

if TYPE_CHECKING:
    from cleave.viz.layer import StemLayer
    from cleave.viz.visual_limiter import LimiterFrameState


# Generated cue times are rounded to 6 decimals; the beats a take snaps to are not.
_TAKE_EDGE_EPS = 1e-5


def timeline_committed_level(
    session: TuningSession,
    slot: str,
    t_sec: float,
) -> float:
    return lane_level_at(
        session.timeline.lane(slot),
        t_sec,
    )


def armed_recording_level(
    session: TuningSession,
    slot: str,
    t_sec: float,
) -> float:
    """Level for a record-pass slot during an active take."""
    return lane_level_at(session.timeline.take_lane(slot), t_sec)


def committed_level_outside_punch(
    session: TuningSession,
    slot: str,
    record_start: float,
    record_stop: float,
) -> float:
    """Committed level at *record_stop* ignoring cues inside the punch."""
    stripped = strip_lane_range(
        session.timeline.lane(slot),
        record_start,
        record_stop,
    )
    return lane_level_at(
        stripped,
        record_stop,
    )


def _cue_on_edge(lane: TimelineLane, t_sec: float) -> SlotCue | None:
    """The cue at *t_sec*, give or take the rounding of stored cue times."""
    return next(
        (cue for cue in lane.cues if abs(cue.t - t_sec) <= _TAKE_EDGE_EPS), None
    )


def _take_opening_cue(
    lane: TimelineLane, baseline: float, start: float
) -> SlotCue | None:
    """The cue a take writes at its start, or None when the row carries on.

    A clip that starts or ends there as the take opened stays as it was.
    """
    on_edge = _cue_on_edge(lane, start)
    if on_edge is not None and levels_equal(on_edge.level, baseline):
        return on_edge
    before = lane.baseline
    for cue in lane.cues:
        if cue.t >= start:
            break
        before = cue.level
    if levels_equal(baseline, before):
        return None
    return SlotCue(t=start, level=baseline)


def _take_closing_cue(
    lane: TimelineLane,
    take: TimelineLane,
    opening: SlotCue | None,
    start: float,
    stop: float,
) -> SlotCue | None:
    """The cue that gives the row back to its own clips where a take stops,
    or None when the take ends as they play on.

    A clip the take stops inside resumes with its look, and with its preset
    when the take recorded over its start, as in ``overwrite_span``.
    """
    level = lane_level_at(take, stop)
    blend = lane_blend_at(take, stop)
    held = _cue_on_edge(lane, stop)
    on_edge = held is not None
    if held is None:
        held = next((cue for cue in reversed(lane.cues) if cue.t <= stop), None)
    if held is None:
        if levels_equal(level, lane.baseline):
            return None
        return SlotCue(t=stop, level=lane.baseline)
    merges = levels_equal(held.level, level) and held.blend == blend
    butted = level > LEVEL_EPS and held.level > LEVEL_EPS
    if on_edge or (
        held.t >= start and (opening is None or held.t != opening.t)
    ):
        # The clip's start: on the edge, or recorded over.
        recast = held.recast or (butted and held.preset is not None)
        return replace(
            held,
            t=held.t if on_edge else stop,
            recast=recast,
            anchor=held.anchor or (on_edge and butted and merges and not recast),
        )
    if merges:
        return None
    return SlotCue(t=stop, level=held.level, blend=held.blend, role=held.role)


def _punch_cues_for_slot(
    session: TuningSession,
    slot: str,
    record_start: float,
    record_stop: float,
    duration_sec: float,
) -> list[SlotCue]:
    tl = session.timeline
    lane = tl.lane(slot)
    buffer = tl.record_buffer.get(slot, [])
    baseline = tl.record_baseline[slot]
    opening = _take_opening_cue(lane, baseline, record_start)
    if opening is not None and any(cue.t == opening.t for cue in buffer):
        # A press at the very start takes its place.
        opening = None
    punch = [*([] if opening is None else [opening]), *buffer]
    if record_stop < duration_sec:
        closing = _take_closing_cue(
            lane, tl.take_lane(slot), opening, record_start, record_stop
        )
        if closing is not None:
            punch.append(closing)
    return punch


def build_record_punch_cues(
    session: TuningSession,
    record_start: float,
    record_stop: float,
    *,
    slots: set[str] | None = None,
    duration_sec: float = math.inf,
) -> None:
    """Punch the take into each armed lane."""
    tl = session.timeline
    target_slots = set(tl.record_baseline) if slots is None else slots
    for slot in target_slots:
        if slot not in tl.record_baseline:
            continue
        slot_start = tl.record_slot_start_sec.get(slot, record_start)
        lane = tl.lane(slot)
        new_cues = _punch_cues_for_slot(
            session, slot, slot_start, record_stop, duration_sec
        )
        tl.lanes[slot] = punch_lane(lane, slot_start, record_stop, new_cues)


def stem_presence_applies(session: TuningSession, slot: str) -> bool:
    """True when *slot*'s stem decides whether it shows: Layout set to stems, timeline off."""
    from cleave.viz.editor_mode_controls import curation_focus_slot

    if not session.layout.auto_visibility or session.signals is None:
        return False
    if session.timeline.enabled or session.solo_slot is not None:
        return False
    if curation_focus_slot(session) is not None:
        return False
    return session.layers[slot].enabled


def _stem_lanes(session: TuningSession, *, enabled: bool) -> dict[str, TimelineLane]:
    """The stem lanes of every layer that is on, or of every one that is off.

    Layers that are on keep the frame from going dark between them. One that
    is off cannot, so its lane is where its own stem plays.
    """
    signals = session.signals
    if signals is None:
        return {}
    layout = session.layout
    cache = session.stem_presence if enabled else session.off_stem_presence
    return cache.lanes(
        signals,
        {
            name: session.layers[name].stem
            for name in session.layer_z_order
            if session.layers[name].enabled == enabled
        },
        bar_times=phased_bar_times(
            signals.downbeat_times,
            signals.beat_times,
            session.timeline.bar_phase_offset,
        ),
        marker_times=tuple(session.song_markers.times),
        silent_stems=session.silent_stems,
        sensitivity=layout.stem_sensitivity,
        hold_bars=layout.stem_hold_bars,
        hold_sec=layout.stem_hold_sec,
        snap=layout.stem_snap,
        never_dark=enabled,
    )


def stem_presence_lane(session: TuningSession, slot: str) -> TimelineLane:
    """The on/off lane of *slot*'s stem over the song (enabled layers only)."""
    return _stem_lanes(session, enabled=True).get(slot) or whole_song_lane()


@dataclass(frozen=True)
class StripLane:
    """What a layer's strip row shows. ``derived`` marks clips Cleave worked
    out, from the stem or for the whole song, rather than the row's own."""

    lane: TimelineLane
    derived: bool


def strip_lanes(session: TuningSession) -> dict[str, StripLane]:
    """Every layer's strip lane: when it would play, were it on.

    Its own clips while the timeline is on. While it is off, where its stem
    plays under Layout's automatic layer visibility, else the whole song.
    Solo, an audition, and curation change what is drawn, not these.
    """
    slots = session.layer_z_order
    if session.timeline.enabled:
        return {slot: StripLane(session.timeline.lane(slot), False) for slot in slots}
    stems: dict[str, TimelineLane] = {}
    if session.layout.auto_visibility and session.signals is not None:
        stems = {
            **_stem_lanes(session, enabled=True),
            **_stem_lanes(session, enabled=False),
        }
    return {
        slot: StripLane(stems.get(slot) or whole_song_lane(), True)
        for slot in slots
    }


def stem_presence_playing(session: TuningSession, slot: str, t_sec: float) -> bool:
    """Whether *slot*'s stem counts as playing at *t_sec*, before any fade."""
    lane = stem_presence_lane(session, slot)
    return lane_level_at(lane, t_sec) > LEVEL_EPS


def stem_presence_fades(session: TuningSession, slot: str) -> TimelineFadeGroup:
    """How *slot* fades as its stem comes and goes.

    A stacked or placed layer fades over the Layout's transition: in lands on
    the bar, out starts on it. A layer in the split steps on the bar, and the
    Regions wipe does the animating.
    """
    layout = session.layout
    fade = 0.0
    if not session.layer_in_split(slot):
        fade = song_length_seconds(
            layout.transition, layout.transition_unit, session.song_tempo
        )
    return TimelineFadeGroup(enabled=fade > 0.0, fade_in=fade, fade_out=fade)


def stem_presence_level(session: TuningSession, slot: str, t_sec: float) -> float:
    """*slot*'s level in ``[0, 1]`` as its stem comes and goes."""
    lane = stem_presence_lane(session, slot)
    fades = stem_presence_fades(session, slot)
    signals = session.signals
    duration = signals.duration_sec if signals is not None else t_sec
    breakpoints = lane_level_breakpoints(
        lane,
        hard_cut_fades=fades,
        soft_cut_fades=fades,
        duration_sec=max(duration, t_sec) + fades.fade_out + 1.0,
    )
    return lane_level_envelope(t_sec, breakpoints)


def effective_layer_enabled(
    session: TuningSession,
    slot: str,
    t_sec: float,
) -> bool:
    """Whether *slot* is drawn: the auditioned layer alone, else the mix."""
    if session.audition is not None:
        return slot == session.audition.slot
    return layer_enabled_in_mix(session, slot, t_sec)


def layer_enabled_in_mix(
    session: TuningSession,
    slot: str,
    t_sec: float,
) -> bool:
    """Whether *slot* shows in the mix, whatever the preset browser auditions.

    The strip reads this, so an audition never shows there.
    """
    from cleave.viz.editor_mode_controls import curation_focus_slot

    focus = curation_focus_slot(session)
    if focus is not None:
        # Curation: only the focus layer renders (ignore solo, timeline, enable flags).
        return slot == focus
    if session.solo_slot is not None:
        return slot == session.solo_slot
    if not session.layers[slot].enabled:
        # Off is off, whatever its clips or its stem say.
        return False
    tl = session.timeline
    if not tl.enabled:
        if stem_presence_applies(session, slot):
            return stem_presence_playing(session, slot, t_sec)
        return True
    return lane_level_at(tl.playing_lane(slot), t_sec) > LEVEL_EPS


def timeline_levels_apply(frame: LimiterFrameState, slot: str) -> bool:
    """True when the timeline level envelope drives FBO enable/opacity for *slot*."""
    if frame.solo_slot is not None:
        return False
    if is_preset_curation_mode(frame.editor_mode):
        return False
    if slot in frame.off_slots:
        return False
    return frame.timeline.enabled


def _level_eval_duration(lane: TimelineLane, t_sec: float, fade_out: float) -> float:
    last_cue = max((cue.t for cue in lane.cues), default=0.0)
    pad = max(0.0, float(fade_out)) + 1.0
    return max(t_sec + pad, last_cue + pad, 1.0)


def timeline_level_multiplier(
    session: TuningSession,
    slot: str,
    t_sec: float,
) -> float:
    """*slot*'s clip level in ``[0, 1]`` (ignores solo, the layer's switch, and preview).

    A row in a take steps with its presses. Every other row fades and glides.
    """
    lane = session.timeline.playing_lane(slot)
    if session.timeline.in_take(slot):
        return lane_level_at(lane, t_sec)
    hard_cut_fades, soft_cut_fades = clip_fade_groups(session, slot)
    glide = clip_glide_seconds(session)
    max_fade_out = 0.0
    if hard_cut_fades.enabled:
        max_fade_out = max(max_fade_out, hard_cut_fades.fade_out)
    if soft_cut_fades.enabled:
        max_fade_out = max(max_fade_out, soft_cut_fades.fade_out)
    breakpoints = lane_level_breakpoints(
        lane,
        hard_cut_fades=hard_cut_fades,
        soft_cut_fades=soft_cut_fades,
        duration_sec=_level_eval_duration(
            lane, t_sec, max(max_fade_out, glide)
        ),
        glide=glide,
    )
    return lane_level_envelope(t_sec, breakpoints)


def timeline_drives_level(session: TuningSession, slot: str) -> bool:
    """True when the timeline's clip levels set *slot*'s opacity and blend now."""
    from cleave.viz.visual_limiter import LimiterFrameState

    return timeline_levels_apply(LimiterFrameState.from_session(session), slot)


def timeline_blend_at(session: TuningSession, slot: str, t_sec: float) -> str | None:
    """The clip blend mode *slot* holds at *t_sec*; None keeps the layer's own."""
    return lane_blend_at(session.timeline.playing_lane(slot), t_sec)


def apply_layer_visibility(
    session: TuningSession,
    layers_by_slot: dict[str, StemLayer],
    t_sec: float,
) -> None:
    from cleave.viz.visual_limiter import LimiterFrameState

    frame = LimiterFrameState.from_session(session)
    sections_on = render_sections_active(session)
    for slot, layer in layers_by_slot.items():
        compositing = sections_on and not session.layer_in_split(slot)
        if session.audition is None and timeline_levels_apply(frame, slot):
            level = timeline_level_multiplier(session, slot, t_sec)
            layer.visibility_level = level
            layer.fbo.enabled = level > LEVEL_EPS
            if compositing:
                cue_blend = timeline_blend_at(session, slot, t_sec)
                if cue_blend is not None:
                    layer.fbo.blend_mode = cue_blend
                else:
                    layer.fbo.blend_mode = session.layers[slot].blend_mode
            else:
                layer.fbo.blend_mode = "screen"
        elif session.audition is None and stem_presence_applies(session, slot):
            level = stem_presence_level(session, slot, t_sec)
            layer.visibility_level = level
            layer.fbo.enabled = level > LEVEL_EPS
            layer.fbo.blend_mode = (
                session.layers[slot].blend_mode if compositing else "screen"
            )
        else:
            layer.visibility_level = 1.0
            layer.fbo.enabled = effective_layer_enabled(session, slot, t_sec)
            if compositing:
                layer.fbo.blend_mode = session.layers[slot].blend_mode
            else:
                layer.fbo.blend_mode = "screen"


def _strip_dimmed_slots(session: TuningSession) -> frozenset[str]:
    """The layers whose clips draw grey: every one but the soloed one, else
    the ones that are off."""
    solo = session.solo_slot
    if solo is not None:
        return frozenset(slot for slot in session.layer_z_order if slot != solo)
    return frozenset(
        slot for slot in session.layer_z_order if not session.layers[slot].enabled
    )


def build_timeline_view_state(
    session: TuningSession,
    position_sec: float,
    duration_sec: float,
    *,
    focus_cursor: FocusCursor | None = None,
    strip_focused: bool = False,
    browse_slot: str | None = None,
    song_marker_page_open: bool = False,
    bar_times: Sequence[float] = (),
    beat_times: Sequence[float] = (),
    paused: bool = True,
) -> TimelineViewState:
    tl = session.timeline
    prune_expired_arm_flashes(tl.arm_flash_start_ms)
    tl.selected_clip_flash_start_ms = prune_expired_selected_clip_flash(
        tl.selected_clip_flash_start_ms
    )
    markers = session.song_markers
    markers.selected_flash_start_ms = prune_expired_selected_clip_flash(
        markers.selected_flash_start_ms
    )
    selected_marker = markers.selected_index if song_marker_page_open else None
    submenu_focused = strip_focused
    focus_row = tl.focus_row
    if strip_focused and isinstance(focus_cursor, TimelineFocus):
        focus_row = focus_cursor.row
    slots = session.layer_z_order
    # With the timeline off nothing can be armed or recorded.
    own_clips = tl.enabled
    recording = tl.recording and own_clips
    # Lights the row numbers, which are buttons during a take.
    showing_slots = frozenset(
        slot
        for slot in slots
        if recording and layer_enabled_in_mix(session, slot, position_sec)
    )
    rows = strip_lanes(session)
    derived_slots = frozenset(slot for slot in slots if rows[slot].derived)
    cut_fades = {}
    for slot in slots:
        if slot in derived_slots:
            fades = stem_presence_fades(session, slot)
            cut_fades[slot] = (fades, fades)
        else:
            cut_fades[slot] = clip_fade_groups(session, slot)
    # A selection made on stored clips says nothing about derived ones.
    selection = tl.clip_selection
    for slot in derived_slots.intersection(selection.slots()):
        selection = selection.without_slot(slot)
    view_start_sec, view_end_sec = tl.strip_view.window(duration_sec)
    shown = text_row_keys(session)
    text_rows = tuple(
        TextRow(
            key,
            text_layer_label(text_layer),
            text_layer.enabled,
            text_layer.clips,
            text_layer.title.enabled,
        )
        for text_layer in session.overlays.text_layers
        if (key := text_layer_key(text_layer.id)) in shown
    )
    return TimelineViewState(
        layer_z_order=list(session.layer_z_order),
        text_rows=text_rows,
        text_locked=session.overlays.locked,
        lanes={slot: copy_lane(rows[slot].lane) for slot in slots},
        derived_slots=derived_slots,
        timeline_on=own_clips,
        dimmed_slots=_strip_dimmed_slots(session),
        position_sec=position_sec,
        duration_sec=duration_sec,
        focus_row=focus_row,
        enabled_slots=frozenset(
            slot for slot in slots if session.layers[slot].enabled
        ),
        showing_slots=showing_slots,
        solo_slot=session.solo_slot,
        slot_stems={slot: session.layers[slot].stem for slot in session.layer_z_order},
        armed_slots=set(tl.armed_slots) if own_clips else set(),
        recording=recording,
        paused=paused,
        locked=tl.locked,
        hover_row_target=(
            (tl.strip_hover[0], tl.strip_hover[1])
            if tl.strip_hover is not None
            and tl.strip_hover[1] is not None
            and tl.strip_hover[0] in ROW_HEADER_TARGETS
            else None
        ),
        hover_button=(
            tl.strip_hover[0]
            if tl.strip_hover is not None and tl.strip_hover[1] is None
            else None
        ),
        record_start_sec=tl.record_start_sec,
        record_slot_start_sec=dict(tl.record_slot_start_sec),
        record_baseline=dict(tl.record_baseline),
        record_buffer={
            slot: list(cues) for slot, cues in tl.record_buffer.items()
        },
        record_high_water_mark=tl.record_high_water_mark,
        presets={
            slot: strip_presets(session, slot) for slot in slots
        },
        submenu_focused=submenu_focused,
        browse_slot=browse_slot,
        arm_flash_start_ms=dict(tl.arm_flash_start_ms) if own_clips else {},
        show_bar_grid=tl.show_bar_grid,
        snap_on=snap_active(tl, has_grid=bool(beat_times)),
        show_preset_names=tl.show_preset_names,
        glide=clip_glide_seconds(session) if own_clips else 0.0,
        bar_grid_times=phased_bar_times(
            bar_times, beat_times, tl.bar_phase_offset
        ),
        beat_grid_times=tuple(beat_times),
        song_marker_times=tuple(session.song_markers.times),
        song_marker_types=tuple(
            marker.marker_type for marker in session.song_markers.markers
        ),
        song_marker_intensities=tuple(
            marker.intensity for marker in session.song_markers.markers
        ),
        selected_song_marker_index=selected_marker,
        song_marker_flash_start_ms=(
            markers.selected_flash_start_ms if selected_marker is not None else None
        ),
        cut_fades=cut_fades,
        clip_selection=selection,
        selected_clip_flash_start_ms=tl.selected_clip_flash_start_ms,
        hover_clip=tl.strip_hover_clip,
        hover_song_marker_index=tl.strip_hover_marker,
        view_start_sec=view_start_sec,
        view_end_sec=view_end_sec,
    )
