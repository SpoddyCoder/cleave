"""Tests for libprojectM log capture and panel notification drain."""

from __future__ import annotations

from collections import deque
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from cleave.projectm import (
    PROJECTM_LOG_LEVEL_DEBUG,
    ProjectM,
    ProjectMLogLine,
    PROJECTM_LOG_LEVEL_ERROR,
    PROJECTM_LOG_LEVEL_WARN,
    _handle_log_message,
    drain_log_lines,
)
from cleave.projectm_health import (
    PROJECTM_LOG_NOTIFICATION_PREFIX,
    ProjectMLogNotifyTracker,
    drain_projectm_log_notifications,
    log_toasts,
)


def _texts(lines: list[ProjectMLogLine]) -> list[str]:
    return [line.text for line in lines]


@pytest.fixture(autouse=True)
def _clear_log_queue() -> None:
    _texts(drain_log_lines())


def test_handle_log_message_queues_warn_and_above() -> None:
    _handle_log_message("  missing texture  ", PROJECTM_LOG_LEVEL_WARN)
    _handle_log_message("shader failed", PROJECTM_LOG_LEVEL_ERROR)
    assert _texts(drain_log_lines()) == ["missing texture", "shader failed"]


def test_handle_log_message_ignores_debug() -> None:
    _handle_log_message("trace detail", PROJECTM_LOG_LEVEL_DEBUG)
    assert _texts(drain_log_lines()) == []


def test_handle_log_message_skips_blank() -> None:
    _handle_log_message("   \n  ", PROJECTM_LOG_LEVEL_WARN)
    assert _texts(drain_log_lines()) == []


def test_drain_projectm_log_notifications_prefixes_and_dedupes() -> None:
    _handle_log_message("[TextureManager] Failed to find worms", PROJECTM_LOG_LEVEL_WARN)
    _handle_log_message("[TextureManager] Failed to find worms", PROJECTM_LOG_LEVEL_WARN)
    tracker = ProjectMLogNotifyTracker()
    notify = MagicMock()

    drain_projectm_log_notifications(on_notification=notify, log_notify_tracker=tracker)
    notify.assert_called_once_with(
        f"{PROJECTM_LOG_NOTIFICATION_PREFIX}[TextureManager] Failed to find worms"
    )

    notify.reset_mock()
    drain_projectm_log_notifications(on_notification=notify, log_notify_tracker=tracker)
    notify.assert_not_called()


def test_drain_projectm_log_notifications_prints_stderr_when_no_sink(
    capsys: pytest.CaptureFixture[str],
) -> None:
    _handle_log_message("recoverable error", PROJECTM_LOG_LEVEL_ERROR)
    drain_projectm_log_notifications(on_notification=None)
    captured = capsys.readouterr()
    assert captured.err == "projectM: recoverable error\n"


def test_drain_projectm_log_notifications_drains_multiple_unique_messages() -> None:
    _handle_log_message("first warn", PROJECTM_LOG_LEVEL_WARN)
    _handle_log_message("second warn", PROJECTM_LOG_LEVEL_WARN)
    notify = MagicMock()
    tracker = ProjectMLogNotifyTracker()

    drain_projectm_log_notifications(on_notification=notify, log_notify_tracker=tracker)

    assert notify.call_count == 2
    notify.assert_any_call(f"{PROJECTM_LOG_NOTIFICATION_PREFIX}first warn")
    notify.assert_any_call(f"{PROJECTM_LOG_NOTIFICATION_PREFIX}second warn")


def test_handle_log_message_debug_stderr_only_with_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CLEAVE_PROJECTM_LOG", "1")
    with patch("cleave.projectm.print") as print_mock:
        _handle_log_message("debug line", PROJECTM_LOG_LEVEL_DEBUG)
    print_mock.assert_called_once()
    assert _texts(drain_log_lines()) == []


def _bare_projectm() -> ProjectM:
    pm = ProjectM.__new__(ProjectM)
    pm._log_queue = deque()
    return pm


def test_owning_logs_routes_messages_to_instance() -> None:
    pm = _bare_projectm()
    with pm.owning_logs():
        _handle_log_message("[PerPixelContext] syntax error", PROJECTM_LOG_LEVEL_ERROR)
    _handle_log_message("unowned", PROJECTM_LOG_LEVEL_WARN)
    assert _texts(pm.drain_log_lines()) == ["[PerPixelContext] syntax error"]
    assert _texts(drain_log_lines()) == ["unowned"]


def test_drain_projectm_log_notifications_prefixes_layer_number() -> None:
    pm_a = _bare_projectm()
    pm_b = _bare_projectm()
    layers = [
        SimpleNamespace(slot="layer_1", pm=pm_a),
        SimpleNamespace(slot="layer_2", pm=pm_b),
    ]
    with pm_b.owning_logs():
        _handle_log_message("shader failed", PROJECTM_LOG_LEVEL_ERROR)
    with pm_a.owning_logs():
        _handle_log_message("shader failed", PROJECTM_LOG_LEVEL_ERROR)
    notify = MagicMock()
    tracker = ProjectMLogNotifyTracker()

    drain_projectm_log_notifications(
        layers,
        layer_z_order=["layer_2", "layer_1"],
        on_notification=notify,
        log_notify_tracker=tracker,
    )

    assert notify.call_count == 2
    notify.assert_any_call(f"Visualizer 2: {PROJECTM_LOG_NOTIFICATION_PREFIX}shader failed")
    notify.assert_any_call(f"Visualizer 1: {PROJECTM_LOG_NOTIFICATION_PREFIX}shader failed")


def test_drain_projectm_log_notifications_repeats_message_after_preset_change() -> None:
    pm = _bare_projectm()
    layers = [SimpleNamespace(slot="layer_1", pm=pm)]
    missing = '[TextureManager] Failed to find requested texture "worms"'
    notify = MagicMock()
    tracker = ProjectMLogNotifyTracker()

    def warn_and_drain() -> None:
        with pm.owning_logs():
            _handle_log_message(missing, PROJECTM_LOG_LEVEL_WARN)
        drain_projectm_log_notifications(
            layers,
            layer_z_order=["layer_1"],
            on_notification=notify,
            log_notify_tracker=tracker,
        )

    warn_and_drain()
    warn_and_drain()
    assert notify.call_count == 1

    pm.note_preset_changed()
    warn_and_drain()
    assert notify.call_count == 2
    notify.assert_called_with("Visualizer 1: Missing texture: worms")


def _line(text: str) -> ProjectMLogLine:
    return ProjectMLogLine(PROJECTM_LOG_LEVEL_ERROR, text)


def test_log_toasts_summarise_a_shader_failure_on_one_line() -> None:
    glsl = (
        "[Shader] Error compiling fragment shader: 0:110(35): warning: `samples' used "
        "uninitialized\n0:135(2): error: array index must be < 5\n"
        "0:135(15): error: type error in array constructor\n"
    )
    toasts = log_toasts(
        (_line(glsl), _line("[PerPixelMesh] Error compiling warp shader code."))
    )
    assert toasts == ["Shader error in warp: array index must be < 5"]


def test_log_toasts_list_missing_textures_once() -> None:
    def texture(name: str) -> ProjectMLogLine:
        return _line(f'[TextureManager] Failed to find requested texture "{name}"')

    assert log_toasts((texture("worms"),)) == ["Missing texture: worms"]
    assert log_toasts((texture("worms"), texture("clouds2"), texture("worms"))) == [
        "Missing textures: worms, clouds2"
    ]


def test_log_toasts_keep_only_the_first_line_of_other_messages() -> None:
    assert log_toasts((_line("[PerFrameContext] syntax error\n  at line 3"),)) == [
        f"{PROJECTM_LOG_NOTIFICATION_PREFIX}[PerFrameContext] syntax error"
    ]
