"""Pure modal geometry, measured without pygame."""

from __future__ import annotations

from dataclasses import replace

from cleave.viz.brand import Logo
from cleave.choice import ChoiceKind
from cleave.viz.modal import FormRowView, ModalKind, ModalLabeledLine, ModalViewState, TextFocusRegion
from cleave.viz.modal_layout import (
    BANNER_HEIGHT_LINES,
    CARET_WIDTH,
    banner_size,
    MESSAGE_MAX_SCREEN_FRACTION,
    caret_index_at_point,
    form_label_gap,
    form_section_indent,
    form_control_width,
    form_value_offset,
    form_value_x,
    measure_labeled_lines,
    measure_panel,
    measure_text_panel,
    message_lines,
    message_max_width,
    panel_min_width,
    progress_content_width,
    single_line_scroll_x,
    text_max_field_lines,
    visible_field_lines,
)


class _FixedMeasure:
    def __init__(self, char_w: int = 10, line_h: int = 16) -> None:
        self._char_w = char_w
        self._line_h = line_h

    def size(self, text: str) -> tuple[int, int]:
        return (len(text) * self._char_w, self._line_h)

    def get_linesize(self) -> int:
        return self._line_h


def _option_view(
    message: str = "Hi", options: tuple[str, ...] = ("Yes", "No")
) -> ModalViewState:
    return ModalViewState(
        kind=ModalKind.CONFIRM,
        message=message,
        options=options,
        focus_index=0,
    )


def test_panel_min_width_is_twenty_percent_of_screen() -> None:
    measure = _FixedMeasure()
    screen_w = 1000
    assert panel_min_width(screen_w) == int(screen_w * 0.2)
    panel_w, _ = measure_panel(
        measure, _option_view(), line_gap=4, screen_w=screen_w
    )
    assert panel_w == panel_min_width(screen_w)

    text = ModalViewState(
        kind=ModalKind.TEXT,
        message=None,
        options=(),
        focus_index=0,
        cta="Name",
        draft="a",
        single_line=True,
        editing=False,
        caret_index=1,
        focus_region=TextFocusRegion.FIELD,
    )
    wide = 2000
    text_w, _ = measure_text_panel(
        measure, text, line_gap=4, screen_w=wide, screen_h=800
    )
    assert panel_min_width(wide) == int(wide * 0.2)
    assert text_w == panel_min_width(wide)


def test_message_wrap_width_is_half_the_screen() -> None:
    measure = _FixedMeasure()
    screen_w = 200
    wrap_w = message_max_width(screen_w)
    assert wrap_w == int(screen_w * MESSAGE_MAX_SCREEN_FRACTION)
    assert wrap_w == screen_w // 2

    message = "abcdefghijKLMNOPQRST"
    lines = message_lines(measure, message, screen_w=screen_w)
    assert len(lines) > 1
    assert all(measure.size(line)[0] <= wrap_w for line in lines)
    assert "".join(lines) == message

    panel_w, _ = measure_panel(
        measure,
        _option_view(message=message, options=("Ok",)),
        line_gap=4,
        screen_w=screen_w,
    )
    assert panel_w >= panel_min_width(screen_w)


def test_labeled_line_block_height() -> None:
    measure = _FixedMeasure()
    line_gap = 4
    line_h = measure.get_linesize()
    labeled = (
        ModalLabeledLine("character", "breathing"),
        ModalLabeledLine("density", "normal"),
    )
    _width, height = measure_labeled_lines(measure, labeled, line_gap=line_gap)
    assert height == 2 * line_h + line_gap

    with_lines = ModalViewState(
        kind=ModalKind.CONFIRM,
        message="Apply?",
        options=("Yes", "Cancel"),
        focus_index=0,
        labeled_lines=labeled,
    )
    without = ModalViewState(
        kind=ModalKind.CONFIRM,
        message="Apply?",
        options=("Yes", "Cancel"),
        focus_index=0,
    )
    _, height_with = measure_panel(
        measure, with_lines, line_gap=line_gap, screen_w=1000
    )
    _, height_without = measure_panel(
        measure, without, line_gap=line_gap, screen_w=1000
    )
    section_gap = line_h + line_gap
    assert height_with - height_without == section_gap + height


def test_visible_field_window_keeps_caret_line_visible() -> None:
    lines = [f"L{index}" for index in range(20)]
    max_lines = text_max_field_lines(
        line_h=16,
        line_gap=4,
        screen_h=200,
        cta_line_count=2,
    )
    assert max_lines is not None
    assert max_lines < len(lines)
    for caret in (0, 5, len(lines) - 1):
        visible, relative = visible_field_lines(lines, caret, max_lines)
        assert visible[relative] == lines[caret]
        assert len(visible) <= max_lines

    visible, relative = visible_field_lines(lines, caret_line=19, max_lines=3)
    assert visible == lines[17:20]
    assert relative == 2


def test_single_line_scroll_keeps_caret_inside_clip() -> None:
    measure = _FixedMeasure()
    line = "a" * 30
    content_w = 100
    column = 25
    scroll_x = single_line_scroll_x(measure, line, column, content_w)
    caret_x = measure.size(line[:column])[0]
    assert 0 <= caret_x - scroll_x <= content_w - CARET_WIDTH
    assert scroll_x == max(0, caret_x - (content_w - CARET_WIDTH))

    assert single_line_scroll_x(measure, "hi", 2, content_w) == 0
    assert single_line_scroll_x(measure, "", 0, content_w) == 0
    assert single_line_scroll_x(measure, line, 0, content_w) == 0


def test_caret_index_at_point_round_trips_column_and_line() -> None:
    measure = _FixedMeasure()
    line_gap = 4
    draft = "hello\nworld"
    lines = ["hello", "world"]

    column = 2
    local_x = measure.size(lines[0][:column])[0]
    assert (
        caret_index_at_point(
            draft, lines, 0, local_x, 0, measure, line_gap, 0
        )
        == column
    )

    later_column = 3
    later_x = measure.size(lines[1][:later_column])[0]
    later_y = measure.get_linesize() + line_gap
    assert (
        caret_index_at_point(
            draft, lines, 0, later_x, later_y, measure, line_gap, 0
        )
        == len("hello\n") + later_column
    )

    assert (
        caret_index_at_point(
            draft, lines, 1, later_x, 0, measure, line_gap, 0
        )
        == len("hello\n") + later_column
    )

    scrolled = "hello"
    scroll_x = measure.size("he")[0]
    click_x = measure.size("l")[0]
    assert (
        caret_index_at_point(
            scrolled, [scrolled], 0, click_x, 0, measure, line_gap, scroll_x
        )
        == 3
    )


def test_banner_adds_its_height_and_widens_the_panel() -> None:
    measure = _FixedMeasure()
    plain = _option_view(options=("OK",))
    with_banner = replace(plain, banner=Logo.FULL)
    size = banner_size(with_banner, 16, screen_w=1920)
    assert size is not None
    assert size[1] == 16 * BANNER_HEIGHT_LINES
    plain_w, plain_h = measure_panel(measure, plain, line_gap=4, screen_w=1920)
    banner_w, banner_h = measure_panel(measure, with_banner, line_gap=4, screen_w=1920)
    assert banner_h > plain_h + size[1]
    assert banner_w >= size[0]
    assert banner_size(plain, 16, screen_w=1920) is None


def test_progress_banner_fits_the_fixed_panel() -> None:
    view = ModalViewState(
        kind=ModalKind.PROGRESS,
        message="Opening project",
        options=(),
        focus_index=0,
        progress_fraction=0.5,
        banner=Logo.FULL,
    )
    size = banner_size(view, 200, screen_w=800)
    assert size is not None
    assert size[0] <= progress_content_width(800)


def test_form_values_start_in_one_column_past_the_widest_label() -> None:
    measure = _FixedMeasure()
    rows = (
        FormRowView("cut type", ChoiceKind.SEGMENT, ("hard", "soft"), 0, False),
        FormRowView(
            "applies to", ChoiceKind.SEGMENT, ("all", "some"), 0, False, vertical=True
        ),
        FormRowView("fps", ChoiceKind.SEGMENT, ("30", "60"), 0, False, indented=True),
    )
    widest = max(100, form_section_indent(measure) + 30)
    assert form_value_offset(measure, rows) == widest + form_label_gap()


def test_form_values_move_right_so_the_widest_ends_at_the_edge() -> None:
    measure = _FixedMeasure()
    rows = (
        FormRowView("cut type", ChoiceKind.SEGMENT, ("hard", "soft"), 0, False),
        FormRowView("fps", ChoiceKind.SEGMENT, ("30", "60"), 0, False),
    )
    widest = max(form_control_width(measure, row) for row in rows)
    offset = form_value_offset(measure, rows)
    assert form_value_x(measure, rows, offset + widest + 200) == offset + 200
    assert form_value_x(measure, rows, offset + widest - 50) == offset


def test_list_rows_hold_their_height_while_scrolling() -> None:
    from cleave.viz.modal import LIST_VISIBLE_ROWS, ListRowView
    from cleave.viz.modal_layout import form_row_height, measure_list

    measure = _FixedMeasure()
    rows = tuple(ListRowView(f"tag{i}", "(3)", i == 0) for i in range(LIST_VISIBLE_ROWS))
    view = ModalViewState(
        kind=ModalKind.LIST,
        message="Manage tags",
        options=("New tag", "Close"),
        focus_index=0,
        list_rows=rows,
        list_texts=tuple(f"tag{i} (3)" for i in range(LIST_VISIBLE_ROWS + 20)),
        list_glyphs=("a", "b", "c"),
        list_count=LIST_VISIBLE_ROWS + 20,
    )
    short = replace(view, list_count=LIST_VISIBLE_ROWS)
    line_h = measure.get_linesize()
    assert measure_list(measure, view)[1] == LIST_VISIBLE_ROWS * form_row_height(line_h)
    # A scrollbar widens the rows; the icons fit on every row.
    assert measure_list(measure, view)[0] > measure_list(measure, short)[0]
    assert measure_list(measure, short)[0] > 3 * form_row_height(line_h)


def test_list_width_fits_every_row_and_a_checklist_adds_its_tickbox() -> None:
    from cleave.viz.choice_layout import tickbox_width
    from cleave.viz.modal import ListRowView
    from cleave.viz.modal_layout import measure_list

    measure = _FixedMeasure()
    view = ModalViewState(
        kind=ModalKind.LIST,
        message="Tag preset: demo.milk",
        options=("Confirm", "Cancel"),
        focus_index=0,
        list_rows=(ListRowView("a", "", True, False),),
        list_texts=("a", "a much longer tag scrolled out of view"),
        list_count=2,
    )
    plain = replace(view, list_checklist=False)
    checklist = replace(view, list_checklist=True)
    assert measure_list(measure, plain)[0] >= measure.size(view.list_texts[1])[0]
    assert measure_list(measure, checklist)[0] - measure_list(measure, plain)[0] == (
        tickbox_width(measure.get_linesize())
    )


def test_info_table_columns_fit_their_widest_text() -> None:
    from cleave.viz.modal import InfoTable
    from cleave.viz.modal_layout import measure_table, table_column_widths

    measure = _FixedMeasure()
    table = InfoTable(
        rows=(("To screen", ("9,812 presets",)), ("Load errors", ("about 6 min",))),
    )
    assert table_column_widths(measure, table) == (110, 130)
    width, height = measure_table(measure, table, line_gap=4)
    assert width == 110 + 130 + 20
    assert height == 2 * 16 + 4
    headed = InfoTable(rows=table.rows, columns=("Value",))
    assert measure_table(measure, headed, line_gap=4)[1] == 3 * 16 + 2 * 4
    assert table.row("Load errors") == ("about 6 min",)
    assert table.row("Nope") is None


def test_a_form_table_makes_the_panel_taller_and_wide_enough() -> None:
    from cleave.viz.modal import InfoTable

    measure = _FixedMeasure()
    plain = ModalViewState(
        kind=ModalKind.FORM, message="Screen presets", options=("Screen", "Cancel"), focus_index=0
    )
    table = InfoTable(rows=(("Total", ("under a minute",)),))
    with_table = replace(plain, form_table=table)
    plain_w, plain_h = measure_panel(measure, plain, line_gap=4, screen_w=4000)
    table_w, table_h = measure_panel(measure, with_table, line_gap=4, screen_w=4000)
    assert table_h > plain_h
    assert table_w >= len("Total  under a minute") * 10


def test_form_results_sit_under_the_fields_after_a_divider() -> None:
    from cleave.viz.modal import InfoTable
    from cleave.viz.modal_layout import form_divider_height, measure_form_results

    measure = _FixedMeasure()
    results_only = ModalViewState(
        kind=ModalKind.FORM,
        message="Randomize presets",
        options=("Randomize", "Cancel"),
        focus_index=0,
        form_info="Changes 2 layers",
        form_table=InfoTable(rows=(("Layer 1", ("new list",)),)),
    )
    row = FormRowView("cut type", ChoiceKind.SEGMENT, ("hard", "soft"), 0, False)
    with_rows = replace(results_only, form_rows=(row,))
    fields_only = replace(with_rows, form_info=None, form_table=None)
    _, results_h = measure_form_results(measure, results_only, line_gap=4)
    _, only_h = measure_panel(measure, results_only, line_gap=4, screen_w=4000)
    _, fields_h = measure_panel(measure, fields_only, line_gap=4, screen_w=4000)
    _, both_h = measure_panel(measure, with_rows, line_gap=4, screen_w=4000)
    # With fields, the results follow them after the divider; with none,
    # no divider.
    assert both_h == fields_h + form_divider_height(16) + results_h
    assert only_h < both_h


def test_placement_keeps_an_open_dialog_wide_and_its_top_still() -> None:
    from cleave.viz.modal_surface import ModalPlacement

    placement = ModalPlacement()
    screen = (1000, 800)
    assert placement.place(1, screen, (400, 300)) == (400, 250)
    # Narrower and shorter: same width, same top.
    assert placement.place(1, screen, (300, 200)) == (400, 250)
    # Wider and taller: grows right away, top stays.
    assert placement.place(1, screen, (500, 400)) == (500, 250)
    # Too tall to fit below the top: moves up only as far as it must.
    assert placement.place(1, screen, (500, 700)) == (500, 100)
    assert placement.place(1, screen, (500, 400)) == (500, 250)
    # A new dialog, or a new screen size, centres again.
    assert placement.place(2, screen, (300, 200)) == (300, 300)
    assert placement.place(2, (1000, 600), (300, 200)) == (300, 200)


def test_dialog_left_is_centred_and_moves_only_to_clear_the_area() -> None:
    from cleave.viz.modal_surface import dialog_left

    assert dialog_left((0, 1000), 1000, 400) == 300
    # Clear of the help column already: stays centred on screen.
    assert dialog_left((0, 700), 1000, 400) == 300
    assert dialog_left((300, 700), 1000, 400) == 300
    # Overlapping it: moves over until the two touch.
    assert dialog_left((0, 700), 1000, 600) == 100
    assert dialog_left((300, 700), 1000, 600) == 300
    # Wider than the area: against the window edge away from the help column.
    assert dialog_left((0, 700), 1000, 800) == 0
    assert dialog_left((300, 700), 1000, 800) == 200
