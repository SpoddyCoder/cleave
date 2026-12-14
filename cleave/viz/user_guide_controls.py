"""Help > User guide: a dialog with the guide's link, to open or copy."""

from __future__ import annotations

from collections.abc import Callable

from cleave.about import USER_GUIDE_URL
from cleave.viz import system_clipboard
from cleave.viz.brand import Logo
from cleave.viz.modal import ButtonRole, ModalHost, ModalLabeledLine, ModalOption
from cleave.web_browser import open_url

USER_GUIDE_TITLE = "Cleave user guide"
USER_GUIDE_BODY = (
    "The user guide is on GitHub. Open it in your web browser, or copy the "
    "link to read or share it."
)
NO_BROWSER_BODY = (
    "Cleave could not open your web browser. Copy the link and paste it into "
    "your browser's address bar."
)
OPEN_LABEL = "Open in browser"
COPY_LINK_LABEL = "Copy link"
CLOSE_LABEL = "Close"
LINK_COPIED = "Link copied"
USER_GUIDE_HELP = (
    "Open in browser shows the guide in your default web browser.",
    "Copy link puts the link on the clipboard to paste anywhere.",
)


class UserGuideLink:
    """Shows the user guide's link, then opens it in the browser or copies it."""

    def __init__(
        self,
        modal: ModalHost,
        *,
        on_notification: Callable[[str], None],
        open_url: Callable[[str], None] = open_url,
        url: str = USER_GUIDE_URL,
    ) -> None:
        self._modal = modal
        self._on_notification = on_notification
        self._open_url = open_url
        self._url = url

    def prompt(self) -> None:
        """Ask whether to open the guide in the browser or copy its link."""
        self._show(
            USER_GUIDE_BODY,
            [
                ModalOption(CLOSE_LABEL, lambda: None),
                ModalOption(COPY_LINK_LABEL, self._copy_link),
                ModalOption(OPEN_LABEL, self._open, ButtonRole.PRIMARY),
            ],
        )

    def _open(self) -> None:
        try:
            self._open_url(self._url)
        except OSError:
            self._show(
                NO_BROWSER_BODY,
                [
                    ModalOption(CLOSE_LABEL, lambda: None),
                    ModalOption(COPY_LINK_LABEL, self._copy_link, ButtonRole.PRIMARY),
                ],
            )

    def _show(self, body: str, options: list[ModalOption]) -> None:
        self._modal.prompt_buttons(
            USER_GUIDE_TITLE,
            options,
            initial_focus_index=len(options) - 1,
            body=body,
            labeled_lines=(ModalLabeledLine("Link", self._url),),
            banner=Logo.FULL,
            help=USER_GUIDE_HELP,
        )

    def _copy_link(self) -> None:
        system_clipboard.put_text(self._url)
        self._on_notification(LINK_COPIED)
