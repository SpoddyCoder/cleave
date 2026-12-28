"""Timeline strip live layer, patched over the cached static panel each frame.

Song markers, the transport buttons, the playhead, per-row flashes (arm, the
recording eye, the selected clip). Each draw returns the rects it touched so
the next frame can restore them from ``StaticLayers`` and the upload can send
only what changed.
"""

from __future__ import annotations

import pygame

from cleave.viz.button_paint import (
    ButtonLook,
    ButtonState,
    ButtonTone,
    button_look,
    button_text_role,
    colour_look,
    gloss_strength,
)
from cleave.viz.material_icons import (
    GRID_GLYPH,
    PAUSE_GLYPH,
    PLAY_GLYPH,
    RECORD_GLYPH,
    material_font,
)
from cleave.viz.row_present_renderers import (
    render_header_toggle,
    render_visibility_icon,
)
from cleave.viz.theme import palette, timeline_ui_metrics
from cleave.viz.timeline_panel_cache import TimelinePanelCache
from cleave.viz.timeline_strip_flash import (
    arm_button_lit,
    arm_flash_active,
    playhead_color,
    playhead_flash_bright,
    rec_flash_visible,
    selected_clip_flash_active,
    selected_clip_flash_bright,
    selected_clip_flash_color,
)
from cleave.viz.timeline_strip_layout import (
    StripLayout,
    clip_bar_span,
    time_in_view,
    time_to_x,
)
from cleave.viz.timeline_strip_state import (
    TimelineViewState,
    clips_for_key,
    view_window,
)
from cleave.viz.timeline_strip_static import StaticLayers
from cleave.viz.ui_tint import blit_button

Rect = tuple[int, int, int, int]

ARMED_BG_ALPHA: int = 220
SELECTED_CLIP_FLASH_OUTLINE_WIDTH: int = 3
# Thick width of a selected song marker while its flash is active.
SELECTED_CLIP_FLASH_TICK_WIDTH: int = 7
# Song markers span the ruler and every row. The selected one flashes like a
# selected cue (SELECTED_CLIP_FLASH_TICK_WIDTH), then settles at its own width.
SONG_MARKER_WIDTH: int = 3
SONG_MARKER_SELECTED_WIDTH: int = 5


def transport_live_signature(state: TimelineViewState, ticks_ms: int) -> tuple:
    return (
        state.paused,
        state.locked,
        state.timeline_on,
        state.hover_button,
        bool(state.armed_slots),
        state.snap_on,
        rec_flash_visible(ticks_ms) if state.recording else None,
    )


def timeline_live_signature(
    state: TimelineViewState,
    *,
    playhead_px: int | None,
    bar_left: int,
    bar_width: int,
    row_count: int,
    row_h: int,
    flash_sig: tuple = (),
    ticks_ms: int | None = None,
) -> tuple:
    if ticks_ms is None:
        ticks_ms = pygame.time.get_ticks()
    rec_flash = rec_flash_visible(ticks_ms) if state.recording else None
    return (
        playhead_px,
        bar_left,
        bar_width,
        row_count,
        row_h,
        rec_flash,
        playhead_flash_bright(ticks_ms),
        flash_sig,
        transport_live_signature(state, ticks_ms),
    )



def patch_live_overlay(
    upload: pygame.Surface,
    static: StaticLayers,
    state: TimelineViewState,
    layout: StripLayout,
    cache: TimelinePanelCache,
    *,
    playhead_px: int | None,
    incremental: bool,
) -> list[Rect]:
    """Draw the live layer over the static layers on *upload*.

    With *incremental*, the upload still holds last frame's live layer, and
    the rects recorded in *cache* are restored first. Records this frame's
    rects in *cache* and returns the flash rects drawn.
    """
    y_offset = static.panel_y_offset

    if incremental:
        # Put back what the last live pass drew before drawing again: the
        # button text edges do not survive being drawn twice.
        for rect in (
            cache.last_playhead_rect,
            cache.last_transport_rect,
            *cache.last_flash_rects,
        ):
            if rect is not None:
                static.restore(upload, rect)

    # Markers after the playhead restore (which repaints that column from
    # the static panel) and before the playhead, which stays on top.
    marker_flash_rect = _draw_song_markers(upload, state, layout, y_offset=y_offset)

    # Corner buttons before the playhead, so a red record fill that ends
    # at the ruler never covers the playhead at the song start.
    cache.last_transport_rect = _draw_transport_buttons(upload, state, layout)
    cache.last_playhead_rect = _draw_playhead(
        upload, layout, playhead_px, y_offset=y_offset
    )

    flash_dirty: list[Rect] = []
    if marker_flash_rect is not None:
        flash_dirty.append(marker_flash_rect)
    for row_index in live_flash_row_indices(state):
        if not layout.row_in_view(row_index):
            continue
        flash_dirty.extend(
            _draw_row_live_flash(upload, static, state, layout, row_index=row_index)
        )
    cache.last_flash_rects = tuple(flash_dirty)
    return flash_dirty


def _anchor_start(state: TimelineViewState, slot: str) -> float | None:
    """The anchor clip's start when it sits on *slot*; it pulses with the selection flash."""
    anchor = state.clip_selection.anchor
    return anchor[1] if anchor is not None and anchor[0] == slot else None


def live_flash_row_indices(state: TimelineViewState) -> tuple[int, ...]:
    """Rows whose header or selected clip draws in the live layer this frame."""
    indices: list[int] = []
    cue_flash = selected_clip_flash_active(state.selected_clip_flash_start_ms)
    for row_index, slot in enumerate(state.row_keys):
        armed = slot in state.armed_slots
        if arm_flash_active(state.arm_flash_start_ms, slot):
            indices.append(row_index)
        elif state.recording and armed:
            indices.append(row_index)
        elif armed and not state.recording:
            indices.append(row_index)
        elif cue_flash and _anchor_start(state, slot) is not None:
            indices.append(row_index)
    return tuple(indices)


def _monitor_eye_override(state: TimelineViewState, slot: str) -> bool:
    """The row eye draws yellow: an override, or an armed row's REC blink."""
    armed = slot in state.armed_slots
    return (slot in state.override_slots and not (state.recording and armed)) or (
        state.recording and armed and rec_flash_visible()
    )


def live_flash_signature(state: TimelineViewState) -> tuple:
    """What the per-row flashes and the selected song marker look like now."""
    parts: list[tuple] = []
    cue_flash_bright = (
        selected_clip_flash_bright(state.selected_clip_flash_start_ms)
        if selected_clip_flash_active(state.selected_clip_flash_start_ms)
        else None
    )
    keys = state.row_keys
    for row_index in live_flash_row_indices(state):
        slot = keys[row_index]
        parts.append(
            (
                slot,
                arm_button_lit(
                    armed=slot in state.armed_slots,
                    recording=state.recording,
                    flash_starts=state.arm_flash_start_ms,
                    slot=slot,
                ),
                _monitor_eye_override(state, slot),
                (
                    _anchor_start(state, slot)
                    if cue_flash_bright is not None
                    else None
                ),
                (
                    cue_flash_bright
                    if _anchor_start(state, slot) is not None
                    else None
                ),
            )
        )
    if (
        state.selected_song_marker_index is not None
        and selected_clip_flash_active(state.song_marker_flash_start_ms)
    ):
        parts.append(
            (
                "song_marker",
                state.selected_song_marker_index,
                selected_clip_flash_bright(state.song_marker_flash_start_ms),
            )
        )
    return tuple(parts)


def _blit_transport_button(
    surface: pygame.Surface, rect: Rect, look: ButtonLook, state: ButtonState
) -> None:
    """A corner button's frame, glossy like the shell transport's."""
    blit_button(surface, rect, look, gloss=gloss_strength(state))


def _draw_transport_buttons(
    surface: pygame.Surface,
    state: TimelineViewState,
    layout: StripLayout,
) -> Rect:
    """Play/pause, record, and grid buttons in the corner (upload coordinates)."""
    play_rect, record_rect, grid_rect = layout.transport_rects()
    # Lit in the primary blue while playing, like the transport's play button.
    play_tone = ButtonTone.PLAIN if state.paused else ButtonTone.PRIMARY
    play_state = ButtonState.HOVER if state.hover_button == "play" else ButtonState.REST
    play_color = button_text_role(play_tone, play_state) or palette().value
    _blit_transport_button(surface, play_rect, button_look(play_tone, play_state), play_state)

    # Recording wins over hover, so a click on record flashes at once.
    record_state = (
        ButtonState.HOVER
        if state.hover_button == "record" and not state.recording
        else ButtonState.REST
    )
    record_blocked = state.locked or not state.timeline_on
    record_tone = (
        ButtonTone.OFF if record_blocked and not state.recording else ButtonTone.PLAIN
    )
    record_look = button_look(record_tone, record_state)
    if state.recording:
        # Flash: a red button with an on_lit_icon glyph, then a red glyph on a
        # plain one.
        if rec_flash_visible():
            record_look = colour_look(palette().rec_bg, record_state)
            record_color = palette().on_lit_icon
        else:
            record_color = palette().rec_bg
    elif record_state is ButtonState.HOVER:
        record_color = palette().on_hover
    elif record_blocked:
        record_color = palette().off_control_muted
    elif state.armed_slots:
        record_color = palette().armed_bg
    else:
        record_color = palette().value
    _blit_transport_button(surface, record_rect, record_look, record_state)

    # Lit while anything snaps. Whether the grid shows is plain to see.
    grid_tone = ButtonTone.PRIMARY if state.snap_on else ButtonTone.PLAIN
    grid_state = ButtonState.HOVER if state.hover_button == "grid" else ButtonState.REST
    grid_color = button_text_role(grid_tone, grid_state) or palette().value
    _blit_transport_button(surface, grid_rect, button_look(grid_tone, grid_state), grid_state)

    icon_font = material_font(layout.transport_icon_size())
    # Same state convention as the shell readout: the glyph shows the mode.
    play_glyph = PAUSE_GLYPH if state.paused else PLAY_GLYPH
    for (x, y, w, h), glyph, color in (
        (play_rect, play_glyph, play_color),
        (record_rect, RECORD_GLYPH, record_color),
        (grid_rect, GRID_GLYPH, grid_color),
    ):
        icon = icon_font.render(glyph, True, color)
        surface.blit(
            icon, (x + (w - icon.get_width()) // 2, y + (h - icon.get_height()) // 2)
        )
    left = play_rect[0]
    return (left, 0, grid_rect[0] + grid_rect[2] - left, grid_rect[1] + grid_rect[3])


def _draw_row_live_flash(
    upload: pygame.Surface,
    static: StaticLayers,
    state: TimelineViewState,
    layout: StripLayout,
    *,
    row_index: int,
) -> list[Rect]:
    slot = state.row_keys[row_index]
    row_h = layout.row_h
    upload_y = static.panel_y_offset + layout.row_y(row_index)
    arm_x = layout.header_button_x("arm")
    monitor_eye_x = layout.header_button_x("eye")
    slot_w = layout.slot_w
    icon_y = layout.icon_y(upload_y)
    # Everything here stays inside the rows area, so a row partly scrolled out
    # of view never draws over the ruler or the scrollbar.
    rows_rect = layout.rows_rect().move(0, static.panel_y_offset)

    def in_rows(x: int, w: int) -> Rect:
        return tuple(pygame.Rect(x, upload_y, w, row_h).clip(rows_rect))

    # A text row has no arm button, and its eye never flashes.
    text = row_index < layout.text_rows
    dirty = [] if text else [in_rows(arm_x, slot_w), in_rows(monitor_eye_x, slot_w)]
    for rect in dirty:
        static.restore(upload, rect)

    upload.set_clip(rows_rect)
    if arm_button_lit(
        armed=slot in state.armed_slots,
        recording=state.recording,
        flash_starts=state.arm_flash_start_ms,
        slot=slot,
    ):
        # The same square box as every header button's fill and hover.
        armed_surf = pygame.Surface((slot_w, slot_w), pygame.SRCALPHA)
        armed_surf.fill((*palette().armed_bg, ARMED_BG_ALPHA))
        upload.blit(armed_surf, (arm_x, icon_y))
        upload.blit(
            render_header_toggle(
                RECORD_GLYPH, color=palette().on_lit_icon, line_height=layout.icon_h
            ),
            (arm_x, icon_y),
        )
    if not text:
        monitor_icon = render_visibility_icon(
            enabled=state.monitor_visible.get(slot, True),
            override=_monitor_eye_override(state, slot),
            line_height=layout.icon_h,
        )
        upload.blit(monitor_icon, (monitor_eye_x, icon_y))

    span = _flashing_clip_span(state, layout, slot)
    if span is not None:
        left, right = span
        pygame.draw.rect(
            upload,
            selected_clip_flash_color(state.selected_clip_flash_start_ms),
            pygame.Rect(left, upload_y, right - left, row_h),
            SELECTED_CLIP_FLASH_OUTLINE_WIDTH,
        )
        dirty.append(in_rows(left, right - left))
    upload.set_clip(None)
    return dirty


def _flashing_clip_span(
    state: TimelineViewState, layout: StripLayout, slot: str
) -> tuple[int, int] | None:
    """Pixel ``(left, right)`` of *slot*'s clip while its selection flash runs."""
    selected_t = None if state.recording else _anchor_start(state, slot)
    if selected_t is None or not selected_clip_flash_active(
        state.selected_clip_flash_start_ms
    ):
        return None
    clip = next(
        (clip for clip in clips_for_key(state, slot) if clip.start == selected_t),
        None,
    )
    if clip is None:
        return None
    view_start, view_end = view_window(state)
    return clip_bar_span(
        clip,
        bar_left=layout.bar_left,
        bar_width=layout.bar_width,
        view_start_sec=view_start,
        view_end_sec=view_end,
    )


def _draw_song_markers(
    upload: pygame.Surface,
    state: TimelineViewState,
    layout: StripLayout,
    *,
    y_offset: int,
) -> Rect | None:
    """Draw song markers through the ruler and rows.

    Returns the selected marker's column while it flashes, so the upload
    repaints it each blink and once more when it settles; else None.
    """
    view_start, view_end = view_window(state)
    y0 = layout.playhead_top_y(y_offset=y_offset)
    y1 = y_offset + layout.bar_bottom - 1
    bar_right = layout.bar_left + layout.bar_width - 1
    flash_rect: Rect | None = None
    selected_index = state.selected_song_marker_index
    selected_x: int | None = None
    for marker_i, marker_t in enumerate(state.song_marker_times):
        if not time_in_view(marker_t, view_start, view_end):
            continue
        marker_x = min(
            bar_right,
            time_to_x(marker_t, layout.bar_left, layout.bar_width, view_start, view_end),
        )
        if marker_i == selected_index:
            selected_x = marker_x
            continue
        # The one under the pointer thickens, to show a press or drag takes it.
        hovered = marker_i == state.hover_song_marker_index
        pygame.draw.line(
            upload,
            palette().song_marker,
            (marker_x, y0),
            (marker_x, y1),
            SONG_MARKER_SELECTED_WIDTH if hovered else SONG_MARKER_WIDTH,
        )
    # The selected marker draws last so a neighbour never covers it.
    if selected_x is not None:
        flash_start = state.song_marker_flash_start_ms
        if selected_clip_flash_active(flash_start):
            color = selected_clip_flash_color(flash_start)
            width = SELECTED_CLIP_FLASH_TICK_WIDTH
            half_w = width // 2 + 1
            left = max(layout.bar_left, selected_x - half_w)
            right = min(bar_right + 1, selected_x + half_w + 1)
            if right > left:
                flash_rect = (left, y0, right - left, y1 - y0 + 1)
        else:
            color = palette().song_marker_selected
            width = SONG_MARKER_SELECTED_WIDTH
        pygame.draw.line(upload, color, (selected_x, y0), (selected_x, y1), width)
    return flash_rect


def _draw_playhead(
    surface: pygame.Surface,
    layout: StripLayout,
    playhead_px: int | None,
    *,
    y_offset: int,
) -> Rect | None:
    """Draw the playhead. None when it is outside the visible window."""
    if playhead_px is None:
        return None
    playhead_left = max(
        layout.bar_left,
        min(layout.bar_left + layout.bar_width - 1, playhead_px),
    )
    y0 = layout.playhead_top_y(y_offset=y_offset)
    y1 = y_offset + layout.bar_bottom - 1
    pygame.draw.line(
        surface,
        playhead_color(),
        (playhead_left, y0),
        (playhead_left, y1),
        timeline_ui_metrics().playhead_width,
    )
    return layout.playhead_strip_rect(playhead_px, y_offset=y_offset)
