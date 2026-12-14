from __future__ import annotations

import io
import json
import threading
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from cleave import update_check
from cleave.config_schema.update_check import UpdateCheckState
from cleave.update_check import (
    CHECK_INTERVAL,
    ReleaseInfo,
    UpdateCheckError,
    UpdateCheckJob,
    about_line,
    fetch_latest_release,
    is_newer,
    launch_check_due,
    offered_version,
    parse_release,
    parse_version,
    record_check,
    release_page_url,
    release_summary,
)
from cleave.user_config import (
    persist_update_check_state,
    reset_to_fresh_install,
    saved_update_check_state,
)

NOW = datetime(2026, 12, 14, 9, 30, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("v0.6.0", (0, 6, 0)),
        ("0.10.2", (0, 10, 2)),
        (" v1.0.0 ", (1, 0, 0)),
        ("v0.6", None),
        ("v0.6.0-rc1", None),
        ("0.5.0.dev0", None),
        ("latest", None),
    ],
)
def test_parse_version(text: str, expected: tuple[int, int, int] | None) -> None:
    assert parse_version(text) == expected


@pytest.mark.parametrize(
    ("candidate", "current", "newer"),
    [
        ("0.6.0", "0.5.0", True),
        ("0.5.1", "0.5.0", True),
        ("1.0.0", "0.99.99", True),
        ("0.10.0", "0.9.0", True),  # numeric, not text, order
        ("0.5.0", "0.5.0", False),
        ("0.4.0", "0.5.0", False),
        ("0.9.0", "0.10.0", False),
        # A dev build compares as the release it is heading for.
        ("0.5.0", "0.5.0.dev0", False),
        ("0.5.1", "0.5.0.dev0", True),
        ("v0.6.0", "0.5.0", True),
        ("garbage", "0.5.0", False),
    ],
)
def test_is_newer(candidate: str, current: str, newer: bool) -> None:
    assert is_newer(candidate, current) is newer


def test_launch_check_due_once_a_day() -> None:
    assert launch_check_due(UpdateCheckState(), NOW)
    checked = UpdateCheckState(last_checked=NOW)
    assert not launch_check_due(checked, NOW)
    assert not launch_check_due(checked, NOW + CHECK_INTERVAL - timedelta(seconds=1))
    assert launch_check_due(checked, NOW + CHECK_INTERVAL)
    assert launch_check_due(checked, NOW + timedelta(days=30))


def test_launch_check_due_when_the_clock_went_back() -> None:
    checked = UpdateCheckState(last_checked=NOW)
    assert launch_check_due(checked, NOW - timedelta(hours=1))


def test_record_check_keeps_a_skipped_version() -> None:
    state = UpdateCheckState(dismissed_version="0.6.0")
    after = record_check(state, ReleaseInfo("0.7.0", "Faster"), NOW)
    assert after == UpdateCheckState(
        last_checked=NOW,
        latest_version="0.7.0",
        release_summary="Faster",
        dismissed_version="0.6.0",
    )


def test_offered_version_hides_older_and_skipped_releases() -> None:
    assert offered_version(UpdateCheckState(), "0.5.0") is None
    assert offered_version(UpdateCheckState(latest_version="0.6.0"), "0.5.0") == "0.6.0"
    assert offered_version(UpdateCheckState(latest_version="0.5.0"), "0.5.0") is None
    skipped = UpdateCheckState(latest_version="0.6.0", dismissed_version="0.6.0")
    assert offered_version(skipped, "0.5.0") is None
    # A newer release than the one skipped shows again.
    newer = UpdateCheckState(latest_version="0.7.0", dismissed_version="0.6.0")
    assert offered_version(newer, "0.5.0") == "0.7.0"


def test_release_page_url() -> None:
    assert release_page_url("0.6.0") == (
        "https://github.com/SpoddyCoder/cleave/releases/tag/v0.6.0"
    )


def test_release_summary_takes_the_first_line_as_plain_text() -> None:
    body = (
        "## What's new\n"
        "\n"
        "### Added\n"
        "\n"
        "- **Help > User guide** opens the [guide](https://example.com) in `your` browser.\n"
        "- Another thing.\n"
    )
    assert release_summary(body) == "Help > User guide opens the guide in your browser."
    assert release_summary(None) is None
    assert release_summary("### Added\n\n") is None


def test_release_summary_shortens_a_long_line_at_a_word() -> None:
    summary = release_summary("word " * 60)
    assert summary is not None
    assert len(summary) <= update_check.SUMMARY_MAX_CHARS
    assert summary.endswith("word…")


def test_parse_release() -> None:
    release = parse_release({"tag_name": "v0.6.0", "body": "- New stuff"})
    assert release == ReleaseInfo("0.6.0", "New stuff")
    with pytest.raises(UpdateCheckError):
        parse_release({"tag_name": "nightly"})
    with pytest.raises(UpdateCheckError):
        parse_release({"body": "no tag"})
    with pytest.raises(UpdateCheckError):
        parse_release([])


class _Response(io.BytesIO):
    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()


def test_fetch_latest_release_reads_github(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[object] = []

    def fake_urlopen(request: object, timeout: float) -> _Response:
        seen.append(request)
        payload = {"tag_name": "v0.6.0", "body": "- Shiny"}
        return _Response(json.dumps(payload).encode("utf-8"))

    monkeypatch.setattr(update_check.urllib.request, "urlopen", fake_urlopen)
    assert fetch_latest_release() == ReleaseInfo("0.6.0", "Shiny")
    assert seen[0].full_url == update_check.LATEST_RELEASE_API  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    "failure",
    [
        urllib.error.URLError("offline"),
        urllib.error.HTTPError("u", 403, "rate limited", {}, None),  # type: ignore[arg-type]
        TimeoutError("slow"),
    ],
)
def test_fetch_latest_release_turns_network_failures_into_one_error(
    monkeypatch: pytest.MonkeyPatch, failure: Exception
) -> None:
    def fake_urlopen(_request: object, timeout: float) -> _Response:
        raise failure

    monkeypatch.setattr(update_check.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(UpdateCheckError):
        fetch_latest_release()


def test_fetch_latest_release_rejects_bad_json(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        update_check.urllib.request,
        "urlopen",
        lambda _request, timeout: _Response(b"<html>"),
    )
    with pytest.raises(UpdateCheckError):
        fetch_latest_release()


def _wait(job: UpdateCheckJob):
    for _ in range(200):
        outcome = job.poll()
        if outcome is not None:
            return outcome
        threading.Event().wait(0.01)
    raise AssertionError("check did not finish")


def test_job_runs_once_at_a_time_and_hands_back_the_outcome() -> None:
    gate = threading.Event()

    def fetch() -> ReleaseInfo:
        gate.wait(2)
        return ReleaseInfo("0.6.0")

    job = UpdateCheckJob(fetch)
    assert job.start()
    assert job.running
    assert not job.start()
    assert job.poll() is None
    gate.set()
    outcome = _wait(job)
    assert outcome.release == ReleaseInfo("0.6.0")
    assert not job.running
    assert job.poll() is None


def test_job_reports_any_failure() -> None:
    def fetch() -> ReleaseInfo:
        raise RuntimeError("boom")

    job = UpdateCheckJob(fetch)
    job.start()
    outcome = _wait(job)
    assert outcome.release is None
    assert outcome.error == "boom"


def test_about_line() -> None:
    assert about_line(UpdateCheckState(), "0.5.0") is None
    newer = UpdateCheckState(last_checked=NOW, latest_version="0.6.0")
    line = about_line(newer, "0.5.0")
    assert line is not None
    assert line.startswith("Update available: v0.6.0 (checked ")
    assert "Dec 2026" in line
    same = UpdateCheckState(last_checked=NOW, latest_version="0.5.0")
    same_line = about_line(same, "0.5.0.dev0")
    assert same_line is not None
    assert same_line.startswith("Latest release: v0.5.0 (checked ")


def test_state_round_trips_through_the_user_config(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump({"editor": {"ui_scale": 125}}), encoding="utf-8")
    assert saved_update_check_state(path) == UpdateCheckState()

    state = UpdateCheckState(
        last_checked=NOW,
        latest_version="0.6.0",
        release_summary="Shiny",
        dismissed_version="0.5.1",
    )
    persist_update_check_state(state, path)
    assert saved_update_check_state(path) == state
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert data["editor"] == {"ui_scale": 125}
    assert data["update_check"]["last_checked"] == "2026-12-14T09:30:00+00:00"


def test_empty_state_writes_an_empty_section(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    persist_update_check_state(UpdateCheckState(), path)
    assert yaml.safe_load(path.read_text(encoding="utf-8"))["update_check"] == {}


def test_unreadable_state_falls_back_to_never_checked(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text(
        yaml.safe_dump({"update_check": {"last_checked": "yesterday"}}),
        encoding="utf-8",
    )
    assert saved_update_check_state(path) == UpdateCheckState()


def test_fresh_install_forgets_the_last_check(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    persist_update_check_state(UpdateCheckState(latest_version="0.6.0"), path)
    reset_to_fresh_install(path)
    assert saved_update_check_state(path) == UpdateCheckState()
