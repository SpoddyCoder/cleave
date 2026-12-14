from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest

from cleave.config_schema.update_check import UpdateCheckState
from cleave.update_check import CheckOutcome, ReleaseInfo, release_page_url
from cleave.viz import system_clipboard
from cleave.viz.modal import ButtonRole, ModalOption
from cleave.viz.update_controls import (
    CHECK_FAILED_TITLE,
    CHECKING,
    COPY_LINK_LABEL,
    LATER_LABEL,
    LINK_COPIED,
    OPEN_LABEL,
    SKIP_LABEL,
    UP_TO_DATE_TITLE,
    UpdateNotice,
    available_title,
    available_toast,
)

NOW = datetime(2026, 12, 14, 9, 30, tzinfo=timezone.utc)


class FakeJob:
    """A check that finishes when the test says so."""

    def __init__(self) -> None:
        self.starts = 0
        self.running = False
        self._outcome: CheckOutcome | None = None

    def start(self) -> bool:
        if self.running:
            return False
        self.starts += 1
        self.running = True
        return True

    def finish(self, outcome: CheckOutcome) -> None:
        self._outcome = outcome

    def poll(self) -> CheckOutcome | None:
        outcome, self._outcome = self._outcome, None
        if outcome is not None:
            self.running = False
        return outcome


class Harness:
    def __init__(
        self,
        state: UpdateCheckState = UpdateCheckState(),
        *,
        enabled: bool = True,
        release_build: bool = True,
        current: str = "0.5.0",
        open_url: Callable[[str], None] | None = None,
    ) -> None:
        self.modal = MagicMock()
        self.modal.active = False
        self.toasts: list[str] = []
        self.saved: list[UpdateCheckState] = []
        self.opened: list[str] = []
        self.job = FakeJob()
        self.notice = UpdateNotice(
            self.modal,
            on_notification=self.toasts.append,
            launch_check_enabled=lambda: enabled,
            release_build=release_build,
            job=self.job,  # type: ignore[arg-type]
            load_state=lambda: state,
            save_state=self.saved.append,
            open_url=open_url or self.opened.append,
            now=lambda: NOW,
            current_version=current,
            version_label=lambda: f"v{current}",
        )

    def finish(self, release: ReleaseInfo | None) -> None:
        self.job.finish(
            CheckOutcome(release=release, error=None if release else "offline")
        )
        self.notice.tick()


@pytest.fixture
def clipboard() -> Iterator[system_clipboard.MemoryClipboard]:
    board = system_clipboard.MemoryClipboard()
    system_clipboard.set_backend(board)
    yield board
    system_clipboard.set_backend(None)


def _buttons(modal: MagicMock) -> tuple[str, list[ModalOption], dict]:
    args, kwargs = modal.prompt_buttons.call_args
    return args[0], args[1], kwargs


def _option(options: list[ModalOption], label: str) -> ModalOption:
    return next(option for option in options if option.label == label)


def test_launch_check_runs_on_a_release_build_when_due() -> None:
    h = Harness()
    assert h.notice.start_launch_check()
    assert h.job.starts == 1


def test_launch_check_runs_at_most_once_a_day() -> None:
    h = Harness(UpdateCheckState(last_checked=NOW - timedelta(hours=23)))
    assert not h.notice.start_launch_check()
    h = Harness(UpdateCheckState(last_checked=NOW - timedelta(hours=25)))
    assert h.notice.start_launch_check()


def test_launch_check_skips_dev_builds_and_when_switched_off() -> None:
    assert not Harness(release_build=False).notice.start_launch_check()
    assert not Harness(enabled=False).notice.start_launch_check()


def test_launch_check_finding_a_newer_release_offers_it_quietly() -> None:
    h = Harness()
    h.notice.start_launch_check()
    h.finish(ReleaseInfo("0.6.0", "Shiny"))

    assert h.notice.offered == "0.6.0"
    assert h.toasts == [available_toast("0.6.0")]
    h.modal.prompt_buttons.assert_not_called()
    h.modal.prompt_notice.assert_not_called()
    assert h.saved[-1] == UpdateCheckState(
        last_checked=NOW, latest_version="0.6.0", release_summary="Shiny"
    )


def test_launch_check_does_not_repeat_the_toast_for_a_known_release() -> None:
    h = Harness(
        UpdateCheckState(
            last_checked=NOW - timedelta(days=2), latest_version="0.6.0"
        )
    )
    assert h.notice.offered == "0.6.0"
    h.notice.start_launch_check()
    h.finish(ReleaseInfo("0.6.0"))
    assert h.toasts == []


def test_launch_check_failure_is_silent_and_retries_next_launch() -> None:
    h = Harness()
    h.notice.start_launch_check()
    h.finish(None)
    assert h.toasts == []
    assert h.saved == []
    h.modal.prompt_notice.assert_not_called()


def test_launch_check_up_to_date_offers_nothing() -> None:
    h = Harness()
    h.notice.start_launch_check()
    h.finish(ReleaseInfo("0.5.0"))
    assert h.notice.offered is None
    assert h.toasts == []


def test_check_now_works_on_dev_builds_and_when_switched_off() -> None:
    h = Harness(enabled=False, release_build=False, current="0.5.0.dev0")
    h.notice.check_now()
    assert h.job.starts == 1
    assert h.toasts == [CHECKING]


def test_check_now_says_up_to_date() -> None:
    h = Harness()
    h.notice.check_now()
    h.finish(ReleaseInfo("0.5.0"))
    args, kwargs = h.modal.prompt_notice.call_args
    assert args[0] == UP_TO_DATE_TITLE
    assert [(line.label, line.value) for line in kwargs["labeled_lines"]] == [
        ("You have", "v0.5.0"),
        ("Latest release", "v0.5.0"),
    ]


def test_check_now_reports_a_failure() -> None:
    h = Harness()
    h.notice.check_now()
    h.finish(None)
    assert h.modal.prompt_notice.call_args.args[0] == CHECK_FAILED_TITLE


def test_check_now_shows_a_newer_release_even_when_skipped() -> None:
    h = Harness(UpdateCheckState(latest_version="0.6.0", dismissed_version="0.6.0"))
    h.notice.check_now()
    h.finish(ReleaseInfo("0.6.0", "Shiny"))
    title, _options, kwargs = _buttons(h.modal)
    assert title == available_title("0.6.0")
    assert kwargs["body"] == "Shiny"


def test_check_now_answer_waits_for_an_open_dialog() -> None:
    h = Harness()
    h.notice.check_now()
    h.modal.active = True
    h.finish(ReleaseInfo("0.5.0"))
    h.modal.prompt_notice.assert_not_called()
    h.modal.active = False
    h.notice.tick()
    assert h.modal.prompt_notice.call_args.args[0] == UP_TO_DATE_TITLE


def test_release_dialog_buttons() -> None:
    h = Harness(UpdateCheckState(latest_version="0.6.0", release_summary="Shiny"))
    h.notice.prompt_release()
    title, options, kwargs = _buttons(h.modal)
    assert title == "Cleave v0.6.0 is available"
    assert [option.label for option in options] == [
        SKIP_LABEL,
        LATER_LABEL,
        OPEN_LABEL,
    ]
    assert options[2].role is ButtonRole.PRIMARY
    assert kwargs["initial_focus_index"] == 2
    assert kwargs["body"] == "Shiny"


def test_open_release_page() -> None:
    h = Harness(UpdateCheckState(latest_version="0.6.0"))
    h.notice.prompt_release()
    _option(_buttons(h.modal)[1], OPEN_LABEL).action()
    assert h.opened == [release_page_url("0.6.0")]
    assert h.notice.offered == "0.6.0"


def test_later_keeps_the_notice() -> None:
    h = Harness(UpdateCheckState(latest_version="0.6.0"))
    h.notice.prompt_release()
    _option(_buttons(h.modal)[1], LATER_LABEL).action()
    assert h.notice.offered == "0.6.0"
    assert h.saved == []


def test_skip_hides_that_version_until_the_next() -> None:
    h = Harness(UpdateCheckState(last_checked=NOW, latest_version="0.6.0"))
    h.notice.prompt_release()
    _option(_buttons(h.modal)[1], SKIP_LABEL).action()
    assert h.notice.offered is None
    assert h.saved[-1].dismissed_version == "0.6.0"

    h.job.running = True
    h.finish(ReleaseInfo("0.7.0"))
    assert h.notice.offered == "0.7.0"


def test_no_browser_offers_copy_link(
    clipboard: system_clipboard.MemoryClipboard,
) -> None:
    def fail(_url: str) -> None:
        raise OSError("no browser")

    h = Harness(UpdateCheckState(latest_version="0.6.0"), open_url=fail)
    h.notice.prompt_release()
    _option(_buttons(h.modal)[1], OPEN_LABEL).action()
    _title, options, kwargs = _buttons(h.modal)
    assert [line.value for line in kwargs["labeled_lines"]] == [
        release_page_url("0.6.0")
    ]
    _option(options, COPY_LINK_LABEL).action()
    assert clipboard.get_text() == release_page_url("0.6.0")
    assert h.toasts[-1] == LINK_COPIED


def test_about_line_reflects_the_last_check() -> None:
    assert Harness().notice.about_line() is None
    h = Harness(UpdateCheckState(last_checked=NOW, latest_version="0.6.0"))
    line = h.notice.about_line()
    assert line is not None and line.startswith("Update available: v0.6.0")
