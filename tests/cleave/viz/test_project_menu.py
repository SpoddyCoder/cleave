"""Project > Settings page (resolution, render, audio gain) and the Render dialog."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pygame
import pytest

# Load the submodule so patch() targets it, not the package's lazy render().
import cleave.viz.render  # noqa: F401
from cleave.config_schema.editor import (
    DEFAULT_FULL_MIX_AUDIO_GAIN,
    DEFAULT_STEM_AUDIO_GAIN,
)
from cleave.config_schema.project_render import DEFAULT_RENDER_FPS
from cleave.config_schema.project_resolution import (
    DEFAULT_RESOLUTION_HEIGHT,
    DEFAULT_RESOLUTION_WIDTH,
)
from cleave.viz.commands import command_by_id
from cleave.viz.modal import ModalKind, ModalLabeledLine
from cleave.viz.project_render_job import RenderJobStatus
from cleave.viz.row_kinds import RowAffordance, RowDescriptor, RowKind
from cleave.viz.row_spec import format_row_value, row_spec
from cleave.viz.tuning_view_state import view_state_structure_signature
from tests.support.viz import (
    choose_modal_option,
    keydown,
    make_controls,
    press_main_row,
)


def test_structure_signature_stable_for_render_quality_and_range() -> None:
    controls = make_controls(("layer_1",))
    session = controls.session
    config_save = controls._config_save
    sig_before = view_state_structure_signature(
        session, config_save)
    session.project.render.quality = "high"
    session.project.render.start_sec = 10
    session.project.render.end_sec = 20
    session.project.resolution.width = 1280
    session.project.resolution.height = 720
    session.project.render.fps = 24
    sig_after = view_state_structure_signature(
        session, config_save)
    assert sig_before == sig_after


def test_project_menu_has_no_compositor_page() -> None:
    from cleave.viz.config_pages import CONFIG_PAGES

    assert "project.compositor" not in {page.id for page in CONFIG_PAGES}


@pytest.mark.parametrize(
    ("kind", "attr", "default"),
    [
        (RowKind.PROJECT_AUDIO_GAIN_FULL_MIX, "full_mix_audio_gain", DEFAULT_FULL_MIX_AUDIO_GAIN),
        (RowKind.PROJECT_AUDIO_GAIN_STEMS, "stem_audio_gain", DEFAULT_STEM_AUDIO_GAIN),
    ],
)
def test_default_audio_gain_keyboard_steps(kind, attr, default) -> None:
    controls = make_controls(("layer_1",))
    project = controls.session.project
    controls.focus_descriptor = RowDescriptor(kind)
    press_main_row(controls, keydown(pygame.K_RIGHT))
    assert getattr(project, attr) == pytest.approx(default + 0.1)
    press_main_row(controls, keydown(pygame.K_PAGEUP))
    assert getattr(project, attr) == pytest.approx(default + 0.6)
    press_main_row(controls, keydown(pygame.K_LEFT))
    assert getattr(project, attr) == pytest.approx(default + 0.5)
    press_main_row(controls, keydown(pygame.K_PAGEDOWN))
    assert getattr(project, attr) == pytest.approx(default)


def test_default_audio_gains_for_mix_and_stems() -> None:
    assert DEFAULT_FULL_MIX_AUDIO_GAIN == 1.0
    assert DEFAULT_STEM_AUDIO_GAIN == 1.5


def test_layer_on_old_default_follows_a_new_default() -> None:
    controls = make_controls(("layer_1", "layer_2"))
    project = controls.session.project
    mix, stem = controls.session.layers["layer_1"], controls.session.layers["layer_2"]
    mix.stem, mix.audio_gain = "full_mix", project.full_mix_audio_gain
    stem.stem, stem.audio_gain = "drums", 3.0
    controls.project.set_full_mix_audio_gain(1.5)
    controls.project.set_stem_audio_gain(2.5)
    assert mix.audio_gain == 1.5
    assert stem.audio_gain == 3.0


def test_project_menu_lists_only_settings() -> None:
    from cleave.viz.config_pages import CONFIG_PAGES

    assert [p.id for p in CONFIG_PAGES if p.menu == "Project"] == ["project.settings"]


def test_resolution_rows_show_defaults() -> None:
    view = make_controls(("layer_1",)).build_view_state(paused=False)
    assert format_row_value(
        view, RowDescriptor(RowKind.PROJECT_RESOLUTION_WIDTH)
    ) == str(DEFAULT_RESOLUTION_WIDTH)
    assert format_row_value(
        view, RowDescriptor(RowKind.PROJECT_RESOLUTION_HEIGHT)
    ) == str(DEFAULT_RESOLUTION_HEIGHT)
    assert row_spec(RowKind.PROJECT_RESOLUTION_HEADER).panel_label == "Resolution"


def test_render_rows_show_project_settings() -> None:
    controls = make_controls(("layer_1",))
    controls.session.project.render.fps = 30
    controls.session.project.render.quality = "high"
    view = controls.build_view_state(paused=False)
    assert format_row_value(view, RowDescriptor(RowKind.PROJECT_RENDER_FPS)) == "30"
    assert format_row_value(view, RowDescriptor(RowKind.PROJECT_RENDER_QUALITY)) == "high"
    assert row_spec(RowKind.PROJECT_RENDER_HEADER).panel_label == "Render"


def test_render_fps_and_quality_keyboard_steps() -> None:
    controls = make_controls(("layer_1",))
    render = controls.session.project.render

    controls.focus_descriptor = RowDescriptor(RowKind.PROJECT_RENDER_FPS)
    press_main_row(controls, keydown(pygame.K_RIGHT))
    assert render.fps == DEFAULT_RENDER_FPS + 1
    press_main_row(controls, keydown(pygame.K_PAGEDOWN))
    assert render.fps == DEFAULT_RENDER_FPS - 4

    controls.focus_descriptor = RowDescriptor(RowKind.PROJECT_RENDER_QUALITY)
    press_main_row(controls, keydown(pygame.K_RIGHT))
    assert render.quality == "high"
    press_main_row(controls, keydown(pygame.K_RIGHT))
    assert render.quality == "high"
    press_main_row(controls, keydown(pygame.K_LEFT))
    assert render.quality == "normal"


def test_width_height_keyboard_steps() -> None:
    controls = make_controls(("layer_1",))
    resolution = controls.session.project.resolution

    controls.focus_descriptor = RowDescriptor(RowKind.PROJECT_RESOLUTION_WIDTH)
    press_main_row(controls, keydown(pygame.K_RIGHT))
    assert resolution.width == DEFAULT_RESOLUTION_WIDTH + 10
    press_main_row(controls, keydown(pygame.K_PAGEUP))
    assert resolution.width == DEFAULT_RESOLUTION_WIDTH + 110

    controls.focus_descriptor = RowDescriptor(RowKind.PROJECT_RESOLUTION_HEIGHT)
    press_main_row(controls, keydown(pygame.K_LEFT))
    assert resolution.height == DEFAULT_RESOLUTION_HEIGHT - 10
    press_main_row(controls, keydown(pygame.K_PAGEDOWN))
    assert resolution.height == DEFAULT_RESOLUTION_HEIGHT - 110


class _ScriptedRenderJob:
    def __init__(self) -> None:
        self.fraction = 0.0
        self.aborted = False
        self._done = False
        self._ok = True
        self._error: str | None = None
        self.spec = None

    def poll(self) -> RenderJobStatus:
        return RenderJobStatus(
            done=self._done,
            ok=self._ok,
            fraction=self.fraction,
            error=self._error,
        )

    def finish(self, *, ok: bool = True, error: str | None = None) -> None:
        self._done = True
        self._ok = ok
        self.fraction = 1.0 if ok else self.fraction
        self._error = error

    def abort(self) -> None:
        self.aborted = True
        self.finish(ok=False, error="aborted")


def _prompt_project_render(controls) -> None:
    command_by_id("project.render").run(controls)


def _wire_fake_job(controls, tmp_path: Path, job: _ScriptedRenderJob) -> Path:
    snap = tmp_path / "snap.yaml"
    snap.write_text("editor: {}\n")

    def start_job(spec) -> _ScriptedRenderJob:
        job.spec = spec
        return job

    controls.project_render._start_job = start_job
    controls.project_render._write_snapshot = lambda: snap
    return snap


def _form_row(controls, label: str) -> tuple[int, object]:
    modal_view = controls.modal_host.view_state()
    assert modal_view is not None
    for index, row in enumerate(modal_view.form_rows):
        if row.label == label:
            return index, row
    raise AssertionError(f"no form field {label!r}")


def _form_value(controls, label: str) -> str:
    _index, row = _form_row(controls, label)
    return row.options[row.value]


def _focus_form_row(controls, label: str) -> None:
    index, _row = _form_row(controls, label)
    controls.modal_host.focus_form_row(index)


def test_render_dialog_starts_from_project_settings() -> None:
    controls = make_controls(("layer_1",), duration_sec=60.0)
    controls.session.project.render.fps = 30
    controls.session.project.render.quality = "high"
    controls.session.project.render.start_sec = 5
    controls.session.project.render.end_sec = 20
    _prompt_project_render(controls)
    modal_view = controls.modal_host.view_state()
    assert modal_view is not None
    assert modal_view.kind == ModalKind.FORM
    assert modal_view.message == "Render project"
    assert modal_view.options == ("Render", "Cancel")
    assert modal_view.body == (
        f"{DEFAULT_RESOLUTION_WIDTH} x {DEFAULT_RESOLUTION_HEIGHT}, "
        "from Project > Resolution."
    )
    assert [row.label for row in modal_view.form_rows] == [
        "fps",
        "quality",
        "format",
        "start",
        "end",
    ]
    assert [row.stepper for row in modal_view.form_rows] == [
        True,
        False,
        False,
        True,
        True,
    ]
    assert _form_value(controls, "fps") == "30"
    assert _form_value(controls, "quality") == "high"
    assert _form_value(controls, "start") == "5s"
    assert _form_value(controls, "end") == "20s"


def test_render_dialog_info_names_the_draft_output(tmp_path: Path) -> None:
    controls = make_controls(("layer_1",), project_dir=tmp_path, duration_sec=60.0)
    _prompt_project_render(controls)
    assert controls.modal_host.view_state().form_info == "Saves to renders/render.mp4"
    _focus_form_row(controls, "start")
    controls.handle_modal_keydown(keydown(pygame.K_PAGEUP))
    assert controls.modal_host.view_state().form_info == "Saves to renders/render_10-60s.mp4"


def test_render_dialog_steps_fps_and_range() -> None:
    controls = make_controls(("layer_1",), duration_sec=60.0)
    _prompt_project_render(controls)
    _focus_form_row(controls, "fps")
    controls.handle_modal_keydown(keydown(pygame.K_RIGHT))
    assert _form_value(controls, "fps") == str(DEFAULT_RENDER_FPS + 1)
    controls.handle_modal_keydown(keydown(pygame.K_PAGEDOWN))
    assert _form_value(controls, "fps") == str(DEFAULT_RENDER_FPS - 4)
    _focus_form_row(controls, "end")
    controls.handle_modal_keydown(keydown(pygame.K_LEFT))
    assert _form_value(controls, "end") == "59s"
    controls.handle_modal_keydown(keydown(pygame.K_RIGHT))
    controls.handle_modal_keydown(keydown(pygame.K_RIGHT))
    assert _form_value(controls, "end") == "60s"


def test_render_dialog_keeps_start_before_end() -> None:
    controls = make_controls(("layer_1",), duration_sec=60.0)
    controls.session.project.render.start_sec = 10
    controls.session.project.render.end_sec = 15
    _prompt_project_render(controls)
    _focus_form_row(controls, "start")
    controls.handle_modal_keydown(keydown(pygame.K_PAGEUP))
    assert _form_value(controls, "start") == "20s"
    assert _form_value(controls, "end") == "21s"
    _focus_form_row(controls, "end")
    for _ in range(25):
        controls.handle_modal_keydown(keydown(pygame.K_LEFT))
    assert _form_value(controls, "end") == "1s"
    assert _form_value(controls, "start") == "0s"


def test_render_dialog_cancel_leaves_session_untouched() -> None:
    controls = make_controls(("layer_1",), duration_sec=60.0)
    render = controls.session.project.render
    _prompt_project_render(controls)
    _focus_form_row(controls, "fps")
    controls.handle_modal_keydown(keydown(pygame.K_PAGEUP))
    _focus_form_row(controls, "quality")
    controls.handle_modal_keydown(keydown(pygame.K_RIGHT))
    choose_modal_option(controls, "Cancel")
    assert render.fps == DEFAULT_RENDER_FPS
    assert render.quality == "normal"
    assert not controls.config_dirty


@patch("cleave.viz.render.validate_render_project")
def test_render_dialog_overrides_settings_for_one_render(
    mock_validate, tmp_path: Path
) -> None:
    mock_validate.return_value = tmp_path
    controls = make_controls(("layer_1",), project_dir=tmp_path, duration_sec=60.0)
    job = _ScriptedRenderJob()
    _wire_fake_job(controls, tmp_path, job)
    render = controls.session.project.render
    _prompt_project_render(controls)
    _focus_form_row(controls, "fps")
    controls.handle_modal_keydown(keydown(pygame.K_PAGEUP))
    _focus_form_row(controls, "quality")
    controls.handle_modal_keydown(keydown(pygame.K_RIGHT))
    _focus_form_row(controls, "start")
    controls.handle_modal_keydown(keydown(pygame.K_PAGEUP))
    choose_modal_option(controls, "Render")
    assert render.fps == DEFAULT_RENDER_FPS
    assert render.quality == "normal"
    assert render.start_sec == 10
    assert render.end_sec is None
    assert not controls.config_dirty
    assert job.spec is not None
    assert job.spec.fps == DEFAULT_RENDER_FPS + 5
    assert job.spec.quality == "high"
    assert job.spec.start_sec == 10
    assert job.spec.end_sec == 60
    assert job.spec.output_path == tmp_path / "renders" / "render_10-60s.mp4"


def test_render_action_cancel_does_not_start_job(tmp_path: Path) -> None:
    controls = make_controls(("layer_1",), project_dir=tmp_path)
    job = _ScriptedRenderJob()
    _wire_fake_job(controls, tmp_path, job)
    _prompt_project_render(controls)
    choose_modal_option(controls, "Cancel")
    assert controls.modal_host.view_state() is None
    assert job.spec is None
    assert not controls.project_render.busy


@patch("cleave.viz.render.validate_render_project")
def test_render_confirm_shows_progress_then_success(
    mock_validate, tmp_path: Path
) -> None:
    mock_validate.return_value = tmp_path
    controls = make_controls(
        ("layer_1",), project_dir=tmp_path, duration_sec=60.0
    )
    job = _ScriptedRenderJob()
    _wire_fake_job(controls, tmp_path, job)
    _prompt_project_render(controls)
    assert not controls.playback.paused
    choose_modal_option(controls, "Render")
    assert controls.playback.paused is True
    assert controls.project_render.busy is True
    modal_view = controls.modal_host.view_state()
    assert modal_view is not None
    assert modal_view.kind == ModalKind.PROGRESS
    assert modal_view.message == "Render project"
    assert modal_view.body == "Rendering…"
    assert modal_view.options == ()
    assert modal_view.progress_fraction == 0.0
    assert modal_view.labeled_lines == (
        ModalLabeledLine("output", "renders/render.mp4"),
        ModalLabeledLine("width", str(DEFAULT_RESOLUTION_WIDTH)),
        ModalLabeledLine("height", str(DEFAULT_RESOLUTION_HEIGHT)),
        ModalLabeledLine("fps", str(DEFAULT_RENDER_FPS)),
        ModalLabeledLine("quality", "normal"),
        ModalLabeledLine("format", "SDR (H.264)"),
        ModalLabeledLine("start", "0s"),
        ModalLabeledLine("end", "60s"),
    )
    assert job.spec is not None
    assert job.spec.output_path == tmp_path / "renders" / "render.mp4"
    assert job.spec.start_sec == 0
    assert job.spec.end_sec == 60
    assert job.spec.width == DEFAULT_RESOLUTION_WIDTH
    assert job.spec.height == DEFAULT_RESOLUTION_HEIGHT
    assert job.spec.fps == DEFAULT_RENDER_FPS

    controls.handle_modal_keydown(keydown(pygame.K_ESCAPE))
    assert controls.modal_host.view_state() is not None
    assert controls.modal_host.view_state().kind == ModalKind.PROGRESS

    job.fraction = 0.5
    controls.tick(0.016)
    assert controls.modal_host.view_state().progress_fraction == 0.5

    job.finish()
    controls.tick(0.016)
    assert controls.project_render.busy is False
    done = controls.modal_host.view_state()
    assert done is not None
    assert done.kind == ModalKind.CONFIRM
    assert done.message == "Render complete"
    assert done.options == ("OK",)
    assert done.labeled_lines == (
        ModalLabeledLine("output", "renders/render.mp4"),
        ModalLabeledLine("format", "SDR (H.264)"),
    )
    assert controls.playback.paused is True
    choose_modal_option(controls, "OK")
    assert controls.modal_host.view_state() is None
    assert controls.playback.paused is False


_ALL_FORMATS = ("sdr", "sdr10", "hdr10", "hlg", "prores")


def _offer_all_formats(controls) -> None:
    controls.project_render._offered_formats = lambda: _ALL_FORMATS


def test_render_dialog_lists_only_offered_formats() -> None:
    controls = make_controls(("layer_1",), duration_sec=60.0)
    controls.project_render._offered_formats = lambda: ("sdr", "prores")
    controls.session.project.render.format = "hdr10"
    _prompt_project_render(controls)
    _index, row = _form_row(controls, "format")
    assert row.options == ("SDR (H.264)", "ProRes 422 HQ")
    # A saved format this machine cannot render opens on the first offered.
    assert _form_value(controls, "format") == "SDR (H.264)"


def test_render_dialog_shows_hdr_levels_only_for_hdr_formats(tmp_path: Path) -> None:
    controls = make_controls(("layer_1",), project_dir=tmp_path, duration_sec=60.0)
    _offer_all_formats(controls)
    controls.session.project.render.hdr_peak_nits = 1050
    _prompt_project_render(controls)
    labels = [row.label for row in controls.modal_host.view_state().form_rows]
    assert "peak brightness" not in labels
    _focus_form_row(controls, "format")
    controls.handle_modal_keydown(keydown(pygame.K_RIGHT))
    controls.handle_modal_keydown(keydown(pygame.K_RIGHT))
    assert _form_value(controls, "format") == "HDR10 (HEVC)"
    assert _form_value(controls, "peak brightness") == "1050 nits"
    assert _form_value(controls, "SDR white") == "203 nits"
    _focus_form_row(controls, "peak brightness")
    controls.handle_modal_keydown(keydown(pygame.K_RIGHT))
    assert _form_value(controls, "peak brightness") == "1100 nits"
    assert controls.modal_host.view_state().form_info == "Saves to renders/render.mp4"


def test_render_dialog_prores_saves_a_mov(tmp_path: Path) -> None:
    controls = make_controls(("layer_1",), project_dir=tmp_path, duration_sec=60.0)
    _offer_all_formats(controls)
    controls.session.project.render.format = "prores"
    _prompt_project_render(controls)
    assert controls.modal_host.view_state().form_info == "Saves to renders/render.mov"


@patch("cleave.viz.render.validate_render_project")
def test_render_confirm_sends_format_and_hdr_levels(
    mock_validate, tmp_path: Path
) -> None:
    mock_validate.return_value = tmp_path
    controls = make_controls(("layer_1",), project_dir=tmp_path, duration_sec=60.0)
    _offer_all_formats(controls)
    render = controls.session.project.render
    render.format = "hlg"
    render.hdr_peak_nits = 1600
    render.sdr_white_nits = 250
    job = _ScriptedRenderJob()
    _wire_fake_job(controls, tmp_path, job)
    _prompt_project_render(controls)
    choose_modal_option(controls, "Render")
    assert job.spec is not None
    assert job.spec.render_format == "hlg"
    assert job.spec.hdr_peak_nits == 1600
    assert job.spec.sdr_white_nits == 250
    lines = controls.modal_host.view_state().labeled_lines
    assert ModalLabeledLine("format", "HLG (HEVC)") in lines
    assert ModalLabeledLine("peak", "1600 nits") in lines
    assert ModalLabeledLine("SDR white", "250 nits") in lines


def test_render_format_row_steps_through_offered_formats() -> None:
    controls = make_controls(("layer_1",))
    controls.project._offered_formats = lambda: ("sdr", "hlg", "prores")
    controls.focus_descriptor = RowDescriptor(RowKind.PROJECT_RENDER_FORMAT)
    press_main_row(controls, keydown(pygame.K_RIGHT))
    assert controls.session.project.render.format == "hlg"
    press_main_row(controls, keydown(pygame.K_RIGHT))
    press_main_row(controls, keydown(pygame.K_RIGHT))
    assert controls.session.project.render.format == "prores"


def test_render_hdr_rows_show_only_for_hdr_formats() -> None:
    from cleave.viz.focus_nav import MainFocus
    from cleave.viz.inspector import build_inspector_rows
    from cleave.viz.tuning_view_state import ProjectBlock, TuningViewState

    def kinds(render_format: str) -> list[RowKind]:
        state = TuningViewState(
            layer_z_order=(),
            tracks={},
            paused=False,
            position_sec=0.0,
            focus_cursor=MainFocus(RowDescriptor(RowKind.OVERLAYS_HEADER)),
            move_mode_slot=None,
            project=ProjectBlock(format=render_format),  # type: ignore[arg-type]
        )
        return [
            row.descriptor.kind
            for row in build_inspector_rows(state, "project.settings")
            if row.descriptor is not None
        ]

    assert RowKind.PROJECT_RENDER_HDR_PEAK_NITS not in kinds("sdr10")
    found = kinds("hdr10")
    format_at = found.index(RowKind.PROJECT_RENDER_FORMAT)
    assert found[format_at + 1 : format_at + 3] == [
        RowKind.PROJECT_RENDER_HDR_PEAK_NITS,
        RowKind.PROJECT_RENDER_SDR_WHITE_NITS,
    ]


def test_render_hdr_rows_step_and_clamp() -> None:
    controls = make_controls(("layer_1",))
    render = controls.session.project.render
    render.format = "hdr10"
    controls.project.adjust_hdr_peak_nits(forward=True, large=True)
    assert render.hdr_peak_nits == 1500
    controls.project.set_hdr_peak_nits(10)
    assert render.hdr_peak_nits == 400
    controls.project.adjust_sdr_white_nits(forward=False, large=False)
    assert render.sdr_white_nits == 202
    controls.project.set_sdr_white_nits(1000)
    assert render.sdr_white_nits == 300


@patch("cleave.viz.render.validate_render_project")
def test_render_confirm_failure_shows_error_modal(
    mock_validate, tmp_path: Path
) -> None:
    mock_validate.return_value = tmp_path
    controls = make_controls(("layer_1",), project_dir=tmp_path)
    job = _ScriptedRenderJob()
    _wire_fake_job(controls, tmp_path, job)
    _prompt_project_render(controls)
    choose_modal_option(controls, "Render")
    job.finish(ok=False, error="ffmpeg exited with status 1")
    controls.tick(0.016)
    view = controls.modal_host.view_state()
    assert view is not None
    assert view.kind == ModalKind.CONFIRM
    assert view.message == "Render failed"
    assert view.labeled_lines == (
        ModalLabeledLine("error", "ffmpeg exited with status 1"),
    )



def test_layer_stem_change_moves_a_default_gain_and_keeps_a_set_one() -> None:
    from cleave.viz.session import ProjectRuntime, set_layer_stem

    controls = make_controls(("layer_1",))
    layer = controls.session.layers["layer_1"]
    project = ProjectRuntime()
    layer.stem, layer.audio_gain = "full_mix", project.full_mix_audio_gain
    assert set_layer_stem(project, layer, "drums")
    assert layer.audio_gain == project.stem_audio_gain
    layer.audio_gain = 3.0
    assert not set_layer_stem(project, layer, "full_mix")
    assert (layer.stem, layer.audio_gain) == ("full_mix", 3.0)
