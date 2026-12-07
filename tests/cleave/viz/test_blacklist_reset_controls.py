"""Tests for Settings > Dev Tools > Reset blacklists."""

from __future__ import annotations

from pathlib import Path

from cleave.preset_curation import read_backup
from cleave.preset_library import CheckVerdict, PresetLibrary, preset_hash
from cleave.viz.blacklist_reset_controls import (
    CONFIRM_LABEL,
    DIALOG_TITLE,
    NOTHING_CHOSEN,
    NOTHING_TITLE,
    BlacklistResetController,
)
from cleave.viz.modal import ModalHost

(
    _MANUAL,
    _LOAD_ERROR,
    _COMPILE_ERROR,
    _SHADER_ERROR,
    _MISSING_TEXTURE,
    _TOO_DARK,
    _WHITEOUT,
    _FADED,
    _EXEMPT,
) = range(9)


def _write(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


class _Harness:
    def __init__(self, library: PresetLibrary, backups: Path) -> None:
        self.modal = ModalHost()
        self.notes: list[str] = []
        self.controller = BlacklistResetController(
            library,
            self.modal,
            backups_dir=lambda: backups,
            on_notification=self.notes.append,
        )

    def press(self, label: str) -> None:
        view = self.modal.view_state()
        assert view is not None
        self.modal.activate_option(view.options.index(label))


def _library(tmp_path: Path) -> tuple[PresetLibrary, Path, Path, Path]:
    """a: blacklisted by you; b: load error; c: exempt from checks; d: too dark;
    e: whiteout."""
    root = tmp_path / "presets"
    a = _write(root / "a.milk", "a")
    b = _write(root / "b.milk", "b")
    c = _write(root / "c.milk", "c")
    d = _write(root / "d.milk", "d")
    e = _write(root / "e.milk", "e")
    library = PresetLibrary.in_memory()
    library.index(root)
    library.set_blacklisted(a, True)
    library.apply_verdicts(
        [
            (CheckVerdict(preset_hash(b), "load_error", "k", False, "bad"), "b.milk"),
            (CheckVerdict(preset_hash(c), "load_error", "k", False, "bad"), "c.milk"),
            (CheckVerdict(preset_hash(d), "too_dark", "k", False, "dim"), "d.milk"),
            (CheckVerdict(preset_hash(e), "whiteout", "k", False, "white"), "e.milk"),
        ]
    )
    library.set_blacklisted(c, False)
    return library, a, b, c


def test_nothing_blacklisted_says_so(tmp_path: Path) -> None:
    library = PresetLibrary.in_memory()
    harness = _Harness(library, tmp_path / "backups")
    harness.controller.prompt()
    view = harness.modal.view_state()
    assert view is not None and view.message == NOTHING_TITLE


def test_dialog_lists_each_reason_with_its_count_and_starts_on_cancel(
    tmp_path: Path,
) -> None:
    library, *_ = _library(tmp_path)
    harness = _Harness(library, tmp_path / "backups")
    harness.controller.prompt()
    view = harness.modal.view_state()
    assert view is not None and view.message == DIALOG_TITLE
    assert [row.label for row in view.form_rows] == [
        "Blacklisted by you (1)",
        "Load errors (1)",
        "Compile errors (0)",
        "Shader errors (0)",
        "Missing textures (0)",
        "Too dark (1)",
        "Whiteout (1)",
        "Faded (0)",
        "Restored from screening (1)",
    ]
    assert [row.value for row in view.form_rows] == [1, 1, 0, 0, 0, 1, 1, 0, 1]
    assert not any(row.focused for row in view.form_rows)
    assert view.form_info == (
        "Takes 4 presets off the blacklist\nLets screening look at 1 preset again"
    )


def test_empty_list_is_locked_off(tmp_path: Path) -> None:
    root = tmp_path / "presets"
    a = _write(root / "a.milk", "a")
    library = PresetLibrary.in_memory()
    library.index(root)
    library.set_blacklisted(a, True)
    harness = _Harness(library, tmp_path / "backups")
    harness.controller.prompt()
    view = harness.modal.view_state()
    assert view is not None
    assert [(row.value, row.locked) for row in view.form_rows] == [
        (1, False),
        (0, True),
        (0, True),
        (0, True),
        (0, True),
        (0, True),
        (0, True),
        (0, True),
        (0, True),
    ]


def test_reset_one_reason_backs_up_first_and_keeps_the_rest(tmp_path: Path) -> None:
    library, a, b, c = _library(tmp_path)
    backups = tmp_path / "backups"
    harness = _Harness(library, backups)
    harness.controller.prompt()
    harness.modal.set_form_value(_MANUAL, 0)
    harness.modal.set_form_value(_TOO_DARK, 0)
    harness.modal.set_form_value(_WHITEOUT, 0)
    harness.modal.set_form_value(_EXEMPT, 0)
    harness.press(CONFIRM_LABEL)

    assert library.is_blacklisted(a) and not library.is_blacklisted(b)
    assert library.is_check_exempt(c)
    (backup,) = backups.iterdir()
    assert sum(entry.blacklisted for entry in read_backup(backup).entries) == 4
    assert harness.notes == [
        f"Blacklists reset: 1 preset taken off the blacklist. "
        f"Previous curation saved as {backup.name}"
    ]


def test_dialog_reopens_on_last_confirmed_choices(tmp_path: Path) -> None:
    library, a, _, _ = _library(tmp_path)
    harness = _Harness(library, tmp_path / "backups")
    harness.controller.prompt()
    harness.modal.set_form_value(_LOAD_ERROR, 0)
    harness.press(CONFIRM_LABEL)
    library.set_blacklisted(a, True)
    harness.controller.prompt()
    view = harness.modal.view_state()
    assert view is not None
    # Load errors stays off as chosen; emptied lists are locked off.
    assert [row.value for row in view.form_rows] == [1, 0, 0, 0, 0, 0, 0, 0, 0]


def test_nothing_turned_on_changes_nothing(tmp_path: Path) -> None:
    library, a, _, _ = _library(tmp_path)
    backups = tmp_path / "backups"
    harness = _Harness(library, backups)
    harness.controller.prompt()
    for row in (_MANUAL, _LOAD_ERROR, _COMPILE_ERROR, _TOO_DARK, _WHITEOUT, _FADED, _EXEMPT):
        harness.modal.set_form_value(row, 0)
    view = harness.modal.view_state()
    assert view is not None and view.form_info == NOTHING_CHOSEN
    harness.press(CONFIRM_LABEL)
    assert library.is_blacklisted(a)
    assert not backups.exists()


def test_cancel_changes_nothing(tmp_path: Path) -> None:
    library, a, _, _ = _library(tmp_path)
    harness = _Harness(library, tmp_path / "backups")
    harness.controller.prompt()
    harness.press("Cancel")
    assert library.is_blacklisted(a)
    assert not (tmp_path / "backups").exists()
