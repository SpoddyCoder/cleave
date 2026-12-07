"""Preset browser state: listing, filtering, and navigation."""

from __future__ import annotations

from pathlib import Path

import pygame
import pytest

from cleave.preset_library import UNFILTERED_CATALOG, FavouriteTag, PresetLibrary
from cleave.viz import preset_browser
from cleave.viz.preset_browser import (
    BrowserCrumb,
    mark_missing_crumbs,
    BrowserAction,
    BrowserFocus,
    BrowserOutcome,
    BrowserRowKind,
    PresetBrowser,
)


def _milk(path: Path, content: str | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content if content is not None else path.as_posix(), encoding="utf-8")
    return path.resolve()


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    root = tmp_path / "presets"
    _milk(root / "Pack A" / "Geiss" / "geiss - swirl.milk")
    _milk(root / "Pack A" / "Geiss" / "geiss - tunnel.milk")
    _milk(root / "Pack A" / "Other" / "flexi - swirl.milk")
    _milk(root / "Pack A" / "loose.milk")
    _milk(root / "Pack B" / "beta.milk")
    (root / "Empty").mkdir()
    return root.resolve()


def _indexed(root: Path) -> PresetLibrary:
    library = PresetLibrary.in_memory()
    library.index(root)
    return library


def _kinds(browser: PresetBrowser) -> list[tuple[BrowserRowKind, str, str]]:
    return [(row.kind, row.label, row.detail) for row in browser.rows]


@pytest.mark.parametrize("indexed", [True, False])
def test_top_level_lists_collections_then_folders_with_counts(
    tree: Path, indexed: bool
) -> None:
    catalog = _indexed(tree) if indexed else UNFILTERED_CATALOG
    browser = PresetBrowser(preset_root=tree, catalog=catalog)

    folders = [row for row in browser.rows if row.kind is BrowserRowKind.FOLDER]
    assert [(row.label, row.detail) for row in folders] == [
        ("Pack A", "4 presets"),
        ("Pack B", "1 preset"),
    ]
    assert browser.rows[0].kind is not BrowserRowKind.PARENT
    collections = [row for row in browser.rows if row.kind is BrowserRowKind.COLLECTION]
    assert len(collections) == (6 if indexed else 0)
    assert browser.crumbs()[0].label == "presets"


def test_folder_lists_parent_subfolders_then_presets(tree: Path) -> None:
    browser = PresetBrowser(
        preset_root=tree, catalog=_indexed(tree), folder=tree / "Pack A"
    )
    assert _kinds(browser) == [
        (BrowserRowKind.PARENT, "..", ""),
        (BrowserRowKind.FOLDER, "Geiss", "2 presets"),
        (BrowserRowKind.FOLDER, "Other", "1 preset"),
        (BrowserRowKind.PRESET, "loose.milk", ""),
    ]
    assert browser.selected_index == 1
    assert [crumb.label for crumb in browser.crumbs()] == ["presets", "Pack A"]


def test_starts_on_the_selected_preset(tree: Path) -> None:
    tunnel = tree / "Pack A" / "Geiss" / "geiss - tunnel.milk"
    browser = PresetBrowser(
        preset_root=tree,
        catalog=_indexed(tree),
        folder=tunnel.parent,
        select=tunnel,
    )
    assert browser.selected_preset() == tunnel


def test_open_folder_parent_and_crumbs(tree: Path) -> None:
    browser = PresetBrowser(preset_root=tree, catalog=_indexed(tree), folder=tree / "Pack A")
    assert browser.handle(BrowserAction.OPEN) is BrowserOutcome.NONE
    assert browser.folder == tree / "Pack A" / "Geiss"
    assert browser.selected_preset() == tree / "Pack A" / "Geiss" / "geiss - swirl.milk"

    browser.handle(BrowserAction.PARENT)
    assert browser.folder == tree / "Pack A"
    assert browser.selected_row.path == tree / "Pack A" / "Geiss"

    browser.handle(BrowserAction.ENTER_FOLDER)
    browser.goto_crumb(0)
    assert browser.at_top
    assert browser.selected_row.path == tree / "Pack A"
    browser.handle(BrowserAction.PARENT)
    assert browser.at_top


def test_open_on_a_preset_commits(tree: Path) -> None:
    browser = PresetBrowser(preset_root=tree, catalog=_indexed(tree), folder=tree / "Pack B")
    assert browser.selected_preset() == tree / "Pack B" / "beta.milk"
    assert browser.handle(BrowserAction.ENTER_FOLDER) is BrowserOutcome.NONE
    assert browser.handle(BrowserAction.OPEN) is BrowserOutcome.COMMIT


def test_filter_matches_every_term_below_the_folder(tree: Path) -> None:
    browser = PresetBrowser(preset_root=tree, catalog=_indexed(tree))
    browser.set_filter("SWIRL")
    assert [row.label for row in browser.rows] == [
        "Pack A/Geiss/geiss - swirl.milk",
        "Pack A/Other/flexi - swirl.milk",
    ]
    browser.set_filter("SWIRL geiss")
    assert [row.label for row in browser.rows] == ["Pack A/Geiss/geiss - swirl.milk"]

    browser = PresetBrowser(
        preset_root=tree, catalog=_indexed(tree), folder=tree / "Pack A" / "Other"
    )
    browser.set_filter("swirl")
    assert [row.label for row in browser.rows] == ["flexi - swirl.milk"]


def test_filter_without_matches_shows_a_note(tree: Path) -> None:
    browser = PresetBrowser(preset_root=tree, catalog=_indexed(tree))
    browser.set_filter("nothing like this")
    assert _kinds(browser) == [(BrowserRowKind.NOTE, "No presets match", "")]
    assert browser.selected_preset() is None
    assert browser.handle(BrowserAction.OPEN) is BrowserOutcome.NONE


def test_filter_hides_blacklisted(tree: Path) -> None:
    library = _indexed(tree)
    library.set_blacklisted(tree / "Pack A" / "Geiss" / "geiss - swirl.milk", True)
    browser = PresetBrowser(preset_root=tree, catalog=library)
    browser.set_filter("swirl")
    assert [row.label for row in browser.rows] == ["Pack A/Other/flexi - swirl.milk"]
    browser.set_filter("")
    folders = {row.label: row.detail for row in browser.rows if row.kind is BrowserRowKind.FOLDER}
    assert folders["Pack A"] == "3 presets"


def test_filter_caps_rows(tree: Path, monkeypatch) -> None:
    monkeypatch.setattr(preset_browser, "MAX_ROWS", 2)
    browser = PresetBrowser(preset_root=tree, catalog=_indexed(tree))
    browser.set_filter(".milk")
    assert [row.kind for row in browser.rows] == [
        BrowserRowKind.PRESET,
        BrowserRowKind.PRESET,
        BrowserRowKind.NOTE,
    ]
    assert browser.rows[-1].label == "Showing the first 2 of 5 matches"


def test_escape_clears_an_applied_filter_before_closing(tree: Path) -> None:
    browser = PresetBrowser(preset_root=tree, catalog=_indexed(tree), folder=tree / "Pack A")
    browser.set_filter("ge")
    assert browser.handle(BrowserAction.CANCEL) is BrowserOutcome.NONE
    assert browser.filter_text == ""
    assert browser.folder == tree / "Pack A"
    browser.handle(BrowserAction.BACKSPACE)
    assert browser.at_top
    assert browser.handle(BrowserAction.CANCEL) is BrowserOutcome.CANCEL


def test_up_from_the_first_row_highlights_the_filter(tree: Path) -> None:
    browser = PresetBrowser(preset_root=tree, catalog=_indexed(tree), folder=tree / "Pack A")
    browser.handle(BrowserAction.HOME)
    browser.handle(BrowserAction.MOVE_UP)
    assert browser.focus is BrowserFocus.FILTER
    assert not browser.editing
    assert browser.selected_preset() is None
    browser.handle(BrowserAction.MOVE_DOWN)
    assert browser.focus is BrowserFocus.LIST


def test_typing_only_reaches_the_filter_while_editing(tree: Path) -> None:
    browser = PresetBrowser(preset_root=tree, catalog=_indexed(tree))
    browser.type_text("swirl")
    assert browser.draft == ""

    browser.focus_filter()
    assert browser.handle(BrowserAction.OPEN) is BrowserOutcome.NONE
    assert browser.editing
    browser.type_text("swirl")
    assert browser.view_state().caret_visible
    browser.commit_edit()
    assert not browser.editing
    assert browser.focus is BrowserFocus.LIST
    assert browser.filter_text == "swirl"
    assert len(browser.rows) == 2


def test_results_follow_each_change_while_editing(tree: Path) -> None:
    browser = PresetBrowser(preset_root=tree, catalog=_indexed(tree))
    browser.begin_edit()
    browser.type_text("swirl")
    assert browser.filter_text == "swirl"
    assert len(browser.rows) == 2
    browser.type_text(" geiss")
    assert [row.label for row in browser.rows] == ["Pack A/Geiss/geiss - swirl.milk"]
    browser.edit_key(pygame.K_BACKSPACE)
    assert browser.filter_text == "swirl geis"
    assert len(browser.rows) == 1

    browser.commit_edit()
    browser.type_text("x")
    assert browser.filter_text == "swirl geis"
    assert len(browser.rows) == 1


def test_cancelling_an_edit_restores_the_filter_from_before(tree: Path) -> None:
    browser = PresetBrowser(preset_root=tree, catalog=_indexed(tree))
    browser.set_filter("swirl")
    browser.begin_edit()
    assert browser.draft == "swirl"
    browser.type_text(" geiss")
    assert len(browser.rows) == 1
    browser.cancel_edit()
    assert browser.filter_text == "swirl"
    assert len(browser.rows) == 2


def test_caret_blinks_while_editing(tree: Path) -> None:
    browser = PresetBrowser(preset_root=tree, catalog=_indexed(tree))
    assert not browser.view_state().caret_visible
    browser.begin_edit()
    assert browser.view_state().caret_visible
    browser.tick(0.6)
    assert not browser.view_state().caret_visible
    browser.tick(0.5)
    assert browser.view_state().caret_visible


def test_an_async_browser_waits_for_its_rows(tree: Path) -> None:
    browser = PresetBrowser(
        preset_root=tree, catalog=_indexed(tree), folder=tree / "Pack B", synchronous=False
    )
    assert browser.loading
    assert browser.rows == ()
    first = browser.take_request()
    assert first is not None
    assert browser.take_request() is None

    browser.goto_crumb(0)
    second = browser.take_request()
    assert not browser.deliver(first, browser.build(first))
    assert browser.loading
    assert browser.deliver(second, browser.build(second))
    assert not browser.loading
    assert browser.selected_row.path == tree / "Pack B"


def test_list_moves_wait_while_loading(tree: Path) -> None:
    browser = PresetBrowser(
        preset_root=tree, catalog=_indexed(tree), folder=tree / "Pack A", synchronous=False
    )
    assert browser.handle(BrowserAction.OPEN) is BrowserOutcome.NONE
    assert browser.handle(BrowserAction.MOVE_DOWN) is BrowserOutcome.NONE
    assert browser.selected_preset() is None
    browser.handle(BrowserAction.MOVE_UP)
    assert browser.focus is BrowserFocus.FILTER


def test_collection_lists_members_and_parent_returns_to_top(tree: Path) -> None:
    library = _indexed(tree)
    beta = tree / "Pack B" / "beta.milk"
    library.set_favourite(beta, True)
    browser = PresetBrowser(preset_root=tree, catalog=library)
    favourites = next(
        index for index, row in enumerate(browser.rows) if row.collection == "favourites"
    )
    browser.select_row(favourites)
    browser.open_selected()
    assert browser.collection == "favourites"
    assert [row.label for row in browser.rows] == ["..", "All favourites", "New tag…"]
    assert [crumb.label for crumb in browser.crumbs()] == ["presets", "Favourites"]
    browser.select_row(1)
    browser.open_selected()
    assert browser.collection == "all_favourites"
    assert [row.label for row in browser.rows] == ["..", "Pack B/beta.milk"]
    assert [crumb.label for crumb in browser.crumbs()] == [
        "presets", "Favourites", "All favourites",
    ]

    browser.go_parent()
    browser.go_parent()
    assert browser.at_top
    assert browser.selected_row.collection == "favourites"


def test_empty_folder_shows_a_note(tree: Path) -> None:
    browser = PresetBrowser(preset_root=tree, catalog=_indexed(tree), folder=tree / "Empty")
    assert _kinds(browser) == [
        (BrowserRowKind.PARENT, "..", ""),
        (BrowserRowKind.NOTE, "No presets here", ""),
    ]


def test_start_outside_the_root_falls_back_to_the_top(tree: Path, tmp_path: Path) -> None:
    browser = PresetBrowser(preset_root=tree, catalog=_indexed(tree), folder=tmp_path)
    assert browser.at_top


def test_markers_show_as_detail(tree: Path) -> None:
    browser = PresetBrowser(
        preset_root=tree,
        catalog=_indexed(tree),
        folder=tree / "Pack B",
        marker=lambda path: "[F]",
    )
    assert browser.selected_row.detail == "[F]"


def test_shell_draws_the_open_browser_over_the_column(tree: Path) -> None:
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from tests.support.shell import draw_shell, headless_shell_host

    browser = PresetBrowser(preset_root=tree, catalog=_indexed(tree), folder=tree / "Pack A")
    with headless_shell_host() as host:
        apply_pointer = MagicMock()
        host.context.controls.preset_browser = SimpleNamespace(
            active=True,
            view_state=browser.view_state,
            marker_tooltip=lambda _path, _token: None,
            apply_pointer=apply_pointer,
            browser=browser,
            slot="layer_1",
        )
        draw_shell(host)
        draw_shell(host)
        surface = host._browser_surface
        assert surface is not None
        assert len(surface.row_rects) == len(browser.rows)
        layout = host.layout
        x = surface.row_rects[0][0]
        assert layout.navigator[0] <= x < layout.navigator[0] + layout.navigator[2]
        assert apply_pointer.called
        host.context.controls.preset_browser = SimpleNamespace(
            active=False, view_state=lambda: None
        )


def _fit(labels: tuple[str, ...], width: int):
    from cleave.viz.breadcrumbs import fit_crumbs

    slots = fit_crumbs(labels, width, len, lambda text, px: text[: max(0, px - 1)] + "…")
    return [(slot.index, slot.text) for slot in slots]


def test_crumbs_that_fit_are_all_shown() -> None:
    labels = ("presets", "Pack A", "Geiss")
    assert _fit(labels, 100) == [(0, "presets"), (1, "Pack A"), (2, "Geiss")]


def test_narrow_crumbs_drop_parents_behind_a_clickable_ellipsis() -> None:
    labels = ("presets", "Pack A", "Geiss", "Deep")
    # "… / Geiss / Deep" is 16 characters wide.
    assert _fit(labels, 16) == [(1, "…"), (2, "Geiss"), (3, "Deep")]
    assert _fit(labels, 10) == [(2, "…"), (3, "Deep")]


def test_a_current_folder_too_long_for_the_panel_is_shortened() -> None:
    labels = ("presets", "A very long folder name")
    slots = _fit(labels, 12)
    assert slots[0] == (0, "…")
    assert slots[1][0] == 1
    assert len("… / " + slots[1][1]) <= 12
    assert _fit(("presets",), 4) == [(0, "pre…")]


def test_centred_line_puts_the_ink_midway() -> None:
    from cleave.viz.preset_browser_surface import centred_line_y

    # Ink 4..16 below the line top; 100..140 has its middle at 120.
    y = centred_line_y(100, 140, 4, 16)
    assert y + 4 - 100 == 140 - (y + 16)


def test_missing_crumbs_start_at_the_first_folder_not_found(tmp_path: Path) -> None:
    (tmp_path / "Pack").mkdir()
    crumbs = (
        BrowserCrumb("Pack", tmp_path / "Pack"),
        BrowserCrumb("Gone", tmp_path / "Pack" / "Gone"),
        BrowserCrumb("Deeper", tmp_path / "Pack" / "Gone" / "Deeper"),
    )
    marked = mark_missing_crumbs(crumbs)
    assert [crumb.missing for crumb in marked] == [False, True, True]
    # Going up to a folder that is still not found keeps it marked.
    assert [crumb.missing for crumb in mark_missing_crumbs(crumbs[:2])] == [False, True]
    assert mark_missing_crumbs(crumbs[:1]) == crumbs[:1]
    # A collection has no folder, so it is never marked.
    assert not mark_missing_crumbs((BrowserCrumb("Favourites"),))[0].missing


def test_favourites_holds_all_favourites_then_one_folder_per_tag(tree: Path) -> None:
    library = _indexed(tree)
    beta = tree / "Pack B" / "beta.milk"
    loose = tree / "Pack A" / "loose.milk"
    library.add_tag("dark")
    library.add_tag("bright")
    library.set_tagged(beta, "dark", True)
    library.set_favourite(loose, True)
    browser = PresetBrowser(preset_root=tree, catalog=library)
    browser.select_row(
        next(i for i, row in enumerate(browser.rows) if row.collection == "favourites")
    )
    browser.open_selected()

    assert _kinds(browser) == [
        (BrowserRowKind.PARENT, "..", ""),
        (BrowserRowKind.COLLECTION, "All favourites", "2 presets"),
        (BrowserRowKind.COLLECTION, "bright", "0 presets"),
        (BrowserRowKind.COLLECTION, "dark", "1 preset"),
        (BrowserRowKind.NEW_TAG, "New tag…", ""),
    ]

    browser.set_filter("loose")
    assert [row.label for row in browser.rows] == ["Pack A/loose.milk"]
    browser.set_filter("")

    browser.select_row(1)
    browser.open_selected()
    assert [row.label for row in browser.rows] == [
        "..", "Pack A/loose.milk", "Pack B/beta.milk",
    ]
    browser.go_parent()
    assert browser.selected_row.collection == "all_favourites"

    browser.select_row(3)
    browser.open_selected()
    assert browser.collection == FavouriteTag("dark")
    assert [row.label for row in browser.rows] == ["..", "Pack B/beta.milk"]
    assert [crumb.label for crumb in browser.crumbs()] == ["presets", "Favourites", "dark"]

    browser.go_parent()
    assert browser.collection == "favourites"
    assert browser.selected_row.collection == FavouriteTag("dark")

    browser.select_row(2)
    browser.open_selected()
    assert [row.label for row in browser.rows] == ["..", "No presets with this tag"]
    browser.goto_crumb(1)
    assert browser.collection == "favourites"
    assert browser.selected_row.collection == FavouriteTag("bright")
    browser.select_row(3)
    browser.open_selected()
    browser.goto_crumb(0)
    assert browser.at_top
    assert browser.selected_row.collection == "favourites"


def test_tag_rows_ask_for_new_rename_and_delete(tree: Path) -> None:
    library = _indexed(tree)
    library.add_tag("dark")
    browser = PresetBrowser(preset_root=tree, catalog=library, collection="favourites")
    assert browser.handle(BrowserAction.RENAME) is BrowserOutcome.NONE  # on All favourites
    browser.select_row(2)
    assert browser.selected_tag == "dark"
    assert browser.handle(BrowserAction.RENAME) is BrowserOutcome.RENAME_TAG
    assert browser.handle(BrowserAction.DELETE) is BrowserOutcome.DELETE_TAG
    browser.select_row(3)
    assert browser.handle(BrowserAction.ENTER_FOLDER) is BrowserOutcome.NONE
    assert browser.open_selected() is BrowserOutcome.NEW_TAG


def test_curation_browses_blacklisted_as_a_folder_of_reasons(tree: Path) -> None:
    library = _indexed(tree)
    beta = tree / "Pack B" / "beta.milk"
    loose = tree / "Pack A" / "loose.milk"
    library.set_blacklisted(beta, True, reason="load_error", detail="parse error")
    library.set_blacklisted(loose, True)

    flat = PresetBrowser(preset_root=tree, catalog=library, collection="blacklisted")
    assert [row.kind for row in flat.rows][1:] == [BrowserRowKind.PRESET] * 2

    browser = PresetBrowser(
        preset_root=tree, catalog=library, collection="blacklisted", blacklist_folder=True
    )
    assert _kinds(browser)[1:] == [
        (BrowserRowKind.COLLECTION, "All blacklisted", "2 presets"),
        (BrowserRowKind.COLLECTION, "Blacklisted by you", "1 preset"),
        (BrowserRowKind.COLLECTION, "Load errors", "1 preset"),
            (BrowserRowKind.COLLECTION, "Compile errors", "0 presets"),
            (BrowserRowKind.COLLECTION, "Shader errors", "0 presets"),
            (BrowserRowKind.COLLECTION, "Missing textures", "0 presets"),
        (BrowserRowKind.COLLECTION, "Too dark", "0 presets"),
        (BrowserRowKind.COLLECTION, "Whiteout", "0 presets"),
        (BrowserRowKind.COLLECTION, "Faded", "0 presets"),
    ]
    browser.select_row(3)
    assert browser.selected_restore_folder == "blacklisted_load_error"
    assert browser.handle(BrowserAction.DELETE) is BrowserOutcome.RESTORE_FOLDER
    browser.open_selected()
    assert browser.collection == "blacklisted_load_error"
    assert [crumb.label for crumb in browser.crumbs()][1:] == ["Blacklisted", "Load errors"]
    browser.go_parent()
    assert browser.collection == "blacklisted"
    browser.select_row(1)
    assert browser.selected_restore_folder is None


class _CharMeasure:
    """Every character 10 px wide."""

    def size(self, text: str) -> tuple[int, int]:
        return (10 * len(text), 10)


def test_marker_token_at_finds_the_token_under_the_pointer() -> None:
    from cleave.viz.preset_browser_surface import marker_token_at

    measure = _CharMeasure()
    markers = "[F] [R:B]"
    assert marker_token_at(measure, markers, 100, 105) == "[F]"
    assert marker_token_at(measure, markers, 100, 135) is None
    assert marker_token_at(measure, markers, 100, 145) == "[R:B]"
    assert marker_token_at(measure, markers, 100, 95) is None
    assert marker_token_at(measure, markers, 100, 190) is None
