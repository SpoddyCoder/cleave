"""What visualizers are called, and naming them."""

from __future__ import annotations

import pygame
import pytest

from cleave.config_schema.persist import persisted_session_payload
from cleave.layer_names import (
    LAYER_NAME_MAX,
    own_visualizer_name,
    visualizer_label,
    visualizer_name,
)
from cleave.viz.navigator import build_navigator, layer_node_id
from cleave.viz.navigator_context_menu import navigator_node_menu
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_spec import format_row_value, row_spec
from cleave.viz.shell_inspector_title import inspector_title
from cleave.viz.strip_rows import row_name
from cleave.viz.timeline_context_menu import timeline_row_menu_entries
from tests.support.viz import keydown, make_controls

ONE = "layer_1"


@pytest.fixture
def controls():
    return make_controls()


def _node(controls):
    nodes = build_navigator(controls.session, {"layers"})
    return next(node for node in nodes if node.id == layer_node_id(ONE))


def _type_name(controls, name: str) -> None:
    row = RowDescriptor(RowKind.TRACK_NAME, slot=ONE)
    row_spec(row.kind).apply_action(controls, row)
    controls.inline_edit.handle_keydown(keydown(pygame.K_BACKSPACE))
    controls.inline_edit.handle_text_input(name)
    controls.inline_edit.handle_keydown(keydown(pygame.K_RETURN))


def test_a_visualizer_goes_by_its_stem_until_it_is_named() -> None:
    assert visualizer_label(1, "", "drums") == "VIZ 1: Drums"
    assert visualizer_label(3, "", "full_mix") == "VIZ 3: Mix"
    assert visualizer_label(2, "Lead", "vocals") == "VIZ 2: Lead"
    # ImGui and breadcrumbs give these marks a meaning.
    assert visualizer_name("a##b > c", "bass") == "a# #b - c"


def test_a_typed_name_is_tidied_and_the_stems_own_is_kept_as_none() -> None:
    assert own_visualizer_name("  Big   lead vocal ", "vocals") == "Big lead"
    assert len(own_visualizer_name("x" * 40, "vocals")) == LAYER_NAME_MAX
    assert own_visualizer_name("Vocals", "vocals") == ""
    assert own_visualizer_name(" ", "vocals") == ""


def test_the_name_row_names_it_and_clears_its_name(controls) -> None:
    row = RowDescriptor(RowKind.TRACK_NAME, slot=ONE)

    def shown() -> tuple[str, str]:
        view = controls.build_view_state(paused=True, position_sec=0.0)
        return row_name(controls.session, ONE), format_row_value(view, row)

    assert shown() == ("VIZ 1: Drums", "Drums")
    _type_name(controls, "Kick")
    assert shown() == ("VIZ 1: Kick", "Kick")
    _type_name(controls, "")
    assert shown() == ("VIZ 1: Drums", "Drums")


def test_only_a_name_the_user_typed_stays_when_the_stem_changes(controls) -> None:
    layer = controls.session.layers[ONE]
    _type_name(controls, "Drums")
    layer.stem = "bass"
    assert row_name(controls.session, ONE) == "VIZ 1: Bass"
    _type_name(controls, "Low end")
    layer.stem = "vocals"
    assert row_name(controls.session, ONE) == "VIZ 1: Low end"


def test_a_name_moves_with_its_visualizer_and_the_number_does_not(controls) -> None:
    controls.layer_lifecycle.rename(ONE, "Kick")
    controls.layer_rows.move_among_visualizers(ONE, 1)
    assert row_name(controls.session, ONE) == "VIZ 2: Kick"


def test_the_navigator_says_what_drives_a_named_one(controls) -> None:
    assert (_node(controls).label, _node(controls).tooltip) == ("VIZ 1: Drums", "")
    controls.layer_lifecycle.rename(ONE, "Kick")
    node = _node(controls)
    assert (node.label, node.tooltip) == ("VIZ 1: Kick", "Driven by the drums stem")
    nodes = build_navigator(controls.session, {"layers"})
    assert inspector_title(nodes, node.id) == "Layers > VIZ 1: Kick"


def test_a_closed_rows_value_follows_a_comma(controls) -> None:
    text, visualizer = "TXT 1: Chorus", "VIZ 1: Drums, 2 effects"
    assert _node(controls).value_mark == visualizer[len("VIZ 1: Drums")]
    root = build_navigator(controls.session, ())[0]
    assert root.value_mark == text[len("TXT 1")]


def _rename_items(controls):
    navigator = navigator_node_menu(controls, layer_node_id(ONE), lambda _id: None)()
    strip = timeline_row_menu_entries(_strip_actions(controls), controls.session, 0)
    return [
        next(item for item in items if getattr(item, "label", "") == "Rename…")
        for items in (navigator, strip)
    ]


def _strip_actions(controls):
    from cleave.viz.timeline_controls import TimelineControls

    return TimelineControls(
        controls.session,
        controls.playback,
        120.0,
        on_rename_visualizer=controls.layer_lifecycle.prompt_rename,
    )


@pytest.mark.parametrize("menu", (0, 1), ids=("navigator", "strip"))
def test_both_row_menus_rename_it(controls, menu: int) -> None:
    _rename_items(controls)[menu].run()
    # It starts on the name shown, selected, so typing replaces it.
    controls.modal_host.handle_text_input("Kick")
    for _press in ("end typing", "confirm"):
        controls.modal_host.handle_keydown(keydown(pygame.K_RETURN))
    assert controls.session.layers[ONE].name == "Kick"


def test_its_lock_holds_its_name(controls) -> None:
    controls.session.layers[ONE].locked = True
    refusal = "Unlock visualizer 1 to rename it"
    for item in _rename_items(controls):
        assert (item.enabled, item.hint) == (False, refusal)
    controls.layer_lifecycle.rename(ONE, "Kick")
    assert controls.session.layers[ONE].name == ""
    assert controls.notification_active().message == refusal


def test_only_a_name_of_its_own_is_saved(controls) -> None:
    def saved() -> dict:
        payload = persisted_session_payload(controls.cfg, controls.session)
        return next(layer for layer in payload["layers"] if layer["id"] == ONE)

    assert "name" not in saved()
    controls.layer_lifecycle.rename(ONE, "Kick")
    assert saved()["name"] == "Kick"
