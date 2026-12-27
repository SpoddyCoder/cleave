"""Tests for Presets > Import Cleave blacklists."""

from __future__ import annotations

from pathlib import Path

from cleave.default_blacklist import DEFAULT_LISTS, HAND_PICKED, default_list_name
from cleave.preset_curation import Curation, write_backup
from cleave.preset_library import CheckVerdict, CurationEntry, PresetLibrary, preset_hash
from cleave.preset_screening.checks import SCREENING_ORDER
from cleave.viz.default_blacklist_controls import (
    CONFIRM_LABEL,
    DIALOG_TITLE,
    ERROR_SECTION,
    MODE_LABEL,
    MODE_SECTION,
    NONE_SHIPPED_TITLE,
    NOTHING_CHOSEN,
    PICKED_SECTION,
    VISUAL_SECTION,
    DefaultBlacklistImportController,
)
from cleave.viz.modal import ModalHost

# Form rows: the lists in order, then mode.
_MODE = len(DEFAULT_LISTS)
_ROW = {check: index for index, check in enumerate(DEFAULT_LISTS)}


def _write(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _ship(folder: Path, failing: dict[str, list[str]], screened: list[str]) -> None:
    """One list per test: *failing* hashes blacklisted, every *screened* one a result."""
    for check in SCREENING_ORDER:
        bad = failing.get(check, [])
        entries = tuple(
            CurationEntry(
                hash=digest,
                name=f"{digest[:4]}.milk",
                favourite=False,
                blacklisted=True,
                tags=(),
                blacklist_reason=check,
                blacklist_detail="detail",
                check_exempt=False,
            )
            for digest in bad
        )
        results = tuple(
            CheckVerdict(digest, check, "k", digest not in bad, "") for digest in screened
        )
        write_backup(Curation(entries=entries, results=results), folder / default_list_name(check))
    picks = tuple(
        CurationEntry(digest, f"{digest[:4]}.milk", blacklisted=True)
        for digest in failing.get(HAND_PICKED, [])
    )
    write_backup(Curation(entries=picks), folder / default_list_name(HAND_PICKED))


class _Harness:
    def __init__(self, tmp_path: Path, lists_dir: Path) -> None:
        root = tmp_path / "presets"
        self.paths = {name: _write(root / f"{name}.milk", name) for name in "abc"}
        self.hashes = {name: preset_hash(path) for name, path in self.paths.items()}
        self.library = PresetLibrary.in_memory()
        self.library.index(root)
        self.backups = tmp_path / "backups"
        self.modal = ModalHost()
        self.notes: list[str] = []
        self.controller = DefaultBlacklistImportController(
            self.library,
            self.modal,
            backups_dir=lambda: self.backups,
            on_notification=self.notes.append,
            lists_dir=lists_dir,
        )

    def press(self, label: str) -> None:
        view = self.modal.view_state()
        assert view is not None
        self.modal.activate_option(view.options.index(label))


def _harness(tmp_path: Path) -> _Harness:
    lists = tmp_path / "lists"
    harness = _Harness(tmp_path, lists)
    h = harness.hashes
    _ship(
        lists,
        {"shader_error": [h["a"]], "compile_error": [h["b"]], "too_dark": [h["a"], h["b"]]},
        list(h.values()),
    )
    return harness


def test_dialog_groups_lists_under_screening_headings(tmp_path: Path) -> None:
    harness = _harness(tmp_path)
    harness.controller.prompt()
    view = harness.modal.view_state()
    assert view is not None and view.message == DIALOG_TITLE
    rows = view.form_rows
    assert [row.label for row in rows] == [
        "Load errors (0 presets)",
        "Shader errors (1 preset)",
        "Missing textures (0 presets)",
        "Compile errors (1 preset)",
        "Too dark (2 presets)",
        "Whiteout (0 presets)",
        "Faded (0 presets)",
        "Author's blacklist (0 presets)",
        MODE_LABEL,
    ]
    assert [row.heading for row in rows] == [
        ERROR_SECTION, None, None, None, VISUAL_SECTION, None, None,
        PICKED_SECTION, MODE_SECTION,
    ]
    # Recommended lists start ticked; Missing textures and Compile errors do not.
    assert [row.value for row in rows] == [1, 1, 0, 0, 1, 1, 1, 1, 0]
    assert view.form_info == "Blacklists 2 presets\nAdds 15 screening results"


def test_merge_imports_the_ticked_lists(tmp_path: Path) -> None:
    harness = _harness(tmp_path)
    harness.controller.prompt()
    harness.press(CONFIRM_LABEL)
    assert harness.library.blacklist_reason(harness.paths["a"])[0] == "shader_error"
    assert harness.library.blacklist_reason(harness.paths["b"])[0] == "too_dark"
    assert not harness.library.is_blacklisted(harness.paths["c"])
    assert harness.notes == ["Cleave blacklists imported: 2 presets blacklisted"]
    assert not harness.backups.exists()  # nothing to save before


def test_hand_picked_presets_import_as_blacklisted_by_you(tmp_path: Path) -> None:
    lists = tmp_path / "lists"
    harness = _Harness(tmp_path, lists)
    _ship(lists, {HAND_PICKED: [harness.hashes["c"]]}, list(harness.hashes.values()))
    harness.controller.prompt()
    harness.press(CONFIRM_LABEL)
    assert harness.library.blacklist_reason(harness.paths["c"]) == ("manual", "")
    assert harness.notes == ["Cleave blacklists imported: 1 preset blacklisted"]


def test_clear_first_says_what_it_clears(tmp_path: Path) -> None:
    harness = _harness(tmp_path)
    harness.library.set_blacklisted(harness.paths["c"], True)
    harness.controller.prompt()
    harness.modal.set_form_value(_MODE, 1)
    view = harness.modal.view_state()
    assert view is not None
    assert view.form_info.splitlines()[0] == "Clears 1 preset off the blacklist first"
    harness.press(CONFIRM_LABEL)
    assert not harness.library.is_blacklisted(harness.paths["c"])
    (backup,) = harness.backups.iterdir()
    assert harness.notes == [
        "Cleave blacklists imported: 2 presets blacklisted, 1 cleared first. "
        f"Previous curation saved as {backup.name}"
    ]


def test_nothing_ticked_imports_nothing(tmp_path: Path) -> None:
    harness = _harness(tmp_path)
    harness.controller.prompt()
    for row in _ROW.values():
        harness.modal.set_form_value(row, 0)
    view = harness.modal.view_state()
    assert view is not None and view.form_info == NOTHING_CHOSEN
    harness.press(CONFIRM_LABEL)
    assert not harness.library.is_blacklisted(harness.paths["a"])


def test_dialog_reopens_on_last_confirmed_choices(tmp_path: Path) -> None:
    harness = _harness(tmp_path)
    harness.controller.prompt()
    harness.modal.set_form_value(_MODE, 1)
    harness.modal.set_form_value(_ROW["compile_error"], 1)
    harness.modal.set_form_value(_ROW["faded"], 0)
    harness.press(CONFIRM_LABEL)
    harness.controller.prompt()
    view = harness.modal.view_state()
    assert view is not None
    assert [row.value for row in view.form_rows] == [1, 1, 0, 1, 1, 1, 0, 1, 1]


def test_missing_lists_say_so(tmp_path: Path) -> None:
    harness = _Harness(tmp_path, tmp_path / "nowhere")
    harness.controller.prompt()
    view = harness.modal.view_state()
    assert view is not None and view.message == NONE_SHIPPED_TITLE
