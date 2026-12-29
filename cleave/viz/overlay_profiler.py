"""Whole-frame timer for the live editor.

**F3** toggles it, and ``CLEAVE_OVERLAY_PROFILE=1`` starts with it on. Section
times are averaged over ``CLEAVE_OVERLAY_PROFILE_INTERVAL`` frames (default 30)
and shown in a panel over the visualiser (``profiler_panel.py``).

Sections nest: a section's time excludes the sections timed inside it, so the
rows add up to the frame, with the untimed remainder reported as Other.

The sections in ``GPU_SECTIONS`` also get a GPU time, from ``GpuTimer``
(``cleave/gl_timer.py`` says how to read one). GPU results arrive a few frames
late and are averaged over the frames that arrived in the window.
"""

from __future__ import annotations

import os
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Iterator

from cleave.gl_timer import GpuTimer
from cleave.viz.overlay_upload import UploadPlan

_DEFAULT_WINDOW_FRAMES = 30

# Section name to panel label, in frame order.
SECTION_LABELS: dict[str, str] = {
    "events": "Events",
    "tick": "Controller ticks",
    "layers": "Visualizer render",
    "mixer_meters": "Mixer meters",
    "readback": "Readback wait",
    "composite": "Composite, post-FX",
    "strip_compose": "Strip compose",
    "strip_upload": "Strip upload",
    "ui_build": "ImGui build",
    "ui_render": "ImGui render",
    "flip": "Flip",
}

# Sections that also get a GPU time: the ones that send the GPU real work.
GPU_SECTIONS = frozenset(
    {"layers", "mixer_meters", "composite", "strip_upload", "ui_render"}
)

_VSYNC_TEXT = {0: "off", 1: "on", -1: "adaptive"}


@dataclass(frozen=True)
class FrameConditions:
    """What the frames were drawn at. Sizes are (width, height) in pixels."""

    window: tuple[int, int]
    # The preview area, and the picture rendered for it.
    preview: tuple[int, int]
    picture: tuple[int, int]
    # ``sdl_window.swap_interval``.
    swap_interval: int | None


@dataclass(frozen=True)
class UploadCounts:
    """Timeline strip texture uploads over one averaging window."""

    skipped: int = 0
    partial: int = 0
    full: int = 0
    texture_reallocs: int = 0


@dataclass(frozen=True)
class FrameReport:
    """Averages over one window of frames. Times are milliseconds per frame."""

    frames: int
    frame_ms: float
    sections: tuple[tuple[str, float], ...]
    uploads: UploadCounts = UploadCounts()
    pm_fps: int | None = None
    # GPU milliseconds by section; None when no result arrived in the window.
    gpu_sections: dict[str, float] | None = None
    conditions: FrameConditions | None = None

    @property
    def other_ms(self) -> float:
        """Frame time no section covers."""
        return max(0.0, self.frame_ms - sum(ms for _name, ms in self.sections))

    @property
    def fps(self) -> float:
        return 1000.0 / self.frame_ms if self.frame_ms > 0.0 else 0.0


def _size_text(size: tuple[int, int]) -> str:
    return f"{size[0]}x{size[1]}"


def _condition_rows(conditions: FrameConditions) -> list[tuple[str, str, str]]:
    interval = conditions.swap_interval
    vsync = "unknown" if interval is None else _VSYNC_TEXT.get(interval, str(interval))
    return [
        ("Window", _size_text(conditions.window), ""),
        ("Preview", _size_text(conditions.preview), ""),
        ("Picture", _size_text(conditions.picture), ""),
        ("Vsync", vsync, ""),
    ]


def report_rows(report: FrameReport | None) -> list[tuple[str, str, str]]:
    """Panel rows as ``(label, value, GPU time)``; a pending first window says so."""
    if report is None:
        return [("Frame", "measuring", "")]
    gpu = report.gpu_sections
    rows = [
        ("", "CPU", "GPU" if gpu is not None else "GPU n/a"),
        (
            "Frame",
            f"{report.frame_ms:.2f} ms  {report.fps:.0f} fps",
            "" if gpu is None else f"{sum(gpu.values()):.2f} ms",
        ),
    ]
    for name, ms in report.sections:
        gpu_text = "" if gpu is None or name not in gpu else f"{gpu[name]:.2f} ms"
        rows.append((SECTION_LABELS[name], f"{ms:.2f} ms", gpu_text))
    rows.append(("Other", f"{report.other_ms:.2f} ms", ""))
    uploads = report.uploads
    upload_text = (
        f"skip {uploads.skipped}  part {uploads.partial}  full {uploads.full}"
    )
    if uploads.texture_reallocs:
        upload_text += f"  realloc {uploads.texture_reallocs}"
    rows.append((f"Strip uploads / {report.frames}", upload_text, ""))
    if report.pm_fps is not None:
        rows.append(("projectM target", f"{report.pm_fps} fps", ""))
    if report.conditions is not None:
        rows.extend(_condition_rows(report.conditions))
    return rows


@dataclass
class OverlayProfiler:
    enabled: bool
    window_frames: int = _DEFAULT_WINDOW_FRAMES
    # None leaves GPU times out.
    gpu_timer: GpuTimer | None = None
    report: FrameReport | None = field(default=None, init=False)
    _section_ms: dict[str, float] = field(default_factory=dict, init=False, repr=False)
    # Time spent in child sections, one entry per open section.
    _open: list[float] = field(default_factory=list, init=False, repr=False)
    _frames: int = field(default=0, init=False, repr=False)
    _window_start: float | None = field(default=None, init=False, repr=False)
    _uploads: dict[str, int] = field(default_factory=dict, init=False, repr=False)
    _pm_fps: int | None = field(default=None, init=False, repr=False)
    # Bumped by toggle, so a section open across a toggle (F3 is read inside
    # the events section) drops its time instead of popping a cleared stack.
    _generation: int = field(default=0, init=False, repr=False)
    _gpu_ms: dict[str, float] = field(default_factory=dict, init=False, repr=False)
    _gpu_frames: int = field(default=0, init=False, repr=False)
    _conditions: FrameConditions | None = field(default=None, init=False, repr=False)

    @classmethod
    def from_env(cls) -> OverlayProfiler:
        enabled = os.environ.get("CLEAVE_OVERLAY_PROFILE", "") == "1"
        window = _DEFAULT_WINDOW_FRAMES
        raw_window = os.environ.get("CLEAVE_OVERLAY_PROFILE_INTERVAL")
        if raw_window is not None:
            window = max(1, int(raw_window))
        return cls(enabled=enabled, window_frames=window, gpu_timer=GpuTimer())

    def note_projectm_fps(self, target: int) -> None:
        self._pm_fps = target

    def note_conditions(self, conditions: FrameConditions) -> None:
        self._conditions = conditions

    def note_upload_plan(self, plan: UploadPlan) -> None:
        if not self.enabled:
            return
        key = {"skip": "skipped", "partial": "partial", "full": "full"}.get(plan.mode)
        if key is not None:
            self._uploads[key] = self._uploads.get(key, 0) + 1

    def note_texture_reallocs(self, count: int) -> None:
        if self.enabled and count:
            self._uploads["texture_reallocs"] = (
                self._uploads.get("texture_reallocs", 0) + count
            )

    @contextmanager
    def time_section(self, name: str) -> Iterator[None]:
        if name not in SECTION_LABELS:
            raise ValueError(f"unknown frame timer section: {name!r}")
        if not self.enabled:
            yield
            return
        start = time.perf_counter()
        generation = self._generation
        self._open.append(0.0)
        gpu = self.gpu_timer if name in GPU_SECTIONS else None
        if gpu is not None:
            gpu.begin(name)
        try:
            yield
        finally:
            if self.enabled and generation == self._generation:
                if gpu is not None:
                    gpu.end()
                self._close_section(name, start)

    def _close_section(self, name: str, start: float) -> None:
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        inner_ms = self._open.pop()
        self._section_ms[name] = (
            self._section_ms.get(name, 0.0) + elapsed_ms - inner_ms
        )
        if self._open:
            self._open[-1] += elapsed_ms

    def end_frame(self) -> None:
        """Mark a frame boundary. Call once per frame, after the flip."""
        if not self.enabled:
            return
        now = time.perf_counter()
        if self._window_start is None:
            # First boundary since it was switched on: sections so far are a
            # partial frame.
            self._reset_window(now)
            if self.gpu_timer is not None:
                self.gpu_timer.reset()
            return
        if self.gpu_timer is not None:
            for times in self.gpu_timer.end_frame():
                self._gpu_frames += 1
                for name, ms in times.items():
                    self._gpu_ms[name] = self._gpu_ms.get(name, 0.0) + ms
        self._frames += 1
        if self._frames < self.window_frames:
            return
        frames = self._frames
        self.report = FrameReport(
            frames=frames,
            frame_ms=(now - self._window_start) * 1000.0 / frames,
            sections=tuple(
                (name, self._section_ms.get(name, 0.0) / frames)
                for name in SECTION_LABELS
            ),
            uploads=UploadCounts(**self._uploads),
            pm_fps=self._pm_fps,
            gpu_sections=(
                {name: ms / self._gpu_frames for name, ms in self._gpu_ms.items()}
                if self._gpu_frames
                else None
            ),
            conditions=self._conditions,
        )
        self._reset_window(now)

    def toggle(self) -> None:
        self.enabled = not self.enabled
        self._generation += 1
        self.report = None
        self._open.clear()
        self._reset_window(None)
        self.release()

    def release(self) -> None:
        """Free the GPU queries. Call with the GL context current."""
        if self.gpu_timer is not None:
            self.gpu_timer.reset()

    def _reset_window(self, start: float | None) -> None:
        self._window_start = start
        self._frames = 0
        self._section_ms.clear()
        self._uploads.clear()
        self._gpu_ms.clear()
        self._gpu_frames = 0
