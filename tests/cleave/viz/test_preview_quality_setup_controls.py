"""First-run preview quality offer on a computer with no graphics card."""

from __future__ import annotations

from collections.abc import Iterator
from unittest.mock import MagicMock, patch

import pygame
import pytest

from cleave.config_schema.first_run import FirstRunState
from cleave.viz.modal import ModalHost
from cleave.viz.preview_quality_setup_controls import (
    KEEP_DEFAULT_QUALITY_LABEL,
    PREVIEW_QUALITY_SETUP_TITLE,
    USE_SOFTWARE_QUALITY_LABEL,
    PreviewQualitySetupFlow,
)
from tests.support.viz import keydown, make_controls


@pytest.fixture(autouse=True)
def persist() -> Iterator[MagicMock]:
    module = "cleave.viz.preview_quality_setup_controls"
    with (
        patch(
            f"{module}.saved_first_run_state",
            return_value=FirstRunState(welcome_done=True),
        ),
        patch(f"{module}.persist_first_run_state") as mock,
    ):
        yield mock


def _make(*, busy: bool = False) -> tuple[PreviewQualitySetupFlow, ModalHost, list[str], list[bool]]:
    host = ModalHost()
    applied: list[str] = []
    busy_flag = [busy]
    flow = PreviewQualitySetupFlow(
        host,
        set_quality=lambda: applied.append("performance"),
        busy=lambda: busy_flag[0],
    )
    return flow, host, applied, busy_flag


def _detected() -> FirstRunState:
    return FirstRunState(welcome_done=True, preview_quality_detected=True)


def test_offer_asks_and_starts_on_use_performance() -> None:
    flow, host, applied, _busy = _make()
    flow.request()
    flow.tick()
    view = host.view_state()
    assert view is not None
    assert view.message == PREVIEW_QUALITY_SETUP_TITLE
    assert view.options == (KEEP_DEFAULT_QUALITY_LABEL, USE_SOFTWARE_QUALITY_LABEL)
    assert view.focus_index == 1
    assert "View > Preview quality" in (view.body or "")
    assert applied == []
    assert not flow.pending


def test_offer_waits_for_an_open_dialog_or_a_busy_editor() -> None:
    flow, host, _applied, busy = _make(busy=True)
    flow.request()
    flow.tick()
    assert host.view_state() is None
    assert flow.pending
    busy[0] = False
    host.prompt_notice("Something else")
    flow.tick()
    assert host.view_state().message == "Something else"
    host.dismiss()
    flow.tick()
    assert host.view_state().message == PREVIEW_QUALITY_SETUP_TITLE


def test_enter_opts_in_and_marks_done(persist: MagicMock) -> None:
    flow, host, applied, _busy = _make()
    flow.request()
    flow.tick()
    host.handle_keydown(keydown(pygame.K_RETURN))
    assert applied == ["performance"]
    assert host.view_state() is None
    assert persist.call_args.args[0] == _detected()


def test_keep_leaves_the_quality_and_marks_done(persist: MagicMock) -> None:
    flow, host, applied, _busy = _make()
    flow.request()
    flow.tick()
    host.handle_keydown(keydown(pygame.K_LEFT))
    host.handle_keydown(keydown(pygame.K_RETURN))
    assert applied == []
    assert persist.call_args.args[0] == _detected()


def test_escape_leaves_the_quality_and_marks_done(persist: MagicMock) -> None:
    flow, host, applied, _busy = _make()
    flow.request()
    flow.tick()
    host.handle_keydown(keydown(pygame.K_ESCAPE))
    assert applied == []
    assert host.view_state() is None
    assert persist.call_args.args[0] == _detected()


def test_controls_opt_in_sets_performance_and_resizes_layers() -> None:
    controls = make_controls(("layer_1",))
    with patch.object(controls.layer_lifecycle, "apply_preview_resolutions") as apply:
        controls.preview_quality_setup.request()
        controls.preview_quality_setup.tick()
        controls._modal_host.handle_keydown(keydown(pygame.K_RETURN))
    assert controls.cfg.editor.preview_quality == "performance"
    apply.assert_called_once_with()
