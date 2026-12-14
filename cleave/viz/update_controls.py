"""New version available: the launch and on-demand update checks in the editor.

The check itself lives in :mod:`cleave.update_check`; this presents it. At
launch, a release build with ``editor.check_for_updates`` on checks at most
once a day, in the background and quietly. When a newer release is known and
not skipped, :attr:`UpdateNotice.offered` names it and the menu bar shows
Update available, which opens :meth:`UpdateNotice.prompt_release`. Help > Check
for updates (:meth:`UpdateNotice.check_now`) asks whenever chosen, on any
build, and always answers in a dialog.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime

import yaml

from cleave import __version__
from cleave.build_version import display_version
from cleave.config_schema.update_check import UpdateCheckState
from cleave.update_check import (
    CheckOutcome,
    UpdateCheckJob,
    about_line,
    is_newer,
    launch_check_due,
    offered_version,
    record_check,
    release_page_url,
    utc_now,
)
from cleave.user_config import persist_update_check_state, saved_update_check_state
from cleave.viz import system_clipboard
from cleave.viz.brand import Logo
from cleave.viz.modal import ButtonRole, ModalHost, ModalLabeledLine, ModalOption
from cleave.web_browser import open_url

CHECKING = "Checking for updates…"
UPDATE_AVAILABLE_LABEL = "Update available"
UP_TO_DATE_TITLE = "You're up to date"
CHECK_FAILED_TITLE = "Could not check for updates"
CHECK_FAILED_BODY = (
    "Cleave could not reach GitHub to find the latest release. Check your "
    "internet connection and try again later."
)
NO_BROWSER_BODY = (
    "Cleave could not open your web browser. Copy the link and paste it into "
    "your browser's address bar."
)
OPEN_LABEL = "Open release page"
LATER_LABEL = "Later"
SKIP_LABEL = "Skip this version"
COPY_LINK_LABEL = "Copy link"
CLOSE_LABEL = "Close"
LINK_COPIED = "Link copied"
RELEASE_HELP = (
    "Open release page shows the release on GitHub, with its notes and the "
    "Windows installer to download.",
    "Later closes this. Update available stays in the menu bar.",
    "Skip this version hides Update available until a newer release is out.",
)


def available_title(version: str) -> str:
    return f"Cleave v{version} is available"


def available_toast(version: str) -> str:
    return f"Cleave v{version} is available: see Update available in the menu bar"


class UpdateNotice:
    """Runs update checks and shows what they find."""

    def __init__(
        self,
        modal: ModalHost,
        *,
        on_notification: Callable[[str], None],
        launch_check_enabled: Callable[[], bool],
        release_build: bool,
        job: UpdateCheckJob | None = None,
        load_state: Callable[[], UpdateCheckState] = saved_update_check_state,
        save_state: Callable[[UpdateCheckState], None] = persist_update_check_state,
        open_url: Callable[[str], None] = open_url,
        now: Callable[[], datetime] = utc_now,
        current_version: str = __version__,
        version_label: Callable[[], str] = display_version,
    ) -> None:
        self._modal = modal
        self._on_notification = on_notification
        self._launch_check_enabled = launch_check_enabled
        self._release_build = release_build
        self._job = job or UpdateCheckJob()
        self._save_state = save_state
        self._open_url = open_url
        self._now = now
        self._current = current_version
        self._version_label = version_label
        self._state = load_state()
        self._on_demand = False
        # An on-demand answer waits here while another dialog is open.
        self._pending_dialog: Callable[[], None] | None = None

    @property
    def offered(self) -> str | None:
        """The newer release to tell the user about, or None."""
        return offered_version(self._state, self._current)

    @property
    def checking(self) -> bool:
        return self._job.running

    def about_line(self) -> str | None:
        """The last check's result for Help > About Cleave."""
        return about_line(self._state, self._current)

    def start_launch_check(self) -> bool:
        """Check in the background if this launch should. True when it started."""
        if not self._release_build or not self._launch_check_enabled():
            return False
        if not launch_check_due(self._state, self._now()):
            return False
        return self._job.start()

    def check_now(self) -> None:
        """Help > Check for updates: check now and answer in a dialog."""
        self._on_demand = True
        self._job.start()
        self._on_notification(CHECKING)

    def tick(self) -> None:
        outcome = self._job.poll()
        if outcome is not None:
            on_demand = self._on_demand
            self._on_demand = False
            self._finish(outcome, on_demand=on_demand)
        if self._pending_dialog is not None and not self._modal.active:
            show, self._pending_dialog = self._pending_dialog, None
            show()

    def _finish(self, outcome: CheckOutcome, *, on_demand: bool) -> None:
        release = outcome.release
        if release is None:
            if on_demand:
                self._pending_dialog = self._show_failed
            return
        before = self.offered
        self._set_state(record_check(self._state, release, self._now()))
        if on_demand:
            if is_newer(release.version, self._current):
                self._pending_dialog = self.prompt_release
            else:
                self._pending_dialog = self._show_up_to_date
            return
        offered = self.offered
        if offered is not None and offered != before:
            self._on_notification(available_toast(offered))

    def _set_state(self, state: UpdateCheckState) -> None:
        self._state = state
        try:
            self._save_state(state)
        except (OSError, ValueError, yaml.YAMLError):
            return

    def prompt_release(self) -> None:
        """Show the newer release, with Open release page, Later, and Skip this version."""
        version = self._state.latest_version
        if version is None:
            return
        self._modal.prompt_buttons(
            available_title(version),
            [
                ModalOption(SKIP_LABEL, lambda: self._skip(version)),
                ModalOption(LATER_LABEL, lambda: None),
                ModalOption(
                    OPEN_LABEL, lambda: self._open(version), ButtonRole.PRIMARY
                ),
            ],
            initial_focus_index=2,
            body=self._state.release_summary,
            labeled_lines=(ModalLabeledLine("You have", self._version_label()),),
            banner=Logo.FULL,
            help=RELEASE_HELP,
        )

    def _skip(self, version: str) -> None:
        self._set_state(replace(self._state, dismissed_version=version))

    def _open(self, version: str) -> None:
        url = release_page_url(version)
        try:
            self._open_url(url)
        except OSError:
            self._modal.prompt_buttons(
                available_title(version),
                [
                    ModalOption(CLOSE_LABEL, lambda: None),
                    ModalOption(
                        COPY_LINK_LABEL,
                        lambda: self._copy_link(url),
                        ButtonRole.PRIMARY,
                    ),
                ],
                initial_focus_index=1,
                body=NO_BROWSER_BODY,
                labeled_lines=(ModalLabeledLine("Link", url),),
                banner=Logo.FULL,
            )

    def _copy_link(self, url: str) -> None:
        system_clipboard.put_text(url)
        self._on_notification(LINK_COPIED)

    def _show_up_to_date(self) -> None:
        lines = [ModalLabeledLine("You have", self._version_label())]
        if self._state.latest_version is not None:
            lines.append(
                ModalLabeledLine("Latest release", f"v{self._state.latest_version}")
            )
        self._modal.prompt_notice(
            UP_TO_DATE_TITLE, labeled_lines=tuple(lines), banner=Logo.FULL
        )

    def _show_failed(self) -> None:
        self._modal.prompt_notice(CHECK_FAILED_TITLE, body=CHECK_FAILED_BODY)
