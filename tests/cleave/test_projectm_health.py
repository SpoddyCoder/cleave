"""Tests for cleave.projectm_health live failure draining."""

from __future__ import annotations

import time
from unittest.mock import MagicMock

from cleave.projectm import PresetLoadFailure, ProjectM
from cleave.projectm_health import (
    PRESET_FAILURE_REPEAT_SEC,
    PresetFailureNotifyTracker,
    drain_stem_layers_preset_failures,
    failure_reason,
)
from cleave.viz.layer import StemLayer


def _layer_with_failures(*failures: PresetLoadFailure) -> StemLayer:
    pm = ProjectM.__new__(ProjectM)
    pm.drain_preset_failures = MagicMock(return_value=list(failures))
    return StemLayer(
        slot="layer_1",
        pm=pm,
        fbo=MagicMock(),
        playlist=MagicMock(),
    )


def test_drain_toasts_each_failure_and_holds_back_a_repeat() -> None:
    tracker = PresetFailureNotifyTracker()
    message = '[PerFrameContext] Could not compile per-frame code: syntax error.'
    layer = _layer_with_failures(PresetLoadFailure(filename="/tmp/a.milk", message=message))
    notify = MagicMock()

    def drain() -> None:
        drain_stem_layers_preset_failures(
            [layer],
            layer_z_order=("layer_1",),
            on_notification=notify,
            failure_notify_tracker=tracker,
        )

    expected = "Visualizer 1: Failed to load a.milk: Could not compile per-frame code: syntax error"
    drain()
    notify.assert_called_once_with(expected)

    notify.reset_mock()
    drain()
    notify.assert_not_called()

    # A different preset is toasted at once.
    other = PresetLoadFailure(filename="/tmp/b.milk", message="[MilkdropPreset] bad")
    layer.pm.drain_preset_failures = MagicMock(return_value=[other])
    drain()
    notify.assert_called_once_with("Visualizer 1: Failed to load b.milk: bad")

    notify.reset_mock()
    layer.pm.drain_preset_failures = MagicMock(
        return_value=[PresetLoadFailure(filename="/tmp/a.milk", message=message)]
    )
    tracker.last_notify["layer_1"] = ("/tmp/a.milk", time.monotonic() - PRESET_FAILURE_REPEAT_SEC - 1)
    drain()
    notify.assert_called_once_with(expected)


def test_failure_reason_names_the_file_not_its_path() -> None:
    assert failure_reason(
        '[MilkdropPreset] Could not parse preset file "/p/x.milk".', "/p/x.milk"
    ) == 'Could not parse preset file "x.milk"'


def test_drain_notifies_exhausted_rotation() -> None:
    layer = _layer_with_failures(
        PresetLoadFailure(
            filename="/tmp/bad.milk",
            message="exhausted",
            exhausted=True,
        )
    )
    notify = MagicMock()
    drain_stem_layers_preset_failures(
        [layer],
        layer_z_order=("layer_1",),
        on_notification=notify,
    )
    notify.assert_called_once_with("Visualizer 1: No presets in switching list")


def test_a_borrowed_layer_is_not_named_in_its_failure() -> None:
    layer = _layer_with_failures(PresetLoadFailure(filename="/tmp/a.milk", message="bad"))
    notify = MagicMock()
    drain_stem_layers_preset_failures(
        [layer],
        layer_z_order=("layer_1",),
        on_notification=notify,
        unnamed_slot="layer_1",
    )
    notify.assert_called_once_with("Failed to load a.milk: bad")
