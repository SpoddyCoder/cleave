"""Tests for Presets > Library > Reset favourites."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pygame


from cleave.preset_curation import (
    Curation,
    CurationBackupError,
    read_backup,
    restore_into,
)
from cleave.preset_library import CurationEntry, PresetLibrary, preset_hash
from cleave.shipped_favourites import plan_favourites_import
from cleave.viz.favourites_reset_controls import (
    CONFIRM_LABEL,
    DIALOG_TITLE,
    FAILED_TITLE,
    NOTHING_CHOSEN,
    NOTHING_TITLE,
    VISIBLE_ROWS,
    FavouritesResetController,
)
from cleave.viz.modal import ModalHost
from tests.support.viz import keydown

# Tags sort by name; ``spare`` holds no presets.
_A_TIER, _DARK, _SPARE, _CLEAVE, _UNTAGGED, _SHARED = range(6)


class _Harness:
    def __init__(self, tmp_path: Path, *, picks: bool = True) -> None:
        """mine: your own, tagged ``dark``; pick: imported, tagged ``dark`` and
        ``a-tier``; bad: blacklisted. ``spare`` is a tag with no presets."""
        root = tmp_path / "presets"
        root.mkdir()
        self.paths = {name: root / f"{name}.milk" for name in ("mine", "pick", "bad")}
        for name, path in self.paths.items():
            path.write_text(name, encoding="utf-8")
        self.library = PresetLibrary.in_memory()
        self.library.index(root)
        self.library.add_tag("dark")
        self.library.add_tag("spare")
        self.library.set_tagged(self.paths["mine"], "dark", True)
        self.library.set_blacklisted(self.paths["bad"], True)
        self.pick = CurationEntry(
            preset_hash(self.paths["pick"]),
            "pick.milk",
            favourite=True,
            tags=("dark", "a-tier"),
        )
        if picks:
            self.library.apply_curation(
                [self.pick], imported_favourites=[self.pick.hash], replace=False
            )
        self.backups = tmp_path / "backups"
        self.modal = ModalHost()
        self.notes: list[str] = []
        self.deleted: list[tuple[str, ...]] = []
        self.controller = FavouritesResetController(
            self.library,
            self.modal,
            backups_dir=lambda: self.backups,
            on_notification=self.notes.append,
            on_reset=lambda tags: self.deleted.append(tuple(tags)),
        )

    def view(self):
        view = self.modal.view_state()
        assert view is not None
        return view

    def press(self, label: str) -> None:
        self.modal.activate_option(self.view().options.index(label))


def test_no_favourites_or_tags_says_so(tmp_path: Path) -> None:
    harness = _Harness(tmp_path, picks=False)
    harness.library.set_favourite(harness.paths["mine"], False)
    harness.library.delete_tag("dark")
    harness.library.delete_tag("spare")
    harness.controller.prompt()
    assert harness.view().message == NOTHING_TITLE


def test_reset_all_backs_up_and_can_be_restored(tmp_path: Path) -> None:
    harness = _Harness(tmp_path)
    library = harness.library
    harness.controller.prompt()
    view = harness.view()
    assert view.message == DIALOG_TITLE
    assert not any(row.focused for row in view.form_rows)
    assert [row.label for row in view.form_rows] == [
        "a-tier (1)",
        "dark (2)",
        "spare (0)",
        "Cleave's favourites (1)",
        "No tags (0)",
        "Presets also excluded",
    ]
    assert [row.value for row in view.form_rows] == [1, 1, 1, 1, 0, 0]
    assert [row.locked for row in view.form_rows] == [False] * 4 + [True, False]
    assert view.form_info == "Clears 2 favourites\nDeletes 3 tags"
    harness.press(CONFIRM_LABEL)

    assert not any(e.favourite for e in library.curation_entries())
    assert library.tags() == ()
    assert library.is_blacklisted(harness.paths["bad"])
    assert harness.deleted == [("a-tier", "dark", "spare")]
    (backup,) = harness.backups.iterdir()
    assert harness.notes == [
        "Favourites reset: 2 favourites cleared, 3 tags deleted. "
        f"Previous curation saved as {backup.name}"
    ]
    # Cleave's favourites are on offer again.
    plan = plan_favourites_import(library, Curation((harness.pick,)))
    assert plan.entries == (harness.pick,)

    restore_into(library, read_backup(backup), replace=False, safety_dir=harness.backups)
    assert library.tags_of(harness.paths["mine"]) == ("dark",)
    assert library.is_favourite(harness.paths["pick"])


def _only(harness: _Harness, *rows: int) -> None:
    for row in (_A_TIER, _CLEAVE, _DARK, _SPARE):
        harness.modal.set_form_value(row, int(row in rows))


def test_one_tag_keeps_presets_that_have_another(tmp_path: Path) -> None:
    harness = _Harness(tmp_path)
    library = harness.library
    harness.controller.prompt()
    _only(harness, _DARK)
    assert harness.view().form_info == (
        "Clears 1 favourite\nDeletes 1 tag\nKeeps 1 preset you also exclude"
    )
    harness.press(CONFIRM_LABEL)
    assert not library.is_favourite(harness.paths["mine"])
    assert library.tags_of(harness.paths["pick"]) == ("a-tier",)
    assert library.tags() == ("a-tier", "spare")
    assert harness.deleted == [("dark",)]
    # Still a favourite, so still recorded as imported.
    assert library.imported_favourites() == {harness.pick.hash}


def test_clearing_shared_presets_undoes_the_import(tmp_path: Path) -> None:
    harness = _Harness(tmp_path)
    library = harness.library
    harness.controller.prompt()
    _only(harness, _CLEAVE)
    harness.modal.set_form_value(_SHARED, 1)
    assert harness.view().form_info == (
        "Clears 1 favourite\nIncludes 1 preset you also exclude"
    )
    harness.press(CONFIRM_LABEL)
    assert library.tags_of(harness.paths["mine"]) == ("dark",)
    assert not library.is_favourite(harness.paths["pick"])
    assert library.tags() == ("a-tier", "dark", "spare")
    assert library.imported_favourites() == frozenset()


def test_imported_favourites_without_tags_are_cleaves_not_untagged(
    tmp_path: Path,
) -> None:
    harness = _Harness(tmp_path)
    library = harness.library
    library.delete_tag("a-tier")
    library.set_tagged(harness.paths["pick"], "dark", False)
    assert library.untagged_favourite_count() == 0
    harness.controller.prompt()
    harness.modal.set_form_value(0, 0)  # dark
    harness.modal.set_form_value(1, 0)  # spare
    assert harness.view().form_info == "Clears 1 favourite"
    harness.press(CONFIRM_LABEL)
    assert not library.is_favourite(harness.paths["pick"])
    assert library.is_favourite(harness.paths["mine"])


def test_cleaves_favourites_are_listed_only_after_an_import(tmp_path: Path) -> None:
    harness = _Harness(tmp_path, picks=False)
    harness.controller.prompt()
    labels = [row.label for row in harness.view().form_rows]
    assert not any("Cleave" in label for label in labels)


def test_untagged_favourites_reset_on_their_own(tmp_path: Path) -> None:
    harness = _Harness(tmp_path)
    library = harness.library
    library.set_blacklisted(harness.paths["bad"], False)
    library.set_favourite(harness.paths["bad"], True)
    harness.controller.prompt()
    _only(harness)
    assert harness.view().form_info == "Clears 1 favourite"
    harness.press(CONFIRM_LABEL)
    assert not library.is_favourite(harness.paths["bad"])
    assert library.is_favourite(harness.paths["mine"])
    assert harness.deleted == [()]


def test_reopens_on_last_choices_and_nothing_chosen_changes_nothing(
    tmp_path: Path,
) -> None:
    harness = _Harness(tmp_path)
    harness.controller.prompt()
    _only(harness)
    assert harness.view().form_info == NOTHING_CHOSEN
    harness.press(CONFIRM_LABEL)
    assert not harness.backups.exists() and harness.deleted == []
    harness.library.add_tag("new")
    harness.controller.prompt()
    assert [(row.label, row.value) for row in harness.view().form_rows][:5] == [
        ("a-tier (1)", 0),
        ("dark (2)", 0),
        ("new (0)", 1),
        ("spare (0)", 0),
        ("Cleave's favourites (1)", 0),
    ]


def test_many_tags_scroll(tmp_path: Path) -> None:
    harness = _Harness(tmp_path)
    for index in range(30):
        harness.library.add_tag(f"t{index:02d}")
    harness.controller.prompt()
    view = harness.view()
    assert (len(view.form_rows), view.form_top, view.form_count) == (VISIBLE_ROWS, 0, 36)
    harness.modal.scroll_rows(100)
    assert harness.view().form_top == 36 - VISIBLE_ROWS
    assert harness.view().form_rows[-1].label == "Presets also excluded"
    # Down from the buttons wraps to the first field, which scrolls back up.
    harness.modal.handle_keydown(keydown(pygame.K_DOWN))
    view = harness.view()
    assert view.form_top == 0 and view.form_rows[0].focused
    for _ in range(VISIBLE_ROWS):
        harness.modal.handle_keydown(keydown(pygame.K_DOWN))
    view = harness.view()
    assert view.form_top == 1 and view.form_rows[-1].focused
    # Rows are numbered from the first field, not the first shown.
    harness.modal.set_form_value(VISIBLE_ROWS, 0)
    assert harness.view().form_rows[-1].value == 0


def test_cancel_and_failed_backup_change_nothing(tmp_path: Path) -> None:
    harness = _Harness(tmp_path)
    harness.controller.prompt()
    harness.press("Cancel")
    assert not harness.backups.exists()

    harness.controller.prompt()
    with patch(
        "cleave.preset_curation.write_backup", side_effect=CurationBackupError("full")
    ):
        harness.press(CONFIRM_LABEL)
    assert harness.view().message == FAILED_TITLE
    assert harness.library.is_favourite(harness.paths["pick"])
    assert len(harness.library.tags()) == 3
    assert harness.deleted == [] and harness.notes == []
