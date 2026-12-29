"""Preset browser controller: preview debounce, keep, revert, and key routing."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from unittest.mock import MagicMock

import pygame
import pytest

from cleave.preset_library import FavouriteTag, PresetLibrary
from cleave.preset_playlist import (
    PresetPlaylist,
    preset_browse_floor,
    scan_preset_playlist,
)
from cleave.preset_list_entry import PresetListEntry
from cleave.viz.edit_history import EditHistory
from cleave.viz.layer_mutations import LayerMutations
from cleave.viz.modal import ModalHost
from cleave.viz.navigator import (
    LAYER_PAGE_MILKDROP_PRESET,
    LAYER_PAGE_PRESET_LIST,
    layer_page_node_id,
)
from cleave.viz.preset_list_controls import PresetListController
from cleave.viz.preset_browser_controls import (
    LIBRARY_TITLE,
    PREVIEW_DELAY_SEC,
    SCHEDULE_LABEL,
    PresetBrowserControls,
)
from cleave.viz.preset_browser_surface import BrowserPointerIntent, BrowserPointerKind
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_spec import (
    apply_field_action,
    apply_field_click,
    apply_field_double_click,
    row_spec,
)
from cleave.viz.session import LayerAudition, LayerRuntime, TuningSession
from cleave.viz.shell_focus import ShellRegion
from tests.support.viz import keydown, make_controls


def _milk(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(path.as_posix(), encoding="utf-8")
    return path.resolve()


class _Rig:
    def __init__(self, root: Path, *, synchronous: bool = True) -> None:
        self.root = root.resolve()
        self.a1 = _milk(root / "Pack" / "A" / "a1.milk")
        self.a2 = _milk(root / "Pack" / "A" / "a2.milk")
        self.b1 = _milk(root / "Pack" / "B" / "b1.milk")
        self.library = PresetLibrary.in_memory()
        self.library.index(self.root)
        playlist = scan_preset_playlist(self.a1, catalog=self.library)
        self.layer = LayerRuntime(
            playlist=playlist,
            browse_floor=preset_browse_floor(self.a1, self.root),
            stem="drums",
            opacity_pct=50,
        )
        self.session = TuningSession(layer_z_order=["layer_1"], layers={"layer_1": self.layer})
        self.bindings = MagicMock()
        self._loaded: list[Path | None] = []
        self.bindings.on_preset_change.side_effect = (
            lambda _slot, playlist: self._loaded.append(playlist.current)
        )
        self.mutations = LayerMutations(
            self.session,
            preset_root=self.root,
            duration_sec=60.0,
            get_layer_bindings=lambda: self.bindings,
            on_notification=lambda _message: None,
        )
        self.text_input = MagicMock()
        self.shared = False
        self.controls = PresetBrowserControls(
            self.session,
            self.root,
            self.library,
            self.mutations,
            start_text_input=self.text_input.start,
            stop_text_input=self.text_input.stop,
            text_input_shared=lambda: self.shared,
            synchronous=synchronous,
        )

    def loaded(self) -> list[Path | None]:
        return list(self._loaded)

    def key(self, key: int, *, mod: int = 0) -> bool:
        return self.controls.handle_keydown(keydown(key, mod=mod))

    def search(self, text: str) -> None:
        """Up to the filter, Enter, type, Enter."""
        browser = self.controls.browser
        assert browser is not None
        browser.focus_filter()
        self.key(pygame.K_RETURN)
        self.controls.handle_text_input(text)
        self.key(pygame.K_RETURN)


@pytest.fixture
def rig(tmp_path: Path) -> _Rig:
    return _Rig(tmp_path / "presets")


def test_open_starts_on_the_playing_preset(rig: _Rig) -> None:
    rig.controls.open("layer_1")
    assert rig.controls.active
    browser = rig.controls.browser
    assert browser is not None
    assert browser.selected_preset() == rig.a1
    assert browser.title == "Visualizer 1 Drums > Browse presets"
    rig.text_input.start.assert_not_called()


def test_preview_waits_for_the_delay(rig: _Rig) -> None:
    rig.controls.open("layer_1")
    rig.key(pygame.K_DOWN)
    rig.controls.tick(PREVIEW_DELAY_SEC / 2)
    assert rig.loaded() == []
    rig.controls.tick(PREVIEW_DELAY_SEC)
    assert rig.loaded() == [rig.a2]
    assert rig.layer.playlist.current == rig.a2
    assert rig.layer.auto_preset_path == rig.a2


def test_fast_moves_preview_only_where_the_selection_rests(rig: _Rig) -> None:
    rig.controls.open("layer_1")
    rig.key(pygame.K_DOWN)
    rig.controls.tick(0.05)
    rig.key(pygame.K_UP)
    rig.controls.tick(0.05)
    rig.key(pygame.K_DOWN)
    rig.controls.tick(PREVIEW_DELAY_SEC)
    assert rig.loaded() == [rig.a2]


def test_enter_keeps_the_preset_in_its_own_folder(rig: _Rig) -> None:
    rig.controls.open("layer_1")
    rig.controls.apply_pointer(BrowserPointerIntent(BrowserPointerKind.GOTO_CRUMB, 0))
    rig.search("b1")
    rig.key(pygame.K_RETURN)
    assert not rig.controls.active
    assert rig.loaded() == [rig.b1]
    assert rig.layer.playlist.current_dir == rig.b1.parent
    assert rig.layer.playlist.current == rig.b1
    assert rig.layer.browse_floor == rig.root / "Pack"
    rig.text_input.stop.assert_called_once()


def test_escape_restores_the_starting_folder_and_preset(rig: _Rig) -> None:
    before = rig.layer.playlist
    rig.controls.open("layer_1")
    rig.key(pygame.K_DOWN)
    rig.controls.tick(PREVIEW_DELAY_SEC)
    assert rig.layer.playlist.current == rig.a2

    rig.key(pygame.K_ESCAPE)
    assert not rig.controls.active
    assert rig.layer.playlist is before
    assert rig.layer.playlist.current == rig.a1
    assert rig.layer.playlist.current_dir == rig.a1.parent
    assert rig.loaded() == [rig.a2, rig.a1]


def test_escape_without_a_preview_leaves_the_layer_alone(rig: _Rig) -> None:
    rig.controls.open("layer_1")
    rig.key(pygame.K_DOWN)
    rig.key(pygame.K_ESCAPE)
    assert not rig.controls.active
    assert rig.loaded() == []


def test_escape_clears_a_filter_before_closing(rig: _Rig) -> None:
    rig.controls.open("layer_1")
    rig.search("a2")
    assert rig.controls.browser.filter_text == "a2"
    rig.key(pygame.K_ESCAPE)
    assert rig.controls.active
    assert rig.controls.browser.filter_text == ""


def test_letters_are_swallowed_and_shortcuts_pass_through(rig: _Rig) -> None:
    rig.controls.open("layer_1")
    assert rig.key(pygame.K_l)
    assert not rig.key(pygame.K_h)
    assert not rig.key(pygame.K_s, mod=pygame.KMOD_LCTRL)
    assert not rig.key(pygame.K_F11)
    assert not rig.key(pygame.K_SPACE)
    assert not rig.controls.handle_text_input("a")


def test_editing_the_filter_takes_space_and_h_and_text_input(rig: _Rig) -> None:
    rig.controls.open("layer_1")
    rig.key(pygame.K_HOME)
    rig.key(pygame.K_UP)
    rig.key(pygame.K_RETURN)
    browser = rig.controls.browser
    assert browser.editing
    rig.text_input.start.assert_called_once()
    assert rig.key(pygame.K_SPACE)
    assert rig.key(pygame.K_h)
    assert not rig.key(pygame.K_s, mod=pygame.KMOD_LCTRL)
    assert rig.controls.handle_text_input("a")
    rig.key(pygame.K_BACKSPACE)
    assert browser.draft == ""
    rig.key(pygame.K_ESCAPE)
    assert not browser.editing
    assert rig.controls.active
    rig.text_input.stop.assert_called_once()


def test_click_on_the_filter_edits_and_a_click_away_searches(rig: _Rig) -> None:
    rig.controls.open("layer_1")
    rig.controls.apply_pointer(BrowserPointerIntent(BrowserPointerKind.EDIT_FILTER))
    browser = rig.controls.browser
    assert browser.editing
    rig.controls.handle_text_input("a2")
    rig.controls.apply_pointer(BrowserPointerIntent(BrowserPointerKind.SELECT_ROW, 0))
    assert not browser.editing
    assert browser.filter_text == "a2"
    assert browser.selected_preset() == rig.a2


def test_closed_browser_takes_no_keys(rig: _Rig) -> None:
    assert not rig.key(pygame.K_DOWN)
    assert not rig.controls.handle_text_input("x")


def test_text_input_stays_on_when_a_dialog_owns_it(rig: _Rig) -> None:
    rig.controls.open("layer_1")
    rig.controls.apply_pointer(BrowserPointerIntent(BrowserPointerKind.EDIT_FILTER))
    rig.shared = True
    rig.controls.cancel()
    rig.text_input.stop.assert_not_called()


def test_double_click_on_a_preset_keeps_it(rig: _Rig) -> None:
    rig.controls.open("layer_1")
    browser = rig.controls.browser
    index = next(i for i, row in enumerate(browser.rows) if row.path == rig.a2)
    rig.controls.apply_pointer(BrowserPointerIntent(BrowserPointerKind.OPEN_ROW, index))
    assert not rig.controls.active
    assert rig.layer.playlist.current == rig.a2


def test_crumb_click_goes_up(rig: _Rig) -> None:
    rig.controls.open("layer_1")
    rig.controls.apply_pointer(BrowserPointerIntent(BrowserPointerKind.GOTO_CRUMB, 0))
    assert rig.controls.browser.at_top


def test_alt_up_goes_to_the_folder_above(rig: _Rig) -> None:
    rig.controls.open("layer_1")
    assert rig.key(pygame.K_UP, mod=pygame.KMOD_LALT)
    assert rig.controls.browser.folder == rig.root / "Pack"
    # The filter field leaves it to the editor.
    rig.controls.browser.begin_edit()
    assert not rig.key(pygame.K_UP, mod=pygame.KMOD_LALT)
    assert rig.controls.browser.folder == rig.root / "Pack"


def test_up_arrow_in_the_browser_goes_to_the_folder_above(rig: _Rig) -> None:
    from cleave.viz.preset_browser_surface import PresetBrowserSurface
    from tests.cleave.viz.test_file_picker_surface import _center, _down, _host, _motion

    rig.controls.open("layer_1")

    def frame(host, events=()) -> PresetBrowserSurface:
        surface = PresetBrowserSurface(rig.controls.view_state())
        for event in events:
            host.process_mouse_event(event)
        host.begin_frame(1.0 / 60.0)
        try:
            surface.draw((100, 50, 500, 600), active=True)
        finally:
            host.end_frame()
        return surface

    with _host() as host:
        pos = _center(frame(host).crumb_rects[0])
        rig.controls.apply_pointer(frame(host, (_motion(pos), _down(pos))).intent)

    assert rig.controls.browser.folder == rig.root / "Pack"


def test_curation_change_refreshes_the_list(rig: _Rig) -> None:
    rig.controls.open("layer_1")
    rig.library.set_blacklisted(rig.a2, True)
    rig.controls.tick(0.0)
    paths = [row.path for row in rig.controls.browser.rows]
    assert rig.a2 not in paths


def test_removed_layer_closes_the_browser(rig: _Rig) -> None:
    rig.controls.open("layer_1")
    del rig.session.layers["layer_1"]
    rig.controls.tick(0.0)
    assert not rig.controls.active


def test_listings_build_on_a_worker_and_preview_once_shown(tmp_path: Path) -> None:
    rig = _Rig(tmp_path / "presets", synchronous=False)
    rig.controls.open("layer_1")
    browser = rig.controls.browser
    rig.controls.wait_for_listing()
    assert not browser.loading
    assert browser.selected_preset() == rig.a1

    rig.key(pygame.K_LEFT)
    rig.controls.wait_for_listing()
    assert browser.selected_row.path == rig.a1.parent
    rig.key(pygame.K_RIGHT)
    rig.controls.wait_for_listing()
    rig.controls.tick(PREVIEW_DELAY_SEC)
    assert rig.loaded() == []
    rig.key(pygame.K_DOWN)
    rig.controls.tick(PREVIEW_DELAY_SEC)
    assert rig.loaded() == [rig.a2]


def test_enter_on_the_preset_row_opens_the_browser() -> None:
    controls = make_controls(("layer_1",))
    apply_field_action(controls, RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1"))
    assert controls.preset_browser.active
    assert controls.preset_browser.slot == "layer_1"


def test_locked_layer_does_not_open_the_browser() -> None:
    controls = make_controls(("layer_1",))
    controls.session.layers["layer_1"].locked = True
    apply_field_action(controls, RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1"))
    assert not controls.preset_browser.active


def _controls_with_list_entry(tmp_path: Path):
    preset = _milk(tmp_path / "Pack" / "a.milk")
    controls = make_controls(("layer_1",), project_dir=tmp_path / "project")
    layer = controls.session.layers["layer_1"]
    layer.preset_switching = "on"
    layer.preset_list = [PresetListEntry(str(preset))]
    return controls, RowDescriptor(
        RowKind.TRACK_PRESET_LIST_ITEM, slot="layer_1", preset_index=0
    )


def test_double_click_on_a_list_entry_opens_the_browser_to_replace_it(
    tmp_path: Path,
) -> None:
    controls, entry = _controls_with_list_entry(tmp_path)
    spec = row_spec(RowKind.TRACK_PRESET_LIST_ITEM)
    assert spec.double_click_action is not None
    assert spec.activate_on_double_click is False
    assert apply_field_double_click(controls, entry) is True
    assert controls.preset_browser.active
    assert controls.preset_browser.slot == "layer_1"
    assert controls.preset_browser.replace_index == 0


def test_double_click_on_a_locked_list_entry_does_nothing(tmp_path: Path) -> None:
    controls, entry = _controls_with_list_entry(tmp_path)
    controls.session.layers["layer_1"].locked = True
    assert apply_field_double_click(controls, entry) is True
    assert not controls.preset_browser.active


def test_enter_on_a_list_entry_still_auditions(tmp_path: Path) -> None:
    controls, entry = _controls_with_list_entry(tmp_path)
    controls.preset_list.audition = MagicMock()
    apply_field_action(controls, entry)
    controls.preset_list.audition.assert_called_once_with("layer_1", 0)
    assert not controls.preset_browser.active


def test_project_picker_closes_the_browser() -> None:
    controls = make_controls(("layer_1",))
    controls.preset_browser.open("layer_1")
    controls.project_switch.prompt_open()
    controls.tick(0.0)
    assert not controls.preset_browser.active


def test_fast_typing_runs_one_listing_at_a_time_and_ends_on_the_last(tmp_path: Path) -> None:
    rig = _Rig(tmp_path / "presets", synchronous=False)
    rig.controls.open("layer_1")
    rig.controls.wait_for_listing()
    rig.controls.apply_pointer(BrowserPointerIntent(BrowserPointerKind.GOTO_CRUMB, 0))
    rig.controls.apply_pointer(BrowserPointerIntent(BrowserPointerKind.EDIT_FILTER))
    for letter in "b1":
        rig.controls.handle_text_input(letter)
        assert len(rig.controls._jobs) <= 1
    rig.controls.wait_for_listing()
    browser = rig.controls.browser
    assert browser.filter_text == "b1"
    assert [row.path for row in browser.rows] == [rig.b1]
    assert browser.editing


def test_directory_row_opens_the_browser_when_there_are_no_subfolders() -> None:
    controls = make_controls(("layer_1",))
    assert not controls.layer_mutations.can_enter_directory("layer_1")
    apply_field_action(controls, RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1"))
    assert controls.preset_browser.active


def test_can_enter_directory_and_browse_directory(rig: _Rig) -> None:
    pack = rig.root / "Pack"
    rig.mutations.browse_directory("layer_1", pack)
    assert rig.layer.playlist.current_dir == pack
    assert rig.mutations.can_enter_directory("layer_1")
    assert rig.loaded() == [None]

    rig.mutations.browse_directory("layer_1", rig.b1.parent)
    assert rig.layer.playlist.current == rig.b1
    assert rig.layer.browse_floor == pack
    assert not rig.mutations.can_enter_directory("layer_1")
    rig.mutations.browse_directory("layer_1", rig.b1.parent)
    assert rig.loaded() == [None, rig.b1]


def test_directory_crumbs_run_from_the_pack_down(rig: _Rig) -> None:
    from cleave.viz.tuning_view_state import directory_crumbs

    crumbs = directory_crumbs(rig.layer.playlist, rig.root, "Pack/A/")
    assert [(crumb.label, crumb.path) for crumb in crumbs] == [
        ("Pack", rig.root / "Pack"),
        ("A", rig.root / "Pack" / "A"),
    ]
    assert not any(crumb.missing for crumb in crumbs)
    rig.layer.playlist.current_dir = rig.root / "Pack" / "Gone" / "Deeper"
    missing = directory_crumbs(rig.layer.playlist, rig.root, "Pack/Gone/Deeper/")
    assert [(crumb.label, crumb.missing) for crumb in missing] == [
        ("Pack", False),
        ("Gone", True),
        ("Deeper", True),
    ]
    # One folder up is still not found, though only the deepest was reported.
    rig.layer.playlist.current_dir = rig.root / "Pack" / "Gone"
    missing = directory_crumbs(rig.layer.playlist, rig.root, "Pack/Gone/")
    assert [(crumb.label, crumb.missing) for crumb in missing] == [
        ("Pack", False),
        ("Gone", True),
    ]
    rig.layer.playlist.enter_collection("favourites")
    assert [(c.label, c.path) for c in directory_crumbs(rig.layer.playlist, rig.root, "Favourites")] == [
        ("Favourites", None)
    ]


def test_preset_and_directory_rows_explain_their_gestures() -> None:
    from cleave.viz.row_spec import row_spec

    controls = make_controls(("layer_1",))
    view = controls.build_view_state(paused=False)
    preset = RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1")
    directory = RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1")
    assert "preset browser" in row_spec(RowKind.TRACK_PRESET).tooltip(view, preset)
    assert "preset browser" in row_spec(RowKind.TRACK_PRESET_DIR).tooltip(view, directory)
    up, down = row_spec(RowKind.TRACK_PRESET_DIR).nav_buttons
    assert down.tooltip(view, directory) == "No subfolders here"
    assert up.tooltip is not None and up.tooltip(view, directory)


def test_milkdrop_preset_page_draws_the_directory_path_as_crumbs(tmp_path: Path) -> None:
    from cleave.viz.navigator import LAYER_PAGE_MILKDROP_PRESET, layer_page_node_id
    from cleave.viz.shell_inspector import InspectorPanel
    from tests.support.shell import draw_shell, headless_shell_host

    root = (tmp_path / "presets").resolve()
    deep = _milk(root / "Pack" / "A" / "a1.milk")
    controls = make_controls(("layer_1",), preset_root=root)
    layer = controls.session.layers["layer_1"]
    layer.playlist = scan_preset_playlist(deep)
    layer.browse_floor = preset_browse_floor(deep, root)
    controls.navigator.select(layer_page_node_id("layer_1", LAYER_PAGE_MILKDROP_PRESET))
    with headless_shell_host() as host:
        host.context.controls = controls
        host.inspector.draw = lambda state: InspectorPanel.draw(host.inspector, state)
        draw_shell(host)
        draw_shell(host)
        view = controls.build_view_state(paused=False)
        assert [crumb.label for crumb in view.tracks["layer_1"].preset_dir_crumbs] == [
            "Pack",
            "A",
        ]
        assert RowDescriptor(RowKind.TRACK_PRESET_DIR, slot="layer_1") in host.inspector.row_rects


def test_back_button_closes_and_puts_back_the_starting_preset(rig: _Rig) -> None:
    rig.controls.open("layer_1")
    rig.key(pygame.K_DOWN)
    rig.controls.tick(PREVIEW_DELAY_SEC)
    assert rig.layer.playlist.current == rig.a2
    rig.controls.apply_pointer(BrowserPointerIntent(BrowserPointerKind.CLOSE))
    assert not rig.controls.active
    assert rig.layer.playlist.current == rig.a1


def _replace_rig(tmp_path: Path) -> tuple[_Rig, EditHistory]:
    """A rig whose browser can replace entries of a two-preset list."""
    rig = _Rig(tmp_path / "presets")
    rig.layer.preset_list = [
        PresetListEntry(str(rig.a1)),
        PresetListEntry(str(rig.b1)),
    ]
    history = EditHistory(rig.session)
    preset_list = PresetListController(
        rig.session,
        rig.root,
        tmp_path / "project",
        60.0,
        ModalHost(),
        rig.bindings,
        history=history,
    )
    rig.controls = PresetBrowserControls(
        rig.session,
        rig.root,
        rig.library,
        rig.mutations,
        preset_list=preset_list,
        start_text_input=rig.text_input.start,
        stop_text_input=rig.text_input.stop,
        text_input_shared=lambda: rig.shared,
        synchronous=True,
    )
    return rig, history


def test_replace_mode_starts_on_the_entry_and_enter_replaces_it(tmp_path: Path) -> None:
    rig, history = _replace_rig(tmp_path)
    rig.controls.open("layer_1", replace_index=1)
    browser = rig.controls.browser
    assert browser is not None
    assert browser.title == "Visualizer 1 Drums > Replace list preset 2"
    assert browser.selected_preset() == rig.b1
    rig.controls.apply_pointer(BrowserPointerIntent(BrowserPointerKind.GOTO_CRUMB, 0))
    rig.search("a2")
    rig.key(pygame.K_RETURN)
    assert not rig.controls.active
    assert [entry.display_name for entry in rig.layer.preset_list] == [
        "a1.milk",
        "a2.milk",
    ]
    assert rig.layer.preset_list[1].file.parent == (tmp_path / "project" / "presets").resolve()
    # The replacement keeps playing as a preview.
    assert rig.layer.playlist.current == rig.a2
    assert history.undo() == "Replace preset"
    assert rig.layer.preset_list[1] == PresetListEntry(str(rig.b1))


def test_replace_mode_escape_leaves_the_list_alone(tmp_path: Path) -> None:
    rig, history = _replace_rig(tmp_path)
    rig.controls.open("layer_1", replace_index=0)
    rig.key(pygame.K_DOWN)
    rig.controls.tick(PREVIEW_DELAY_SEC)
    rig.key(pygame.K_ESCAPE)
    assert not rig.controls.active
    assert rig.layer.preset_list[0] == PresetListEntry(str(rig.a1))
    assert rig.layer.playlist.current == rig.a1
    assert not history.can_undo


@pytest.mark.parametrize("curating", [False, True])
def test_library_count_rows_open_the_browser_where_they_point(curating: bool) -> None:
    controls = make_controls(("layer_1",))
    browser = controls.preset_browser
    browser.open = MagicMock()
    browser.open_library = MagicMock()
    if curating:
        controls.session.settings.editor_mode = "preset_curation"

    def check(collection) -> None:
        if curating:
            browser.open.assert_called_with("layer_1", collection=collection)
            browser.open_library.assert_not_called()
        else:
            browser.open_library.assert_called_with(collection)
            browser.open.assert_not_called()

    for kind, collection in (
        (RowKind.PRESETS_LIBRARY_FAVOURITES, "all_favourites"),
        (RowKind.PRESETS_BLACKLISTED_MANUAL, "blacklisted_manual"),
        (RowKind.PRESETS_BLACKLISTED_LOAD_ERROR, "blacklisted_load_error"),
        (RowKind.PRESETS_BLACKLISTED_TOO_DARK, "blacklisted_too_dark"),
        (RowKind.PRESETS_BLACKLISTED_WHITEOUT, "blacklisted_whiteout"),
    ):
        assert row_spec(kind).activate_on_double_click
        assert apply_field_action(controls, RowDescriptor(kind)) is True
        check(collection)
    tag_row = RowDescriptor(RowKind.PRESETS_LIBRARY_TAG, tag="chill")
    assert apply_field_action(controls, tag_row) is True
    check(FavouriteTag("chill"))
    # Manage preset tags > Show presets.
    controls.tag_manager._show_tag(FavouriteTag("dark"))
    check(FavouriteTag("dark"))


def test_click_on_a_list_entry_auditions_it(tmp_path: Path) -> None:
    controls, entry = _controls_with_list_entry(tmp_path)
    controls.preset_list.audition = MagicMock()
    assert apply_field_click(controls, entry) is True
    controls.preset_list.audition.assert_called_once_with("layer_1", 0)


def test_marker_tooltip_names_tags_and_blacklist_reason(rig: _Rig) -> None:
    rig.library.set_favourite(rig.a1, True)
    rig.library.set_tagged(rig.a1, rig.library.add_tag("chill"), True)
    rig.library.set_blacklisted(rig.a2, True, reason="too_dark", detail="mean 2%")
    assert rig.controls.marker_tooltip(rig.a1, "[F]") == "Favourite. Tags: chill"
    tip = rig.controls.marker_tooltip(rig.a2, "[B]")
    assert tip is not None and tip.startswith("Blacklisted: ")
    assert "mean 2%" in tip
    assert rig.controls.marker_tooltip(rig.a1, "[?]") is None


def test_clipboard_keys_edit_the_filter_and_never_reach_the_editor(rig: _Rig) -> None:
    from cleave.viz import system_clipboard
    from cleave.viz.text_edit import TextPointer

    clipboard = system_clipboard.MemoryClipboard("a2\n")
    system_clipboard.set_backend(clipboard)
    try:
        rig.controls.open("layer_1")
        rig.controls.apply_pointer(BrowserPointerIntent(BrowserPointerKind.EDIT_FILTER))
        browser = rig.controls.browser
        assert rig.key(pygame.K_v, mod=pygame.KMOD_LCTRL)
        assert browser.draft == "a2 "
        assert browser.filter_text == "a2"
        assert rig.key(pygame.K_a, mod=pygame.KMOD_LCTRL)
        assert browser.view_state().selection == (0, 3)
        assert rig.key(pygame.K_x, mod=pygame.KMOD_LCTRL)
        assert clipboard.text == "a2 "
        assert browser.draft == ""
        assert not rig.key(pygame.K_s, mod=pygame.KMOD_LCTRL)
        rig.controls.handle_text_input("abc")
        rig.controls.apply_pointer(
            BrowserPointerIntent(
                BrowserPointerKind.FILTER_POINTER, text_pointer=TextPointer(1)
            )
        )
        rig.controls.apply_pointer(
            BrowserPointerIntent(
                BrowserPointerKind.FILTER_POINTER,
                text_pointer=TextPointer(3, extend=True),
            )
        )
        assert browser.editing
        assert browser.view_state().selection == (1, 3)
        assert rig.key(pygame.K_DELETE)
        assert browser.draft == "a"
    finally:
        system_clipboard.set_backend(None)


def _status(rig: _Rig):
    status = rig.controls.view_state().status
    assert status is not None
    return status


def _use(rig: _Rig) -> None:
    rig.controls.apply_pointer(BrowserPointerIntent(BrowserPointerKind.USE))


def test_status_names_the_layer_what_it_has_and_what_is_on_trial(rig: _Rig) -> None:
    rig.controls.open("layer_1")
    status = _status(rig)
    assert (status.layer, status.current, status.trying) == ("Visualizer 1 Drums", "a1", None)
    assert status.current_path == rig.a1
    assert status.use_label == "Use on Visualizer 1"
    rig.key(pygame.K_DOWN)
    assert _status(rig).trying == "a2"
    rig.controls.tick(PREVIEW_DELAY_SEC)
    assert (_status(rig).current, _status(rig).trying) == ("a1", "a2")
    # Back on the preset the layer had: nothing is on trial.
    rig.key(pygame.K_UP)
    rig.controls.tick(PREVIEW_DELAY_SEC)
    assert _status(rig).trying is None


def test_use_keeps_the_preset_on_trial_from_another_folder(rig: _Rig) -> None:
    rig.controls.open("layer_1")
    _use(rig)
    assert rig.controls.active, "nothing on trial, so nothing to keep"
    rig.key(pygame.K_DOWN)
    rig.controls.tick(PREVIEW_DELAY_SEC)
    rig.key(pygame.K_LEFT)
    assert rig.controls.browser.selected_preset() is None
    assert _status(rig).trying == "a2"
    _use(rig)
    assert not rig.controls.active
    assert rig.layer.playlist.current == rig.a2


def test_use_replaces_the_list_entry(tmp_path: Path) -> None:
    rig, _history = _replace_rig(tmp_path)
    rig.controls.open("layer_1", replace_index=0)
    assert _status(rig).current == "a1"
    assert _status(rig).use_label == "Replace list preset 1"
    rig.key(pygame.K_DOWN)
    _use(rig)
    assert rig.layer.preset_list[0].display_name == "a2.milk"


def test_clip_browse_says_so(tmp_path: Path) -> None:
    rig, _history = _replace_rig(tmp_path)
    rig.controls.open("layer_1", replace_index=1, for_clip=True)
    assert rig.controls.browser.title == "Visualizer 1 Drums > Clip preset"
    assert _status(rig).use_label == "Use on this clip"
    rig.controls.cancel()
    rig.controls.open("layer_1")
    assert rig.controls.browser.title == "Visualizer 1 Drums > Browse presets"


def _switching_rig(tmp_path: Path, *, paused: bool) -> _Rig:
    rig, _history = _replace_rig(tmp_path)
    rig.layer.preset_switching = "on"
    rig.layer.preset_switching_trigger = "timer"
    rig.layer.switching_paused = paused
    change = rig.bindings.on_preset_change.side_effect

    def on_change(slot, playlist) -> None:
        change(slot, playlist)
        rig.layer.switching_paused = True

    rig.bindings.on_preset_change.side_effect = on_change
    return rig


@pytest.mark.parametrize("replace_index", [None, 0])
def test_cancel_sets_switching_going_again(tmp_path: Path, replace_index) -> None:
    rig = _switching_rig(tmp_path, paused=False)
    rig.controls.open("layer_1", replace_index=replace_index)
    if replace_index is None:
        assert _status(rig).current == SCHEDULE_LABEL
        assert _status(rig).use_label == "Preview on Visualizer 1"
    rig.key(pygame.K_DOWN)
    rig.controls.tick(PREVIEW_DELAY_SEC)
    rig.key(pygame.K_ESCAPE)
    rig.bindings.on_switching_resume.assert_called_once_with("layer_1")


def test_cancel_goes_back_to_a_preview_that_was_already_on(tmp_path: Path) -> None:
    rig = _switching_rig(tmp_path, paused=True)
    rig.controls.open("layer_1")
    assert _status(rig).current == "a1"
    rig.key(pygame.K_DOWN)
    rig.controls.tick(PREVIEW_DELAY_SEC)
    rig.key(pygame.K_ESCAPE)
    rig.bindings.on_switching_resume.assert_not_called()
    assert rig.layer.playlist.current == rig.a1


def test_cancel_untouched_leaves_switching_alone(tmp_path: Path) -> None:
    rig = _switching_rig(tmp_path, paused=False)
    rig.controls.open("layer_1")
    rig.key(pygame.K_ESCAPE)
    rig.bindings.on_switching_resume.assert_not_called()
    rig.bindings.on_preset_change.assert_not_called()


def test_status_bar_buttons_take_clicks(rig: _Rig) -> None:
    from cleave.viz.preset_browser_surface import PresetBrowserSurface
    from tests.cleave.viz.test_file_picker_surface import _center, _down, _host, _motion

    rig.controls.open("layer_1")

    def frame(host, events=(), width: int = 500) -> PresetBrowserSurface:
        surface = PresetBrowserSurface(rig.controls.view_state())
        for event in events:
            host.process_mouse_event(event)
        host.begin_frame(1.0 / 60.0)
        try:
            surface.draw((100, 50, width, 600), active=True)
        finally:
            host.end_frame()
        return surface

    with _host() as host:
        idle = frame(host)
        assert idle.use_rect is None
        rig.key(pygame.K_DOWN)
        trying = frame(host)
        assert trying.use_rect is not None
        # Cancel stays where Close was, and the list keeps its height.
        assert trying.close_rect == idle.close_rect
        assert trying.list_rect == idle.list_rect
        narrow = frame(host, width=220)
        use, close = narrow.use_rect, narrow.close_rect
        assert use is not None and close is not None
        assert use[0] + use[2] <= close[0]
        pos = _center(trying.use_rect)
        rig.controls.apply_pointer(frame(host, (_motion(pos), _down(pos))).intent)

    assert not rig.controls.active
    assert rig.layer.playlist.current == rig.a2


def test_s_solos_the_layer_and_types_in_the_filter(rig: _Rig) -> None:
    rig.controls.open("layer_1")
    assert _status(rig).solo is False
    assert rig.key(pygame.K_s) is True
    assert rig.session.audition == LayerAudition("layer_1")
    assert _status(rig).solo is True
    rig.key(pygame.K_s)
    assert rig.session.audition is None
    assert rig.bindings.on_audition_change.call_count == 2
    # Ctrl+S stays the editor's Save.
    assert rig.key(pygame.K_s, mod=pygame.KMOD_CTRL) is False
    browser = rig.controls.browser
    assert browser is not None
    browser.focus_filter()
    rig.key(pygame.K_RETURN)
    rig.key(pygame.K_s)
    assert rig.session.audition is None


@pytest.mark.parametrize("close", ["keep", "cancel", "removed"])
def test_closing_ends_the_audition_and_keeps_the_users_solo(
    rig: _Rig, close: str
) -> None:
    rig.session.solo_slot = "layer_1"
    rig.controls.open("layer_1")
    rig.key(pygame.K_s)
    rig.key(pygame.K_DOWN)
    rig.controls.tick(PREVIEW_DELAY_SEC)
    assert rig.controls.soloed
    if close == "keep":
        rig.key(pygame.K_RETURN)
    elif close == "cancel":
        rig.key(pygame.K_ESCAPE)
    else:
        del rig.session.layers["layer_1"]
        rig.controls.tick(0.0)
    assert not rig.controls.active
    assert rig.session.audition is None
    assert rig.session.solo_slot == "layer_1"


def test_no_solo_in_preset_curation(rig: _Rig) -> None:
    rig.session.settings.editor_mode = "preset_curation"
    rig.controls.open("layer_1")
    assert _status(rig).solo is None
    assert rig.key(pygame.K_s) is True
    assert rig.session.audition is None


def test_page_change_ends_the_audition_and_save_still_runs() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    controls.preset_browser.open("layer_2")
    controls.preset_browser.toggle_solo()
    assert controls.session.audition == LayerAudition("layer_2")
    controls._config_save = MagicMock()
    controls.prompt_save_config()
    controls._config_save.save.assert_called_once_with()
    controls.navigator.select("timeline")
    assert not controls.preset_browser.active
    assert controls.session.audition is None


def test_solo_button_takes_a_click(rig: _Rig) -> None:
    from cleave.viz.preset_browser_surface import PresetBrowserSurface
    from tests.cleave.viz.test_file_picker_surface import (
        _center,
        _down,
        _host,
        _motion,
        _up,
    )

    rig.controls.open("layer_1")
    browser = rig.controls.browser
    assert browser is not None
    selected = browser.selected_index

    def frame(host, events=(), width: int = 500) -> PresetBrowserSurface:
        surface = PresetBrowserSurface(rig.controls.view_state())
        for event in events:
            host.process_mouse_event(event)
        host.begin_frame(1.0 / 60.0)
        try:
            surface.draw((100, 50, width, 600), active=True)
        finally:
            host.end_frame()
        return surface

    with _host() as host:
        idle = frame(host)
        assert idle.solo_rect is not None
        pos = _center(idle.solo_rect)
        frame(host, (_motion(pos),))
        rig.controls.apply_pointer(frame(host, (_down(pos),)).intent)
        assert rig.session.audition == LayerAudition("layer_1")
        assert browser.selected_index == selected
        # Lit, it keeps its place and size.
        assert frame(host, (_up(pos),)).solo_rect == idle.solo_rect
        narrow = frame(host, width=220).solo_rect
        assert narrow is not None and narrow[0] + narrow[2] <= 320


def _library_rig(tmp_path: Path) -> _Rig:
    """A rig open on two favourites, with no layer."""
    rig = _Rig(tmp_path / "presets")
    for path in (rig.a1, rig.b1):
        rig.library.set_favourite(path, True)
    rig.controls._choose_layer = MagicMock()
    rig.controls.open_library("all_favourites")
    return rig


def _borrowed(rig: _Rig) -> list[Path]:
    return [call.args[1] for call in rig.bindings.on_borrow_preset.call_args_list]


def test_library_plays_presets_on_a_borrowed_layer_and_changes_nothing(
    tmp_path: Path,
) -> None:
    rig = _library_rig(tmp_path)
    before = rig.layer.browse_snapshot()
    status = _status(rig)
    assert rig.controls.browser.title == LIBRARY_TITLE
    assert rig.controls.slot is None
    assert (status.layer, status.layer_index, status.current) == (None, None, None)
    assert (status.solo, status.use_label) == (None, "Use on visualizer…")
    # The mix stays on screen until a preset plays.
    assert rig.session.audition is None
    rig.key(pygame.K_HOME)
    rig.key(pygame.K_DOWN)
    rig.controls.tick(PREVIEW_DELAY_SEC)
    trial = rig.controls.browser.selected_preset()
    assert _borrowed(rig) == [trial]
    assert rig.session.audition == LayerAudition("layer_1", borrowed=True)
    assert _status(rig).trying == trial.stem
    # S has nothing to switch: the preset already plays alone.
    assert rig.key(pygame.K_s) is True
    assert rig.session.borrowed_slot == "layer_1"
    rig.key(pygame.K_ESCAPE)
    assert not rig.controls.active
    assert rig.session.audition is None
    rig.bindings.on_borrow_end.assert_called_once_with("layer_1", True)
    rig.bindings.on_preset_change.assert_not_called()
    assert rig.layer.browse_snapshot() == before


def test_library_closed_untouched_borrows_nothing(tmp_path: Path) -> None:
    rig = _library_rig(tmp_path)
    rig.key(pygame.K_ESCAPE)
    rig.bindings.on_borrow_preset.assert_not_called()
    rig.bindings.on_borrow_end.assert_not_called()


def test_library_plays_the_preset_the_borrowed_layer_already_has(tmp_path: Path) -> None:
    rig = _library_rig(tmp_path)
    rows = rig.controls.browser.rows
    index = next(i for i, row in enumerate(rows) if row.path == rig.a1)
    rig.controls.apply_pointer(
        BrowserPointerIntent(BrowserPointerKind.SELECT_ROW, index)
    )
    rig.controls.tick(PREVIEW_DELAY_SEC)
    assert _borrowed(rig) == [rig.a1]
    assert _status(rig).trying == "a1"


@pytest.mark.parametrize("on_borrowed", [True, False])
def test_use_on_a_layer_keeps_the_preset_there(tmp_path: Path, on_borrowed: bool) -> None:
    rig = _library_rig(tmp_path)
    rig.session.layers["layer_2"] = replace(
        rig.layer, playlist=scan_preset_playlist(rig.a2, catalog=rig.library)
    )
    rig.session.layer_z_order.append("layer_2")
    slot = "layer_1" if on_borrowed else "layer_2"
    rows = rig.controls.browser.rows
    index = next(i for i, row in enumerate(rows) if row.path == rig.b1)
    rig.controls.apply_pointer(BrowserPointerIntent(BrowserPointerKind.OPEN_ROW, index))
    # Asking leaves the browser open and the preset playing.
    rig.controls._choose_layer.assert_called_once_with(rig.b1)
    assert rig.controls.active and _borrowed(rig) == [rig.b1]
    # It keeps the collection it was tried in, wherever the list is now.
    rig.controls.browser.goto_crumb(0)
    rig.controls.wait_for_listing()
    rig.controls.use_on(slot, rig.b1)
    assert not rig.controls.active
    assert rig.session.audition is None
    rig.bindings.on_borrow_end.assert_called_once_with("layer_1", not on_borrowed)
    playlist = rig.session.layers[slot].playlist
    assert (playlist.current, playlist.collection) == (rig.b1, "all_favourites")
    assert rig.loaded() == [rig.b1]


def test_use_on_a_layer_after_the_preset_left_the_collection(tmp_path: Path) -> None:
    rig = _library_rig(tmp_path)
    rig.controls.commit(rig.b1)
    rig.library.set_favourite(rig.b1, False)
    rig.controls.use_on("layer_1", rig.b1)
    assert rig.layer.playlist.current == rig.b1
    assert rig.layer.playlist.collection is None


def test_library_borrows_a_layer_with_a_preset_and_survives_its_removal(
    tmp_path: Path,
) -> None:
    rig = _library_rig(tmp_path)
    empty = PresetPlaylist(current_dir=rig.root, paths=(), index=0)
    rig.session.layers["empty"] = replace(rig.layer, playlist=empty)
    rig.session.layer_z_order.insert(0, "empty")
    rig.controls.commit(rig.b1)
    assert rig.session.borrowed_slot == "layer_1"
    del rig.session.layers["layer_1"]
    rig.controls.tick(0.0)
    assert not rig.controls.active
    assert rig.session.audition is None


def test_library_trial_is_not_an_unsaved_change_and_use_asks_which_layer(
    tmp_path: Path,
) -> None:
    from cleave.viz.modal import ModalKind
    from cleave.viz.use_on_layer import ALL_LOCKED_TEXT, USE_ON_LAYER_TITLE

    trial = _milk(tmp_path / "presets" / "Pack" / "x.milk")
    controls = make_controls(("layer_1", "layer_2", "layer_3"))
    controls.session.layers["layer_1"].locked = True
    controls._config_save.clear_config_dirty()
    controls.browse_library("all_favourites")
    controls.preset_browser.commit(trial)
    assert controls.session.borrowed_slot == "layer_1"
    assert controls._config_save.compute_config_dirty() is False
    assert not controls.edit_history.can_undo
    view = controls.modal_host.view_state()
    assert view.kind == ModalKind.LIST and view.message == USE_ON_LAYER_TITLE
    assert [row.label.split()[1] for row in view.list_rows] == ["2", "3"]
    # Cancel goes back to the browser, still playing.
    controls.handle_modal_keydown(keydown(pygame.K_ESCAPE))
    assert controls.preset_browser.active
    assert controls.session.borrowed_slot == "layer_1"
    controls.preset_browser.commit(trial)
    controls.handle_modal_keydown(keydown(pygame.K_DOWN))
    controls.handle_modal_keydown(keydown(pygame.K_RETURN))
    assert not controls.preset_browser.active
    assert controls.session.layers["layer_3"].playlist.current == trial
    for layer in controls.session.layers.values():
        layer.locked = True
    controls.browse_library("all_favourites")
    controls.show_notification = MagicMock()
    controls.preset_browser.commit(trial)
    controls.show_notification.assert_called_once_with(ALL_LOCKED_TEXT)
    assert not controls.modal_host.active


def test_library_bar_draws_what_is_on_trial(tmp_path: Path) -> None:
    from cleave.viz.preset_browser_surface import PresetBrowserSurface
    from tests.cleave.viz.test_file_picker_surface import _host

    rig = _library_rig(tmp_path)
    rects = []
    with _host() as host:
        for _ in range(2):
            surface = PresetBrowserSurface(rig.controls.view_state())
            host.begin_frame(1.0 / 60.0)
            surface.draw((100, 50, 500, 600), active=True)
            host.end_frame()
            rects.append(surface)
            rig.controls.commit(rig.b1)
    idle, trying = rects
    assert idle.solo_rect is None and trying.solo_rect is None
    assert trying.use_rect is not None and trying.close_rect is not None
    assert trying.close_rect[1] == trying.use_rect[1]


def test_library_right_click_curates_with_no_layer(tmp_path: Path) -> None:
    from cleave.viz.preset_context_menu import browser_preset_menu

    preset = _milk(tmp_path / "presets" / "Pack" / "x.milk")
    controls = make_controls(("layer_1",))
    controls.session.layers["layer_1"].locked = True
    items = {item.id: item for item in browser_preset_menu(controls, None, preset)()
             if hasattr(item, "id")}
    for name in ("preset.favourite", "preset.tags", "preset.blacklist"):
        assert items[name].enabled
    items["preset.tags"].run()
    controls.handle_modal_keydown(keydown(pygame.K_ESCAPE))
    items["preset.blacklist"].run()
    controls.handle_modal_keydown(keydown(pygame.K_RETURN))
    assert controls.library.is_blacklisted(preset)


def _use_from_library(tmp_path: Path, *, setup) -> tuple:
    trial = _milk(tmp_path / "presets" / "Pack" / "x.milk")
    controls = make_controls(("layer_1", "layer_2"), project_dir=tmp_path / "project")
    layer = controls.session.layers["layer_2"]
    setup(layer)
    controls.browse_library("all_favourites")
    controls.preset_browser.commit(trial)
    controls.handle_modal_keydown(keydown(pygame.K_DOWN))
    controls.handle_modal_keydown(keydown(pygame.K_RETURN))
    assert not controls.preset_browser.active
    return controls, layer, trial


def test_use_on_a_layer_opens_the_inspector_on_its_preset(tmp_path: Path) -> None:
    controls, layer, trial = _use_from_library(tmp_path, setup=lambda _layer: None)
    focus = controls.shell_focus
    assert focus.selected_id == layer_page_node_id("layer_2", LAYER_PAGE_MILKDROP_PRESET)
    assert focus.region is ShellRegion.INSPECTOR
    assert focus.inspector_cursor == RowDescriptor(RowKind.TRACK_PRESET, slot="layer_2")
    assert layer.playlist.current == trial
    assert layer.preset_list == []


@pytest.mark.parametrize("trigger", ["timer", "projectm"])
def test_use_on_a_switching_layer_adds_to_its_list_and_opens_the_entry(
    tmp_path: Path, trigger: str
) -> None:
    def setup(layer) -> None:
        layer.preset_switching = "on"
        layer.preset_switching_trigger = trigger
        layer.preset_list = [
            PresetListEntry(str(_milk(tmp_path / f"{name}.milk"))) for name in "ab"
        ]

    controls, layer, trial = _use_from_library(tmp_path, setup=setup)
    assert len(layer.preset_list) == 3
    assert layer.preset_list[2].display_name == trial.name
    assert layer.playlist.current == trial
    focus = controls.shell_focus
    assert focus.selected_id == layer_page_node_id("layer_2", LAYER_PAGE_PRESET_LIST)
    assert focus.region is ShellRegion.INSPECTOR
    assert focus.inspector_cursor == RowDescriptor(
        RowKind.TRACK_PRESET_LIST_ITEM, slot="layer_2", preset_index=2
    )
    controls.edit_history.undo()
    assert len(layer.preset_list) == 2
