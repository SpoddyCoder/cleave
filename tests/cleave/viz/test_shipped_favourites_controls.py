"""Tests for Presets > Import Cleave favourites and Generate's use of favourites."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from cleave.preset_curation import Curation, write_backup
from cleave.preset_library import CurationEntry, PresetLibrary, preset_hash
from cleave.timeline_presets.repopulate import (
    ENOUGH_FAVOURITES,
    default_timeline_preset_directory,
)
from cleave.viz.modal import ModalHost
from cleave.viz.session import LayerRuntime, TuningSession
from cleave.viz.shipped_favourites_controls import (
    CONFIRM_LABEL,
    DIALOG_TITLE,
    NONE_SHIPPED_TITLE,
    NOTHING_NEW_TITLE,
    ShippedFavouritesController,
)
from cleave.viz.timeline_preset_controls import (
    SHIPPED_FAVOURITES_HINT,
    TimelinePresetController,
)
from cleave.preset_playlist import PresetPlaylist


class _Harness:
    def __init__(self, tmp_path: Path, shipped: str = "ab") -> None:
        root = tmp_path / "presets"
        root.mkdir()
        self.paths = {n: root / f"{n}.milk" for n in "abc"}
        for name, path in self.paths.items():
            path.write_text(name, encoding="utf-8")
        self.library = PresetLibrary.in_memory()
        self.library.index(root)
        self.list_path = tmp_path / "list.json"
        self.ship(shipped)
        self.backups = tmp_path / "backups"
        self.modal = ModalHost()
        self.notes: list[str] = []
        self.controller = self.make()

    def ship(self, names: str) -> None:
        self.list_path.unlink(missing_ok=True)
        entries = [
            CurationEntry(preset_hash(self.paths[n]), f"{n}.milk", favourite=True, tags=("top",))
            for n in names
        ]
        entries.append(CurationEntry("0" * 32, "elsewhere.milk", favourite=True))
        write_backup(Curation(tuple(entries), tags=("top",)), self.list_path)

    def make(self) -> ShippedFavouritesController:
        return ShippedFavouritesController(
            self.library,
            self.modal,
            backups_dir=lambda: self.backups,
            on_notification=self.notes.append,
            list_path=self.list_path,
        )

    def view(self):
        view = self.modal.view_state()
        assert view is not None
        return view

    def press(self, label: str) -> None:
        self.modal.activate_option(self.view().options.index(label))


def test_dialog_says_what_it_adds_and_imports(tmp_path: Path) -> None:
    harness = _Harness(tmp_path)
    harness.controller.prompt()
    assert harness.view().message == DIALOG_TITLE
    assert harness.view().form_info == (
        "Adds 3 favourites\n2 of them in your presets folder now"
    )
    harness.press(CONFIRM_LABEL)
    assert harness.notes == ["Cleave favourites imported: 3 favourites added"]
    assert harness.library.tags_of(harness.paths["a"]) == ("Cleave picks", "top")

    harness.controller.prompt()
    assert harness.view().message == NOTHING_NEW_TITLE


def test_unticking_tags_leaves_them_out(tmp_path: Path) -> None:
    harness = _Harness(tmp_path)
    harness.controller.prompt()
    harness.modal.set_form_value(0, 0)
    harness.press(CONFIRM_LABEL)
    assert harness.library.tags() == ("Cleave picks",)


def test_missing_list_says_so(tmp_path: Path) -> None:
    harness = _Harness(tmp_path)
    harness.list_path.unlink()
    harness.controller.prompt()
    assert harness.view().message == NONE_SHIPPED_TITLE


def test_new_favourites_are_announced_once_per_list(tmp_path: Path) -> None:
    harness = _Harness(tmp_path)
    harness.controller.announce_new()
    harness.make().announce_new()
    assert harness.notes == [
        "3 new Cleave favourites to import: Presets > Import Cleave favourites"
    ]
    harness.controller.prompt()
    harness.press(CONFIRM_LABEL)
    harness.notes.clear()
    harness.ship("abc")
    harness.make().announce_new()
    assert harness.notes == [
        "1 new Cleave favourite to import: Presets > Import Cleave favourites"
    ]


def test_nothing_is_announced_when_all_are_imported(tmp_path: Path) -> None:
    harness = _Harness(tmp_path)
    harness.controller.prompt()
    harness.press(CONFIRM_LABEL)
    harness.notes.clear()
    harness.controller.announce_new()
    assert harness.notes == []


@pytest.mark.parametrize(
    ("count", "expected"),
    [(0, "library"), (ENOUGH_FAVOURITES - 1, "library"), (ENOUGH_FAVOURITES, "favourites")],
)
def test_generate_folder_default_follows_favourites(count: int, expected: str) -> None:
    assert default_timeline_preset_directory(count) == expected


class _Generate:
    def __init__(self, favourites: int, shipped: int = 0) -> None:
        self.favourites = favourites
        path = Path("/tmp/presets/x.milk")
        self.session = TuningSession(
            layer_z_order=["layer_1"],
            layers={
                "layer_1": LayerRuntime(
                    playlist=PresetPlaylist(current_dir=path.parent, paths=(path,), index=0),
                    browse_floor=path.parent,
                    stem="drums",
                )
            },
        )
        self.controller = TimelinePresetController(
            self.session,
            ModalHost(),
            beat_times=(0.0, 0.5, 1.0),
            bar_times=(0.0,),
            usable_favourites=lambda: self.favourites,
            new_shipped_favourites=lambda: shipped,
        )

    def open(self):
        """The dialog's form, its values, and its preset folder choice."""
        with patch.object(self.controller._modal, "prompt_form") as prompt_form:
            self.controller.prompt(60.0)
        spec = prompt_form.call_args.args[0]
        values = {field.id: field.value for field in spec.fields}
        folder = next(f for f in spec.fields if f.id == "preset_directory")
        return spec, values, folder

    def shown(self) -> str:
        _spec, _values, folder = self.open()
        return folder.options[folder.value]

    def generate(self, choice: str | None = None) -> None:
        spec, values, folder = self.open()
        if choice is not None:
            values["preset_directory"] = folder.options.index(choice)
        with patch.object(self.controller, "_apply", return_value=None):
            spec.on_confirm(values)


def test_generate_default_follows_favourites_until_the_user_chooses() -> None:
    dialog = _Generate(favourites=5)
    dialog.generate()
    assert dialog.shown() == "anywhere in the library"
    dialog.favourites = ENOUGH_FAVOURITES
    assert dialog.shown() == "my favourites"
    dialog.generate("anywhere in the library")
    assert dialog.shown() == "anywhere in the library"
    dialog.generate("my favourites")
    dialog.favourites = 5
    assert dialog.shown() == "my favourites"


@pytest.mark.parametrize(
    ("favourites", "shipped", "hinted"),
    [(0, 9, True), (ENOUGH_FAVOURITES, 9, False), (0, 0, False)],
)
def test_generate_hints_at_the_import(favourites: int, shipped: int, hinted: bool) -> None:
    spec, values, _folder = _Generate(favourites, shipped).open()
    assert (SHIPPED_FAVOURITES_HINT in (spec.info(values) or "")) is hinted
