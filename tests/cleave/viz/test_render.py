"""Tests for cleave.viz.render offline video pipeline."""

from __future__ import annotations

import importlib
import math
import sys
from dataclasses import replace
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from cleave.config import VIZ_CONFIG_FILENAME, RenderConfig, load_config
from cleave.preset_playlist import PresetPlaylist
from cleave.timeline import SlotCue, TimelineLane, canonicalize
from cleave.viz.layer_visibility import effective_layer_enabled
from cleave.viz.session import (
    LayerRuntime,
    PostFxRuntime,
    TimelineRuntime,
    TuningSession,
    default_overlays_runtime,
    session_from_cfg,
)
from tests.support.config import (
    TEST_LAYER_STEMS,
    default_post_fx_runtime,
    post_fx_runtime_all_off,
    write_minimal_config,
)
from cleave.paths import repo_root
from cleave.config_schema.layers import DEFAULT_LAYER_SLOTS
from cleave.config_schema.project_resolution import (
    DEFAULT_RESOLUTION_HEIGHT,
    DEFAULT_RESOLUTION_WIDTH,
)
from cleave.stems import FOUR_STEM_NAMES, stems_dir
from cleave.project import (
    ProjectRenderSettings,
    ProjectResolutionSettings,
    write_manifest,
)
from cleave.separate import project_stems_complete
from tests.support.overlay_cards import (
    closing_card_cfg,
    opening_card_cfg,
    overlays_cfg,
)


render_mod = importlib.import_module("cleave.viz.render")
from cleave.viz.frame_finish import resolve_overlay_configs
from cleave.viz.render import (  # noqa: E402
    RenderSegment,
    _default_output_path,
    _is_partial_segment,
    _resolve_segment,
    validate_render_project,
)


@pytest.fixture(autouse=True)
def draw_check():
    """The GPU draw check needs a real GL context; renders here have none."""
    with patch.object(render_mod, "GpuDrawCheck") as cls:
        yield cls.return_value


def _render_frame_bytes(
    width: int = DEFAULT_RESOLUTION_WIDTH, height: int = DEFAULT_RESOLUTION_HEIGHT
) -> bytes:
    return b"\xff" * (width * height * 4)


def _post_fx_runtime(
    *,
    enabled: bool,
    fade_in_end: float,
    fade_out_start: float,
) -> PostFxRuntime:
    base = default_post_fx_runtime() if enabled else post_fx_runtime_all_off()
    return replace(
        base,
        fade=replace(
            base.fade,
            fade_in=replace(base.fade.fade_in, end=fade_in_end),
            fade_out=replace(base.fade.fade_out, start=fade_out_start),
        ),
    )


def _attach_post_fx_session(
    runtime: MagicMock,
    *,
    enabled: bool = False,
    fade_in_end: float = 0.0,
    fade_out_start: float = 0.0,
) -> None:
    runtime.seed.session.post_fx = _post_fx_runtime(
        enabled=enabled,
        fade_in_end=fade_in_end,
        fade_out_start=fade_out_start,
    )


def _playlist(slot: str) -> PresetPlaylist:
    current_dir = Path(f"/tmp/presets/{slot}")
    paths = tuple(current_dir / f"preset-{i}.milk" for i in range(2))
    return PresetPlaylist(current_dir=current_dir, paths=paths, index=0)


def _session_with_enable_cue_at(beat_t: float) -> TuningSession:
    """Timeline on; layer_1 off until a cue at beat_t turns it on."""
    cues = canonicalize(0.0, [SlotCue(t=beat_t, level=1.0)])
    lane = TimelineLane(baseline=0.0, cues=cues)
    return TuningSession(
        layer_z_order=list(DEFAULT_LAYER_SLOTS),
        timeline=TimelineRuntime(
            enabled=True,
            lanes={"layer_1": lane},
        ),
        layers={
            slot: LayerRuntime(
                playlist=_playlist(slot),
                browse_floor=Path(f"/tmp/presets/{slot}"),
                stem=TEST_LAYER_STEMS[slot],
                enabled=True,
            )
            for slot in DEFAULT_LAYER_SLOTS
        },
    )


def _attach_session_from_cfg(
    runtime: MagicMock, cfg, *, playlists: dict | None = None
) -> None:
    runtime.seed.cfg = cfg
    if playlists is None:
        playlists = {name: MagicMock() for name in cfg.layer_z_order}
    runtime.seed.session = session_from_cfg(cfg, playlists)


def _mock_render_runtime(
    *,
    width: int,
    height: int,
    fps: int,
    duration_sec: float,
    output_width: int | None = None,
    output_height: int | None = None,
) -> tuple[MagicMock, MagicMock]:
    seed = MagicMock()
    seed.width = width
    seed.height = height
    seed.duration_sec = duration_sec
    seed.pcm_bank = MagicMock()
    render_w = DEFAULT_RESOLUTION_WIDTH if output_width is None else output_width
    render_h = DEFAULT_RESOLUTION_HEIGHT if output_height is None else output_height
    seed.cfg = MagicMock()
    seed.cfg.resolution_width = render_w
    seed.cfg.resolution_height = render_h
    seed.cfg.render_fps = fps
    seed.cfg.render = RenderConfig()
    seed.session = TuningSession(
        layer_z_order=list(DEFAULT_LAYER_SLOTS),
        overlays=replace(
            default_overlays_runtime(),
            opening_card=replace(
                default_overlays_runtime().opening_card, enabled=False
            ),
            closing_card=replace(
                default_overlays_runtime().closing_card, enabled=False
            ),
        ),
        post_fx=_post_fx_runtime(
            enabled=False, fade_in_end=0.0, fade_out_start=0.0
        ),
    )

    runtime = MagicMock()
    runtime.seed = seed
    runtime.layers = []
    runtime.compositor = MagicMock()
    runtime.post_process = MagicMock()
    return seed, runtime


def _write_stub_stems(project: Path) -> None:
    base = stems_dir(project)
    base.mkdir(parents=True, exist_ok=True)
    for name in FOUR_STEM_NAMES:
        (base / f"{name}.wav").write_bytes(b"wav")


def _setup_render_project(
    tmp_path: Path,
    *,
    render_fps: int = 10,
    resolution_width: int | None = None,
    resolution_height: int | None = None,
) -> Path:
    preset_root = tmp_path / "presets"
    project = tmp_path / "my-track"
    write_minimal_config(project, preset_root)
    _write_stub_stems(project)
    (project / "signals.json").write_text('{"version": 4}')
    mix = project / "my-track.flac"
    mix.write_bytes(b"mix")
    write_manifest(
        project,
        slug="my-track",
        mix_filename="my-track.flac",
        original_path=tmp_path / "source.flac",
        demucs_model="htdemucs",
        resolution=ProjectResolutionSettings(
            width=DEFAULT_RESOLUTION_WIDTH if resolution_width is None else resolution_width,
            height=(
                DEFAULT_RESOLUTION_HEIGHT if resolution_height is None else resolution_height
            ),
        ),
        render=ProjectRenderSettings(fps=render_fps),
    )
    return project


def test_validate_render_project_missing_dir(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="project not found"):
        validate_render_project(tmp_path / "missing")


def test_validate_render_project_missing_manifest(tmp_path: Path) -> None:
    project = tmp_path / "my-track"
    project.mkdir()
    with pytest.raises(FileNotFoundError, match="project.yaml"):
        validate_render_project(project)


def test_validate_render_project_missing_stems(tmp_path: Path) -> None:
    project = tmp_path / "my-track"
    project.mkdir()
    write_manifest(
        project,
        slug="my-track",
        mix_filename="my-track.flac",
        original_path=tmp_path / "source.flac",
        demucs_model="htdemucs",
    )
    with pytest.raises(FileNotFoundError, match="missing stem wavs"):
        validate_render_project(project)


def test_validate_render_project_missing_signals(tmp_path: Path) -> None:
    project = tmp_path / "my-track"
    project.mkdir()
    _write_stub_stems(project)
    write_manifest(
        project,
        slug="my-track",
        mix_filename="my-track.flac",
        original_path=tmp_path / "source.flac",
        demucs_model="htdemucs",
    )
    with pytest.raises(FileNotFoundError, match="signals.json"):
        validate_render_project(project)


def test_validate_render_project_missing_viz_config(tmp_path: Path) -> None:
    project = tmp_path / "my-track"
    project.mkdir()
    _write_stub_stems(project)
    (project / "signals.json").write_text('{"version": 4}')
    mix = project / "my-track.flac"
    mix.write_bytes(b"mix")
    write_manifest(
        project,
        slug="my-track",
        mix_filename="my-track.flac",
        original_path=tmp_path / "source.flac",
        demucs_model="htdemucs",
    )
    with pytest.raises(FileNotFoundError, match=VIZ_CONFIG_FILENAME):
        validate_render_project(project)


def test_validate_render_project_missing_mix(tmp_path: Path) -> None:
    preset_root = tmp_path / "presets"
    project = tmp_path / "my-track"
    write_minimal_config(project, preset_root)
    _write_stub_stems(project)
    (project / "signals.json").write_text('{"version": 4}')
    write_manifest(
        project,
        slug="my-track",
        mix_filename="my-track.flac",
        original_path=tmp_path / "source.flac",
        demucs_model="htdemucs",
    )
    with pytest.raises(FileNotFoundError, match="mix audio not found"):
        validate_render_project(project)


def test_validate_render_project_ok(tmp_path: Path) -> None:
    project = _setup_render_project(tmp_path)
    assert validate_render_project(project) == project.resolve()
    assert project_stems_complete(project)


def test_resolve_segment_defaults_to_full_track() -> None:
    segment = _resolve_segment(None, None, duration_sec=59.5, fps=30)
    assert segment == RenderSegment(
        start_sec=0,
        end_label_sec=60,
        end_explicit=False,
        start_frame=0,
        end_frame_exclusive=math.ceil(59.5 * 30),
        frame_count=math.ceil(59.5 * 30),
    )


def test_resolve_segment_partial_range() -> None:
    segment = _resolve_segment(10, 20, duration_sec=60.0, fps=10)
    assert segment.start_sec == 10
    assert segment.end_label_sec == 20
    assert segment.end_explicit is True
    assert segment.start_frame == 100
    assert segment.end_frame_exclusive == 200
    assert segment.frame_count == 100


def test_resolve_segment_start_only_uses_full_end_label() -> None:
    segment = _resolve_segment(10, None, duration_sec=59.5, fps=10)
    assert segment.end_label_sec == 60
    assert segment.end_explicit is False
    assert segment.frame_count == math.ceil(59.5 * 10) - 100


def test_resolve_segment_end_past_song_stops_at_last_frame() -> None:
    segment = _resolve_segment(0, 278, duration_sec=277.5, fps=60)
    assert segment.end_label_sec == 278
    assert segment.end_frame_exclusive == 16650
    assert segment.frame_count == 16650


@pytest.mark.parametrize(
    ("start_sec", "end_sec", "match"),
    [
        (-1, None, "start must be >= 0"),
        (0, -1, "end must be >= 0"),
        (20, 10, "start must be less than end"),
        (0, 61, "end must be <= 60"),
        (60, None, "segment produces no frames"),
    ],
)
def test_resolve_segment_validation_errors(
    start_sec: int | None, end_sec: int | None, match: str
) -> None:
    with pytest.raises(ValueError, match=match):
        _resolve_segment(start_sec, end_sec, duration_sec=59.5, fps=30)


def test_is_partial_segment() -> None:
    full = _resolve_segment(None, None, duration_sec=60.0, fps=30)
    assert not _is_partial_segment(full, duration_sec=60.0)

    from_start = _resolve_segment(10, None, duration_sec=60.0, fps=30)
    assert _is_partial_segment(from_start, duration_sec=60.0)

    clipped = _resolve_segment(0, 30, duration_sec=60.0, fps=30)
    assert _is_partial_segment(clipped, duration_sec=60.0)

    full_end = _resolve_segment(0, 60, duration_sec=59.5, fps=30)
    assert not _is_partial_segment(full_end, duration_sec=59.5)


def test_default_output_path_suffix_only_for_partial_segments(tmp_path: Path) -> None:
    full = _resolve_segment(None, None, duration_sec=60.0, fps=30)
    assert _default_output_path(
        tmp_path, "my-viz", full, duration_sec=60.0, render_format="sdr"
    ) == tmp_path / "renders" / "my-viz.mp4"

    partial = _resolve_segment(10, 20, duration_sec=60.0, fps=30)
    assert _default_output_path(
        tmp_path, "my-viz", partial, duration_sec=60.0, render_format="sdr"
    ) == tmp_path / "renders" / "my-viz_10-20s.mp4"

    start_only = _resolve_segment(10, None, duration_sec=59.5, fps=30)
    assert _default_output_path(
        tmp_path, "my-viz", start_only, duration_sec=59.5, render_format="prores"
    ) == tmp_path / "renders" / "my-viz_10-60s.mov"


@patch.object(render_mod, "pygame")
@patch.object(render_mod, "ffmpeg_executable", return_value="/usr/bin/ffmpeg")
@patch.object(render_mod, "subprocess")
@patch.object(render_mod, "init_gl_resources_render")
@patch.object(render_mod, "build_runtime_base")
@patch.object(render_mod, "scan_all_layers", return_value={})
@patch.object(render_mod, "VisualizerApp")
@patch.object(render_mod, "load_config")
def test_render_load_config_uses_project_dir_for_snapshot(
    mock_load_config: MagicMock,
    mock_app_cls: MagicMock,
    _mock_scan: MagicMock,
    mock_build: MagicMock,
    mock_init_gl: MagicMock,
    mock_subprocess: MagicMock,
    _mock_ffmpeg: MagicMock,
    _mock_pygame: MagicMock,
    tmp_path: Path,
) -> None:
    project = _setup_render_project(
        tmp_path,
        resolution_width=1920,
        resolution_height=1080,
    )
    snapshot = tmp_path / "cleave-render-outside.yaml"
    snapshot.write_text(
        (project / VIZ_CONFIG_FILENAME).read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    fps = 10
    duration_sec = 2.0
    mock_load_config.return_value = load_config(
        project / VIZ_CONFIG_FILENAME, repo_root()
    )

    compositor = MagicMock()
    compositor.read_rgba_frame.return_value = _render_frame_bytes(1920, 1080)

    seed, runtime = _mock_render_runtime(
        width=1920, height=1080, fps=fps, duration_sec=duration_sec
    )
    runtime.compositor = compositor
    mock_build.return_value = seed
    mock_init_gl.return_value = runtime
    mock_app_cls.return_value = MagicMock()

    proc = MagicMock()
    proc.stdin = MagicMock()
    proc.wait.return_value = 0
    mock_subprocess.Popen.return_value = proc

    _attach_post_fx_session(runtime)

    render_mod.render(project, config=snapshot)

    mock_load_config.assert_called_once()
    assert mock_load_config.call_args.args[0] == snapshot.resolve()
    assert mock_load_config.call_args.args[1] == project.resolve()


@patch.object(render_mod, "pygame")
@patch.object(render_mod, "ffmpeg_executable", return_value="/usr/bin/ffmpeg")
@patch.object(render_mod, "subprocess")
@patch.object(render_mod, "init_gl_resources_render")
@patch.object(render_mod, "build_runtime_base")
@patch.object(render_mod, "scan_all_layers", return_value={})
@patch.object(render_mod, "VisualizerApp")
def test_render_reports_on_progress_fraction(
    mock_app_cls: MagicMock,
    _mock_scan: MagicMock,
    mock_build: MagicMock,
    mock_init_gl: MagicMock,
    mock_subprocess: MagicMock,
    _mock_ffmpeg: MagicMock,
    _mock_pygame: MagicMock,
    tmp_path: Path,
) -> None:
    project = _setup_render_project(
        tmp_path,
        resolution_width=1920,
        resolution_height=1080,
    )
    fps = 10
    duration_sec = 2.0

    compositor = MagicMock()
    compositor.read_rgba_frame.return_value = _render_frame_bytes(1920, 1080)

    seed, runtime = _mock_render_runtime(
        width=1920, height=1080, fps=fps, duration_sec=duration_sec
    )
    runtime.compositor = compositor
    mock_build.return_value = seed
    mock_init_gl.return_value = runtime
    mock_app_cls.return_value = MagicMock()

    proc = MagicMock()
    proc.stdin = MagicMock()
    proc.wait.return_value = 0
    mock_subprocess.Popen.return_value = proc
    _attach_post_fx_session(runtime)

    fractions: list[float] = []

    def on_progress(_message: str, fraction: float | None) -> None:
        if fraction is not None:
            fractions.append(fraction)

    render_mod.render(project, on_progress=on_progress)
    assert fractions[0] == 0.0
    assert fractions[-1] == 1.0
    assert fractions == sorted(fractions)


@patch.object(render_mod, "pygame")
@patch.object(render_mod, "ffmpeg_executable", return_value="/usr/bin/ffmpeg")
@patch.object(render_mod, "subprocess")
@patch.object(render_mod, "init_gl_resources_render")
@patch.object(render_mod, "build_runtime_base")
@patch.object(render_mod, "scan_all_layers", return_value={})
@patch.object(render_mod, "VisualizerApp")
def test_render_frame_count_and_ffmpeg_args(
    mock_app_cls: MagicMock,
    _mock_scan: MagicMock,
    mock_build: MagicMock,
    mock_init_gl: MagicMock,
    mock_subprocess: MagicMock,
    _mock_ffmpeg: MagicMock,
    _mock_pygame: MagicMock,
    tmp_path: Path,
) -> None:
    project = _setup_render_project(tmp_path)
    width, height, fps = 4, 4, 10
    duration_sec = 2.0
    frame_count = math.ceil(duration_sec * fps)

    compositor = MagicMock()
    compositor.read_rgba_frame.return_value = _render_frame_bytes()

    seed, runtime = _mock_render_runtime(
        width=width, height=height, fps=fps, duration_sec=duration_sec
    )
    runtime.compositor = compositor
    mock_build.return_value = seed
    mock_init_gl.return_value = runtime

    mock_app = MagicMock()
    mock_app_cls.return_value = mock_app

    stdin_mock = MagicMock()
    proc = MagicMock()
    proc.stdin = stdin_mock
    proc.wait.return_value = 0
    mock_subprocess.Popen.return_value = proc

    _attach_post_fx_session(runtime)

    output = render_mod.render(project)

    expected_output = project / "renders" / "my-track.mp4"
    assert output.output_path == expected_output.resolve()
    assert mock_app.tick_frame.call_count == frame_count
    assert compositor.read_rgba_frame.call_count == frame_count
    assert stdin_mock.write.call_count == frame_count
    stdin_mock.close.assert_called_once()
    proc.wait.assert_called_once()

    cmd = mock_subprocess.Popen.call_args[0][0]
    assert cmd[0] == "/usr/bin/ffmpeg"
    assert "-s" in cmd and f"{DEFAULT_RESOLUTION_WIDTH}x{DEFAULT_RESOLUTION_HEIGHT}" in cmd
    assert "-r" in cmd and str(fps) in cmd
    assert "-preset" not in cmd
    assert str(project / "my-track.flac") in cmd
    assert str(expected_output) in cmd


@patch.object(render_mod, "pygame")
@patch.object(render_mod, "ffmpeg_executable", return_value="/usr/bin/ffmpeg")
@patch.object(render_mod, "subprocess")
@patch.object(render_mod, "init_gl_resources_render")
@patch.object(render_mod, "build_runtime_base")
@patch.object(render_mod, "scan_all_layers", return_value={})
@patch.object(render_mod, "VisualizerApp")
def test_render_segment_frame_count_tick_times_and_ffmpeg_trim(
    mock_app_cls: MagicMock,
    _mock_scan: MagicMock,
    mock_build: MagicMock,
    mock_init_gl: MagicMock,
    mock_subprocess: MagicMock,
    _mock_ffmpeg: MagicMock,
    _mock_pygame: MagicMock,
    tmp_path: Path,
) -> None:
    project = _setup_render_project(tmp_path)
    width, height, fps = 4, 4, 10
    duration_sec = 60.0
    start_sec, end_sec = 10, 20
    frame_count = (end_sec - start_sec) * fps

    compositor = MagicMock()
    compositor.read_rgba_frame.return_value = _render_frame_bytes()

    seed, runtime = _mock_render_runtime(
        width=width, height=height, fps=fps, duration_sec=duration_sec
    )
    runtime.compositor = compositor
    mock_build.return_value = seed
    mock_init_gl.return_value = runtime

    mock_app = MagicMock()
    mock_app_cls.return_value = mock_app

    proc = MagicMock()
    proc.stdin = MagicMock()
    proc.wait.return_value = 0
    mock_subprocess.Popen.return_value = proc

    _attach_post_fx_session(runtime)

    output = render_mod.render(project, start_sec=start_sec, end_sec=end_sec)

    expected_output = project / "renders" / "my-track_10-20s.mp4"
    assert output.output_path == expected_output.resolve()
    assert mock_app.tick_frame.call_count == frame_count
    tick_times = [call.args[0] for call in mock_app.tick_frame.call_args_list]
    assert tick_times[0] == pytest.approx(start_sec)
    assert tick_times[-1] == pytest.approx(end_sec - 1 / fps)

    cmd = mock_subprocess.Popen.call_args[0][0]
    audio_path = str(project / "my-track.flac")
    audio_idx = cmd.index(audio_path)
    ss_idx = cmd.index("-ss")
    t_idx = cmd.index("-t")
    assert ss_idx < audio_idx
    assert t_idx < audio_idx
    assert cmd[ss_idx + 1] == str(start_sec)
    assert cmd[t_idx + 1] == str(frame_count / fps)
    assert cmd[audio_idx - 1] == "-i"
    assert cmd[audio_idx - 2] == str(frame_count / fps)
    assert cmd[audio_idx - 3] == "-t"
    assert cmd[audio_idx - 4] == str(start_sec)
    assert cmd[audio_idx - 5] == "-ss"


@patch.object(render_mod, "pygame")
@patch.object(render_mod, "ffmpeg_executable", return_value="/usr/bin/ffmpeg")
@patch.object(render_mod, "subprocess")
@patch.object(render_mod, "init_gl_resources_render")
@patch.object(render_mod, "build_runtime_base")
@patch.object(render_mod, "scan_all_layers", return_value={})
@patch.object(render_mod, "VisualizerApp")
@pytest.mark.parametrize(
    "start_sec,end_sec,duration_sec,beat_t",
    [
        (None, None, 5.0, 1.5),
        (10, 20, 60.0, 12.0),
    ],
    ids=["full_song", "partial_segment"],
)
def test_render_cue_at_beat_aligns_with_file_timeline_and_mux(
    mock_app_cls: MagicMock,
    _mock_scan: MagicMock,
    mock_build: MagicMock,
    mock_init_gl: MagicMock,
    mock_subprocess: MagicMock,
    _mock_ffmpeg: MagicMock,
    _mock_pygame: MagicMock,
    tmp_path: Path,
    start_sec: int | None,
    end_sec: int | None,
    duration_sec: float,
    beat_t: float,
) -> None:
    """Cue at on-grid beat t flips at round(t*fps); tick times match ffmpeg mux."""
    fps = 30
    project = _setup_render_project(tmp_path, render_fps=fps)
    width, height = 4, 4

    compositor = MagicMock()
    compositor.read_rgba_frame.return_value = _render_frame_bytes()

    seed, runtime = _mock_render_runtime(
        width=width, height=height, fps=fps, duration_sec=duration_sec
    )
    runtime.compositor = compositor
    mock_build.return_value = seed
    mock_init_gl.return_value = runtime

    mock_app = MagicMock()
    mock_app_cls.return_value = mock_app

    proc = MagicMock()
    proc.stdin = MagicMock()
    proc.wait.return_value = 0
    mock_subprocess.Popen.return_value = proc

    _attach_post_fx_session(runtime)

    render_kwargs: dict = {}
    if start_sec is not None:
        render_kwargs["start_sec"] = start_sec
    if end_sec is not None:
        render_kwargs["end_sec"] = end_sec
    render_mod.render(project, **render_kwargs)

    segment = _resolve_segment(
        start_sec, end_sec, duration_sec=duration_sec, fps=fps
    )
    tick_times = [call.args[0] for call in mock_app.tick_frame.call_args_list]
    assert len(tick_times) == segment.frame_count
    for frame_idx, t_sec in enumerate(tick_times):
        assert t_sec == pytest.approx(
            (segment.start_frame + frame_idx) / fps
        )

    transition_abs_frame = round(beat_t * fps)
    transition_frame_idx = transition_abs_frame - segment.start_frame
    assert 0 <= transition_frame_idx < segment.frame_count
    assert tick_times[transition_frame_idx] == pytest.approx(beat_t)

    session = _session_with_enable_cue_at(beat_t)
    for frame_idx, t_sec in enumerate(tick_times):
        visible = effective_layer_enabled(session, "layer_1", t_sec)
        if frame_idx < transition_frame_idx:
            assert visible is False
        else:
            assert visible is True

    cmd = mock_subprocess.Popen.call_args[0][0]
    audio_path = str(project / "my-track.flac")
    audio_idx = cmd.index(audio_path)
    assert cmd[cmd.index("-ss") + 1] == str(segment.start_sec)
    assert cmd[cmd.index("-t") + 1] == str(segment.frame_count / fps)
    assert cmd[audio_idx - 5] == "-ss"
    assert cmd[audio_idx - 4] == str(segment.start_sec)
    assert cmd[audio_idx - 3] == "-t"
    assert cmd[audio_idx - 2] == str(segment.frame_count / fps)


@patch("cleave.viz.frame_finish.live_frame_fade_alpha", return_value=1.0)
@patch.object(render_mod, "pygame")
@patch.object(render_mod, "ffmpeg_executable", return_value="/usr/bin/ffmpeg")
@patch.object(render_mod, "subprocess")
@patch.object(render_mod, "init_gl_resources_render")
@patch.object(render_mod, "build_runtime_base")
@patch.object(render_mod, "scan_all_layers", return_value={})
@patch.object(render_mod, "VisualizerApp")
def test_render_segment_fade_alpha_uses_full_duration(
    mock_app_cls: MagicMock,
    _mock_scan: MagicMock,
    mock_build: MagicMock,
    mock_init_gl: MagicMock,
    mock_subprocess: MagicMock,
    _mock_ffmpeg: MagicMock,
    _mock_pygame: MagicMock,
    mock_fade_alpha: MagicMock,
    tmp_path: Path,
) -> None:
    project = _setup_render_project(tmp_path)
    width, height, fps = 4, 4, 10
    duration_sec = 60.0

    compositor = MagicMock()
    compositor.read_rgba_frame.return_value = _render_frame_bytes()

    seed, runtime = _mock_render_runtime(
        width=width, height=height, fps=fps, duration_sec=duration_sec
    )
    runtime.compositor = compositor
    mock_build.return_value = seed
    mock_init_gl.return_value = runtime
    mock_app_cls.return_value = MagicMock()

    proc = MagicMock()
    proc.stdin = MagicMock()
    proc.wait.return_value = 0
    mock_subprocess.Popen.return_value = proc

    _attach_post_fx_session(
        runtime, enabled=True, fade_in_end=5.0, fade_out_start=5.0
    )

    render_mod.render(project, start_sec=10, end_sec=20)

    for call in mock_fade_alpha.call_args_list:
        assert call.args[1] == duration_sec


@patch.object(render_mod, "pygame")
@patch.object(render_mod, "ffmpeg_executable", return_value="/usr/bin/ffmpeg")
@patch.object(render_mod, "subprocess")
@patch.object(render_mod, "init_gl_resources_render")
@patch.object(render_mod, "build_runtime_base")
@patch.object(render_mod, "scan_all_layers", return_value={})
@patch.object(render_mod, "VisualizerApp")
def test_render_ffmpeg_preset_veryslow_when_high_quality(
    mock_app_cls: MagicMock,
    _mock_scan: MagicMock,
    mock_build: MagicMock,
    mock_init_gl: MagicMock,
    mock_subprocess: MagicMock,
    _mock_ffmpeg: MagicMock,
    _mock_pygame: MagicMock,
    tmp_path: Path,
) -> None:
    project = _setup_render_project(tmp_path)
    width, height, fps = 4, 4, 10
    duration_sec = 2.0

    compositor = MagicMock()
    compositor.read_rgba_frame.return_value = _render_frame_bytes()

    seed, runtime = _mock_render_runtime(
        width=width, height=height, fps=fps, duration_sec=duration_sec
    )
    runtime.compositor = compositor
    mock_build.return_value = seed
    mock_init_gl.return_value = runtime
    mock_app_cls.return_value = MagicMock()

    proc = MagicMock()
    proc.stdin = MagicMock()
    proc.wait.return_value = 0
    mock_subprocess.Popen.return_value = proc

    _attach_post_fx_session(runtime)

    render_mod.render(project, high_quality=True)

    cmd = mock_subprocess.Popen.call_args[0][0]
    preset_idx = cmd.index("-preset")
    assert cmd[preset_idx + 1] == "veryslow"


@patch("cleave.viz.frame_finish.live_frame_fade_alpha", side_effect=lambda *_a, **_k: 0.5)
@patch.object(render_mod, "pygame")
@patch.object(render_mod, "ffmpeg_executable", return_value="/usr/bin/ffmpeg")
@patch.object(render_mod, "subprocess")
@patch.object(render_mod, "init_gl_resources_render")
@patch.object(render_mod, "build_runtime_base")
@patch.object(render_mod, "scan_all_layers", return_value={})
@patch.object(render_mod, "VisualizerApp")
def test_render_applies_fade_via_compositor(
    mock_app_cls: MagicMock,
    _mock_scan: MagicMock,
    mock_build: MagicMock,
    mock_init_gl: MagicMock,
    mock_subprocess: MagicMock,
    _mock_ffmpeg: MagicMock,
    _mock_pygame: MagicMock,
    _mock_fade_alpha: MagicMock,
    tmp_path: Path,
) -> None:
    project = _setup_render_project(tmp_path)
    width, height, fps = 4, 4, 10
    duration_sec = 2.0
    frame_count = math.ceil(duration_sec * fps)

    compositor = MagicMock()
    compositor.read_rgba_frame.return_value = _render_frame_bytes()

    seed, runtime = _mock_render_runtime(
        width=width, height=height, fps=fps, duration_sec=duration_sec
    )
    runtime.compositor = compositor
    mock_build.return_value = seed
    mock_init_gl.return_value = runtime
    mock_app_cls.return_value = MagicMock()

    proc = MagicMock()
    proc.stdin = MagicMock()
    proc.wait.return_value = 0
    mock_subprocess.Popen.return_value = proc

    _attach_post_fx_session(
        runtime, enabled=True, fade_in_end=1.0, fade_out_start=1.0
    )

    render_mod.render(project)

    assert compositor.apply_frame_fade.call_count == frame_count
    for call in compositor.apply_frame_fade.call_args_list:
        assert call.args == (0.5,)


_ALL_ENCODERS = frozenset({"libx264", "libx265", "prores_ks"})


@patch.object(render_mod, "available_encoders", return_value=_ALL_ENCODERS)
@patch.object(render_mod, "pygame")
@patch.object(render_mod, "ffmpeg_executable", return_value="/usr/bin/ffmpeg")
@patch.object(render_mod, "subprocess")
@patch.object(render_mod, "init_gl_resources_render")
@patch.object(render_mod, "build_runtime_base")
@patch.object(render_mod, "scan_all_layers", return_value={})
@patch.object(render_mod, "VisualizerApp")
def test_render_10bit_format_reads_16bit_content_and_dithers_at_10bit(
    mock_app_cls: MagicMock,
    _mock_scan: MagicMock,
    mock_build: MagicMock,
    mock_init_gl: MagicMock,
    mock_subprocess: MagicMock,
    _mock_ffmpeg: MagicMock,
    _mock_pygame: MagicMock,
    _mock_encoders: MagicMock,
    tmp_path: Path,
) -> None:
    project = _setup_render_project(tmp_path)
    fps, duration_sec = 10, 1.0
    frame_count = math.ceil(duration_sec * fps)

    compositor = MagicMock()
    compositor.read_content_rgba16.return_value = b"\x00" * (
        DEFAULT_RESOLUTION_WIDTH * DEFAULT_RESOLUTION_HEIGHT * 8
    )
    seed, runtime = _mock_render_runtime(
        width=4, height=4, fps=fps, duration_sec=duration_sec
    )
    runtime.compositor = compositor
    mock_build.return_value = seed
    mock_init_gl.return_value = runtime
    mock_app_cls.return_value = MagicMock()
    proc = MagicMock()
    proc.stdin = MagicMock()
    proc.wait.return_value = 0
    mock_subprocess.Popen.return_value = proc
    _attach_post_fx_session(runtime)

    output = render_mod.render(project, render_format="prores")

    assert output.output_path.suffix == ".mov"
    assert compositor.read_content_rgba16.call_count == frame_count
    compositor.read_rgba_frame.assert_not_called()
    dither_bits = {
        call.kwargs["bits"]
        for call in runtime.post_process.apply_output_dither.call_args_list
    }
    assert dither_bits == {10}
    cmd = mock_subprocess.Popen.call_args[0][0]
    assert cmd[cmd.index("-pix_fmt") + 1] == "rgba64le"
    assert "prores_ks" in cmd


@patch.object(render_mod, "available_encoders", return_value=_ALL_ENCODERS)
@patch.object(render_mod, "pygame")
@patch.object(render_mod, "ffmpeg_executable", return_value="/usr/bin/ffmpeg")
@patch.object(render_mod, "subprocess")
@patch.object(render_mod, "init_gl_resources_render")
@patch.object(render_mod, "build_runtime_base")
@patch.object(render_mod, "scan_all_layers", return_value={})
@patch.object(render_mod, "VisualizerApp")
def test_render_hdr10_encodes_after_overlay_and_reports_max_fall(
    mock_app_cls: MagicMock,
    _mock_scan: MagicMock,
    mock_build: MagicMock,
    mock_init_gl: MagicMock,
    mock_subprocess: MagicMock,
    _mock_ffmpeg: MagicMock,
    _mock_pygame: MagicMock,
    _mock_encoders: MagicMock,
    tmp_path: Path,
) -> None:
    import numpy as np

    from cleave.output_encoding import pq_encode

    project = _setup_render_project(tmp_path)
    fps, duration_sec = 10, 1.0
    frame_count = math.ceil(duration_sec * fps)

    # Every pixel at 203 nits in PQ: the frame-average light is 203 nits.
    code = int(round(float(pq_encode(203.0)) * 65535))
    pixels = np.full(
        (DEFAULT_RESOLUTION_HEIGHT, DEFAULT_RESOLUTION_WIDTH, 4), code, dtype="<u2"
    )
    compositor = MagicMock()
    compositor.read_content_rgba16.return_value = pixels.tobytes()
    seed, runtime = _mock_render_runtime(
        width=4, height=4, fps=fps, duration_sec=duration_sec
    )
    runtime.compositor = compositor
    mock_build.return_value = seed
    mock_init_gl.return_value = runtime
    mock_app_cls.return_value = MagicMock()
    proc = MagicMock()
    proc.stdin = MagicMock()
    proc.wait.return_value = 0
    mock_subprocess.Popen.return_value = proc
    _attach_post_fx_session(runtime)

    result = render_mod.render(
        project, render_format="hdr10", hdr_peak_nits=2000, sdr_white_nits=200
    )

    assert result.render_format == "hdr10"
    assert result.max_fall_nits == 203
    encodes = runtime.post_process.apply_hdr_encode.call_args_list
    assert len(encodes) == frame_count
    output = encodes[0].args[3]
    assert (output.transfer, output.bits) == ("pq", 10)
    assert (output.peak_nits, output.sdr_white_nits) == (2000, 200)
    cmd = mock_subprocess.Popen.call_args[0][0]
    assert cmd[cmd.index("-color_trc") + 1] == "smpte2084"
    assert ":max-cll=2000,500" in cmd[cmd.index("-x265-params") + 1]


@patch.object(render_mod, "available_encoders", return_value=_ALL_ENCODERS)
@patch.object(render_mod, "high_precision_support")
@patch.object(render_mod, "pygame")
@patch.object(render_mod, "ffmpeg_executable", return_value="/usr/bin/ffmpeg")
@patch.object(render_mod, "subprocess")
@patch.object(render_mod, "init_gl_resources_render")
@patch.object(render_mod, "build_runtime_base")
@patch.object(render_mod, "scan_all_layers", return_value={})
@patch.object(render_mod, "VisualizerApp")
def test_render_refuses_10bit_format_on_8bit_rendering(
    _mock_app_cls: MagicMock,
    _mock_scan: MagicMock,
    mock_build: MagicMock,
    mock_init_gl: MagicMock,
    mock_subprocess: MagicMock,
    _mock_ffmpeg: MagicMock,
    _mock_pygame: MagicMock,
    mock_support: MagicMock,
    _mock_encoders: MagicMock,
    tmp_path: Path,
) -> None:
    from cleave.gl_color_format import (
        RGBA8,
        SOFTWARE_RENDERER_REASON,
        HighPrecisionSupport,
    )

    mock_support.return_value = HighPrecisionSupport(False, SOFTWARE_RENDERER_REASON)
    project = _setup_render_project(tmp_path)
    seed, runtime = _mock_render_runtime(width=4, height=4, fps=10, duration_sec=1.0)
    runtime.compositor.color_format = RGBA8
    mock_build.return_value = seed
    mock_init_gl.return_value = runtime

    with pytest.raises(
        ValueError,
        match="SDR 10-bit \\(HEVC\\) needs 16-bit rendering, and the graphics "
        "renderer is software",
    ):
        render_mod.render(project, render_format="sdr10")
    mock_subprocess.Popen.assert_not_called()


def test_render_output_must_be_mp4(tmp_path: Path) -> None:
    project = _setup_render_project(tmp_path)
    with pytest.raises(ValueError, match="\\.mp4"):
        render_mod.render(project, output=tmp_path / "out.mkv")


def test_render_refuses_a_format_this_build_cannot_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "cleave.render_formats.PIPELINE_RENDER_FORMATS", frozenset({"sdr"})
    )
    project = _setup_render_project(tmp_path)
    with pytest.raises(ValueError, match="HDR10 \\(HEVC\\) renders are not available"):
        render_mod.render(project, render_format="hdr10")


def test_render_prores_output_must_be_mov(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(render_mod, "render_format_unavailable_reason", lambda *_a: None)
    project = _setup_render_project(tmp_path)
    with pytest.raises(ValueError, match="ProRes 422 HQ output path must end with \\.mov"):
        render_mod.render(project, render_format="prores", output=tmp_path / "out.mp4")


@patch(
    "cleave.viz.frame_finish.live_overlay_alpha",
    side_effect=lambda *a, enabled=True, preview=False, **k: (1.0 if enabled else 0.0),
)
@patch("cleave.viz.frame_finish.build_overlay_layers")
@patch("cleave.viz.frame_finish.composite_overlay_with_alpha")
@patch.object(render_mod, "pygame")
@patch.object(render_mod, "ffmpeg_executable", return_value="/usr/bin/ffmpeg")
@patch.object(render_mod, "subprocess")
@patch.object(render_mod, "init_gl_resources_render")
@patch.object(render_mod, "build_runtime_base")
@patch.object(render_mod, "scan_all_layers", return_value={})
@patch.object(render_mod, "VisualizerApp")
@patch.object(render_mod, "load_config")
def test_render_calls_overlay_compositing_when_enabled(
    mock_load_config: MagicMock,
    mock_app_cls: MagicMock,
    _mock_scan: MagicMock,
    mock_build: MagicMock,
    mock_init_gl: MagicMock,
    mock_subprocess: MagicMock,
    _mock_ffmpeg: MagicMock,
    _mock_pygame: MagicMock,
    mock_composite: MagicMock,
    mock_build_layers: MagicMock,
    _mock_overlay_alpha: MagicMock,
    tmp_path: Path,
) -> None:
    project = _setup_render_project(tmp_path)
    width, height, fps = 4, 4, 10
    duration_sec = 2.0
    frame_count = math.ceil(duration_sec * fps)

    overlay_cfg = opening_card_cfg(appear_at=0.0)
    base_cfg = load_config(project / VIZ_CONFIG_FILENAME, repo_root())
    mock_load_config.return_value = replace(
        base_cfg,
        render_fps=fps,
        render=RenderConfig(
            overlays=overlays_cfg(
                opening=overlay_cfg,
                closing=closing_card_cfg(enabled=False),
            ),
            post_fx=None,
        ),
    )

    overlay_layers = MagicMock()
    mock_build_layers.return_value = overlay_layers

    compositor = MagicMock()
    compositor.read_rgba_frame.return_value = _render_frame_bytes()
    compositor.content_width = width
    compositor.content_height = height

    seed, runtime = _mock_render_runtime(
        width=width, height=height, fps=fps, duration_sec=duration_sec
    )
    runtime.compositor = compositor
    mock_build.return_value = seed
    mock_init_gl.return_value = runtime

    mock_app_cls.return_value = MagicMock()

    proc = MagicMock()
    proc.stdin = MagicMock()
    proc.wait.return_value = 0
    mock_subprocess.Popen.return_value = proc

    _attach_session_from_cfg(runtime, mock_load_config.return_value)

    render_mod.render(project)

    expected_opening, expected_closing = resolve_overlay_configs(
        runtime.seed.session
    )
    expected_cfg = expected_opening
    resolution = runtime.seed.session.project.resolution
    mock_build_layers.assert_called_once_with(
        expected_cfg, resolution.width, resolution.height
    )
    assert mock_composite.call_count == frame_count
    for call in mock_composite.call_args_list:
        assert call.args[0] == compositor
        assert call.args[1] == expected_cfg
        resolution = runtime.seed.session.project.resolution
        assert call.args[3:5] == (resolution.width, resolution.height)
        assert call.kwargs["layers"] is overlay_layers
        assert call.kwargs["preview"] is False
        assert "t_sec" in call.kwargs


@patch("cleave.viz.frame_finish.build_overlay_layers")
@patch("cleave.viz.frame_finish.composite_overlay_with_alpha")
@patch.object(render_mod, "pygame")
@patch.object(render_mod, "ffmpeg_executable", return_value="/usr/bin/ffmpeg")
@patch.object(render_mod, "subprocess")
@patch.object(render_mod, "init_gl_resources_render")
@patch.object(render_mod, "build_runtime_base")
@patch.object(render_mod, "scan_all_layers", return_value={})
@patch.object(render_mod, "VisualizerApp")
@patch.object(render_mod, "load_config")
def test_render_skips_overlay_when_disabled(
    mock_load_config: MagicMock,
    mock_app_cls: MagicMock,
    _mock_scan: MagicMock,
    mock_build: MagicMock,
    mock_init_gl: MagicMock,
    mock_subprocess: MagicMock,
    _mock_ffmpeg: MagicMock,
    _mock_pygame: MagicMock,
    mock_composite: MagicMock,
    mock_build_layers: MagicMock,
    tmp_path: Path,
) -> None:
    project = _setup_render_project(tmp_path)

    overlay_cfg = opening_card_cfg(enabled=False)
    base_cfg = load_config(project / VIZ_CONFIG_FILENAME, repo_root())
    fps = base_cfg.render_fps
    mock_load_config.return_value = replace(
        base_cfg,
        render=RenderConfig(
            overlays=overlays_cfg(
                opening=overlay_cfg,
                closing=closing_card_cfg(enabled=False),
            ),
            post_fx=None,
        ),
    )

    width, height = 4, 4
    compositor = MagicMock()
    compositor.read_rgba_frame.return_value = _render_frame_bytes()

    seed, runtime = _mock_render_runtime(
        width=width, height=height, fps=10, duration_sec=2.0
    )
    runtime.compositor = compositor
    mock_build.return_value = seed
    mock_init_gl.return_value = runtime
    mock_app_cls.return_value = MagicMock()

    proc = MagicMock()
    proc.stdin = MagicMock()
    proc.wait.return_value = 0
    mock_subprocess.Popen.return_value = proc

    _attach_session_from_cfg(runtime, mock_load_config.return_value)

    render_mod.render(project)

    mock_build_layers.assert_not_called()
    mock_composite.assert_not_called()


@patch(
    "cleave.viz.frame_finish.live_overlay_alpha",
    side_effect=lambda *a, enabled=True, preview=False, **k: (1.0 if enabled else 0.0),
)
@patch("cleave.viz.frame_finish.composite_overlay_with_alpha")
@patch.object(render_mod, "pygame")
@patch.object(render_mod, "ffmpeg_executable", return_value="/usr/bin/ffmpeg")
@patch.object(render_mod, "subprocess")
@patch.object(render_mod, "init_gl_resources_render")
@patch.object(render_mod, "build_runtime_base")
@patch.object(render_mod, "scan_all_layers", return_value={})
@patch.object(render_mod, "VisualizerApp")
@patch.object(render_mod, "load_config")
def test_render_composites_default_overlay_when_render_absent(
    mock_load_config: MagicMock,
    mock_app_cls: MagicMock,
    _mock_scan: MagicMock,
    mock_build: MagicMock,
    mock_init_gl: MagicMock,
    mock_subprocess: MagicMock,
    _mock_ffmpeg: MagicMock,
    _mock_pygame: MagicMock,
    mock_composite: MagicMock,
    _mock_overlay_alpha: MagicMock,
    tmp_path: Path,
) -> None:
    project = _setup_render_project(tmp_path)
    width, height = 4, 4
    duration_sec = 60.0
    start_sec, end_sec = 10, 12
    fps = 10
    frame_count = (end_sec - start_sec) * fps

    base_cfg = load_config(project / VIZ_CONFIG_FILENAME, repo_root())
    mock_load_config.return_value = replace(base_cfg, render=None)

    compositor = MagicMock()
    compositor.read_rgba_frame.return_value = _render_frame_bytes()

    seed, runtime = _mock_render_runtime(
        width=width, height=height, fps=fps, duration_sec=duration_sec
    )
    runtime.compositor = compositor
    mock_build.return_value = seed
    mock_init_gl.return_value = runtime
    mock_app_cls.return_value = MagicMock()

    proc = MagicMock()
    proc.stdin = MagicMock()
    proc.wait.return_value = 0
    mock_subprocess.Popen.return_value = proc

    _attach_session_from_cfg(runtime, mock_load_config.return_value)

    render_mod.render(project, start_sec=start_sec, end_sec=end_sec)

    # Default overlays enable both opening and closing cards.
    assert mock_composite.call_count == frame_count * 2


@patch.object(render_mod, "pygame")
@patch.object(render_mod, "ffmpeg_executable", return_value="/usr/bin/ffmpeg")
@patch.object(render_mod, "subprocess")
@patch.object(render_mod, "init_gl_resources_render")
@patch.object(render_mod, "build_runtime_base")
@patch.object(render_mod, "scan_all_layers", return_value={})
@patch.object(render_mod, "VisualizerApp")
def test_render_ffmpeg_uses_explicit_render_resolution(
    mock_app_cls: MagicMock,
    _mock_scan: MagicMock,
    mock_build: MagicMock,
    mock_init_gl: MagicMock,
    mock_subprocess: MagicMock,
    _mock_ffmpeg: MagicMock,
    _mock_pygame: MagicMock,
    tmp_path: Path,
) -> None:
    project = _setup_render_project(
        tmp_path, render_fps=10, resolution_width=1920, resolution_height=1080
    )
    content_w, content_h, fps = 1920, 1080, 10
    render_w, render_h = 1920, 1080
    duration_sec = 2.0

    compositor = MagicMock()
    compositor.read_rgba_frame.return_value = b"\xff" * (render_w * render_h * 4)

    seed, runtime = _mock_render_runtime(
        width=content_w,
        height=content_h,
        fps=fps,
        duration_sec=duration_sec,
        output_width=render_w,
        output_height=render_h,
    )
    runtime.compositor = compositor
    mock_build.return_value = seed
    mock_init_gl.return_value = runtime
    mock_app_cls.return_value = MagicMock()

    proc = MagicMock()
    proc.stdin = MagicMock()
    proc.wait.return_value = 0
    mock_subprocess.Popen.return_value = proc

    _attach_post_fx_session(runtime)

    render_mod.render(project)

    cmd = mock_subprocess.Popen.call_args[0][0]
    assert "-s" in cmd and f"{render_w}x{render_h}" in cmd
    mock_init_gl.assert_called_once_with(
        seed, output_width=render_w, output_height=render_h
    )


@patch.object(render_mod, "pygame")
@patch.object(render_mod, "ffmpeg_executable", return_value="/usr/bin/ffmpeg")
@patch.object(render_mod, "subprocess")
@patch.object(render_mod, "init_gl_resources_render")
@patch.object(render_mod, "build_runtime_base")
@patch.object(render_mod, "scan_all_layers", return_value={})
@patch.object(render_mod, "VisualizerApp")
def test_render_present_content_every_frame(
    mock_app_cls: MagicMock,
    _mock_scan: MagicMock,
    mock_build: MagicMock,
    mock_init_gl: MagicMock,
    mock_subprocess: MagicMock,
    _mock_ffmpeg: MagicMock,
    _mock_pygame: MagicMock,
    tmp_path: Path,
) -> None:
    project = _setup_render_project(tmp_path)
    content_w, content_h, fps = DEFAULT_RESOLUTION_WIDTH, DEFAULT_RESOLUTION_HEIGHT, 10
    render_w, render_h = DEFAULT_RESOLUTION_WIDTH, DEFAULT_RESOLUTION_HEIGHT
    duration_sec = 2.0

    compositor = MagicMock()
    compositor.read_rgba_frame.return_value = b"\xff" * (render_w * render_h * 4)

    seed, runtime = _mock_render_runtime(
        width=content_w,
        height=content_h,
        fps=fps,
        duration_sec=duration_sec,
        output_width=render_w,
        output_height=render_h,
    )
    runtime.compositor = compositor
    mock_build.return_value = seed
    mock_init_gl.return_value = runtime
    mock_app_cls.return_value = MagicMock()

    proc = MagicMock()
    proc.stdin = MagicMock()
    proc.wait.return_value = 0
    mock_subprocess.Popen.return_value = proc

    _attach_post_fx_session(runtime)

    render_mod.render(project)

    assert compositor.present_content.call_count == math.ceil(duration_sec * fps)


@patch(
    "cleave.viz.frame_finish.live_overlay_alpha",
    side_effect=lambda *a, enabled=True, preview=False, **k: (1.0 if enabled else 0.0),
)
@patch("cleave.viz.frame_finish.build_overlay_layers")
@patch.object(render_mod, "pygame")
@patch.object(render_mod, "ffmpeg_executable", return_value="/usr/bin/ffmpeg")
@patch.object(render_mod, "subprocess")
@patch.object(render_mod, "init_gl_resources_render")
@patch.object(render_mod, "build_runtime_base")
@patch.object(render_mod, "scan_all_layers", return_value={})
@patch.object(render_mod, "VisualizerApp")
@patch.object(render_mod, "load_config")
def test_render_overlay_frame_order_uses_content_dims(
    mock_load_config: MagicMock,
    mock_app_cls: MagicMock,
    _mock_scan: MagicMock,
    mock_build: MagicMock,
    mock_init_gl: MagicMock,
    mock_subprocess: MagicMock,
    _mock_ffmpeg: MagicMock,
    _mock_pygame: MagicMock,
    mock_build_layers: MagicMock,
    _mock_overlay_alpha: MagicMock,
    tmp_path: Path,
) -> None:
    project = _setup_render_project(tmp_path)
    seed_w, seed_h, fps = 4, 4, 10
    render_w, render_h = 1280, 720
    duration_sec = 2.0
    frame_count = math.ceil(duration_sec * fps)

    overlay_cfg = opening_card_cfg(appear_at=0.0, display_time=30.0)
    base_cfg = load_config(project / VIZ_CONFIG_FILENAME, repo_root())
    mock_load_config.return_value = replace(
        base_cfg,
        render_fps=fps,
        resolution_width=render_w,
        resolution_height=render_h,
        render=RenderConfig(
            overlays=overlays_cfg(
                opening=overlay_cfg,
                closing=closing_card_cfg(enabled=False),
            ),
            post_fx=None,
        ),
    )
    overlay_layers = MagicMock()
    mock_build_layers.return_value = overlay_layers

    compositor = MagicMock()
    compositor.content_width = render_w
    compositor.content_height = render_h
    compositor.read_rgba_frame.return_value = b"\xff" * (render_w * render_h * 4)
    call_order: list[str] = []

    def _track(name: str):
        def _wrapper(*_args, **_kwargs):
            call_order.append(name)

        return _wrapper

    compositor.apply_frame_fade.side_effect = _track("apply_frame_fade")
    compositor.present_content.side_effect = _track("present_content")
    compositor.read_rgba_frame.side_effect = lambda: (
        call_order.append("read_rgba_frame"),
        compositor.read_rgba_frame.return_value,
    )[1]

    seed, runtime = _mock_render_runtime(
        width=seed_w,
        height=seed_h,
        fps=fps,
        duration_sec=duration_sec,
        output_width=render_w,
        output_height=render_h,
    )
    runtime.compositor = compositor
    mock_build.return_value = seed
    mock_init_gl.return_value = runtime
    mock_app_cls.return_value = MagicMock()

    proc = MagicMock()
    proc.stdin = MagicMock()
    proc.wait.return_value = 0
    mock_subprocess.Popen.return_value = proc

    _attach_session_from_cfg(runtime, mock_load_config.return_value)

    with patch(
        "cleave.viz.frame_finish.composite_overlay_with_alpha",
        side_effect=lambda *args, **kwargs: call_order.append(
            "composite_overlay"
        ),
    ) as mock_composite:
        render_mod.render(project)

    assert mock_composite.call_count == frame_count
    for call in mock_composite.call_args_list:
        assert call.args[3:5] == (
            compositor.content_width,
            compositor.content_height,
        )

    expected_per_frame = [
        "apply_frame_fade",
        "composite_overlay",
        "present_content",
        "read_rgba_frame",
    ]
    for frame_idx in range(frame_count):
        start = frame_idx * len(expected_per_frame)
        assert call_order[start : start + len(expected_per_frame)] == expected_per_frame


def test_ffmpeg_popen_hides_console_on_win32(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(render_mod.sys, "platform", "win32")
    monkeypatch.setattr(
        render_mod.subprocess, "CREATE_NO_WINDOW", 0x08000000, raising=False
    )
    kwargs = render_mod._ffmpeg_popen_kwargs()
    assert kwargs["creationflags"] == 0x08000000
    assert kwargs["stdin"] is render_mod.subprocess.PIPE


def test_ffmpeg_popen_has_no_creationflags_off_windows() -> None:
    if sys.platform == "win32":
        pytest.skip("Linux/macOS gate only")
    kwargs = render_mod._ffmpeg_popen_kwargs()
    assert "creationflags" not in kwargs
    assert kwargs["stdin"] is render_mod.subprocess.PIPE


@pytest.mark.parametrize("fails", [False, True])
@patch.object(render_mod, "pygame")
@patch.object(render_mod, "ffmpeg_executable", return_value="/usr/bin/ffmpeg")
@patch.object(render_mod, "subprocess")
@patch.object(render_mod, "init_gl_resources_render")
@patch.object(render_mod, "build_runtime_base")
@patch.object(render_mod, "scan_all_layers", return_value={})
@patch.object(render_mod, "VisualizerApp")
def test_render_checks_drawing_each_second_and_on_the_last_frame(
    _mock_app_cls: MagicMock,
    _mock_scan: MagicMock,
    mock_build: MagicMock,
    mock_init_gl: MagicMock,
    mock_subprocess: MagicMock,
    _mock_ffmpeg: MagicMock,
    _mock_pygame: MagicMock,
    tmp_path: Path,
    draw_check: MagicMock,
    fails: bool,
) -> None:
    project = _setup_render_project(tmp_path)
    fps = 10
    seed, runtime = _mock_render_runtime(width=4, height=4, fps=fps, duration_sec=2.5)
    runtime.compositor = MagicMock()
    runtime.compositor.read_rgba_frame.return_value = _render_frame_bytes()
    mock_build.return_value = seed
    mock_init_gl.return_value = runtime
    proc = mock_subprocess.Popen.return_value
    proc.wait.return_value = 0
    stdin = proc.stdin
    _attach_post_fx_session(runtime)

    written_at_check: list[int] = []

    def verify() -> None:
        written_at_check.append(stdin.write.call_count)
        if fails and len(written_at_check) == 2:
            raise RuntimeError("stopped drawing")

    draw_check.verify.side_effect = verify

    if fails:
        with pytest.raises(RuntimeError, match="stopped drawing"):
            render_mod.render(project)
        assert written_at_check == [9, 19]
        proc.kill.assert_called_once()
    else:
        render_mod.render(project)
        assert written_at_check == [9, 19, 24]
    draw_check.destroy.assert_called_once()
