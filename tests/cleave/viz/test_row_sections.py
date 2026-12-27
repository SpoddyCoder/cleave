"""Tests for inspector page composition in row_sections."""

from __future__ import annotations

from cleave.effects.registry import effect_roster
from cleave.viz.inspector import build_inspector_rows
from cleave.viz.navigator import layer_node_id, layer_page_node_id
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_sections import (
    OVERLAY_OPENING_CARD_SECTION,
    OVERLAY_SECTION_KINDS,
)
from cleave.viz.tuning_view_state import TrackBlock
from tests.support.viz import (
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
    assert rows[stem - 3].descriptor.kind is RowKind.TRACK_LOCKED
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


def test_effects_page_holds_mixer_note_then_effects() -> None:
    assert _page_kinds(layer_page_node_id("layer_1", "effects")) == [
        RowKind.PAGE_GENERAL_HEADER,
        RowKind.TRACK_MIXER_NOTE,
        RowKind.TRACK_CLEAVE_EFFECTS_HEADER,
    ] + [RowKind.TRACK_EFFECT] * len(effect_roster("drums"))
    state = minimal_view_state(tracks={"layer_1": _track_block()})
    rows = build_inspector_rows(state, layer_page_node_id("layer_1", "effects"))
    assert rows[2].divider
    assert rows[3].is_heading
    assert rows[4].descriptor.kind is RowKind.TRACK_EFFECT
    assert rows[4].descriptor.slot == "layer_1"
    assert rows[4].depth == 1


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


def test_overlay_section_kinds_from_tree() -> None:
    assert RowKind.OVERLAYS_HEADER in OVERLAY_SECTION_KINDS
    assert RowKind.OVERLAY_CARD_TITLE_FONT in OVERLAY_SECTION_KINDS
    assert RowKind.OVERLAY_CARD_TITLE_TEXT in OVERLAY_SECTION_KINDS
    assert RowKind.OVERLAY_CARD_TITLE_COLOUR in OVERLAY_SECTION_KINDS
    assert RowKind.OVERLAY_CARD_TITLE_BACKGROUND_COLOUR in (
        OVERLAY_SECTION_KINDS
    )
    assert RowKind.OVERLAY_CARD_BODY_FONT in OVERLAY_SECTION_KINDS
    assert RowKind.OVERLAY_CARD_BODY_TEXT in OVERLAY_SECTION_KINDS
    assert RowKind.OVERLAY_CARD_BODY_COLOUR in OVERLAY_SECTION_KINDS
    assert RowKind.OVERLAY_CARD_BODY_BACKGROUND_COLOUR in (
        OVERLAY_SECTION_KINDS
    )
    assert RowKind.OVERLAY_CARD_BACKGROUND_COLOUR in OVERLAY_SECTION_KINDS
    assert RowKind.OVERLAY_CARD_WRAP_WIDTH in OVERLAY_SECTION_KINDS
    assert RowKind.OVERLAY_CARD_BACKGROUND_PADDING in OVERLAY_SECTION_KINDS
    assert RowKind.OVERLAY_CARD_BORDER_COLOUR in OVERLAY_SECTION_KINDS


def test_overlay_title_colour_follows_title_text() -> None:
    title_section = next(
        node.subsection
        for node in OVERLAY_OPENING_CARD_SECTION.children
        if node.subsection is not None
        and node.subsection.header_kind == RowKind.OVERLAY_CARD_TITLE_HEADER
    )
    assert title_section.children[0].leaf_kind == RowKind.OVERLAY_CARD_TITLE_TEXT
    assert title_section.children[1].leaf_kind == (
        RowKind.OVERLAY_CARD_TITLE_COLOUR
    )
    assert title_section.children[2].leaf_kind == (
        RowKind.OVERLAY_CARD_TITLE_BACKGROUND_COLOUR
    )


def test_overlay_body_colour_follows_body_text() -> None:
    body_section = next(
        node.subsection
        for node in OVERLAY_OPENING_CARD_SECTION.children
        if node.subsection is not None
        and node.subsection.header_kind == RowKind.OVERLAY_CARD_BODY_HEADER
    )
    assert body_section.children[0].leaf_kind == RowKind.OVERLAY_CARD_BODY_TEXT
    assert body_section.children[1].leaf_kind == RowKind.OVERLAY_CARD_BODY_COLOUR
    assert body_section.children[2].leaf_kind == (
        RowKind.OVERLAY_CARD_BODY_BACKGROUND_COLOUR
    )


def test_overlay_card_page_order() -> None:
    children = OVERLAY_OPENING_CARD_SECTION.children
    blocks = {
        child.subsection.header_kind: [
            node.leaf_kind for node in child.subsection.children
        ]
        for child in children
        if child.subsection is not None
    }
    assert list(blocks) == [
        RowKind.PAGE_GENERAL_HEADER,
        RowKind.OVERLAY_CARD_PLACEMENT_HEADER,
        RowKind.OVERLAY_CARD_ANIMATION_HEADER,
        RowKind.OVERLAY_CARD_TITLE_HEADER,
        RowKind.OVERLAY_CARD_BODY_HEADER,
        RowKind.OVERLAY_CARD_BACKGROUND_HEADER,
        RowKind.OVERLAY_CARD_BORDER_HEADER,
    ]
    assert blocks[RowKind.PAGE_GENERAL_HEADER] == [
        RowKind.OVERLAY_CARD_ENABLED,
    ]
    assert blocks[RowKind.OVERLAY_CARD_PLACEMENT_HEADER] == [
        RowKind.OVERLAY_CARD_ANCHOR,
        RowKind.OVERLAY_CARD_X,
        RowKind.OVERLAY_CARD_Y,
        RowKind.OVERLAY_CARD_SCALE,
        RowKind.OVERLAY_CARD_WRAP,
        None,  # The wrap width, while wrap is on.
    ]
    assert blocks[RowKind.OVERLAY_CARD_BACKGROUND_HEADER] == [
        RowKind.OVERLAY_CARD_BACKGROUND_COLOUR,
        RowKind.OVERLAY_CARD_OPACITY,
        RowKind.OVERLAY_CARD_BACKGROUND_PADDING,
    ]
    assert blocks[RowKind.OVERLAY_CARD_BORDER_HEADER] == [
        RowKind.OVERLAY_CARD_BORDER_WIDTH,
        RowKind.OVERLAY_CARD_BORDER_COLOUR,
    ]
    spots = [child.commands for child in children if child.subsection is None]
    assert spots == [
        ("overlay.place_top_left", "overlay.place_top", "overlay.place_top_right"),
        ("overlay.place_left", "overlay.place_centre", "overlay.place_right"),
        ("overlay.place_bottom_left", "overlay.place_bottom", "overlay.place_bottom_right"),
    ]


def test_overlay_body_text_is_first_body_child() -> None:
    body_section = next(
        node.subsection
        for node in OVERLAY_OPENING_CARD_SECTION.children
        if node.subsection is not None
        and node.subsection.header_kind == RowKind.OVERLAY_CARD_BODY_HEADER
    )
    assert body_section.children[0].leaf_kind == RowKind.OVERLAY_CARD_BODY_TEXT


