"""Offline video render: GL frames piped to ffmpeg with project mix audio."""

from __future__ import annotations

import math
import os
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pygame

from cleave.config import (
    VIZ_CONFIG_FILENAME,
    load_config,
    missing_preset_anchor_notification,
    render_fps,
    project_resolution,
)
from cleave.config_schema.project_render import (
    PROJECT_RENDER_FORMAT_LABELS,
    ProjectRenderFormat,
    clamp_hdr_peak_nits,
    clamp_render_fps,
    clamp_sdr_white_nits,
    default_project_render_path,
    render_format_extension,
)
from cleave.config_schema.project_resolution import (
    clamp_resolution_height,
    clamp_resolution_width,
)
from cleave.ffmpeg import available_encoders, ffmpeg_executable
from cleave.paths import default_project_config, resolve_project
from cleave.preset_library import PresetLibrary
from cleave.preset_playlist import scan_all_layers
from cleave.project import load_manifest, manifest_path, mix_path
from cleave.gl_color_format import RGBA8, eight_bit_reason, high_precision_support
from cleave.gl_draw_check import GpuDrawCheck
from cleave.output_encoding import frame_average_light_nits, render_output_encoding
from cleave.render_formats import (
    ffmpeg_render_args,
    render_format_unavailable_reason,
)
from cleave.separate import project_stems_complete, signals_complete
from cleave.viz.app import (
    RenderVisualizerRuntime,
    VisualizerApp,
    build_runtime_base,
    init_gl_resources_render,
)
from cleave.viz.frame_finish import finish_content_frame
from cleave.viz.layer_pipeline import LayerFramePipeline
from cleave.viz.layer_stack import CardPanelCaches, FrameText

_PREPARE_HINT = "run `cleave separate` or `cleave play` first"


def _progress(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


@dataclass(frozen=True)
class RenderResult:
    output_path: Path
    output_width: int
    output_height: int
    mix_filename: str
    render_format: ProjectRenderFormat
    segment: RenderSegment | None = None
    # HDR10 only: the brightest frame-average light level, in nits.
    max_fall_nits: int | None = None


@dataclass(frozen=True)
class RenderSegment:
    start_sec: int
    end_label_sec: int
    end_explicit: bool
    start_frame: int
    end_frame_exclusive: int
    frame_count: int


def _resolve_segment(
    start_sec: int | None,
    end_sec: int | None,
    *,
    duration_sec: float,
    fps: int,
) -> RenderSegment:
    start = 0 if start_sec is None else start_sec
    end_explicit = end_sec is not None
    duration_ceil = math.ceil(duration_sec)
    song_end_frame = math.ceil(duration_sec * fps)

    if start < 0:
        raise ValueError("start must be >= 0")
    if end_explicit and end_sec < 0:
        raise ValueError("end must be >= 0")
    if end_explicit:
        assert end_sec is not None
        if start >= end_sec:
            raise ValueError("start must be less than end")
        if end_sec > duration_ceil:
            raise ValueError(f"end must be <= {duration_ceil}")
        # A whole-second end past the song's last frame stops at the song end,
        # where ffmpeg ends the file (-shortest) and closes its input.
        end_frame_exclusive = min(end_sec * fps, song_end_frame)
        end_label_sec = end_sec
    else:
        end_frame_exclusive = song_end_frame
        end_label_sec = duration_ceil

    start_frame = start * fps
    frame_count = end_frame_exclusive - start_frame
    if start_frame >= end_frame_exclusive:
        raise ValueError("segment produces no frames")

    return RenderSegment(
        start_sec=start,
        end_label_sec=end_label_sec,
        end_explicit=end_explicit,
        start_frame=start_frame,
        end_frame_exclusive=end_frame_exclusive,
        frame_count=frame_count,
    )


def _is_partial_segment(
    segment: RenderSegment,
    *,
    duration_sec: float,
) -> bool:
    if segment.start_sec > 0:
        return True
    if segment.end_explicit and segment.end_label_sec < math.ceil(duration_sec):
        return True
    return False


def _default_output_path(
    project: Path,
    name: str,
    segment: RenderSegment,
    *,
    duration_sec: float,
    render_format: ProjectRenderFormat,
) -> Path:
    return default_project_render_path(
        project,
        name,
        start_sec=segment.start_sec,
        end_sec=segment.end_label_sec,
        duration_sec=duration_sec,
        render_format=render_format,
    )


def _resolve_render_config_path(
    config_override: Path | None, project_dir: Path
) -> Path:
    if config_override is not None:
        path = config_override.expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"config file not found: {path}")
        return path

    path = default_project_config(project_dir)
    if not path.is_file():
        raise FileNotFoundError(
            f"no {VIZ_CONFIG_FILENAME} in {project_dir}; {_PREPARE_HINT}"
        )
    return path


def validate_render_project(
    project_dir: Path | str, *, config: Path | None = None
) -> Path:
    """Ensure *project_dir* is ready for offline render; return resolved path."""
    project = resolve_project(project_dir)

    if not manifest_path(project).is_file():
        raise FileNotFoundError(
            f"no {manifest_path(project).name} in {project}; {_PREPARE_HINT}"
        )

    if not project_stems_complete(project):
        raise FileNotFoundError(f"missing stem wavs in {project}; {_PREPARE_HINT}")

    if not signals_complete(project):
        raise FileNotFoundError(f"no signals.json in {project}; {_PREPARE_HINT}")

    _resolve_render_config_path(config, project)

    audio_path = mix_path(project)
    if not audio_path.is_file():
        raise FileNotFoundError(f"mix audio not found: {audio_path}; {_PREPARE_HINT}")

    return project


def _ffmpeg_popen_kwargs() -> dict[str, object]:
    kwargs: dict[str, object] = {"stdin": subprocess.PIPE}
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    return kwargs


def render(
    project_dir: Path | str,
    *,
    config: Path | None = None,
    output: Path | None = None,
    high_quality: bool = False,
    start_sec: int | None = None,
    end_sec: int | None = None,
    width: int | None = None,
    height: int | None = None,
    fps: int | None = None,
    render_format: ProjectRenderFormat | None = None,
    hdr_peak_nits: int | None = None,
    sdr_white_nits: int | None = None,
    on_progress: Callable[[str, float | None], None] | None = None,
) -> RenderResult:
    """Render project visuals to a video muxed with the project mix audio.

    Format and HDR levels default to the project's ``render:`` settings.
    """
    project = validate_render_project(project_dir, config=config)
    config_path = _resolve_render_config_path(config, project)
    cfg = load_config(config_path, project)
    if width is not None:
        cfg.resolution_width = clamp_resolution_width(width)
    if height is not None:
        cfg.resolution_height = clamp_resolution_height(height)
    if fps is not None:
        cfg.render_fps = clamp_render_fps(fps)
    if render_format is not None:
        cfg.render_format = render_format
    if hdr_peak_nits is not None:
        cfg.render_hdr_peak_nits = clamp_hdr_peak_nits(hdr_peak_nits)
    if sdr_white_nits is not None:
        cfg.render_sdr_white_nits = clamp_sdr_white_nits(sdr_white_nits)

    unavailable = render_format_unavailable_reason(
        cfg.render_format, available_encoders()
    )
    if unavailable is not None:
        raise ValueError(unavailable)

    suffix = render_format_extension(cfg.render_format)
    if output is not None:
        output_path = Path(output).expanduser()
        if output_path.suffix.lower() != suffix:
            label = PROJECT_RENDER_FORMAT_LABELS[cfg.render_format]
            raise ValueError(f"{label} output path must end with {suffix}")

    ffmpeg = ffmpeg_executable()

    audio_path = mix_path(project)
    playlists = scan_all_layers(cfg)
    seed = build_runtime_base(
        cfg, project, audio_path, playlists, PresetLibrary.in_memory()
    )
    missing_anchor = missing_preset_anchor_notification(
        {slot: layer.playlist.current for slot, layer in seed.session.layers.items()},
        seed.session.layer_z_order,
    )
    if missing_anchor is not None:
        print(f"warning: {missing_anchor}", file=sys.stderr)

    output_width, output_height = project_resolution(cfg)

    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    pygame.init()
    try:
        pygame.display.set_mode(
            (output_width, output_height),
            pygame.OPENGL | pygame.HIDDEN,
        )
    except pygame.error as exc:
        pygame.quit()
        raise RuntimeError(f"failed to open OpenGL context: {exc}") from exc

    proc: subprocess.Popen[bytes] | None = None
    runtime: RenderVisualizerRuntime | None = None
    draw_check: GpuDrawCheck | None = None
    try:
        runtime = init_gl_resources_render(
            seed,
            output_width=output_width,
            output_height=output_height,
        )
        if runtime.compositor.color_format is RGBA8:
            eight_bit = render_format_unavailable_reason(
                cfg.render_format,
                available_encoders(),
                eight_bit_reason=eight_bit_reason(
                    cfg.editor.high_precision_rendering,
                    high_precision_support(),
                ),
            )
            if eight_bit is not None:
                raise ValueError(eight_bit)
        app = VisualizerApp(runtime)

        duration_sec = runtime.seed.duration_sec
        fps = render_fps(cfg)
        segment = _resolve_segment(
            start_sec, end_sec, duration_sec=duration_sec, fps=fps
        )
        if output is None:
            output_path = _default_output_path(
                project,
                cfg.project_slug,
                segment,
                duration_sec=duration_sec,
                render_format=cfg.render_format,
            )
        output_path.parent.mkdir(parents=True, exist_ok=True)

        width = output_width
        height = output_height
        frame_count = segment.frame_count
        output = render_output_encoding(
            cfg.render_format,
            peak_nits=cfg.render_hdr_peak_nits,
            sdr_white_nits=cfg.render_sdr_white_nits,
        )
        frame_bytes = width * height * (4 if output.bits == 8 else 8)
        max_fall_nits: float | None = 0.0 if output.transfer == "pq" else None
        audio_duration_sec = frame_count / fps

        cmd = [
            ffmpeg,
            *ffmpeg_render_args(
                cfg.render_format,
                high_quality=high_quality,
                width=width,
                height=height,
                fps=fps,
                audio_path=audio_path,
                audio_start_sec=segment.start_sec,
                audio_duration_sec=audio_duration_sec,
                output_path=output_path,
                hdr_peak_nits=output.peak_nits,
            ),
        ]

        text = FrameText(
            runtime.seed.duration_sec, panel_cache=CardPanelCaches()
        )
        draw_check = GpuDrawCheck()

        encode_message = (
            f"Encoding {frame_count} frames ({width}x{height} @ {fps} fps) "
            f"to {output_path.name}…"
        )
        _progress(encode_message)
        if on_progress is not None:
            on_progress(encode_message, 0.0)
        proc = subprocess.Popen(cmd, **_ffmpeg_popen_kwargs())  # type: ignore[call-arg]
        assert proc.stdin is not None

        last_pct = -1
        for frame_idx in range(frame_count):
            t_sec = (segment.start_frame + frame_idx) / fps
            app.tick_frame(
                t_sec,
                paused=False,
                draw_overlay=False,
                dt_sec=(0.0 if frame_idx == 0 else 1.0 / fps),
                text=text,
            )
            finish_content_frame(
                runtime,
                t_sec,
                text=text,
                output=output,
            )
            if output.bits == 8:
                frame = runtime.compositor.read_rgba_frame()
            else:
                frame = runtime.compositor.read_content_rgba16()
            if len(frame) != frame_bytes:
                raise RuntimeError(
                    f"expected {frame_bytes} frame bytes, got {len(frame)}"
                )
            # Once a second and on the last frame: each check waits for the GPU.
            if (frame_idx + 1) % fps == 0 or frame_idx + 1 == frame_count:
                draw_check.verify()
            if max_fall_nits is not None:
                max_fall_nits = max(
                    max_fall_nits, frame_average_light_nits(frame, width, height)
                )
            proc.stdin.write(frame)
            if on_progress is not None:
                frac = (frame_idx + 1) / frame_count
                pct = int(frac * 100)
                if pct != last_pct or frame_idx + 1 == frame_count:
                    last_pct = pct
                    on_progress(encode_message, frac)

        proc.stdin.close()
        proc.stdin = None
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"ffmpeg exited with status {rc}")
        if on_progress is not None:
            on_progress(encode_message, 1.0)

    finally:
        if draw_check is not None:
            draw_check.destroy()
        if runtime is not None:
            LayerFramePipeline.destroy(runtime.layers, runtime.compositor)
            runtime.compositor.destroy()
            runtime.post_process.destroy()
            runtime.masked_compositor.release()
        if proc is not None and proc.stdin is not None:
            proc.stdin.close()
            proc.kill()
            proc.wait()
        pygame.quit()

    manifest = load_manifest(project)
    partial = _is_partial_segment(segment, duration_sec=duration_sec)
    return RenderResult(
        output_path=output_path.resolve(),
        output_width=width,
        output_height=height,
        mix_filename=manifest.mix_filename,
        render_format=cfg.render_format,
        segment=segment if partial else None,
        max_fall_nits=None if max_fall_nits is None else round(max_fall_nits),
    )
