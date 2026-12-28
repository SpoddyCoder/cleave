"""Navigator model: roots, child pages, expansion, and tree keys."""

from __future__ import annotations

from pathlib import Path

import pygame

from cleave.preset_playlist import PresetPlaylist
from cleave.stems import StemSource
from cleave.viz.editor_mode_controls import curation_focus_slot
from cleave.viz.navigator import (
    TOGGLE_ENABLED,
    TOGGLE_LAYOUT_MODE,
    TOGGLE_LOCK,
    TOGGLE_PREVIEW,
    TOGGLE_SOLO,
    NavToggle,
    TOP_LEVEL_IDS,
    build_navigator,
    ancestor_ids,
    initial_expanded_ids,
    initial_selected_id,
    layer_node_id,
    layer_page_node_id,
    layer_page_of,
    layer_slot_of,
    navigator_row_bright,
    navigator_row_text_color,
    navigator_tree_rails,
    PageStatus,
    PageTab,
    page_tabs,
    page_status,
    page_toggles,
    parent_id_of,
    root_id,
    timeline_row_node_id,
    visible_top_level_ids,
)
from cleave.viz.session import LayerRuntime, TuningSession
from cleave.viz.theme import palette
from cleave.viz.shell_focus import ShellRegion
from tests.support.viz import (
    keydown,
    make_controls,
)
from tests.support.preset_list import entries


def _session() -> TuningSession:
    return TuningSession(layer_z_order=[])


def _layer(
    stem: StemSource,
    *,
    locked: bool = False,
    enabled: bool = True,
) -> LayerRuntime:
    # A preset file that exists, so the layer has no problem to flag.
    preset = Path(__file__)
    return LayerRuntime(
        playlist=PresetPlaylist(
            current_dir=preset.parent, paths=(preset,), index=0
        ),
        browse_floor=preset.parent,
        stem=stem,
        locked=locked,
        enabled=enabled,
    )


def _two_layers() -> TuningSession:
    return TuningSession(
        layer_z_order=["layer_2", "layer_1"],
        layers={
            "layer_1": _layer("bass"),
            "layer_2": _layer("drums"),
        },
    )


def _all_open(session: TuningSession) -> set[str]:
    return set(TOP_LEVEL_IDS) | {layer_node_id(s) for s in session.layer_z_order}


def test_tree_rails_mark_tees_and_closing_elbows() -> None:
    session = _session()
    nodes = build_navigator(session, {"overlay", "layers"})
    rails = dict(zip((node.id for node in nodes), navigator_tree_rails(nodes)))

    assert rails["overlay"] == ()
    assert rails["overlay.opening_card"] == (True,)
    assert rails["overlay.closing_card"] == (True,)
    assert rails["overlay.text_layers"] == (False,)
    assert rails["layers"] == ()


def test_only_the_last_overlay_page_hangs_its_twisty() -> None:
    """A hung twisty stands in for the row's connector, so nothing may follow it."""
    nodes = build_navigator(_session(), TOP_LEVEL_IDS)
    rails = dict(zip((node.id for node in nodes), navigator_tree_rails(nodes)))

    hung = [node for node in nodes if node.hang_twisty]
    assert [node.id for node in hung] == ["overlay.text_layers"]
    assert rails["overlay.text_layers"] == (False,)


def test_tree_rails_carry_the_outer_branch_past_nested_pages() -> None:
    session = _two_layers()
    first, second = session.layer_z_order
    nodes = build_navigator(session, _all_open(session))
    rails = dict(zip((node.id for node in nodes), navigator_tree_rails(nodes)))

    assert rails[layer_node_id(first)] == (True,)
    assert rails[layer_page_node_id(first, "milkdrop_preset")] == (True, True)
    assert rails[layer_page_node_id(first, "effects")] == (True, True)
    assert rails[layer_page_node_id(first, "placement")] == (True, False)
    assert rails[layer_node_id(second)] == (False,)
    assert rails[layer_page_node_id(second, "milkdrop_preset")] == (False, True)
    assert rails[layer_page_node_id(second, "effects")] == (False, True)
    assert rails[layer_page_node_id(second, "placement")] == (False, False)


def test_top_level_order_and_labels() -> None:
    session = _session()
    top = tuple(
        node for node in build_navigator(session, frozenset()) if node.depth == 0
    )

    assert TOP_LEVEL_IDS == (
        "layout",
        "layers",
        "timeline",
        "post_fx",
        "overlay",
    )
    assert visible_top_level_ids(session) == TOP_LEVEL_IDS
    assert tuple(node.id for node in top) == TOP_LEVEL_IDS
    assert tuple(node.label for node in top) == (
        "Layout",
        "Layers",
        "Timeline",
        "Post-FX",
        "Overlay",
    )
    # The mode follows the label, as Layout: stack; the label stays the name.
    assert top[0].label_value == "STACK"
    # Closed, Layers and Timeline add nothing; Overlay and Post-FX may count
    # their switches (test_navigator_follow).
    assert all(node.label_value == "" for node in top[1:3])
    assert all(node.expandable for node in top)
    session.layout.mode = "split"
    layout = next(node for node in build_navigator(session, frozenset()) if node.id == "layout")
    assert layout.label_value == "SPLIT"


def test_full_tree_order_and_labels() -> None:
    session = _two_layers()
    session.layers["layer_2"].preset_switching_trigger = "timer"
    session.layout.mode = "split"
    nodes = build_navigator(session, _all_open(session) | {layer_node_id("layer_2")})

    assert tuple(node.label for node in nodes) == (
        "Layout",
        "Mixer",
        "Regions",
        "Layers",
        "1  Drums",
        "Milkdrop Preset",
        "Preset List",
        "Effects",
        "Placement",
        "2  Bass",
        "Milkdrop Preset",
        "Effects",
        "Placement",
        "Timeline",
        "Beat / Bar Grid",
        "Clip Cuts",
        "Song Markers",
        "Post-FX",
        "Mirror",
        "Bloom",
        "Colour",
        "Fade",
        "Overlay",
        "Opening Card",
        "Closing Card",
        "Text Layers",
    )
    assert "render" not in {node.id for node in nodes}


def test_layout_lists_the_page_for_its_mode() -> None:
    session = _two_layers()
    session.layout.mode = "stack"
    nodes = build_navigator(session, _all_open(session))
    ids = [node.id for node in nodes]
    assert ids.index("layout.mixer") < ids.index("layout.washout_guards")
    assert "layout.regions" not in ids
    session.layout.mode = "split"
    ids = [node.id for node in build_navigator(session, _all_open(session))]
    assert "layout.regions" in ids
    assert ids.index("layout.mixer") < ids.index("layout.regions")
    assert "layout.washout_guards" not in ids
    labels = [node.label for node in build_navigator(session, _all_open(session))]
    assert "Effects" in labels


def test_default_tree_opens_only_layers() -> None:
    nodes = build_navigator(_two_layers())
    assert tuple(node.id for node in nodes) == (
        "layout",
        "layers",
        layer_node_id("layer_2"),
        layer_node_id("layer_1"),
        "timeline",
        "post_fx",
        "overlay",
    )


def _all_switches_off(session: TuningSession) -> TuningSession:
    session.overlays.opening_card.enabled = False
    session.overlays.closing_card.enabled = False
    session.post_fx.fade.enabled = False
    session.layout.highlight_rolloff.enabled = False
    session.layout.chroma_boost.enabled = False
    session.layout.limiter.enabled = False
    session.layout.mode = "stack"
    session.timeline.enabled = False
    return session


def test_initial_tree_opens_only_layers_when_everything_is_off() -> None:
    session = _all_switches_off(_two_layers())
    assert initial_expanded_ids(session) == {"layers", "layout"}


def test_initial_tree_opens_roots_that_are_on() -> None:
    session = _all_switches_off(_two_layers())
    session.layout.mode = "split"
    session.timeline.enabled = True
    assert initial_expanded_ids(session) == {"layers", "layout", "timeline"}


def test_initial_tree_opens_roots_with_a_child_that_is_on() -> None:
    session = _all_switches_off(_two_layers())
    session.overlays.closing_card.enabled = True
    session.post_fx.fade.enabled = True
    assert initial_expanded_ids(session) == {"layers", "layout", "overlay", "post_fx"}


def test_controls_start_with_the_initial_tree() -> None:
    controls = make_controls()
    assert controls.shell_focus.nav_expanded == set(
        initial_expanded_ids(controls.session)
    )


def test_a_project_opens_on_the_mixer_in_either_layout() -> None:
    session = _two_layers()
    session.layout.mode = "stack"
    assert initial_selected_id(session) == "layout.mixer"
    session.layout.mode = "split"
    assert initial_selected_id(session) == "layout.mixer"


def test_controls_start_on_the_initial_page() -> None:
    controls = make_controls()
    assert controls.shell_focus.selected_id == initial_selected_id(controls.session)


def test_node_id_helpers() -> None:
    page = layer_page_node_id("layer_1", "effects")
    assert page == "layer:layer_1:effects"
    assert layer_slot_of(page) == "layer_1"
    assert layer_slot_of(layer_node_id("layer_1")) == "layer_1"
    assert layer_slot_of("settings") is None
    assert layer_page_of(page) == "effects"
    assert layer_page_of(layer_node_id("layer_1")) is None
    assert parent_id_of(page) == layer_node_id("layer_1")
    assert parent_id_of(layer_node_id("layer_1")) == "layers"
    assert parent_id_of("post_fx.fade") == "post_fx"
    assert parent_id_of("post_fx") is None
    assert root_id(page) == "layers"
    assert root_id("timeline.grid") == "timeline"
    assert root_id("layout") == "layout"
    assert ancestor_ids(page) == {layer_node_id("layer_1"), "layers"}
    assert ancestor_ids("settings") == set()


def test_song_markers_has_no_badge() -> None:
    session = _session()
    markers = next(
        node
        for node in build_navigator(session, {"timeline"})
        if node.id == "timeline.song_markers"
    )
    assert markers.parent_id == "timeline"
    assert markers.depth == 1

    session.song_markers.times = [1.0, 4.5, 9.0]
    nodes = {node.id: node for node in build_navigator(session, {"timeline"})}


def test_preset_curation_keeps_only_layers() -> None:
    session = _session()
    session.settings.editor_mode = "preset_curation"
    nodes = build_navigator(session, frozenset())

    assert visible_top_level_ids(session) == ("layers",)
    assert tuple(node.id for node in nodes) == ("layers",)
    assert nodes[0].expandable is True


def test_layer_children_follow_z_order() -> None:
    nodes = build_navigator(_two_layers(), {"layers"})
    children = tuple(node for node in nodes if node.parent_id == "layers")

    assert tuple(node.slot for node in children) == ("layer_2", "layer_1")
    assert tuple(node.label for node in children) == ("1  Drums", "2  Bass")
    assert all(node.depth == 1 for node in children)
    assert all(node.expandable for node in children)


def test_roots_and_layer_rows_are_bright_but_not_their_children() -> None:
    open_id = layer_node_id("layer_1")
    nodes = build_navigator(_two_layers(), {"layers", "post_fx", open_id})

    for node in nodes:
        expected = node.depth == 0 or node.parent_id == "layers"
        assert navigator_row_bright(node) is expected
    assert any(node.depth == 1 and not navigator_row_bright(node) for node in nodes)
    assert any(node.depth == 2 and not navigator_row_bright(node) for node in nodes)


def test_selected_row_text_is_value_unless_moving() -> None:
    open_id = layer_node_id("layer_1")
    nodes = build_navigator(_two_layers(), {"layers", "post_fx", open_id})

    for node in nodes:
        assert navigator_row_text_color(node, selected=True, moving=False) == palette().value
        assert navigator_row_text_color(node, selected=True, moving=True) == palette().move_mode
        expected = palette().value if navigator_row_bright(node) else palette().label
        assert navigator_row_text_color(node, selected=False, moving=False) == expected


def test_open_layer_shows_its_pages_only() -> None:
    open_id = layer_node_id("layer_1")
    session = _two_layers()
    session.layers["layer_1"].preset_switching_trigger = "timer"
    nodes = build_navigator(session, {"layers", open_id})
    pages = tuple(node for node in nodes if node.depth == 2)

    assert tuple(node.id for node in pages) == (
        layer_page_node_id("layer_1", "milkdrop_preset"),
        layer_page_node_id("layer_1", "effects"),
        layer_page_node_id("layer_1", "placement"),
    )
    assert all(node.parent_id == open_id for node in pages)
    assert all(node.slot == "layer_1" for node in pages)


def test_preset_list_page_nests_under_milkdrop_preset() -> None:
    switching_id = layer_page_node_id("layer_1", "milkdrop_preset")
    list_id = layer_page_node_id("layer_1", "preset_list")
    session = _two_layers()
    session.layers["layer_1"].preset_switching_trigger = "timer"
    nodes = build_navigator(session, {"layers", layer_node_id("layer_1")})
    ids = [node.id for node in nodes]
    by_id = {node.id: node for node in nodes}

    assert ids.index(list_id) == ids.index(switching_id) + 1
    assert by_id[list_id].depth == 3
    assert by_id[list_id].parent_id == switching_id
    assert by_id[switching_id].expandable is False
    assert parent_id_of(list_id) == switching_id
    assert ancestor_ids(list_id) == {
        "layers",
        layer_node_id("layer_1"),
        switching_id,
    }


def test_preset_list_page_hides_while_switching_is_off() -> None:
    open_id = layer_node_id("layer_1")
    nodes = build_navigator(_two_layers(), {"layers", open_id})
    assert layer_page_node_id("layer_1", "preset_list") not in {
        node.id for node in nodes
    }


def test_collapsed_tree_is_roots_only() -> None:
    nodes = build_navigator(_two_layers(), expanded=frozenset())
    assert tuple(node.id for node in nodes) == TOP_LEVEL_IDS


def test_curation_shows_only_the_focus_layer_without_pages() -> None:
    session = TuningSession(
        layer_z_order=["layer_2", "layer_1"],
        layers={
            "layer_1": _layer("bass"),
            "layer_2": _layer("vocals", locked=True),
        },
    )
    session.settings.editor_mode = "preset_curation"
    focus_id = layer_node_id("layer_2")
    nodes = build_navigator(session, {"layers", focus_id})
    children = tuple(node for node in nodes if node.parent_id == "layers")

    assert curation_focus_slot(session) == "layer_2"
    assert tuple(node.id for node in children) == (focus_id,)
    assert children[0].label == "1  Vocals"
    assert children[0].toggles == (NavToggle(TOGGLE_LOCK, True),)
    # The page has no icon line there, and still says why it refuses edits.
    assert page_toggles(session, focus_id) == ()
    assert page_status(session, focus_id).locked_by == "1 Vocals"
    assert children[0].expandable is False
    assert children[0].draggable is False
    assert not any(node.depth == 2 for node in nodes)


def _toggles(node) -> dict[str, NavToggle]:
    return {toggle.id: toggle for toggle in node.toggles}


def test_root_toggles_follow_session_and_replace_marks() -> None:
    session = _session()
    session.overlays.opening_card.enabled = False
    session.overlays.closing_card.enabled = False
    session.layout.mode = "stack"
    session.timeline.enabled = False
    session.overlay_preview = True
    session.overlays.locked = True
    session.post_fx.locked = True
    session.layout.locked = True
    session.timeline.locked = True
    nodes = {node.id: node for node in build_navigator(session)}

    overlay = _toggles(nodes["overlay"])
    assert tuple(overlay) == (TOGGLE_PREVIEW, TOGGLE_LOCK)
    assert overlay[TOGGLE_PREVIEW] == NavToggle(TOGGLE_PREVIEW, True)
    assert overlay[TOGGLE_LOCK] == NavToggle(TOGGLE_LOCK, True)
    assert _toggles(nodes["post_fx"]) == {TOGGLE_LOCK: NavToggle(TOGGLE_LOCK, True)}
    # Layout is never off: a stack / split switch left of its lock, with the
    # mode after its name.
    assert _toggles(nodes["layout"]) == {
        TOGGLE_LAYOUT_MODE: NavToggle(TOGGLE_LAYOUT_MODE, False, True),
        TOGGLE_LOCK: NavToggle(TOGGLE_LOCK, True),
    }
    assert nodes["layout"].label_value == "STACK"
    toggles = _toggles(nodes["timeline"])
    assert tuple(toggles) == (TOGGLE_ENABLED, TOGGLE_LOCK)
    assert toggles[TOGGLE_ENABLED] == NavToggle(TOGGLE_ENABLED, False, True)
    assert toggles[TOGGLE_LOCK] == NavToggle(TOGGLE_LOCK, True)


def test_cards_have_their_own_enabled_toggle() -> None:
    session = _session()
    session.overlays.opening_card.enabled = False
    nodes = {node.id: node for node in build_navigator(session, {"overlay"})}

    assert nodes["overlay.opening_card"].toggles == (
        NavToggle(TOGGLE_ENABLED, False),
    )
    assert nodes["overlay.closing_card"].toggles == (
        NavToggle(TOGGLE_ENABLED, True),
    )


def test_other_pages_have_no_toggles() -> None:
    session = _session()
    expanded = {"layers", "post_fx", "settings", layer_node_id("layer_1")}
    nodes = build_navigator(session, expanded)
    with_toggles = {node.id for node in nodes if node.toggles}
    assert with_toggles == {
        "layers",
        "overlay",
        "post_fx",
        "layout",
        "timeline",
        "post_fx.fade",
        "post_fx.bloom",
        "post_fx.mirror",
        "post_fx.colour",
        *(layer_node_id(slot) for slot in session.layer_z_order),
    }


def test_layer_lock_and_visibility_badges() -> None:
    session = TuningSession(
        layer_z_order=["layer_1", "layer_2", "layer_3"],
        layers={
            "layer_1": _layer("drums", locked=True),
            "layer_2": _layer("bass", enabled=False),
            "layer_3": _layer("vocals", enabled=False),
        },
        solo_slot="layer_3",
    )
    # The timeline owns layer visibility while it is on: a press is refused.
    assert session.timeline.enabled is True
    nodes = {node.id: node for node in build_navigator(session, {"layers"})}
    assert nodes[layer_node_id("layer_2")].toggles[0] == NavToggle(
        TOGGLE_ENABLED, False, inert=True, detail="Hidden while 3 Vocals is soloed"
    )
    session.timeline.enabled = False
    nodes = {node.id: node for node in build_navigator(session, {"layers"})}

    assert nodes[layer_node_id("layer_1")].toggles == (
        NavToggle(
            TOGGLE_ENABLED, True, True, detail="Hidden while 3 Vocals is soloed"
        ),
        NavToggle(TOGGLE_SOLO, False),
        NavToggle(TOGGLE_LOCK, True),
    )
    assert nodes[layer_node_id("layer_2")].toggles == (
        NavToggle(TOGGLE_ENABLED, False),
        NavToggle(TOGGLE_SOLO, False),
        NavToggle(TOGGLE_LOCK, False),
    )
    assert nodes[layer_node_id("layer_3")].toggles[1] == NavToggle(TOGGLE_SOLO, True)


def test_select_opens_ancestors_and_closes_nothing() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    focus = controls.shell_focus
    nav = controls.navigator
    focus.nav_expanded = {"timeline"}

    nav.select("post_fx.fade")
    assert focus.nav_expanded == {"timeline", "post_fx"}

    page = layer_page_node_id("layer_2", "effects")
    nav.select(page)
    assert focus.selected_id == page
    assert focus.nav_expanded == {
        "timeline",
        "post_fx",
        "layers",
        layer_node_id("layer_2"),
    }


def test_select_does_not_open_the_selected_node() -> None:
    controls = make_controls(("layer_1",))
    focus = controls.shell_focus
    focus.nav_expanded = set()

    controls.navigator.select("overlay")
    assert focus.nav_expanded == set()
    controls.navigator.select(layer_node_id("layer_1"))
    assert focus.nav_expanded == {"layers"}


def test_tree_up_down_does_not_wrap() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    focus = controls.shell_focus
    nav = controls.navigator
    focus.region = ShellRegion.NAVIGATOR

    for _ in range(60):
        nav.handle_keydown(keydown(pygame.K_UP))
    assert focus.selected_id == "layout"

    seen = [focus.selected_id]
    for _ in range(60):
        nav.handle_keydown(keydown(pygame.K_DOWN))
        if focus.selected_id == seen[-1]:
            break
        seen.append(focus.selected_id)
        assert focus.region is ShellRegion.NAVIGATOR

    assert seen == [node.id for node in build_navigator(controls.session, focus.nav_expanded)]
    last = "overlay.text_layers"
    assert seen[-1] == last
    nav.handle_keydown(keydown(pygame.K_DOWN))
    assert focus.selected_id == last


def test_left_right_expand_move_collapse_and_parent() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    focus = controls.shell_focus
    focus.nav_expanded.clear()
    focus.selected_id = "layers"
    focus.region = ShellRegion.NAVIGATOR
    nav = controls.navigator

    nav.handle_keydown(keydown(pygame.K_RIGHT))
    assert focus.selected_id == "layers"
    assert focus.nav_expanded == {"layers"}

    nav.handle_keydown(keydown(pygame.K_RIGHT))
    assert focus.selected_id == layer_node_id("layer_1")
    assert focus.nav_expanded == {"layers"}

    nav.handle_keydown(keydown(pygame.K_RIGHT))
    assert focus.selected_id == layer_node_id("layer_1")
    assert focus.nav_expanded == {"layers", layer_node_id("layer_1")}

    nav.handle_keydown(keydown(pygame.K_LEFT))
    assert focus.selected_id == layer_node_id("layer_1")
    assert layer_node_id("layer_1") not in focus.nav_expanded

    nav.handle_keydown(keydown(pygame.K_LEFT))
    assert focus.selected_id == "layers"
    assert "layers" in focus.nav_expanded

    nav.handle_keydown(keydown(pygame.K_LEFT))
    assert focus.selected_id == "layers"
    assert "layers" not in focus.nav_expanded

    nav.handle_keydown(keydown(pygame.K_LEFT))
    assert focus.selected_id == "layers"
    assert focus.region is ShellRegion.NAVIGATOR


def test_layer_rows_are_draggable_unless_locked() -> None:
    session = TuningSession(
        layer_z_order=["layer_2", "layer_1"],
        layers={
            "layer_1": _layer("bass"),
            "layer_2": _layer("vocals", locked=True),
        },
    )
    nodes = build_navigator(session, {"layers"})
    rows = {node.slot: node for node in nodes if node.parent_id == "layers"}

    assert all(node.draggable for node in rows.values())
    assert rows["layer_1"].drag_blocked is False
    assert rows["layer_2"].drag_blocked is True
    assert not any(node.draggable for node in nodes if node.parent_id != "layers")


def test_page_status_names_the_nearest_off_and_locked_owner() -> None:
    session = TuningSession(
        layer_z_order=["layer_1"],
        layers={"layer_1": _layer("drums", enabled=False, locked=True)},
    )
    effects = layer_page_node_id("layer_1", "effects")
    layer_node = next(
        node
        for node in build_navigator(session)
        if node.id == layer_node_id("layer_1")
    )
    layer_name = " ".join(layer_node.label.split())
    # The timeline owns layer visibility, so the layer's switch does not count.
    assert page_status(session, effects) == PageStatus(locked_by=layer_name)
    # A navigator built with the page showing answers without a rebuild; one
    # that does not hold the page is ignored.
    opened = build_navigator(session, {"layers", layer_node_id("layer_1")})
    assert page_status(session, effects, opened) == PageStatus(
        locked_by=layer_name
    )
    assert page_status(session, effects, build_navigator(session)) == PageStatus(
        locked_by=layer_name
    )
    session.timeline.enabled = False
    assert page_status(session, layer_node_id("layer_1")) == PageStatus(
        off_by=layer_name, locked_by=layer_name
    )
    assert page_status(session, effects).off_by == layer_name
    assert page_status(session, timeline_row_node_id("layer_1")) == PageStatus(
        off_by="Timeline"
    )
    assert page_status(session, "timeline.grid").off_by == "Timeline"

    assert page_status(session, "post_fx.fade") == PageStatus()
    session.post_fx.fade.enabled = False
    session.post_fx.locked = True
    assert page_status(session, "post_fx.fade") == PageStatus(
        off_by="Fade", locked_by="Post-FX"
    )
    assert page_status(session, "post_fx").off_by is None

    session.overlays.opening_card.enabled = False
    assert page_status(session, "overlay").off_by is None
    assert page_status(session, "overlay.opening_card").off_by == "Opening Card"
    assert page_status(session, "overlay.closing_card") == PageStatus()
    session.overlays.locked = True
    assert page_status(session, "overlay.closing_card").locked_by == "Overlay"
    assert page_status(session, "settings.ui") == PageStatus()


def test_page_toggles_come_from_the_nearest_owner() -> None:
    session = TuningSession(
        layer_z_order=["layer_1"],
        layers={"layer_1": _layer("drums", locked=True)},
    )

    def owners(node_id: str) -> list[tuple[str, str]]:
        return [(item.toggle.id, item.owner_id) for item in page_toggles(session, node_id)]

    assert owners("post_fx.fade") == [
        (TOGGLE_ENABLED, "post_fx.fade"),
        (TOGGLE_LOCK, "post_fx"),
    ]
    assert owners("overlay.opening_card") == [
        (TOGGLE_ENABLED, "overlay.opening_card"),
        (TOGGLE_PREVIEW, "overlay"),
        (TOGGLE_LOCK, "overlay"),
    ]
    assert owners("overlay") == [(TOGGLE_PREVIEW, "overlay"), (TOGGLE_LOCK, "overlay")]
    effects = layer_page_node_id("layer_1", "effects")
    layer = layer_node_id("layer_1")
    assert owners(effects) == [
        (TOGGLE_ENABLED, layer),
        (TOGGLE_SOLO, layer),
        (TOGGLE_LOCK, layer),
    ]
    assert owners(layer) == owners(effects)
    lock = page_toggles(session, effects)[2]
    assert lock.toggle.active and lock.owner_label.startswith("1")
    assert owners(timeline_row_node_id("layer_1")) == [
        (TOGGLE_ENABLED, "timeline"),
        (TOGGLE_LOCK, "timeline"),
    ]
    # Layout's child pages each belong to one mode, so they take Layout's
    # lock but not its stack / split switch, except the Mixer, listed in
    # both; Washout Guards adds its own.
    assert owners("layout") == [(TOGGLE_LAYOUT_MODE, "layout"), (TOGGLE_LOCK, "layout")]
    assert owners("layout.washout_guards") == [
        (TOGGLE_ENABLED, "layout.washout_guards"),
        (TOGGLE_LOCK, "layout"),
    ]
    assert owners("layout.mixer") == [(TOGGLE_LAYOUT_MODE, "layout"), (TOGGLE_LOCK, "layout")]
    session.layout.mode = "split"
    assert owners("layout.regions") == [(TOGGLE_LOCK, "layout")]
    session.layout.mode = "stack"
    assert owners("layers") == []
    assert owners("settings.ui") == []


def test_post_fx_child_toggles_follow_their_switches() -> None:
    session = _session()
    session.post_fx.fade.enabled = False
    session.post_fx.locked = True
    nodes = {node.id: node for node in build_navigator(session, {"post_fx"})}
    assert nodes["post_fx.fade"].toggles == (NavToggle(TOGGLE_ENABLED, False, True),)
    assert nodes["post_fx.bloom"].toggles == (NavToggle(TOGGLE_ENABLED, False, True),)
    session.post_fx.bloom.enabled = True
    nodes = {node.id: node for node in build_navigator(session, {"post_fx"})}
    assert nodes["post_fx.bloom"].toggles == (NavToggle(TOGGLE_ENABLED, True, True),)
    assert nodes["post_fx.mirror"].toggles == (NavToggle(TOGGLE_ENABLED, False, True),)
    session.post_fx.mirror.enabled = True
    nodes = {node.id: node for node in build_navigator(session, {"post_fx"})}
    assert nodes["post_fx.mirror"].toggles == (NavToggle(TOGGLE_ENABLED, True, True),)
    assert nodes["post_fx.colour"].toggles == (NavToggle(TOGGLE_ENABLED, False, True),)
    session.post_fx.colour.enabled = True
    nodes = {node.id: node for node in build_navigator(session, {"post_fx"})}
    assert nodes["post_fx.colour"].toggles == (NavToggle(TOGGLE_ENABLED, True, True),)


def test_initial_tree_opens_post_fx_when_bloom_is_on() -> None:
    session = _all_switches_off(_two_layers())
    session.post_fx.bloom.enabled = True
    assert initial_expanded_ids(session) == {"layers", "layout", "post_fx"}


def test_initial_tree_opens_post_fx_when_mirror_is_on() -> None:
    session = _all_switches_off(_two_layers())
    session.post_fx.mirror.enabled = True
    assert initial_expanded_ids(session) == {"layers", "layout", "post_fx"}


def test_washout_guards_toggle_follows_its_switch() -> None:
    session = _session()
    session.layout.washout_guards = False
    session.layout.locked = True
    nodes = {node.id: node for node in build_navigator(session, {"layout"})}
    assert nodes["layout.washout_guards"].toggles == (
        NavToggle(TOGGLE_ENABLED, False, True),
    )


def test_held_switching_adds_a_hold_toggle_to_the_layer() -> None:
    from cleave.viz.navigator import TOGGLE_HOLD

    session = TuningSession(
        layer_z_order=["layer_1"],
        layers={"layer_1": _layer("drums")},
    )
    layer = session.layers["layer_1"]
    layer.preset_switching = "on"
    layer.preset_list = entries(str(Path(__file__)))
    node_id = layer_node_id("layer_1")

    def toggle_ids() -> tuple[str, ...]:
        nodes = {node.id: node for node in build_navigator(session, {"layers"})}
        return tuple(_toggles(nodes[node_id]))

    assert TOGGLE_HOLD not in toggle_ids()
    layer.switching_paused = True
    assert toggle_ids() == (TOGGLE_HOLD, TOGGLE_ENABLED, TOGGLE_SOLO, TOGGLE_LOCK)
    effects = layer_page_node_id("layer_1", "effects")
    first = page_toggles(session, effects)[0]
    assert first.toggle == NavToggle(
        TOGGLE_HOLD,
        True,
        False,
        detail="1 Drums is previewing presets: click to resume preset switching.",
    )
    assert first.owner_id == node_id

    layer.locked = True
    nodes = {node.id: node for node in build_navigator(session, {"layers"})}
    assert _toggles(nodes[node_id])[TOGGLE_HOLD].blocked is True

    layer.preset_switching = "off"
    assert TOGGLE_HOLD not in toggle_ids()


def _tabs(session: TuningSession, node_id: str) -> list[tuple[str, str, bool]]:
    return [(tab.page_id, tab.label, tab.active) for tab in page_tabs(session, node_id)]


def test_page_tabs_name_each_roots_pages() -> None:
    session = _session()

    assert _tabs(session, "layout") == [
        ("layout", "Main", True),
        ("layout.mixer", "Mixer", False),
        ("layout.washout_guards", "Guards", False),
    ]
    assert _tabs(session, "timeline") == [
        ("timeline", "Main", True),
        ("timeline.grid", "Grid", False),
        ("timeline.clip_cuts", "Cuts", False),
        ("timeline.song_markers", "Markers", False),
    ]
    assert _tabs(session, "post_fx") == [
        ("post_fx", "Main", True),
        ("post_fx.mirror", "Mirror", False),
        ("post_fx.bloom", "Bloom", False),
        ("post_fx.colour", "Colour", False),
        ("post_fx.fade", "Fade", False),
    ]
    assert _tabs(session, "overlay") == [
        ("overlay", "Main", True),
        ("overlay.opening_card", "Opening", False),
        ("overlay.closing_card", "Closing", False),
        ("overlay.text_layers", "Text", False),
    ]


def test_layers_tabs_name_each_layer_in_stack_order() -> None:
    session = _two_layers()

    assert page_tabs(session, "layers") == (
        PageTab(layer_node_id("layer_2"), "1 Drums", False, compact="1"),
        PageTab(layer_node_id("layer_1"), "2 Bass", False, compact="2"),
    )

    session.settings.editor_mode = "preset_curation"
    assert _tabs(session, "layers") == []


def test_page_tabs_stay_on_child_pages_with_the_open_one_active() -> None:
    session = _session()

    assert _tabs(session, "layout.mixer") == [
        ("layout", "Main", False),
        ("layout.mixer", "Mixer", True),
        ("layout.washout_guards", "Guards", False),
    ]
    assert [tab.active for tab in page_tabs(session, "timeline.song_markers")] == [
        False,
        False,
        False,
        True,
    ]


def test_page_tabs_follow_the_layout_mode() -> None:
    session = _session()
    session.layout.mode = "split"

    assert _tabs(session, "layout.regions") == [
        ("layout", "Main", False),
        ("layout.mixer", "Mixer", False),
        ("layout.regions", "Regions", True),
    ]


def test_layer_tabs_list_the_preset_list_only_while_switching() -> None:
    session = _two_layers()
    layer = layer_node_id("layer_1")
    preset = layer_page_node_id("layer_1", "milkdrop_preset")
    preset_list = layer_page_node_id("layer_1", "preset_list")

    effects = layer_page_node_id("layer_1", "effects")
    placement = layer_page_node_id("layer_1", "placement")

    assert page_tabs(session, layer) == (
        PageTab(layer, "Main", True, compact=""),
        PageTab(preset, "Preset", False),
        PageTab(effects, "Effects", False),
        PageTab(placement, "Placement", False),
    )
    session.layers["layer_1"].preset_switching_trigger = "timer"
    assert page_tabs(session, preset_list) == (
        PageTab(layer, "Main", False, compact=""),
        PageTab(preset, "Preset", False),
        PageTab(preset_list, "List", True),
        PageTab(effects, "Effects", False),
        PageTab(placement, "Placement", False),
    )
    assert [tab.active for tab in page_tabs(session, effects)] == [
        False,
        False,
        False,
        True,
        False,
    ]


def test_strip_row_and_config_pages_have_no_tabs() -> None:
    session = _two_layers()

    assert page_tabs(session, timeline_row_node_id("layer_1")) == ()
    assert page_tabs(session, "settings.preview") == ()
