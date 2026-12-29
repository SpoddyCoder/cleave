"""Tests for inspector page composition in row_sections."""

from __future__ import annotations

from cleave.effects.registry import effect_roster
from cleave.text_layers import TextClip
from cleave.viz.inspector import build_inspector_rows
from cleave.viz.navigator import layer_node_id, layer_page_node_id
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_sections import TEXT_LAYER_SECTION_KINDS
from cleave.viz.tuning_view_state import TrackBlock
from tests.support.text_cards import text_layer
from tests.support.viz import (
    make_controls,
    make_track_block,
    minimal_view_state,
)


def _track_block(**overrides: object) -> TrackBlock:
    base = dict(
        stem="drums",
        preset_dir_label="dir",
        preset_label="preset.milk",
        blend_mode="screen",
        opacity_pct=50,
        audio_gain=1.0,
        effects={},
        preset_switching="on",
        preset_switching_trigger="timer",
        hard_cut_enabled=True,
    )
    base.update(overrides)
    return make_track_block(**base)  # type: ignore[arg-type]


def _page_kinds(node_id: str, **overrides: object) -> list[RowKind]:
    state = minimal_view_state(tracks={"layer_1": _track_block(**overrides)})
    return [
        row.descriptor.kind
        for row in build_inspector_rows(state, node_id)
        if row.descriptor is not None
    ]


def _switching_kinds(**overrides: object) -> list[RowKind]:
    """The Milkdrop Preset page's rows from preset switching on."""
    kinds = _page_kinds(
        layer_page_node_id("layer_1", "milkdrop_preset"), **overrides
    )
    return kinds[kinds.index(RowKind.TRACK_PRESET_SWITCHING_TRIGGER) :]


def test_layer_page_holds_only_its_own_rows() -> None:
    assert _page_kinds(layer_node_id("layer_1")) == [
        RowKind.PAGE_GENERAL_HEADER,
        RowKind.TRACK_ENABLED,
        RowKind.TRACK_SOLO,
        RowKind.TRACK_LOCKED,
        RowKind.TRACK_ON_SCREEN,
        RowKind.TRACK_AUDIO_HEADER,
        RowKind.TRACK_STEM,
        RowKind.TRACK_AUDIO_GAIN,
        RowKind.TRACK_MIX_BLEND,
    ]
    rows = build_inspector_rows(minimal_view_state(tracks={"layer_1": _track_block()}), layer_node_id("layer_1"))
    stem = next(
        i for i, row in enumerate(rows)
        if row.descriptor is not None and row.descriptor.kind is RowKind.TRACK_STEM
    )
    assert rows[stem - 1].is_heading
    assert rows[stem - 2].divider
    assert rows[stem - 3].descriptor.kind is RowKind.TRACK_ON_SCREEN
    assert rows[stem + 1].descriptor.kind is RowKind.TRACK_AUDIO_GAIN


def test_milkdrop_preset_page_holds_preset_rows_then_switching() -> None:
    kinds = _page_kinds(
        layer_page_node_id("layer_1", "milkdrop_preset"),
        preset_switching="off",
        preset_switching_trigger="off",
    )
    assert kinds == [
        RowKind.TRACK_PRESET_HEADER,
        RowKind.TRACK_PRESET_DIR,
        RowKind.TRACK_PRESET,
        RowKind.TRACK_SWITCHING_HEADER,
        RowKind.TRACK_PRESET_SWITCHING_TRIGGER,
    ]
    page_id = layer_page_node_id("layer_1", "milkdrop_preset")
    state = minimal_view_state(tracks={"layer_1": _track_block()})
    rows = build_inspector_rows(state, page_id)
    preset = next(
        i for i, row in enumerate(rows)
        if row.descriptor is not None and row.descriptor.kind is RowKind.TRACK_PRESET
    )
    assert rows[preset + 1].divider
    assert rows[preset + 2].is_heading
    assert rows[preset + 3].descriptor.kind is RowKind.TRACK_PRESET_SWITCHING_TRIGGER
    assert all(not row.command_ids for row in build_inspector_rows(state, page_id))


def test_preset_switching_trigger_off_hides_switching_rows() -> None:
    kinds = _switching_kinds(
        preset_switching="off",
        preset_switching_trigger="off",
    )
    assert kinds == [RowKind.TRACK_PRESET_SWITCHING_TRIGGER]


def test_preset_switching_conditional_rows_when_predicates_pass() -> None:
    timer_kinds = _switching_kinds(preset_switching_trigger="timer")
    assert RowKind.TRACK_PRESET_DURATION in timer_kinds
    assert RowKind.TRACK_PRESET_START_CLEAN in timer_kinds
    assert RowKind.TRACK_PRESET_LIST not in timer_kinds
    assert RowKind.TRACK_SOFT_CUT_DURATION in timer_kinds
    assert RowKind.TRACK_HARD_CUT_ENABLED not in timer_kinds

    timeline_kinds = _switching_kinds(preset_switching_trigger="timeline")
    assert RowKind.TRACK_PRESET_DURATION not in timeline_kinds
    assert RowKind.TRACK_SOFT_CUT_DURATION in timeline_kinds
    assert RowKind.TRACK_EASTER_EGG not in timeline_kinds
    assert RowKind.TRACK_PRESET_START_CLEAN in timeline_kinds


def test_preset_switching_hard_cut_rows_follow_hard_cut_enabled() -> None:
    hard_cut_off = _switching_kinds(
        preset_switching_trigger="projectm",
        hard_cut_enabled=False,
    )
    assert RowKind.TRACK_HARD_CUT_ENABLED in hard_cut_off
    assert RowKind.TRACK_HARD_CUT_DURATION not in hard_cut_off


def test_preset_switching_row_order() -> None:
    assert _switching_kinds(
        preset_switching_trigger="projectm",
        hard_cut_enabled=True,
        preset_list=["a.milk", "b.milk"],
    ) == [
        RowKind.TRACK_PRESET_SWITCHING_TRIGGER,
        RowKind.TRACK_PRESET_START_CLEAN,
        RowKind.TRACK_PRESET_DURATION,
        RowKind.TRACK_EASTER_EGG,
        RowKind.TRACK_SOFT_CUT_DURATION,
        RowKind.TRACK_HARD_CUT_ENABLED,
        RowKind.TRACK_HARD_CUT_DURATION,
        RowKind.TRACK_HARD_CUT_SENSITIVITY,
    ]


def _rows_after_switching(trigger: str) -> list[str]:
    """Rows from preset switching on, a divider as ``"-"``."""
    state = minimal_view_state(
        tracks={"layer_1": _track_block(preset_switching_trigger=trigger)}
    )
    rows = build_inspector_rows(
        state, layer_page_node_id("layer_1", "milkdrop_preset")
    )
    names = [
        "-" if row.divider else row.descriptor.kind.name
        for row in rows
        if row.divider or row.descriptor is not None
    ]
    return names[names.index("TRACK_PRESET_SWITCHING_TRIGGER") :]


def test_only_projectm_hard_cut_is_ruled_off_inside_switching() -> None:
    assert _rows_after_switching("timer") == [
        "TRACK_PRESET_SWITCHING_TRIGGER",
        "TRACK_PRESET_START_CLEAN",
        "TRACK_PRESET_DURATION",
        "TRACK_SOFT_CUT_DURATION",
    ]
    projectm = _rows_after_switching("projectm")
    assert projectm.count("-") == 1
    assert projectm[projectm.index("-") + 1] == "TRACK_HARD_CUT_ENABLED"
    assert _rows_after_switching("timeline") == [
        "TRACK_PRESET_SWITCHING_TRIGGER",
        "TRACK_PRESET_START_CLEAN",
        "TRACK_SOFT_CUT_DURATION",
    ]


def test_preset_list_page_holds_the_directory_and_the_list() -> None:
    assert _page_kinds(
        layer_page_node_id("layer_1", "preset_list"),
        preset_switching_trigger="off",
        preset_list=["a.milk", "b.milk"],
    ) == [
        RowKind.PAGE_GENERAL_HEADER,
        RowKind.TRACK_PRESET_DIR,
        RowKind.TRACK_PRESET_SWITCHING_SUMMARY,
        RowKind.TRACK_PRESET_LIST_ENTRIES_HEADER,
        RowKind.TRACK_PRESET_LIST_ITEM,
        RowKind.TRACK_PRESET_LIST_ITEM,
    ]


def test_effects_page_holds_mixer_note_then_colour_then_effects() -> None:
    assert _page_kinds(layer_page_node_id("layer_1", "effects")) == [
        RowKind.PAGE_GENERAL_HEADER,
        RowKind.TRACK_MIXER_NOTE,
        RowKind.TRACK_COLOUR_HEADER,
        RowKind.TRACK_COLOUR_HUE,
        RowKind.TRACK_COLOUR_SATURATION,
        RowKind.TRACK_COLOUR_TINT,
        RowKind.TRACK_COLOUR_TINT_AMOUNT,
        RowKind.TRACK_CLEAVE_EFFECTS_HEADER,
    ] + [RowKind.TRACK_EFFECT] * len(effect_roster("drums"))
    state = minimal_view_state(tracks={"layer_1": _track_block()})
    rows = build_inspector_rows(state, layer_page_node_id("layer_1", "effects"))
    assert rows[2].divider
    assert rows[3].is_heading
    effect = next(
        row
        for row in rows
        if row.descriptor is not None and row.descriptor.kind is RowKind.TRACK_EFFECT
    )
    assert effect.descriptor.slot == "layer_1"
    assert effect.depth == 1


def test_mixer_page_lists_one_card_per_layer_in_order_then_output() -> None:
    state = minimal_view_state(
        layer_z_order=("layer_2", "layer_1"),
        tracks={"layer_1": _track_block(), "layer_2": _track_block()},
    )
    rows = build_inspector_rows(state, "layout.mixer")
    assert [row.descriptor for row in rows if row.descriptor is not None] == [
        RowDescriptor(RowKind.MIXER_CHANNEL, slot="layer_2"),
        RowDescriptor(RowKind.MIXER_CHANNEL, slot="layer_1"),
        RowDescriptor(RowKind.MIXER_OUTPUT),
    ]


def test_mixer_page_divides_the_cards() -> None:
    state = minimal_view_state(
        layer_z_order=("layer_2", "layer_1", "layer_3"),
        tracks={slot: _track_block() for slot in ("layer_1", "layer_2", "layer_3")},
    )
    rows = build_inspector_rows(state, "layout.mixer")
    cards = [index for index, row in enumerate(rows) if row.descriptor is not None]
    # Three layer cards, then Output.
    assert len(cards) == 4
    # One divider between each pair of cards, none after the last.
    for before, after in zip(cards, cards[1:]):
        assert after == before + 2 and rows[before + 1].divider
    assert cards[-1] == len(rows) - 1


def test_mixer_page_sets_the_output_card_off_with_a_double_rule() -> None:
    state = minimal_view_state(
        layer_z_order=("layer_2", "layer_1"),
        tracks={slot: _track_block() for slot in ("layer_1", "layer_2")},
    )
    rows = build_inspector_rows(state, "layout.mixer")
    output = next(
        index
        for index, row in enumerate(rows)
        if row.descriptor == RowDescriptor(RowKind.MIXER_OUTPUT)
    )
    assert rows[output - 1].divider and rows[output - 1].double_rule
    singles = [row for row in rows[:output - 1] if row.divider]
    assert singles and not any(row.double_rule for row in singles)


def test_text_section_kinds_from_tree() -> None:
    assert RowKind.TEXT_LAYER_HEADER in TEXT_LAYER_SECTION_KINDS
    assert RowKind.TEXT_LAYER_TITLE_FONT in TEXT_LAYER_SECTION_KINDS
    assert RowKind.TEXT_CLIP_TITLE in TEXT_LAYER_SECTION_KINDS
    assert RowKind.TEXT_LAYER_TITLE_COLOUR in TEXT_LAYER_SECTION_KINDS
    assert RowKind.TEXT_LAYER_TITLE_BACKGROUND_COLOUR in (
        TEXT_LAYER_SECTION_KINDS
    )
    assert RowKind.TEXT_LAYER_BODY_FONT in TEXT_LAYER_SECTION_KINDS
    assert RowKind.TEXT_CLIP_TEXT in TEXT_LAYER_SECTION_KINDS
    assert RowKind.TEXT_LAYER_BODY_COLOUR in TEXT_LAYER_SECTION_KINDS
    assert RowKind.TEXT_LAYER_BODY_BACKGROUND_COLOUR in (
        TEXT_LAYER_SECTION_KINDS
    )
    assert RowKind.TEXT_LAYER_BACKGROUND_COLOUR in TEXT_LAYER_SECTION_KINDS
    assert RowKind.TEXT_LAYER_WRAP_WIDTH in TEXT_LAYER_SECTION_KINDS
    assert RowKind.TEXT_LAYER_BACKGROUND_PADDING in TEXT_LAYER_SECTION_KINDS
    assert RowKind.TEXT_LAYER_BORDER_COLOUR in TEXT_LAYER_SECTION_KINDS


def _text_page(title: bool) -> list[RowKind]:
    controls = make_controls(("layer_1",))
    clip = TextClip(1.0, 2.0, "Words", "Name")
    controls.session.text.text_layers = [text_layer(clip, title=title)]
    rows = build_inspector_rows(
        controls.build_view_state(paused=True), "layers.text_layer:text_1"
    )
    return [row.descriptor.kind for row in rows if row.descriptor is not None]


def test_a_text_layers_page_adds_its_title_rows_while_it_is_a_card() -> None:
    words = [
        RowKind.TEXT_CLIP_INDEX,
        RowKind.TEXT_CLIP_TEXT,
        RowKind.TEXT_CLIP_START,
    ]
    off, on = _text_page(False), _text_page(True)
    start = off.index(RowKind.TEXT_CLIP_INDEX)
    assert off[start : start + 3] == words
    assert on[start : start + 4] == [words[0], RowKind.TEXT_CLIP_TITLE, *words[1:]]
    style = [
        RowKind.TEXT_LAYER_TITLE_COLOUR,
        RowKind.TEXT_LAYER_TITLE_BACKGROUND_COLOUR,
        RowKind.TEXT_LAYER_TITLE_FONT,
        RowKind.TEXT_LAYER_TITLE_FONT_SIZE,
        RowKind.TEXT_LAYER_TITLE_MARGIN_BOTTOM,
    ]
    header = on.index(RowKind.TEXT_LAYER_TITLE_HEADER)
    assert on[header + 1 : header + 6] == style
    style.append(RowKind.TEXT_LAYER_TITLE_HEADER)
    general = on.index(RowKind.TEXT_LAYER_ENABLED)
    assert on[general + 1 : general + 4] == [
        RowKind.TEXT_LAYER_LOCKED,
        RowKind.TEXT_LAYER_HOLD,
        RowKind.TEXT_LAYER_TYPE,
    ]
    assert [kind for kind in on if kind not in {*style, RowKind.TEXT_CLIP_TITLE}] == off


