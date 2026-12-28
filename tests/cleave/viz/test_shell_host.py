"""Shell navigator and inspector header decisions. No ImGui window."""

from __future__ import annotations

import math

from dataclasses import replace
from pathlib import Path


import pytest

from cleave.preset_playlist import PresetPlaylist
from cleave.viz.choice_widgets import ChoiceTone
from cleave.stems import StemSource
from cleave.viz.material_icons import (
    LOCK_GLYPH,
    LOCK_OPEN_GLYPH,
    POWER_GLYPH,
    PREVIEW_GLYPH,
    SOLO_GLYPH,
)
from cleave.viz.navigator import (
    PageTab,
    TOGGLE_ADD,
    TOGGLE_ENABLED,
    TOGGLE_LOCK,
    TOGGLE_PREVIEW,
    TOGGLE_SOLO,
    TWISTY_COLLAPSED,
    TWISTY_EXPANDED,
    NavToggle,
    PageStatus,
    PageToggle,
    build_navigator,
    ancestor_ids,
    layer_node_id,
    layer_page_node_id,
)
from cleave.viz.row_hotkeys import activate_header_toggle
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.session import LayerRuntime, TuningSession
from cleave.viz.shell_inspector import (
    choice_tone,
    marker_token_spans,
    inspector_selectable_id,
    path_icon_color,
    path_row_icon,
)
from cleave.viz.shell_inspector_title import (
    inspector_title,
    inspector_title_bar_progress,
    inspector_title_history_xs,
    inspector_title_icon_xs,
    page_history_tooltip,
    page_title,
    title_crumb_box,
    title_crumb_targets,
    page_toggle_buttons,
    tab_labels,
)
from cleave.viz.shell_navigator import (
    navigator_height_for_rows,
    navigator_title,
    navigator_toggle_color,
    navigator_toggle_edge,
    navigator_toggle_fill,
    navigator_toggle_glyph,
    navigator_toggle_tooltip,
    navigator_toggle_xs,
    navigator_tree_lines,
    nav_handle_text,
    navigator_twisty,
    navigator_label_click,
    selection_after_nav_collapse,
)
from cleave.viz.shell_strip import (
    strip_arm_tooltip,
    strip_eye_tooltip,
    strip_layer_switch_tooltip,
    strip_release_tooltip,
    strip_solo_tooltip,
)
from cleave.viz.shell_widgets import drag_handle_lead
from cleave.viz.shell_windows import scroll_clip_span
from cleave.viz.material_icons import FILE_GLYPH, FOLDER_GLYPH
from cleave.viz.theme import palette
from tests.support.overlay_cards import CARD_2, CARD_1, add_cards, card
from tests.support.viz import make_controls


def _layer(
    stem: StemSource,
    *,
    locked: bool = False,
    enabled: bool = True,
) -> LayerRuntime:
    return LayerRuntime(
        playlist=PresetPlaylist(current_dir=Path("/tmp/presets"), paths=(), index=0),
        browse_floor=Path("/tmp/presets"),
        stem=stem,
        locked=locked,
        enabled=enabled,
    )


def _session() -> TuningSession:
    session = TuningSession(
        layer_z_order=["layer_1", "layer_2", "layer_3"],
        layers={
            "layer_1": _layer("drums", locked=True),
            "layer_2": _layer("bass", enabled=False),
            "layer_3": _layer("vocals", enabled=False),
        },
        solo_slot="layer_3",
    )
    session.song_markers.times = [1.0, 4.0]
    return session


def test_layer_breadcrumb_uses_navigator_label() -> None:
    session = _session()
    nodes = build_navigator(session, {"layers", "timeline"})
    child = next(node for node in nodes if node.slot == "layer_2")

    assert inspector_title(nodes, child.id) == f"Layers > {child.label}"


def test_child_page_breadcrumbs() -> None:
    session = _session()
    page = layer_page_node_id("layer_3", "effects")
    nodes = build_navigator(session, ancestor_ids(page))
    layer = next(node for node in nodes if node.id == layer_node_id("layer_3"))

    assert inspector_title(nodes, page) == f"Layers > {layer.label} > Effects"
    assert inspector_title(build_navigator(session), "layers") == "Layers"
    assert (
        inspector_title(build_navigator(session), "project.settings")
        == "Project > Settings"
    )
    assert (
        inspector_title(build_navigator(session, {"post_fx"}), "post_fx.fade")
        == "Post-FX > Fade"
    )
    assert (
        inspector_title(build_navigator(session, {"settings"}), "settings.ui")
        == "Settings > UI"
    )


def test_timeline_header_toggles_the_switch_and_lock_not_the_strip() -> None:
    controls = make_controls(("layer_1",), timeline_enabled=True)
    assert controls.session.timeline.panel_open is False
    desc = RowDescriptor(RowKind.TIMELINE_HEADER)
    activate_header_toggle(controls, "enabled", desc)
    assert controls.session.timeline.enabled is False
    assert controls.session.timeline.panel_open is False
    activate_header_toggle(controls, "enabled", desc)
    assert controls.session.timeline.enabled is True
    assert controls.session.timeline.panel_open is False
    activate_header_toggle(controls, "lock", desc)
    assert controls.session.timeline.locked is True


def test_navigator_toggle_presentation() -> None:
    on = NavToggle(TOGGLE_ENABLED, True)
    off = NavToggle(TOGGLE_ENABLED, False)
    blocked = NavToggle(TOGGLE_ENABLED, True, True)
    locked = NavToggle(TOGGLE_LOCK, True)
    unlocked = NavToggle(TOGGLE_LOCK, False)
    solo = NavToggle(TOGGLE_SOLO, True)

    assert navigator_toggle_glyph(on) == POWER_GLYPH
    assert navigator_toggle_glyph(locked) == LOCK_GLYPH
    assert navigator_toggle_glyph(unlocked) == LOCK_OPEN_GLYPH
    assert navigator_toggle_glyph(solo) == SOLO_GLYPH
    assert navigator_toggle_color(on) == palette().value
    assert navigator_toggle_color(off) == palette().off_control_text
    assert navigator_toggle_color(blocked) == palette().value
    assert navigator_toggle_color(NavToggle(TOGGLE_ENABLED, False, True)) == palette().locked
    assert navigator_toggle_color(locked) == palette().nav_lock_glyph
    assert navigator_toggle_color(unlocked) == palette().off_control_text
    assert navigator_toggle_fill(on) == palette().nav_on_bg
    # Everything not lit rests in the neutral square, an open lock too.
    full = NavToggle(TOGGLE_ADD, True, True)
    solo_off = NavToggle(TOGGLE_SOLO, False)
    boxed = (off, full, unlocked, solo_off, NavToggle(TOGGLE_PREVIEW, False))
    for toggle in boxed:
        assert navigator_toggle_fill(toggle) == palette().nav_off_bg
        assert navigator_toggle_edge(toggle) == palette().nav_off_edge
    assert navigator_toggle_color(full) == palette().disabled
    add = NavToggle(TOGGLE_ADD, True)
    assert navigator_toggle_fill(add) == palette().nav_add_bg
    assert navigator_toggle_color(add) == palette().on_lit_icon
    for toggle in (add, on, solo, locked):
        assert navigator_toggle_edge(toggle) is None
    assert navigator_toggle_fill(blocked) == palette().nav_on_bg
    assert navigator_toggle_fill(solo) == palette().solo_bg
    preview = NavToggle(TOGGLE_PREVIEW, True)
    assert navigator_toggle_fill(preview) == palette().override_bg
    assert navigator_toggle_color(preview) == palette().override_glyph
    assert navigator_toggle_fill(locked) == palette().nav_lock_bg
    assert navigator_toggle_tooltip(off) == "Off: click to turn on"
    inert = NavToggle(TOGGLE_ENABLED, True, inert=True)
    assert navigator_toggle_tooltip(inert) == "Timeline controls layer visibility"
    assert navigator_toggle_tooltip(blocked) == "Locked: unlock to change"


def test_strip_arm_and_solo_tooltips() -> None:
    assert strip_arm_tooltip(armed=False, locked=False, timeline_on=True) == "Arm for recording"
    assert strip_arm_tooltip(armed=True, locked=False, timeline_on=True) == "Disarm"
    assert strip_arm_tooltip(armed=False, locked=True, timeline_on=True) == (
        "Locked: unlock the timeline to arm"
    )
    assert strip_solo_tooltip(solo=False) == "Solo this layer"
    assert strip_solo_tooltip(solo=True) == "End solo"


def test_strip_eye_tooltip_explains_overrides() -> None:
    assert strip_eye_tooltip(overridden=False, recording=False, armed=False) == (
        "Show / hide, taking over from the timeline"
    )
    assert strip_eye_tooltip(overridden=True, recording=False, armed=False) == (
        "Override: click to show / hide"
    )
    assert strip_eye_tooltip(overridden=False, recording=False, armed=True) == (
        "Armed: press record to record show / hide"
    )
    assert strip_eye_tooltip(overridden=True, recording=True, armed=True) == (
        "Click to record show / hide"
    )
    assert strip_eye_tooltip(overridden=False, recording=True, armed=False) == (
        "Arm this row to record show / hide"
    )


def test_strip_tooltips_with_the_timeline_off() -> None:
    for armed in (False, True):
        for locked in (False, True):
            assert strip_arm_tooltip(
                armed=armed, locked=locked, timeline_on=False
            ) == "Turn the timeline on to record"
    assert strip_layer_switch_tooltip(enabled=True, locked=False) == (
        "Turn this layer off"
    )
    assert strip_layer_switch_tooltip(enabled=False, locked=False) == (
        "Turn this layer on"
    )
    assert strip_layer_switch_tooltip(enabled=True, locked=True).startswith("Locked")


def test_strip_release_tooltip() -> None:
    assert strip_release_tooltip(recording=False) == "Back to timeline"
    assert strip_release_tooltip(recording=True) == (
        "Stop recording to hand back to the timeline"
    )


def test_navigator_toggles_sit_in_fixed_columns() -> None:
    xs = navigator_toggle_xs(100.0, 20.0, 2.0)
    assert xs[TOGGLE_LOCK] == 80.0
    assert xs[TOGGLE_SOLO] == 58.0
    assert xs[TOGGLE_ENABLED] == 36.0
    assert xs[TOGGLE_ADD] == xs[TOGGLE_SOLO]


def test_information_icons_close_up_left_of_the_controls() -> None:
    both = navigator_toggle_xs(100.0, 20.0, 2.0, ("hold", "placed"))
    assert both[TOGGLE_ENABLED] == 36.0
    assert (both["hold"], both["placed"]) == (-8.0, 14.0)
    # With no placed icon the pause icon takes its spot.
    assert navigator_toggle_xs(100.0, 20.0, 2.0, ("hold",))["hold"] == 14.0


@pytest.mark.parametrize("toggle_id", ["warn", "notice", "hold", "placed"])
def test_information_icons_have_no_box(toggle_id: str) -> None:
    toggle = NavToggle(toggle_id, True)
    assert navigator_toggle_fill(toggle) is None
    assert navigator_toggle_edge(toggle) is None


def test_header_toggle_changes_the_header_flag() -> None:
    controls = make_controls(("layer_1",))
    add_cards(controls.session)
    fade = RowDescriptor(RowKind.POST_FX_FADE_HEADER)
    assert controls.session.post_fx.fade.enabled is True
    activate_header_toggle(controls, "enabled", fade)
    assert controls.session.post_fx.fade.enabled is False
    post = RowDescriptor(RowKind.POST_FX_HEADER)
    activate_header_toggle(controls, "lock", post)
    assert controls.session.post_fx.locked is True

    guards = RowDescriptor(RowKind.WASHOUT_GUARDS_HEADER)
    assert controls.session.layout.washout_guards is True
    activate_header_toggle(controls, "enabled", guards)
    assert controls.session.layout.washout_guards is False
    controls.session.layout.locked = True
    activate_header_toggle(controls, "enabled", guards)
    assert controls.session.layout.washout_guards is False

    overlays = RowDescriptor(RowKind.OVERLAYS_HEADER)
    activate_header_toggle(controls, "preview", overlays)
    assert controls.session.overlay_preview is True
    header = RowDescriptor(RowKind.TEXT_LAYER_HEADER, text_layer=CARD_1)
    activate_header_toggle(controls, "enabled", header)
    assert card(controls.session).enabled is False
    assert card(controls.session, "card_2").enabled is True


def test_curation_layer_shows_only_the_controls_out_of_the_ordinary() -> None:
    session = _session()
    session.settings.editor_mode = "preset_curation"
    session.solo_slot = None
    slot = session.layer_z_order[0]

    def row():
        nodes = build_navigator(session, {"layers"})
        return next(node for node in nodes if node.slot == slot)

    layer = session.layers[slot]
    layer.enabled, layer.locked = True, False
    assert row().toggles == ()
    layer.enabled, layer.locked = False, True
    session.solo_slot = slot
    assert row().toggles == (
        NavToggle(TOGGLE_ENABLED, False, True),
        NavToggle(TOGGLE_SOLO, True),
        NavToggle(TOGGLE_LOCK, True),
    )


def test_layer_number_belongs_to_the_drag_handle() -> None:
    nodes = build_navigator(_session(), {"layers"})
    layers = [node for node in nodes if node.slot is not None]

    assert layers
    for index, node in enumerate(layers):
        assert nav_handle_text(node) == str(index + 1)
        assert node.label.startswith(nav_handle_text(node))
    root = next(node for node in nodes if node.id == "layers")
    assert nav_handle_text(root) == ""


def test_only_expandable_nodes_show_a_twisty() -> None:
    nodes = build_navigator(_session(), {"layers"})
    layers = next(node for node in nodes if node.id == "layers")

    assert navigator_twisty(layers, {"layers"}) == TWISTY_EXPANDED
    assert navigator_twisty(layers, set()) == TWISTY_COLLAPSED
    for node in nodes:
        if node.expandable:
            continue
        assert navigator_twisty(node, {"layers", node.id}) is None


def test_tree_lines_for_a_root_are_empty() -> None:
    assert navigator_tree_lines((), 4.5, 16.0, 12.0, 0.0, 10.0, 20.0) == []


def test_tree_tee_runs_the_stem_through_the_row() -> None:
    assert navigator_tree_lines((True,), 4.5, 16.0, 12.0, 0.0, 10.0, 20.0) == [
        (4.5, 0.0, 4.5, 20.0),
        (4.5, 10.0, 12.0, 10.0),
    ]


def test_tree_elbow_stops_the_stem_at_the_arm() -> None:
    assert navigator_tree_lines((False,), 4.5, 16.0, 12.0, 0.0, 10.0, 20.0) == [
        (4.5, 0.0, 4.5, 10.0),
        (4.5, 10.0, 12.0, 10.0),
    ]


def test_tree_outer_rail_passes_only_while_its_branch_continues() -> None:
    open_outer = navigator_tree_lines((True, False), 4.5, 16.0, 28.0, 0.0, 10.0, 20.0)
    closed_outer = navigator_tree_lines(
        (False, False), 4.5, 16.0, 28.0, 0.0, 10.0, 20.0
    )

    assert open_outer == [
        (4.5, 0.0, 4.5, 20.0),
        (20.5, 0.0, 20.5, 10.0),
        (20.5, 10.0, 28.0, 10.0),
    ]
    assert closed_outer == open_outer[1:]


def test_navigator_height_scales_with_row_count() -> None:
    chrome = 8.0
    spacing = 4.0
    two_rows = int(2 * 20 + spacing + chrome)

    grown = navigator_height_for_rows(
        two_rows, 2, 3, chrome_px=chrome, spacing_px=spacing
    )

    assert grown == two_rows + 20 + int(spacing)
    assert (
        navigator_height_for_rows(0, 0, 3, chrome_px=chrome, spacing_px=spacing)
        == 0
    )


def test_inspector_selectable_id_changes_with_effect_and_preset() -> None:
    effect = RowDescriptor(
        RowKind.TRACK_EFFECT,
        slot="layer_1",
        effect_id="kaleido",
        driver_slug="kaleido",
    )
    other_effect = replace(effect, effect_id="mirror")
    preset = RowDescriptor(
        RowKind.TRACK_PRESET_LIST_ITEM,
        slot="layer_1",
        preset_index=0,
    )
    other_preset = replace(preset, preset_index=1)
    group = RowDescriptor(RowKind.TRACK_EFFECTS_HEADER, slot="layer_1")
    other_group = replace(group, slot="layer_2")
    card = RowDescriptor(
        RowKind.TEXT_LAYER_HEADER,
        text_layer=CARD_1,
    )
    other_card = replace(card, text_layer=CARD_2)

    effect_id = inspector_selectable_id(effect)
    preset_id = inspector_selectable_id(preset)
    group_id = inspector_selectable_id(group)
    assert effect_id != inspector_selectable_id(other_effect)
    assert "kaleido" in effect_id
    assert effect_id != f"##row-{RowKind.TRACK_EFFECT.name}"
    assert preset_id != inspector_selectable_id(other_preset)
    assert "0" in preset_id
    assert group_id != inspector_selectable_id(other_group)
    assert group_id.startswith("##row-")
    assert "layer_1" in group_id
    assert inspector_selectable_id(card) != inspector_selectable_id(other_card)
    marker = RowDescriptor(RowKind.SONG_MARKER_ITEM, marker_index=0)
    other_marker = replace(marker, marker_index=1)
    assert inspector_selectable_id(marker) != inspector_selectable_id(other_marker)


def test_scrollable_shell_flags_drop_only_the_scroll_bits() -> None:
    from imgui_bundle import imgui

    from cleave.viz.menu_rows import POPUP_FLAGS
    from cleave.viz.shell_windows import SHELL_FLAGS, shell_window_flags

    no_scrollbar = int(imgui.WindowFlags_.no_scrollbar)
    no_scroll_with_mouse = int(imgui.WindowFlags_.no_scroll_with_mouse)
    scroll_off = no_scrollbar | no_scroll_with_mouse
    kept = (
        int(imgui.WindowFlags_.no_title_bar)
        | int(imgui.WindowFlags_.no_resize)
        | int(imgui.WindowFlags_.no_move)
        | int(imgui.WindowFlags_.no_saved_settings)
        | int(imgui.WindowFlags_.no_focus_on_appearing)
        | int(imgui.WindowFlags_.no_bring_to_front_on_focus)
        | int(imgui.WindowFlags_.no_nav)
    )

    fixed = shell_window_flags(SHELL_FLAGS, scrollable=False)
    scrolling = shell_window_flags(SHELL_FLAGS, scrollable=True)

    assert fixed == SHELL_FLAGS
    assert fixed & scroll_off == scroll_off
    assert fixed & kept == kept
    assert scrolling & scroll_off == 0
    assert scrolling & kept == kept
    assert scrolling == SHELL_FLAGS & ~scroll_off
    assert POPUP_FLAGS & no_scrollbar == no_scrollbar
    assert POPUP_FLAGS & int(imgui.WindowFlags_.no_nav) == int(
        imgui.WindowFlags_.no_nav
    )


def test_collapsing_layers_moves_selection_off_a_hidden_child() -> None:
    session = _session()
    child_id = layer_node_id("layer_1")
    collapsed = tuple(
        node.id for node in build_navigator(session, frozenset())
    )
    opened = tuple(node.id for node in build_navigator(session, {"layers"}))

    assert child_id not in collapsed
    assert child_id in opened
    assert selection_after_nav_collapse(collapsed, child_id, "layers") == "layers"
    assert selection_after_nav_collapse(collapsed, "post_fx", "layers") == "post_fx"
    assert (
        selection_after_nav_collapse(collapsed, "project.settings", "layers")
        == "project.settings"
    )


def test_drag_handle_lead_covers_glyph_plus_a_gap() -> None:
    assert drag_handle_lead(16.0, 8.0) == 3
    assert drag_handle_lead(15.0, 8.0) == 3
    assert drag_handle_lead(8.0, 8.0) == 2
    assert drag_handle_lead(16.0, 0.0) == 0


def test_path_row_icon_folder_for_preset_directory() -> None:
    assert path_row_icon(RowKind.TRACK_PRESET_DIR) == (FOLDER_GLYPH, palette().preset_icon)


def test_path_row_icon_file_for_presets() -> None:
    for kind in (RowKind.TRACK_PRESET, RowKind.TRACK_PRESET_LIST_ITEM):
        assert path_row_icon(kind) == (FILE_GLYPH, palette().preset_file_icon)


def test_path_row_icon_none_for_other_rows() -> None:
    assert path_row_icon(RowKind.TRACK_PRESET_SWITCHING_TRIGGER) is None


def test_path_icon_color_dims_with_row() -> None:
    assert path_icon_color(palette().preset_icon, palette().value) == palette().preset_icon
    assert path_icon_color(palette().preset_icon, palette().disabled) == palette().disabled
    assert path_icon_color(palette().preset_icon, palette().locked) == palette().locked


def test_layer_enabled_row_is_inert_while_the_timeline_is_on() -> None:
    from types import SimpleNamespace

    from cleave.viz.row_kinds import RowDescriptor, RowKind
    from cleave.viz.row_spec import row_inert

    enabled = RowDescriptor(RowKind.TRACK_ENABLED, slot="layer_1")
    solo = RowDescriptor(RowKind.TRACK_SOLO, slot="layer_1")
    on = SimpleNamespace(timeline=SimpleNamespace(enabled=True))
    off = SimpleNamespace(timeline=SimpleNamespace(enabled=False))
    assert row_inert(on, enabled) is True
    assert row_inert(off, enabled) is False
    assert row_inert(on, solo) is False


def test_scroll_clip_span_insets_by_window_padding() -> None:
    assert scroll_clip_span(100.0, 300.0, 8.0) == (108.0, 392.0)


def test_scroll_clip_span_never_inverts() -> None:
    top, bottom = scroll_clip_span(0.0, 10.0, 8.0)
    assert bottom == top == 8.0


def test_marker_token_spans_follow_the_fitted_text() -> None:
    assert marker_token_spans("[F] [L] [R:B]", "[F] [L] [R:B]") == [
        (0, 3, "[F]"),
        (4, 7, "[L]"),
        (8, 13, "[R:B]"),
    ]
    assert marker_token_spans("[F] [L] [R:B]", "[F] [L] [R") == [
        (0, 3, "[F]"),
        (4, 7, "[L]"),
        (8, 10, "[R:B]"),
    ]
    assert marker_token_spans("[F] [L]", "[F") == [(0, 2, "[F]")]


def test_navigator_title_names_project() -> None:
    assert navigator_title("my-song", False, curating=False) == ("my-song", "")


def test_navigator_title_marks_unsaved_changes() -> None:
    assert navigator_title("my-song", True, curating=False) == ("my-song", "*")


def test_navigator_title_names_preset_curation() -> None:
    assert navigator_title("my-song", True, curating=True) == ("Preset curation", "")


def test_page_toggle_buttons_draw_like_navigator_icons() -> None:
    assert page_toggle_buttons((), PageStatus()) == ()
    toggles = (
        PageToggle(NavToggle(TOGGLE_ENABLED, False), "post_fx", "Post-FX"),
        PageToggle(NavToggle(TOGGLE_LOCK, True), "post_fx", "Post-FX"),
    )
    off, lock = page_toggle_buttons(
        toggles, PageStatus(off_by="Post-FX", locked_by="Post-FX")
    )
    assert (off.id, off.glyph, off.color, off.fill) == (
        TOGGLE_ENABLED, POWER_GLYPH, palette().off_control_text, palette().nav_off_bg
    )
    assert off.enabled and "Post-FX is off" in off.tooltip()
    assert (lock.id, lock.glyph, lock.fill) == (TOGGLE_LOCK, LOCK_GLYPH, palette().nav_lock_bg)
    assert lock.enabled and lock.tooltip() == "Post-FX is locked: click to unlock"


def test_page_toggle_buttons_draw_solo_and_preview_like_navigator_icons() -> None:
    solo = PageToggle(NavToggle(TOGGLE_SOLO, True), "layer:layer_1", "1 Drums")
    preview = PageToggle(NavToggle(TOGGLE_PREVIEW, False), "overlay", "Overlay")
    soloed, previewing = page_toggle_buttons((solo, preview), PageStatus(locked_by="1 Drums"))
    assert (soloed.id, soloed.glyph, soloed.fill) == (TOGGLE_SOLO, SOLO_GLYPH, palette().solo_bg)
    assert soloed.enabled and soloed.tooltip() == "1 Drums is soloed: click to end solo"
    assert (previewing.id, previewing.glyph, previewing.fill) == (
        TOGGLE_PREVIEW, PREVIEW_GLYPH, palette().nav_off_bg
    )
    assert previewing.tooltip() == "Click to preview text"


def test_page_toggle_buttons_show_a_parent_that_is_off_or_locked() -> None:
    card = PageToggle(NavToggle(TOGGLE_ENABLED, True), f"overlay.{CARD_1}", "Card 1")
    (on,) = page_toggle_buttons((card,), PageStatus(off_by="Overlay"))
    assert on.fill == palette().nav_on_bg and on.fill_alpha == 0.5
    assert "Overlay is turned on" in on.tooltip()
    blocked = PageToggle(
        NavToggle(TOGGLE_ENABLED, True, blocked=True), f"overlay.{CARD_1}", "Card 1"
    )
    (refused,) = page_toggle_buttons((blocked,), PageStatus(locked_by="Overlay"))
    assert not refused.enabled
    assert refused.tooltip() == "Locked: unlock Overlay to change"
    inert = PageToggle(
        NavToggle(TOGGLE_ENABLED, True, inert=True), "layer:layer_1", "1 Drums"
    )
    (timeline_owned,) = page_toggle_buttons((inert,), PageStatus())
    assert timeline_owned.inert
    assert timeline_owned.tooltip() == "Timeline controls layer visibility"


def test_choice_tone_follows_row_value_colour() -> None:
    assert choice_tone(palette().value) is ChoiceTone.NORMAL
    assert choice_tone(palette().disabled) is ChoiceTone.OFF
    assert choice_tone(palette().locked) is ChoiceTone.LOCKED


def _label_click(mode: str, *, expanded: bool, clicked: bool = False,
                 double_pressed: bool = False, opened_by_click: str | None = None,
                 swallowing: bool = False, expandable: bool = True):
    return navigator_label_click(
        mode,
        "layers",
        expandable=expandable,
        expanded=expanded,
        clicked=clicked,
        double_pressed=double_pressed,
        opened_by_click=opened_by_click,
        swallowing=swallowing,
    )


def test_click_expand_opens_on_click_and_closes_on_double_click() -> None:
    opened = _label_click("click-expand", expanded=False, clicked=True)
    assert opened.select and opened.toggle and opened.opened_by_click == "layers"
    # A single click on an open row only selects it.
    stays = _label_click("click-expand", expanded=True, clicked=True)
    assert stays.select and not stays.toggle
    # The second press of a double-click closes an open row ...
    closes = _label_click("click-expand", expanded=True, double_pressed=True)
    assert closes.toggle and closes.swallow_release
    # ... and its release does not open it again.
    release = _label_click("click-expand", expanded=False, clicked=True, swallowing=True)
    assert release.select and not release.toggle


def test_click_expand_double_click_on_a_closed_row_leaves_it_open() -> None:
    second = _label_click(
        "click-expand", expanded=True, double_pressed=True, opened_by_click="layers"
    )
    assert not second.toggle and not second.swallow_release
    release = _label_click(
        "click-expand", expanded=True, clicked=True, opened_by_click="layers"
    )
    assert release.select and not release.toggle and release.opened_by_click is None


def test_dbl_click_opens_and_closes_on_double_click_only() -> None:
    for expanded in (False, True):
        single = _label_click("dbl-click", expanded=expanded, clicked=True)
        assert single.select and not single.toggle
        double = _label_click("dbl-click", expanded=expanded, double_pressed=True)
        assert double.select and double.toggle and double.swallow_release
    release = _label_click("dbl-click", expanded=True, clicked=True, swallowing=True)
    assert release.select and not release.toggle


def test_click_toggle_opens_and_closes_on_each_click() -> None:
    assert _label_click("click-toggle", expanded=False, clicked=True).toggle
    assert _label_click("click-toggle", expanded=True, clicked=True).toggle
    assert not _label_click("click-toggle", expanded=True, double_pressed=True).toggle


def test_button_only_label_click_only_selects() -> None:
    for expanded in (False, True):
        outcome = _label_click("button-only", expanded=expanded, clicked=True)
        assert outcome.select and not outcome.toggle
    assert not _label_click("button-only", expanded=True, double_pressed=True).toggle


def test_a_label_click_on_a_leaf_only_selects() -> None:
    outcome = _label_click("click-expand", expanded=False, clicked=True, expandable=False)
    assert outcome.select and not outcome.toggle


def test_inspector_title_icons_sit_flush_right() -> None:
    assert inspector_title_icon_xs(200.0, 4, 20.0, 2.0) == (114.0, 136.0, 158.0, 180.0)
    assert inspector_title_icon_xs(30.0, 2, 20.0, 2.0) == (0.0, 22.0)


def test_inspector_title_history_buttons_are_wide_and_flush_right() -> None:
    # Each button is one and a half icon boxes wide, and the pair spans
    # three icon boxes, so the left edge lines up with the icons below.
    assert inspector_title_history_xs(200.0, 2, 20.0, 2.0) == (136.0, 170.0)
    assert inspector_title_icon_xs(200.0, 3, 20.0, 2.0)[0] == 136.0


def test_page_history_tooltips_name_the_target_and_key() -> None:
    assert (
        page_history_tooltip("Post-FX", forward=False)
        == "Back to Post-FX (Alt+Left)"
    )
    assert (
        page_history_tooltip("Post-FX", forward=True)
        == "Forward to Post-FX (Alt+Right)"
    )
    assert page_history_tooltip(None, forward=False) == "No earlier page"
    assert page_history_tooltip(None, forward=True) == "No later page"


def test_page_title_names_a_page_under_a_closed_parent() -> None:
    session = _session()
    page = layer_page_node_id("layer_1", "effects")
    assert page_title(session, set(), page).endswith("> Effects")
    assert page_title(session, set(), "settings.ui") == inspector_title(
        build_navigator(session), "settings.ui"
    )


def test_layout_mode_switch_shows_the_mode_and_flips_it() -> None:
    from cleave.viz.material_icons import LAYERS_GLYPH, SPLIT_STRIPS_GLYPH
    from cleave.viz.navigator import TOGGLE_LAYOUT_MODE, TOGGLE_LOCK, TOGGLE_SOLO
    from cleave.viz.shell_navigator import (
        navigator_toggle_fill,
        navigator_toggle_glyph,
    )

    stack = NavToggle(TOGGLE_LAYOUT_MODE, False)
    split = NavToggle(TOGGLE_LAYOUT_MODE, True)
    assert navigator_toggle_glyph(stack) == LAYERS_GLYPH
    assert navigator_toggle_glyph(split) == SPLIT_STRIPS_GLYPH
    assert navigator_toggle_tooltip(stack) == "Switch to split"
    assert navigator_toggle_tooltip(split) == "Switch to stack"
    # The page title's copy of the icon says the same, not that it is locked.
    for toggle, text in ((stack, "Switch to split"), (split, "Switch to stack")):
        (button,) = page_toggle_buttons(
            (PageToggle(toggle, "layout", "Layout"),), PageStatus()
        )
        assert button.tooltip() == text
    # Each mode has its own colour, in the column left of the lock.
    assert navigator_toggle_fill(stack) == palette().nav_stack_bg
    assert navigator_toggle_fill(split) == palette().nav_split_bg
    for toggle in (stack, split):
        assert navigator_toggle_edge(toggle) is None
        assert navigator_toggle_color(toggle) == palette().on_lit_icon
    xs = navigator_toggle_xs(200.0, 10.0, 2.0)
    assert xs[TOGGLE_LAYOUT_MODE] == xs[TOGGLE_SOLO] < xs[TOGGLE_LOCK]

    controls = make_controls(("layer_1",))
    desc = RowDescriptor(RowKind.LAYOUT_HEADER)
    activate_header_toggle(controls, TOGGLE_LAYOUT_MODE, desc)
    assert controls.session.layout.mode == "split"
    activate_header_toggle(controls, TOGGLE_LAYOUT_MODE, desc)
    assert controls.session.layout.mode == "stack"
    controls.session.layout.locked = True
    activate_header_toggle(controls, TOGGLE_LAYOUT_MODE, desc)
    assert controls.session.layout.mode == "stack"


def test_inspector_title_bar_swipes_in_and_stays() -> None:
    assert inspector_title_bar_progress(0.0) == 0.0
    assert inspector_title_bar_progress(3600.0) == 1.0


def test_inspector_title_bar_is_in_at_once_with_highlight_off() -> None:
    assert inspector_title_bar_progress(math.inf) == 1.0


@pytest.mark.parametrize(
    ("page_id", "title", "targets"),
    [
        ("layout", "Layout", ("layout",)),
        ("layout.mixer", "Layout > Mixer", ("layout", "layout.mixer")),
        ("layer:layer_1", "Layers > 1  Drums", ("layers", "layer:layer_1")),
        (
            "layer:layer_1:preset_list",
            "Layers > 1  Drums > Milkdrop Preset > Preset List",
            (
                "layers",
                "layer:layer_1",
                "layer:layer_1:milkdrop_preset",
                "layer:layer_1:preset_list",
            ),
        ),
        (
            "timeline.row:layer_1",
            "Timeline > 1  Drums > Clip",
            ("timeline", "layer:layer_1", "timeline.row:layer_1"),
        ),
        (
            "timeline.row:layer_1",
            "Timeline > 6 clips on 3 layers",
            ("timeline", "timeline.row:layer_1"),
        ),
        ("settings.latency", "Settings > Latency", ("settings.general", "settings.latency")),
        ("project.settings", "Project > Settings", ("project.settings",) * 2),
    ],
)
def test_every_title_crumb_opens_a_page(
    page_id: str, title: str, targets: tuple[str, ...]
) -> None:
    assert title_crumb_targets(page_id, title) == targets
    assert len(targets) == len(title.split(" > "))


def test_title_crumb_box_pads_the_crumb_and_cuts_it_to_the_title() -> None:
    band = (10.0, 30.0)
    assert title_crumb_box(100.0, 50.0, 8.0, (90.0, 400.0), band) == (96.0, 10.0, 58.0, 20.0)
    # Scrolled partly out of view: only the visible part takes the pointer.
    assert title_crumb_box(70.0, 50.0, 8.0, (90.0, 400.0), band) == (90.0, 10.0, 34.0, 20.0)
    # Scrolled fully out of view: no link.
    assert title_crumb_box(20.0, 50.0, 8.0, (90.0, 400.0), band) is None


def test_tab_labels_drop_only_the_tab_with_an_empty_compact_label() -> None:
    tabs = (PageTab("a", "Main", False, compact=""), PageTab("b", "Mixer", True))
    # Main is 6 wide with its spaces, Mixer 7, and the gap 2.
    assert tab_labels(tabs, 15.0, len, 1.0, 2.0) == ("Main", "Mixer")
    assert tab_labels(tabs, 14.0, len, 1.0, 2.0) == ("", "Mixer")


def test_tab_labels_fall_back_to_compact_when_full_labels_do_not_fit() -> None:
    tabs = (
        PageTab("a", "1 Drums", True, compact="1"),
        PageTab("b", "2 Bass", False, compact="2"),
    )

    def width(text: str) -> float:
        return float(len(text))

    # Each label with a space either side, one gap apart: 9 + 2 + 8.
    assert tab_labels(tabs, 19.0, width, 1.0, 2.0) == ("1 Drums", "2 Bass")
    assert tab_labels(tabs, 18.0, width, 1.0, 2.0) == ("1", "2")
    plain = (PageTab("c", "Mixer", False),)
    assert tab_labels(plain, 0.0, width, 1.0, 2.0) == ("Mixer",)
