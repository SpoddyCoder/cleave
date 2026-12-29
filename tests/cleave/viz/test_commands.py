"""Command registry: taxonomy, resolved shortcuts, and wired controllers."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pygame

from cleave.viz.commands import (
    MENUS,
    CommandContext,
    MenuSeparator,
    build_menus,
    command_by_id,
    command_context,
    command_for_shortcut,
    iter_commands,
    layer_focus_commands,
)
from cleave.viz.focus_nav import MainFocus, TimelineFocus
from cleave.viz.help_content import help_focus_descriptor
from cleave.viz.inspector import build_inspector_rows, page_command_ids
from cleave.viz.modal import ModalKind
from cleave.viz.navigator import layer_node_id
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_spec import apply_field_action, row_spec
from cleave.viz.session import LayerRuntime
from cleave.viz.shell_focus import ShellRegion
from cleave.timeline import SlotCue, TimelineLane
from cleave.viz.theme import palette
from tests.support.viz import (
    keydown,
    make_controls,
    make_controls_with_manager,
    make_playlist,
    mutate_dirty,
)


_SLOTS = (("slot_a", "snare"), ("slot_b", "pad"))

_PROJECT_PAGE_IDS = (
    "page.project.settings",
)
_SETTINGS_PAGE_IDS = (
    "page.settings.general",
    "page.settings.ui",
    "page.settings.latency",
    "page.settings.dev_tools",
)
_PRESETS_MENU_IDS = (
    "page.presets.library",
    "presets.manage_tags",
    "presets.curation_mode",
    "presets.import_favourites",
    "page.presets.screening",
    "presets.import_blacklists",
    "presets.download_packs",
    "presets.check_new",
    "presets.back_up_curation",
    "presets.restore_curation",
)

_STATIC_IDS = (
    "file.new",
    "file.open",
    "file.save",
    "file.download_packages",
    "file.quit",
    "edit.undo",
    "edit.redo",
    "edit.cut",
    "edit.copy",
    "edit.paste",
    "edit.paste_after",
    "edit.duplicate",
    "edit.select_all",
    "view.page_back",
    "view.page_forward",
    "view.play_fullscreen",
    "view.fullscreen_editor",
    "view.hold_text",
    "view.preview_quality.output",
    "view.preview_quality.full-quality",
    "view.preview_quality.balanced",
    "view.preview_quality.performance",
    "view.preview_quality.ultra-performance",
    "view.show_fps",
    "view.timeline_strip",
    "view.navigator_sections.keep-open",
    "view.navigator_sections.one-at-a-time",
    "view.navigator_sections.compact",
    "view.reset_panel_layout",
    *_PROJECT_PAGE_IDS,
    "project.separate",
    "project.render",
    "project.backup",
    "project.restore",
    *_PRESETS_MENU_IDS,
    *_SETTINGS_PAGE_IDS,
    "help.overlay",
    "help.user_guide",
    "help.check_for_updates",
    "help.about",
)

_OFF_MENU_IDS = (
    "presets.screen",
    "presets.reset_favourites",
    "presets.reset_blacklists",
    "settings.measure_latency",
    "settings.calibrate_tap_timing",
    "project.settings",
    "render.edit_overlays",
    "render.edit_post_fx",
    "timeline.song_markers",
    "layers.add",
    "layers.delete",
    "timeline.generate",
    "timeline.fill_all_rows",
    "timeline.snap_clips",
    "timeline.snap_song_markers",
    "timeline.set_cut_type",
)

_DISABLED_IDS = (
    "project.separate",
    "edit.undo",
    "edit.redo",
    "view.page_back",
    "view.page_forward",
    "layers.add",
    "layers.delete",
)


def _menus():
    return build_menus(_SLOTS)


def _row_ids(menu) -> list[str | None]:
    return [
        None if isinstance(item, MenuSeparator) else item.id for item in menu.items
    ]


def _fake_controls(
    *,
    editor_mode: str = "visualizer",
    solo_slot: str | None = None,
    config_dirty: bool = False,
    render_busy: bool = False,
    backup_busy: bool = False,
    help_visible: bool = False,
    selected_id: str = "settings",
    can_add: bool = False,
    can_remove: bool = False,
    recording: bool = False,
):
    return SimpleNamespace(
        edit_history=SimpleNamespace(
            can_undo=False, can_redo=False, undo_locked=False, redo_locked=False
        ),
        preset_edit_target=lambda: None,
        strip_clip_row=lambda: None,
        preset_clipboard=SimpleNamespace(paste_hint=lambda: "Nothing copied"),
        clip_clipboard=SimpleNamespace(paste_hint=lambda slot: "No clips copied"),
        preset_browser=SimpleNamespace(browser=None),
        session=SimpleNamespace(
            settings=SimpleNamespace(editor_mode=editor_mode),
            layers={},
            solo_slot=solo_slot,
            help_visible=help_visible,
            timeline=SimpleNamespace(
                recording=recording,
                panel_open=False,
                locked=False,
            ),
            hold_text=False,
            overlays=SimpleNamespace(
                text_layers=[],
            ),
            post_fx=SimpleNamespace(enabled=False, locked=False),
            layout=SimpleNamespace(mode="stack", locked=False),
        ),
        config_dirty=config_dirty,
        project_render=SimpleNamespace(busy=render_busy, prompt=MagicMock()),
        project_backup=SimpleNamespace(
            busy=backup_busy, prompt_back_up=MagicMock(), prompt_restore=MagicMock()
        ),
        prompt_save_config=MagicMock(),
        stop_take=MagicMock(),
        show_notification=MagicMock(),
        request_quit=MagicMock(),
        prompt_download_packages=MagicMock(),
        prompt_download_preset_packs=MagicMock(),
        new_presets=SimpleNamespace(prompt=MagicMock()),
        curation_backup=SimpleNamespace(prompt_back_up=MagicMock(), prompt_restore=MagicMock()),
        blacklist_reset=SimpleNamespace(prompt=MagicMock()),
        favourites_reset=SimpleNamespace(prompt=MagicMock()),
        default_blacklists=SimpleNamespace(prompt=MagicMock()),
        shipped_favourites=SimpleNamespace(prompt=MagicMock()),
        prompt_about=MagicMock(),
        user_guide=SimpleNamespace(prompt=MagicMock()),
        updates=SimpleNamespace(check_now=MagicMock(), checking=False),
        editor_mode=SimpleNamespace(toggle_editor_mode=MagicMock()),
        tap_sync=SimpleNamespace(prompt_start=MagicMock()),
        av_sync=SimpleNamespace(prompt_start=MagicMock()),
        shell_focus=SimpleNamespace(
            selected_id=selected_id,
            region=ShellRegion.NAVIGATOR,
        ),
        focus_cursor=object(),
        layer_lifecycle=SimpleNamespace(
            can_add=lambda: can_add,
            can_remove=lambda: can_remove,
            add=MagicMock(),
            prompt_delete=MagicMock(),
        ),
        navigator=SimpleNamespace(
            select=MagicMock(),
            activate=MagicMock(),
            history_targets=lambda: (None, None),
            go_back=MagicMock(),
            go_forward=MagicMock(),
        ),
        cfg=SimpleNamespace(
            editor=SimpleNamespace(
                preview_quality="full-quality",
                show_fps=False,
                navigator_sections="keep-open",
            ),
        ),
    )


def test_menus_list_taxonomy_ids_once() -> None:
    menus = _menus()
    assert [menu.label for menu in menus] == [
        "File",
        "Edit",
        "View",
        "Project",
        "Presets",
        "Settings",
        "Help",
    ]
    assert _row_ids(menus[0]) == [
        "file.new",
        "file.open",
        "file.save",
        None,
        "file.download_packages",
        None,
        "file.quit",
    ]
    assert _row_ids(menus[1]) == [
        "edit.undo",
        "edit.redo",
        None,
        "edit.cut",
        "edit.copy",
        "edit.paste",
        "edit.paste_after",
        "edit.duplicate",
        None,
        "edit.select_all",
    ]
    assert _row_ids(menus[2]) == [
        "view.page_back",
        "view.page_forward",
        None,
        "view.play_fullscreen",
        "view.fullscreen_editor",
        "view.preview_quality",
        "view.hold_text",
        "view.show_fps",
        None,
        "view.timeline_strip",
        "view.navigator_sections",
        "view.reset_panel_layout",
    ]
    assert _row_ids(menus[3]) == [
        *_PROJECT_PAGE_IDS,
        None,
        "project.render",
        "project.separate",
        None,
        "project.backup",
        "project.restore",
    ]
    assert _row_ids(menus[4]) == [
        "page.presets.library",
        "presets.manage_tags",
        None,
        "presets.curation_mode",
        "presets.import_favourites",
        None,
        "page.presets.screening",
        "presets.import_blacklists",
        None,
        "presets.download_packs",
        "presets.check_new",
        None,
        "presets.back_up_curation",
        "presets.restore_curation",
    ]
    assert _row_ids(menus[5]) == [
        "page.settings.general",
        "page.settings.ui",
        "page.settings.latency",
        None,
        "page.settings.dev_tools",
    ]
    assert _row_ids(menus[6]) == [
        "help.overlay",
        "help.user_guide",
        "help.check_for_updates",
        None,
        "help.about",
    ]
    ids = [command.id for command in iter_commands(menus)]
    assert len(ids) == len(set(ids))
    assert set(ids) == set(_STATIC_IDS)
    assert not any(command_id in ids for command_id in _OFF_MENU_IDS)
    assert not any(command_id.startswith("layers.focus.") for command_id in ids)
    assert "Start render…" not in [command.label for command in iter_commands(menus)]
    assert "Edit timeline" not in [command.label for command in iter_commands(menus)]
    assert [menu.label for menu in MENUS] == [menu.label for menu in menus]
    assert not any(
        command.id.startswith("layers.focus.") for command in iter_commands(MENUS)
    )
    for menu in menus:
        row_ids = _row_ids(menu)
        assert row_ids[0] is not None
        assert row_ids[-1] is not None
        assert not any(
            left is None and right is None
            for left, right in zip(row_ids, row_ids[1:])
        )


def test_layer_jumps_use_given_labels() -> None:
    jumps = layer_focus_commands((("layer_9", "snare"), ("layer_2", "pad")))
    assert [(command.id, command.label, command.shortcut) for command in jumps] == [
        ("layers.focus.layer_9", "Layer 1  snare", "1"),
        ("layers.focus.layer_2", "Layer 2  pad", "2"),
    ]
    assert all(command.kind == "jump" for command in jumps)
    ninth = layer_focus_commands(tuple((f"s{i}", f"stem-{i}") for i in range(9)))
    assert ninth[7].shortcut == "8"
    assert ninth[8].shortcut is None


def test_only_project_render_owns_ctrl_r() -> None:
    menus = _menus()
    owners = [
        command
        for command in iter_commands(menus)
        if command.shortcut == "Ctrl+R"
    ]
    assert [command.id for command in owners] == ["project.render"]
    assert command_for_shortcut(pygame.K_r, pygame.KMOD_CTRL) is owners[0]
    assert command_for_shortcut(pygame.K_r, pygame.KMOD_LCTRL) is owners[0]
    assert command_for_shortcut(pygame.K_r, 0) is None
    assert all(command.shortcut != "R" for command in iter_commands(menus))


def test_later_shortcuts_stay_on_rows_but_do_not_resolve() -> None:
    menus = _menus()
    assert command_by_id("file.new", menus).shortcut == "Ctrl+N"
    assert command_by_id("file.open", menus).shortcut == "Ctrl+O"
    assert command_by_id("layers.add", menus).shortcut == "Ctrl+L"
    editor = command_for_shortcut(pygame.K_COMMA, pygame.KMOD_CTRL)
    assert editor is not None
    assert editor.id == "page.settings.ui"
    assert editor.shortcut == "Ctrl+,"
    assert command_for_shortcut(pygame.K_l, pygame.KMOD_CTRL).id == "layers.add"
    layer = command_for_shortcut(pygame.K_1, 0, menus)
    assert layer is not None
    assert layer.id == "layers.focus.slot_a"
    assert layer.shortcut == "1"
    assert layer not in tuple(iter_commands(menus))
    assert command_for_shortcut(pygame.K_n, pygame.KMOD_CTRL).id == "file.new"
    assert command_for_shortcut(pygame.K_o, pygame.KMOD_CTRL).id == "file.open"
    assert command_for_shortcut(pygame.K_t, 0) is None
    assert command_for_shortcut(pygame.K_COMMA, pygame.KMOD_CTRL).id == "page.settings.ui"
    assert command_for_shortcut(pygame.K_1, 0) is None
    assert command_for_shortcut(pygame.K_s, pygame.KMOD_CTRL).id == "file.save"
    assert command_for_shortcut(pygame.K_q, pygame.KMOD_CTRL).id == "file.quit"
    assert command_for_shortcut(pygame.K_h, 0).id == "help.overlay"
    assert command_for_shortcut(pygame.K_h, pygame.KMOD_CTRL) is None
    assert command_for_shortcut(pygame.K_F11, 0).id == "view.fullscreen_editor"
    assert command_for_shortcut(pygame.K_f, pygame.KMOD_CTRL).id == "view.play_fullscreen"
    assert command_for_shortcut(pygame.K_f, 0) is None


def test_disabled_items_stay_disabled() -> None:
    menus = _menus()
    ctx = CommandContext()
    for command_id in _DISABLED_IDS:
        assert command_by_id(command_id, menus).enabled(ctx) is False
    assert {
        command.id for command in iter_commands(menus) if command.kind == "jump"
    } == {*_PROJECT_PAGE_IDS, "page.presets.library", "page.presets.screening", *_SETTINGS_PAGE_IDS}
    for command in layer_focus_commands(_SLOTS):
        assert command.enabled(ctx) is True
        assert command.kind == "jump"


def test_editor_shortcut_opens_the_settings_ui_page() -> None:
    menus = _menus()
    controls = make_controls(("layer_1",))
    editor = command_for_shortcut(pygame.K_COMMA, pygame.KMOD_CTRL, menus)
    assert editor is not None
    assert editor.id == "page.settings.ui"
    assert editor.kind == "jump"
    assert editor.enabled(CommandContext()) is True
    assert editor in tuple(iter_commands(menus))

    editor.run(controls)
    assert controls.shell_focus.selected_id == "settings.ui"
    assert controls.shell_focus.region is ShellRegion.INSPECTOR

    assert command_for_shortcut(pygame.K_COMMA, pygame.KMOD_CTRL) is editor
    assert command_for_shortcut(pygame.K_r, pygame.KMOD_CTRL).id == "project.render"


def test_new_and_open_are_enabled_outside_blocked_sessions() -> None:
    menus = _menus()
    new = command_by_id("file.new", menus)
    open_project = command_by_id("file.open", menus)
    assert new.label == "New project…"
    assert open_project.label == "Open project…"
    assert new.enabled(CommandContext()) is True
    assert open_project.enabled(CommandContext()) is True
    assert new.enabled(CommandContext(timeline_recording=True)) is True
    for blocked in (
        CommandContext(editor_mode="preset_curation"),
        CommandContext(render_busy=True),
    ):
        assert new.enabled(blocked) is False
        assert open_project.enabled(blocked) is False

    controls = _fake_controls()
    controls.project_switch = SimpleNamespace(
        prompt_new=MagicMock(),
        prompt_open=MagicMock(),
    )
    new.run(controls)
    open_project.run(controls)
    controls.project_switch.prompt_new.assert_called_once_with()
    controls.project_switch.prompt_open.assert_called_once_with()

    blocked = _fake_controls(render_busy=True)
    blocked.project_switch = SimpleNamespace(
        prompt_new=MagicMock(),
        prompt_open=MagicMock(),
    )
    new.run(blocked)
    open_project.run(blocked)
    blocked.project_switch.prompt_new.assert_not_called()
    blocked.project_switch.prompt_open.assert_not_called()


def test_disabled_run_does_not_call_a_controller() -> None:
    menus = _menus()
    controls = _fake_controls()
    for command in iter_commands(menus):
        if command.enabled(CommandContext()):
            continue
        command.run(controls)
    controls.prompt_save_config.assert_not_called()
    controls.request_quit.assert_not_called()
    controls.project_render.prompt.assert_not_called()
    controls.editor_mode.toggle_editor_mode.assert_not_called()
    controls.tap_sync.prompt_start.assert_not_called()
    controls.av_sync.prompt_start.assert_not_called()
    controls.layer_lifecycle.add.assert_not_called()
    controls.layer_lifecycle.prompt_delete.assert_not_called()
    controls.navigator.select.assert_not_called()
    controls.navigator.activate.assert_not_called()


def test_save_and_render_honor_curation_solo_and_busy() -> None:
    menus = _menus()
    save = command_by_id("file.save", menus)
    render = command_by_id("project.render", menus)
    assert save.label_role is not None
    assert save.label_role(CommandContext()) == palette().value
    assert save.label_role(CommandContext(config_dirty=True)) == palette().config_dirty
    assert save.enabled(CommandContext()) is True
    assert save.enabled(CommandContext(editor_mode="preset_curation")) is False
    assert save.enabled(CommandContext(solo_slot="slot_a")) is False
    assert render.enabled(CommandContext()) is True
    assert render.enabled(CommandContext(editor_mode="preset_curation")) is False
    assert render.enabled(CommandContext(render_busy=True)) is False

    blocked = _fake_controls(editor_mode="preset_curation")
    save.run(blocked)
    render.run(blocked)
    blocked.prompt_save_config.assert_not_called()
    blocked.project_render.prompt.assert_not_called()

    solo = _fake_controls(solo_slot="slot_a")
    save.run(solo)
    solo.prompt_save_config.assert_not_called()

    busy = _fake_controls(render_busy=True)
    render.run(busy)
    busy.project_render.prompt.assert_not_called()


def test_project_backup_and_restore_gate_like_project_switch() -> None:
    menus = _menus()
    backup = command_by_id("project.backup", menus)
    restore = command_by_id("project.restore", menus)
    assert backup.label == "Back up…"
    assert restore.label == "Restore…"
    for command in (backup, restore):
        assert command.enabled(CommandContext()) is True
        assert command.enabled(CommandContext(editor_mode="preset_curation")) is False
        assert command.enabled(CommandContext(render_busy=True)) is False
        assert command.enabled(CommandContext(timeline_recording=True)) is True
        assert command.enabled(CommandContext(project_backup_busy=True)) is False

    controls = _fake_controls()
    backup.run(controls)
    restore.run(controls)
    controls.project_backup.prompt_back_up.assert_called_once_with()
    controls.project_backup.prompt_restore.assert_called_once_with()

    busy = _fake_controls(backup_busy=True)
    backup.run(busy)
    restore.run(busy)
    busy.project_backup.prompt_back_up.assert_not_called()
    busy.project_backup.prompt_restore.assert_not_called()


def test_wired_run_calls_controllers() -> None:
    menus = _menus()
    controls = _fake_controls(help_visible=False)
    command_by_id("file.save", menus).run(controls)
    command_by_id("file.quit", menus).run(controls)
    command_by_id("project.render", menus).run(controls)
    command_by_id("presets.curation_mode", menus).run(controls)
    command_by_id("settings.measure_latency", menus).run(controls)
    command_by_id("settings.calibrate_tap_timing", menus).run(controls)
    command_by_id("presets.check_new", menus).run(controls)
    command_by_id("presets.back_up_curation", menus).run(controls)
    command_by_id("presets.restore_curation", menus).run(controls)
    command_by_id("presets.reset_blacklists", menus).run(controls)
    command_by_id("presets.reset_favourites", menus).run(controls)
    command_by_id("presets.import_blacklists", menus).run(controls)
    command_by_id("presets.import_favourites", menus).run(controls)
    controls.shipped_favourites.prompt.assert_called_once_with()
    command_by_id("file.download_packages", menus).run(controls)
    command_by_id("presets.download_packs", menus).run(controls)
    command_by_id("help.about", menus).run(controls)
    command_by_id("help.user_guide", menus).run(controls)
    command_by_id("help.check_for_updates", menus).run(controls)
    controls.updates.check_now.assert_called_once_with()
    controls.prompt_save_config.assert_called_once_with()
    controls.request_quit.assert_called_once_with()
    controls.project_render.prompt.assert_called_once_with()
    controls.editor_mode.toggle_editor_mode.assert_called_once_with()
    controls.prompt_download_packages.assert_called_once_with()
    controls.prompt_download_preset_packs.assert_called_once_with()
    controls.new_presets.prompt.assert_called_once_with()
    controls.curation_backup.prompt_back_up.assert_called_once_with()
    controls.curation_backup.prompt_restore.assert_called_once_with()
    controls.blacklist_reset.prompt.assert_called_once_with()
    controls.favourites_reset.prompt.assert_called_once_with()
    controls.default_blacklists.prompt.assert_called_once_with()
    controls.prompt_about.assert_called_once_with()
    controls.user_guide.prompt.assert_called_once_with()
    controls.tap_sync.prompt_start.assert_called_once_with()
    controls.av_sync.prompt_start.assert_called_once_with()

    curation = command_by_id("presets.curation_mode", menus)
    assert curation.kind == "check"
    assert curation.checked is not None
    assert curation.checked(CommandContext()) is False
    assert curation.checked(CommandContext(editor_mode="preset_curation")) is True

    help_item = command_by_id("help.overlay", menus)
    assert help_item.label == "Help"
    assert help_item.kind == "check"
    assert help_item.shortcut == "H"
    assert help_item.checked is not None
    assert help_item.checked(CommandContext()) is False
    assert help_item.checked(CommandContext(help_visible=True)) is True
    assert command_context(controls).help_visible is False

    help_item.run(controls)
    assert controls.session.help_visible is True
    assert help_item.checked(command_context(controls)) is True
    help_item.run(controls)
    assert controls.session.help_visible is False
    assert help_item.checked(command_context(controls)) is False


def test_fullscreen_editor_command_requests_toggle_and_reads_window_state() -> None:
    menus = _menus()
    controls = make_controls(("layer_1",))
    item = command_by_id("view.fullscreen_editor", menus)
    assert item.label == "Full screen editor"
    assert item.kind == "check"
    assert item.shortcut == "F11"
    assert item.checked is not None
    assert item.checked(command_context(controls)) is False

    item.run(controls)
    assert controls.window.consume_fullscreen_toggle() is True
    assert controls.window.consume_fullscreen_toggle() is False

    controls.window.fullscreen = True
    assert item.checked(command_context(controls)) is True


def test_play_fullscreen_command_requests_entering_play_full_screen() -> None:
    controls = make_controls(("layer_1",))
    item = command_by_id("view.play_fullscreen", _menus())
    assert item.label == "Play full screen"
    assert item.kind == "command"
    assert item.shortcut == "Ctrl+F"

    item.run(controls)
    assert controls.window.consume_play_fullscreen() is True
    assert controls.window.consume_play_fullscreen() is None


def test_request_quit_clean_sets_pending_exit() -> None:
    controls = make_controls(("layer_1",))
    assert controls.try_quit() is True
    assert controls.consume_pending_exit() is False

    controls.request_quit()
    assert not controls.modal_host.active
    assert controls.consume_pending_exit() is True
    assert controls.consume_pending_exit() is False


def test_request_quit_dirty_opens_unsaved_prompt_without_exiting() -> None:
    controls = make_controls(("layer_1",))
    mutate_dirty(controls)
    controls.request_quit()
    assert controls.pending_exit is False
    modal = controls.modal_host.view_state()
    assert modal is not None
    assert modal.kind == ModalKind.UNSAVED_QUIT

    controls.handle_modal_keydown(keydown(pygame.K_RIGHT))
    controls.handle_modal_keydown(keydown(pygame.K_RETURN))
    assert controls.consume_pending_exit() is True


def test_layer_add_and_delete_follow_context_flags() -> None:
    add = command_by_id("layers.add")
    delete = command_by_id("layers.delete")
    assert add.enabled(CommandContext(can_add_layer=True)) is True
    assert add.enabled(CommandContext(can_add_layer=False)) is False
    assert (
        add.enabled(CommandContext(can_add_layer=True, editor_mode="preset_curation"))
        is False
    )
    assert (
        delete.enabled(CommandContext(selected_slot="layer_1", can_remove_layer=True))
        is True
    )
    assert delete.enabled(CommandContext(can_remove_layer=True)) is False
    assert (
        delete.enabled(CommandContext(selected_slot="layer_1", can_remove_layer=False))
        is False
    )
    assert (
        delete.enabled(
            CommandContext(
                selected_slot="layer_1",
                can_remove_layer=True,
                editor_mode="preset_curation",
            )
        )
        is False
    )

    curated = _fake_controls(
        can_add=True,
        can_remove=True,
        editor_mode="preset_curation",
        selected_id="layer:layer_1",
    )
    add.run(curated)
    delete.run(curated)
    curated.layer_lifecycle.add.assert_not_called()
    curated.layer_lifecycle.prompt_delete.assert_not_called()

    missing_slot = _fake_controls(can_add=True, can_remove=True, selected_id="layers")
    assert command_context(missing_slot).selected_slot is None
    delete.run(missing_slot)
    missing_slot.layer_lifecycle.prompt_delete.assert_not_called()

    ready = _fake_controls(
        can_add=True, can_remove=True, selected_id="layer:layer_1"
    )
    ctx = command_context(ready)
    assert ctx.selected_slot == "layer_1"
    assert ctx.can_add_layer is True
    assert ctx.can_remove_layer is True
    assert ctx.timeline_scope is False
    add.run(ready)
    delete.run(ready)
    ready.layer_lifecycle.add.assert_called_once_with()
    ready.layer_lifecycle.prompt_delete.assert_called_once_with("layer_1")

    recording = _fake_controls(recording=True)
    assert command_context(recording).timeline_scope is True


def test_command_context_reads_live_layer_flags() -> None:
    controls, manager = make_controls_with_manager(("layer_1", "layer_2"))
    controls.shell_focus.selected_id = "project"
    ctx = command_context(controls)
    assert ctx.selected_slot is None
    assert ctx.can_add_layer is True
    assert ctx.can_remove_layer is True
    assert ctx.timeline_scope is False

    controls.shell_focus.selected_id = layer_node_id("layer_2")
    assert command_context(controls).selected_slot == "layer_2"

    controls.focus_cursor = TimelineFocus(1)
    assert command_context(controls).timeline_scope is False
    controls.set_shell_region(ShellRegion.TIMELINE)
    assert command_context(controls).timeline_scope is True
    controls.set_shell_region(ShellRegion.NAVIGATOR)
    controls.focus_cursor = MainFocus(
        RowDescriptor(RowKind.POST_FX_HEADER)
    )
    controls.session.timeline.recording = True
    assert command_context(controls).timeline_scope is True

    manager.can_add.return_value = False
    manager.can_remove.return_value = False
    ctx = command_context(controls)
    assert ctx.can_add_layer is False
    assert ctx.can_remove_layer is False

    plain = make_controls(("layer_1",))
    plain.shell_focus.selected_id = layer_node_id("layer_1")
    ctx = command_context(plain)
    assert ctx.selected_slot == "layer_1"
    assert ctx.can_add_layer is False
    assert ctx.can_remove_layer is False


def test_menu_and_inspector_share_layer_add_and_delete() -> None:
    menus = _menus()
    controls, _manager = make_controls_with_manager(("layer_1", "layer_2"))
    controls.shell_focus.selected_id = layer_node_id("layer_1")
    controls.layer_lifecycle.add = MagicMock()
    controls.layer_lifecycle.prompt_delete = MagicMock()
    add = command_by_id("layers.add", menus)
    delete = command_by_id("layers.delete", menus)
    assert add.run is command_by_id("layers.add").run
    assert delete.run is command_by_id("layers.delete").run

    add.run(controls)
    controls.layer_lifecycle.add.assert_called_once_with()
    delete.run(controls)
    controls.layer_lifecycle.prompt_delete.assert_called_once_with("layer_1")

    view = controls.build_view_state(paused=False)
    focus = controls.shell_focus
    add_row = next(
        row
        for row in build_inspector_rows(view, "layers")
        if "layers.add" in row.command_ids
    )
    delete_row = next(
        row
        for row in build_inspector_rows(
            view, layer_node_id("layer_1")
        )
        if "layers.delete" in row.command_ids
    )
    controls.layer_lifecycle.add.reset_mock()
    controls.layer_lifecycle.prompt_delete.reset_mock()
    controls.shell_focus.selected_id = "layers"
    controls.inspector.activate(add_row)
    controls.layer_lifecycle.add.assert_called_once_with()
    controls.layer_lifecycle.prompt_delete.assert_not_called()

    controls.layer_lifecycle.add.reset_mock()
    controls.shell_focus.selected_id = layer_node_id("layer_1")
    controls.inspector.activate(delete_row)
    controls.layer_lifecycle.prompt_delete.assert_called_once_with("layer_1")
    controls.layer_lifecycle.add.assert_not_called()


def test_layer_jumps_select_the_layer_inspector() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    jump = layer_focus_commands((("layer_2", "pad"),))[0]
    assert jump.enabled(CommandContext()) is True
    assert jump.id == "layers.focus.layer_2"
    assert jump.label == "Layer 1  pad"
    assert jump.shortcut == "1"
    jump.run(controls)
    assert controls.shell_focus.selected_id == layer_node_id("layer_2")
    assert controls.shell_focus.region is ShellRegion.INSPECTOR


def test_layer_digits_jump_except_during_a_take() -> None:
    slots = tuple((f"layer_{number}", f"stem-{number}") for number in range(1, 9))
    menus = build_menus(slots)
    assert command_for_shortcut(pygame.K_l, pygame.KMOD_CTRL, menus).id == "layers.add"
    assert (
        command_for_shortcut(
            pygame.K_l, pygame.KMOD_CTRL, menus, timeline_scope=True
        ).id
        == "layers.add"
    )
    for number in range(1, 9):
        key = getattr(pygame, f"K_{number}")
        command = command_for_shortcut(key, 0, menus)
        assert command is not None
        assert command.id == f"layers.focus.layer_{number}"
        assert command.id not in {item.id for item in iter_commands(menus)}
        assert command_for_shortcut(key, 0, menus, timeline_scope=True).id == command.id
        assert (
            command_for_shortcut(key, 0, menus, timeline_scope=True, recording=True)
            is None
        )
    controls = make_controls(("layer_1", "layer_2"))
    focused = command_for_shortcut(
        pygame.K_2,
        0,
        build_menus((("layer_1", "a"), ("layer_2", "b"))),
    )
    assert focused is not None
    focused.run(controls)
    assert controls.shell_focus.selected_id == layer_node_id("layer_2")
    assert controls.shell_focus.region is ShellRegion.INSPECTOR
    assert command_for_shortcut(pygame.K_1, 0) is None
    assert command_for_shortcut(pygame.K_r, 0, menus) is None
    assert command_for_shortcut(pygame.K_r, pygame.KMOD_CTRL, menus).id == "project.render"
    assert [
        command.id
        for command in iter_commands(menus)
        if command.shortcut == "Ctrl+R"
    ] == ["project.render"]


def test_add_selects_new_layer_and_delete_selects_neighbour() -> None:
    controls, manager = make_controls_with_manager(("layer_1", "layer_2"))
    controls.shell_focus.selected_id = "layers"
    controls.shell_focus.nav_expanded.discard("layers")

    def add_layer() -> str:
        slot = "layer_3"
        controls.session.layer_z_order.append(slot)
        controls.session.layers[slot] = LayerRuntime(
            playlist=make_playlist(slot),
            browse_floor=Path("/tmp/presets") / slot,
            stem="bass",
            opacity_pct=50,
        )
        return slot

    manager.add_layer.side_effect = add_layer
    controls.layer_lifecycle.add()
    assert controls.shell_focus.selected_id == layer_node_id("layer_3")
    assert controls.shell_focus.region is ShellRegion.INSPECTOR
    assert "layers" in controls.shell_focus.nav_expanded

    def remove_layer(slot: str) -> None:
        controls.session.layer_z_order.remove(slot)
        del controls.session.layers[slot]

    manager.remove_layer.side_effect = remove_layer
    controls.shell_focus.selected_id = layer_node_id("layer_2")
    controls.layer_lifecycle.confirm_delete("layer_2")
    assert controls.shell_focus.selected_id == layer_node_id("layer_3")
    assert controls.shell_focus.region is ShellRegion.INSPECTOR

    controls.layer_lifecycle.confirm_delete("layer_3")
    assert controls.shell_focus.selected_id == layer_node_id("layer_1")

    controls.layer_lifecycle.confirm_delete("layer_1")
    assert controls.shell_focus.selected_id == "layers"
    assert controls.shell_focus.region is ShellRegion.INSPECTOR


def test_undo_is_disabled_with_no_history_and_run_is_a_noop() -> None:
    undo = command_by_id("edit.undo")
    assert undo.enabled(CommandContext()) is False
    controls = make_controls(("layer_1",))
    controls.undo = MagicMock()
    undo.run(controls)
    controls.undo.assert_not_called()


def test_undo_and_redo_follow_a_snap_and_their_shortcuts_resolve() -> None:
    controls = make_controls(("layer_1",), beat_times=(0.0, 1.0))
    lanes = controls.session.timeline.lanes
    lanes["layer_1"] = TimelineLane(
        baseline=0.0, cues=[SlotCue(t=0.4, level=1.0)]
    )
    undo = command_by_id("edit.undo")
    redo = command_by_id("edit.redo")
    assert undo.enabled(command_context(controls)) is False

    controls.prompt_snap_clips()
    view = controls.modal_host.view_state()
    controls.modal_host.set_form_value(0, view.form_rows[0].options.index("beats"))
    controls.modal_host.activate_option(0)
    assert controls.session.timeline.lanes["layer_1"].cues[0].t == 0.0
    assert undo.enabled(command_context(controls)) is True

    undo.run(controls)
    assert controls.session.timeline.lanes["layer_1"].cues[0].t == 0.4
    assert redo.enabled(command_context(controls)) is True
    redo.run(controls)
    assert controls.session.timeline.lanes["layer_1"].cues[0].t == 0.0

    assert command_for_shortcut(pygame.K_z, pygame.KMOD_CTRL) is undo
    assert command_for_shortcut(pygame.K_y, pygame.KMOD_CTRL) is redo


def test_left_and_right_move_between_paired_buttons() -> None:
    controls = make_controls(("layer_1",))
    controls.prompt_fill_all_rows = MagicMock()
    controls.prompt_generate_timeline = MagicMock()
    view = controls.build_view_state(paused=False)
    row = build_inspector_rows(view, "timeline")[-1]
    focus = controls.shell_focus
    focus.selected_id = "timeline"
    controls.inspector.focus_row(row)
    assert focus.inspector_command_id == "timeline.generate"

    right = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RIGHT, mod=0)
    left = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_LEFT, mod=0)
    controls.inspector.handle_keydown(right)
    assert focus.inspector_command_id == "timeline.fill_all_rows"
    controls.inspector.handle_keydown(right)
    assert focus.inspector_command_id == "timeline.fill_all_rows"

    controls.inspector.activate(row)
    controls.prompt_fill_all_rows.assert_called_once_with()
    controls.prompt_generate_timeline.assert_not_called()

    controls.inspector.handle_keydown(left)
    assert focus.inspector_command_id == "timeline.generate"


def test_timeline_actions_share_run_with_the_inspector() -> None:
    controls = make_controls(("layer_1",))
    controls.prompt_generate_timeline = MagicMock()
    controls.prompt_fill_all_rows = MagicMock()
    controls.prompt_snap_clips = MagicMock()
    controls.prompt_snap_song_markers = MagicMock()
    actions = (
        ("timeline.generate", RowKind.TIMELINE_GENERATE, controls.prompt_generate_timeline),
        ("timeline.fill_all_rows", RowKind.TIMELINE_FILL_ALL_ROWS, controls.prompt_fill_all_rows),
        ("timeline.snap_clips", RowKind.TIMELINE_SNAP_CLIPS, controls.prompt_snap_clips),
        (
            "timeline.snap_song_markers",
            RowKind.TIMELINE_SNAP_SONG_MARKERS,
            controls.prompt_snap_song_markers,
        ),
    )
    visualizer = CommandContext()
    locked = CommandContext(timeline_locked=True)
    recording = CommandContext(timeline_recording=True)
    curated = CommandContext(editor_mode="preset_curation")
    for command_id, _kind, _prompt in actions:
        command = command_by_id(command_id)
        assert command.enabled(visualizer) is True
        assert command.enabled(recording) is False
        assert command.wait_reason(recording) is not None
        assert command.enabled(locked) is False
        assert command.enabled(curated) is False

    view = controls.build_view_state(paused=False)
    rows = (
        *build_inspector_rows(view, "timeline"),
        *build_inspector_rows(view, "timeline.grid"),
    )
    by_id = {command: row for row in rows for command in row.command_ids}
    assert set(by_id) == {
        "timeline.generate",
        "timeline.fill_all_rows",
        "timeline.snap_clips",
        "timeline.snap_song_markers",
    }
    assert all(row.descriptor is None for row in by_id.values())
    descriptor_kinds = {
        row.descriptor.kind for row in rows if row.descriptor is not None
    }
    assert RowKind.TIMELINE_GENERATE not in descriptor_kinds
    assert RowKind.TIMELINE_FILL_ALL_ROWS not in descriptor_kinds
    assert RowKind.TIMELINE_SNAP_CLIPS not in descriptor_kinds
    assert RowKind.TIMELINE_SNAP_SONG_MARKERS not in descriptor_kinds

    controls.shell_focus.region = ShellRegion.INSPECTOR
    controls.shell_focus.selected_id = "timeline"
    for command_id, kind, prompt in actions:
        prompt.reset_mock()
        command_by_id(command_id).run(controls)
        prompt.assert_called_once_with()
        prompt.reset_mock()
        controls.inspector.focus_command(by_id[command_id], command_id)
        controls.inspector.activate(by_id[command_id])
        prompt.assert_called_once_with()
        prompt.reset_mock()
        assert apply_field_action(controls, RowDescriptor(kind)) is True
        prompt.assert_called_once_with()
        controls.shell_focus.inspector_command_id = command_id
        followed = help_focus_descriptor(
            RowDescriptor(RowKind.TIMELINE_HEADER),
            controls.shell_focus,
        )
        assert followed == RowDescriptor(kind)

    controls.session.timeline.locked = True
    assert command_context(controls).timeline_locked is True
    for command_id, kind, prompt in actions:
        prompt.reset_mock()
        command_by_id(command_id).run(controls)
        controls.inspector.focus_command(by_id[command_id], command_id)
        controls.inspector.activate(by_id[command_id])
        apply_field_action(controls, RowDescriptor(kind))
        prompt.assert_not_called()

    controls.session.timeline.locked = False
    controls.session.settings.editor_mode = "preset_curation"
    for command_id, kind, prompt in actions:
        prompt.reset_mock()
        command_by_id(command_id).run(controls)
        controls.inspector.focus_command(by_id[command_id], command_id)
        controls.inspector.activate(by_id[command_id])
        apply_field_action(controls, RowDescriptor(kind))
        prompt.assert_not_called()


def test_song_markers_is_not_a_menu_row() -> None:
    ids = [command.id for command in iter_commands(MENUS)]
    assert "timeline.song_markers" not in ids
    assert "Song markers" not in [command.label for command in iter_commands(MENUS)]


def test_inspector_only_timeline_actions_are_not_menu_commands() -> None:
    labels = [command.label for command in iter_commands(MENUS)]
    assert "Apply to Cues" not in labels
    assert "Remove from Cues" not in labels
    for label in (
        "Generate timeline…",
        "Fill all rows…",
        "Snap clips…",
        "Set cut type on clips…",
        "Snap clips to markers…",
    ):
        assert label not in labels

    controls = make_controls(("layer_1",))
    controls.session.song_markers.times = [10.0, 40.0]
    prompts = (
        ("timeline.set_cut_type", "prompt_set_cut_type"),
        ("timeline.snap_to_markers", "prompt_snap_clips_to_song_markers"),
    )
    for command_id, method_name in prompts:
        method = MagicMock()
        setattr(controls, method_name, method)
        command = command_by_id(command_id)
        command.run(controls)
        method.assert_called_once_with()
        controls.session.timeline.locked = True
        method.reset_mock()
        command.run(controls)
        method.assert_not_called()
        controls.session.timeline.locked = False

    view = controls.build_view_state(paused=False)
    marker_rows = build_inspector_rows(view, "timeline.song_markers")
    assert page_command_ids(view, "timeline.song_markers") == ("timeline.snap_to_markers",)
    marker = next(
        row
        for row in marker_rows
        if row.descriptor is not None
        and row.descriptor.kind is RowKind.SONG_MARKER_ITEM
    )
    assert not marker.command_ids

    controls.seek_to = MagicMock()
    marker_desc = RowDescriptor(RowKind.SONG_MARKER_ITEM, marker_index=1)
    row_spec(RowKind.SONG_MARKER_ITEM).apply_action(controls, marker_desc)
    controls.seek_to.assert_called_once_with(40.0)
    controls.session.timeline.locked = True
    controls.seek_to.reset_mock()
    row_spec(RowKind.SONG_MARKER_ITEM).apply_action(controls, marker_desc)
    controls.seek_to.assert_not_called()
    controls.session.timeline.locked = False
    controls.seek_to.reset_mock()
    row_spec(RowKind.SONG_MARKER_ITEM).apply_action(
        controls, RowDescriptor(RowKind.SONG_MARKER_ITEM)
    )
    controls.seek_to.assert_not_called()


def test_alt_arrows_resolve_to_page_back_and_forward_only_with_alt() -> None:
    menus = _menus()
    back = command_for_shortcut(pygame.K_LEFT, pygame.KMOD_ALT, menus)
    forward = command_for_shortcut(pygame.K_RIGHT, pygame.KMOD_LALT, menus)
    assert back is not None and back.id == "view.page_back"
    assert forward is not None and forward.id == "view.page_forward"
    assert command_for_shortcut(pygame.K_LEFT, 0, menus) is None
    assert command_for_shortcut(pygame.K_LEFT, pygame.KMOD_CTRL, menus) is None
    assert (
        command_for_shortcut(pygame.K_s, pygame.KMOD_CTRL | pygame.KMOD_ALT, menus)
        is None
    )


def test_page_back_and_forward_follow_the_history() -> None:
    menus = _menus()
    controls = make_controls(("layer_1",))
    back = command_by_id("view.page_back", menus)
    forward = command_by_id("view.page_forward", menus)
    assert back.enabled(command_context(controls)) is False
    history = controls.page_history
    for page_id in ("layout", "post_fx"):
        controls.shell_focus.selected_id = page_id
        history.observe(page_id, 0.0)
        history.observe(page_id, 5.0)
    assert back.enabled(command_context(controls)) is True
    assert forward.enabled(command_context(controls)) is False
    back.run(controls)
    assert controls.shell_focus.selected_id == "layout"
    assert forward.enabled(command_context(controls)) is True
    forward.run(controls)
    assert controls.shell_focus.selected_id == "post_fx"


def test_latency_buttons_have_their_own_help_and_run_their_tests() -> None:
    from unittest.mock import patch

    controls = make_controls(("layer_1",))
    pairs = (
        ("settings.measure_latency", RowKind.SETTINGS_MEASURE_AUDIO_LATENCY, "av_sync"),
        ("settings.calibrate_tap_timing", RowKind.SETTINGS_CALIBRATE_TAP_TIMING, "tap_sync"),
    )
    for command_id, kind, controller in pairs:
        controls.shell_focus.region = ShellRegion.INSPECTOR
        controls.shell_focus.inspector_command_id = command_id
        followed = help_focus_descriptor(
            RowDescriptor(RowKind.SETTINGS_LATENCY_HEADER), controls.shell_focus
        )
        assert followed == RowDescriptor(kind)
        assert row_spec(kind).help_description
        with patch.object(getattr(controls, controller), "prompt_start") as start:
            assert apply_field_action(controls, RowDescriptor(kind)) is True
            start.assert_called_once_with()


def test_reseparate_enabled_only_with_a_project_and_stem_split() -> None:
    command = command_by_id("project.separate")
    assert command.enabled(CommandContext(can_reseparate=True)) is True
    assert command.enabled(CommandContext()) is False
    assert command.enabled(CommandContext(can_reseparate=True, render_busy=True)) is False
    assert command_context(make_controls()).can_reseparate is False


def test_reseparate_asks_stem_count_then_requests_the_split(
    tmp_path: Path, monkeypatch
) -> None:
    from cleave.open_target import OpenTargetKind
    from cleave.project import write_manifest

    monkeypatch.setattr("cleave.viz.commands.stem_split_installed", lambda: True)
    project = tmp_path / "song"
    project.mkdir()
    write_manifest(
        project,
        slug="song",
        mix_filename="song.wav",
        original_path=project / "song.wav",
        demucs_model="htdemucs",
    )
    controls = make_controls(project_dir=project)
    assert command_context(controls).can_reseparate is True

    command_by_id("project.separate").run(controls)

    view = controls.modal_host.view_state()
    assert view is not None
    assert view.message == "Re-separate stems"
    assert view.options == ("4 stems (current)", "6 stems", "Cancel")
    assert view.focus_index == 1
    controls.modal_host.handle_keydown(keydown(pygame.K_RETURN))
    assert controls.consume_pending_switch() is True
    target = controls.project_switch.take_accepted()
    assert target is not None
    assert target.kind is OpenTargetKind.RESEPARATE
    assert target.path == project
    assert target.stem_count == 6


def test_clipboard_shortcuts_resolve_in_the_inspector_and_on_the_strip() -> None:
    ctrl = pygame.KMOD_CTRL
    shift = pygame.KMOD_SHIFT
    expected = {
        (pygame.K_x, ctrl): "edit.cut",
        (pygame.K_c, ctrl): "edit.copy",
        (pygame.K_v, ctrl): "edit.paste",
        (pygame.K_v, ctrl | shift): "edit.paste_after",
        (pygame.K_d, ctrl): "edit.duplicate",
    }
    for (key, mod), command_id in expected.items():
        command = command_for_shortcut(key, mod)
        assert command is not None and command.id == command_id
        on_strip = command_for_shortcut(key, mod, timeline_scope=True)
        assert on_strip is not None and on_strip.id == command_id
    undo = command_for_shortcut(pygame.K_z, ctrl | shift)
    assert undo is not None and undo.id == "edit.undo"


def test_select_all_resolves_only_on_the_strip() -> None:
    ctrl = pygame.KMOD_CTRL
    assert command_for_shortcut(pygame.K_a, ctrl) is None
    command = command_for_shortcut(pygame.K_a, ctrl, timeline_scope=True)
    assert command is not None and command.id == "edit.select_all"
    assert command.enabled(CommandContext(timeline_scope=True))
    assert not command.enabled(
        CommandContext(timeline_scope=True, timeline_recording=True)
    )
    assert not command.enabled(CommandContext())


def test_clipboard_commands_follow_the_focused_preset_row() -> None:
    from cleave.viz.preset_clipboard import PresetEditTarget

    entry = PresetEditTarget("layer_1", 0, locked=False)
    row = PresetEditTarget("layer_1", None, locked=False)
    locked = PresetEditTarget("layer_1", 0, locked=True)
    cut, copy, paste, paste_after = (
        command_by_id(i)
        for i in ("edit.cut", "edit.copy", "edit.paste", "edit.paste_after")
    )
    assert not copy.enabled(CommandContext())
    assert copy.enabled(CommandContext(browser_preset_selected=True))
    assert cut.enabled(CommandContext(preset_target=entry))
    assert not cut.enabled(CommandContext(preset_target=row))
    assert not cut.enabled(CommandContext(preset_target=locked))
    assert copy.enabled(CommandContext(preset_target=locked))
    assert not paste.enabled(CommandContext(preset_target=entry))
    assert paste.enabled(CommandContext(preset_target=entry, preset_paste_hint=None))
    assert paste.enabled(CommandContext(preset_target=row, preset_paste_hint=None))
    assert not paste_after.enabled(
        CommandContext(preset_target=row, preset_paste_hint=None)
    )
    assert not cut.enabled(
        CommandContext(preset_target=entry, editor_mode="preset_curation")
    )


def test_preview_quality_submenu_checks_the_setting_and_sets_it() -> None:
    from cleave.viz.commands import PREVIEW_QUALITY_COMMANDS, MenuSubmenu

    view = next(menu for menu in _menus() if menu.label == "View")
    submenu = next(item for item in view.items if isinstance(item, MenuSubmenu))
    assert submenu.label == "Preview quality"
    assert submenu.items == PREVIEW_QUALITY_COMMANDS
    assert [command.label for command in submenu.items] == [
        "Output",
        "Full quality",
        "Balanced",
        "Performance",
        "Ultra performance",
    ]
    ctx = CommandContext(preview_quality="balanced")
    assert [command.checked(ctx) for command in submenu.items] == [
        False, False, True, False, False,
    ]
    controls = make_controls(("layer_1",))
    from unittest.mock import patch

    with patch.object(
        controls.layer_lifecycle, "apply_preview_resolutions"
    ) as apply:
        command_by_id("view.preview_quality.performance").run(controls)
    assert controls.cfg.editor.preview_quality == "performance"
    apply.assert_called_once_with()


def test_show_fps_toggles_the_general_setting() -> None:
    from cleave.config_schema.editor import DEFAULT_SHOW_FPS

    assert DEFAULT_SHOW_FPS is False
    item = command_by_id("view.show_fps", _menus())
    assert item.kind == "check"
    assert item.checked(CommandContext(show_fps=True)) is True
    assert item.checked(CommandContext()) is False
    controls = MagicMock()
    controls.cfg.editor.show_fps = False
    item.run(controls)
    controls.settings.set_show_fps.assert_called_once_with(True)
