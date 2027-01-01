"""Navigator model: roots, child pages, expansion, and tree keys."""

from __future__ import annotations

from pathlib import Path

import pygame

from cleave.layer_order import POST_FX_LINE
from cleave.viz.session import set_layer_order
from cleave.preset_playlist import PresetPlaylist
from cleave.stems import StemSource
from cleave.viz.editor_mode_controls import curation_focus_slot
from cleave.viz.navigator import (
    POST_FX_LINE_ID,
    TOGGLE_ADD,
    TOGGLE_ENABLED,
    TOGGLE_LOCK,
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
from cleave.viz.shell_navigator import navigator_toggle_tooltip
from cleave.viz.strip_rows import GUARDS_IDLE_REASON, layer_rows, strip_row_keys
from tests.support.text_cards import (
    CARD_1,
    CARD_2,
    add_cards,
    card,
    lock_text,
    text_page_ids,
)
from tests.support.viz import (
    keydown,
    make_controls,
)
from tests.support.preset_list import entries


def _with_cards(session: TuningSession) -> TuningSession:
    add_cards(session)
    return session


def _session() -> TuningSession:
    return _with_cards(TuningSession(layer_order=[]))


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
    return _with_cards(
        TuningSession(
            layer_order=["layer_2", "layer_1"],
            layers={
                "layer_1": _layer("bass"),
                "layer_2": _layer("drums"),
            },
        )
    )


def _all_open(session: TuningSession) -> set[str]:
    return set(TOP_LEVEL_IDS) | {layer_node_id(s) for s in session.layer_z_order}


def test_tree_rails_mark_tees_and_closing_elbows() -> None:
    session = _two_layers()
    nodes = build_navigator(session, {"layers", "post_fx"})
    rails = dict(zip((node.id for node in nodes), navigator_tree_rails(nodes)))

    assert rails["layers"] == ()
    assert rails[f"layers.{CARD_1}"] == (True,)
    # The visualizers follow in the same list.
    assert rails[f"layers.{CARD_2}"] == (True,)
    assert rails[layer_node_id("layer_1")] == (False,)
    assert rails["post_fx.fade"] == (False,)


def test_the_post_fx_line_has_a_row_wherever_it_is() -> None:
    session = _two_layers()

    def ids() -> list[str]:
        return [node.id for node in build_navigator(session, {"layers"})]

    assert ids().index(POST_FX_LINE_ID) == ids().index(f"layers.{CARD_2}") + 1
    set_layer_order(session, ["layer_2", CARD_1, "layer_1", CARD_2, POST_FX_LINE])
    assert ids().index(POST_FX_LINE_ID) == ids().index(f"layers.{CARD_2}") + 1
    line = next(node for node in build_navigator(session, {"layers"}) if node.is_line)
    assert line.label == "Post-FX applies below"
    assert (line.row_key, line.drag_key) == (None, POST_FX_LINE)
    assert line.draggable and not line.drag_blocked
    session.post_fx.locked = True
    line = next(node for node in build_navigator(session, {"layers"}) if node.is_line)
    assert line.drag_blocked
    session.settings.editor_mode = "preset_curation"
    assert POST_FX_LINE_ID not in ids()


def test_the_line_is_dim_while_no_effect_is_on() -> None:
    session = _two_layers()

    def dimmed() -> bool:
        nodes = build_navigator(session, {"layers"})
        return next(node.dimmed for node in nodes if node.is_line)

    for name in ("mirror", "bloom", "colour", "fade"):
        getattr(session.post_fx, name).enabled = False
    assert dimmed()
    session.post_fx.bloom.enabled = True
    assert not dimmed()


def test_the_navigator_and_the_strip_list_the_same_layers() -> None:
    session = _two_layers()

    def listed() -> list[str]:
        nodes = build_navigator(session, _all_open(session))
        return [node.row_key for node in nodes if node.row_key is not None]

    assert listed() == [CARD_1, CARD_2, "layer_2", "layer_1"]
    assert listed() == list(strip_row_keys(session))
    assert listed() == [row.key for row in layer_rows(session)]
    set_layer_order(
        session, [CARD_2, CARD_1, POST_FX_LINE, *reversed(session.layer_z_order)]
    )
    assert listed() == [CARD_2, CARD_1, "layer_1", "layer_2"]
    assert listed() == list(strip_row_keys(session))
    # Curation is for one visualizer.
    session.settings.editor_mode = "preset_curation"
    assert listed() == ["layer_1"]
    assert not any(row.type != "visualizer" for row in layer_rows(session))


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
        "mixer",
        "split_screen",
        "layers",
        "timeline",
        "post_fx",
    )
    assert visible_top_level_ids(session) == TOP_LEVEL_IDS
    assert tuple(node.id for node in top) == TOP_LEVEL_IDS
    assert tuple(node.label for node in top) == (
        "Mixer",
        "Split Screen",
        "Layers",
        "Timeline",
        "Post-FX",
    )
    # Closed, only Post-FX may count its switches (test_navigator_follow).
    assert all(node.label_value == "" for node in top[:4])


def test_every_root_opens_whatever_the_split_screen_is() -> None:
    session = _two_layers()
    for mode in ("stack", "split"):
        session.layout.mode = mode
        nodes = build_navigator(session, frozenset())
        assert [node.id for node in nodes if not node.expandable] == []
        assert _tabs(session, "split_screen") == [
            ("split_screen", "Main", True),
            ("split_screen.animation", "Animation", False),
        ]
        assert [tab.label for tab in page_tabs(session, "mixer")] == ["Main", "Guards"]


def test_full_tree_order_and_labels() -> None:
    session = _two_layers()
    session.layers["layer_2"].preset_switching_trigger = "timer"
    session.layout.mode = "split"
    nodes = build_navigator(session, _all_open(session) | {layer_node_id("layer_2")})

    assert tuple(node.label for node in nodes) == (
        "Mixer",
        "Washout Guards",
        "Split Screen",
        "Animation",
        "Layers",
        "TXT 1",
        "TXT 2",
        "Post-FX applies below",
        "Split screen",
        "VIZ 1: Drums",
        "Milkdrop Preset",
        "Preset List",
        "Effects",
        "Placement",
        "VIZ 2: Bass",
        "Milkdrop Preset",
        "Effects",
        "Placement",
        "Timeline",
        "Beat / Bar Grid",
        "Visualizer Cuts",
        "Song Markers",
        "Post-FX",
        "Mirror",
        "Bloom",
        "Colour",
        "Fade",
    )
    assert "render" not in {node.id for node in nodes}


def test_the_guards_stay_listed_and_dim_with_a_reason_while_idle() -> None:
    session = _two_layers()

    def guards():
        nodes = {node.id: node for node in build_navigator(session, {"mixer"})}
        return nodes["mixer.washout_guards"]

    session.layout.mode = "stack"
    node = guards()
    assert not node.dimmed and node.tooltip == ""
    assert not node.toggles[0].refused
    # Every visualizer in the split screen leaves them nothing to do.
    session.layout.mode = "split"
    node = guards()
    assert node.dimmed and node.tooltip == GUARDS_IDLE_REASON
    assert node.toggles[0].refused
    assert navigator_toggle_tooltip(node.toggles[0]) == GUARDS_IDLE_REASON
    assert navigator_row_text_color(node, selected=False, moving=False) == palette().disabled
    assert navigator_row_text_color(node, selected=True, moving=False) == palette().value


def test_default_tree_opens_only_layers() -> None:
    nodes = build_navigator(_two_layers())
    assert tuple(node.id for node in nodes) == (
        "mixer",
        "split_screen",
        "layers",
        f"layers.{CARD_1}",
        f"layers.{CARD_2}",
        POST_FX_LINE_ID,
        layer_node_id("layer_2"),
        layer_node_id("layer_1"),
        "timeline",
        "post_fx",
    )


def _all_switches_off(session: TuningSession) -> TuningSession:
    session.post_fx.fade.enabled = False
    session.layout.highlight_rolloff.enabled = False
    session.layout.chroma_boost.enabled = False
    session.layout.limiter.enabled = False
    session.layout.mode = "stack"
    return session


def test_initial_tree_opens_only_layers_when_everything_is_off() -> None:
    session = _all_switches_off(_two_layers())
    assert initial_expanded_ids(session) == {"layers", "mixer"}


def test_initial_tree_opens_roots_with_a_child_that_is_on() -> None:
    session = _all_switches_off(_two_layers())
    session.post_fx.fade.enabled = True
    assert initial_expanded_ids(session) == {"layers", "mixer", "post_fx"}


def test_controls_start_with_the_initial_tree() -> None:
    controls = make_controls()
    assert controls.shell_focus.nav_expanded == set(
        initial_expanded_ids(controls.session)
    )


def test_a_project_opens_on_the_mixer_in_either_layout() -> None:
    session = _two_layers()
    session.layout.mode = "stack"
    assert initial_selected_id(session) == "mixer"
    session.layout.mode = "split"
    assert initial_selected_id(session) == "mixer"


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
    assert root_id("mixer.washout_guards") == "mixer"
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
    children = tuple(node for node in nodes if node.is_visualizer_row)

    assert tuple(node.slot for node in children) == ("layer_2", "layer_1")
    assert tuple(node.label for node in children) == ("VIZ 1: Drums", "VIZ 2: Bass")
    assert all(node.depth == 1 for node in children)
    assert all(node.expandable for node in children)


def test_roots_and_layer_rows_are_bright_but_not_their_children() -> None:
    open_id = layer_node_id("layer_1")
    nodes = build_navigator(_two_layers(), {"layers", "post_fx", open_id})

    for node in nodes:
        if node.is_line:
            continue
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
        layer_order=["layer_2", "layer_1"],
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
    assert children[0].label == "VIZ 1: Vocals"
    assert children[0].toggles == (NavToggle(TOGGLE_LOCK, True),)
    # The page has no icon line there, and still says why it refuses edits.
    assert page_toggles(session, focus_id) == ()
    assert page_status(session, focus_id).locked_by == "VIZ 1: Vocals"
    assert children[0].expandable is False
    assert children[0].draggable is False
    assert not any(node.depth == 2 for node in nodes)


def _toggles(node) -> dict[str, NavToggle]:
    return {toggle.id: toggle for toggle in node.toggles}


def test_root_toggles_follow_session_and_replace_marks() -> None:
    session = _session()
    session.layout.mode = "stack"
    session.hold_text = True
    session.post_fx.locked = True
    session.mixer_locked = True
    session.timeline.locked = True
    nodes = {node.id: node for node in build_navigator(session)}

    # Holding text on screen is no layer's switch.
    assert tuple(_toggles(nodes["layers"])) == (TOGGLE_ADD,)
    assert _toggles(nodes["post_fx"]) == {TOGGLE_LOCK: NavToggle(TOGGLE_LOCK, True)}
    # The Mixer is never off. Its lock and the split screen's are apart.
    assert _toggles(nodes["mixer"]) == {TOGGLE_LOCK: NavToggle(TOGGLE_LOCK, True)}
    assert _toggles(nodes["split_screen"]) == {
        TOGGLE_ENABLED: NavToggle(TOGGLE_ENABLED, False, False),
        TOGGLE_LOCK: NavToggle(TOGGLE_LOCK, False),
    }
    session.layout.mode, session.layout.locked, session.mixer_locked = "split", True, False
    nodes = {node.id: node for node in build_navigator(session)}
    assert not _toggles(nodes["mixer"])[TOGGLE_LOCK].active
    assert _toggles(nodes["split_screen"]) == {
        TOGGLE_ENABLED: NavToggle(TOGGLE_ENABLED, True, True),
        TOGGLE_LOCK: NavToggle(TOGGLE_LOCK, True),
    }
    assert _toggles(nodes["timeline"]) == {TOGGLE_LOCK: NavToggle(TOGGLE_LOCK, True)}


def test_cards_have_their_own_switch_and_lock() -> None:
    session = _session()
    card(session).enabled = False
    lock_text(session, ids=("card_2",))
    nodes = {node.id: node for node in build_navigator(session, {"layers"})}

    assert nodes[f"layers.{CARD_1}"].toggles == (
        NavToggle(TOGGLE_ENABLED, False),
        NavToggle(TOGGLE_LOCK, False),
    )
    assert nodes[f"layers.{CARD_2}"].toggles == (
        NavToggle(TOGGLE_ENABLED, True, blocked=True),
        NavToggle(TOGGLE_LOCK, True),
    )


def test_other_pages_have_no_toggles() -> None:
    session = _session()
    expanded = {"layers", "post_fx", "settings", layer_node_id("layer_1")}
    nodes = build_navigator(session, expanded)
    with_toggles = {node.id for node in nodes if node.toggles}
    assert with_toggles == {
        "layers",
        f"layers.{CARD_1}",
        f"layers.{CARD_2}",
        "post_fx",
        "mixer",
        "split_screen",
        "timeline",
        "post_fx.fade",
        "post_fx.bloom",
        "post_fx.mirror",
        "post_fx.colour",
        *(layer_node_id(slot) for slot in session.layer_z_order),
    }


def test_layer_lock_and_visibility_badges() -> None:
    session = TuningSession(
        layer_order=["layer_1", "layer_2", "layer_3"],
        layers={
            "layer_1": _layer("drums", locked=True),
            "layer_2": _layer("bass", enabled=False),
            "layer_3": _layer("vocals", enabled=False),
        },
        solo_slot="layer_3",
    )
    nodes = {node.id: node for node in build_navigator(session, {"layers"})}

    assert nodes[layer_node_id("layer_1")].toggles == (
        NavToggle(
            TOGGLE_ENABLED, True, True, detail="Hidden while VIZ 3: Vocals is soloed"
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

    controls.navigator.select("post_fx")
    assert focus.nav_expanded == set()
    controls.navigator.select(layer_node_id("layer_1"))
    assert focus.nav_expanded == {"layers"}


def test_tree_up_down_does_not_wrap() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    add_cards(controls.session)
    controls.shell_focus.nav_expanded.add("post_fx")
    focus = controls.shell_focus
    nav = controls.navigator
    focus.region = ShellRegion.NAVIGATOR

    for _ in range(60):
        nav.handle_keydown(keydown(pygame.K_UP))
    assert focus.selected_id == "mixer"

    seen = [focus.selected_id]
    for _ in range(60):
        nav.handle_keydown(keydown(pygame.K_DOWN))
        if focus.selected_id == seen[-1]:
            break
        seen.append(focus.selected_id)
        assert focus.region is ShellRegion.NAVIGATOR

    # The Post-FX line is no page, so the arrows step over it.
    assert seen == [
        node.id
        for node in build_navigator(controls.session, focus.nav_expanded)
        if not node.is_line
    ]
    assert f"layers.{CARD_2}" in seen
    last = "post_fx.fade"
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
        layer_order=["layer_2", "layer_1"],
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
        layer_order=["layer_1"],
        layers={"layer_1": _layer("drums", enabled=False, locked=True)},
    )
    effects = layer_page_node_id("layer_1", "effects")
    layer_node = next(
        node
        for node in build_navigator(session)
        if node.id == layer_node_id("layer_1")
    )
    layer_name = " ".join(layer_node.label.split())
    status = PageStatus(off_by=layer_name, locked_by=layer_name)
    assert page_status(session, effects) == status
    # A navigator built with the page showing answers without a rebuild; one
    # that does not hold the page is ignored.
    opened = build_navigator(session, {"layers", layer_node_id("layer_1")})
    assert page_status(session, effects, opened) == status
    assert page_status(session, effects, build_navigator(session)) == status
    assert page_status(session, layer_node_id("layer_1")) == PageStatus(
        off_by=layer_name, locked_by=layer_name
    )
    assert page_status(session, effects).off_by == layer_name
    assert page_status(session, "timeline.grid") == PageStatus()

    assert page_status(session, "post_fx.fade") == PageStatus()
    session.post_fx.fade.enabled = False
    session.post_fx.locked = True
    assert page_status(session, "post_fx.fade") == PageStatus(
        off_by="Fade", locked_by="Post-FX"
    )
    assert page_status(session, "post_fx").off_by is None

    add_cards(session)
    card(session).enabled = False
    assert page_status(session, "layers").off_by is None
    assert page_status(session, f"layers.{CARD_1}").off_by == "TXT 1: Card 1"
    assert page_status(session, f"layers.{CARD_2}") == PageStatus()
    lock_text(session, ids=("card_2",))
    assert page_status(session, f"layers.{CARD_2}").locked_by == "TXT 2: Card 2"
    assert page_status(session, f"layers.{CARD_1}").locked_by is None
    assert page_status(session, "settings.ui") == PageStatus()


def test_page_toggles_come_from_the_nearest_owner() -> None:
    session = TuningSession(
        layer_order=["layer_1"],
        layers={"layer_1": _layer("drums", locked=True)},
    )
    add_cards(session)

    def owners(node_id: str) -> list[tuple[str, str]]:
        return [(item.toggle.id, item.owner_id) for item in page_toggles(session, node_id)]

    assert owners("post_fx.fade") == [
        (TOGGLE_ENABLED, "post_fx.fade"),
        (TOGGLE_LOCK, "post_fx"),
    ]
    assert owners(f"layers.{CARD_1}") == [
        (TOGGLE_ENABLED, f"layers.{CARD_1}"),
        (TOGGLE_LOCK, f"layers.{CARD_1}"),
    ]
    effects = layer_page_node_id("layer_1", "effects")
    layer = layer_node_id("layer_1")
    assert owners(effects) == [
        (TOGGLE_ENABLED, layer),
        (TOGGLE_SOLO, layer),
        (TOGGLE_LOCK, layer),
    ]
    assert owners(layer) == owners(effects)
    lock = page_toggles(session, effects)[2]
    assert lock.toggle.active and lock.owner_label.startswith("VIZ 1: ")
    assert owners(timeline_row_node_id("layer_1")) == [(TOGGLE_LOCK, "timeline")]
    # Washout Guards has its own switch and the Mixer's lock.
    assert owners("mixer.washout_guards") == [
        (TOGGLE_ENABLED, "mixer.washout_guards"),
        (TOGGLE_LOCK, "mixer"),
    ]
    assert owners("mixer") == [(TOGGLE_LOCK, "mixer")]
    assert owners("split_screen") == [
        (TOGGLE_ENABLED, "split_screen"),
        (TOGGLE_LOCK, "split_screen"),
    ]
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
    assert initial_expanded_ids(session) == {"layers", "mixer", "post_fx"}


def test_initial_tree_opens_post_fx_when_mirror_is_on() -> None:
    session = _all_switches_off(_two_layers())
    session.post_fx.mirror.enabled = True
    assert initial_expanded_ids(session) == {"layers", "mixer", "post_fx"}


def test_washout_guards_toggle_follows_its_switch() -> None:
    session = _session()
    session.layout.washout_guards = False
    session.mixer_locked = True
    nodes = {node.id: node for node in build_navigator(session, {"mixer"})}
    assert nodes["mixer.washout_guards"].toggles == (
        NavToggle(TOGGLE_ENABLED, False, True),
    )


def test_held_switching_adds_a_hold_toggle_to_the_layer() -> None:
    from cleave.viz.navigator import TOGGLE_HOLD

    session = TuningSession(
        layer_order=["layer_1"],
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
        detail="VIZ 1: Drums is previewing presets: click to resume preset switching.",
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

    assert _tabs(session, "mixer") == [
        ("mixer", "Main", True),
        ("mixer.washout_guards", "Guards", False),
    ]
    assert _tabs(session, "timeline") == [
        ("timeline", "Main", True),
        ("timeline.grid", "Grid", False),
        ("timeline.visualizer_cuts", "Cuts", False),
        ("timeline.song_markers", "Markers", False),
    ]
    assert _tabs(session, "post_fx") == [
        ("post_fx", "Main", True),
        ("post_fx.mirror", "Mirror", False),
        ("post_fx.bloom", "Bloom", False),
        ("post_fx.colour", "Colour", False),
        ("post_fx.fade", "Fade", False),
    ]


def test_the_layers_page_has_no_tabs_and_a_text_layer_has_its_pages() -> None:
    session = _two_layers()
    assert page_tabs(session, "layers") == ()
    page = f"layers.{CARD_1}"
    for open_id in text_page_ids(CARD_1):
        assert _tabs(session, open_id) == [
            (page, "Main", open_id == page),
            (f"{page}:style", "Style", open_id == f"{page}:style"),
            (f"{page}:placement", "Placement", open_id == f"{page}:placement"),
            (f"{page}:animation", "Animation", open_id == f"{page}:animation"),
        ]
    assert page_tabs(session, "layers.text_layer:gone:style") == ()

    session.settings.editor_mode = "preset_curation"
    assert _tabs(session, "layers") == []


def test_page_tabs_stay_on_child_pages_with_the_open_one_active() -> None:
    session = _session()

    assert _tabs(session, "mixer.washout_guards") == [
        ("mixer", "Main", False),
        ("mixer.washout_guards", "Guards", True),
    ]
    assert [tab.active for tab in page_tabs(session, "timeline.song_markers")] == [
        False,
        False,
        False,
        True,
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


def test_a_tab_says_whether_its_pages_switch_is_on() -> None:
    session = _session()
    session.post_fx.bloom.enabled = True
    session.post_fx.fade.enabled = False
    tabs = {tab.page_id: tab for tab in page_tabs(session, "post_fx")}
    assert (tabs["post_fx.bloom"].on, tabs["post_fx.bloom"].note) == (True, "Bloom: on")
    assert (tabs["post_fx.fade"].on, tabs["post_fx.fade"].note) == (False, "Fade: off")
    assert not tabs["post_fx"].on and not tabs["post_fx"].note
    assert not any(tab.note for tab in page_tabs(session, "timeline"))
