"""Tests for user preset-list controller."""

from __future__ import annotations

import tempfile
from pathlib import Path
from unittest.mock import patch

from cleave.preset_library import UNFILTERED_CATALOG, PresetCatalog, PresetLibrary, preset_hash
from cleave.preset_playlist import PresetPlaylist
from cleave.timeline_presets.repopulate import ENOUGH_FAVOURITES
from cleave.viz.edit_history import EditHistory
from cleave.viz.layer_mutations import move_layer_browse
from cleave.viz.modal import ModalHost
from cleave.viz.preset_list_controls import PresetListController
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.session import LayerRuntime, TuningSession
from tests.support.viz import keydown, noop_layer_bindings

import pygame
from tests.support.preset_list import entries
from cleave.preset_list_entry import PresetListEntry
from cleave.viz.user_presets import copy_with_dedup


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _make_controller(
    *,
    preset_root: Path,
    project_dir: Path | None = None,
    duration_sec: float = 120.0,
    modal: ModalHost | None = None,
    layer_bindings=None,
    on_notification=None,
    on_focus_preset_item=None,
    preset_list: list[PresetListEntry] | None = None,
    catalog: PresetCatalog = UNFILTERED_CATALOG,
) -> tuple[PresetListController, TuningSession, ModalHost]:
    modal_host = modal if modal is not None else ModalHost()
    milk = preset_root / "pack" / "demo.milk"
    playlist = PresetPlaylist(
        current_dir=preset_root / "pack",
        paths=(milk,),
        index=0,
    )
    session = TuningSession(
        layer_z_order=["layer_1"],
        layers={
            "layer_1": LayerRuntime(
                playlist=playlist,
                browse_floor=preset_root,
                stem="drums",
                opacity_pct=50,
                preset_list=list(preset_list or []),
                preset_switching="on",
            ),
        },
    )
    controller = PresetListController(
        session,
        preset_root,
        project_dir if project_dir is not None else preset_root.parent,
        duration_sec,
        modal_host,
        layer_bindings if layer_bindings is not None else noop_layer_bindings(),
        on_notification=on_notification,
        on_focus_preset_item=on_focus_preset_item,
        catalog=catalog,
    )
    return controller, session, modal_host


def _with_history(
    controller: PresetListController,
    session: TuningSession,
    modal: ModalHost,
    history: EditHistory,
    *,
    on_notification=None,
) -> PresetListController:
    """The same controller recording into *history*."""
    return PresetListController(
        session,
        controller.preset_root,
        controller.project_dir,
        controller.duration_sec,
        modal,
        noop_layer_bindings(),
        on_notification=on_notification,
        history=history,
    )


def test_resolve_file_path_current_and_list_item() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "presets"
        src = root / "pack" / "demo.milk"
        _write(src, "milk")
        listed = root / "pack" / "listed.milk"
        _write(listed, "milk")
        controller, _session, _modal = _make_controller(
            preset_root=root,
            preset_list=entries(str(listed)),
        )
        assert controller.resolve_file_path(
            "layer_1",
            RowKind.TRACK_PRESET,
            RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1"),
        ) == src
        assert controller.resolve_file_path(
            "layer_1",
            RowKind.TRACK_PRESET_LIST_ITEM,
            RowDescriptor(
                RowKind.TRACK_PRESET_LIST_ITEM,
                slot="layer_1",
                preset_index=0,
            ),
        ) == listed


def test_enter_move_mode_and_swap_updates_list_and_focus() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "presets"
        _write(root / "pack" / "demo.milk", "milk")
        focused: list[tuple[str, int]] = []
        a = str(root / "a.milk")
        b = str(root / "b.milk")
        controller, session, _modal = _make_controller(
            preset_root=root,
            preset_list=entries(a, b),
            on_focus_preset_item=lambda slot, index: focused.append((slot, index)),
        )
        controller.enter_move_mode("layer_1", 0)
        assert controller.move_mode_preset == ("layer_1", 0)
        controller.swap_item(1)
        assert session.layers["layer_1"].preset_list == entries(b, a)
        assert controller.move_mode_preset == ("layer_1", 1)
        assert focused == [("layer_1", 1)]


def test_move_item_to_jumps_and_focuses() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "presets"
        _write(root / "pack" / "demo.milk", "milk")
        focused: list[tuple[str, int]] = []
        a, b, c, d = (str(root / f"{name}.milk") for name in "abcd")
        controller, session, _modal = _make_controller(
            preset_root=root,
            preset_list=entries(a, b, c, d),
            on_focus_preset_item=lambda slot, index: focused.append((slot, index)),
        )
        controller.enter_move_mode("layer_1", 0)
        controller.move_item_to(2)
        assert session.layers["layer_1"].preset_list == entries(b, c, a, d)
        assert controller.move_mode_preset == ("layer_1", 2)
        controller.move_item_to(0)
        assert session.layers["layer_1"].preset_list == entries(a, b, c, d)
        controller.move_item_to(4)
        controller.move_item_to(-1)
        assert session.layers["layer_1"].preset_list == entries(a, b, c, d)
        assert focused == [("layer_1", 2), ("layer_1", 0)]
        controller.move_item_to(3)
        controller.cancel_move_mode()
        assert session.layers["layer_1"].preset_list == entries(a, b, c, d)


def test_move_item_to_without_move_mode_is_noop() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "presets"
        _write(root / "pack" / "demo.milk", "milk")
        a, b = str(root / "a.milk"), str(root / "b.milk")
        controller, session, _modal = _make_controller(
            preset_root=root,
            preset_list=entries(a, b),
        )
        controller.move_item_to(1)
        assert session.layers["layer_1"].preset_list == entries(a, b)


def test_move_item_steps_once_and_focuses() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "presets"
        _write(root / "pack" / "demo.milk", "milk")
        focused: list[tuple[str, int]] = []
        a, b, c = (str(root / f"{name}.milk") for name in "abc")
        controller, session, _modal = _make_controller(
            preset_root=root,
            preset_list=entries(a, b, c),
            on_focus_preset_item=lambda slot, index: focused.append((slot, index)),
        )
        controller.move_item("layer_1", 0, 1)
        assert session.layers["layer_1"].preset_list == entries(b, a, c)
        controller.move_item("layer_1", 0, -1)
        controller.move_item("layer_1", 2, 1)
        controller.move_item("layer_1", 5, -1)
        assert session.layers["layer_1"].preset_list == entries(b, a, c)
        assert controller.move_mode_preset is None
        assert focused == [("layer_1", 1)]


def test_cancel_move_mode_restores_original_order() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "presets"
        _write(root / "pack" / "demo.milk", "milk")
        a = str(root / "a.milk")
        b = str(root / "b.milk")
        controller, session, _modal = _make_controller(
            preset_root=root,
            preset_list=entries(a, b),
        )
        controller.enter_move_mode("layer_1", 0)
        controller.swap_item(1)
        controller.cancel_move_mode()
        assert session.layers["layer_1"].preset_list == entries(a, b)
        assert controller.move_mode_preset is None


def test_confirm_move_mode_keeps_order_and_notifies_bindings() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "presets"
        _write(root / "pack" / "demo.milk", "milk")
        switched: list[str] = []
        a = str(root / "a.milk")
        b = str(root / "b.milk")
        controller, session, _modal = _make_controller(
            preset_root=root,
            preset_list=entries(a, b),
            layer_bindings=noop_layer_bindings(
                on_preset_switching_change=switched.append,
            ),
        )
        controller.enter_move_mode("layer_1", 0)
        controller.swap_item(1)
        controller.confirm_move_mode()
        assert session.layers["layer_1"].preset_list == entries(b, a)
        assert controller.move_mode_preset is None
        assert switched == ["layer_1"]


def test_prompt_populate_timeline_trigger_offers_folder_choices() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "presets"
        _write(root / "pack" / "demo.milk", "milk")
        library = PresetLibrary.in_memory()
        library.index(root)
        controller, session, modal = _make_controller(
            preset_root=root, catalog=library
        )
        session.layers["layer_1"].preset_switching_trigger = "timeline"
        session.timeline.enabled = False
        controller.prompt_populate("layer_1")
        view = modal.view_state()
        assert view is not None
        assert view.message == "Populate preset list"
        assert view.body == "Gives the layer's clip a new preset."
        assert view.options == ("Populate", "Cancel")
        assert view.form_rows[0].options == (
            "shuffled (current directory)",
            "in order (current directory)",
        )


def test_prompt_populate_timer_offers_folder_choices() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "presets"
        _write(root / "pack" / "demo.milk", "milk")
        controller, session, modal = _make_controller(preset_root=root)
        session.layers["layer_1"].preset_switching_trigger = "timer"
        controller.prompt_populate("layer_1")
        view = modal.view_state()
        assert view is not None
        assert view.form_rows[0].options == (
            "shuffled (current directory)",
            "in order (current directory)",
        )


def test_add_current_uses_playing_auto_preset_not_browse() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "project"
        root = Path(tmp) / "packs"
        browse = root / "pack" / "demo.milk"
        playing = root / "pack" / "later.milk"
        _write(browse, "milk")
        _write(playing, "milk")
        controller, session, modal = _make_controller(
            preset_root=root,
            project_dir=project,
        )
        session.layers["layer_1"].auto_preset_path = playing.resolve()
        assert controller.current_preset_path("layer_1") == playing.resolve()
        assert controller.resolve_file_path(
            "layer_1",
            RowKind.TRACK_PRESET,
            RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1"),
        ) == playing.resolve()
        controller.add_current("layer_1")
        assert modal.view_state() is None
        dest = project / "presets" / "later.milk"
        assert dest.is_file()
        assert session.layers["layer_1"].preset_list == [
            PresetListEntry(str(dest.resolve()), source=str(playing.resolve()))
        ]


def test_add_current_uses_projectm_playlist_position_not_stale_first() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "project"
        root = Path(tmp) / "packs"
        first = root / "pack" / "first.milk"
        later = root / "pack" / "later.milk"
        _write(first, "milk")
        _write(later, "milk")
        from unittest.mock import MagicMock

        from cleave.viz.layer import StemLayer

        stem = MagicMock(spec=StemLayer)
        stem.switching_paused = False
        stem.auto_preset_path = first.resolve()
        stem.preset_rotation = None
        playlist = MagicMock()
        playlist.get_position.return_value = 1
        playlist.item.side_effect = lambda index: (first, later)[index]
        stem.projectm_playlist = playlist
        controller, session, modal = _make_controller(
            preset_root=root,
            project_dir=project,
            preset_list=entries(str(first.resolve()), str(later.resolve())),
        )
        controller._layers_by_slot = {"layer_1": stem}
        session.layers["layer_1"].auto_preset_path = first.resolve()
        assert controller.current_preset_path("layer_1") == later.resolve()
        controller.add_current("layer_1")
        assert modal.view_state() is None


def test_add_current_copies_into_user_presets() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "project"
        root = Path(tmp) / "packs"
        src = root / "pack" / "demo.milk"
        _write(src, "milk")
        switched: list[str] = []
        controller, session, modal = _make_controller(
            preset_root=root,
            project_dir=project,
            layer_bindings=noop_layer_bindings(
                on_preset_switching_change=switched.append,
            ),
        )
        controller.add_current("layer_1")
        assert modal.view_state() is None
        dest = project / "presets" / "demo.milk"
        assert dest.is_file()
        assert session.layers["layer_1"].preset_list == [
            PresetListEntry(str(dest.resolve()), source=str(src.resolve()))
        ]
        assert switched == ["layer_1"]


def test_remove_keeps_the_project_copy_so_undo_can_restore_it() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp)
        root = project / "pack-root"
        _write(root / "pack" / "demo.milk", "milk")
        dest = project / "presets" / "keep.milk"
        _write(dest, "milk")
        controller, session, modal = _make_controller(
            preset_root=root,
            project_dir=project,
            preset_list=entries(str(dest.resolve())),
        )
        history = EditHistory(session)
        controller = _with_history(controller, session, modal, history)
        controller.remove("layer_1", 0)
        assert modal.view_state() is None
        assert session.layers["layer_1"].preset_list == []
        assert dest.exists()
        assert history.undo() == "Remove preset"
        assert session.layers["layer_1"].preset_list == entries(str(dest.resolve()))


def test_current_preset_path_uses_browsed_preset_while_paused() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "project"
        root = Path(tmp) / "packs"
        browse = root / "pack" / "demo.milk"
        playing = root / "pack" / "later.milk"
        _write(browse, "milk")
        _write(playing, "milk")
        from unittest.mock import MagicMock

        from cleave.viz.layer import StemLayer

        controller, session, modal = _make_controller(
            preset_root=root,
            project_dir=project,
        )
        session.layers["layer_1"].auto_preset_path = playing.resolve()
        stem = MagicMock(spec=StemLayer)
        stem.switching_paused = True
        stem.playlist = session.layers["layer_1"].playlist
        stem.auto_preset_path = playing.resolve()
        stem.projectm_playlist = None
        stem.preset_rotation = None
        controller._layers_by_slot = {"layer_1": stem}
        assert controller.current_preset_path("layer_1") == browse.resolve()
        controller.add_current("layer_1")
        assert modal.view_state() is None


def _bind_live_layer(
    controller: PresetListController, session: TuningSession, root: Path
):
    """Wire *controller* to real live bindings over a mocked projectM layer."""
    from unittest.mock import MagicMock

    from cleave.projectm import ProjectM
    from cleave.viz.layer import StemLayer
    from cleave.viz.live_layer_binding_factory import (
        LiveLayerBindingContext,
        LiveLayerBindingsFactory,
    )
    from tests.support.viz import make_test_cfg, stub_playback_state

    session.layers["layer_1"].preset_switching = "on"
    session.layers["layer_1"].preset_switching_trigger = "timer"
    pm = ProjectM.__new__(ProjectM)
    pm.lock_preset = MagicMock()
    pm.load_preset = MagicMock()
    pm.set_preset_start_clean = MagicMock()
    pm.set_hard_cut_enabled = MagicMock()
    pm.set_soft_cut_duration = MagicMock()
    stem = StemLayer(
        slot="layer_1",
        pm=pm,
        fbo=MagicMock(),
        playlist=session.layers["layer_1"].playlist,
    )
    seen: list[str] = []
    ctx = LiveLayerBindingContext(
        session=session,
        cfg=make_test_cfg(("layer_1",), preset_root=root),
        project_dir=root.parent,
        layers_by_slot={"layer_1": stem},
        layers=[stem],
        playback=stub_playback_state(),
        duration_sec=120.0,
        signals=None,
        effect_runtime=MagicMock(),
        notification_sink=seen.append,
    )
    controller._layer_bindings = LiveLayerBindingsFactory(ctx).layer_bindings()
    controller._layers_by_slot = {"layer_1": stem}
    return stem, pm, seen


def test_audition_pauses_switching_and_resume_clears_it() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "packs"
        current = root / "pack" / "demo.milk"
        other = root / "pack" / "other.milk"
        _write(current, "milk")
        _write(other, "milk")
        controller, session, _modal = _make_controller(
            preset_root=root,
            preset_list=entries(str(other.resolve())),
        )
        stem, pm, seen = _bind_live_layer(controller, session, root)
        controller.audition("layer_1", 5)
        controller.audition("layer_1", -1)
        assert stem.switching_paused is False
        assert seen == []
        assert session.layers["layer_1"].playlist.current is not None
        assert session.layers["layer_1"].playlist.current.resolve() == current.resolve()

        controller.audition("layer_1", 0)
        assert stem.switching_paused is True
        assert stem.playlist.current is not None
        assert stem.playlist.current.resolve() == other.resolve()
        assert session.layers["layer_1"].playlist is stem.playlist
        pm.load_preset.assert_called_with(other.resolve(), smooth=False)
        assert seen == [
            "Layer 1: Previewing presets - preset switching is paused. Use the button to resume it."
        ]

        loads = pm.load_preset.call_count
        controller.audition("layer_1", 0)
        assert len(seen) == 1
        # Auditioning the entry already previewing does not restart it.
        assert pm.load_preset.call_count == loads

        controller.resume("layer_1")
        assert stem.switching_paused is False
        assert seen[1:] == ["Layer 1: Preset switching resumed from previous position."]


def test_populate_keeps_the_preview() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "packs"
        project = Path(tmp) / "project"
        _write(root / "pack" / "demo.milk", "milk")
        _write(root / "pack" / "other.milk", "milk")
        controller, session, _modal = _make_controller(
            preset_root=root,
            project_dir=project,
            preset_list=entries(str((root / "pack" / "other.milk").resolve())),
        )
        stem, _pm, _seen = _bind_live_layer(controller, session, root)
        controller.audition("layer_1", 0)
        assert stem.switching_paused is True
        controller.confirm_populate("layer_1", "directory_random")
        layer = session.layers["layer_1"]
        assert layer.preset_list
        assert stem.switching_paused is True
        # The list came from the folder previewed, so resuming stays there.
        assert layer.resume_browse == layer.browse_snapshot()


def test_preset_list_edits_keep_the_preview() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "packs"
        project = Path(tmp) / "project"
        demo = root / "pack" / "demo.milk"
        other = root / "pack" / "other.milk"
        _write(demo, "milk")
        _write(other, "milk")
        controller, session, _modal = _make_controller(
            preset_root=root,
            project_dir=project,
            preset_list=entries(str(other.resolve()), str(demo.resolve())),
        )
        stem, _pm, _seen = _bind_live_layer(controller, session, root)
        controller.audition("layer_1", 0)
        assert stem.switching_paused is True
        controller.remove("layer_1", 1)
        assert stem.switching_paused is True

        controller.add_current("layer_1")
        assert stem.switching_paused is True


def test_prompt_populate_opens_on_the_last_source() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "presets"
        _write(root / "pack" / "demo.milk", "milk")
        controller, session, modal = _make_controller(preset_root=root)
        session.layers["layer_1"].preset_switching_trigger = "timer"
        controller.prompt_populate("layer_1")
        modal.set_form_value(0, 1)
        modal.activate_option(0)
        session.layers["layer_1"].preset_switching_trigger = "timeline"
        session.timeline.enabled = False
        controller.prompt_populate("layer_1")
        row = modal.view_state().form_rows[0]
        assert row.options[row.value] == "in order (current directory)"


def test_resume_moves_the_list_selection_to_the_scheduled_entry() -> None:
    from cleave.viz.row_kinds import RowDescriptor, RowKind
    from tests.support.viz import make_controls, noop_layer_bindings

    controls = make_controls(("layer_1",))
    controls.preset_list._layer_bindings = noop_layer_bindings()
    controls.session.layers["layer_1"].switching_list_index = 1
    focus = controls.shell_focus
    focus.inspector_cursor = RowDescriptor(
        RowKind.TRACK_PRESET_LIST_ITEM, slot="layer_1", preset_index=2
    )
    controls.preset_list.resume("layer_1")
    assert focus.inspector_cursor == RowDescriptor(
        RowKind.TRACK_PRESET_LIST_ITEM, slot="layer_1", preset_index=1
    )

    other = RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1")
    focus.inspector_cursor = other
    controls.preset_list.resume("layer_1")
    assert focus.inspector_cursor == other


def test_auditioning_the_scheduled_entry_does_not_preview() -> None:
    from tests.support.viz import make_controls, noop_layer_bindings

    controls = make_controls(("layer_1",))
    layer = controls.session.layers["layer_1"]
    layer.preset_list = entries("/tmp/a.milk", "/tmp/b.milk")
    layer.switching_list_index = 1
    seen: list[tuple[str, str]] = []
    controls.preset_list._layer_bindings = noop_layer_bindings(
        on_preset_change=lambda slot, _playlist: seen.append(("change", slot)),
        on_switching_resume=lambda slot: seen.append(("resume", slot)),
    )
    controls.preset_list.audition("layer_1", 1)
    assert seen == []

    layer.switching_paused = True
    controls.preset_list.audition("layer_1", 1)
    assert seen == [("resume", "layer_1")]

    controls.preset_list.audition("layer_1", 0)
    assert seen[-1] == ("change", "layer_1")


def _copied_entry(tmp: str) -> tuple[Path, Path, PresetListEntry]:
    root = Path(tmp) / "packs"
    src = root / "pack" / "other.milk"
    _write(root / "pack" / "demo.milk", "milk")
    _write(src, "other")
    entry = copy_with_dedup(Path(tmp) / "project" / "presets", src)
    return root, src, entry


def test_audition_browses_the_folder_the_preset_came_from() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root, src, entry = _copied_entry(tmp)
        controller, session, _modal = _make_controller(
            preset_root=root, preset_list=[entry]
        )
        controller.audition("layer_1", 0)
        playlist = session.layers["layer_1"].playlist
        assert playlist.current == src.resolve()
        assert playlist.current_dir == src.parent.resolve()


def test_audition_browses_the_copy_once_the_original_changes() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root, src, entry = _copied_entry(tmp)
        src.write_text("edited", encoding="utf-8")
        controller, session, _modal = _make_controller(
            preset_root=root, preset_list=[entry]
        )
        controller.audition("layer_1", 0)
        assert session.layers["layer_1"].playlist.current == entry.file


def test_add_current_from_the_project_folder_keeps_no_source() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root, _src, entry = _copied_entry(tmp)
        controller, session, _modal = _make_controller(
            preset_root=root, project_dir=Path(tmp) / "project"
        )
        session.layers["layer_1"].auto_preset_path = entry.file
        controller.add_current("layer_1")
        assert session.layers["layer_1"].preset_list == [PresetListEntry(entry.path)]


def test_generate_repopulate_moves_each_layer_to_a_new_folder() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "presets"
        _write(root / "pack" / "demo.milk", "milk")
        deep = root / "other" / "nested" / "deeper"
        _write(deep / "x.milk", "milk")
        controller, session, _modal = _make_controller(
            preset_root=root, project_dir=Path(tmp) / "project"
        )
        layer = session.layers["layer_1"]
        layer.preset_switching_trigger = "timer"
        session.timeline.timeline_preset_repopulate = "directory random"
        session.timeline.timeline_preset_directory = "library"
        controller.repopulate()
        assert layer.playlist.current_dir == deep.resolve()
        assert [Path(e.source).name for e in layer.preset_list] == ["x.milk"]

        # Under current directory a leaf folder stays where it is.
        session.timeline.timeline_preset_directory = "current"
        controller.repopulate()
        assert layer.playlist.current_dir == deep.resolve()


def test_generate_current_directory_picks_below_a_folder_of_subfolders() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "presets"
        child = root / "pack" / "child"
        _write(child / "c.milk", "milk")
        _write(root / "elsewhere" / "e.milk", "milk")
        controller, session, _modal = _make_controller(
            preset_root=root, project_dir=Path(tmp) / "project"
        )
        layer = session.layers["layer_1"]
        layer.preset_switching_trigger = "timer"
        session.timeline.timeline_preset_repopulate = "directory random"
        move_layer_browse(session, root, "layer_1", folder=(root / "pack").resolve())
        session.timeline.timeline_preset_directory = "current"
        controller.repopulate()
        assert layer.playlist.current_dir == child.resolve()
        assert [Path(e.source).name for e in layer.preset_list] == ["c.milk"]


def test_generate_skips_folders_and_favourites_on_the_default_blacklist() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve() / "presets"
        demo = root / "pack" / "demo.milk"
        good = root / "good" / "g.milk"
        shipped = root / "broken" / "x.milk"
        for path in (demo, good, shipped):
            _write(path, path.stem)
        library = PresetLibrary.in_memory()
        library.index(root)
        library.set_favourite(shipped, True)
        controller, session, _modal = _make_controller(
            preset_root=root, project_dir=Path(tmp) / "project", catalog=library
        )
        layer = session.layers["layer_1"]
        layer.playlist.catalog = library
        layer.preset_switching_trigger = "timer"
        session.timeline.timeline_preset_repopulate = "directory random"
        session.timeline.timeline_preset_directory = "library"
        with patch(
            "cleave.default_blacklist.default_blacklist",
            return_value=frozenset({preset_hash(shipped)}),
        ):
            assert controller.usable_favourites() == 0
            for _ in range(8):
                controller.repopulate()
                assert layer.playlist.current_dir in (demo.parent, good.parent)
                assert layer.preset_list


def test_generate_leaves_utility_presets_out_unless_the_layer_is_pointed_at_them() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve() / "presets"
        demo = root / "pack" / "demo.milk"
        good = root / "good" / "g.milk"
        scopes = [root / "own" / "scopes" / f"s{n}.milk" for n in range(ENOUGH_FAVOURITES)]
        for path in (demo, good, *scopes):
            _write(path, path.stem)
        library = PresetLibrary.in_memory()
        library.index(root)
        tag = library.add_tag("utility")
        for path in scopes:
            library.set_tagged(path, tag, True)
        controller, session, _modal = _make_controller(
            preset_root=root, project_dir=Path(tmp) / "project", catalog=library
        )
        assert controller.usable_favourites() == 0
        library.set_favourite(good, True)
        assert controller.usable_favourites() == 1

        layer = session.layers["layer_1"]
        layer.playlist.catalog = library
        layer.preset_switching_trigger = "timer"
        session.timeline.timeline_preset_repopulate = "directory random"
        for directory in ("library", "favourites"):
            session.timeline.timeline_preset_directory = directory
            for _ in range(8):
                controller.repopulate()
                sources = {Path(e.source) for e in layer.preset_list}
                assert sources and not sources & set(scopes)

        session.timeline.timeline_preset_directory = "current"
        move_layer_browse(session, root, "layer_1", folder=root)
        controller.repopulate()
        assert layer.playlist.current_dir in (demo.parent, good.parent)
        move_layer_browse(session, root, "layer_1", folder=root / "own")
        controller.repopulate()
        assert layer.playlist.current_dir == scopes[0].parent
        assert {Path(e.source) for e in layer.preset_list} <= set(scopes)
        assert layer.preset_list

