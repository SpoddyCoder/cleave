"""Row specs for a text track's page, and its help for the rows it shares with
the cards (``row_specs/overlays.py``)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from cleave.config_schema.render.overlays import TEXT_ALIGNS
from cleave.song_markers import format_marker_time
from cleave.timeline import ClipEdge
from cleave.viz.numeric_entry import Limits, NumericEntry
from cleave.viz.overlay_items import text_track_id_of
from cleave.viz.row_kinds import RowAffordance, RowDescriptor, RowKind
from cleave.viz.row_spec import FieldMutator, FitStrategy, RowPresentStyle, RowSpec
from cleave.viz.row_specs.common import clip_step_time, options_choice
from cleave.viz.text_track_controls import TextTrackControls
from cleave.viz.tuning_view_state import TextTrackBlock, TuningViewState

if TYPE_CHECKING:
    from cleave.viz.controls import TuningControls


def _block(state: TuningViewState, desc: RowDescriptor) -> TextTrackBlock:
    assert desc.card is not None
    return state.overlays.text_track(desc.card)


def _controls(controls: TuningControls, desc: RowDescriptor) -> TextTrackControls:
    track_id = text_track_id_of(desc.card)
    assert track_id is not None
    return controls.overlays.text_tracks.track(track_id)


def _toggle_enabled(controls: TuningControls, desc: RowDescriptor) -> None:
    if controls.session.overlays.locked:
        return
    track = _controls(controls, desc)
    track.set_enabled(not track.look().enabled)


def _step_align(controls: TuningControls, desc: RowDescriptor, delta: int) -> None:
    track = _controls(controls, desc)
    index = TEXT_ALIGNS.index(track.look().align) + delta
    track.set_align(TEXT_ALIGNS[index % len(TEXT_ALIGNS)])


def _format_clip_text(state: TuningViewState, desc: RowDescriptor) -> str:
    clip = _block(state, desc).clip
    return "" if clip is None else " ".join(clip.text.split())


def _edit_clip_text(controls: TuningControls, desc: RowDescriptor) -> None:
    track_id = text_track_id_of(desc.card)
    assert track_id is not None
    controls.overlays.text_tracks.prompt_clip_text(track_id)


def _format_edge(edge: ClipEdge, state: TuningViewState, desc: RowDescriptor) -> str:
    clip = _block(state, desc).clip
    if clip is None:
        return "-"
    return format_marker_time(clip.start if edge == "start" else clip.end)


def _edge_step(edge: ClipEdge) -> FieldMutator:
    def step(
        controls: TuningControls, desc: RowDescriptor, forward: bool, large: bool
    ) -> None:
        _controls(controls, desc).step_edge(edge, forward=forward, large=large)

    return step


def _edge_entry(edge: ClipEdge) -> NumericEntry:
    """The clip's start or end, typed as M:SS.cc or seconds."""

    def limits(controls: TuningControls, desc: RowDescriptor) -> Limits:
        return _controls(controls, desc).trim_limits(edge) or (None, None)

    return NumericEntry(
        read=lambda c, d: _controls(c, d).edge(edge),
        write=lambda c, d, value: _controls(c, d).trim_to(edge, value),
        decimals=2,
        unit="s",
        clock=True,
        limits=limits,
    )


_EDGE_HELP_ENTRIES = (
    ("Left/Right", "move by one snap step, faster the longer you hold"),
    ("PgUp/PgDn", "move by one bar"),
)


SPECS: dict[RowKind, RowSpec] = {
    RowKind.OVERLAYS_ADD_TEXT: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Add text",
        present_style=RowPresentStyle.FULL_LINE,
        apply_action=lambda c, _d: c.overlays.text_tracks.add(),
        fit_strategy=FitStrategy.NONE,
        help_title="Add Text",
        help_entries=(("Enter", "add text at the playhead"),),
        help_description=(
            "Puts words on the video, such as a label or a caption. They start at the playhead, in the middle of the frame, with their text open for typing. Drag them on the preview to place them.",
        ),
        blocked_by_section_lock=True,
    ),
    RowKind.TEXT_TRACK_DELETE: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Delete text…",
        present_style=RowPresentStyle.FULL_LINE,
        apply_action=lambda c, d: c.overlays.text_tracks.prompt_delete(
            text_track_id_of(d.card) or ""
        ),
        fit_strategy=FitStrategy.NONE,
        help_title="Delete Text",
        help_entries=(("Enter", "delete this text"),),
        help_description=("Removes this text from the video, once you confirm. Undo brings it back.",),
        parent_group="overlay",
        blocked_by_section_lock=True,
    ),
    RowKind.OVERLAYS_TEXT_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Text",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Text",
        help_description=(
            "Your own words on the video. The + button beside the page's icons, on every Overlay page, adds text too. Open a text from the Text tab or its row in the navigator.",
        ),
        parent_group="overlay",
    ),
    RowKind.TEXT_TRACK_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Text",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Text",
        help_entries=(("E", "enable/disable"),),
        help_description=(
            "Words on the video, with their own place, look, and times. Text higher in this list draws in front of text below it, and the opening and closing cards draw in front of both.",
            "Drag the row to reorder it. Right-click it to rename, duplicate, or delete it.",
        ),
        toggle_enabled=_toggle_enabled,
        parent_group="overlay",
    ),
    RowKind.TEXT_CLIP_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Clip",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Text Clip",
        help_description=("The words on show and when they are on screen.",),
        parent_group="overlay",
    ),
    RowKind.TEXT_CLIP_TEXT: RowSpec(
        affordance=RowAffordance.VALUE_TEXT,
        panel_label="text",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_clip_text,
        apply_action=_edit_clip_text,
        help_title="Clip Text",
        help_entries=(("Enter", "edit the words"),),
        help_description=("The words, which can span several lines.",),
        parent_group="overlay",
        blocked_by_section_lock=True,
    ),
    RowKind.TEXT_CLIP_START: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="start",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=lambda s, d: _format_edge("start", s, d),
        apply_horizontal=_edge_step("start"),
        numeric=_edge_entry("start"),
        step_time=clip_step_time,
        help_title="Clip Start",
        help_entries=_EDGE_HELP_ENTRIES,
        help_description=(
            "When the words come on, including their animation. Steps follow Placement Snap.",
        ),
        repeatable=True,
        parent_group="overlay",
    ),
    RowKind.TEXT_CLIP_END: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="end",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=lambda s, d: _format_edge("end", s, d),
        apply_horizontal=_edge_step("end"),
        numeric=_edge_entry("end"),
        step_time=clip_step_time,
        help_title="Clip End",
        help_entries=_EDGE_HELP_ENTRIES,
        help_description=(
            "When the words are gone, animation included. Steps follow Placement Snap.",
        ),
        repeatable=True,
        parent_group="overlay",
    ),
    RowKind.TEXT_TRACK_TEXT_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Text",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Text Style",
        help_description=("The typeface, size, colour, and alignment of the words.",),
        parent_group="overlay",
    ),
    RowKind.TEXT_TRACK_ALIGN: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="align",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=lambda s, d: _block(s, d).runtime.align,
        apply_horizontal=lambda c, d, forward, _large: _step_align(
            c, d, 1 if forward else -1
        ),
        choice=options_choice(
            TEXT_ALIGNS, lambda s, d: _block(s, d).runtime.align, jump=_step_align
        ),
        help_title="Align",
        help_description=(
            "How lines of different lengths line up with each other: by their left ends, their middles, or their right ends.",
        ),
        repeatable=True,
        parent_group="overlay_body",
    ),
}


# Title and description, in place of the card's, on a text track's page.
TEXT_TRACK_HELP: dict[RowKind, tuple[str, tuple[str, ...]]] = {
    RowKind.OVERLAY_CARD_ENABLED: (
        "Text Enabled",
        ("Shows or hides this text in playback and renders.",),
    ),
    RowKind.OVERLAY_CARD_PLACEMENT_HEADER: (
        "Text Placement",
        (
            "Where the text sits on the frame and how big it is. It covers the same share of the frame in the preview and at any render size.",
            "You can also drag the text on the preview: inside it to move it, a corner to scale it, or its left or right side to set its width. Hold Alt to ignore snap.",
            "The grid button on this heading moves the text to a corner, an edge, or the centre.",
            "When its words or scale change, the text grows away from the edges it is near, so text in the bottom right grows up and to the left.",
            "The text stays on screen while this page is open. When the song plays through its own time, you see its animation instead.",
        ),
    ),
    RowKind.OVERLAY_CARD_X: (
        "X",
        (
            "Where the middle of the text sits across the frame: 0% is the left edge, 100% the right. The text can hang off an edge, up to its middle.",
        ),
    ),
    RowKind.OVERLAY_CARD_Y: (
        "Y",
        (
            "Where the middle of the text sits down the frame: 0% is the top edge, 100% the bottom. The text can hang off an edge, up to its middle.",
        ),
    ),
    RowKind.OVERLAY_CARD_SCALE: (
        "Scale",
        (
            "The size of the words, padding, and border together. At 100% the sizes on this page are pixels on a 1080p frame, and they grow with the render size.",
        ),
    ),
    RowKind.OVERLAY_CARD_WRAP_HEADER: (
        "Text Wrapping",
        ("Whether the words break into more lines to fit a set width.",),
    ),
    RowKind.OVERLAY_CARD_WRAP: (
        "Wrap Text",
        (
            "On holds the text to a set width and breaks longer lines to fit. Off makes it as wide as its longest line, and keeps the width for when you turn it on again. Dragging the text's side on the preview turns it on.",
        ),
    ),
    RowKind.OVERLAY_CARD_WRAP_WIDTH: (
        "Wrap Width",
        (
            "How much of the frame's width the text covers. Dimmed while wrap text is off.",
        ),
    ),
    RowKind.OVERLAY_CARD_ANIMATION_HEADER: (
        "Text Animation",
        ("How the text enters and leaves the screen.",),
    ),
    RowKind.OVERLAY_CARD_ANIMATION_TYPE: (
        "Animation Type",
        ("The transition used to bring the text on and take it off.",),
    ),
    RowKind.OVERLAY_CARD_ANIMATION_SLIDE_DIRECTION: (
        "Slide Direction",
        ("The edge the text slides in from. It exits the same way.",),
    ),
    RowKind.OVERLAY_CARD_ANIMATION_DURATION: (
        "Animation Duration",
        (
            "How long the text takes to come on, and again to go off, in seconds. In a cascade each part takes this long. Longer than half its time on screen is shortened to fit.",
        ),
    ),
    RowKind.OVERLAY_CARD_ANIMATION_EASING: (
        "Animation Easing",
        ("How the animation speeds up and slows down.",),
    ),
    RowKind.OVERLAY_CARD_BODY_FONT: ("Font", ("The typeface of the words.",)),
    RowKind.OVERLAY_CARD_BODY_FONT_SIZE: ("Font Size", ("The size of the words.",)),
    RowKind.OVERLAY_CARD_BODY_COLOUR: (
        "Text Colour",
        ("The colour of the words, as a hex value.",),
    ),
    RowKind.OVERLAY_CARD_BODY_BACKGROUND_COLOUR: (
        "Text Background",
        ("Optional fill close behind the words, as a hex value.",),
    ),
    RowKind.OVERLAY_CARD_BACKGROUND_HEADER: (
        "Background",
        ("The panel behind the words: its colour, opacity, and padding.",),
    ),
    RowKind.OVERLAY_CARD_OPACITY: (
        "Background Opacity",
        ("Opacity of the panel behind the words. At 0% the words stand alone.",),
    ),
    RowKind.OVERLAY_CARD_BACKGROUND_COLOUR: (
        "Background Colour",
        ("The colour of the panel behind the words, as a hex value.",),
    ),
    RowKind.OVERLAY_CARD_BACKGROUND_PADDING: (
        "Background Padding",
        ("Space between the border and the words.",),
    ),
    RowKind.OVERLAY_CARD_BORDER_HEADER: (
        "Border",
        (
            "The line around the background panel.",
            "While you set its width or colour, the text's outline and handles on the preview are hidden so you can see it. Point at the text to bring them back.",
        ),
    ),
    RowKind.OVERLAY_CARD_BORDER_WIDTH: ("Border Width", ("Border thickness.",)),
    RowKind.OVERLAY_CARD_BORDER_COLOUR: (
        "Border Colour",
        ("Border colour, as a hex value.",),
    ),
}
