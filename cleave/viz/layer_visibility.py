"""Timeline level algebra, layers that follow their stems, and per-frame layer enablement."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

from cleave.timeline import (
    LEVEL_EPS,
    SlotCue,
    TimelineFadeGroup,
    TimelineLane,
    copy_lane,
    empty_lane,
    fold_lane_baseline,
    lane_blend_at,
    lane_level_at,
    lane_level_breakpoints,
    lane_level_envelope,
    levels_equal,
    punch_lane,
    phased_bar_times,
    strip_lane_range,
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


def _lane_for_slot(session: TuningSession, slot: str) -> TimelineLane:
    return session.timeline.lanes.get(slot) or empty_lane()


def _inherit_for_slot(session: TuningSession, slot: str) -> float:
    return 1.0 if session.layers[slot].enabled else 0.0


def timeline_defaults(session: TuningSession) -> dict[str, float]:
    """Per-slot inherit values: concrete lane baseline, else layer enabled as 1/0."""
    return {
        slot: (
            float(lane.baseline)
            if (lane := session.timeline.lanes.get(slot)) is not None
            and lane.baseline is not None
            else _inherit_for_slot(session, slot)
        )
        for slot in session.layer_z_order
    }


def timeline_committed_level(
    session: TuningSession,
    slot: str,
    t_sec: float,
) -> float:
    return lane_level_at(
        _lane_for_slot(session, slot),
        t_sec,
        inherit=_inherit_for_slot(session, slot),
    )


def armed_recording_defaults(session: TuningSession) -> dict[str, float]:
    defaults = timeline_defaults(session)
    defaults.update(session.timeline.record_baseline)
    return defaults


def _recording_lane(session: TuningSession, slot: str) -> TimelineLane:
    baseline = session.timeline.record_baseline[slot]
    cues = session.timeline.record_buffer.get(slot, [])
    return TimelineLane(baseline=baseline, cues=list(cues))


def armed_recording_level(
    session: TuningSession,
    slot: str,
    t_sec: float,
) -> float:
    """Level for a record-pass slot during an active take."""
    return lane_level_at(_recording_lane(session, slot), t_sec, inherit=1.0)


def committed_level_outside_punch(
    session: TuningSession,
    slot: str,
    record_start: float,
    record_stop: float,
) -> float:
    """Committed level at *record_stop* ignoring cues inside the punch."""
    stripped = strip_lane_range(
        _lane_for_slot(session, slot),
        record_start,
        record_stop,
    )
    return lane_level_at(
        stripped,
        record_stop,
        inherit=_inherit_for_slot(session, slot),
    )


def _punch_cues_for_slot(
    session: TuningSession,
    slot: str,
    record_start: float,
    record_stop: float,
) -> list[SlotCue]:
    tl = session.timeline
    punch: list[SlotCue] = []
    baseline = tl.record_baseline[slot]
    if not levels_equal(baseline, timeline_committed_level(session, slot, record_start)):
        punch.append(SlotCue(t=record_start, level=baseline))
    punch.extend(tl.record_buffer.get(slot, []))
    end_level = armed_recording_level(session, slot, record_stop)
    committed_at_stop = timeline_committed_level(session, slot, record_stop)
    if not levels_equal(end_level, committed_at_stop):
        punch.append(SlotCue(t=record_stop, level=committed_at_stop))
    return punch


def build_record_punch_cues(
    session: TuningSession,
    record_start: float,
    record_stop: float,
    *,
    slots: set[str] | None = None,
) -> None:
    """Fold baselines and punch the take into each armed lane."""
    tl = session.timeline
    target_slots = set(tl.record_baseline) if slots is None else slots
    for slot in target_slots:
        if slot not in tl.record_baseline:
            continue
        slot_start = tl.record_slot_start_sec.get(slot, record_start)
        lane = fold_lane_baseline(
            _lane_for_slot(session, slot), _inherit_for_slot(session, slot)
        )
        new_cues = _punch_cues_for_slot(session, slot, slot_start, record_stop)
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


class VisibilityOwner(Enum):
    """What, other than the user's own switch, decides when a layer shows."""

    TIMELINE = "timeline"
    STEMS = "stems"


def layer_visibility_owner(
    session: TuningSession, slot: str
) -> VisibilityOwner | None:
    """The timeline, or *slot*'s stem under Layout's automatic layer
    visibility, while it decides when *slot* shows; None while the layer's
    switch and solo do."""
    if session.solo_slot is not None:
        return None
    if session.timeline.enabled:
        return VisibilityOwner.TIMELINE
    if stem_presence_applies(session, slot):
        return VisibilityOwner.STEMS
    return None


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
    return _stem_lanes(session, enabled=True).get(slot) or empty_lane()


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
        return {slot: StripLane(_lane_for_slot(session, slot), False) for slot in slots}
    stems: dict[str, TimelineLane] = {}
    if session.layout.auto_visibility and session.signals is not None:
        stems = {
            **_stem_lanes(session, enabled=True),
            **_stem_lanes(session, enabled=False),
        }
    return {
        slot: StripLane(stems.get(slot) or TimelineLane(baseline=1.0, cues=[]), True)
        for slot in slots
    }


def stem_presence_playing(session: TuningSession, slot: str, t_sec: float) -> bool:
    """Whether *slot*'s stem counts as playing at *t_sec*, before any fade."""
    lane = stem_presence_lane(session, slot)
    return lane_level_at(lane, t_sec, inherit=1.0) > LEVEL_EPS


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
        inherit=1.0,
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

    The strip, recording, and overrides read this, so an audition never ends
    up in a take.
    """
    from cleave.viz.editor_mode_controls import curation_focus_slot

    focus = curation_focus_slot(session)
    if focus is not None:
        # Curation: only the focus layer renders (ignore solo, timeline, enable flags).
        return slot == focus
    if session.solo_slot is not None:
        return slot == session.solo_slot
    if not session.timeline.enabled:
        if stem_presence_applies(session, slot):
            return stem_presence_playing(session, slot, t_sec)
        return session.layers[slot].enabled
    tl = session.timeline
    if tl.recording:
        if slot in tl.record_baseline:
            return armed_recording_level(session, slot, t_sec) > LEVEL_EPS
        if slot in tl.override_slots:
            return tl.override_visible.get(slot, True)
        return timeline_committed_level(session, slot, t_sec) > LEVEL_EPS
    if slot in tl.override_slots:
        return tl.override_visible.get(slot, True)
    return timeline_committed_level(session, slot, t_sec) > LEVEL_EPS


def timeline_levels_apply(frame: LimiterFrameState, slot: str) -> bool:
    """True when the timeline level envelope drives FBO enable/opacity for *slot*."""
    if frame.solo_slot is not None:
        return False
    if is_preset_curation_mode(frame.editor_mode):
        return False
    tl = frame.timeline
    if not tl.enabled:
        return False
    if tl.recording:
        return False
    if slot in tl.override_slots:
        return False
    return True


def _level_eval_duration(lane: TimelineLane, t_sec: float, fade_out: float) -> float:
    last_cue = max((cue.t for cue in lane.cues), default=0.0)
    pad = max(0.0, float(fade_out)) + 1.0
    return max(t_sec + pad, last_cue + pad, 1.0)


def timeline_level_multiplier(
    session: TuningSession,
    slot: str,
    t_sec: float,
) -> float:
    """Committed-lane level in ``[0, 1]`` (ignores solo/override/preview)."""
    tl = session.timeline
    lane = _lane_for_slot(session, slot)
    hard_cut_fades, soft_cut_fades = clip_fade_groups(session, slot)
    glide = clip_glide_seconds(session)
    max_fade_out = 0.0
    if hard_cut_fades.enabled:
        max_fade_out = max(max_fade_out, hard_cut_fades.fade_out)
    if soft_cut_fades.enabled:
        max_fade_out = max(max_fade_out, soft_cut_fades.fade_out)
    breakpoints = lane_level_breakpoints(
        lane,
        inherit=_inherit_for_slot(session, slot),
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
    return lane_blend_at(_lane_for_slot(session, slot), t_sec)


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
                cue_blend = lane_blend_at(_lane_for_slot(session, slot), t_sec)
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
    the ones that are off while their switch decides."""
    solo = session.solo_slot
    if solo is not None:
        return frozenset(slot for slot in session.layer_z_order if slot != solo)
    if session.timeline.enabled:
        return frozenset()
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
    # With the timeline off nothing can be armed, taken over, or recorded, and
    # each eye is the layer's own switch.
    own_clips = tl.enabled
    recording = tl.recording and own_clips
    monitor_visible = {
        slot: (
            layer_enabled_in_mix(session, slot, position_sec)
            if own_clips
            else session.layers[slot].enabled
        )
        for slot in slots
    }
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
        defaults=timeline_defaults(session),
        position_sec=position_sec,
        duration_sec=duration_sec,
        focus_row=focus_row,
        monitor_visible=monitor_visible,
        solo_slot=session.solo_slot,
        slot_stems={slot: session.layers[slot].stem for slot in session.layer_z_order},
        override_slots=set(tl.override_slots) if own_clips else set(),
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
