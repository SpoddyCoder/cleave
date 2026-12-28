"""Row specs for a text layer's page, and its help for the rows it shares with
the cards (``row_specs/overlays.py``)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from cleave.config_schema.render.overlays import TEXT_ALIGNS
from cleave.song_markers import format_marker_time
from cleave.timeline import ClipEdge
from cleave.viz.numeric_entry import Limits, NumericEntry
from cleave.viz.overlay_items import text_layer_id_of, text_layer_label
from cleave.viz.row_kinds import RowAffordance, RowDescriptor, RowKind
from cleave.viz.row_spec import FieldMutator, FitStrategy, RowPresentStyle, RowSpec
from cleave.viz.row_specs.common import (
    CLIP_EDGE_HELP_ENTRIES,
    clip_step_time,
    options_choice,
)
from cleave.viz.text_layer_controls import TextLayerControls
from cleave.viz.tuning_view_state import TextLayerBlock, TuningViewState

if TYPE_CHECKING:
    from cleave.viz.controls import TuningControls


def _block(state: TuningViewState, desc: RowDescriptor) -> TextLayerBlock:
    assert desc.card is not None
    return state.overlays.text_layer(desc.card)


def _controls(controls: TuningControls, desc: RowDescriptor) -> TextLayerControls:
    layer_id = text_layer_id_of(desc.card)
    assert layer_id is not None
    return controls.overlays.text_layers.layer(layer_id)


def _toggle_enabled(controls: TuningControls, desc: RowDescriptor) -> None:
    if controls.session.overlays.locked:
        return
    layer = _controls(controls, desc)
    layer.set_enabled(not layer.look().enabled)


def _step_align(controls: TuningControls, desc: RowDescriptor, delta: int) -> None:
    layer = _controls(controls, desc)
    index = TEXT_ALIGNS.index(layer.look().align) + delta
    layer.set_align(TEXT_ALIGNS[index % len(TEXT_ALIGNS)])


def _format_clip_text(state: TuningViewState, desc: RowDescriptor) -> str:
    clip = _block(state, desc).clip
    return "" if clip is None else " ".join(clip.text.split())


def _format_clip_index(state: TuningViewState, desc: RowDescriptor) -> str:
    block = _block(state, desc)
    clips = block.layer.clips
    if block.clip not in clips:
        return "-"
    return f"{clips.index(block.clip) + 1} of {len(clips)}"


def _step_clip(
    controls: TuningControls, desc: RowDescriptor, forward: bool, _large: bool
) -> None:
    controls.step_text_clip(desc.card or "", 1 if forward else -1)


def _clip_number(controls: TuningControls, desc: RowDescriptor) -> float:
    layer = _controls(controls, desc)
    clip = layer.clip()
    return 0.0 if clip is None else layer.clips().index(clip) + 1


def _format_shared_by(state: TuningViewState, desc: RowDescriptor) -> str:
    """Ends the heading "Shared by"."""
    count = len(_block(state, desc).layer.clips)
    return "every clip" if count < 2 else f"all {count} clips"


def _open_layer(controls: TuningControls, desc: RowDescriptor) -> None:
    from cleave.viz.navigator import overlay_node_id

    controls.navigator.follow_link(overlay_node_id(desc.card or ""))


def _format_layer_item(state: TuningViewState, desc: RowDescriptor) -> str:
    from cleave.viz.navigator import clip_count_text

    block = _block(state, desc)
    count = clip_count_text(len(block.layer.clips))
    return count if block.layer.enabled else f"{count}, off"


def _layer_item_label(state: TuningViewState, desc: RowDescriptor) -> str:
    from cleave.viz.navigator import short_text_layer_name

    return short_text_layer_name(text_layer_label(_block(state, desc).layer))


def _edit_clip_text(controls: TuningControls, desc: RowDescriptor) -> None:
    layer_id = text_layer_id_of(desc.card)
    assert layer_id is not None
    controls.overlays.text_layers.prompt_clip_text(layer_id)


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


SPECS: dict[RowKind, RowSpec] = {
    RowKind.TEXT_LAYER_ADD: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Add text layer",
        present_style=RowPresentStyle.FULL_LINE,
        apply_action=lambda c, _d: c.overlays.text_layers.add(),
        fit_strategy=FitStrategy.NONE,
        help_title="Add Text Layer",
        help_entries=(("Enter", "add a text layer at the playhead"),),
        help_description=(
            "Puts words on the video, such as a label or a caption. They start at the playhead, in the middle of the frame, with their text open for typing. Drag them on the preview to place them.",
            "For more words with the same look and place, such as the next line of a verse, use Add clip on the layer's page instead.",
        ),
        blocked_by_section_lock=True,
    ),
    RowKind.TEXT_LAYER_DELETE: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Delete text layer…",
        present_style=RowPresentStyle.FULL_LINE,
        apply_action=lambda c, d: c.overlays.text_layers.prompt_delete(
            text_layer_id_of(d.card) or ""
        ),
        fit_strategy=FitStrategy.NONE,
        help_title="Delete Text Layer",
        help_entries=(("Enter", "delete this text layer"),),
        help_description=("Removes this text layer and all its clips, once you confirm. Undo brings it back.",),
        parent_group="overlay",
        blocked_by_section_lock=True,
    ),
    RowKind.TEXT_LAYERS_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Text layers",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Text Layers",
        help_description=(
            "Your own words on the video. A text layer has one look and one place, and holds as many clips as you like, each with its own words and times.",
            "Add a clip for more words in the same look and place. Add a text layer for another look or place, or for words on screen at the same time as others.",
            "The + after the layers' tabs, and on this row in the navigator, adds a text layer too.",
        ),
        parent_group="overlay",
    ),
    RowKind.TEXT_LAYER_ITEM: RowSpec(
        affordance=RowAffordance.VALUE_TEXT,
        panel_label="text layer",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_label=_layer_item_label,
        format_value=_format_layer_item,
        apply_action=_open_layer,
        click_action=_open_layer,
        help_title="Text Layer",
        help_entries=(("Enter", "open this text layer"),),
        help_description=("A text layer and how many clips it holds.",),
        parent_group="overlay",
    ),
    RowKind.TEXT_LAYER_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Text",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Text Layer",
        help_entries=(("E", "enable/disable"),),
        help_description=(
            "Words on the video, in one or more clips that share a look and a place. A text layer higher in this list draws in front of those below it, and the opening and closing cards draw in front of all of them.",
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
        help_description=(
            "One clip of this text layer: its words and when they are on screen. Nothing here changes the other clips.",
            "This is the clip selected on the timeline strip, or else the one at the playhead or nearest it.",
        ),
        parent_group="overlay",
    ),
    RowKind.TEXT_CLIP_INDEX: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="clip",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_clip_index,
        apply_horizontal=_step_clip,
        numeric=NumericEntry(
            read=_clip_number,
            write=lambda c, d, value: c.text_clip_editor.select_index(
                d.card or "", int(value) - 1
            ),
            limits=lambda c, d: (1, max(1, len(_controls(c, d).clips()))),
        ),
        # Looking at another clip changes nothing.
        blocked_by_section_lock=False,
        help_title="Clip",
        help_entries=(("Left/Right", "previous/next clip"),),
        help_description=(
            "Which of the layer's clips you are editing, and how many it holds. Step to another to show it on the preview and select it on the timeline strip.",
        ),
        repeatable=True,
        parent_group="overlay",
    ),
    RowKind.TEXT_CLIP_ADD: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Add clip",
        present_style=RowPresentStyle.FULL_LINE,
        fit_strategy=FitStrategy.NONE,
        help_title="Add Clip",
        help_entries=(("Enter", "add a clip to this text layer"),),
        help_description=(
            "Adds more words to this text layer, in the same look and place. The clip starts at the playhead, or in the next gap when another clip is there, with its text open for typing.",
            "You can also double-click a gap in the layer's row on the timeline strip.",
        ),
        parent_group="overlay",
        blocked_by_section_lock=True,
    ),
    RowKind.TEXT_CLIP_DELETE: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Delete clip…",
        present_style=RowPresentStyle.FULL_LINE,
        fit_strategy=FitStrategy.NONE,
        help_title="Delete Clip",
        help_entries=(("Enter", "delete this clip"),),
        help_description=("Removes the clip shown above, once you confirm. The other clips stay where they are.",),
        parent_group="overlay",
        blocked_by_section_lock=True,
    ),
    RowKind.TEXT_LAYER_SHARED_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Shared by",
        present_style=RowPresentStyle.HEADING,
        format_value=_format_shared_by,
        fit_strategy=FitStrategy.NONE,
        help_title="Shared Settings",
        help_description=(
            "Everything from here down applies to every clip in this text layer. For words with another look or place, add another text layer.",
        ),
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
        help_entries=CLIP_EDGE_HELP_ENTRIES,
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
        help_entries=CLIP_EDGE_HELP_ENTRIES,
        help_description=(
            "When the words are gone, animation included. Steps follow Placement Snap.",
        ),
        repeatable=True,
        parent_group="overlay",
    ),
    RowKind.TEXT_LAYER_TEXT_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Text",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Text Style",
        help_description=("The typeface, size, colour, and alignment of the words.",),
        parent_group="overlay",
    ),
    RowKind.TEXT_LAYER_ALIGN: RowSpec(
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


# Title and description, in place of the card's, on a text layer's page.
TEXT_LAYER_HELP: dict[RowKind, tuple[str, tuple[str, ...]]] = {
    RowKind.OVERLAY_CARD_ENABLED: (
        "Text Layer Enabled",
        ("Shows or hides every clip of this text layer in playback and renders.",),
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
