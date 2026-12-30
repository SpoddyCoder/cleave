"""Randomize presets dialog: what it offers, what it applies, and undo."""

from __future__ import annotations

import random
from pathlib import Path

import pygame

from cleave.preset_playlist import playlist_at_dir
from cleave.viz.edit_history import EditHistory
from cleave.viz.layer_mutations import LayerMutations
from cleave.viz.modal import ModalHost
from cleave.viz.preset_randomize_controls import PresetRandomizeController
from cleave.viz.session import LayerRuntime, TuningSession
from tests.support.viz import keydown, noop_layer_bindings

SLOTS = ("layer_1", "layer_2", "layer_3")


def _write_pack(root: Path, name: str, count: int) -> Path:
    folder = root / name
    folder.mkdir(parents=True)
    for i in range(count):
        (folder / f"{name}_{i}.milk").write_text(f"milk {name} {i}", encoding="utf-8")
    return folder


def _setup(tmp_path: Path, *, triggers: dict[str, str]):
    root = tmp_path / "packs"
    start = _write_pack(root, "start", 6)
    for name in ("alpha", "beta", "gamma"):
        _write_pack(root, name, 6)
    session = TuningSession(
        layer_z_order=list(SLOTS),
        layers={
            slot: LayerRuntime(
                playlist=playlist_at_dir(start),
                browse_floor=root,
                stem="drums",
                preset_switching="off" if triggers[slot] == "off" else "on",
                preset_switching_trigger=triggers[slot],  # type: ignore[arg-type]
                preset_duration=60.0,
            )
            for slot in SLOTS
        },
    )
    notes: list[str] = []
    history = EditHistory(
        session, on_browse_restored=lambda slot: mutations.show_restored_browse(slot)
    )
    mutations = LayerMutations(
        session,
        preset_root=root,
        duration_sec=120.0,
        get_layer_bindings=lambda: None,
        on_notification=notes.append,
        history=history,
    )
    modal = ModalHost()
    controller = PresetRandomizeController(
        session,
        root,
        tmp_path / "project",
        120.0,
        modal,
        noop_layer_bindings(),
        mutations,
        history=history,
        on_notification=notes.append,
        rng=random.Random(11),
    )
    return controller, session, modal, history, notes


def _fields(modal: ModalHost) -> list[str]:
    return [row.label for row in modal.view_state().form_rows]


def test_dialog_lists_a_tickbox_per_layer_and_locks_a_locked_layer(tmp_path: Path) -> None:
    controller, session, modal, _history, _notes = _setup(
        tmp_path, triggers=dict.fromkeys(SLOTS, "timer")
    )
    session.layers["layer_3"].locked = True
    controller.prompt()
    rows = modal.view_state().form_rows
    assert _fields(modal)[3:] == ["randomize", "directory from", "same directory for every visualizer"]
    assert rows[3].heading == "Options"
    assert [row.indented for row in rows[3:]] == [True, True, True]
    layers = rows[:3]
    assert [row.checkbox for row in layers] == [True, True, False]
    assert [row.value for row in layers[:2]] == [1, 1]
    assert layers[2].locked and layers[2].options == ("locked",)
    assert layers[0].heading == "Visualizers"
    info = modal.view_state().form_info
    assert info is not None
    assert "Changes 2 visualizers" in info
    assert "Visualizer 3 is locked" in info


def test_opening_on_one_layer_ticks_only_that_layer(tmp_path: Path) -> None:
    controller, _session, modal, _history, _notes = _setup(
        tmp_path, triggers=dict.fromkeys(SLOTS, "timer")
    )
    controller.prompt("layer_2")
    assert [row.value for row in modal.view_state().form_rows[:3]] == [0, 1, 0]


def test_randomize_gives_new_folders_and_lists_without_shared_presets(
    tmp_path: Path,
) -> None:
    controller, session, modal, history, notes = _setup(
        tmp_path, triggers=dict.fromkeys(SLOTS, "timer")
    )
    start = session.layers["layer_1"].playlist.current_dir
    controller.prompt()
    modal.handle_keydown(keydown(pygame.K_RETURN))
    dealt: list[str] = []
    for slot in SLOTS:
        layer = session.layers[slot]
        assert layer.playlist.current_dir != start
        assert len(layer.preset_list) == 2
        for entry in layer.preset_list:
            assert entry.source is not None
            assert Path(entry.source).parent == layer.playlist.current_dir
            dealt.append(entry.source)
    assert len(dealt) == len(set(dealt))
    assert notes[-1].startswith("Randomized presets on 3 visualizers")

    assert history.undo() == "Randomize presets"
    for slot in SLOTS:
        layer = session.layers[slot]
        assert layer.playlist.current_dir == start
        assert layer.preset_list == []


def test_presets_only_changes_a_never_layers_preset_and_undo_puts_it_back(
    tmp_path: Path,
) -> None:
    controller, session, modal, history, _notes = _setup(
        tmp_path, triggers=dict.fromkeys(SLOTS, "off")
    )
    layer = session.layers["layer_1"]
    before = layer.playlist.current
    controller.prompt("layer_1")
    modal.set_form_value(3, 2)  # presets only
    modal.handle_keydown(keydown(pygame.K_RETURN))
    assert layer.playlist.current != before
    assert layer.playlist.current is not None
    assert layer.playlist.current.parent == before.parent
    assert session.layers["layer_2"].playlist.current == before

    history.undo()
    assert layer.playlist.current == before


def test_directory_only_leaves_never_layers_alone(tmp_path: Path) -> None:
    controller, session, modal, history, notes = _setup(
        tmp_path, triggers={"layer_1": "off", "layer_2": "timer", "layer_3": "off"}
    )
    start = session.layers["layer_1"].playlist.current_dir
    controller.prompt()
    modal.set_form_value(3, 1)  # directory only
    table = modal.view_state().form_table
    assert table is not None
    assert table.row("VIZ 1: Drums") == ("never", "keeps its preset")
    assert "Changes 1 visualizer" in (modal.view_state().form_info or "")
    modal.handle_keydown(keydown(pygame.K_RETURN))
    assert session.layers["layer_1"].playlist.current_dir == start
    assert session.layers["layer_2"].playlist.current_dir != start
    assert session.layers["layer_2"].preset_list == []
    assert notes[-1].startswith("Visualizer 2: Randomized presets from ")
    assert history.can_undo


def test_unticking_every_layer_changes_nothing(tmp_path: Path) -> None:
    controller, session, modal, history, notes = _setup(
        tmp_path, triggers=dict.fromkeys(SLOTS, "timer")
    )
    controller.prompt("layer_1")
    modal.set_form_value(0, 0)  # layer 1
    assert modal.view_state().form_info == "Tick at least one visualizer"
    modal.handle_keydown(keydown(pygame.K_RETURN))
    assert all(not session.layers[slot].preset_list for slot in SLOTS)
    assert notes[-1] == "Nothing to randomize"
    assert not history.can_undo
