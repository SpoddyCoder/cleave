"""Inspector row model: page rows, headings, and conditional rows."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace

import pytest

from cleave.effects.registry import effect_roster
from cleave.preset_library import LibraryOverview
from cleave.viz.focus_nav import MainFocus
from cleave.viz.inspector import build_inspector_rows
from cleave.timeline import TimelineClip
from cleave.viz.clip_presets import ClipPresetView
from cleave.viz.preset_schedule import PROJECTM_LABEL, ClipPresetRow
from cleave.viz.navigator import (
    LAYER_PAGE_MILKDROP_PRESET,
    TEXT_PAGE_ANIMATION,
    TEXT_PAGE_PLACEMENT,
    layer_node_id,
    layer_page_node_id,
    text_page_node_id,
    timeline_row_node_id,
)
from cleave.viz.on_screen import NO_MORE_CLIPS, ON_SCREEN, OnScreen
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_present_renderers import inspector_field_colors
from cleave.viz import row_sections
from cleave.viz.row_sections import SECTION_SWITCH_KINDS, SectionDef, SectionNode
from cleave.viz.row_spec import format_row_value, row_available, row_label, row_spec
from cleave.viz.row_specs.timeline import selected_clip_span
from cleave.viz.theme import palette
from cleave.viz.session import TuningSession
from cleave.viz.tuning_view_state import (
    SettingsBlock,
    TextLayersBlock,
    TimelineBlock,
    TuningViewState,
)
from tests.support.config import TEST_LAYER_STEMS
from tests.support.text_cards import (
    CARD_1,
    CARD_2,
    add_cards,
    put_text_layers,
    text_clip,
    text_layer,
    text_page_ids,
)
from tests.support.viz import make_controls, make_track_block


def _view_state() -> TuningViewState:
    session = TuningSession(layer_order=[])
    add_cards(session)
    return TuningViewState(
        layer_z_order=(),
        tracks={},
        text=TextLayersBlock.from_session(session, 100.0, 0.0),
        paused=False,
        position_sec=0.0,
        focus_cursor=MainFocus(RowDescriptor(RowKind.POST_FX_HEADER)),
        moving_row=None,
    )


def _kinds(rows: tuple) -> list[RowKind]:
    return [
        row.descriptor.kind
        for row in rows
        if row.descriptor is not None and not row.is_heading
    ]


def _headings(rows: tuple) -> list[RowKind]:
    return [row.descriptor.kind for row in rows if row.is_heading]


def _layer_view(
    slots: tuple[str, ...],
    *,
    editor_mode: str = "visualizer",
    trigger: str = "off",
    preset_list: list[str] | None = None,
) -> TuningViewState:
    tracks = {
        slot: make_track_block(
            stem=TEST_LAYER_STEMS.get(slot, "drums"),
            preset_switching_trigger=trigger,
            preset_list=list(preset_list or []),
        )
        for slot in slots
    }
    return TuningViewState(
        layer_z_order=slots,
        tracks=tracks,
        paused=False,
        position_sec=0.0,
        focus_cursor=MainFocus(RowDescriptor(RowKind.TRACK_HEADER, slot=slots[0])),
        moving_row=None,
        settings=SettingsBlock(editor_mode=editor_mode),
    )


@pytest.mark.parametrize(
    "node_id",
    ("settings", "project", "render", "unknown"),
)
def test_parents_and_unknown_ids_have_no_rows(node_id: str) -> None:
    assert build_inspector_rows(_view_state(), node_id) == ()


@pytest.mark.parametrize(
    ("node_id", "kinds"),
    (
        ("post_fx", (RowKind.POST_FX_LOCKED,)),
        (
            "timeline",
            (
                RowKind.TIMELINE_LOCKED,
                RowKind.TIMELINE_PRESET_NAMES,
                RowKind.TIMELINE_STEM_SENSITIVITY,
                RowKind.TIMELINE_STEM_SNAP,
                RowKind.TIMELINE_STEM_HOLD_BARS,
            ),
        ),
    ),
)
def test_root_pages_list_their_own_rows(
    node_id: str, kinds: tuple[RowKind, ...]
) -> None:
    rows = build_inspector_rows(_view_state(), node_id)
    stems = [RowKind.TIMELINE_STEM_HEADER] if node_id == "timeline" else []
    assert _headings(rows) == [RowKind.PAGE_GENERAL_HEADER, *stems]
    fields = tuple(
        row
        for row in rows
        if not (row.command_ids or row.divider or row.is_heading)
    )
    assert tuple(row.descriptor.kind for row in fields) == kinds
    assert all(row.navigable for row in rows if not (row.divider or row.is_heading))


def test_layer_page_opens_with_its_switches() -> None:
    state = _layer_view(("layer_1",))
    slot = "layer_1"
    rows = build_inspector_rows(state, layer_node_id(slot))
    assert tuple(row.descriptor for row in rows[:4]) == (
        RowDescriptor(RowKind.PAGE_GENERAL_HEADER, slot=slot),
        RowDescriptor(RowKind.TRACK_ENABLED, slot=slot),
        RowDescriptor(RowKind.TRACK_SOLO, slot=slot),
        RowDescriptor(RowKind.TRACK_LOCKED, slot=slot),
    )
    for page in ("milkdrop_preset", "effects"):
        kinds = {
            row.descriptor.kind
            for row in build_inspector_rows(state, layer_page_node_id(slot, page))
            if row.descriptor is not None
        }
        assert not kinds & SECTION_SWITCH_KINDS


@pytest.mark.parametrize("card", (CARD_1, CARD_2))
def test_card_pages_open_with_their_own_switch_and_lock(card: str) -> None:
    clips, *rows = build_inspector_rows(_view_state(), f"layers.{card}")
    # In the title, above the tabs.
    assert clips.buttons
    assert rows[0].descriptor == RowDescriptor(RowKind.PAGE_GENERAL_HEADER, text_layer=card)
    assert rows[1].descriptor == RowDescriptor(RowKind.TEXT_LAYER_ENABLED, text_layer=card)
    switches = [
        row
        for row in rows
        if row.descriptor is not None
        and row.descriptor.kind in SECTION_SWITCH_KINDS
    ]
    assert rows[2].descriptor == RowDescriptor(RowKind.TEXT_LAYER_LOCKED, text_layer=card)
    assert rows[3].descriptor == RowDescriptor(RowKind.TEXT_LAYER_HOLD, text_layer=card)
    assert switches == list(rows[1:4])


def test_split_screen_settings_stay_dimmed_while_it_is_off() -> None:
    state = _view_state()
    for page in ("split_screen", "split_screen.animation"):
        state.layout.mode = "split"
        rows = build_inspector_rows(state, page)
        settings = [
            row.descriptor
            for row in rows
            if row.navigable and row.descriptor.kind not in SECTION_SWITCH_KINDS
        ]
        assert settings
        for mode, colour in (("split", palette().value), ("stack", palette().disabled)):
            state.layout.mode = mode
            assert build_inspector_rows(state, page) == rows
            for desc in settings:
                assert inspector_field_colors(state, desc)[1] == colour


def test_washout_guards_page_says_why_while_they_have_nothing_to_guard() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    controls.session.layout.mode = "split"
    state = controls.build_view_state(paused=True)
    rows = build_inspector_rows(state, "mixer.washout_guards")
    assert [row.descriptor.kind for row in rows] == [RowKind.WASHOUT_GUARDS_NOTICE]
    assert not rows[0].navigable
    controls.session.layers["layer_1"].in_split = False
    state = controls.build_view_state(paused=True)
    kinds = _kinds(build_inspector_rows(state, "mixer.washout_guards"))
    assert RowKind.WASHOUT_GUARDS_NOTICE not in kinds
    assert kinds[0] is RowKind.WASHOUT_GUARDS_ENABLED


@pytest.mark.parametrize("follows", (True, False))
def test_stem_rows_dim_with_a_reason_while_no_row_follows(follows: bool) -> None:
    state = _view_state()
    state.timeline.any_row_follows = follows
    rows = build_inspector_rows(state, "timeline")
    stem_rows = [
        row.descriptor
        for row in rows
        if row.descriptor is not None
        and row.descriptor.kind
        in (
            RowKind.TIMELINE_STEM_SENSITIVITY,
            RowKind.TIMELINE_STEM_SNAP,
            RowKind.TIMELINE_STEM_HOLD_BARS,
        )
    ]
    assert len(stem_rows) == 3
    for desc in stem_rows:
        assert row_available(state, desc) is follows
        assert row_spec(desc.kind).tooltip(state, desc) == (
            "" if follows else "No visualizer follows its stem"
        )


@pytest.mark.parametrize(
    ("snap", "has_bars", "hold"),
    (
        ("bar", True, RowKind.TIMELINE_STEM_HOLD_BARS),
        ("any", True, RowKind.TIMELINE_STEM_HOLD_SEC),
        ("bar", False, RowKind.TIMELINE_STEM_HOLD_SEC),
        ("marker", True, None),
    ),
)
def test_change_on_picks_the_hold_row(
    snap: str, has_bars: bool, hold: RowKind | None
) -> None:
    state = _view_state()
    state.timeline.stem_snap = snap
    state.timeline.has_bars = has_bars
    kinds = _kinds(build_inspector_rows(state, "timeline"))
    holds = [
        kind
        for kind in kinds
        if kind in (RowKind.TIMELINE_STEM_HOLD_BARS, RowKind.TIMELINE_STEM_HOLD_SEC)
    ]
    assert holds == ([] if hold is None else [hold])
    if hold is not None:
        assert kinds.index(hold) == kinds.index(RowKind.TIMELINE_STEM_SNAP) + 1


def test_split_screen_pages_hold_every_split_setting() -> None:
    state = _view_state()
    state.layout.mode = "split"
    state.layout.pattern = "plasma"
    assert _kinds(build_inspector_rows(state, "split_screen")) == [
        RowKind.SPLIT_SCREEN_ENABLED,
        RowKind.SPLIT_SCREEN_LOCKED,
        RowKind.LAYOUT_PATTERN,
        RowKind.LAYOUT_DENSITY,
        RowKind.LAYOUT_INVERT,
        RowKind.LAYOUT_SEED,
        RowKind.LAYOUT_FEATHER,
    ]
    assert _kinds(build_inspector_rows(state, "split_screen.animation")) == [
        RowKind.LAYOUT_TRANSITION_UNIT,
        RowKind.LAYOUT_TRANSITION,
    ]


@pytest.mark.parametrize(
    "node_id",
    ("post_fx.fade", "timeline.song_markers"),
)
def test_child_pages_omit_the_root_switches(node_id: str) -> None:
    kinds = {
        row.descriptor.kind
        for row in build_inspector_rows(_view_state(), node_id)
        if row.descriptor is not None
    }
    assert not kinds & SECTION_SWITCH_KINDS


def _page_layout(node_id: str) -> list[object]:
    return [
        "divider"
        if row.divider
        else (
            row.descriptor.kind if row.is_heading or not row.command_ids else None,
            row.command_ids,
        )
        for row in build_inspector_rows(_view_state(), node_id)
    ]


def test_settings_general_page_groups_rendering_and_startup() -> None:
    assert _page_layout("settings.general") == [
        (RowKind.SETTINGS_GENERAL_RENDERING_HEADER, ()),
        (RowKind.SETTINGS_GENERAL_HIGH_PRECISION, ()),
        (RowKind.SETTINGS_GENERAL_SHOW_FPS, ()),
        "divider",
        (RowKind.SETTINGS_GENERAL_STARTUP_HEADER, ()),
        (RowKind.SETTINGS_GENERAL_ANIMATED_SPLASH, ()),
        (RowKind.SETTINGS_GENERAL_SPLASH_PRESET, ()),
        (RowKind.SETTINGS_GENERAL_CHECK_FOR_UPDATES, ()),
    ]


def test_settings_ui_page_keeps_the_theme_buttons_under_theme() -> None:
    assert _page_layout("settings.ui") == [
        (RowKind.SETTINGS_UI_APPEARANCE_HEADER, ()),
        (RowKind.SETTINGS_UI_SCALE, ()),
        (RowKind.SETTINGS_UI_THEME, ()),
        (None, ("settings.open_themes_folder", "settings.reload_themes")),
        "divider",
        (RowKind.SETTINGS_UI_PANELS_HEADER, ()),
        (RowKind.SETTINGS_NAVIGATOR_SECTIONS, ()),
        (RowKind.SETTINGS_NAVIGATOR_EXPAND_CLICK, ()),
        (RowKind.SETTINGS_NAVIGATOR_SIDE, ()),
        (RowKind.SETTINGS_HELP_SIDE, ()),
        "divider",
        (RowKind.SETTINGS_UI_MESSAGES_HEADER, ()),
        (RowKind.SETTINGS_UI_NOTIFICATION_DISPLAY, ()),
        (RowKind.SETTINGS_UI_HIGHLIGHT_NEW_PAGE, ()),
        (RowKind.SETTINGS_UI_SHOW_TOOLTIPS, ()),
    ]


def test_settings_latency_page_parts_each_latency_and_its_button() -> None:
    assert _page_layout("settings.latency") == [
        (RowKind.SETTINGS_LATENCY_TIMING_HEADER, ()),
        (RowKind.SETTINGS_AUDIO_LATENCY_MS, ()),
        (None, ("settings.measure_latency",)),
        "divider",
        (RowKind.SETTINGS_TAP_LATENCY_MS, ()),
        (None, ("settings.calibrate_tap_timing",)),
    ]


def test_divider_inside_a_group_takes_the_group_indent() -> None:
    inside = build_inspector_rows(_view_state(), "settings.latency")
    between = build_inspector_rows(_view_state(), "settings.general")
    assert [row.depth for row in inside if row.divider] == [1]
    assert [row.depth for row in between if row.divider] == [0]


def test_presets_library_page_heads_each_block_with_its_count() -> None:
    assert _page_layout("presets.library") == [
        (RowKind.PRESETS_LIBRARY_PRESETS_HEADER, ()),
        (RowKind.PRESETS_LIBRARY_FAVOURITES, ()),
        "divider",
        (RowKind.PRESETS_LIBRARY_TAGGED_HEADER, ()),
        (None, ("presets.import_favourites", "presets.reset_favourites")),
        "divider",
        (RowKind.PRESETS_BLACKLISTED_HEADER, ()),
        (RowKind.PRESETS_BLACKLISTED_MANUAL, ()),
        (RowKind.PRESETS_BLACKLISTED_LOAD_ERROR, ()),
        (RowKind.PRESETS_BLACKLISTED_SHADER_ERROR, ()),
        (RowKind.PRESETS_BLACKLISTED_MISSING_TEXTURE, ()),
        (RowKind.PRESETS_BLACKLISTED_COMPILE_ERROR, ()),
        (RowKind.PRESETS_BLACKLISTED_TOO_DARK, ()),
        (RowKind.PRESETS_BLACKLISTED_WHITEOUT, ()),
        (RowKind.PRESETS_BLACKLISTED_FADED, ()),
        (
            None,
            ("presets.import_blacklists", "presets.reset_blacklists"),
        ),
    ]


def test_presets_library_page_lists_each_tag_under_tagged() -> None:
    state = replace(
        _view_state(),
        preset_library=LibraryOverview(tagged=3, tags={"chill": 2, "dark": 2}),
    )
    rows = build_inspector_rows(state, "presets.library")
    tags = [
        row
        for row in rows
        if row.descriptor and row.descriptor.kind is RowKind.PRESETS_LIBRARY_TAG
    ]
    assert [row.descriptor.tag for row in tags] == ["chill", "dark"]
    assert all(row.navigable and row.depth == 1 for row in tags)
    heading = rows[rows.index(tags[0]) - 1]
    assert heading.descriptor.kind is RowKind.PRESETS_LIBRARY_TAGGED_HEADER
    buttons = rows[rows.index(tags[-1]) + 1]
    assert buttons.command_ids == (
        "presets.import_favourites",
        "presets.reset_favourites",
    )


def _button_rows(section: SectionDef) -> Iterator[SectionNode]:
    pending = list(section.children)
    while pending:
        node = pending.pop()
        if node.commands:
            yield node
        elif node.subsection is not None:
            pending.extend(node.subsection.children)
        elif node.conditional is not None:
            pending.extend(node.conditional.children)


def test_every_reset_beside_another_button_sits_flush_right() -> None:
    sections = [v for v in vars(row_sections).values() if isinstance(v, SectionDef)]
    rows = {node for section in sections for node in _button_rows(section)}
    shared = {
        node.commands
        for node in rows
        if len(node.commands) > 1
        and any(
            ".reset" in command_id or command_id == "timeline.row.clear"
            for command_id in node.commands
        )
    }
    assert shared == {
        ("presets.import_favourites", "presets.reset_favourites"),
        ("presets.import_blacklists", "presets.reset_blacklists"),
        ("presets.screen", "presets.reset_screening"),
        ("timeline.row.follow", "timeline.row.whole_song", "timeline.row.clear"),
    }
    assert {node.commands for node in rows if node.last_right} == shared
    built = [
        row
        for page in ("presets.library", "presets.screening")
        for row in build_inspector_rows(_view_state(), page)
        if len(row.command_ids) > 1
    ]
    assert len(built) == 3 and all(row.last_right for row in built)


def test_presets_screening_page_groups_as_you_go_switches_and_thresholds() -> None:
    assert _page_layout("presets.screening") == [
        (None, ("presets.screen", "presets.reset_screening")),
        "divider",
        (RowKind.PRESETS_SCREEN_ERRORS_HEADER, ()),
        (RowKind.PRESETS_VET_LOAD_ERRORS, ()),
        (RowKind.PRESETS_VET_SHADER_ERRORS, ()),
        (RowKind.PRESETS_VET_MISSING_TEXTURES, ()),
        (RowKind.PRESETS_VET_COMPILE_ERRORS, ()),
        "divider",
        (RowKind.PRESETS_SCREEN_VISUALS_HEADER, ()),
        (RowKind.PRESETS_VET_TOO_DARK, ()),
        (RowKind.PRESETS_VET_WHITEOUT, ()),
        (RowKind.PRESETS_VET_FADED, ()),
        "divider",
        (RowKind.PRESETS_TOO_DARK_HEADER, ()),
        (RowKind.PRESETS_DARK_LEVEL, ()),
        (RowKind.PRESETS_DARK_THRESHOLD, ()),
        "divider",
        (RowKind.PRESETS_WHITEOUT_HEADER, ()),
        (RowKind.PRESETS_WHITEOUT_THRESHOLD, ()),
        (RowKind.PRESETS_WHITEOUT_DURATION, ()),
        "divider",
        (RowKind.PRESETS_FADED_HEADER, ()),
        (RowKind.PRESETS_FADED_BRIGHTNESS, ()),
        (RowKind.PRESETS_FADED_CONTRAST, ()),
        (RowKind.PRESETS_FADED_THRESHOLD, ()),
    ]


def test_dev_tools_page_groups_diagnostics_and_testing() -> None:
    rows = build_inspector_rows(_view_state(), "settings.dev_tools")
    layout = [
        "divider"
        if row.divider
        else (
            row.descriptor.kind if row.is_heading or not row.command_ids else None,
            row.command_ids,
            row.depth,
        )
        for row in rows
    ]
    assert layout == [
        (RowKind.SETTINGS_DEV_TOOLS_DIAGNOSTICS_HEADER, (), 0),
        (RowKind.SETTINGS_DEV_TOOLS_FRAME_TIMER, (), 1),
        (RowKind.SETTINGS_DEV_TOOLS_CRASH_LOG, (), 1),
        (None, ("settings.open_crash_log_folder",), 1),
        "divider",
        (RowKind.SETTINGS_DEV_TOOLS_TESTING_HEADER, (), 0),
        (RowKind.SETTINGS_DEV_TOOLS_HOLD_SPLASH, (), 1),
        (RowKind.SETTINGS_DEV_TOOLS_SIMULATED_SCREEN, (), 1),
        "divider",
        (None, ("settings.reset_fresh_install",), 0),
    ]


def test_project_pages() -> None:
    state = _view_state()
    assert build_inspector_rows(state, "project.compositor") == ()
    assert build_inspector_rows(state, "project.resolution") == ()
    assert build_inspector_rows(state, "project.projectm") == ()
    rows = build_inspector_rows(state, "project.settings")
    assert _kinds(rows) == [
        RowKind.PROJECT_RESOLUTION_WIDTH,
        RowKind.PROJECT_RESOLUTION_HEIGHT,
        RowKind.PROJECT_RENDER_FPS,
        RowKind.PROJECT_RENDER_QUALITY,
        RowKind.PROJECT_RENDER_FORMAT,
        RowKind.PROJECT_AUDIO_GAIN_FULL_MIX,
        RowKind.PROJECT_AUDIO_GAIN_STEMS,
    ]
    assert [
        row.descriptor.kind
        for row in rows
        if row.descriptor is not None and row.is_heading
    ] == [
        RowKind.PROJECT_RESOLUTION_HEADER,
        RowKind.PROJECT_RENDER_HEADER,
        RowKind.PROJECT_AUDIO_GAIN_HEADER,
    ]
    render_button = next(
        index for index, row in enumerate(rows) if row.command_ids == ("project.render",)
    )
    assert rows[render_button - 1].descriptor.kind is RowKind.PROJECT_RENDER_FORMAT
    assert rows[render_button].depth == rows[render_button - 1].depth


def test_layout_stack_page_holds_the_stack_guards() -> None:
    state = _view_state()
    assert _kinds(build_inspector_rows(state, "mixer.washout_guards")) == [
        RowKind.WASHOUT_GUARDS_ENABLED,
        RowKind.STACK_LIMITER_ENABLED,
        RowKind.STACK_LIMITER_THRESHOLD,
        RowKind.STACK_LIMITER_RATIO,
        RowKind.STACK_LIMITER_RELEASE,
        RowKind.STACK_HIGHLIGHT_ROLLOFF_ENABLED,
        RowKind.STACK_HIGHLIGHT_ROLLOFF_MODE,
        RowKind.STACK_HIGHLIGHT_ROLLOFF_CURVE,
        RowKind.STACK_HIGHLIGHT_ROLLOFF_THRESHOLD,
        RowKind.STACK_HIGHLIGHT_ROLLOFF_CEILING,
        RowKind.STACK_HIGHLIGHT_ROLLOFF_STRENGTH,
        RowKind.STACK_HIGHLIGHT_ROLLOFF_SOFTNESS,
        RowKind.STACK_CHROMA_BOOST_ENABLED,
    ]


def test_page_header_is_never_a_row() -> None:
    state = _layer_view(("layer_1",))
    for node_id, header in (
        ("settings.general", RowKind.SETTINGS_GENERAL_HEADER),
        ("settings.ui", RowKind.SETTINGS_UI_HEADER),
        ("post_fx.fade", RowKind.POST_FX_FADE_HEADER),
        ("split_screen", RowKind.SPLIT_SCREEN_PAGE_HEADER),
        (f"layers.{CARD_1}", RowKind.TEXT_LAYER_HEADER),
        (f"layers.{CARD_1}:style", RowKind.TEXT_LAYER_STYLE_HEADER),
        (f"layers.{CARD_1}:placement", RowKind.TEXT_LAYER_PLACEMENT_HEADER),
        (f"layers.{CARD_1}:animation", RowKind.TEXT_LAYER_ANIMATION_HEADER),
        (layer_node_id("layer_1"), RowKind.TRACK_HEADER),
    ):
        assert header not in _kinds(build_inspector_rows(state, node_id))


def test_headings_are_static_and_show_their_rows() -> None:
    state = _view_state()
    rows = build_inspector_rows(state, "post_fx.fade")

    assert _headings(rows) == [
        RowKind.PAGE_GENERAL_HEADER,
        RowKind.POST_FX_FADE_IN_HEADER,
        RowKind.POST_FX_FADE_OUT_HEADER,
    ]
    assert all(not row.navigable for row in rows if row.is_heading)
    assert all(row.depth == 0 for row in rows if row.is_heading)
    assert rows[1].descriptor.kind == RowKind.POST_FX_FADE_ENABLED
    assert all(
        row.depth == 1 for row in rows if not row.is_heading and not row.divider
    )
    assert RowKind.POST_FX_FADE_IN_START in _kinds(rows)
    assert RowKind.POST_FX_FADE_OUT_TYPE in _kinds(rows)


@pytest.mark.parametrize(
    "node_id",
    [
        "presets.screening",
        "settings.dev_tools",
        "post_fx.fade",
        *text_page_ids(CARD_1),
        *text_page_ids(CARD_2),
    ],
)
def test_every_heading_after_other_rows_sits_under_a_divider(node_id: str) -> None:
    # The clip buttons are in the title, not among the rows.
    rows = [row for row in build_inspector_rows(_view_state(), node_id) if not row.buttons]
    for index, row in enumerate(rows):
        if row.is_heading and index > 0:
            # A subsection nested in another is set off by its indent alone.
            nested = row.depth > 0
            assert rows[index - 1].divider is not nested, (node_id, row.descriptor)
    assert not any(a.divider and b.divider for a, b in zip(rows, rows[1:]))


def test_text_pages_have_headings_and_text_identity() -> None:
    state = _view_state()
    pages = [build_inspector_rows(state, page) for page in text_page_ids(CARD_1)]

    assert [_headings(rows) for rows in pages] == [
        [RowKind.PAGE_GENERAL_HEADER, RowKind.TEXT_LAYER_CLIPS_HEADER],
        [
            RowKind.TEXT_LAYER_TITLE_HEADER,
            RowKind.TEXT_LAYER_BODY_HEADER,
            RowKind.TEXT_LAYER_BACKGROUND_HEADER,
            RowKind.TEXT_LAYER_BORDER_HEADER,
        ],
        [
            RowKind.TEXT_LAYER_PLACEMENT_BOX_HEADER,
            RowKind.TEXT_LAYER_WRAP_HEADER,
        ],
        [RowKind.TEXT_LAYER_TRANSITION_HEADER, RowKind.TEXT_LAYER_SPEED_HEADER],
    ]
    for key in (CARD_1, CARD_2):
        for page in text_page_ids(key):
            for row in build_inspector_rows(state, page):
                assert row.descriptor is None or row.descriptor.text_layer == key


def test_conditional_rows_follow_predicates() -> None:
    state = _view_state()
    state.layout.mode = "split"
    assert state.layout.pattern != "plasma"
    assert RowKind.LAYOUT_SEED not in _kinds(
        build_inspector_rows(state, "split_screen")
    )
    state.layout.pattern = "plasma"
    assert RowKind.LAYOUT_SEED in _kinds(
        build_inspector_rows(state, "split_screen")
    )

    card = _kinds(
        build_inspector_rows(state, text_page_node_id(CARD_1, TEXT_PAGE_ANIMATION))
    )
    assert state.text.text_layer(CARD_1).runtime.animation.type == "cascade"
    assert RowKind.TEXT_LAYER_ANIMATION_TYPE in card
    assert RowKind.TEXT_LAYER_ANIMATION_SLIDE_DIRECTION in card
    session = TuningSession(layer_order=[])
    put_text_layers(session, [text_layer(text_clip(0.0, 1.0, "hi"))])
    state.text = TextLayersBlock.from_session(session, 100.0, 0.0)
    fades = _kinds(build_inspector_rows(state, "layers.text_layer:text_1:animation"))
    assert RowKind.TEXT_LAYER_ANIMATION_TYPE in fades
    assert RowKind.TEXT_LAYER_ANIMATION_SLIDE_DIRECTION not in fades

    def chroma_rows() -> list[RowKind]:
        return [
            kind
            for kind in _kinds(build_inspector_rows(state, "mixer.washout_guards"))
            if kind.name.startswith("STACK_CHROMA_BOOST_")
        ]

    assert state.layout.chroma_boost.enabled is False
    assert chroma_rows() == [RowKind.STACK_CHROMA_BOOST_ENABLED]
    state.layout.chroma_boost.enabled = True
    assert chroma_rows() == [
        RowKind.STACK_CHROMA_BOOST_ENABLED,
        RowKind.STACK_CHROMA_BOOST_MODE,
        RowKind.STACK_CHROMA_BOOST_VARIANT,
        RowKind.STACK_CHROMA_BOOST_AMOUNT,
    ]


def test_beat_bar_grid_page() -> None:
    rows = build_inspector_rows(_view_state(), "timeline.grid")
    assert _kinds(rows) == [
        RowKind.TIMELINE_BAR_GRID,
        RowKind.TIMELINE_PLACEMENT_SNAP,
        RowKind.TIMELINE_MARKER_SNAP,
        RowKind.TIMELINE_MARKERS_MOVE_CLIPS,
        RowKind.TIMELINE_BAR_PHASE,
        RowKind.TIMELINE_BAR_PHASE_MOVES,
        RowKind.TIMELINE_BAR_PHASE_OFF_GRID,
    ]
    assert rows[-1].command_ids == (
        "timeline.snap_clips",
        "timeline.snap_song_markers",
    )


def test_timeline_page_ends_with_generate_and_reset() -> None:
    rows = build_inspector_rows(_view_state(), "timeline")
    assert rows[-1].command_ids == ("timeline.generate", "timeline.fill_all_rows")
    assert all(not row.command_ids for row in rows[:-1])


def test_visualizer_cuts_page_ends_with_set_visualizer_cuts() -> None:
    rows = build_inspector_rows(_view_state(), "timeline.visualizer_cuts")
    assert rows[-1].command_ids == ("timeline.set_visualizer_cuts",)


def test_visualizer_cuts_page_follows_enabled_flags() -> None:
    state = _view_state()
    state.timeline.hard_cut_fades.enabled = False
    assert _kinds(build_inspector_rows(state, "timeline.visualizer_cuts")) == [
        RowKind.TIMELINE_HARD_CUTS,
        RowKind.TIMELINE_SOFT_CUTS,
        RowKind.TIMELINE_GLIDE_UNIT,
        RowKind.TIMELINE_GLIDE,
    ]
    state.timeline.hard_cut_fades.enabled = True
    state.timeline.soft_cut_fades.enabled = True
    kinds = _kinds(build_inspector_rows(state, "timeline.visualizer_cuts"))
    hard_idx = kinds.index(RowKind.TIMELINE_HARD_CUTS)
    assert kinds[hard_idx : hard_idx + 5] == [
        RowKind.TIMELINE_HARD_CUTS,
        RowKind.TIMELINE_HARD_CUT_FADE_UNIT,
        RowKind.TIMELINE_HARD_CUT_FADE_IN,
        RowKind.TIMELINE_HARD_CUT_FADE_OUT,
        RowKind.TIMELINE_HARD_CUT_CROSSFADE,
    ]
    soft_idx = kinds.index(RowKind.TIMELINE_SOFT_CUTS)
    assert kinds[soft_idx : soft_idx + 5] == [
        RowKind.TIMELINE_SOFT_CUTS,
        RowKind.TIMELINE_SOFT_CUT_FADE_UNIT,
        RowKind.TIMELINE_SOFT_CUT_FADE_IN,
        RowKind.TIMELINE_SOFT_CUT_FADE_OUT,
        RowKind.TIMELINE_SOFT_CUT_CROSSFADE,
    ]


def test_song_markers_page_is_marker_rows_then_snap() -> None:
    state = _view_state()
    state.timeline.song_marker_times = (1.0, 4.0, 9.0)
    rows = build_inspector_rows(state, "timeline.song_markers")
    kinds = _kinds(rows)

    assert rows[-2].divider
    assert rows[-1].command_ids == ("timeline.snap_to_markers",)
    rows = rows[:-2]
    assert all(not row.command_ids and not row.divider for row in rows)
    markers = [
        row.descriptor
        for row in rows
        if row.descriptor.kind is RowKind.SONG_MARKER_ITEM
    ]
    assert [desc.marker_index for desc in markers] == [0, 1, 2]
    assert all(row.depth == 0 for row in rows)


def test_locked_blocks_still_build() -> None:
    state = _view_state()
    block = state.text.text_layers[CARD_1]
    block.layer = replace(block.layer, locked=True)
    state.post_fx.locked = True
    state.layout.mode = "split"
    state.layout.locked = True

    anchor = next(
        row.descriptor
        for row in build_inspector_rows(
            state, text_page_node_id(CARD_1, TEXT_PAGE_PLACEMENT)
        )
        if row.descriptor is not None
        and row.descriptor.kind is RowKind.TEXT_LAYER_SCALE
    )
    assert inspector_field_colors(state, anchor) == (palette().locked, palette().locked)

    fade_start = next(
        row.descriptor
        for row in build_inspector_rows(state, "post_fx.fade")
        if not row.divider and row.descriptor.kind is RowKind.POST_FX_FADE_IN_START
    )
    assert inspector_field_colors(state, fade_start) == (palette().locked, palette().locked)

    density = next(
        row.descriptor
        for row in build_inspector_rows(state, "split_screen")
        if not row.divider and row.descriptor.kind is RowKind.LAYOUT_DENSITY
    )
    assert inspector_field_colors(state, density) == (palette().locked, palette().locked)


def test_layer_page_keeps_direct_rows_and_delete() -> None:
    state = _layer_view(("layer_1",))
    rows = build_inspector_rows(state, layer_node_id("layer_1"))
    assert _kinds(rows) == [
        RowKind.TRACK_ENABLED,
        RowKind.TRACK_SOLO,
        RowKind.TRACK_LOCKED,
        RowKind.TRACK_NAME,
        RowKind.TRACK_ON_SCREEN,
        RowKind.TRACK_POST_FX,
        RowKind.TRACK_STEM,
        RowKind.TRACK_AUDIO_GAIN,
        RowKind.TRACK_MIX_BLEND,
    ]
    assert rows[-1].command_ids == ("layers.delete",)
    assert rows[-1].navigable is True


def test_dynamic_effect_and_preset_rows_keep_slot_identity() -> None:
    state = _layer_view(
        ("layer_1",),
        trigger="timer",
        preset_list=["/tmp/a.milk", "/tmp/b.milk"],
    )
    effects = [
        row.descriptor
        for row in build_inspector_rows(
            state, layer_page_node_id("layer_1", "effects")
        )
        if row.descriptor is not None
        and row.descriptor.kind is RowKind.TRACK_EFFECT
    ]
    roster = effect_roster(state.tracks["layer_1"].runtime.stem)
    assert [(desc.effect_id, desc.driver_slug, desc.slot) for desc in effects] == [
        (item.effect_id, item.driver_slug, "layer_1") for item in roster
    ]

    rows = build_inspector_rows(
        state, layer_page_node_id("layer_1", "preset_list")
    )
    assert _headings(rows) == [
        RowKind.PAGE_GENERAL_HEADER,
        RowKind.TRACK_PRESET_LIST_ENTRIES_HEADER,
    ]
    # General holds the layer's preset directory, then its switching with
    # Populate list under it.
    assert rows[1].descriptor == RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1")
    assert rows[1].navigable
    assert rows[2].descriptor == RowDescriptor(
        RowKind.TRACK_PRESET_SWITCHING_SUMMARY, slot="layer_1"
    )
    assert rows[3].command_ids == ("layers.populate_presets",)
    assert rows[4].divider
    assert rows[5].is_heading
    items = [
        row.descriptor
        for row in rows
        if row.descriptor is not None
        and row.descriptor.kind is RowKind.TRACK_PRESET_LIST_ITEM
    ]
    assert [(desc.slot, desc.preset_index) for desc in items] == [
        ("layer_1", 0),
        ("layer_1", 1),
    ]
    assert all(not row.command_ids for row in rows[4:])


def test_section_lock_inspector_field_colors() -> None:
    state = _layer_view(("layer_1", "layer_2"))
    state.tracks["layer_1"].runtime.locked = True
    state.focus_cursor = MainFocus(
        RowDescriptor(RowKind.MIXER_CHANNEL, slot="layer_1")
    )
    opacity = RowDescriptor(RowKind.MIXER_CHANNEL, slot="layer_1")
    delete = RowDescriptor(RowKind.LAYER_MANAGEMENT_DELETE, slot="layer_1")
    assert inspector_field_colors(state, opacity) == (palette().locked, palette().locked)
    label, value = inspector_field_colors(state, delete)
    assert label == palette().value
    assert value != palette().locked
    rows = build_inspector_rows(state, layer_node_id("layer_1"))
    assert any(row.navigable and "layers.delete" in row.command_ids for row in rows)


def test_layers_root_holds_add_and_curation_omits_it() -> None:
    state = _layer_view(("layer_1", "layer_2"))
    rows = build_inspector_rows(state, "layers")
    assert _kinds(rows) == []
    assert [row.command_ids for row in rows if row.command_ids] == [
        ("layers.add",),
        ("layers.randomize_presets", "layers.mixer"),
    ]
    assert rows[0].navigable is True

    state.settings.editor_mode = "preset_curation"
    curation_rows = build_inspector_rows(state, "layers")
    assert curation_rows == ()
    layer_rows = build_inspector_rows(state, layer_node_id("layer_1"))
    assert [
        "divider" if row.divider else row.descriptor.kind for row in layer_rows
    ] == [
        RowKind.TRACK_PRESET_HEADER,
        RowKind.TRACK_PRESET_DIR,
        RowKind.TRACK_PRESET,
        "divider",
        RowKind.TRACK_AUDIO_HEADER,
        RowKind.TRACK_STEM,
        RowKind.TRACK_AUDIO_GAIN,
        RowKind.TRACK_MIX_BLEND,
    ]


@pytest.mark.parametrize("page", (None, "presets"))
def test_layer_missing_from_view_state_has_no_rows(page: str | None) -> None:
    state = _layer_view(("layer_1",))
    node_id = (
        layer_node_id("layer_6")
        if page is None
        else layer_page_node_id("layer_6", page)
    )
    assert build_inspector_rows(state, node_id) == ()


@pytest.mark.parametrize(
    "node_id",
    (
        "timeline",
        "timeline.grid",
        "timeline.visualizer_cuts",
    ),
)
def test_buttons_sit_at_page_bottom_under_one_divider(node_id: str) -> None:
    state = _layer_view(("layer_1",))
    state.timeline.song_marker_times = (1.0, 4.0)
    rows = build_inspector_rows(state, node_id)
    first_command = next(
        i for i, row in enumerate(rows) if row.command_ids or row.with_commands
    )
    assert rows[first_command - 1].divider
    assert not rows[first_command - 2].divider
    assert all(
        (row.command_ids or row.with_commands) and row.depth == 0
        for row in rows[first_command:]
    )


def test_visualizer_cuts_page_heads_hard_cuts_soft_cuts_and_glide() -> None:
    rows = build_inspector_rows(_view_state(), "timeline.visualizer_cuts")
    assert _headings(rows) == [
        RowKind.TIMELINE_HARD_CUTS_HEADER,
        RowKind.TIMELINE_SOFT_CUTS_HEADER,
        RowKind.TIMELINE_GLIDE_HEADER,
    ]
    for index, row in enumerate(rows):
        if row.is_heading and index:
            assert rows[index - 1].divider


def test_paused_switching_button_moves_below_preset_fields() -> None:
    slot = "layer_1"
    state = _layer_view((slot,), trigger="timer")
    state.tracks[slot].runtime.switching_paused = True
    rows = build_inspector_rows(
        state, layer_page_node_id(slot, LAYER_PAGE_MILKDROP_PRESET)
    )
    assert rows[-1].command_ids == ("layers.resume_switching",)
    assert rows[-2].divider
    assert rows[-1].status == "Previewing presets"



_CLIP_KINDS = [
    RowKind.TIMELINE_CLIP_PRESET,
    RowKind.TIMELINE_CLIP_START,
    RowKind.TIMELINE_CLIP_END,
    RowKind.TIMELINE_CLIP_CUT_IN,
    RowKind.TIMELINE_CLIP_CUT_OUT,
    RowKind.TIMELINE_CLIP_OPACITY,
    RowKind.TIMELINE_CLIP_BLEND,
]


def _clip_rows(state: TuningViewState, slot: str) -> list[InspectorRow]:
    """The strip row page past its first group, which is the row's own."""
    rows = list(build_inspector_rows(state, timeline_row_node_id(slot)))
    assert [row.descriptor and row.descriptor.kind for row in rows[:4]] == [
        RowKind.PAGE_GENERAL_HEADER,
        RowKind.TIMELINE_ROW_ON_SCREEN,
        RowKind.TIMELINE_ROW_CLIPS,
        None,
    ]
    assert rows[3].command_ids == (
        "timeline.row.follow",
        "timeline.row.whole_song",
        "timeline.row.clear",
    )
    # A divider rules the clip's groups off.
    return rows[5:]


def _clip_page(state: TuningViewState, slot: str) -> tuple[str, list[RowKind], list[str]]:
    """Title span, shown clip row kinds, and their values."""
    kinds = _kinds(_clip_rows(state, slot))
    values = [format_row_value(state, RowDescriptor(k, slot=slot)) for k in kinds]
    return selected_clip_span(state, slot), kinds, values


def _clip_view() -> TuningViewState:
    state = _layer_view(("layer_1", "layer_2", "layer_3"))
    state.timeline = TimelineBlock(
        selected_clips={
            "layer_1": TimelineClip(
                start=65.0,
                end=80.5,
                level=0.25,
                blend="add",
                role="lead",
                cut_in="soft",
                cut_out="hard",
                has_end_cue=True,
            ),
            "layer_2": TimelineClip(start=5.0, end=9.0, level=1.0, butts_next=True),
        },
        selected_clip_preset_rows={
            "layer_1": ClipPresetRow("off", "Aurora"),
            "layer_2": ClipPresetRow("projectm", PROJECTM_LABEL),
        },
    )
    return state


def test_timeline_row_page_hides_clip_rows_with_no_clip_selected() -> None:
    assert _clip_page(_clip_view(), "layer_3") == ("No clip selected", [], [])


def test_timeline_row_page_shows_every_field_of_a_clip() -> None:
    state = _clip_view()
    assert _clip_page(state, "layer_1") == (
        "01:05 - 01:20",
        _CLIP_KINDS,
        ["Aurora", "01:05.00", "01:20.50", "soft", "hard", "25%", "add"],
    )
    rows = [
        row
        for row in _clip_rows(state, "layer_1")
        if row.descriptor is not None
    ]
    assert all(row.descriptor.slot == "layer_1" for row in rows)
    assert all(row.navigable for row in rows if not row.is_heading)
    _label, value = inspector_field_colors(
        state, RowDescriptor(RowKind.TIMELINE_CLIP_START, slot="layer_1")
    )
    assert value == palette().value


def test_timeline_clip_opacity_and_blend_show_only_in_stack() -> None:
    state = _clip_view()
    state.layout.mode = "split"
    kinds = _clip_page(state, "layer_1")[1]
    assert RowKind.TIMELINE_CLIP_OPACITY not in kinds
    assert RowKind.TIMELINE_CLIP_BLEND not in kinds
    assert kinds == [
        kind
        for kind in _CLIP_KINDS
        if kind not in (RowKind.TIMELINE_CLIP_OPACITY, RowKind.TIMELINE_CLIP_BLEND)
    ]


def test_timeline_clip_cut_out_is_unavailable_on_a_butted_clip() -> None:
    state = _clip_view()
    assert _clip_page(state, "layer_2")[1] == _CLIP_KINDS
    butted = RowDescriptor(RowKind.TIMELINE_CLIP_CUT_OUT, slot="layer_2")
    assert row_available(state, butted) is False
    assert row_available(
        state, RowDescriptor(RowKind.TIMELINE_CLIP_CUT_IN, slot="layer_2")
    )
    assert row_available(
        state, RowDescriptor(RowKind.TIMELINE_CLIP_CUT_OUT, slot="layer_1")
    )


def test_timeline_clip_preset_steps_only_where_the_clip_owns_its_preset() -> None:
    state = _clip_view()
    assert row_available(
        state, RowDescriptor(RowKind.TIMELINE_CLIP_PRESET, slot="layer_1")
    )
    assert not row_available(
        state, RowDescriptor(RowKind.TIMELINE_CLIP_PRESET, slot="layer_2")
    )
    assert _clip_page(state, "layer_2")[2][0] == PROJECTM_LABEL


def test_timeline_clip_preset_is_lit_wherever_the_playhead_is() -> None:
    state = _clip_view()
    desc = RowDescriptor(RowKind.TIMELINE_CLIP_PRESET, slot="layer_1")
    # The clip runs 65-80.5 s: before it, in it, and after it.
    for position in (10.0, 70.0, 90.0):
        for on_screen in (ON_SCREEN, OnScreen(NO_MORE_CLIPS)):
            state = replace(state, position_sec=position)
            state.tracks["layer_1"] = replace(
                state.tracks["layer_1"], on_screen=on_screen
            )
            assert inspector_field_colors(state, desc)[1] == palette().value


def test_timeline_clip_rows_are_unavailable_while_recording() -> None:
    state = _clip_view()
    state.timeline_recording = True
    desc = RowDescriptor(RowKind.TIMELINE_CLIP_OPACITY, slot="layer_1")
    assert row_available(state, desc) is False
    _label, value = inspector_field_colors(state, desc)
    assert value == palette().disabled


def test_timeline_row_page_for_a_missing_layer_is_empty() -> None:
    state = _layer_view(("layer_1",))
    assert build_inspector_rows(state, timeline_row_node_id("gone")) == ()


def _clip_groups(state: TuningViewState, slot: str) -> list[list[RowKind]]:
    """Clip row kinds with their headings, split where a divider rules them off."""
    groups: list[list[RowKind]] = [[]]
    for row in _clip_rows(state, slot):
        if row.descriptor is None:
            groups.append([])
        else:
            groups[-1].append(row.descriptor.kind)
    return groups


def test_timeline_clip_rows_sit_under_preset_timing_cuts_and_mix() -> None:
    state = _clip_view()
    groups = [
        [RowKind.TIMELINE_CLIP_PRESET_HEADER, *_CLIP_KINDS[:1]],
        [RowKind.TIMELINE_CLIP_TIMING_HEADER, *_CLIP_KINDS[1:3]],
        [RowKind.TIMELINE_CLIP_CUTS_HEADER, *_CLIP_KINDS[3:5]],
        [RowKind.TIMELINE_CLIP_MIX_HEADER, *_CLIP_KINDS[5:]],
    ]
    assert _clip_groups(state, "layer_1") == groups
    state.layout.mode = "split"
    assert _clip_groups(state, "layer_1") == groups[:3]
    state.tracks["layer_1"].runtime.placed = True
    assert _clip_groups(state, "layer_1") == groups


def test_timeline_clip_at_clip_start_sits_under_the_preset() -> None:
    state = _clip_view()
    state.timeline = replace(
        state.timeline,
        selected_clip_presets={
            "layer_1": ClipPresetView(
                name="Aurora", starts=False, empty=False, butted=True, list_index=None
            )
        },
    )
    groups = _clip_groups(state, "layer_1")
    assert groups[0] == [
        RowKind.TIMELINE_CLIP_PRESET_HEADER,
        RowKind.TIMELINE_CLIP_PRESET,
        RowKind.TIMELINE_CLIP_STARTS,
    ]
    starts = RowDescriptor(RowKind.TIMELINE_CLIP_STARTS, slot="layer_1")
    assert row_label(state, starts) == "at clip start"
    assert format_row_value(state, starts) == "keep preset"


def test_split_screen_pages_group_their_settings() -> None:
    state = _view_state()
    state.layout.mode = "split"
    rows = build_inspector_rows(state, "split_screen")
    assert _headings(rows) == [
        RowKind.PAGE_GENERAL_HEADER,
        RowKind.LAYOUT_SHAPE_HEADER,
    ]
    rows = build_inspector_rows(state, "split_screen.animation")
    assert [row.descriptor.kind for row in rows] == [
        RowKind.LAYOUT_TRANSITION_HEADER,
        RowKind.LAYOUT_TRANSITION_UNIT,
        RowKind.LAYOUT_TRANSITION,
    ]


def test_colour_page_groups_its_settings_under_headings() -> None:
    state = _view_state()
    rows = build_inspector_rows(state, "post_fx.colour")

    assert _headings(rows) == [
        RowKind.PAGE_GENERAL_HEADER,
        RowKind.POST_FX_COLOUR_LIGHT_HEADER,
        RowKind.POST_FX_COLOUR_COLOUR_HEADER,
        RowKind.POST_FX_COLOUR_TONES_HEADER,
    ]
    kinds = [row.descriptor.kind for row in rows if not row.divider]
    assert kinds == [
        RowKind.PAGE_GENERAL_HEADER,
        RowKind.POST_FX_COLOUR_ENABLED,
        RowKind.POST_FX_COLOUR_LIGHT_HEADER,
        RowKind.POST_FX_COLOUR_BRIGHTNESS,
        RowKind.POST_FX_COLOUR_CONTRAST,
        RowKind.POST_FX_COLOUR_COLOUR_HEADER,
        RowKind.POST_FX_COLOUR_SATURATION,
        RowKind.POST_FX_COLOUR_HUE,
        RowKind.POST_FX_COLOUR_TEMPERATURE,
        RowKind.POST_FX_COLOUR_TONES_HEADER,
        RowKind.POST_FX_COLOUR_SHADOWS,
        RowKind.POST_FX_COLOUR_MIDTONES,
        RowKind.POST_FX_COLOUR_HIGHLIGHTS,
    ]


def _page_kinds(rows: tuple) -> list[RowKind]:
    return [row.descriptor.kind for row in rows if row.descriptor is not None]


def test_bloom_page_groups_its_settings_under_headings() -> None:
    rows = build_inspector_rows(_view_state(), "post_fx.bloom")

    assert _page_kinds(rows) == [
        RowKind.PAGE_GENERAL_HEADER,
        RowKind.POST_FX_BLOOM_ENABLED,
        RowKind.POST_FX_BLOOM_GLOW_HEADER,
        RowKind.POST_FX_BLOOM_THRESHOLD,
        RowKind.POST_FX_BLOOM_RADIUS,
        RowKind.POST_FX_BLOOM_MIX_HEADER,
        RowKind.POST_FX_BLOOM_STRENGTH,
        RowKind.POST_FX_BLOOM_BLEND,
    ]


def test_mirror_page_shows_flip_under_pattern_outside_kaleidoscope() -> None:
    rows = build_inspector_rows(_view_state(), "post_fx.mirror")

    assert _page_kinds(rows) == [
        RowKind.PAGE_GENERAL_HEADER,
        RowKind.POST_FX_MIRROR_ENABLED,
        RowKind.POST_FX_MIRROR_PATTERN_HEADER,
        RowKind.POST_FX_MIRROR_MODE,
        RowKind.POST_FX_MIRROR_FLIP,
    ]


def test_mirror_page_adds_a_turn_heading_in_kaleidoscope() -> None:
    state = _view_state()
    state.post_fx.mirror.mode = "kaleidoscope"
    rows = build_inspector_rows(state, "post_fx.mirror")

    assert _page_kinds(rows) == [
        RowKind.PAGE_GENERAL_HEADER,
        RowKind.POST_FX_MIRROR_ENABLED,
        RowKind.POST_FX_MIRROR_PATTERN_HEADER,
        RowKind.POST_FX_MIRROR_MODE,
        RowKind.POST_FX_MIRROR_SEGMENTS,
        RowKind.POST_FX_MIRROR_ZOOM,
        RowKind.POST_FX_MIRROR_TURN_HEADER,
        RowKind.POST_FX_MIRROR_ROTATION,
        RowKind.POST_FX_MIRROR_SPIN,
    ]
