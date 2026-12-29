"""Navigator row context menu items, through real ``TuningControls``."""

from __future__ import annotations

from cleave.viz.context_menu import ContextMenuItem, ContextSubmenu
from cleave.viz.navigator_context_menu import (
    navigator_node_menu,
    navigator_node_menu_entries,
)
from tests.support.overlay_cards import CARD_1, add_cards
from tests.support.viz import (
    make_controls,
    make_controls_with_manager,
)


def _entries(controls, node_id: str, toggled: list[str] | None = None):
    sink = toggled if toggled is not None else []
    return {
        entry.id: entry
        for entry in navigator_node_menu_entries(controls, node_id, sink.append)
        if isinstance(entry, (ContextMenuItem, ContextSubmenu))
    }


def test_root_row_offers_expand_and_its_icons() -> None:
    controls = make_controls(("layer_1",))
    toggled: list[str] = []
    items = _entries(controls, "timeline", toggled)
    assert list(items) == [
        "navigator.expand",
        "navigator.toggle.lock",
    ]
    assert items["navigator.expand"].label == "Expand"
    items["navigator.expand"].run()
    assert toggled == ["timeline"]
    assert list(_entries(controls, "post_fx")) == [
        "navigator.expand",
        "navigator.toggle.lock",
    ]


def test_layout_row_picks_stack_or_split() -> None:
    controls = make_controls(("layer_1",))
    items = _entries(controls, "layout")
    # Layout has no on/off: its lock, then the two modes.
    assert list(items) == [
        "navigator.expand",
        "navigator.toggle.lock",
        "navigator.layout.stack",
        "navigator.layout.split",
    ]
    assert items["navigator.layout.stack"].checked is True
    items["navigator.layout.split"].run()
    assert controls.session.layout.mode == "split"
    items = _entries(controls, "layout")
    assert items["navigator.layout.split"].checked is True
    assert "navigator.expand" in items


def test_lock_greys_out_the_layout_modes() -> None:
    controls = make_controls(("layer_1",))
    _entries(controls, "layout")["navigator.toggle.lock"].run()
    split = _entries(controls, "layout")["navigator.layout.split"]
    assert split.enabled is False
    assert split.hint == "Locked: unlock to change"


def test_layer_row_has_pages_solo_move_and_delete() -> None:
    controls, _manager = make_controls_with_manager(("layer_1", "layer_2"))
    items = _entries(controls, "layer:layer_1")
    go_to = items["navigator.go_to"]
    assert [item.label for item in go_to.items] == [
        "Milkdrop Preset",
        "Effects",
        "Placement",
    ]
    assert items["navigator.toggle.solo"].shortcut == "S"
    assert items["navigator.layer.move_up"].enabled is False
    assert items["navigator.layer.move_up"].hint == "Already the first visualizer"
    assert items["navigator.layer.delete"].shortcut == "Delete"

    items["navigator.layer.move_down"].run()
    assert controls.session.layer_z_order == ["layer_2", "layer_1"]

    go_to.items[0].run()
    assert controls.shell_focus.selected_id == "layer:layer_1:milkdrop_preset"


def test_locked_layer_cannot_move() -> None:
    controls, _manager = make_controls_with_manager(("layer_1", "layer_2"))
    controls.toggle_layer_locked("layer_1")
    move = _entries(controls, "layer:layer_1")["navigator.layer.move_down"]
    assert move.enabled is False
    assert move.hint == "Unlock layer 1 to move it"


def test_layers_root_offers_add_and_a_gone_row_has_no_menu() -> None:
    controls = make_controls(("layer_1",))
    assert "navigator.layer.add" in _entries(controls, "layers")
    assert "navigator.text.add" in _entries(controls, "layers")
    assert navigator_node_menu(controls, "layer:gone", lambda _id: None)() == ()


def _open(controls, *node_ids: str) -> None:
    controls.shell_focus.nav_expanded.update(node_ids)


def _labels(controls, node_id: str) -> list[str]:
    return [item.label for item in _entries(controls, node_id).values()]


def test_layer_page_lists_its_layers_switches() -> None:
    controls = make_controls(("layer_1",))
    _open(controls, "layer:layer_1")
    items = _entries(controls, "layer:layer_1:effects")
    assert list(items) == [
        "navigator.toggle.enabled",
        "navigator.toggle.solo",
        "navigator.toggle.lock",
    ]
    solo = items["navigator.toggle.solo"]
    assert solo.label.startswith("Solo (1 ")
    assert solo.shortcut == "S"
    solo.run()
    assert controls.session.solo_slot == "layer_1"
    assert _entries(controls, "layer:layer_1:effects")[
        "navigator.toggle.solo"
    ].checked


def test_post_fx_effect_owns_its_switch_and_names_the_parent_lock() -> None:
    controls = make_controls(("layer_1",))
    _open(controls, "post_fx")
    assert _labels(controls, "post_fx.fade") == ["Enabled", "Locked (Post-FX)"]
    was = controls.session.post_fx.fade.enabled
    _entries(controls, "post_fx.fade")["navigator.toggle.enabled"].run()
    assert controls.session.post_fx.fade.enabled is not was


def test_timeline_pages_offer_their_buttons() -> None:
    controls = make_controls(("layer_1",))
    _open(controls, "timeline")
    assert _labels(controls, "timeline.grid")[-2:] == [
        "Snap clips…",
        "Snap song markers…",
    ]
    markers = _entries(controls, "timeline.song_markers")
    assert "navigator.drop_marker" in markers
    assert markers["navigator.drop_marker"].shortcut == "Ctrl+Enter"
    assert "navigator.page.timeline.snap_to_markers" in markers


def test_preset_list_row_takes_the_page_menu() -> None:
    controls = make_controls(("layer_1",))
    _open(controls, "layer:layer_1")
    controls.session.layers["layer_1"].preset_switching_trigger = "timeline"
    labels = _labels(controls, "layer:layer_1:preset_list")
    assert "Paste" in labels
    assert "Clear list…" in labels
    assert labels.count("Populate list…") == 1


def test_a_cards_row_holds_text_on_screen_and_locks_the_card() -> None:
    controls = make_controls(("layer_1",))
    add_cards(controls.session)
    _open(controls, "layers")
    page = f"layers.{CARD_1}"
    items = _entries(controls, page)
    hold = items["navigator.text.hold"]
    assert (hold.label, hold.shortcut, hold.checked) == ("Hold text on screen", "V", False)
    hold.run()
    assert controls.session.hold_text
    assert _entries(controls, page)["navigator.text.hold"].checked
    assert items["navigator.toggle.lock"].label == "Locked"
    items["navigator.toggle.lock"].run()
    layers = controls.session.overlays.text_layers
    assert [layer.locked for layer in layers] == [True, False]


def test_a_locked_layers_menu_greys_out_delete_and_says_why() -> None:
    controls, _manager = make_controls_with_manager(("layer_1", "layer_2"))
    assert _entries(controls, "layer:layer_2")["navigator.layer.delete"].enabled
    controls.session.layers["layer_2"].locked = True
    delete = _entries(controls, "layer:layer_2")["navigator.layer.delete"]
    assert not delete.enabled
    assert delete.hint == "Unlock layer 2 to delete it"
