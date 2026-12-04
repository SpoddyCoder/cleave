"""Tests for the checker protocol, load-error rule, estimates, and settings."""

from __future__ import annotations

from pathlib import Path

import pytest

from cleave.config_schema.preset_screening import (
    ScreeningSettings,
    dump_screening_section,
    parse_screening_section,
)
from cleave.preset_screening.estimate import (
    DEFAULT_SECONDS_PER_PRESET,
    STARTUP_SEC,
    estimate_scan,
    format_duration,
    learned_rates,
    remaining_seconds,
)
from cleave.preset_screening.protocol import (
    CheckOutcome,
    CheckRequest,
    PresetJob,
    ProtocolError,
    WorkerEvent,
    decode_event,
    decode_job,
    decode_request,
    encode_event,
    encode_job,
    encode_request,
)
from cleave.preset_screening.runner import SHADER_ERROR_PREFIX, load_error_outcome
from cleave.preset_screening.scan import CheckJob, ScanWork
from cleave.projectm import (
    PROJECTM_LOG_LEVEL_ERROR,
    PROJECTM_LOG_LEVEL_WARN,
    ProjectMLogLine,
)


def test_request_and_events_round_trip() -> None:
    request = CheckRequest(
        checks=("load_error", "too_dark", "whiteout", "faded"),
        texture_paths=("/t",),
        dark_level=0.15,
        dark_share=0.8,
        white_share=0.95,
        white_run_sec=3.0,
        faded_brightness=0.45,
        faded_contrast=0.08,
        faded_share=0.8,
    )
    assert decode_request(encode_request(request)) == request
    job = PresetJob("a" * 32, "/p/a.milk")
    assert decode_job(encode_job(job)) == job
    with pytest.raises(ProtocolError):
        decode_job('{"hash": "a"}')
    event = WorkerEvent(
        "result",
        hash="a" * 32,
        outcomes=(CheckOutcome("load_error", False, "parse error"),),
        elapsed=0.25,
    )
    assert decode_event(encode_event(event)) == event
    assert decode_event(encode_event(WorkerEvent("ready", message="4.2"))).message == "4.2"


@pytest.mark.parametrize(
    "line",
    ["not json", '{"type": "boom"}', '{"type": "result", "outcomes": [{"check": "x"}]}'],
)
def test_bad_lines_raise(line: str) -> None:
    with pytest.raises(ProtocolError):
        decode_event(line)


def test_load_error_rule() -> None:
    assert load_error_outcome("Could not parse", ()) == CheckOutcome(
        "load_error", False, "Could not parse"
    )
    lines = (
        ProjectMLogLine(PROJECTM_LOG_LEVEL_ERROR, "shader failed to compile"),
        ProjectMLogLine(PROJECTM_LOG_LEVEL_WARN, "missing texture"),
    )
    outcome = load_error_outcome(None, lines)
    assert outcome.passed
    assert outcome.detail == f"{SHADER_ERROR_PREFIX}shader failed to compile; missing texture"


def _work(*checks: tuple[str, ...]) -> ScanWork:
    jobs = tuple(CheckJob(PresetJob(str(i), f"/{i}.milk"), c) for i, c in enumerate(checks))
    pending: dict = {}
    for job in jobs:
        for check in job.checks:
            pending[check] = pending.get(check, 0) + 1
    return ScanWork(jobs=jobs, pending=pending)


def test_estimate_counts_unchecked_presets_and_uses_learned_rates() -> None:
    work = _work(*[("load_error",)] * 100)
    default = estimate_scan(work, {})
    rate = DEFAULT_SECONDS_PER_PRESET["load_error"]
    assert default.total == pytest.approx(100 * rate + STARTUP_SEC)
    assert default.per_check["load_error"] == pytest.approx(100 * rate + STARTUP_SEC)
    learned = learned_rates({}, work, checked=100, elapsed=STARTUP_SEC + 20.0)
    assert learned == {"load_error": pytest.approx(0.2)}
    assert estimate_scan(work, learned).total == pytest.approx(20.0 + STARTUP_SEC)
    assert learned_rates({}, work, checked=5, elapsed=10.0) == {}
    assert estimate_scan(_work(), {}).total == 0.0


def test_remaining_and_format() -> None:
    assert remaining_seconds(10, 110, 20.0, 1.0) == pytest.approx(200.0)
    assert remaining_seconds(0, 10, 0.0, 1.5) == pytest.approx(15.0)
    assert format_duration(20) == "under a minute"
    assert format_duration(6 * 60) == "about 6 min"
    assert format_duration(80 * 60) == "about 1 h 20 min"
    assert format_duration(120 * 60) == "about 2 h"


def test_settings_section_round_trip() -> None:
    settings = ScreeningSettings(
        vet_load_errors=True,
        vet_too_dark=True,
        vet_whiteout=True,
        vet_faded=True,
        dark_level="murky",
        dark_threshold=60,
        whiteout_threshold=75,
        whiteout_duration=8,
        faded_brightness=60,
        faded_contrast=12,
        faded_threshold=55,
        rates={"load_error": 0.07},
    )
    data = {"preset_screening": dump_screening_section(settings)}
    assert parse_screening_section(data) == settings
    assert parse_screening_section({}) == ScreeningSettings()
    with pytest.raises(ValueError):
        parse_screening_section({"preset_screening": {"rates": {"load_error": -1}}})


def test_audio_clip_gives_one_frame_of_stereo() -> None:
    from cleave.preset_screening.audio import clip_path, frame_pcm

    assert Path(clip_path()).is_file()
    assert frame_pcm(0, 30).shape == (44100 // 30 * 2,)


def test_cache_keys_follow_the_threshold_settings() -> None:
    from cleave.preset_screening.checks import cache_key

    normal = ScreeningSettings()
    assert cache_key("too_dark", "4.2", normal).endswith(":vis0.15:dark0.9")
    assert cache_key("whiteout", "4.2", normal).endswith(":white0.9:run5")
    assert cache_key("faded", "4.2", normal).endswith(":bright0.45:contrast0.08:faded0.7")
    for changed, check in (
        (ScreeningSettings(dark_threshold=80), "too_dark"),
        (ScreeningSettings(whiteout_duration=3), "whiteout"),
        (ScreeningSettings(faded_brightness=50), "faded"),
        (ScreeningSettings(faded_contrast=10), "faded"),
        (ScreeningSettings(faded_threshold=50), "faded"),
    ):
        assert cache_key(check, "4.2", changed) != cache_key(check, "4.2", normal)
    strict = ScreeningSettings(dark_level="dim")
    assert cache_key("too_dark", "4.2", normal) != cache_key("too_dark", "4.2", strict)
    assert cache_key("load_error", "4.2", normal) == cache_key("load_error", "4.2", strict)
    white = ScreeningSettings(whiteout_threshold=95)
    assert cache_key("whiteout", "4.2", normal) != cache_key("whiteout", "4.2", white)
    assert cache_key("too_dark", "4.2", normal) == cache_key("too_dark", "4.2", white)


def test_timeout_budget_covers_the_render_window() -> None:
    from cleave.preset_screening.checks import timeout_for

    assert timeout_for(("load_error",)) == 15.0
    assert timeout_for(("load_error", "too_dark")) == 35.0
    assert timeout_for(("load_error", "too_dark", "whiteout")) == 45.0
    assert timeout_for(("load_error", "faded")) == 45.0


@pytest.mark.parametrize(
    "section",
    [
        {"dark_level": "harsh"},
        {"whiteout_threshold": 50},
        {"whiteout_threshold": 100},
        {"whiteout_threshold": 0.9},
        {"whiteout_threshold": True},
        {"dark_threshold": 45},
        {"dark_threshold": 101},
        {"whiteout_duration": 1},
        {"whiteout_duration": 11},
        {"faded_brightness": 15},
        {"faded_brightness": 95},
        {"faded_contrast": 1},
        {"faded_contrast": 21},
        {"faded_threshold": 45},
        {"faded_threshold": 0.8},
    ],
)
def test_settings_reject_bad_thresholds(section: dict) -> None:
    with pytest.raises(ValueError):
        parse_screening_section({"preset_screening": section})


def test_the_whiteout_window_holds_the_longest_run() -> None:
    from cleave.config_schema.preset_screening import WHITEOUT_DURATION_MAX
    from cleave.preset_screening.whiteout import WHITE_END_SEC, WHITE_SKIP_SEC

    assert WHITE_END_SEC - WHITE_SKIP_SEC >= WHITEOUT_DURATION_MAX
