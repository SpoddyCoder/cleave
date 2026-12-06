"""Preview right-click menu items, through real ``TuningControls``."""

from __future__ import annotations

from pathlib import Path

from cleave.viz.commands import PREVIEW_QUALITY_COMMANDS
from cleave.viz.context_menu import ContextMenuItem, ContextSubmenu
from cleave.viz.preview_context_menu import (
    play_fullscreen_menu,
    preview_menu,
    preview_menu_entries,
)
from tests.support.viz import make_controls


class _Transport:
    def __init__(self, paused: bool = True) -> None:
        self.paused = paused
        self.toggles = 0

    def toggle_transport(self) -> None:
        self.toggles += 1
        self.paused = not self.paused


def _entries(controls, transport: _Transport | None = None):
    return {
        entry.id: entry
        for entry in preview_menu_entries(controls, transport or _Transport())
        if isinstance(entry, (ContextMenuItem, ContextSubmenu))
    }


def test_menu_lists_the_agreed_items_in_order(tmp_path: Path) -> None:
    controls = make_controls(("layer_1",), project_dir=tmp_path)
    assert list(_entries(controls)) == [
        "preview.transport",
        "preview.solo",
        "preview.layout",
        "preview.quality",
        "preview.grab_still",
        "view.play_fullscreen",
        "view.fullscreen_editor",
    ]


def test_transport_label_follows_playback_and_toggles() -> None:
    controls = make_controls(("layer_1",))
    transport = _Transport(paused=True)
    provider = preview_menu(controls, transport)
    item = next(e for e in provider() if getattr(e, "id", "") == "preview.transport")
    assert item.label == "Play"
    assert item.shortcut == "Space"
    item.run()
    assert transport.toggles == 1
    item = next(e for e in provider() if getattr(e, "id", "") == "preview.transport")
    assert item.label == "Pause"


def test_solo_submenu_checks_none_then_the_soloed_layer() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    solo = _entries(controls)["preview.solo"]
    assert [item.id for item in solo.items] == [
        "preview.solo.none",
        "preview.solo.layer_1",
        "preview.solo.layer_2",
    ]
    assert solo.items[0].checked is True
    solo.items[2].run()
    assert controls.session.solo_slot == "layer_2"

    solo = _entries(controls)["preview.solo"]
    assert solo.items[0].checked is False
    assert solo.items[2].checked is True
    solo.items[0].run()
    assert controls.session.solo_slot is None


def test_layout_submenu_picks_the_mode_and_greys_out_when_locked() -> None:
    controls = make_controls(("layer_1",))
    layout = _entries(controls)["preview.layout"]
    assert [item.label for item in layout.items] == ["stack", "split"]
    assert [item.checked for item in layout.items] == [True, False]
    layout.items[1].run()
    assert controls.session.layout.mode == "split"

    controls.session.layout.locked = True
    layout = _entries(controls)["preview.layout"]
    assert all(item.enabled is False for item in layout.items)
    assert layout.items[0].hint == "Locked: unlock to change"


def test_quality_submenu_checks_the_setting_and_sets_it() -> None:
    controls = make_controls(("layer_1",))
    quality = _entries(controls)["preview.quality"]
    assert [item.id for item in quality.items] == [
        command.id for command in PREVIEW_QUALITY_COMMANDS
    ]
    current = controls.cfg.editor.preview_quality
    assert [item.checked for item in quality.items] == [
        command.id.endswith(current) for command in PREVIEW_QUALITY_COMMANDS
    ]
    quality.items[-1].run()
    assert controls.cfg.editor.preview_quality == "ultra-performance"


def test_curation_leaves_out_solo_and_block_items(tmp_path: Path) -> None:
    controls = make_controls(("layer_1",), project_dir=tmp_path)
    controls.session.settings.editor_mode = "preset_curation"
    assert list(_entries(controls)) == [
        "preview.transport",
        "preview.quality",
        "preview.grab_still",
        "view.play_fullscreen",
        "view.fullscreen_editor",
    ]


def test_grab_still_needs_a_project_folder_and_greys_out_while_busy(
    tmp_path: Path,
) -> None:
    item = _entries(make_controls(("layer_1",)))["preview.grab_still"]
    assert item.enabled is False
    assert item.hint == "No project folder to save into"

    controls = make_controls(("layer_1",), project_dir=tmp_path)
    item = _entries(controls)["preview.grab_still"]
    assert item.enabled is True
    item.run()
    item = _entries(controls)["preview.grab_still"]
    assert item.enabled is False
    assert item.hint == "Capturing a still"


def test_play_fullscreen_menu_plays_pauses_and_exits() -> None:
    controls = make_controls(("layer_1",))
    transport = _Transport(paused=False)
    items = play_fullscreen_menu(controls, transport)()
    assert [item.id for item in items] == [
        "preview.transport",
        "play_fullscreen.exit",
    ]
    transport_item, exit_item = items
    assert transport_item.label == "Pause"
    assert exit_item.label == "Exit full screen"
    assert exit_item.shortcut == "Esc"

    transport_item.run()
    assert transport.paused is True
    controls.window.play_fullscreen = True
    exit_item.run()
    assert controls.window.consume_play_fullscreen() is False
