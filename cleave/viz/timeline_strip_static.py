"""Timeline strip static panel: rows, level bars, cue ticks, clip outlines, scrollbars.

Text rows come first, with their words on their clips, then a rule, then the
layers. A layer row names on its clips the presets it plays; rows on a timer also
mark where their presets change.

Drawn once per change of the static signature and cached; the live layer
(playhead, flashes, transport) is patched over it each frame.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass

import pygame

from cleave.song_markers import (
    DEFAULT_SONG_MARKER_TYPE,
    SONG_MARKER_TYPES,
    SongIntensity,
    SongSection,
)
from cleave.viz.preset_schedule import RowPresets, row_labels
from cleave.viz.material_icons import (
    FOLLOW_STEM_GLYPH,
    RECORD_GLYPH,
    SOLO_GLYPH,
)
from cleave.viz.overlay_primitives import overlay_font, overlay_panel_surface
from cleave.viz.row_present_renderers import (
    render_drag_handle,
    render_header_toggle,
    render_power_icon,
)
from cleave.viz.text_items import clip_words
from cleave.viz.theme import palette, timeline_ui_metrics
from cleave.viz.text_fit import fit_text_to_width
from cleave.timeline import LEVEL_EPS
from cleave.viz.timeline_ruler import (
    bar_label_spacing_px,
    draw_bar_lane,
    render_time_ruler,
    ruler_font,
    ruler_label_y,
    song_bound_xs,
)
from cleave.viz.timeline_strip_grid import GridLines, grid_lines
from cleave.viz.timeline_strip_layout import (
    ROW_HEADER_BUTTONS,
    StripLayout,
    TimeSpan,
    clip_bar_span,
    drag_dots_left,
    layer_name_label,
    layer_num_label,
    scrollbar_thumb_span,
    text_num_label,
    time_in_view,
    time_to_x,
)
from cleave.viz.timeline_strip_state import (
    TextRow,
    TimelineViewState,
    bar_cues_for_row,
    bar_level_breakpoints_for_row,
    row_clips_for_view,
    text_row_breakpoints,
    view_window,
)
from cleave.viz.row_paint import RowState, row_bar_px, row_look
from cleave.viz.ui_tint import blit_hover, blit_row_band, draw_row_edge

# Dim end of the level-bar colour ramp sits this far from off toward the
# track colour (quarter beds stay readable).
_BAR_LEVEL_DIM_MIX: float = 0.4
# A row that is off, or hidden by a solo, draws its clips this far from off
# toward the text colour: grey on a text row and a layer row alike.
_DIMMED_MIX: float = 0.35
# Clips Cleave placed fill this far from off toward the track colour, inside
# an outline of the track colour itself.
_DERIVED_FILL_MIX: float = 0.45
DERIVED_OUTLINE_WIDTH: int = 2
# Grid lines over the rows stay weaker than the ticks that mark cuts.
GRID_BAR_ALPHA: int = 80
GRID_BEAT_ALPHA: int = 35
CUE_TICK_ALPHA: int = 120
CUE_TICK_WIDTH: int = 2
# A join where the next clip continues the preset, and a timer row's preset
# changes, draw fainter and thinner than a clip boundary.
SOFT_TICK_ALPHA: int = 55
SOFT_TICK_WIDTH: int = 1
# Preset name on a clip: inset from the clip's start, past the
# trim handle, and from its end.
CLIP_LABEL_INSET: int = 5
# A clip narrower than this many pixels shows no name.
CLIP_LABEL_MIN_PX: int = 18
# The name's size against the strip font, at full and at its smallest.
CLIP_LABEL_FONT_RATIO: float = 0.825
CLIP_LABEL_MIN_FONT_RATIO: float = 0.675
# Below this opacity the name shrinks with the clip, down to its smallest.
CLIP_LABEL_SHRINK_LEVEL: float = 0.5
# Rows taller than nominal grow the name at this share of their own growth,
# up to this many times its size.
CLIP_LABEL_GROWTH_RATE: float = 0.25
CLIP_LABEL_MAX_GROWTH: float = 1.3
# How far a row's off colour goes towards its section's colour, by intensity.
SECTION_TINT_MIX: dict[SongIntensity, float] = {
    "very calm": 0.08,
    "calm": 0.14,
    "normal": 0.22,
    "intense": 0.32,
    "very intense": 0.42,
}
# Section name in the ruler, clear of the marker line it starts on.
SECTION_LABEL_INSET: int = 5
# Outline around the selected clip; thicker while the selection flash runs.
SELECTED_CLIP_OUTLINE_WIDTH: int = 2
# Trim handles at the edges of the hovered or selected clip.
CLIP_HANDLE_WIDTH: int = 3

# The focused strip row, as a focused navigator or inspector row.
_FOCUSED_LOOK = row_look(RowState.FOCUSED)

# One entry per row: (row_index, x, y, w, h, row key) in panel coordinates.
RowLayoutEntry = tuple[int, int, int, int, int, str]


def _lerp_rgb(
    a: tuple[int, int, int],
    b: tuple[int, int, int],
    t: float,
) -> tuple[int, int, int]:
    u = max(0.0, min(1.0, float(t)))
    return (
        int(round(a[0] + (b[0] - a[0]) * u)),
        int(round(a[1] + (b[1] - a[1]) * u)),
        int(round(a[2] + (b[2] - a[2]) * u)),
    )


def track_color(layer_index: int) -> tuple[int, int, int]:
    """On-section colour of the timeline track of layer *layer_index*."""
    return palette().timeline_track_colors[layer_index % len(palette().timeline_track_colors)]


def dimmed_clip_color() -> tuple[int, int, int]:
    """Clip fill of a row that is off, or hidden by another layer's solo."""
    return _lerp_rgb(
        palette().timeline_off_segment, palette().timeline_text_clip, _DIMMED_MIX
    )


def derived_clip_color(layer_index: int) -> tuple[int, int, int]:
    """Clip fill of a layer row whose clips Cleave placed."""
    return _lerp_rgb(
        palette().timeline_off_segment, track_color(layer_index), _DERIVED_FILL_MIX
    )


def section_color(section_type: str) -> tuple[int, int, int]:
    """Colour of a section type's name and row tint."""
    colors = palette().song_section_colors
    return colors[(SONG_MARKER_TYPES.index(section_type) - 1) % len(colors)]


def typed_sections(state: TimelineViewState) -> list[SongSection]:
    """Sections with a type: each runs from its marker to the next."""
    times = state.song_marker_times
    ends = (*times[1:], state.duration_sec)
    return [
        SongSection(start, end, section_type, intensity)
        for start, end, section_type, intensity in zip(
            times, ends, state.song_marker_types, state.song_marker_intensities
        )
        if section_type != DEFAULT_SONG_MARKER_TYPE and end > start
    ]


def _section_span(
    section: SongSection, state: TimelineViewState, layout: StripLayout
) -> tuple[int, int] | None:
    """Pixel ``(left, right)`` of the section's visible part, or None out of view."""
    view_start, view_end = view_window(state)
    if section.end <= view_start or section.start >= view_end:
        return None
    left, right = (
        time_to_x(t, layout.bar_left, layout.bar_width, view_start, view_end)
        for t in (section.start, section.end)
    )
    return (left, right) if right > left else None


def bar_level_y(bar_rect: pygame.Rect, level: float) -> int:
    """Y of the top of a bottom-filled level within ``bar_rect``."""
    filled = max(0.0, min(1.0, float(level))) * bar_rect.h
    return bar_rect.bottom - int(round(filled))


@dataclass(frozen=True)
class _LevelSegment:
    """One sloped part of a level bar in pixels, cut at the window's edges."""

    x0: int
    y0: int
    x1: int
    y1: int
    mean_level: float
    # The bar runs on past the window at this end.
    cut_start: bool
    cut_end: bool


def _level_segments(
    breakpoints: list[tuple[float, float]],
    *,
    bar_left: int,
    bar_width: int,
    view_start_sec: float,
    view_end_sec: float,
    bar_rect: pygame.Rect,
) -> list[_LevelSegment]:
    """The parts of a level bar in view where the level is above zero."""
    if view_end_sec <= view_start_sec:
        return []
    # Polygon fills include their vertices; Rect.bottom/right are exclusive.
    bottom = bar_rect.bottom - 1
    right = bar_rect.right - 1
    segments: list[_LevelSegment] = []
    for index in range(len(breakpoints) - 1):
        t0, level0 = breakpoints[index]
        t1, level1 = breakpoints[index + 1]
        if t1 <= t0 or t1 <= view_start_sec or t0 >= view_end_sec:
            continue
        # Cut a segment that crosses a window edge at that edge.
        cut_start, cut_end = t0 < view_start_sec, t1 > view_end_sec
        slope = (level1 - level0) / (t1 - t0)
        if cut_end:
            level1 = level0 + slope * (view_end_sec - t0)
            t1 = view_end_sec
        if cut_start:
            level0 = level0 + slope * (view_start_sec - t0)
            t0 = view_start_sec
        x0 = time_to_x(t0, bar_left, bar_width, view_start_sec, view_end_sec)
        x1 = min(
            time_to_x(t1, bar_left, bar_width, view_start_sec, view_end_sec), right
        )
        if x1 <= x0:
            continue
        if level0 <= LEVEL_EPS and level1 <= LEVEL_EPS:
            continue
        segments.append(
            _LevelSegment(
                x0,
                min(bar_level_y(bar_rect, level0), bottom),
                x1,
                min(bar_level_y(bar_rect, level1), bottom),
                0.5 * (level0 + level1),
                cut_start,
                cut_end,
            )
        )
    return segments


def _draw_level_outline(
    panel: pygame.Surface,
    segments: Sequence[_LevelSegment],
    *,
    bar_rect: pygame.Rect,
    color: tuple[int, int, int],
) -> None:
    """Outline each unbroken run of a level bar, open where the window cuts it."""
    bottom = bar_rect.bottom - 1
    runs: list[list[_LevelSegment]] = []
    for segment in segments:
        if runs and runs[-1][-1].x1 == segment.x0:
            runs[-1].append(segment)
        else:
            runs.append([segment])
    width = DERIVED_OUTLINE_WIDTH
    for run in runs:
        first, last = run[0], run[-1]
        for segment in run:
            for down in range(width):
                pygame.draw.line(
                    panel,
                    color,
                    (segment.x0, min(bottom, segment.y0 + down)),
                    (segment.x1, min(bottom, segment.y1 + down)),
                )
        sides = [(first.x0, bottom - width + 1, last.x1 - first.x0 + 1, width)]
        if not first.cut_start:
            sides.append((first.x0, first.y0, width, bottom - first.y0 + 1))
        if not last.cut_end:
            sides.append((last.x1 - width + 1, last.y1, width, bottom - last.y1 + 1))
        for side in sides:
            pygame.draw.rect(panel, color, side)


def _segment_polygon(
    segment: _LevelSegment, bar_rect: pygame.Rect
) -> list[tuple[int, int]]:
    """The corners of a segment's fill."""
    bottom = bar_rect.bottom - 1
    return [
        (segment.x0, segment.y0),
        (segment.x1, segment.y1),
        (segment.x1, bottom),
        (segment.x0, bottom),
    ]


def _draw_level_bar(
    panel: pygame.Surface,
    *,
    segments: Sequence[_LevelSegment],
    bar_rect: pygame.Rect,
    on_color: tuple[int, int, int],
    tints: list[tuple[int, int, tuple[int, int, int]]],
) -> None:
    pygame.draw.rect(panel, palette().timeline_off_segment, bar_rect)
    for left, right, color in tints:
        pygame.draw.rect(
            panel, color, pygame.Rect(left, bar_rect.y, right - left, bar_rect.h)
        )
    dim_color = _lerp_rgb(palette().timeline_off_segment, on_color, _BAR_LEVEL_DIM_MIX)
    for segment in segments:
        pygame.draw.polygon(
            panel,
            _lerp_rgb(dim_color, on_color, segment.mean_level),
            _segment_polygon(segment, bar_rect),
        )


def header_rest_color(hovered: bool, *, blocked: bool = False) -> tuple[int, int, int]:
    """An unlit header button: muted, nudge on hover, disabled when blocked."""
    if blocked:
        return palette().disabled
    return palette().icon_hover_fg if hovered else palette().muted


def _draw_tick(
    panel: pygame.Surface,
    x: int,
    bar_rect: pygame.Rect,
    *,
    alpha: int,
    width: int,
) -> None:
    pygame.draw.line(
        panel,
        (*palette().label, alpha),
        (x, bar_rect.y),
        (x, bar_rect.bottom - 1),
        width,
    )


def _level_at(breakpoints: list[tuple[float, float]], t: float) -> float:
    """Level at *t*; on a step, the level that starts there."""
    index = bisect_right(breakpoints, t, key=lambda point: point[0])
    if index == 0 or not breakpoints:
        return 0.0
    if index == len(breakpoints):
        return breakpoints[-1][1]
    t0, level0 = breakpoints[index - 1]
    t1, level1 = breakpoints[index]
    return level0 + (level1 - level0) * (t - t0) / (t1 - t0)


def _draw_row_grid(
    panel: pygame.Surface,
    lines: GridLines,
    *,
    breakpoints: list[tuple[float, float]],
    bar_rect: pygame.Rect,
    view_start_sec: float,
    view_end_sec: float,
) -> None:
    """Grid lines over a row's level bar: dark on the clips, light where it is off.

    Columns are blitted: drawing with an alpha colour would replace the panel's
    alpha instead of blending.
    """
    blits: list[tuple[pygame.Surface, tuple[int, int], tuple[int, int, int, int]]] = []
    for times, alpha in (
        (lines.beats, GRID_BEAT_ALPHA),
        (lines.bars, GRID_BAR_ALPHA),
    ):
        on = pygame.Surface((1, bar_rect.h), pygame.SRCALPHA)
        on.fill((*palette().timeline_clip_text, alpha))
        off = pygame.Surface((1, bar_rect.h), pygame.SRCALPHA)
        off.fill((*palette().label, alpha))
        for t in times:
            x = min(
                time_to_x(t, bar_rect.x, bar_rect.w, view_start_sec, view_end_sec),
                bar_rect.right - 1,
            )
            level = _level_at(breakpoints, t)
            off_h = bar_rect.h
            if level > LEVEL_EPS:
                off_h = max(0, min(bar_rect.h, bar_level_y(bar_rect, level) - bar_rect.y))
            if off_h:
                blits.append((off, (x, bar_rect.y), (0, 0, 1, off_h)))
            if off_h < bar_rect.h:
                blits.append(
                    (on, (x, bar_rect.y + off_h), (0, 0, 1, bar_rect.h - off_h))
                )
    panel.blits(blits, doreturn=False)


def _grid_lines(
    state: TimelineViewState, layout: StripLayout, font_size: int
) -> GridLines:
    if not state.show_bar_grid:
        return GridLines()
    view_start, view_end = view_window(state)
    return grid_lines(
        state.bar_grid_times,
        state.beat_grid_times,
        view_start_sec=view_start,
        view_end_sec=view_end,
        bar_width=layout.bar_width,
        min_label_px=bar_label_spacing_px(len(state.bar_grid_times), font_size),
    )


def clip_label_font_size(
    level: float, strip_font_size: int, *, row_growth: float = 1.0
) -> int:
    """The preset name's font size on a clip at *level*.

    *row_growth* is the row's height over the nominal row height.
    """
    growth = 1.0 + max(0.0, row_growth - 1.0) * CLIP_LABEL_GROWTH_RATE
    growth = min(CLIP_LABEL_MAX_GROWTH, growth)
    full = strip_font_size * CLIP_LABEL_FONT_RATIO * growth
    smallest = strip_font_size * CLIP_LABEL_MIN_FONT_RATIO * growth
    scaled = full * min(1.0, level / CLIP_LABEL_SHRINK_LEVEL)
    return max(1, int(round(max(smallest, scaled))))


def _draw_clip_label(
    panel: pygame.Surface,
    part: TimeSpan,
    *,
    text: str,
    level: float,
    color: tuple[int, int, int],
    font_size: int,
    row_growth: float,
    bar_rect: pygame.Rect,
    view_start_sec: float,
    view_end_sec: float,
    slopes: Sequence[_LevelSegment] = (),
) -> None:
    """Write *text* on *part* of a clip at *level*, cut to fit.

    With *slopes*, the row's level bar, what is off the fill is in the colour
    for an empty bar, so it reads over a clip's sloping ends.
    """
    level = max(0.0, min(1.0, float(level)))
    size = clip_label_font_size(level, font_size, row_growth=row_growth)
    span = clip_bar_span(
        part,
        bar_left=bar_rect.x,
        bar_width=bar_rect.w,
        view_start_sec=view_start_sec,
        view_end_sec=view_end_sec,
    )
    if span is None:
        return
    left, right = span
    room = right - left - 2 * CLIP_LABEL_INSET
    if not text or right - left < CLIP_LABEL_MIN_PX or room <= 0:
        return
    font = overlay_font(size)
    fitted = fit_text_to_width(font, text, room)
    if not fitted:
        return
    surf = font.render(fitted, True, color)
    # Centred on the clip's level bar; on a short bar the name rests on the
    # row's bottom edge and rises past the fill.
    filled_h = int(round(level * bar_rect.h))
    line_h = font.get_height()
    y = bar_rect.bottom - filled_h + (filled_h - line_h) // 2
    y = max(bar_rect.top, min(y, bar_rect.bottom - line_h))
    x = left + CLIP_LABEL_INSET
    if slopes:
        off_surf = font.render(fitted, True, palette().label)
        on_fill = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
        off_fill = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
        off_fill.fill((255, 255, 255, 255))
        for segment in slopes:
            points = [
                (px - x, py - y) for px, py in _segment_polygon(segment, bar_rect)
            ]
            pygame.draw.polygon(on_fill, (255, 255, 255, 255), points)
            pygame.draw.polygon(off_fill, (255, 255, 255, 0), points)
        surf.blit(on_fill, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        off_surf.blit(off_fill, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        panel.blit(off_surf, (x, y))
    panel.blit(surf, (x, y))


def _draw_empty_row_text(
    panel: pygame.Surface, text: str, *, bar_rect: pygame.Rect, font_size: int
) -> None:
    """Say why a row has no clips, at the left of its bar whatever is in view."""
    font = overlay_font(max(1, round(font_size * CLIP_LABEL_FONT_RATIO)))
    fitted = fit_text_to_width(font, text, bar_rect.w - 2 * CLIP_LABEL_INSET)
    if not fitted:
        return
    surf = font.render(fitted, True, palette().label)
    y = bar_rect.y + (bar_rect.h - surf.get_height()) // 2
    panel.blit(surf, (bar_rect.x + CLIP_LABEL_INSET, y))


def _draw_clip_outlines(
    panel: pygame.Surface,
    state: TimelineViewState,
    layout: StripLayout,
    clips: Sequence[TimeSpan],
    *,
    key: str,
    row_index: int,
    editable: bool,
) -> None:
    """Outline a row's selected clips, and draw the trim handles of the one
    hovered or selected alone."""
    view_start, view_end = view_window(state)
    row_y = layout.row_y(row_index)
    row_h = layout.row_h
    # Every selected clip is outlined, on every row; edge handles show
    # on a selected clip only when it is the only one.
    selected_starts = (
        frozenset(state.clip_selection.on_slot(key))
        if not state.recording
        else frozenset()
    )
    single_selection = state.clip_selection.count == 1
    hover_t = (
        state.hover_clip[1]
        if state.hover_clip is not None and state.hover_clip[0] == row_index
        else None
    )
    for clip in clips:
        selected = clip.start in selected_starts
        hovered = hover_t is not None and clip.start == hover_t
        if not selected and not (hovered and editable):
            continue
        span = clip_bar_span(
            clip,
            bar_left=layout.bar_left,
            bar_width=layout.bar_width,
            view_start_sec=view_start,
            view_end_sec=view_end,
        )
        if span is None:
            continue
        left, right = span
        if editable and (hovered or single_selection):
            for edge_t, handle_x in (
                (clip.start, left),
                (clip.end, right - CLIP_HANDLE_WIDTH),
            ):
                if time_in_view(edge_t, view_start, view_end):
                    pygame.draw.rect(
                        panel,
                        palette().highlight if selected else palette().label,
                        pygame.Rect(
                            max(left, handle_x),
                            row_y,
                            min(CLIP_HANDLE_WIDTH, right - left),
                            row_h,
                        ),
                    )
        if selected:
            pygame.draw.rect(
                panel,
                palette().highlight,
                pygame.Rect(left, row_y, right - left, row_h),
                SELECTED_CLIP_OUTLINE_WIDTH,
            )


def _row_label_color(
    *,
    lit: bool,
    armed: bool = False,
    off: bool = False,
    moving: bool = False,
    hovered: bool = False,
) -> tuple[int, int, int]:
    """``hovered`` is on the hover wash, as a label that can be dragged is."""
    if hovered:
        return palette().icon_hover_fg
    if moving:
        return palette().move_mode
    if lit:
        return palette().value
    if armed:
        return palette().highlight
    return palette().muted if off else palette().label


def _draw_drag_handle(
    panel: pygame.Surface,
    state: TimelineViewState,
    layout: StripLayout,
    key: str,
    *,
    row_y: int,
    hovered: bool,
) -> None:
    """The dots in front of a row's number, coloured as the navigator's."""
    if key in state.locked_rows:
        color = palette().locked
    else:
        color = header_rest_color(hovered, blocked=not state.label_drags(key))
    left = drag_dots_left()
    icon = render_drag_handle(
        color=color, width=layout.handle_width - left, line_height=layout.icon_h
    )
    panel.blit(icon, (layout.padding + left, layout.icon_y(row_y)))


def _draw_number_button(
    panel: pygame.Surface,
    rect: tuple[int, int, int, int],
    *,
    lit: bool,
    hovered: bool,
) -> tuple[int, int, int]:
    """A layer row's number as a take's show / hide button, *lit* while the
    layer shows. Returns the number's colour."""
    if lit:
        pygame.draw.rect(panel, palette().nav_on_bg, rect)
        return palette().on_lit_icon
    pygame.draw.rect(panel, palette().nav_off_bg, rect)
    pygame.draw.rect(panel, palette().nav_off_edge, rect, 1)
    return palette().icon_hover_fg if hovered else palette().off_control_text


def _draw_text_row_header(
    panel: pygame.Surface,
    row: TextRow,
    layout: StripLayout,
    font: pygame.font.Font,
    *,
    number: int,
    row_y: int,
    lit: bool,
    moving: bool,
    hidden: bool,
    label_hovered: bool,
    hovered: bool,
) -> None:
    """The layer's number and name, and its power button."""
    color = _row_label_color(
        lit=lit,
        off=hidden or not row.enabled,
        moving=moving,
        hovered=label_hovered,
    )
    # In the same columns as a visualizer's.
    name_w = layout.padding + layout.text_label_width - layout.name_x
    name = fit_text_to_width(font, layer_name_label(row.name), name_w)
    for text, x in (
        (text_num_label(number), layout.number_x),
        (name, layout.name_x),
    ):
        surf = font.render(text, True, color)
        panel.blit(surf, (x, row_y + max(0, (layout.row_h - surf.get_height()) // 2)))
    panel.blit(
        render_power_icon(
            on=row.enabled, hovered=hovered, line_height=layout.icon_h
        ),
        (layout.header_button_x("power"), layout.icon_y(row_y)),
    )


def _draw_text_row_clips(
    panel: pygame.Surface,
    state: TimelineViewState,
    row: TextRow,
    layout: StripLayout,
    lines: GridLines,
    *,
    font_size: int,
    row_index: int,
    tints: list[tuple[int, int, tuple[int, int, int]]],
) -> None:
    """A text row's bar: its clips in the text colour, with their words on them
    and a slope at each end as long as the animation."""
    view_start, view_end = view_window(state)
    bar_rect = layout.bar_rect(layout.row_y(row_index))
    color = palette().timeline_text_clip
    if not row.enabled or row.key in state.hidden_rows:
        color = dimmed_clip_color()
    breakpoints = text_row_breakpoints(row, state.duration_sec)
    segments = _level_segments(
        breakpoints,
        bar_left=layout.bar_left,
        bar_width=layout.bar_width,
        view_start_sec=view_start,
        view_end_sec=view_end,
        bar_rect=bar_rect,
    )
    _draw_level_bar(
        panel,
        segments=segments,
        bar_rect=bar_rect,
        on_color=color,
        tints=tints,
    )
    _draw_row_grid(
        panel,
        lines,
        breakpoints=breakpoints,
        bar_rect=bar_rect,
        view_start_sec=view_start,
        view_end_sec=view_end,
    )
    if row.key in state.empty_rows:
        _draw_empty_row_text(
            panel, state.empty_rows[row.key], bar_rect=bar_rect, font_size=font_size
        )
    for clip in row.clips:
        for edge in (clip.start, clip.end):
            if time_in_view(edge, view_start, view_end):
                _draw_tick(
                    panel,
                    time_to_x(
                        edge, layout.bar_left, layout.bar_width, view_start, view_end
                    ),
                    bar_rect,
                    alpha=CUE_TICK_ALPHA,
                    width=CUE_TICK_WIDTH,
                )
        _draw_clip_label(
            panel,
            clip,
            text=clip_words(clip),
            level=1.0,
            color=palette().timeline_clip_text if row.enabled else palette().label,
            font_size=font_size,
            row_growth=layout.row_h / max(1, layout.icon_h),
            bar_rect=bar_rect,
            view_start_sec=view_start,
            view_end_sec=view_end,
            slopes=segments,
        )
    _draw_clip_outlines(
        panel,
        state,
        layout,
        row.clips,
        key=row.key,
        row_index=row_index,
        editable=_row_editable(state, row.key),
    )


def _row_editable(state: TimelineViewState, key: str) -> bool:
    """Whether the clips on the row *key* can be edited."""
    return not state.locked and not state.recording and key not in state.locked_rows


def build_static_panel(
    state: TimelineViewState,
    layout: StripLayout,
    font: pygame.font.Font,
    *,
    font_size: int,
) -> tuple[pygame.Surface, list[RowLayoutEntry]]:
    """The cached panel under the live layer, and where each row in view sits on it."""
    panel_w = layout.panel_w
    panel_h = layout.panel_h
    row_count = layout.row_count
    row_h = layout.row_h
    bar_left = layout.bar_left
    bar_width = layout.bar_width

    view_start, view_end = view_window(state)

    panel = overlay_panel_surface((panel_w, panel_h))
    row_layout: list[RowLayoutEntry] = []

    tints = [
        (
            *span,
            _lerp_rgb(
                palette().timeline_off_segment,
                section_color(section.section_type),
                SECTION_TINT_MIX[section.intensity],
            ),
        )
        for section in typed_sections(state)
        if (span := _section_span(section, state, layout)) is not None
    ]

    # In the gaps between rows; each row redraws the lines over its own bar.
    lines = _grid_lines(state, layout, font_size)
    for t in lines.bars:
        grid_x = min(
            time_to_x(t, bar_left, bar_width, view_start, view_end),
            bar_left + bar_width - 1,
        )
        pygame.draw.line(
            panel,
            palette().bar_grid,
            (grid_x, layout.bar_top),
            (grid_x, layout.bar_bottom - 1),
            1,
        )

    # A row partly scrolled out of view stops at the rows area.
    panel.set_clip(layout.rows_rect())
    if state.split_rows is not None:
        # Joins the visualizers in the split screen, in its icon's colour.
        pygame.draw.rect(
            panel, palette().nav_split_bg, layout.split_bar_rect(*state.split_rows)
        )
    line_y = layout.line_y()
    if line_y is not None:
        pygame.draw.line(
            panel,
            palette().subheading if state.post_fx_on else palette().muted,
            (layout.padding, line_y),
            (layout.rows_right - 1, line_y),
            1,
        )
    row_keys = state.row_keys
    text_rows = {
        row.key: (number, row) for number, row in enumerate(state.text_rows, start=1)
    }
    layer_indexes = {
        slot: index for index, slot in enumerate(state.layer_z_order)
    }
    for row_index in range(row_count):
        if not layout.row_in_view(row_index):
            continue
        slot = row_keys[row_index]
        row_y = layout.row_y(row_index)
        icon_y = layout.icon_y(row_y)
        row_rect = layout.row_rect(row_y)
        bar_rect = layout.bar_rect(row_y)
        armed = slot in state.armed_slots
        # An open preset browser has the keys, so its layer's row is the one lit.
        browsed = slot == state.browse_slot
        focused = (
            state.browse_slot is None
            and state.submenu_focused
            and row_index == state.focus_row
        )

        row_layout.append(
            (row_index, row_rect.x, row_rect.y, row_rect.w, row_rect.h, slot)
        )

        hover_target = (
            state.hover_row_target[0]
            if state.hover_row_target is not None
            and state.hover_row_target[1] == row_index
            else None
        )

        if focused:
            blit_row_band(panel, row_rect, _FOCUSED_LOOK, bar_px=int(row_bar_px()))
        elif browsed:
            blit_row_band(
                panel, row_rect, row_look(RowState.SELECTED), bar_px=int(row_bar_px())
            )
        # Shell hover washes a header button, and a label that can be dragged.
        if hover_target in ROW_HEADER_BUTTONS:
            blit_hover(panel, layout.header_button_rect(hover_target, row_y))
        label_hovered = hover_target == "label" and state.label_drags(slot)
        if label_hovered:
            blit_hover(panel, layout.label_hover_rect(row_index))
        _draw_drag_handle(
            panel, state, layout, slot, row_y=row_y, hovered=label_hovered
        )

        if slot in text_rows:
            text_number, text_row = text_rows[slot]
            _draw_text_row_header(
                panel,
                text_row,
                layout,
                font,
                number=text_number,
                row_y=row_y,
                lit=focused,
                moving=slot == state.moving_row,
                hidden=slot in state.hidden_rows,
                label_hovered=label_hovered,
                hovered=hover_target == "power",
            )
            _draw_text_row_clips(
                panel,
                state,
                text_row,
                layout,
                lines,
                font_size=font_size,
                row_index=row_index,
                tints=tints,
            )
            if focused:
                draw_row_edge(panel, row_rect, _FOCUSED_LOOK)
            continue

        layer_index = layer_indexes[slot]
        label_color = _row_label_color(
            lit=focused or browsed,
            armed=armed,
            off=slot in state.hidden_rows,
            moving=slot == state.moving_row,
            hovered=label_hovered,
        )
        num_color = label_color
        # In a take the number is the button that shows and hides the layer.
        in_take = state.recording and slot in state.record_baseline
        if in_take:
            showing = slot in state.showing_slots
            num_color = _draw_number_button(
                panel,
                layout.number_button_rect(row_y),
                lit=showing,
                hovered=hover_target == "number",
            )
        num_surf = font.render(
            layer_num_label(layer_index + 1, button=in_take), True, num_color
        )
        name_surf = font.render(
            fit_text_to_width(
                font,
                layer_name_label(state.layer_names.get(slot, slot)),
                layout.name_width,
            ),
            True,
            label_color,
        )
        num_y = row_y + max(0, (row_h - num_surf.get_height()) // 2)
        name_y = row_y + max(0, (row_h - name_surf.get_height()) // 2)
        panel.blit(num_surf, (layout.number_x, num_y))
        panel.blit(name_surf, (layout.name_x, name_y))

        # The lit arm button is live-patched.
        panel.blit(
            render_header_toggle(
                RECORD_GLYPH,
                color=header_rest_color(
                    hover_target == "arm",
                    blocked=state.locked or slot in state.locked_rows,
                ),
                line_height=layout.icon_h,
            ),
            (layout.header_button_x("arm"), icon_y),
        )
        follows = slot in state.derived_slots
        blocked = not _row_editable(state, slot)
        panel.blit(
            render_header_toggle(
                FOLLOW_STEM_GLYPH,
                color=palette().on_lit_icon if follows else header_rest_color(
                    hover_target == "follow", blocked=blocked
                ),
                bg=palette().follow_bg if follows else None,
                line_height=layout.icon_h,
            ),
            (layout.header_button_x("follow"), icon_y),
        )
        if follows and hover_target == "follow":
            # The lit square covers the wash drawn under the buttons.
            blit_hover(panel, layout.header_button_rect("follow", row_y))
        solo = state.solo_slot == slot
        panel.blit(
            render_header_toggle(
                SOLO_GLYPH,
                color=palette().on_lit_icon if solo else header_rest_color(
                    hover_target == "solo"
                ),
                bg=palette().solo_bg if solo else None,
                line_height=layout.icon_h,
            ),
            (layout.header_button_x("solo"), icon_y),
        )
        panel.blit(
            render_power_icon(
                on=slot in state.enabled_slots,
                hovered=hover_target == "power",
                line_height=layout.icon_h,
            ),
            (layout.header_button_x("power"), icon_y),
        )

        breakpoints = bar_level_breakpoints_for_row(state, slot)
        derived = slot in state.derived_slots
        # Grey wins: a row that does not show looks the same whoever placed
        # its clips.
        dimmed = slot in state.dimmed_slots or slot in state.hidden_rows
        clip_color = track_color(layer_index)
        clip_text_color = palette().timeline_clip_text
        if dimmed:
            clip_color = dimmed_clip_color()
            clip_text_color = palette().label
        elif derived:
            clip_color = derived_clip_color(layer_index)
            clip_text_color = palette().value
        segments = _level_segments(
            breakpoints,
            bar_left=bar_left,
            bar_width=bar_width,
            view_start_sec=view_start,
            view_end_sec=view_end,
            bar_rect=bar_rect,
        )
        _draw_level_bar(
            panel,
            segments=segments,
            bar_rect=bar_rect,
            on_color=clip_color,
            tints=tints,
        )
        _draw_row_grid(
            panel,
            lines,
            breakpoints=breakpoints,
            bar_rect=bar_rect,
            view_start_sec=view_start,
            view_end_sec=view_end,
        )

        if slot in state.empty_rows:
            _draw_empty_row_text(
                panel, state.empty_rows[slot], bar_rect=bar_rect, font_size=font_size
            )

        if derived and not dimmed:
            _draw_level_outline(
                panel, segments, bar_rect=bar_rect, color=track_color(layer_index)
            )

        row_clips = row_clips_for_view(state, slot)
        labels = row_labels(row_clips, state.presets.get(slot, RowPresets()))
        soft_starts = {label.start for label in labels if label.soft}
        cue_times = [cue.t for cue in bar_cues_for_row(state, slot)]
        # Cue ticks mark every clip boundary, so butted clips show a divider;
        # timer changes inside a clip are marked too.
        ticks = {t: t in soft_starts for t in cue_times}
        ticks.update(
            (label.start, True) for label in labels if label.start > label.clip.start
        )
        for t, soft in ticks.items():
            if not time_in_view(t, view_start, view_end):
                continue
            _draw_tick(
                panel,
                time_to_x(t, bar_left, bar_width, view_start, view_end),
                bar_rect,
                alpha=SOFT_TICK_ALPHA if soft else CUE_TICK_ALPHA,
                width=SOFT_TICK_WIDTH if soft else CUE_TICK_WIDTH,
            )
        for label in labels if state.show_preset_names else ():
            _draw_clip_label(
                panel,
                label,
                text=label.text,
                level=label.clip.level,
                color=(
                    palette().button_danger_bg
                    if label.empty
                    else clip_text_color
                ),
                font_size=font_size,
                row_growth=layout.row_h / max(1, layout.icon_h),
                bar_rect=bar_rect,
                view_start_sec=view_start,
                view_end_sec=view_end,
            )

        _draw_clip_outlines(
            panel,
            state,
            layout,
            row_clips,
            key=slot,
            row_index=row_index,
            editable=_row_editable(state, slot),
        )

        if focused:
            # The edge goes over the clips, as on inspector rows.
            draw_row_edge(panel, row_rect, _FOCUSED_LOOK)
    panel.set_clip(None)

    # Song start and end marks continue the ruler's down through every row.
    for bound_x in song_bound_xs(
        duration_sec=state.duration_sec,
        bar_left=bar_left,
        bar_width=bar_width,
        view_start_sec=view_start,
        view_end_sec=view_end,
    ):
        pygame.draw.line(
            panel,
            palette().song_bound,
            (bound_x, 0),
            (bound_x, layout.bar_bottom - 1),
            1,
        )

    _draw_scrollbar(panel, state, layout)
    _draw_rows_scrollbar(panel, layout)
    return panel, row_layout


def build_ruler(
    state: TimelineViewState,
    layout: StripLayout,
    *,
    font_size: int,
) -> pygame.Surface | None:
    """Time scale over the badge row and the strip's top padding, then the bar lane.

    Section names share the time scale's line and hide the times they cover.
    """
    view_start, view_end = view_window(state)
    names = _section_names(state, layout, font_size)
    ruler = render_time_ruler(
        width=layout.panel_w,
        height=layout.ruler_h,
        bar_left=layout.bar_left,
        bar_width=layout.bar_width,
        view_start_sec=view_start,
        view_end_sec=view_end,
        duration_sec=state.duration_sec,
        strip_font_size=font_size,
        reserved=[
            (x - SECTION_LABEL_INSET, x + name.get_width()) for x, name in names
        ],
    )
    if ruler is not None:
        for x, name in names:
            ruler.blit(name, (x, ruler_label_y(layout.ruler_h, name.get_height())))
    if ruler is None or not layout.bar_lane_h:
        return ruler
    band = pygame.Surface((layout.panel_w, layout.band_h), pygame.SRCALPHA)
    band.blit(ruler, (0, 0))
    draw_bar_lane(
        band,
        _grid_lines(state, layout, font_size),
        top=layout.ruler_h,
        height=layout.bar_lane_h,
        bar_left=layout.bar_left,
        bar_width=layout.bar_width,
        view_start_sec=view_start,
        view_end_sec=view_end,
        duration_sec=state.duration_sec,
        strip_font_size=font_size,
    )
    return band


def _section_names(
    state: TimelineViewState, layout: StripLayout, font_size: int
) -> list[tuple[int, pygame.Surface]]:
    """``(x, name)`` of each section in view whose whole name fits."""
    font = ruler_font(font_size)
    names: list[tuple[int, pygame.Surface]] = []
    for section in typed_sections(state):
        span = _section_span(section, state, layout)
        if span is None:
            continue
        x = span[0] + SECTION_LABEL_INSET
        name = font.render(
            section.section_type, True, section_color(section.section_type)
        )
        if x + name.get_width() <= span[1]:
            names.append((x, name))
    return names


def _draw_scrollbar(
    panel: pygame.Surface,
    state: TimelineViewState,
    layout: StripLayout,
) -> None:
    """Rail under the rows; the pill thumb is the visible share of the song.

    A thin rail and a rounded neutral thumb keep it from reading as a
    level bar. The whole song in view draws the rail alone.
    """
    track_x, track_y, track_w, track_h = layout.scrollbar_rect
    if track_w <= 0 or track_h <= 0:
        return
    view_start, view_end = view_window(state)
    rail_h = max(1, track_h // 3)
    pygame.draw.rect(
        panel,
        palette().timeline_scroll_rail,
        (track_x, track_y + (track_h - rail_h) // 2, track_w, rail_h),
    )
    if view_end - view_start >= state.duration_sec:
        return
    thumb_x, thumb_w = scrollbar_thumb_span(
        track_w,
        view_start,
        view_end,
        state.duration_sec,
        min_thumb=timeline_ui_metrics().scrollbar_min_thumb,
    )
    pygame.draw.rect(
        panel,
        palette().timeline_scroll_thumb,
        (track_x + thumb_x, track_y, thumb_w, track_h),
        border_radius=track_h // 2,
    )


def _draw_rows_scrollbar(panel: pygame.Surface, layout: StripLayout) -> None:
    """Rail and thumb beside the rows, only while there are rows out of view."""
    if layout.rows_scrollbar_rect is None:
        return
    track_x, track_y, track_w, track_h = layout.rows_scrollbar_rect
    rail_w = max(1, track_w // 3)
    pygame.draw.rect(
        panel,
        palette().timeline_scroll_rail,
        (track_x + (track_w - rail_w) // 2, track_y, rail_w, track_h),
    )
    thumb_y, thumb_h = layout.rows_thumb_span()
    pygame.draw.rect(
        panel,
        palette().timeline_scroll_thumb,
        (track_x, track_y + thumb_y, track_w, thumb_h),
        border_radius=track_w // 2,
    )


@dataclass(frozen=True)
class StaticLayers:
    """The cached panel and ruler as laid on the upload surface.

    The panel sits ``panel_y_offset`` below the upload's top, under the ruler.
    """

    panel: pygame.Surface
    ruler: pygame.Surface | None
    panel_y_offset: int

    def lay(self, upload: pygame.Surface) -> None:
        """Clear the upload surface and lay the panel and ruler on it."""
        upload.fill((0, 0, 0, 0))
        upload.blit(self.panel, (0, self.panel_y_offset))
        if self.ruler is not None:
            upload.blit(self.ruler, (0, 0))

    def restore(self, upload: pygame.Surface, rect: tuple[int, int, int, int]) -> None:
        """Repaint *rect* exactly as ``lay`` leaves it, before live drawing.

        Same steps as ``lay`` clipped to the rect, so a pixel restored here
        matches a full rebuild.
        """
        upload.set_clip(rect)
        upload.fill((0, 0, 0, 0), rect)
        upload.blit(self.panel, (0, self.panel_y_offset))
        if self.ruler is not None:
            upload.blit(self.ruler, (0, 0))
        upload.set_clip(None)
