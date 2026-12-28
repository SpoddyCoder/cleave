"""View > Timeline strip: only it opens and closes the strip, for good."""

from __future__ import annotations

from unittest.mock import patch

import pygame
import pytest

from cleave.user_config import editor_settings_from_config, load_user_config
from cleave.viz.commands import command_by_id, command_context
from cleave.viz.controls import TuningControls
from cleave.viz.input_dispatch import dispatch_keydown
from cleave.viz.session import session_from_cfg
from cleave.viz.shell_focus import ShellRegion
from tests.cleave.viz.test_input_dispatch import _make_runtime
from tests.support.viz import keydown, make_controls, make_playlist, make_test_cfg

LAYERS = ("layer_1", "layer_2")
CTRL_T = keydown(pygame.K_t, mod=pygame.KMOD_CTRL)


def _controls(*, shown: bool = True, timeline: bool = False) -> TuningControls:
    controls = make_controls(
        LAYERS,
        timeline_enabled=timeline,
        duration_sec=60.0,
        beat_times=tuple(index * 0.5 for index in range(120)),
        bar_times=tuple(index * 2.0 for index in range(30)),
    )
    controls.show_timeline_strip(shown)
    return controls


def _saved(controls: TuningControls) -> bool:
    return load_user_config(controls.cfg.user_config_path).editor.show_timeline_strip


def _press(controls: TuningControls) -> None:
    command_by_id("view.timeline_strip").run(controls)


# --- what leaves the strip alone


@pytest.mark.parametrize("shown", (True, False))
def test_the_timeline_switch_and_undo_leave_the_strip_alone(shown: bool) -> None:
    controls = _controls(shown=shown)
    timeline = controls.session.timeline
    for enabled in (True, False):
        controls.set_timeline_enabled(enabled)
        assert (timeline.enabled, timeline.panel_open) == (enabled, shown)
    controls.undo()
    assert (timeline.enabled, timeline.panel_open) == (True, shown)
    controls.redo()
    assert (timeline.enabled, timeline.panel_open) == (False, shown)


def test_turning_the_timeline_off_from_the_strip_keeps_its_focus() -> None:
    controls = _controls(timeline=True)
    controls.set_shell_region(ShellRegion.TIMELINE)
    controls.set_timeline_enabled(False)
    assert controls.shell_focus.region is ShellRegion.TIMELINE


@pytest.mark.parametrize("shown", (True, False))
@pytest.mark.parametrize(
    ("prompt", "button"),
    [
        ("prompt_generate_timeline", "Generate"),
        ("prompt_reset_timeline", "Reset timeline"),
    ],
)
def test_generate_and_reset_leave_the_strip_alone(
    prompt: str, button: str, shown: bool
) -> None:
    controls = _controls(shown=shown)
    timeline = controls.session.timeline
    getattr(controls, prompt)()
    view = controls.modal_host.view_state()
    assert view is not None
    controls.modal_host.activate_option(view.options.index(button))
    assert (timeline.enabled, timeline.panel_open) == (True, shown)
    controls.undo()
    assert (timeline.enabled, timeline.panel_open) == (False, shown)


# --- hiding and showing


def test_the_menu_item_hides_and_shows_the_strip() -> None:
    controls = _controls()
    item = command_by_id("view.timeline_strip")
    assert item.checked(command_context(controls)) is True
    _press(controls)
    assert controls.session.timeline.panel_open is False
    assert item.checked(command_context(controls)) is False
    _press(controls)
    assert controls.session.timeline.panel_open is True


def test_hiding_the_strip_is_not_an_unsaved_change_or_an_undo_step() -> None:
    controls = _controls()
    _press(controls)
    assert not controls.config_dirty
    assert not controls.edit_history.can_undo


def test_the_choice_survives_a_restart() -> None:
    controls = _controls()
    _press(controls)
    assert _saved(controls) is False

    cfg = make_test_cfg(LAYERS)
    saved = load_user_config(cfg.user_config_path).editor
    from cleave.config_schema.editor import editor_config_from_settings

    cfg.editor = editor_config_from_settings(saved)
    assert editor_settings_from_config(cfg.editor) == saved
    session = session_from_cfg(cfg, {slot: make_playlist(slot) for slot in cfg.layers})
    assert session.timeline.enabled is True
    assert session.timeline.panel_open is False


def test_hiding_the_focused_strip_moves_to_the_navigator() -> None:
    controls = _controls()
    controls.set_shell_region(ShellRegion.TIMELINE)
    assert controls.shell_focus.selected_id == "timeline.row:layer_1"
    _press(controls)
    assert controls.shell_focus.region is ShellRegion.NAVIGATOR
    assert controls.shell_focus.selected_id == "timeline"


def test_a_take_keeps_the_strip_on_screen() -> None:
    controls = _controls(timeline=True)
    controls.session.timeline.recording = True
    _press(controls)
    assert controls.session.timeline.panel_open is True
    assert _saved(controls) is True
    assert (
        controls.notification_active().message
        == "Stop recording to hide the timeline strip"
    )


# --- what closes it for a while


@pytest.mark.parametrize("shown", (True, False))
def test_curation_closes_the_strip_and_leaving_puts_it_back(shown: bool) -> None:
    controls = _controls(shown=shown)
    session = controls.session
    curation = command_by_id("presets.curation_mode")
    curation.run(controls)
    assert session.timeline.panel_open is False
    assert _saved(controls) is shown

    item = command_by_id("view.timeline_strip")
    assert item.enabled(command_context(controls)) is False
    item.run(controls)
    assert session.timeline.panel_open is False
    assert _saved(controls) is shown

    from cleave.config_schema.editor import editor_config_from_settings

    fresh = make_test_cfg(LAYERS)
    fresh.editor = editor_config_from_settings(
        load_user_config(fresh.user_config_path).editor
    )
    playlists = {slot: make_playlist(slot) for slot in fresh.layers}
    module = "cleave.viz.editor_mode_controls"
    with (
        patch(f"{module}.load_config", return_value=fresh),
        patch(f"{module}.scan_all_layers", return_value=playlists),
    ):
        curation.run(controls)
    assert session.settings.editor_mode == "visualizer"
    assert session.timeline.panel_open is shown


@pytest.mark.parametrize("shown", (True, False))
@pytest.mark.parametrize("name", ("av_sync", "tap_sync"))
def test_calibration_closes_the_strip_and_puts_it_back(
    name: str, shown: bool
) -> None:
    controls = _controls(shown=shown)
    timeline = controls.session.timeline
    calibration = getattr(controls, name)
    calibration.prompt_start()
    # Tap timing asks first, then listens.
    if not calibration.active:
        controls.handle_modal_keydown(keydown(pygame.K_RETURN))
    assert calibration.active
    assert timeline.panel_open is False

    item = command_by_id("view.timeline_strip")
    assert item.enabled(command_context(controls)) is False
    item.run(controls)
    assert timeline.panel_open is False
    assert _saved(controls) is shown

    escape = keydown(pygame.K_ESCAPE)
    if controls.modal_host.active:
        controls.handle_modal_keydown(escape)
    else:
        calibration.handle_keydown(escape)
    assert not calibration.active
    assert timeline.panel_open is shown


# --- Ctrl+T


@pytest.mark.parametrize(
    "region",
    (
        ShellRegion.NAVIGATOR,
        ShellRegion.INSPECTOR,
        ShellRegion.PREVIEW,
        ShellRegion.TIMELINE,
    ),
)
def test_ctrl_t_works_from_every_panel(region: ShellRegion) -> None:
    runtime = _make_runtime(submenu_focused=False)
    runtime.controls.set_shell_region(region)
    timeline = runtime.seed.session.timeline
    assert dispatch_keydown(CTRL_T, runtime) is True
    assert timeline.panel_open is False
    assert dispatch_keydown(CTRL_T, runtime) is True
    assert timeline.panel_open is True


def test_ctrl_t_works_from_the_menu_bar() -> None:
    runtime = _make_runtime(submenu_focused=False)
    dispatch_keydown(keydown(pygame.K_F10), runtime)
    assert runtime.menu_bar.focused
    dispatch_keydown(CTRL_T, runtime)
    assert runtime.seed.session.timeline.panel_open is False


def test_ctrl_t_does_nothing_in_a_text_field() -> None:
    runtime = _make_runtime(submenu_focused=False)
    controls = runtime.controls
    from cleave.viz.row_kinds import RowDescriptor, RowKind

    controls.inline_edit.begin_text(
        RowDescriptor(RowKind.TIMELINE_HEADER), "words", lambda _text: None
    )
    dispatch_keydown(CTRL_T, runtime)
    assert runtime.seed.session.timeline.panel_open is True
    assert controls.inline_edit.active
