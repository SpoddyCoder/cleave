"""The shell's inspector page: value rows and command buttons."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from imgui_bundle import imgui

from cleave.preset_library import BlacklistReason, marker_tooltip
from cleave.viz.button_paint import ButtonState, ButtonTone, button_text_role, paint_button
from cleave.viz.choice_widgets import ChoiceTone, TickButtonPart, draw_tick_button
from cleave.viz.config_pages import is_config_page
from cleave.viz.commands import command_by_id, command_context, CommandContext
from cleave.viz.drag_reorder import DRAG_LAYER_LIST, DRAG_MIXER, DRAG_PRESET
from cleave.viz.icon_button import (
    FRect,
    box_contains,
    glyph_x,
    icon_box,
    icon_gap,
)
from cleave.viz.imgui_icon_button import (
    box_button,
    framed_icon_button,
    glyph_drop,
    paint_box,
    paint_hover,
    text_top,
)
from cleave.viz.imgui_theme import (
    first_line_band,
    padded_row_spacing_y,
    padded_rows,
    rgba,
    row_band_side,
    second_line_drop,
    three_line_row_height,
    two_line_row_height,
)
from cleave.viz.inspector import build_inspector_rows, InspectorRow, page_section
from cleave.viz.row_sections import MIXER_SECTION, SONG_MARKERS_SECTION
from cleave.viz.row_specs.timeline import selected_clip_span
from cleave.viz.inspector_controls import (
    inspector_command_enabled,
    inspector_command_locked,
    inspector_command_says_why,
)
from cleave.viz.material_icons import (
    ARROW_BACK_GLYPH,
    ARROW_FORWARD_GLYPH,
    DRAG_INDICATOR_GLYPH,
    FILE_GLYPH,
    FOLDER_GLYPH,
    PLACEMENT_GRID_GLYPH,
    PROBLEM_GLYPH,
)
from cleave.viz.navigator import (
    is_text_clip_page,
    text_clip_page_title,
    TOGGLE_NOTICE,
    TOGGLE_WARN,
    layer_slot_of,
    page_tabs,
    page_nodes,
    page_status,
    page_toggles,
    PageStatus,
    PageToggle,
    post_fx_line_tooltip,
    timeline_row_slot_of,
    timeline_row_title,
)
from cleave.viz.panel_notification import AttentionClock
from cleave.viz.pointer_cursor import PointerShape, request_pointer
from cleave.viz.row_kinds import RowAffordance, RowDescriptor, RowKind
from cleave.viz.row_present_renderers import inspector_field_colors
from cleave.viz.row_spec import (
    apply_field_click,
    apply_field_double_click,
    format_row_markers,
    row_marker_blacklist,
    row_marker_tags,
    format_row_position,
    format_row_value,
    row_available,
    row_inert,
    row_is_two_line,
    row_label,
    row_spec,
    RowPresentStyle,
    section_lock_blocks_mutation,
)
from cleave.viz.row_specs.track import preset_row_problem
from cleave.viz.scroll_follow import ScrollFollow
from cleave.viz.session import TuningSession
from cleave.viz.shell_context import ShellContext, ShellFrame
from cleave.viz.shell_focus import ShellRegion
from cleave.viz.shell_inspector_values import (
    list_item_choice_columns,
    stepper_value_box,
    ValueControls,
)
from cleave.viz.mixer_context_menu import MixerColumn, mixer_heading_menu
from cleave.viz.shell_inspector_layers import LayerList
from cleave.viz.shell_inspector_mixer import MixerCards, mixer_card_three_line
from cleave.viz.shell_inspector_clips import TitleClipButtons
from cleave.viz.shell_inspector_title import (
    draw_inspector_title,
    has_icon_line,
    inspector_title,
    page_history_tooltip,
    page_title,
    page_toggle_buttons,
    TITLE_BACK,
    TITLE_FORWARD,
    title_crumb_targets,
    TitleButton,
)
from cleave.viz.row_paint import RowState, paint_look, row_band, row_look
from cleave.viz.row_hotkeys import activate_header_toggle, node_control_descriptor
from cleave.viz.shell_widgets import (
    button_width,
    cluster_widths,
    divider_height,
    divider_rule_y,
    PANEL_BORDER_PX,
    drag_handle_lead,
    draw_aligned_parts,
    draw_button,
    drawn_row_rect,
    ImguiTextSizer,
    InlineField,
    packed_color,
    row_text_y,
    RowDrag,
    selectable_label_origin,
    stroke_h_gradient_rule,
    stroke_h_rule,
)
from cleave.viz.text_fit import fit_path_or_name_to_width, fit_text_to_width
from cleave.viz.theme import palette, ui_chrome_px
from cleave.viz.timeline_strip_layout import grid_button_width
from cleave.viz.title_bar import title_bar_gap, title_block_growth, title_block_height
from cleave.viz.tooltips import show_tooltip
from cleave.viz.value_nudge import nudge_cluster_origin_x, value_parts

if TYPE_CHECKING:
    from cleave.viz.inline_edit import InlineTextView
    from cleave.viz.row_spec import RowSpec
    from cleave.viz.shell_focus import ShellFocusState
    from cleave.viz.tuning_view_state import TuningViewState

_INSPECTOR_ROWS = "##inspector-rows"
# Distance from one rule of a double divider to the next, in shell pixels at a
# factor of 1.0: close, so the pair reads as one mark.
_DOUBLE_RULE_STEP_PX = 6.0
# Opacity of a divider at its right end; it fades there from full at the left.
DIVIDER_FADE_ALPHA = 0.15
# Extra space between the rule under the page title and the first row, in
# shell pixels at a factor of 1.0.
_TITLE_RULE_GAP_PX = 4.0
# The space between a page's column headings and the rule above and below.
_HEADINGS_MARGIN_PX = 4.0
# Space between the audio switch's frame and the rules above and below it.
_AUDIO_BUTTON_INSET_PX = 2.0


def choice_tone(value_color: tuple[int, int, int]) -> ChoiceTone:
    """Choice control tone that matches a row drawn in *value_color*."""
    if value_color == palette().locked:
        return ChoiceTone.LOCKED
    if value_color == palette().disabled:
        return ChoiceTone.OFF
    return ChoiceTone.NORMAL


def inspector_selectable_id(desc: RowDescriptor) -> str:
    """ImGui id for an inspector row.

    Slot, card, effect, preset index, marker index, clip index, and tag stay in
    the id so repeated effect rows, preset-list items, song markers, text clips,
    and tags do not collide.
    """
    return (
        f"##row-{desc.kind.name}-{desc.slot}-{desc.text_layer}-"
        f"{desc.effect_id}-{desc.driver_slug}-{desc.preset_index}-"
        f"{desc.marker_index}-{desc.clip_index}-{desc.tag}"
    )


def _drag_lead() -> str:
    """Label prefix that reserves the leading drag-handle column."""
    count = drag_handle_lead(
        imgui.calc_text_size(DRAG_INDICATOR_GLYPH).x,
        imgui.calc_text_size(" ").x,
    )
    return " " * count


_INLINE_FIELD_WIDTH_FRACTION = 0.6


def path_row_icon(kind: RowKind) -> tuple[str, tuple[int, int, int]] | None:
    """Folder or file glyph, with its accent, in front of a path row's value."""
    spec = row_spec(kind)
    if spec.present_style is not RowPresentStyle.PATH_ICON:
        return None
    if spec.affordance is RowAffordance.PATH_DIR:
        return FOLDER_GLYPH, palette().preset_icon
    return FILE_GLYPH, palette().preset_file_icon


def path_icon_color(
    accent: tuple[int, int, int], value_color: tuple[int, int, int]
) -> tuple[int, int, int]:
    """Icon accent, or the value color when the row is dimmed or locked."""
    return value_color if value_color in (palette().disabled, palette().locked) else accent


def _draw_path_value(
    x: float,
    y: float,
    right_x: float,
    value: str,
    value_color: tuple[int, int, int],
    icon: tuple[str, tuple[int, int, int]] | None,
) -> None:
    """*value* fitted between *x* and *right_x*, after the row's path icon."""
    draw = imgui.get_window_draw_list()
    if icon is not None:
        glyph, accent = icon
        draw.add_text(
            imgui.ImVec2(x, y + glyph_drop(glyph)),
            imgui.get_color_u32(rgba(path_icon_color(accent, value_color))),
            glyph,
        )
        x += imgui.calc_text_size(f"{glyph} ").x
    draw.add_text(
        imgui.ImVec2(x, y),
        imgui.get_color_u32(rgba(value_color)),
        fit_path_or_name_to_width(ImguiTextSizer(), value, int(right_x - x)),
    )


def marker_token_spans(markers: str, fitted: str) -> list[tuple[int, int, str]]:
    """``(start, end, token)`` of each marker token visible in *fitted*.

    *fitted* is *markers* cut to width; a cut token keeps its full text so
    its tooltip still names it.
    """
    spans: list[tuple[int, int, str]] = []
    start = 0
    for token in markers.split(" "):
        if start >= len(fitted):
            break
        if token:
            spans.append((start, min(start + len(token), len(fitted)), token))
        start += len(token) + 1
    return spans


def _marker_tooltip_at(
    markers: str,
    fitted: str,
    x: float,
    y: float,
    tags: tuple[str, ...],
    blacklist: tuple[BlacklistReason, str] | None = None,
) -> bool:
    """Tooltip for the marker token under the mouse; True when one is under it."""
    height = imgui.get_text_line_height()
    for start, end, token in marker_token_spans(markers, fitted):
        token_x = x + imgui.calc_text_size(fitted[:start]).x
        token_end = x + imgui.calc_text_size(fitted[:end]).x
        if not imgui.is_mouse_hovering_rect(
            imgui.ImVec2(token_x, y), imgui.ImVec2(token_end, y + height)
        ):
            continue
        text = marker_tooltip(token, tags=tags, blacklist=blacklist)
        if text is not None:
            show_tooltip(text)
        return True
    return False


def _whole_rect(
    rect: tuple[float, float, float, float]
) -> tuple[int, int, int, int]:
    x, y, w, h = rect
    return int(x), int(y), int(round(w)), int(round(h))


def _title_issue_hit(
    toggles: Sequence[PageToggle],
    rects: dict[str, tuple[float, float, float, float]],
) -> tuple[tuple[int, int, int, int], str] | None:
    """The title line's layer warning or notice box and its layer, if shown."""
    for item in toggles:
        if item.toggle.id not in (TOGGLE_WARN, TOGGLE_NOTICE):
            continue
        slot = layer_slot_of(item.owner_id)
        rect = rects.get(item.toggle.id)
        if slot is not None and rect is not None:
            return _whole_rect(rect), slot
    return None


def _draw_two_line_row_text(
    label: str,
    markers: str,
    value: str,
    parts: list[tuple[str, imgui.ImVec4]],
    label_color: imgui.ImVec4,
    value_color: tuple[int, int, int],
    *,
    lead: str = "",
    icon: tuple[str, tuple[int, int, int]] | None = None,
    draw_value: bool = True,
    problem: str | None = None,
    cluster_reserve: float = 0.0,
    marker_tags: tuple[str, ...] = (),
    marker_blacklist: tuple[BlacklistReason, str] | None = None,
) -> bool:
    """Markers after the label, stopping short of the arrows, and the value below.

    True when the pointer is over a marker token or the problem sign, which
    show their own tooltips.

    *problem* paints the layer warning sign just left of the value cluster on
    the first line, and the markers stop short of it.

    Markers are painted, not part of the selectable label: ImGui hashes the
    visible label into the id, and a press must survive the markers changing.
    *lead* is the drag-handle prefix of the label; the value lines up after it.
    *cluster_reserve* is the width of icon buttons drawn just left of the
    value cluster; the problem sign and markers stop short of them.
    *marker_tags* are the preset's tags, named in the ``[F]`` tooltip, and
    *marker_blacklist* is why a check blacklisted it, named in ``[B]``'s.
    """
    origin_x, origin_y = selectable_label_origin()
    lead_x = imgui.calc_text_size(lead).x if lead else 0.0
    right_x = imgui.get_item_rect_max().x
    pad = imgui.get_style().frame_padding.x
    sizer = ImguiTextSizer()
    draw = imgui.get_window_draw_list()
    on_marker = False
    cluster_x = nudge_cluster_origin_x(
        right_x,
        cluster_widths(parts),
        pad,
    ) - cluster_reserve
    if problem is not None:
        band = first_line_band(imgui.get_item_rect_min().y)
        side = band[1] - band[0]
        cluster_x -= side + icon_gap()
        box = icon_box(cluster_x, band)
        paint_box(
            box,
            PROBLEM_GLYPH,
            color=palette().on_danger,
            hovered=False,
            fill=palette().button_danger_bg,
        )
        mouse = imgui.get_mouse_pos()
        if imgui.is_item_hovered() and box_contains(box, mouse.x, mouse.y):
            show_tooltip(problem)
            on_marker = True
    if markers:
        marker_x = origin_x + imgui.calc_text_size(f"{lead}{label} ").x
        fitted = fit_text_to_width(
            sizer, markers, int(cluster_x - marker_x - imgui.calc_text_size(" ").x)
        )
        draw.add_text(
            imgui.ImVec2(marker_x, origin_y),
            imgui.get_color_u32(label_color),
            fitted,
        )
        if imgui.is_item_hovered() and not on_marker:
            on_marker = _marker_tooltip_at(
                markers, fitted, marker_x, origin_y, marker_tags, marker_blacklist
            )
    if not draw_value:
        return on_marker
    _draw_path_value(
        origin_x + lead_x,
        origin_y + second_line_drop(),
        right_x - pad,
        value,
        value_color,
        icon,
    )
    return on_marker


def _fit_tag_label(tag: str, count: str) -> str:
    """The tag's name, shortened so its count always shows in full.

    The full name stays in the row's tooltip.
    """
    room = (
        imgui.get_content_region_avail().x
        - imgui.calc_text_size(f"  {count}").x
        - imgui.get_style().frame_padding.x
    )
    return fit_text_to_width(ImguiTextSizer(), tag, max(0, int(room)))


def _fit_value_after_label(look: _RowLook, cluster: str) -> str:
    """The value, shortened with an ellipsis so it and its arrows end clear of the label.

    A long value, such as a preset name, would otherwise run back over the
    label. The full text stays in the row's tooltip.
    """
    origin_x, _origin_y = selectable_label_origin()
    label_end = origin_x + imgui.calc_text_size(f"{look.lead}{look.label}  ").x
    right = imgui.get_item_rect_max().x - imgui.get_style().frame_padding.x
    arrows = 2 * (row_band_side() + icon_gap()) if look.stepped else 0.0
    room = int(right - label_end - arrows)
    if imgui.calc_text_size(cluster).x <= room:
        return cluster
    return fit_text_to_width(ImguiTextSizer(), cluster.strip(), max(0, room))


def _label_field_box(look: _RowLook) -> FRect:
    """Where a list item's open field goes: over its label."""
    x, _y = selectable_label_origin()
    pad = imgui.get_style().frame_padding.x
    top = imgui.get_item_rect_min().y
    return (
        x - pad,
        top,
        imgui.calc_text_size(f"{look.lead}{look.label}").x + 2.0 * pad,
        imgui.get_item_rect_max().y - top,
    )


def inspector_row_click_outcome(
    *,
    double_click_row: bool,
    clicked: bool,
    activated: bool,
    double_clicked: bool,
) -> tuple[bool, bool]:
    """Whether a row gesture focuses the row, and whether it runs the row action.

    Selectable reports a click on release, but ImGui only flags a double-click
    on the second press. A double-click row therefore activates on that press.
    """
    if not double_click_row:
        return clicked, clicked
    activate = activated and double_clicked
    return clicked or activate, activate


def _inspector_row_selected(focus: ShellFocusState, desc: RowDescriptor) -> bool:
    return (
        focus.region is ShellRegion.INSPECTOR
        and focus.inspector_command_id is None
        and focus.inspector_cursor == desc
    )


def inspector_row_stepped(state: object, desc: RowDescriptor) -> bool:
    """Whether this inspector row paints side arrows and accepts a sideways drag.

    The section-lock rule matches Left/Right. A row with nothing to edit
    (``RowSpec.available``) has no arrows.
    """
    return (
        row_spec(desc.kind).apply_horizontal is not None
        and not section_lock_blocks_mutation(state, desc)
        and row_available(state, desc)
    )


def _row_indent(row: InspectorRow) -> float:
    """One character of indent per nesting level."""
    return row.depth * imgui.calc_text_size(" ").x


def _draw_inspector_divider(*, double: bool = False) -> None:
    """Thin rule across the inspector, shorter than a row; takes no input.

    *double* draws a solid band from the rule down to a second rule just
    under it, and takes that much more height, so the space above and below
    matches a single divider.
    """
    origin = imgui.get_cursor_screen_pos()
    x1 = origin.x + imgui.get_content_region_avail().x
    colour = palette().inspector_divider
    # Full strength at the left, fading toward the right edge.
    left = rgba(colour)
    right = rgba(colour, DIVIDER_FADE_ALPHA)
    rule_y = divider_rule_y(origin.y)
    step = float(round(ui_chrome_px(_DOUBLE_RULE_STEP_PX))) if double else 0.0
    stroke_h_gradient_rule(origin.x, x1, rule_y + step, left, right, thickness=step + 1.0)
    imgui.dummy(imgui.ImVec2(0.0, divider_height() + step))


def _draw_split_rail(x: float, top: float, bottom: float) -> None:
    """The line from the Mixer's split screen arrow down beside the cards it holds.

    *x* is the left edge of the split screen's card, where its arrow starts.
    """
    rail_x = float(int(x + row_band_side() * 0.5))
    imgui.get_window_draw_list().add_rect_filled(
        imgui.ImVec2(rail_x, top),
        imgui.ImVec2(rail_x + 1.0, bottom),
        packed_color(palette().inspector_divider),
    )


def _draw_post_fx_line(session: TuningSession) -> None:
    """The Post-FX line between two Mixer cards, in a divider's place."""
    origin = imgui.get_cursor_screen_pos()
    y = divider_rule_y(origin.y)
    colour = palette().subheading if session.post_fx.any_on else palette().muted
    imgui.get_window_draw_list().add_line(
        imgui.ImVec2(origin.x, y),
        imgui.ImVec2(origin.x + imgui.get_content_region_avail().x, y),
        packed_color(colour),
    )
    imgui.dummy(
        imgui.ImVec2(max(1.0, imgui.get_content_region_avail().x), divider_height())
    )
    if imgui.is_item_hovered():
        show_tooltip(post_fx_line_tooltip(session))


def _button_text_role(
    enabled: bool, locked: bool, *, page_off: bool
) -> tuple[int, int, int]:
    """Button label colour. A section lock reads as locked, not as disabled.

    A button on a switched-off page still runs, but dims like its rows, on the
    OFF tone (``_button_off``).
    """
    if locked:
        return palette().locked
    return palette().value if enabled and not page_off else palette().off_control_text


def _button_off(enabled: bool, locked: bool, *, page_off: bool) -> bool:
    """Whether a command button rests in the darker OFF tone."""
    return locked or page_off or not enabled


@dataclass(frozen=True)
class _RowLook:
    """What an inspector value row draws with this frame.

    ``lead`` is the label prefix that reserves the drag-handle column.
    ``stepped`` is true when the row has side arrows and takes a sideways drag.
    """

    row: InspectorRow
    desc: RowDescriptor
    spec: RowSpec
    label: str
    lead: str
    label_color: tuple[int, int, int]
    value_color: tuple[int, int, int]
    selected: bool
    band_left: float
    two_line: bool
    # A Mixer card showing its audio line under stack: one more line.
    three_line: bool
    stepped: bool


@dataclass(frozen=True)
class _RowItem:
    """Item flags of a row's selectable, read while it was the current item.

    ``text_x`` is the label's left edge and ``span`` the row's top and bottom.
    """

    clicked: bool
    activated: bool
    active: bool
    released: bool
    text_x: float
    span: tuple[float, float]
    hovered: bool = False


AUDIO_HEADING_TOOLTIP_OFF = "Show audio controls: gain and mix blend under each card (A)"
AUDIO_HEADING_TOOLTIP_ON = "Hide audio controls (A)"


def song_marker_headings(
    state: TuningViewState,
) -> tuple[tuple[float, str, None], ...]:
    """The headings over the Song Markers rows, at the x offsets of their
    columns. None on a page with no markers."""
    if not state.timeline.song_marker_times:
        return ()
    desc = RowDescriptor(RowKind.SONG_MARKER_ITEM, marker_index=0)
    choice = row_spec(desc.kind).choice
    assert choice is not None
    type_x, intensity_x = list_item_choice_columns(row_label(state, desc), choice)
    return (
        (0.0, "time", None),
        (type_x, "type", None),
        (intensity_x, "intensity", None),
    )


def _draw_column_headings(
    headings: Sequence[tuple[float | None, str, MixerColumn | None]],
    rule_y: float,
    *,
    audio_on: bool = False,
) -> tuple[tuple[tuple[FRect, MixerColumn], ...], tuple[FRect, MixerColumn] | None]:
    """Column labels on their own narrow row under the title's divider, each
    at an x offset from the rows' left edge, ruled off from the rows by a
    divider of their own. They stay in view while the rows scroll. No
    headings take no height and draw no divider.

    The text sits ``_HEADINGS_MARGIN_PX`` under the title's rule on pixel row
    *rule_y*, and the new rule as far under the text. The rows start as far
    under the new rule as they would under the title's.

    A heading with no column is plain text. Any other is a button that opens
    its Set all to menu: the hand
    pointer, and under it the lit row's fill (``RowState.LIT``, no bar) with
    its text in ``on_hover``. Returns each heading's box and column, for a
    right-click after the frame, and the pressed one, if any.

    A heading with no x offset sits flush right: the audio switch, a framed
    button (``_draw_audio_switch``) lit while *audio_on*.
    """
    if not headings:
        return (), None
    origin = imgui.get_cursor_screen_pos()
    margin = float(round(ui_chrome_px(_HEADINGS_MARGIN_PX)))
    text_y = rule_y + 1.0 + margin
    below_rule_y = text_y + imgui.get_text_line_height() + margin
    space = imgui.calc_text_size(" ").x
    draw = imgui.get_window_draw_list()
    hits: list[tuple[FRect, MixerColumn]] = []
    pressed: tuple[FRect, MixerColumn] | None = None
    for heading_x, heading, column in headings:
        if heading_x is None:
            assert column is not None
            inset = float(round(ui_chrome_px(_AUDIO_BUTTON_INSET_PX)))
            button_w = imgui.calc_text_size(heading).x + 2.0 * space
            box = (
                float(round(origin.x + imgui.get_content_region_avail().x - button_w)),
                rule_y + 1.0 + inset,
                button_w,
                below_rule_y - rule_y - 1.0 - 2.0 * inset,
            )
            hits.append((box, column))
            if _draw_audio_switch(heading, box, on=audio_on):
                pressed = (box, column)
            continue
        text_x = origin.x + heading_x
        if column is None:
            draw.add_text(
                imgui.ImVec2(text_x, text_y), packed_color(palette().label), heading
            )
            continue
        box = (
            text_x - 0.5 * space,
            rule_y + 1.0,
            imgui.calc_text_size(heading).x + space,
            below_rule_y - rule_y - 1.0,
        )
        hits.append((box, column))
        state = box_button(f"##mixer-heading-{column.value}", box)
        if state.hovered:
            paint_look(draw, box, row_look(RowState.LIT, bar=False))
        colour = palette().on_hover if state.hovered else palette().label
        draw.add_text(imgui.ImVec2(text_x, text_y), packed_color(colour), heading)
        if state.pressed:
            pressed = (box, column)
    stroke_h_rule(
        origin.x,
        origin.x + imgui.get_content_region_avail().x,
        below_rule_y,
        palette().inspector_divider,
    )
    # A divider's space runs on past its rule as far as it runs above it.
    rows_y = (
        below_rule_y
        + divider_height()
        - math.floor(divider_height() * 0.5)
        + ui_chrome_px(_TITLE_RULE_GAP_PX)
    )
    imgui.set_cursor_screen_pos(imgui.ImVec2(origin.x, rows_y))
    return tuple(hits), pressed


def audio_switch_tone(on: bool) -> ButtonTone:
    """The Mixer's audio switch: lit blue while the audio controls show."""
    return ButtonTone.PRIMARY if on else ButtonTone.PLAIN


def _draw_audio_switch(label: str, box: FRect, *, on: bool) -> bool:
    """The Mixer's audio switch, a framed button over *box*. Returns whether it
    was pressed. Its text drops a pixel with it while held."""
    state = box_button(
        "##mixer-audio-switch",
        box,
        tooltip=AUDIO_HEADING_TOOLTIP_ON if on else AUDIO_HEADING_TOOLTIP_OFF,
    )
    if state.held:
        look = ButtonState.PRESSED
    elif state.hovered:
        look = ButtonState.HOVER
    else:
        look = ButtonState.REST
    tone = audio_switch_tone(on)
    draw = imgui.get_window_draw_list()
    paint_button(draw, box, tone, look)
    x = glyph_x(box, imgui.calc_text_size(label).x)
    y = text_top(box) + (1.0 if look is ButtonState.PRESSED else 0.0)
    colour = button_text_role(tone, look) or palette().value
    draw.add_text(imgui.ImVec2(x, y), packed_color(colour), label)
    return state.pressed


def _begin_inspector_rows() -> None:
    """Open the scrolling child that holds the inspector rows.

    The child spans the panel inside its border and pads its sides by the
    rest of the panel's padding, so rows, their washes, and the scrollbar sit
    where they would in the panel itself. A selectable's rect reaches half the
    row spacing above and below its line, so the child starts that much
    higher and pads its top and bottom by it, and the first and last rows
    keep their whole wash.
    """
    half = 0.5 * padded_row_spacing_y()
    border = PANEL_BORDER_PX
    pad_x = max(0.0, imgui.get_style().window_padding.x - border)
    win_x = imgui.get_window_pos().x
    width = imgui.get_window_width() - 2.0 * border
    cursor = imgui.get_cursor_screen_pos()
    imgui.set_cursor_screen_pos(imgui.ImVec2(win_x + border, cursor.y - half))
    imgui.push_style_var(imgui.StyleVar_.window_padding, imgui.ImVec2(pad_x, half))
    try:
        imgui.begin_child(
            _INSPECTOR_ROWS,
            imgui.ImVec2(width, 0.0),
            imgui.ChildFlags_.always_use_window_padding,
        )
    finally:
        imgui.pop_style_var()


# The headings that carry the placement grid's button.
_PLACEMENT_HEADINGS = frozenset(
    (RowKind.TRACK_PLACEMENT_BOX_HEADER, RowKind.TEXT_LAYER_PLACEMENT_BOX_HEADER)
)


def _heading_right_x() -> float:
    """Where a row's value ends, for a heading drawn from the cursor's line.

    A row's selectable reaches past the content region's right edge by the
    right half of the item spacing; its value ends one frame padding inside
    that.
    """
    style = imgui.get_style()
    spacing = style.item_spacing.x
    return (
        imgui.get_cursor_screen_pos().x
        + imgui.get_content_region_avail().x
        + spacing
        - math.floor(spacing * 0.5)
        - style.frame_padding.x
    )


def _draw_notice(text: str) -> None:
    """*text* after the amber notice icon, wrapped in the panel's width."""
    pal = palette()
    line_h = imgui.get_text_line_height()
    top = imgui.get_cursor_screen_pos()
    band = (top.y, top.y + line_h)
    box = icon_box(top.x, band)
    paint_box(box, PROBLEM_GLYPH, color=pal.on_notice, fill=pal.notice_bg)
    lead = box[2] + icon_gap()
    imgui.set_cursor_screen_pos(imgui.ImVec2(top.x + lead, top.y))
    imgui.push_text_wrap_pos(0.0)
    imgui.text_colored(rgba(pal.value), text)
    imgui.pop_text_wrap_pos()


def _draw_heading_with_value(label: str, value: str) -> None:
    """A subheading, then its value in the same colour where a row's value sits."""
    right = _heading_right_x()
    imgui.text_colored(rgba(palette().subheading), label)
    if not value:
        return
    x = right - imgui.calc_text_size(value).x
    imgui.get_window_draw_list().add_text(
        imgui.ImVec2(x, imgui.get_item_rect_min().y),
        imgui.get_color_u32(rgba(palette().subheading)),
        value,
    )


class InspectorPanel:
    """The inspector page: title line, value rows, and command buttons."""

    def __init__(
        self, context: ShellContext, row_drag: RowDrag, inline_field: InlineField
    ) -> None:
        self._ctx = context
        self._row_drag = row_drag
        self._inline = inline_field
        self.values = ValueControls(context)
        self._mixer = MixerCards(context, self.values, row_drag)
        self._layers = LayerList(context, row_drag)
        self._follow = ScrollFollow()
        # The clip button the keys are on because of a click, not a key.
        self._clicked_clip: RowDescriptor | None = None
        # Swipes the toast's accent bar under the inspector title when the
        # selection changes.
        self._title_attention = AttentionClock()
        # The last open of the placement grid that had its button scrolled to.
        self._grid_shown = 0
        # The inspector page's off and locked owners, read each frame.
        self._page_status = PageStatus()
        # The layer warning or notice mark on the title line in the last draw,
        # and its layer, for a right-click.
        self.title_issue_hit: tuple[tuple[int, int, int, int], str] | None = None
        # Each title tab drawn last frame and the page it opens, for right-click.
        self.tab_hits: tuple[tuple[tuple[int, int, int, int], str], ...] = ()
        # The Mixer's column heading boxes from the last draw, for a right-click.
        self.heading_hits: tuple[tuple[FRect, MixerColumn], ...] = ()
        # Rows with a descriptor from the last draw, for right-click and Shift+F10.
        self.row_rects: dict[
            RowDescriptor, tuple[tuple[int, int, int, int], InspectorRow]
        ] = {}

    def draw(self, frame: ShellFrame) -> None:
        focus = self._ctx.controls.shell_focus
        state = frame.view_state
        session = self._ctx.controls.session
        row_slot = timeline_row_slot_of(focus.page_id)
        nodes = (
            page_nodes(session, focus.page_id, frame.nav_nodes)
            if row_slot is None and not is_config_page(focus.page_id)
            else frame.nav_nodes
        )
        if row_slot is not None:
            title = timeline_row_title(session, row_slot)
        elif is_text_clip_page(focus.page_id):
            title = text_clip_page_title(
                session, focus.page_id, state.position_sec
            )
        else:
            title = inspector_title(nodes, focus.page_id)
        self._page_status = page_status(session, focus.page_id, nodes)
        toggles = page_toggles(session, focus.page_id, nodes)
        # A new clip on the same strip row is new content, so it swipes too.
        clip_serial = session.timeline.selected_clip_serial
        attention_key = (
            focus.page_id if row_slot is None else (focus.page_id, clip_serial)
        )
        # With the highlight off, the title draws with its bar already in, unmoving.
        elapsed = (
            self._title_attention.elapsed(attention_key)
            if self._ctx.controls.cfg.editor.highlight_new_page
            else math.inf
        )
        # The title block takes its reserved height, then the divider's space starts.
        title_y = imgui.get_cursor_screen_pos().y
        rule_y = divider_rule_y(
            title_y + title_block_height() + imgui.get_style().item_spacing.y
        )
        # The gap under the title bar pushes the divider down by as much; a
        # page with no icon line pulls it up by that line instead.
        line_gap = title_bar_gap()
        button_rects: dict[str, tuple[float, float, float, float]] = {}
        tabs = page_tabs(session, focus.page_id)
        crumb_targets = title_crumb_targets(focus.page_id, title)
        buttons = page_toggle_buttons(toggles, self._page_status)
        subtitle = None if row_slot is None else selected_clip_span(state, row_slot)
        icon_line = has_icon_line(buttons, tabs, subtitle)
        clip_row = next(
            (row for row in build_inspector_rows(state, focus.page_id) if row.buttons),
            None,
        )
        clip_buttons = (
            None
            if clip_row is None
            else TitleClipButtons.measure(
                [row_label(state, desc) for desc in clip_row.buttons],
                clip_row.status,
                line_gap,
            )
        )
        between_h = 0.0 if clip_buttons is None else clip_buttons.height + line_gap
        pressed = draw_inspector_title(
            title,
            elapsed,
            rule_y + title_block_growth(line_gap, icon_line=icon_line) + between_h,
            buttons,
            self._page_history_buttons(frame.command_ctx),
            tabs,
            line_gap,
            button_rects,
            subtitle,
            crumb_targets,
            between_h,
        )
        if clip_row is not None and clip_buttons is not None:
            clip_buttons.draw(
                lambda index, box: self._draw_clip_button(
                    state, clip_row, clip_row.buttons[index], box
                )
            )
        self.title_issue_hit = _title_issue_hit(toggles, button_rects)
        self.tab_hits = tuple(
            (_whole_rect(button_rects[tab.page_id]), tab.page_id)
            for tab in tabs
            if tab.page_id in button_rects
        )
        toggle = next((item for item in toggles if item.toggle.id == pressed), None)
        if toggle is not None:
            descriptor = node_control_descriptor(toggle.owner_id)
            if descriptor is not None:
                activate_header_toggle(
                    self._ctx.controls, toggle.toggle.id, descriptor
                )
        elif pressed == TITLE_BACK:
            self._ctx.controls.navigator.go_back()
        elif pressed == TITLE_FORWARD:
            self._ctx.controls.navigator.go_forward()
        elif pressed is not None and (
            pressed in crumb_targets or any(tab.page_id == pressed for tab in tabs)
        ):
            self._ctx.controls.navigator.follow_link(pressed)
        title_rule_y = divider_rule_y(imgui.get_cursor_screen_pos().y)
        _draw_inspector_divider()
        cursor = imgui.get_cursor_screen_pos()
        imgui.set_cursor_screen_pos(
            imgui.ImVec2(cursor.x, cursor.y + ui_chrome_px(_TITLE_RULE_GAP_PX))
        )
        if page_section(state, focus.page_id) is MIXER_SECTION:
            self.heading_hits, pressed_heading = _draw_column_headings(
                self._mixer.column_headings(state),
                title_rule_y,
                audio_on=state.mixer_audio_line,
            )
            if pressed_heading is not None and pressed_heading[1] is MixerColumn.AUDIO:
                self._ctx.controls.mixer.toggle_audio_line()
            elif pressed_heading is not None:
                (x, y, _w, h), column = pressed_heading
                # A left click opens the same menu as a right-click.
                self._ctx.menu_state.blur()
                self._ctx.controls.context_menu.open(
                    mixer_heading_menu(self._ctx.controls.mixer, column), (x, y + h)
                )
        else:
            self.heading_hits = ()
            if page_section(state, focus.page_id) is SONG_MARKERS_SECTION:
                _draw_column_headings(song_marker_headings(state), title_rule_y)
        self.values.choice_rects = {}
        self.row_rects = {}
        grid = self._ctx.controls.placement_grid
        grid.button_rect = None
        self._mixer.begin_frame()
        self._layers.begin_frame()
        # Only the rows scroll, so the title line stays in view and the
        # scrollbar spans the rows alone.
        _begin_inspector_rows()
        try:
            with padded_rows():
                rows = build_inspector_rows(state, focus.page_id)
                # The clip buttons are in the title.
                self._draw_rows(state, [row for row in rows if not row.buttons])
            self._row_drag.finish(DRAG_PRESET)
            self._row_drag.finish(DRAG_MIXER)
            self._row_drag.finish(DRAG_LAYER_LIST)
        finally:
            imgui.end_child()
        if grid.is_open and grid.button_rect is None:
            # Its page is no longer the one open.
            grid.close()
        self.values.draw_colour_picker()
        self.values.draw_choice_list_window()

    def _draw_placement_grid_button(self) -> None:
        """The placement grid's button, at the right end of the heading just
        drawn, while the page's item shows in a box on the preview. It is as
        wide as the timeline strip's grid button."""
        controls = self._ctx.controls
        target = controls.placement.target()
        if target is None:
            return
        grid = controls.placement_grid
        half_gap = padded_row_spacing_y() * 0.5
        band = (
            imgui.get_item_rect_min().y - half_gap,
            imgui.get_item_rect_max().y + half_gap,
        )
        width = float(grid_button_width())
        x = _heading_right_x() - width
        box = (float(round(x)), band[0], width, band[1] - band[0])
        grid.button_rect = (
            round(box[0]),
            round(box[1]),
            round(box[2]),
            round(box[3]),
        )
        if grid.is_open and grid.generation != self._grid_shown:
            # The navigator's menu can open it with the heading out of view.
            self._grid_shown = grid.generation
            if not imgui.is_item_visible():
                imgui.set_scroll_here_y(0.0)
        locked_by = self._page_status.locked_by
        pressed = framed_icon_button(
            "##placement-grid-button",
            PLACEMENT_GRID_GLYPH,
            box,
            lit=grid.is_open,
            enabled=not target.locked,
            tooltip=(
                f"Click to move the {target.noun} to a corner, an edge, or the centre"
                if not target.locked
                else f"Locked: unlock {locked_by} to move"
                if locked_by is not None
                # The timeline's lock holds text, and is on no page above it.
                else target.lock_reason or "Locked"
            ),
        ).pressed
        if pressed and not target.locked:
            self._ctx.menu_state.blur()
            controls.open_placement_grid()

    def _page_history_buttons(
        self, ctx: CommandContext
    ) -> tuple[TitleButton, TitleButton]:
        """Back and Forward buttons for the right end of the inspector title bar."""
        controls = self._ctx.controls
        back_id = ctx.page_back_id
        forward_id = ctx.page_forward_id
        session = controls.session
        expanded = controls.shell_focus.nav_expanded

        def tooltip(page_id: str | None, *, forward: bool) -> Callable[[], str]:
            def text() -> str:
                title = (
                    None
                    if page_id is None
                    else page_title(
                        session, expanded, page_id, controls.playhead_sec()
                    )
                )
                return page_history_tooltip(title, forward=forward)

            return text

        return (
            TitleButton(
                TITLE_BACK,
                ARROW_BACK_GLYPH,
                back_id is not None,
                tooltip(back_id, forward=False),
            ),
            TitleButton(
                TITLE_FORWARD,
                ARROW_FORWARD_GLYPH,
                forward_id is not None,
                tooltip(forward_id, forward=True),
            ),
        )

    @property
    def light_meter_hits(self) -> tuple[tuple[FRect, str | None], ...]:
        """Each Mixer light meter's box last frame and its layer (None for Output)."""
        return tuple(self._mixer.light_meter_hits)

    def _draw_rows(self, state: TuningViewState, rows: Sequence[InspectorRow]) -> None:
        """Draw *rows* down the scrolling child, leaving out what is out of view.

        Preset lists run to hundreds of rows, so a run of hidden entries only
        takes up its height, as one item. The row the keys are on is always
        drawn, so the list can scroll to it. A held item keeps every row
        drawn: ImGui drops a held item that is not drawn, and a reorder needs
        the place of every row in the list.
        """
        skip_hidden = not imgui.is_any_item_active()
        focus = self._ctx.controls.shell_focus
        height = two_line_row_height()
        spacing = padded_row_spacing_y()
        stride = height + spacing
        # A selectable reaches half the row spacing past its text both ways.
        view_top = imgui.get_window_pos().y - 0.5 * spacing
        view_bottom = view_top + imgui.get_window_height() + spacing
        y = imgui.get_cursor_screen_pos().y
        # The split screen's card on the Mixer, and the foot of the last one in it.
        rail_top: float | None = None
        rail_bottom: float | None = None
        hidden = 0
        for row in rows:
            desc = row.descriptor
            if (
                skip_hidden
                and desc is not None
                and desc.kind is RowKind.TRACK_PRESET_LIST_ITEM
            ):
                row_y = y + hidden * stride
                if (
                    row_y + height <= view_top or row_y >= view_bottom
                ) and not _inspector_row_selected(focus, desc):
                    hidden += 1
                    continue
            if hidden:
                imgui.dummy(imgui.ImVec2(0.0, hidden * stride - spacing))
                hidden = 0
            if row.divider:
                indent = row_band_side() if row.in_split else _row_indent(row)
                if indent:
                    imgui.indent(indent)
                if row.post_fx_line:
                    _draw_post_fx_line(self._ctx.controls.session)
                else:
                    _draw_inspector_divider(double=row.double_rule)
                if indent:
                    imgui.unindent(indent)
            else:
                if desc is not None and desc.kind is RowKind.MIXER_SPLIT:
                    # Just under the arrow.
                    rail_top = y + imgui.get_text_line_height()
                self.draw_row(state, row)
                if (
                    desc is not None
                    and desc.kind is RowKind.MIXER_CHANNEL
                    and desc.slot in (state.split_group or ())
                ):
                    rail_bottom = imgui.get_cursor_screen_pos().y - spacing
            y = imgui.get_cursor_screen_pos().y
        if hidden:
            imgui.dummy(imgui.ImVec2(0.0, hidden * stride - spacing))
        if rail_top is not None and rail_bottom is not None:
            _draw_split_rail(imgui.get_cursor_screen_pos().x, rail_top, rail_bottom)

    def draw_row(self, state: TuningViewState, row: InspectorRow) -> None:
        """One inspector row: a button row, a heading, or a label with its value."""
        indent = _row_indent(row)
        # A focused row's band runs the full width, under its indent.
        band_left = imgui.get_cursor_screen_pos().x - math.floor(
            imgui.get_style().item_spacing.x * 0.5
        )
        if indent:
            imgui.indent(indent)
        try:
            if row.command_ids:
                self._draw_command_row(row)
                return
            desc = row.descriptor
            if desc.kind is RowKind.LAYERS_POST_FX_LINE:
                self._layers.draw_line()
                return
            spec = row_spec(desc.kind)
            label = row_label(state, desc)
            if spec.present_style is RowPresentStyle.NOTICE:
                _draw_notice(label)
                return
            if desc.kind is RowKind.PRESETS_LIBRARY_TAG:
                label = _fit_tag_label(label, format_row_value(state, desc))
            if row.is_heading:
                value = format_row_value(state, desc) if spec.format_value else ""
                if spec.present_style is RowPresentStyle.HEADING_VALUE:
                    _draw_heading_with_value(label, value)
                else:
                    imgui.text_colored(
                        rgba(palette().subheading), f"{label} {value}".rstrip()
                    )
                if desc.kind in _PLACEMENT_HEADINGS:
                    self._draw_placement_grid_button()
                return
            selected = _inspector_row_selected(self._ctx.controls.shell_focus, desc)
            label_color, value_color = inspector_field_colors(state, desc)
            if selected and label_color == palette().label:
                label_color = palette().value
            look = _RowLook(
                row=row,
                desc=desc,
                spec=spec,
                label=label,
                lead=_drag_lead() if spec.drag_reorder else "",
                label_color=label_color,
                value_color=value_color,
                selected=selected,
                band_left=band_left,
                two_line=row_is_two_line(desc.kind)
                or (
                    spec.present_style is RowPresentStyle.MIXER_CHANNEL
                    and (
                        desc.kind is not RowKind.MIXER_SPLIT
                        or "mixer" in state.folded_split
                    )
                ),
                three_line=mixer_card_three_line(state, desc),
                stepped=inspector_row_stepped(state, desc),
            )
            item = self._draw_row_selectable(look)
            self.values.control_hovered = False
            owns_row = self._draw_row_value(state, look, item)
            # The row's own tooltip only while no control on it has the pointer:
            # arrows, icon buttons, path folders, and markers name themselves.
            if (
                item.hovered
                and spec.tooltip is not None
                and not self.values.control_hovered
            ):
                text = spec.tooltip(state, desc)
                if text:
                    show_tooltip(text)
            if owns_row:
                return
            self._apply_row_click(look, item)
        finally:
            if indent:
                imgui.unindent(indent)

    def _draw_row_selectable(self, look: _RowLook) -> _RowItem:
        """The row's label as a selectable, with its wash and focus ring."""
        desc = look.desc
        if look.three_line:
            row_height = three_line_row_height()
        elif look.two_line:
            row_height = two_line_row_height()
        else:
            row_height = 0.0
        imgui.push_style_color(imgui.Col_.text, rgba(look.label_color))
        try:
            with row_band(RowState.FOCUSED if look.selected else None) as mark_band:
                text_x = imgui.get_cursor_screen_pos().x
                clicked, _selected = imgui.selectable(
                    f"{look.lead}{look.label}{inspector_selectable_id(desc)}",
                    look.selected,
                    imgui.SelectableFlags_.allow_overlap
                    if look.lead
                    or look.spec.present_style
                    in (RowPresentStyle.MIXER_CHANNEL, RowPresentStyle.LAYER_ITEM)
                    else 0,
                    imgui.ImVec2(0.0, row_height),
                )
                mark_band(look.band_left)
                span = (
                    imgui.get_item_rect_min().y,
                    imgui.get_item_rect_max().y,
                )
                rect = drawn_row_rect(text_x)
                if rect is not None:
                    self.row_rects[desc] = (rect, look.row)
                # Item flags are only valid while this selectable is current.
                # Release clears the active id inside the widget, so the
                # frame the button comes up is deactivated, not active.
                item = _RowItem(
                    clicked=clicked,
                    activated=imgui.is_item_activated(),
                    active=imgui.is_item_active(),
                    released=imgui.is_item_deactivated(),
                    text_x=text_x,
                    span=span,
                    hovered=imgui.is_item_hovered(),
                )
                if look.selected:
                    selected_id = self._ctx.controls.shell_focus.page_id
                    self._follow.follow((selected_id, desc))
        finally:
            imgui.pop_style_color()
        return item

    def _draw_row_value(
        self, state: TuningViewState, look: _RowLook, item: _RowItem
    ) -> bool:
        """Everything right of the label, and the presses it takes.

        True when the value owns the row this frame (an open text field, or a
        click on the colour swatch), so the row's own click does not run.
        """
        row, desc, spec = look.row, look.desc, look.spec
        if spec.present_style is RowPresentStyle.MIXER_CHANNEL:
            inline = self._ctx.controls.inline_edit
            if inline.text_target == desc:
                self.draw_inline_field(inline.text_view())
                return True
            self._mixer.draw(
                state,
                row,
                desc,
                activated=item.activated,
                active=item.active,
                hovered=item.hovered,
                stepped=look.stepped,
                tone=choice_tone(look.value_color),
            )
            return False
        if spec.present_style is RowPresentStyle.LAYER_ITEM:
            self._layers.draw(state, row, desc, selected=look.selected)
            return False
        two_line = look.two_line
        list_item = spec.present_style is RowPresentStyle.LIST_ITEM
        value = format_row_value(state, desc) if spec.format_value else ""
        if spec.shows_dirty_suffix and state.config_dirty:
            value = f"{value}*" if value else "*"
        cluster = format_row_position(state, desc) if two_line else value
        inline = self._ctx.controls.inline_edit
        editing = inline.text_target == desc
        if editing:
            self.draw_inline_field(
                inline.text_view(),
                _label_field_box(look)
                if list_item
                else self._numeric_field_box(state, look, value),
            )
            if not list_item:
                return True
            # The field covers only the label. The row's dropdowns and buttons
            # stay in view, and a press on one closes the field first.
            item = replace(item, activated=False)
        labels = (
            spec.choice.labels() if spec.choice is not None and not two_line else ()
        )
        if labels:
            self.values.draw_choice_value(
                state,
                row,
                desc,
                labels,
                value,
                enabled=look.stepped,
                tone=choice_tone(look.value_color),
                activated=item.activated,
                after_label=look.label if list_item else None,
            )
            second = spec.second_choice
            if second is not None:
                self.values.draw_choice_value(
                    state,
                    row,
                    desc,
                    second.labels(),
                    second.labels()[second.index(state, desc)],
                    enabled=look.stepped,
                    tone=choice_tone(look.value_color),
                    activated=item.activated,
                    second=True,
                )
            cluster = ""
        elif look.stepped and cluster and not two_line:
            cluster = self.values.fixed_width_value(desc.kind, cluster)
        icon = path_row_icon(desc.kind)
        if cluster and not two_line and icon is None:
            cluster = _fit_value_after_label(look, cluster)
        if icon is not None and not two_line:
            origin_x, origin_y = selectable_label_origin()
            if look.label:
                origin_x += imgui.calc_text_size(f"{look.lead}{look.label} ").x
            _draw_path_value(
                origin_x,
                origin_y,
                imgui.get_item_rect_max().x - imgui.get_style().frame_padding.x,
                cluster,
                look.value_color,
                icon,
            )
            cluster = ""
        if cluster and self._draw_value_cluster(state, look, item, cluster, value, icon):
            return True
        if spec.nav_buttons and list_item:
            self.values.handle_nav_buttons(
                state,
                row,
                desc,
                None,
                spec.nav_buttons,
                rgba(look.value_color),
                stepped=look.stepped,
                activated=item.activated,
                two_line=two_line,
            )
        if editing:
            return True
        if look.lead:
            self._preset_row_drag(
                row,
                desc,
                item.text_x,
                item.span,
                blocked=section_lock_blocks_mutation(state, desc),
            )
        if (
            look.stepped
            and spec.numeric is not None
            and item.hovered
            and not self.values.control_hovered
            and not self._ctx.input_blocked()
            and not row_inert(state, desc)
        ):
            request_pointer(PointerShape.RESIZE_EW)
        if look.stepped and not labels and not self.values.press_swallowed:
            self.values.track_value_drag(
                row,
                desc,
                activated=item.activated,
                active=item.active or item.released,
            )
        return False

    def _draw_value_cluster(
        self,
        state: TuningViewState,
        look: _RowLook,
        item: _RowItem,
        cluster: str,
        value: str,
        icon: tuple[str, tuple[int, int, int]] | None,
    ) -> bool:
        """The right-aligned value text with its arrows, buttons, and swatch.

        True when the colour swatch took the click.
        """
        row, desc, spec = look.row, look.desc, look.spec
        list_item = spec.present_style is RowPresentStyle.LIST_ITEM
        parts = value_parts(cluster, rgba(look.value_color), stepped=look.stepped)
        if (
            look.stepped
            and spec.numeric is not None
            and not look.two_line
            and len(parts) == 3
            and not row_inert(state, desc)
        ):
            box, back, forward = stepper_value_box(parts)
            if self.values.numeric_value_lit(
                desc, back, forward, hovered=item.hovered, held=item.active
            ):
                paint_hover(box)
                parts[1] = (parts[1][0], rgba(palette().icon_hover_fg))
        draw_aligned_parts(parts)
        buttons_end_x: float | None = None
        buttons_reserve = 0.0
        if spec.nav_buttons and spec.nav_buttons_before_value:
            rect_min, rect_max = imgui.get_item_rect_min(), imgui.get_item_rect_max()
            top, bottom = (
                first_line_band(rect_min.y)
                if look.two_line
                else (rect_min.y, rect_max.y)
            )
            side = bottom - top
            buttons_end_x = nudge_cluster_origin_x(
                rect_max.x,
                cluster_widths(parts),
                imgui.get_style().frame_padding.x,
            ) - icon_gap()
            buttons_reserve = len(spec.nav_buttons) * (side + icon_gap())
        crumbs = (
            state.tracks[desc.slot].preset_dir_crumbs
            if desc.kind is RowKind.TRACK_PRESET_DIR and desc.slot in state.tracks
            else ()
        )
        if look.two_line:
            on_marker = _draw_two_line_row_text(
                look.label,
                format_row_markers(state, desc),
                value,
                parts,
                rgba(look.label_color),
                look.value_color,
                lead=look.lead,
                icon=icon,
                draw_value=not crumbs,
                problem=preset_row_problem(state, desc),
                cluster_reserve=buttons_reserve,
                marker_tags=row_marker_tags(state, desc),
                marker_blacklist=row_marker_blacklist(state, desc),
            )
            if on_marker:
                self.values.control_hovered = True
            if crumbs:
                self.values.handle_path_crumbs(
                    row,
                    desc,
                    crumbs,
                    look.value_color,
                    icon,
                    lead_x=imgui.calc_text_size(look.lead).x if look.lead else 0.0,
                    enabled=look.stepped,
                    activated=item.activated,
                )
        if spec.nav_buttons and not list_item:
            self.values.handle_nav_buttons(
                state,
                row,
                desc,
                None if spec.nav_buttons_before_value else look.label,
                spec.nav_buttons,
                rgba(look.value_color),
                stepped=look.stepped,
                activated=item.activated,
                two_line=look.two_line,
                end_x=buttons_end_x,
            )
        if self.values.handle_colour_swatch(state, row, desc, spec, parts, item.clicked):
            return True
        if look.stepped:
            self.values.handle_value_nudge(
                row,
                desc,
                parts,
                repeatable=spec.repeatable,
                activated=item.activated,
                two_line=look.two_line,
                hand=not row_inert(state, desc),
            )
        return False

    def _apply_row_click(self, look: _RowLook, item: _RowItem) -> None:
        """Focus the row, and run its action, from this frame's press.

        A release still over the row reports clicked. A gesture that already
        stepped is a drag, so it must not run the row action. An arrow press
        is neither a drag nor an activate.
        """
        if self.values.value_drag_crossed or self.values.press_swallowed:
            return
        focus, activate = inspector_row_click_outcome(
            double_click_row=(
                look.spec.activate_on_double_click
                or look.spec.double_click_action is not None
                or look.spec.double_click_page is not None
                or look.spec.numeric is not None
            ),
            clicked=item.clicked,
            activated=item.activated,
            double_clicked=imgui.is_mouse_double_clicked(0),
        )
        desc = look.row.descriptor
        if focus:
            self._ctx.controls.inspector.focus_row(look.row)
        if not activate:
            if item.clicked and desc is not None:
                apply_field_click(self._ctx.controls, desc)
            return
        if desc is None or not apply_field_double_click(self._ctx.controls, desc):
            self._ctx.controls.inspector.activate(look.row)
        # The press that opened a text field must not also close it as a
        # click outside the field.
        if self._ctx.controls.inline_edit.text_target is not None:
            self._inline.began = True

    def _preset_row_drag(
        self,
        row: InspectorRow,
        desc: RowDescriptor,
        x: float,
        span: tuple[float, float],
        *,
        blocked: bool,
    ) -> None:
        slot, index = desc.slot, desc.preset_index
        if slot is None or index is None:
            return
        if self._row_drag.draw_handle(
            f"##drag-preset-{slot}-{index}",
            x,
            span,
            blocked=blocked,
            lead=_drag_lead(),
        ):
            self._row_drag.begin(DRAG_PRESET, slot, index)
            self._ctx.controls.inspector.focus_row(row)
        drag = self._row_drag.gesture
        if drag is not None and drag.kind == DRAG_PRESET and drag.slot == slot:
            drag.record_span(index, *span)

    def _numeric_field_box(
        self, state: TuningViewState, look: _RowLook, value: str
    ) -> tuple[float, float, float, float] | None:
        """Where a number row's open field goes: between its arrows. None otherwise."""
        if look.spec.numeric is None or not look.stepped or look.two_line:
            return None
        cluster = self.values.fixed_width_value(look.desc.kind, value)
        cluster = _fit_value_after_label(look, cluster)
        parts = value_parts(cluster, rgba(look.value_color), stepped=True)
        box, _back, _forward = stepper_value_box(parts)
        return box

    def draw_inline_field(
        self,
        view: InlineTextView,
        box: tuple[float, float, float, float] | None = None,
    ) -> None:
        """The value area of the row just drawn, as a text field with a caret.

        *box* places it (a number between its arrows); otherwise it takes the
        right part of the row.
        """
        rect_min = imgui.get_item_rect_min()
        rect_max = imgui.get_item_rect_max()
        if box is not None:
            x, y, w, h = box
            field_min, field_max = imgui.ImVec2(x, y), imgui.ImVec2(x + w, y + h)
        else:
            pad = imgui.get_style().frame_padding.x
            width = (rect_max.x - rect_min.x) * _INLINE_FIELD_WIDTH_FRACTION
            field_min = imgui.ImVec2(rect_max.x - pad - width, rect_min.y)
            field_max = imgui.ImVec2(rect_max.x - pad, rect_max.y)
        pointer = self._inline.paint(
            field_min, field_max, view, text_y=row_text_y(rect_min.y)
        )
        if pointer is not None:
            self._ctx.controls.inline_edit.pointer(pointer)

    def _draw_clip_button(
        self, state: TuningViewState, row: InspectorRow, desc: RowDescriptor, box: FRect
    ) -> None:
        """One of the clip buttons in the title. A click focuses it, then its
        number selects that clip alone, and its tickbox adds it or takes it out.
        It is lit while the keys are on it, once they have moved."""
        focus = self._ctx.controls.shell_focus
        x, y, width, height = box
        imgui.set_cursor_screen_pos(imgui.ImVec2(x, y))
        selected = _inspector_row_selected(focus, desc)
        if self._clicked_clip is not None and focus.inspector_cursor != self._clicked_clip:
            self._clicked_clip = None
        part = draw_tick_button(
            f"{row_label(state, desc)}{inspector_selectable_id(desc)}",
            width=width,
            height=height,
            checked=row.all_on or format_row_value(state, desc) == "on",
            tone=choice_tone(inspector_field_colors(state, desc)[1]),
            selected=selected and desc != self._clicked_clip,
            split=desc.kind is RowKind.TEXT_CLIP_PICK,
        )
        tooltip = row_spec(desc.kind).tooltip
        if tooltip is not None and imgui.is_item_hovered():
            show_tooltip(tooltip(state, desc))
        if selected:
            self._follow.follow((focus.page_id, desc))
        if part is not None:
            focused = replace(row, descriptor=desc)
            self._clicked_clip = desc
            self._ctx.controls.inspector.focus_row(focused)
            if part is TickButtonPart.LABEL and desc.kind is RowKind.TEXT_CLIP_PICK:
                self._ctx.controls.pick_only_text_clip(
                    desc.text_layer or "", desc.clip_index or 0
                )
            else:
                self._ctx.controls.inspector.activate(focused)

    def _draw_command_row(self, row: InspectorRow) -> None:
        """One row of buttons. A click focuses that button, then runs it."""
        focus = self._ctx.controls.shell_focus
        # One context for the frame; a row drawn outside a frame builds its own.
        ctx = self._ctx.command_ctx or command_context(self._ctx.controls)
        if row.status is not None:
            imgui.align_text_to_frame_padding()
            imgui.text(row.status)
            imgui.same_line()
        # The content region stops short of the scrollbar while there is one.
        right = imgui.get_cursor_pos_x() + imgui.get_content_region_avail().x
        for index, command_id in enumerate(row.command_ids):
            if index:
                imgui.same_line()
            command = command_by_id(command_id)
            label = command.label_in(ctx)
            if row.last_right and index == len(row.command_ids) - 1:
                # In a panel too narrow for the gap it follows the others.
                x = right - button_width(label)
                imgui.set_cursor_pos_x(max(imgui.get_cursor_pos_x(), x))
            enabled = inspector_command_enabled(ctx, command_id)
            selected = (
                focus.region is ShellRegion.INSPECTOR
                and focus.inspector_command_id == command_id
            )
            locked = (
                inspector_command_locked(ctx, command_id)
                or self._page_status.locked_by is not None
            )
            page_off = self._page_status.off_by is not None
            clicked = draw_button(
                f"{label}##cmd-{command_id}",
                text_role=_button_text_role(enabled, locked, page_off=page_off),
                selected=selected,
                enabled=enabled,
                off=_button_off(enabled, locked, page_off=page_off),
            )
            if command_id == "layers.add":
                low, high = imgui.get_item_rect_min(), imgui.get_item_rect_max()
                self._ctx.controls.add_layer_menu.page_button = (
                    int(low.x),
                    int(low.y),
                    int(high.x - low.x),
                    int(high.y - low.y),
                )
            if selected:
                self._follow.follow((focus.page_id, command_id))
            if clicked:
                self._ctx.controls.inspector.focus_command(row, command_id)
                if enabled or inspector_command_says_why(ctx, command_id):
                    self._ctx.controls.inspector.activate(row)
