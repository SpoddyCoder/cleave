"""Tests for the live editor's frame timer."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from cleave.viz.overlay_profiler import (
    SECTION_LABELS,
    GPU_SECTIONS,
    FrameConditions,
    FrameReport,
    OverlayProfiler,
    UploadCounts,
    report_rows,
)
from cleave.viz.overlay_upload import UploadPlan

_CLOCK = "cleave.viz.overlay_profiler.time.perf_counter"


def _plan(mode: str) -> UploadPlan:
    return UploadPlan(
        mode=mode,  # type: ignore[arg-type]
        dirty_rects=(),
        active_size=(100, 50),
        screen_rect=(0, 0, 100, 50),
    )


def test_from_env_disabled_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CLEAVE_OVERLAY_PROFILE", raising=False)
    monkeypatch.delenv("CLEAVE_OVERLAY_PROFILE_INTERVAL", raising=False)
    profiler = OverlayProfiler.from_env()
    assert profiler.enabled is False
    assert profiler.window_frames == 30


def test_from_env_enabled_with_custom_window(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CLEAVE_OVERLAY_PROFILE", "1")
    monkeypatch.setenv("CLEAVE_OVERLAY_PROFILE_INTERVAL", "120")
    profiler = OverlayProfiler.from_env()
    assert profiler.enabled is True
    assert profiler.window_frames == 120


def test_unknown_section_raises() -> None:
    profiler = OverlayProfiler(enabled=True)
    with pytest.raises(ValueError, match="unknown frame timer section"):
        with profiler.time_section("not_a_section"):
            pass


def test_report_averages_sections_over_the_window() -> None:
    profiler = OverlayProfiler(enabled=True, window_frames=2)
    # Boundary at 0, then two 10 ms frames, each with 2 ms of events.
    ticks = [0.0, 0.001, 0.003, 0.010, 0.011, 0.013, 0.020]
    with patch(_CLOCK, side_effect=ticks):
        profiler.end_frame()
        for _ in range(2):
            with profiler.time_section("events"):
                pass
            profiler.end_frame()

    report = profiler.report
    assert report is not None
    assert report.frames == 2
    assert report.frame_ms == pytest.approx(10.0)
    assert report.fps == pytest.approx(100.0)
    assert dict(report.sections)["events"] == pytest.approx(2.0)
    assert report.other_ms == pytest.approx(8.0)
    assert [name for name, _ms in report.sections] == list(SECTION_LABELS)


def test_nested_section_time_is_not_counted_twice() -> None:
    profiler = OverlayProfiler(enabled=True, window_frames=1)
    # build opens at 1 ms, render runs 2..5 ms, build closes at 6 ms.
    ticks = [0.0, 0.001, 0.002, 0.005, 0.006, 0.010]
    with patch(_CLOCK, side_effect=ticks):
        profiler.end_frame()
        with profiler.time_section("ui_build"):
            with profiler.time_section("ui_render"):
                pass
        profiler.end_frame()

    assert profiler.report is not None
    sections = dict(profiler.report.sections)
    assert sections["ui_build"] == pytest.approx(2.0)
    assert sections["ui_render"] == pytest.approx(3.0)
    assert profiler.report.other_ms == pytest.approx(5.0)


def test_sections_before_the_first_boundary_are_dropped() -> None:
    profiler = OverlayProfiler(enabled=True, window_frames=1)
    with patch(_CLOCK, side_effect=[0.0, 0.004, 0.005, 0.010]):
        with profiler.time_section("flip"):
            pass
        profiler.end_frame()
        profiler.end_frame()

    assert profiler.report is not None
    assert dict(profiler.report.sections)["flip"] == 0.0


def test_disabled_profiler_reports_nothing() -> None:
    profiler = OverlayProfiler(enabled=False, window_frames=1)
    with profiler.time_section("events"):
        pass
    profiler.note_upload_plan(_plan("full"))
    profiler.end_frame()
    profiler.end_frame()
    assert profiler.report is None


def test_upload_counts_cover_the_window() -> None:
    profiler = OverlayProfiler(enabled=True, window_frames=1)
    profiler.end_frame()
    profiler.note_upload_plan(_plan("skip"))
    profiler.note_upload_plan(_plan("skip"))
    profiler.note_upload_plan(_plan("partial"))
    profiler.note_upload_plan(_plan("full"))
    profiler.note_texture_reallocs(0)
    profiler.note_texture_reallocs(2)
    profiler.note_projectm_fps(45)
    profiler.end_frame()

    assert profiler.report is not None
    assert profiler.report.uploads == UploadCounts(
        skipped=2, partial=1, full=1, texture_reallocs=2
    )
    assert profiler.report.pm_fps == 45

    profiler.end_frame()
    assert profiler.report.uploads == UploadCounts()


def test_toggle_clears_the_report() -> None:
    profiler = OverlayProfiler(enabled=True, window_frames=1)
    profiler.end_frame()
    profiler.end_frame()
    assert profiler.report is not None

    profiler.toggle()
    assert profiler.enabled is False
    assert profiler.report is None

    profiler.toggle()
    assert profiler.enabled is True
    assert profiler.report is None


def test_report_rows_pending() -> None:
    assert report_rows(None) == [("Frame", "measuring", "")]


def test_report_rows_list_every_section_then_other() -> None:
    report = FrameReport(
        frames=30,
        frame_ms=float(len(SECTION_LABELS) + 1),
        sections=tuple((name, 1.0) for name in SECTION_LABELS),
        uploads=UploadCounts(skipped=28, partial=2, texture_reallocs=1),
        pm_fps=60,
    )
    rows = report_rows(report)

    sections = len(SECTION_LABELS)
    frame_ms = sections + 1
    assert rows[0] == ("", "CPU", "GPU n/a")
    rows = rows[1:]
    assert rows[0] == ("Frame", f"{frame_ms:.2f} ms  {1000 / frame_ms:.0f} fps", "")
    assert [label for label, _value, _gpu in rows[1 : 1 + sections]] == list(
        SECTION_LABELS.values()
    )
    assert rows[1 + sections] == ("Other", "1.00 ms", "")
    assert rows[2 + sections] == (
        "Strip uploads / 30",
        "skip 28  part 2  full 0  realloc 1",
        "",
    )
    assert rows[3 + sections] == ("projectM target", "60 fps", "")


def test_toggle_inside_an_open_section_does_not_break_it() -> None:
    """F3 is read inside the events section, so it toggles mid-section."""
    profiler = OverlayProfiler(enabled=True)
    with profiler.time_section("events"):
        profiler.toggle()
    assert not profiler.enabled
    profiler.toggle()
    with profiler.time_section("tick"):
        with profiler.time_section("events"):
            profiler.toggle()
            profiler.toggle()
    with profiler.time_section("events"):
        pass
    profiler.end_frame()
    with profiler.time_section("events"):
        pass
    profiler.end_frame()


class _FakeGpuTimer:
    """Records calls; each finished frame reports the given times."""

    def __init__(self, times: dict[str, float]) -> None:
        self.times = times
        self.calls: list[str] = []

    def begin(self, name: str) -> None:
        self.calls.append(name)

    def end(self) -> None:
        self.calls.append("end")

    def end_frame(self) -> list[dict[str, float]]:
        return [self.times]

    def reset(self) -> None:
        self.calls.append("reset")


def test_gpu_times_cover_only_gpu_sections() -> None:
    timer = _FakeGpuTimer({"layers": 3.0, "composite": 1.5})
    profiler = OverlayProfiler(enabled=True, window_frames=2, gpu_timer=timer)
    profiler.end_frame()
    timer.calls.clear()
    for _ in range(2):
        with profiler.time_section("events"):
            pass
        with profiler.time_section("layers"):
            pass
        profiler.end_frame()

    assert "events" not in GPU_SECTIONS
    assert timer.calls == ["layers", "end"] * 2
    assert profiler.report is not None
    assert profiler.report.gpu_sections == {"layers": 3.0, "composite": 1.5}
    rows = {label: gpu for label, _value, gpu in report_rows(profiler.report)}
    assert rows["Frame"] == "4.50 ms"
    assert rows["Visualizer render"] == "3.00 ms"
    assert rows["Events"] == ""


def test_toggle_off_inside_a_gpu_section_frees_the_queries() -> None:
    timer = _FakeGpuTimer({})
    profiler = OverlayProfiler(enabled=True, gpu_timer=timer)
    with profiler.time_section("layers"):
        profiler.toggle()
    assert timer.calls == ["layers", "reset"]


def test_report_rows_show_the_conditions() -> None:
    report = FrameReport(
        frames=1,
        frame_ms=10.0,
        sections=(),
        conditions=FrameConditions(
            window=(5120, 1440), preview=(4000, 1000), picture=(1920, 1080), swap_interval=0
        ),
    )
    assert report_rows(report)[-4:] == [
        ("Window", "5120x1440", ""),
        ("Preview", "4000x1000", ""),
        ("Picture", "1920x1080", ""),
        ("Vsync", "off", ""),
    ]


def test_the_dev_tools_row_and_f3_are_one_switch() -> None:
    from cleave.viz.row_kinds import RowDescriptor, RowKind
    from cleave.viz.row_spec import format_row_value, row_spec
    from cleave.viz.settings_controls import SettingsControls
    from tests.support.viz import make_controls

    controls = make_controls(("layer_1",))
    profiler = OverlayProfiler(enabled=False)
    controls.settings = SettingsControls(
        controls.session, controls.cfg, overlay_profiler=profiler
    )
    editor = controls.cfg.editor
    desc = RowDescriptor(RowKind.SETTINGS_DEV_TOOLS_FRAME_TIMER)
    step = row_spec(desc.kind).apply_horizontal
    assert step is not None

    def shown() -> str:
        return format_row_value(controls.build_view_state(paused=False), desc)

    assert shown() == "off"
    step(controls, desc, True, False)
    assert profiler.enabled and shown() == "on"
    # Stepping towards the end it is already at changes nothing.
    step(controls, desc, True, False)
    assert profiler.enabled
    # F3 toggles the profiler itself, and the row follows.
    profiler.toggle()
    assert shown() == "off"
    # It is for this session only.
    assert controls.cfg.editor == editor
