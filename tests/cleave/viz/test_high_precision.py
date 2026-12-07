"""High precision rendering: the Settings > Dev Tools row, live format, and notice."""

from __future__ import annotations

from unittest.mock import MagicMock

import pygame
import pytest

import cleave.gl_color_format as gl_color_format
from cleave.config_schema.editor import DEFAULT_HIGH_PRECISION_RENDERING
from cleave.gl_color_format import (
    NO_RGBA16F_REASON,
    RGBA8,
    RGBA16F,
    SOFTWARE_RENDERER_REASON,
    HighPrecisionSupport,
)
from cleave.user_config import saved_first_run_state
from cleave.viz.high_precision_notice import (
    high_precision_fallback_notice,
    mark_high_precision_fallback_noticed,
)
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_spec import format_row_value
from tests.support.viz import keydown, make_controls, press_main_row

ROW = RowDescriptor(RowKind.SETTINGS_DEV_TOOLS_HIGH_PRECISION)


@pytest.fixture
def supported(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gl_color_format, "_support", HighPrecisionSupport(True))


@pytest.fixture
def unsupported(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        gl_color_format,
        "_support",
        HighPrecisionSupport(False, SOFTWARE_RENDERER_REASON),
    )


def _with_gl_mocks(controls) -> tuple[MagicMock, MagicMock, MagicMock]:
    compositor, post_process, masked = MagicMock(), MagicMock(), MagicMock()
    controls._compositor = compositor
    controls._post_process = post_process
    controls._masked_compositor = masked
    return compositor, post_process, masked


def test_default_is_auto() -> None:
    assert DEFAULT_HIGH_PRECISION_RENDERING == "auto"


def test_row_shows_auto_on_capable_hardware(supported: None) -> None:
    controls = make_controls(("layer_1",))
    view = controls.build_view_state(paused=False)
    assert format_row_value(view, ROW) == "auto"


def test_row_marks_auto_8bit_on_fallback(unsupported: None) -> None:
    controls = make_controls(("layer_1",))
    view = controls.build_view_state(paused=False)
    assert format_row_value(view, ROW) == "auto (8-bit)"


def test_row_steps_and_reformats_every_buffer_at_once(supported: None) -> None:
    controls = make_controls(("layer_1",))
    compositor, post_process, masked = _with_gl_mocks(controls)
    controls.focus_descriptor = ROW

    press_main_row(controls, keydown(pygame.K_LEFT))
    assert controls.cfg.editor.high_precision_rendering == "off"
    for target in (compositor, post_process, masked):
        target.set_color_format.assert_called_once_with(RGBA8)

    press_main_row(controls, keydown(pygame.K_LEFT))
    assert controls.cfg.editor.high_precision_rendering == "off"
    compositor.set_color_format.assert_called_once_with(RGBA8)

    press_main_row(controls, keydown(pygame.K_RIGHT))
    assert controls.cfg.editor.high_precision_rendering == "auto"
    for target in (compositor, post_process, masked):
        target.set_color_format.assert_called_with(RGBA16F)


def test_layout_and_editor_mode_leave_the_format_alone(supported: None) -> None:
    controls = make_controls(("layer_1",))
    compositor, post_process, _masked = _with_gl_mocks(controls)
    controls.session.layout.mode = "split"
    controls.tick(0.0)
    controls.session.layout.washout_guards = False
    controls.session.layout.mode = "stack"
    controls.tick(0.0)
    controls.session.settings.editor_mode = "preset_curation"
    controls._on_editor_mode_changed()
    compositor.set_color_format.assert_not_called()
    post_process.set_color_format.assert_not_called()


def test_fallback_notice_only_for_auto_without_support() -> None:
    fallback = HighPrecisionSupport(False, NO_RGBA16F_REASON)
    text = high_precision_fallback_notice("auto", fallback, noticed=False)
    assert text is not None
    assert NO_RGBA16F_REASON in text
    assert "Settings > Dev Tools" in text
    assert high_precision_fallback_notice("auto", fallback, noticed=True) is None
    assert high_precision_fallback_notice("off", fallback, noticed=False) is None
    assert (
        high_precision_fallback_notice("auto", HighPrecisionSupport(True), noticed=False)
        is None
    )


def test_mark_fallback_noticed_persists() -> None:
    assert saved_first_run_state().high_precision_fallback_noticed is False
    mark_high_precision_fallback_noticed()
    assert saved_first_run_state().high_precision_fallback_noticed is True
