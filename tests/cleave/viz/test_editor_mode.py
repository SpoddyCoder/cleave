"""Tests for preset curation editor mode."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pygame

from cleave.config_schema.persist import persisted_session_payload
from cleave.viz.commands import command_by_id
from cleave.viz.focus_nav import MainFocus
from cleave.viz.modal import ModalKind
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.tuning_view_state import view_state_structure_signature
from tests.support.viz import (
    keydown,
    make_controls,
    make_playlist,
    make_test_cfg,
    mutate_dirty,
    press_layer_row,
)


def _switch_editor_mode(controls) -> None:
    command_by_id("view.preset_curation").run(controls)


def test_structure_signature_invalidates_on_editor_mode() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    config_save = controls._config_save
    sig_before = view_state_structure_signature(
        session, config_save)
    session.settings.editor_mode = "preset_curation"
    sig_after = view_state_structure_signature(
        session, config_save)
    assert sig_before != sig_after


def test_curation_shows_only_focus_layer() -> None:
    from cleave.viz.layer_visibility import effective_layer_enabled

    controls = make_controls(("layer_1", "layer_2"))
    session = controls.session
    session.settings.editor_mode = "preset_curation"
    session.timeline.enabled = True
    session.solo_slot = "layer_2"
    session.layers["layer_1"].enabled = False
    session.layers["layer_2"].enabled = True
    assert effective_layer_enabled(session, "layer_1", 0.0) is True
    assert effective_layer_enabled(session, "layer_2", 0.0) is False


def test_enter_curation_switches_without_a_confirm() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    _switch_editor_mode(controls)
    assert not controls.modal_host.active
    assert controls.session.settings.editor_mode == "preset_curation"


def test_enter_curation_focuses_first_layer_preset_row() -> None:
    from cleave.viz.navigator import layer_node_id
    from cleave.viz.shell_focus import ShellRegion

    controls = make_controls(("layer_1", "layer_2"))
    controls.navigator.select("overlay")
    _switch_editor_mode(controls)

    preset = RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1")
    focus = controls.shell_focus
    assert focus.selected_id == layer_node_id("layer_1")
    assert focus.region is ShellRegion.INSPECTOR
    assert focus.inspector_cursor == preset
    assert controls.focus_cursor == MainFocus(preset)


def test_editor_mode_change_syncs_compositor_format() -> None:
    from cleave.gl_color_format import RGBA8, RGBA16F

    controls = make_controls(("layer_1",))
    controls.session.project.compositor_hdr = True
    compositor = MagicMock()
    post_process = MagicMock()
    controls._compositor = compositor
    controls._post_process = post_process

    controls.session.settings.editor_mode = "preset_curation"
    controls._on_editor_mode_changed()
    compositor.set_color_format.assert_called_with(RGBA8)
    post_process.set_color_format.assert_called_with(RGBA8)

    compositor.reset_mock()
    post_process.reset_mock()
    controls.session.settings.editor_mode = "visualizer"
    controls._on_editor_mode_changed()
    compositor.set_color_format.assert_called_with(RGBA16F)
    post_process.set_color_format.assert_called_with(RGBA16F)


def test_enter_curation_defaults_full_mix_and_disables_rotation() -> None:
    """Regression: session projectM rotation must not keep running in curation."""
    controls = make_controls(("layer_1", "layer_2"))
    controls.session.solo_slot = "layer_2"
    controls.session.layers["layer_1"].stem = "drums"
    controls.session.layers["layer_1"].preset_switching = "on"
    controls._config_save.clear_config_dirty()
    mock_bindings = MagicMock()
    controls.editor_mode._layer_bindings = mock_bindings
    controls._layer_bindings = mock_bindings

    _switch_editor_mode(controls)

    assert not controls.modal_host.active
    assert controls.session.settings.editor_mode == "preset_curation"
    assert controls.session.solo_slot is None
    assert controls.session.layers["layer_1"].stem == "full_mix"
    # Session YAML mode is left intact; live apply is forced to none via bindings.
    assert controls.session.layers["layer_1"].preset_switching == "on"
    assert mock_bindings.on_preset_switching_change.call_args_list == [
        (("layer_1",), {}),
        (("layer_2",), {}),
    ]
    mock_bindings.on_stem_change.assert_called_once_with("layer_1", "full_mix")
    mock_bindings.on_solo_change.assert_called_once_with()


def _write_current_preset(controls) -> None:
    """Put layer_1's current preset on disk, so curation keys act on it."""
    current = controls.session.layers["layer_1"].playlist.current
    assert current is not None
    current.parent.mkdir(parents=True, exist_ok=True)
    current.write_text("milk", encoding="utf-8")


def test_curation_allowlisted_keys_still_work() -> None:
    controls = make_controls(("layer_1",))
    _write_current_preset(controls)
    controls.session.settings.editor_mode = "preset_curation"
    controls.focus_cursor = MainFocus(
        RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1")
    )
    mock_curation = MagicMock()
    controls._preset_curation = mock_curation
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1"), keydown(pygame.K_f))
    mock_curation.toggle_favourite.assert_called_once()
    press_layer_row(controls, RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1"), keydown(pygame.K_c))
    mock_curation.prompt_cast.assert_called_once()

    was_paused = controls.playback.paused
    controls.handle_keydown(keydown(pygame.K_SPACE))
    assert controls.playback.paused != was_paused


def test_curation_ignores_layer_lock() -> None:
    from cleave.viz.row_spec import section_locked

    controls = make_controls(("layer_1",))
    _write_current_preset(controls)
    controls.session.settings.editor_mode = "preset_curation"
    layer = controls.session.layers["layer_1"]
    layer.locked = True

    view = controls.build_view_state(paused=True)
    header = RowDescriptor(RowKind.TRACK_HEADER, slot="layer_1")
    preset = RowDescriptor(RowKind.TRACK_PRESET, slot="layer_1")
    assert section_locked(view, header) is False
    assert section_locked(controls.session, preset) is False
    assert view.tracks["layer_1"].runtime.locked is True

    mock_curation = MagicMock()
    controls._preset_curation = mock_curation
    press_layer_row(controls, preset, keydown(pygame.K_f))
    mock_curation.toggle_favourite.assert_called_once()


def test_dirty_enter_modal_cancel_stays_visualizer() -> None:
    controls = make_controls(("layer_1",))
    mutate_dirty(controls)
    _switch_editor_mode(controls)
    assert controls.modal_host.active
    view = controls.modal_host.view_state()
    assert view.kind == ModalKind.CONFIRM
    assert list(view.options) == ["Save", "Don't save", "Cancel"]

    controls.handle_keydown(keydown(pygame.K_ESCAPE))
    assert not controls.modal_host.active
    assert controls.session.settings.editor_mode == "visualizer"


def test_exit_curation_reloads_and_clears_dirty() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    session.settings.editor_mode = "preset_curation"
    session.layers["layer_1"].opacity_pct = 12
    controls._config_save.clear_config_dirty()
    session.layers["layer_1"].opacity_pct = 99
    assert controls.config_dirty

    reloaded_cfg = make_test_cfg(("layer_1",))
    fresh_playlists = {
        slot: (
            session.layers[slot].playlist
            if slot in session.layers
            else make_playlist(slot)
        )
        for slot in reloaded_cfg.layers
    }

    with (
        patch("cleave.viz.editor_mode_controls.load_config", return_value=reloaded_cfg),
        patch(
            "cleave.viz.editor_mode_controls.scan_all_layers",
            return_value=fresh_playlists,
        ),
        patch(
            "cleave.viz.editor_mode_controls.load_manifest",
            return_value=MagicMock(song_markers=[]),
        ),
    ):
        _switch_editor_mode(controls)
        assert not controls.modal_host.active

    assert controls.session.settings.editor_mode == "visualizer"
    assert not controls.config_dirty


def test_editor_mode_absent_from_persisted_payload() -> None:
    controls = make_controls(("layer_1",))
    controls.session.settings.editor_mode = "preset_curation"
    payload = persisted_session_payload(controls.cfg, controls.session)
    assert "editor_mode" not in payload
    settings_blob = payload.get("settings")
    if settings_blob is not None:
        assert "editor_mode" not in settings_blob


def test_curation_pages_have_no_title_button() -> None:
    from cleave.viz.inspector import page_title_command
    from cleave.viz.navigator import layer_node_id

    controls = make_controls(("layer_1",))
    controls.session.settings.editor_mode = "preset_curation"
    view = controls.build_view_state(paused=False)
    assert page_title_command(view, "layers") is None
    assert page_title_command(view, layer_node_id("layer_1")) is None


def test_back_to_editor_leaves_curation() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    session.settings.editor_mode = "preset_curation"
    reloaded_cfg = make_test_cfg(("layer_1",))
    playlists = {
        slot: (
            session.layers[slot].playlist
            if slot in session.layers
            else make_playlist(slot)
        )
        for slot in reloaded_cfg.layers
    }
    with (
        patch("cleave.viz.editor_mode_controls.load_config", return_value=reloaded_cfg),
        patch(
            "cleave.viz.editor_mode_controls.scan_all_layers",
            return_value=playlists,
        ),
        patch(
            "cleave.viz.editor_mode_controls.load_manifest",
            return_value=MagicMock(song_markers=[]),
        ),
    ):
        command_by_id("view.back_to_editor").run(controls)
    assert not controls.modal_host.active
    assert controls.session.settings.editor_mode == "visualizer"
