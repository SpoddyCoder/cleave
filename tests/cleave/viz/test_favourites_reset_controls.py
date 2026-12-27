"""Tests for Presets > Library > Reset favourites."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from cleave.preset_curation import (
    Curation,
    CurationBackupError,
    read_backup,
    restore_into,
)
from cleave.preset_library import CurationEntry, PresetLibrary, preset_hash
from cleave.shipped_favourites import PICKS_TAG, plan_favourites_import
from cleave.viz.favourites_reset_controls import (
    CONFIRM_LABEL,
    DIALOG_TITLE,
    FAILED_TITLE,
    NOTHING_TITLE,
    FavouritesResetController,
)
from cleave.viz.modal import ModalHost

_SCOPE, _TAGS = range(2)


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
            tags=(PICKS_TAG, "dark", "a-tier"),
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


def test_no_favourites_says_so(tmp_path: Path) -> None:
    harness = _Harness(tmp_path, picks=False)
    harness.library.set_favourite(harness.paths["mine"], False)
    harness.controller.prompt()
    assert harness.view().message == NOTHING_TITLE


def test_reset_all_backs_up_and_can_be_restored(tmp_path: Path) -> None:
    harness = _Harness(tmp_path)
    library = harness.library
    harness.controller.prompt()
    view = harness.view()
    assert view.message == DIALOG_TITLE
    assert not any(row.focused for row in view.form_rows)
    assert view.form_info == "Clears 2 favourites\nDeletes 4 tags"
    harness.press(CONFIRM_LABEL)

    assert not library.favourites_to_clear() and library.tags() == ()
    assert library.is_blacklisted(harness.paths["bad"])
    assert harness.deleted == [("a-tier", PICKS_TAG, "dark", "spare")]
    (backup,) = harness.backups.iterdir()
    assert harness.notes == [
        "Favourites reset: 2 favourites cleared, 4 tags deleted. "
        f"Previous curation saved as {backup.name}"
    ]
    # Cleave's favourites are on offer again.
    plan = plan_favourites_import(library, Curation((harness.pick,)))
    assert plan.entries == (harness.pick,)

    restore_into(library, read_backup(backup), replace=False, safety_dir=harness.backups)
    assert library.tags_of(harness.paths["mine"]) == ("dark",)
    assert library.is_favourite(harness.paths["pick"])


def test_reset_picks_keeps_your_own_favourites_and_tags(tmp_path: Path) -> None:
    harness = _Harness(tmp_path)
    library = harness.library
    harness.controller.prompt()
    harness.modal.set_form_value(_SCOPE, 1)
    assert harness.view().form_info == "Clears 1 favourite\nDeletes 2 tags"
    harness.press(CONFIRM_LABEL)
    assert library.tags_of(harness.paths["mine"]) == ("dark",)
    assert not library.is_favourite(harness.paths["pick"])
    # A tag that was empty before stays; only ones the reset emptied go.
    assert library.tags() == ("dark", "spare")
    assert library.imported_favourites() == frozenset()


def test_tags_can_be_kept(tmp_path: Path) -> None:
    harness = _Harness(tmp_path)
    harness.controller.prompt()
    harness.modal.set_form_value(_TAGS, 0)
    assert harness.view().form_info == "Clears 2 favourites"
    harness.press(CONFIRM_LABEL)
    assert harness.library.tags() == ("a-tier", PICKS_TAG, "dark", "spare")
    assert all(not harness.library.tag_count(tag) for tag in harness.library.tags())
    assert harness.deleted == [()]


def test_scope_is_locked_to_all_without_picks(tmp_path: Path) -> None:
    harness = _Harness(tmp_path, picks=False)
    harness.controller.prompt()
    scope = harness.view().form_rows[_SCOPE]
    assert (scope.value, scope.locked) == (0, True)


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
    assert len(harness.library.favourites_to_clear()) == 2
    assert harness.deleted == [] and harness.notes == []
