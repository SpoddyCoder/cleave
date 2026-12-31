"""Clip level algebra and per-frame layer enablement."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import replace
from typing import TYPE_CHECKING

from cleave.layer_names import visualizer_name
from cleave.layer_order import text_layer_key
from cleave.stems import stem_phrase
from cleave.timeline import (
    LEVEL_EPS,
    SlotCue,
    TimelineLane,
    copy_lane,
    lane_blend_at,
    lane_clips,
    lane_level_at,
    lane_level_breakpoints,
    lane_level_envelope,
    levels_equal,
    punch_lane,
    phased_bar_times,
    strip_lane_range,
)
from cleave.viz.clip_fades import clip_fade_groups, clip_glide_seconds
from cleave.viz.placement_snap import snap_active
from cleave.viz.preset_schedule import row_presets
from cleave.viz.row_lanes import (
    RowLane,
    playing_lane,
    row_lane,
    row_lanes,
    take_lane,
)
from cleave.viz.focus_nav import FocusCursor, TimelineFocus
from cleave.viz.session import (
    TuningSession,
    is_preset_curation_mode,
    render_sections_active,
)
from cleave.viz.strip_rows import (
    layer_rows,
    row_locked,
    strip_line_row,
    strip_row_keys,
    text_row_keys,
)
from cleave.viz.text_items import text_layer_detail
from cleave.viz.timeline_strip_flash import (
    prune_expired_arm_flashes,
    prune_expired_selected_clip_flash,
)
from cleave.viz.timeline_strip_layout import ROW_HEADER_TARGETS
from cleave.viz.timeline_strip_state import TextRow, TimelineViewState

if TYPE_CHECKING:
    from cleave.viz.layer import StemLayer


# Generated cue times are rounded to 6 decimals; the beats a take snaps to are not.
_TAKE_EDGE_EPS = 1e-5


def timeline_committed_level(
    session: TuningSession,
    slot: str,
    t_sec: float,
) -> float:
    return lane_level_at(
        row_lane(session, slot),
        t_sec,
    )


def armed_recording_level(
    session: TuningSession,
    slot: str,
    t_sec: float,
) -> float:
    """Level for a record-pass slot during an active take."""
    return lane_level_at(take_lane(session, slot), t_sec)


def committed_level_outside_punch(
    session: TuningSession,
    slot: str,
    record_start: float,
    record_stop: float,
) -> float:
    """Committed level at *record_stop* ignoring cues inside the punch."""
    stripped = strip_lane_range(
        row_lane(session, slot),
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
    lane = tl.lanes[slot]
    buffer = tl.record_buffer.get(slot, [])
    baseline = tl.record_baseline[slot]
    opening = _take_opening_cue(lane, baseline, record_start)
    if opening is not None and any(cue.t == opening.t for cue in buffer):
        # A press at the very start takes its place.
        opening = None
    punch = [*([] if opening is None else [opening]), *buffer]
    if record_stop < duration_sec:
        closing = _take_closing_cue(
            lane, take_lane(session, slot), opening, record_start, record_stop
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
        lane = tl.lanes[slot]
        new_cues = _punch_cues_for_slot(
            session, slot, slot_start, record_stop, duration_sec
        )
        tl.lanes[slot] = punch_lane(lane, slot_start, record_stop, new_cues)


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
        # Off is off, whatever its clips say.
        return False
    return lane_level_at(playing_lane(session, slot), t_sec) > LEVEL_EPS


def hidden_by_split(session: TuningSession, t_sec: float) -> tuple[str, ...]:
    """The layers behind the split screen that it hides at *t_sec*, front to back:
    all of them while it is solid at full opacity and a visualizer in it shows,
    since the ones that show fill the frame between them. None is hidden while
    none shows, nor where the split screen lets them through. A wipe from an
    empty split counts as filled from its start."""
    if not session.draws_split or not session.layout.split_solid:
        return ()
    group = session.split_group or ()
    if not any(layer_enabled_in_mix(session, slot, t_sec) for slot in group):
        return ()
    return session.behind_split


def timeline_drives_level(session: TuningSession, slot: str) -> bool:
    """True when the clips set *slot*'s opacity and blend now."""
    if session.solo_slot is not None or session.audition is not None:
        return False
    if is_preset_curation_mode(session.settings.editor_mode):
        return False
    return session.layers[slot].enabled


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
    lane = playing_lane(session, slot)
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


def timeline_blend_at(session: TuningSession, slot: str, t_sec: float) -> str | None:
    """The clip blend mode *slot* holds at *t_sec*; None keeps the layer's own."""
    return lane_blend_at(playing_lane(session, slot), t_sec)


def apply_layer_visibility(
    session: TuningSession,
    layers_by_slot: dict[str, StemLayer],
    t_sec: float,
) -> None:
    sections_on = render_sections_active(session)
    for slot, layer in layers_by_slot.items():
        compositing = sections_on and not session.layer_in_split(slot)
        if timeline_drives_level(session, slot):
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


def _empty_layer_row_text(session: TuningSession, slot: str) -> str:
    """What a layer's row with no clips says on the strip."""
    layer = session.layers[slot]
    if layer.follow_stem:
        stem = stem_phrase(layer.stem)
        if layer.stem in session.silent_stems:
            return f"The {stem} has no sound in this song"
        return f"No clips. The {stem} is too quiet for the stem settings on the Timeline page"
    if session.timeline.locked or layer.locked:
        return "No clips"
    return "No clips. Double-click to add one, or arm the row and record with R"


def _empty_row_texts(
    session: TuningSession,
    rows: dict[str, RowLane],
    text_rows: Sequence[TextRow],
    duration_sec: float,
) -> dict[str, str]:
    """What each row with no clips says, but for one a take is recording over."""
    texts = {
        slot: _empty_layer_row_text(session, slot)
        for slot, row in rows.items()
        if not session.timeline.in_take(slot)
        and not lane_clips(row.lane, duration_sec=duration_sec)
    }
    texts.update(
        (
            row.key,
            "No clips"
            if session.timeline.locked or row_locked(session, row.key)
            else "No clips. Double-click to add one",
        )
        for row in text_rows
        if not row.clips
    )
    return texts


def _split_rows(session: TuningSession) -> tuple[int, int] | None:
    group = session.split_group
    keys = strip_row_keys(session)
    if not group or group[0] not in keys or is_preset_curation_mode(
        session.settings.editor_mode
    ):
        return None
    return keys.index(group[0]), keys.index(group[-1])


def build_timeline_view_state(
    session: TuningSession,
    position_sec: float,
    duration_sec: float,
    *,
    focus_cursor: FocusCursor | None = None,
    strip_focused: bool = False,
    browse_slot: str | None = None,
    moving_row: str | None = None,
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
    # Lights the row numbers, which are buttons during a take.
    showing_slots = frozenset(
        slot
        for slot in slots
        if tl.recording and layer_enabled_in_mix(session, slot, position_sec)
    )
    rows = row_lanes(session)
    derived_slots = frozenset(slot for slot in slots if rows[slot].derived)
    cut_fades = {slot: clip_fade_groups(session, slot) for slot in slots}
    view_start_sec, view_end_sec = tl.strip_view.window(duration_sec)
    layers = layer_rows(session)
    shown = text_row_keys(session)
    text_rows = tuple(
        TextRow(
            key,
            text_layer_detail(text_layer),
            text_layer.enabled,
            text_layer.clips,
        )
        for text_layer in session.text.text_layers
        if (key := text_layer_key(text_layer.id)) in shown
    )
    return TimelineViewState(
        row_keys=strip_row_keys(session),
        text_rows=text_rows,
        line_row=strip_line_row(session),
        post_fx_on=session.post_fx.any_on,
        lanes={slot: copy_lane(rows[slot].lane) for slot in slots},
        derived_slots=derived_slots,
        empty_rows=_empty_row_texts(session, rows, text_rows, duration_sec),
        locked_rows=frozenset(layer.key for layer in layers if layer.locked),
        dimmed_slots=_strip_dimmed_slots(session),
        hidden_rows=frozenset(hidden_by_split(session, position_sec)),
        split_rows=_split_rows(session),
        position_sec=position_sec,
        duration_sec=duration_sec,
        focus_row=focus_row,
        enabled_slots=frozenset(
            layer.key
            for layer in layers
            if layer.type == "visualizer" and layer.enabled
        ),
        showing_slots=showing_slots,
        solo_slot=session.solo_slot,
        layer_names={
            slot: visualizer_name(session.layers[slot].name, session.layers[slot].stem)
            for slot in session.layer_z_order
        },
        armed_slots=set(tl.armed_slots),
        recording=tl.recording,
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
        presets={slot: row_presets(session, slot) for slot in slots},
        submenu_focused=submenu_focused,
        browse_slot=browse_slot,
        moving_row=moving_row,
        arm_flash_start_ms=dict(tl.arm_flash_start_ms),
        show_bar_grid=tl.show_bar_grid,
        snap_on=snap_active(tl, has_grid=bool(beat_times)),
        show_preset_names=tl.show_preset_names,
        glide=clip_glide_seconds(session),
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
        clip_selection=tl.clip_selection,
        selected_clip_flash_start_ms=tl.selected_clip_flash_start_ms,
        hover_clip=tl.strip_hover_clip,
        hover_song_marker_index=tl.strip_hover_marker,
        view_start_sec=view_start_sec,
        view_end_sec=view_end_sec,
    )
