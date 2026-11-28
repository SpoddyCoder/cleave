"""Tests for Settings > Manage preset tags."""

from __future__ import annotations

from pathlib import Path

import pygame

from cleave.preset_library import FavouriteTag, PresetLibrary
from cleave.viz.modal import LIST_VISIBLE_ROWS, ModalHost, ModalKind
from cleave.viz.preset_curation_controls import NEW_TAG_LABEL, PresetCurationController
from cleave.viz.session import TuningSession
from cleave.viz.tag_manager_controls import CLOSE_LABEL, TagManagerController
from tests.support.viz import keydown


def _manager(tmp_path: Path):
    preset = tmp_path / "pack" / "a.milk"
    preset.parent.mkdir(parents=True)
    preset.write_text("a", encoding="utf-8")
    library = PresetLibrary.in_memory()
    library.index(tmp_path)
    modal = ModalHost()
    curation = PresetCurationController(
        TuningSession(layer_z_order=[], layers={}), modal, None, library
    )
    shown: list[FavouriteTag] = []
    manager = TagManagerController(library, modal, curation, show_tag=shown.append)
    return manager, modal, library, preset, shown


def _press(modal: ModalHost, *keys: int) -> None:
    for key in keys:
        modal.handle_keydown(keydown(key))


def test_no_tags_offers_a_new_one_and_comes_back_on_it(tmp_path: Path) -> None:
    manager, modal, library, _preset, _shown = _manager(tmp_path)
    manager.prompt()
    view = modal.view_state()
    assert view is not None and view.kind == ModalKind.LIST
    assert view.options == (NEW_TAG_LABEL, CLOSE_LABEL)
    assert view.list_rows == () and view.body is not None
    assert view.list_buttons_focused
    _press(modal, pygame.K_RETURN)
    modal.handle_text_input("dark")
    _press(modal, pygame.K_RETURN, pygame.K_RETURN)
    assert library.tags() == ("dark",)
    view = modal.view_state()
    assert view is not None and view.kind == ModalKind.LIST
    assert [row.label for row in view.list_rows] == ["dark"]
    assert view.list_rows[0].focused


def test_lists_tags_with_counts_and_shows_one(tmp_path: Path) -> None:
    manager, modal, library, preset, shown = _manager(tmp_path)
    library.add_tag("dark")
    library.add_tag("bright")
    library.set_tagged(preset, "dark", True)
    manager.prompt(select="dark")
    view = modal.view_state()
    assert view is not None
    assert [(row.label, row.detail) for row in view.list_rows] == [
        ("bright", "(0)"),
        ("dark", "(1)"),
    ]
    assert view.list_rows[1].focused
    assert len(view.list_glyphs) == 3
    # The keys start on Show presets.
    _press(modal, pygame.K_RETURN)
    assert shown == [FavouriteTag("dark")]
    assert not modal.active


def test_delete_confirm_or_cancel_comes_back(tmp_path: Path) -> None:
    manager, modal, library, _preset, _shown = _manager(tmp_path)
    library.add_tag("dark")
    library.add_tag("bright")
    manager.prompt()
    _press(modal, pygame.K_DELETE)
    view = modal.view_state()
    assert view is not None and view.kind == ModalKind.CONFIRM
    _press(modal, pygame.K_ESCAPE)
    view = modal.view_state()
    assert view is not None and view.kind == ModalKind.LIST
    assert library.tags() == ("bright", "dark")
    modal.run_list_action(0, 1)
    _press(modal, pygame.K_LEFT, pygame.K_RETURN)
    assert library.tags() == ("dark",)
    view = modal.view_state()
    assert view is not None and view.kind == ModalKind.LIST
    assert view.list_rows[0].focused


def test_rename_comes_back_on_the_new_name(tmp_path: Path) -> None:
    manager, modal, library, _preset, _shown = _manager(tmp_path)
    library.add_tag("dark")
    library.add_tag("bright")
    manager.prompt(select="dark")
    _press(modal, pygame.K_LEFT, pygame.K_LEFT, pygame.K_RETURN)
    view = modal.view_state()
    assert view is not None and view.kind == ModalKind.TEXT
    for _ in "dark":
        _press(modal, pygame.K_BACKSPACE)
    modal.handle_text_input("aaa")
    _press(modal, pygame.K_RETURN, pygame.K_RETURN)
    assert library.tags() == ("aaa", "bright")
    view = modal.view_state()
    assert view is not None and view.kind == ModalKind.LIST
    assert view.list_rows[0].focused


def test_down_past_the_last_tag_reaches_the_buttons(tmp_path: Path) -> None:
    manager, modal, library, _preset, _shown = _manager(tmp_path)
    library.add_tag("dark")
    manager.prompt()
    _press(modal, pygame.K_DOWN)
    view = modal.view_state()
    assert view is not None and view.list_buttons_focused
    _press(modal, pygame.K_RIGHT, pygame.K_RETURN)
    assert not modal.active


def test_long_list_scrolls_to_the_focused_tag(tmp_path: Path) -> None:
    manager, modal, library, _preset, _shown = _manager(tmp_path)
    for index in range(LIST_VISIBLE_ROWS + 5):
        library.add_tag(f"tag{index:02d}")
    manager.prompt(select=f"tag{LIST_VISIBLE_ROWS + 4:02d}")
    view = modal.view_state()
    assert view is not None
    assert len(view.list_rows) == LIST_VISIBLE_ROWS
    assert view.list_top == 5
    assert view.list_rows[-1].focused
    modal.scroll_list(-10)
    view = modal.view_state()
    assert view is not None and view.list_top == 0
