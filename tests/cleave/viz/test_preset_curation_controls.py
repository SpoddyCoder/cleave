"""Tests for favourite / blacklist / cast curation through the preset library."""

from __future__ import annotations

from pathlib import Path

import pygame

from cleave.preset_library import FavouriteTag, PresetLibrary
from cleave.preset_playlist import playlist_at_collection, playlist_at_dir
from cleave.viz.modal import (
    ButtonRole,
    ModalHost,
    ModalKind,
    ModalLabeledLine,
)
from cleave.viz.preset_curation_controls import PresetCurationController
from cleave.viz.session import LayerRuntime, TuningSession
from tests.support.viz import keydown, noop_layer_bindings
from tests.support.preset_list import entries


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _tree_snapshot(root: Path) -> dict[str, bytes]:
    return {
        str(p.relative_to(root)): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def _make_controller(
    root: Path,
    *,
    layer_bindings=noop_layer_bindings,
    notifications: list[str] | None = None,
) -> tuple[PresetCurationController, TuningSession, ModalHost, PresetLibrary]:
    library = PresetLibrary.in_memory()
    library.index(root)
    modal_host = ModalHost()
    playlist = playlist_at_dir(root / "pack", catalog=library)
    session = TuningSession(
        layer_z_order=["layer_1"],
        layers={
            "layer_1": LayerRuntime(
                playlist=playlist,
                browse_floor=root,
                stem="drums",
                opacity_pct=50,
                preset_list=entries(str(root / "pack" / "demo.milk")),
            ),
        },
    )
    controller = PresetCurationController(
        session,
        modal_host,
        layer_bindings(),
        library,
        on_notification=(
            notifications.append if notifications is not None else None
        ),
    )
    return controller, session, modal_host, library


def test_toggle_favourite_flips_flag_without_touching_files(tmp_path: Path) -> None:
    src = tmp_path / "pack" / "demo.milk"
    _write(src, "milk")
    notes: list[str] = []
    controller, _session, modal, library = _make_controller(
        tmp_path, notifications=notes
    )
    before = _tree_snapshot(tmp_path)

    controller.toggle_favourite(src)
    assert library.is_favourite(src)
    assert modal.view_state() is None
    controller.toggle_favourite(src)
    assert not library.is_favourite(src)

    assert notes == ["Favourited", "Removed from favourites"]
    assert _tree_snapshot(tmp_path) == before


def test_confirm_blacklist_hides_from_folder_but_keeps_preset_list(
    tmp_path: Path,
) -> None:
    src = tmp_path / "pack" / "demo.milk"
    _write(src, "milk")
    _write(tmp_path / "pack" / "other.milk", "other")
    preset_changes: list[str] = []
    locked: list[str] = []
    unlocked: list[str] = []
    controller, session, modal, library = _make_controller(
        tmp_path,
        layer_bindings=lambda: noop_layer_bindings(
            on_preset_change=lambda slot, playlist: preset_changes.append(slot),
            lock_preset_for_modal=lambda slot: locked.append(slot),
            unlock_preset_after_modal=lambda slot: unlocked.append(slot),
        ),
    )
    before = _tree_snapshot(tmp_path)

    controller.prompt_blacklist("layer_1", src)
    view = modal.view_state()
    assert view is not None
    assert view.message == "Blacklist preset: demo.milk?"
    modal.handle_keydown(keydown(pygame.K_RETURN))

    assert library.is_blacklisted(src)
    assert locked == ["layer_1"] and unlocked == ["layer_1"]
    layer = session.layers["layer_1"]
    assert [p.name for p in layer.playlist.paths] == ["other.milk"]
    assert preset_changes == ["layer_1"]
    assert layer.preset_list == entries(str(src))
    assert _tree_snapshot(tmp_path) == before


def test_cast_sets_role_and_none_clears_it(tmp_path: Path) -> None:
    src = tmp_path / "pack" / "demo.milk"
    _write(src, "milk")
    controller, _session, modal, library = _make_controller(tmp_path)

    controller.prompt_cast("layer_1", src)
    view = modal.view_state()
    assert view is not None
    assert view.options == ("bed", "pulse", "lead", "accent", "Cancel")
    modal.handle_keydown(keydown(pygame.K_RETURN))
    assert library.role_of(src) == "bed"

    controller.prompt_cast("layer_1", src)
    view = modal.view_state()
    assert view is not None
    assert view.kind == ModalKind.CONFIRM
    assert view.options == ("bed", "pulse", "lead", "accent", "None", "Cancel")
    assert view.option_roles[0] is ButtonRole.PRIMARY
    assert view.labeled_lines == (ModalLabeledLine("role", "bed"),)
    for _ in range(4):
        modal.handle_keydown(keydown(pygame.K_RIGHT))
    modal.handle_keydown(keydown(pygame.K_RETURN))
    assert library.role_of(src) is None



def test_cast_starts_on_the_current_role(tmp_path: Path) -> None:
    src = tmp_path / "pack" / "demo.milk"
    _write(src, "milk")
    controller, _session, modal, library = _make_controller(tmp_path)
    library.set_role(src, "lead")

    controller.prompt_cast("layer_1", src)
    view = modal.view_state()
    assert view is not None
    assert view.focus_index == 2
    assert view.option_roles[2] is ButtonRole.PRIMARY

def test_toggle_blacklist_confirms_on_and_clears_at_once(tmp_path: Path) -> None:
    src = tmp_path / "pack" / "demo.milk"
    _write(src, "milk")
    notes: list[str] = []
    controller, _session, modal, library = _make_controller(
        tmp_path, notifications=notes
    )

    controller.toggle_blacklist("layer_1", src)
    assert modal.view_state() is not None
    modal.handle_keydown(keydown(pygame.K_RETURN))
    assert library.is_blacklisted(src)

    controller.toggle_blacklist("layer_1", src)
    assert modal.view_state() is None
    assert not library.is_blacklisted(src)
    assert notes == ["Removed from blacklist"]


def test_curating_in_a_collection_keeps_the_current_preset(tmp_path: Path) -> None:
    a = tmp_path / "pack" / "a.milk"
    b = tmp_path / "pack" / "b.milk"
    _write(a, "a")
    _write(b, "b")
    preset_changes: list[str] = []
    controller, session, _modal, library = _make_controller(
        tmp_path,
        layer_bindings=lambda: noop_layer_bindings(
            on_preset_change=lambda slot, playlist: preset_changes.append(slot),
        ),
    )
    library.set_favourite(a, True)
    library.set_favourite(b, True)
    layer = session.layers["layer_1"]
    layer.playlist = playlist_at_collection(
        "all_favourites", current_dir=tmp_path / "pack", catalog=library
    )
    assert layer.playlist.current == a.resolve()

    controller.toggle_favourite(a)
    assert layer.playlist.paths == (a.resolve(), b.resolve())
    assert layer.playlist.current == a.resolve()
    assert preset_changes == []

    controller.toggle_favourite(b)
    assert layer.playlist.paths == (a.resolve(),)

    layer.playlist.step_sibling(1, preset_root=tmp_path)
    layer.playlist.step_sibling(-1, preset_root=tmp_path)
    assert layer.playlist.collection == "all_favourites"
    assert layer.playlist.paths == ()


def test_clearing_one_flag_keeps_the_other(tmp_path: Path) -> None:
    a = tmp_path / "pack" / "a.milk"
    b = tmp_path / "pack" / "b.milk"
    _write(a, "a")
    _write(b, "b")
    for collection, clear in (("all_favourites", "favourite"), ("blacklisted", "blacklist")):
        controller, session, _modal, library = _make_controller(tmp_path)
        for path in (a, b):
            library.set_favourite(path, True)
            library.set_blacklisted(path, True)
        layer = session.layers["layer_1"]
        layer.playlist = playlist_at_collection(
            collection, current_dir=tmp_path / "pack", catalog=library
        )

        if clear == "favourite":
            controller.toggle_favourite(a)
            assert (library.is_favourite(a), library.is_blacklisted(a)) == (False, True)
        else:
            controller.toggle_blacklist("layer_1", a)
            assert (library.is_favourite(a), library.is_blacklisted(a)) == (True, False)
        assert layer.playlist.current == a.resolve(), collection
        assert library.is_favourite(b) and library.is_blacklisted(b)


def test_tag_picker_applies_ticks_only_on_confirm(tmp_path: Path) -> None:
    src = tmp_path / "pack" / "demo.milk"
    _write(src, "milk")
    notes: list[str] = []
    controller, _session, modal, library = _make_controller(
        tmp_path, notifications=notes
    )
    library.add_tag("a-tier")
    library.add_tag("dark")
    library.add_tag("wash")

    controller.prompt_tag("layer_1", src)
    view = modal.view_state()
    assert view is not None and view.kind == ModalKind.LIST
    assert view.options == ("Confirm", "New tag…", "Cancel")
    assert [(row.label, row.checked) for row in view.list_rows] == [
        ("a-tier", False),
        ("dark", False),
        ("wash", False),
    ]
    assert view.list_rows[0].focused
    # Space and Enter tick rows; nothing changes before Confirm.
    modal.handle_keydown(keydown(pygame.K_SPACE))
    modal.handle_keydown(keydown(pygame.K_DOWN))
    modal.handle_keydown(keydown(pygame.K_RETURN))
    view = modal.view_state()
    assert view is not None
    assert [row.checked for row in view.list_rows] == [True, True, False]
    assert library.tags_of(src) == ()
    # Down past the last row reaches the buttons, which start on Confirm.
    modal.handle_keydown(keydown(pygame.K_DOWN))
    modal.handle_keydown(keydown(pygame.K_DOWN))
    modal.handle_keydown(keydown(pygame.K_RETURN))
    assert modal.view_state() is None
    assert library.is_favourite(src)
    assert library.tags_of(src) == ("a-tier", "dark")
    assert notes == ["Favourited and tagged a-tier, dark"]

    controller.prompt_tag("layer_1", src)
    view = modal.view_state()
    assert view is not None
    assert [row.checked for row in view.list_rows] == [True, True, False]
    modal.toggle_list_row(0)
    modal.toggle_list_row(2)
    modal.activate_option(0)
    assert library.tags_of(src) == ("dark", "wash")
    assert notes[-1] == "Tagged wash; removed tag a-tier"

    controller.set_tags(src, {"wash"})
    assert notes[-1] == "Removed tag dark"
    controller.toggle_favourite(src)
    assert notes[-1] == "Removed from favourites and 1 tag"
    assert library.tags_of(src) == ()


def test_tag_picker_cancel_drops_the_ticks(tmp_path: Path) -> None:
    src = tmp_path / "pack" / "demo.milk"
    _write(src, "milk")
    notes: list[str] = []
    controller, _session, modal, library = _make_controller(
        tmp_path, notifications=notes
    )
    library.add_tag("dark")

    controller.prompt_tag("layer_1", src)
    modal.handle_keydown(keydown(pygame.K_SPACE))
    modal.handle_keydown(keydown(pygame.K_ESCAPE))
    assert modal.view_state() is None
    assert library.tags_of(src) == ()
    assert not library.is_favourite(src)
    assert notes == []


def test_tag_picker_with_no_tags_starts_on_the_buttons(tmp_path: Path) -> None:
    src = tmp_path / "pack" / "demo.milk"
    _write(src, "milk")
    controller, _session, modal, _library = _make_controller(tmp_path)

    controller.prompt_tag("layer_1", src)
    view = modal.view_state()
    assert view is not None
    assert view.list_rows == ()
    assert view.body == "No tags yet. Make one with New tag."
    assert view.list_buttons_focused


def test_new_tag_rejects_a_taken_name_then_returns_ticked(tmp_path: Path) -> None:
    src = tmp_path / "pack" / "demo.milk"
    _write(src, "milk")
    notes: list[str] = []
    controller, _session, modal, library = _make_controller(
        tmp_path, notifications=notes
    )
    library.add_tag("Dark")

    controller.prompt_tag("layer_1", src)
    # Tick Dark, then open New tag from the buttons.
    modal.handle_keydown(keydown(pygame.K_SPACE))
    modal.handle_keydown(keydown(pygame.K_TAB))
    modal.handle_keydown(keydown(pygame.K_RIGHT))
    modal.handle_keydown(keydown(pygame.K_RETURN))
    view = modal.view_state()
    assert view is not None and view.kind == ModalKind.TEXT

    modal.handle_text_input("dark")
    modal.handle_keydown(keydown(pygame.K_RETURN))
    view = modal.view_state()
    assert view is not None and view.error == "There is already a tag named dark"

    modal.handle_text_input(" wash")
    modal.handle_keydown(keydown(pygame.K_RETURN))
    # Enter leaves the field for the buttons; Enter again confirms.
    modal.handle_keydown(keydown(pygame.K_RETURN))
    assert library.tags() == ("Dark", "dark wash")
    assert notes[-1] == "Added tag dark wash"
    # Back in the picker with the earlier tick kept and the new tag ticked.
    view = modal.view_state()
    assert view is not None and view.kind == ModalKind.LIST
    assert [(row.label, row.checked) for row in view.list_rows] == [
        ("Dark", True),
        ("dark wash", True),
    ]
    assert library.tags_of(src) == ()
    modal.activate_option(0)
    assert library.tags_of(src) == ("Dark", "dark wash")
    assert notes[-1] == "Favourited and tagged Dark, dark wash"


def test_rename_and_delete_tag_move_layers_playing_it(tmp_path: Path) -> None:
    src = tmp_path / "pack" / "demo.milk"
    _write(src, "milk")
    notes: list[str] = []
    controller, session, modal, library = _make_controller(
        tmp_path, notifications=notes
    )
    library.add_tag("dark")
    library.set_tagged(src, "dark", True)
    layer = session.layers["layer_1"]
    layer.playlist = playlist_at_collection(
        FavouriteTag("dark"), current_dir=tmp_path / "pack", catalog=library
    )
    done: list[str] = []

    controller.prompt_rename_tag("dark", on_done=lambda: done.append("rename"))
    view = modal.view_state()
    assert view is not None and view.kind == ModalKind.TEXT
    for _ in "dark":
        modal.handle_keydown(keydown(pygame.K_BACKSPACE))
    modal.handle_text_input("deep")
    modal.handle_keydown(keydown(pygame.K_RETURN))
    modal.handle_keydown(keydown(pygame.K_RETURN))
    assert library.tags() == ("deep",)
    assert layer.playlist.collection == FavouriteTag("deep")
    assert layer.playlist.current == src.resolve()
    assert notes[-1] == "Renamed tag dark to deep"
    assert done == ["rename"]

    controller.prompt_delete_tag("deep", on_done=lambda: done.append("delete"))
    view = modal.view_state()
    assert view is not None
    assert view.options == ("Delete", "Cancel")
    assert view.focus_index == 1
    modal.handle_keydown(keydown(pygame.K_LEFT))
    modal.handle_keydown(keydown(pygame.K_RETURN))
    assert library.tags() == ()
    assert library.is_favourite(src)
    assert layer.playlist.collection == "all_favourites"
    assert layer.playlist.current == src.resolve()
    assert notes[-1] == "Deleted tag deep from 1 preset"
    assert done == ["rename", "delete"]


def test_new_tag_without_a_preset_only_adds_it(tmp_path: Path) -> None:
    _write(tmp_path / "pack" / "demo.milk", "milk")
    notes: list[str] = []
    controller, _session, modal, library = _make_controller(
        tmp_path, notifications=notes
    )
    controller.prompt_new_tag()
    modal.handle_text_input("bright")
    modal.handle_keydown(keydown(pygame.K_RETURN))
    modal.handle_keydown(keydown(pygame.K_RETURN))
    assert library.tags() == ("bright",)
    assert library.tag_count("bright") == 0
    assert notes[-1] == "Added tag bright"


def test_restoring_a_screening_mark_says_screening_will_skip_it(tmp_path: Path) -> None:
    src = tmp_path / "pack" / "demo.milk"
    _write(src, "milk")
    notes: list[str] = []
    controller, _session, _modal, library = _make_controller(tmp_path, notifications=notes)
    library.set_blacklisted(src, True, reason="load_error")

    controller.toggle_blacklist("layer_1", src)
    assert not library.is_blacklisted(src)
    assert library.is_check_exempt(src)
    assert notes == ["Removed from blacklist; screening will skip this preset"]


def test_restore_all_in_a_reason_folder_confirms_first(tmp_path: Path) -> None:
    a = tmp_path / "pack" / "a.milk"
    b = tmp_path / "pack" / "b.milk"
    _write(a, "a")
    _write(b, "b")
    notes: list[str] = []
    controller, _session, modal, library = _make_controller(tmp_path, notifications=notes)
    library.set_blacklisted(a, True, reason="load_error")
    library.set_blacklisted(b, True)

    controller.prompt_restore_blacklist("blacklisted_load_error")
    view = modal.view_state()
    assert view is not None and view.message == "Restore 1 preset?"
    assert "Screening will skip" in (view.body or "")
    modal.activate_option(0)
    assert not library.is_blacklisted(a) and library.is_check_exempt(a)
    assert library.is_blacklisted(b)
    assert notes == ["Restored 1 preset"]


def test_restore_menu_is_disabled_on_an_empty_folder(tmp_path: Path) -> None:
    from types import SimpleNamespace

    from cleave.viz.preset_context_menu import browser_restore_menu

    _write(tmp_path / "pack" / "a.milk", "a")
    controller, _session, _modal, library = _make_controller(tmp_path)
    controls = SimpleNamespace(library=library, preset_curation=controller)
    (item,) = browser_restore_menu(controls, "blacklisted_load_error")()
    assert item.label == "Restore all in this folder…"
    assert not item.enabled and item.hint == "No presets in this folder"
