from __future__ import annotations

from collections.abc import Iterator
from unittest.mock import MagicMock

import pytest

from cleave.about import USER_GUIDE_URL
from cleave.viz import system_clipboard
from cleave.viz.brand import Logo
from cleave.viz.modal import ButtonRole, ModalOption
from cleave.viz.user_guide_controls import (
    CLOSE_LABEL,
    COPY_LINK_LABEL,
    LINK_COPIED,
    NO_BROWSER_BODY,
    OPEN_LABEL,
    USER_GUIDE_BODY,
    USER_GUIDE_TITLE,
    UserGuideLink,
)


@pytest.fixture
def clipboard() -> Iterator[system_clipboard.MemoryClipboard]:
    board = system_clipboard.MemoryClipboard()
    system_clipboard.set_backend(board)
    yield board
    system_clipboard.set_backend(None)


def _last_prompt(modal: MagicMock) -> tuple[str, list[ModalOption], dict]:
    args, kwargs = modal.prompt_buttons.call_args
    return args[0], args[1], kwargs


def _option(options: list[ModalOption], label: str) -> ModalOption:
    return next(option for option in options if option.label == label)


def test_user_guide_url_points_at_main_branch_guide() -> None:
    assert USER_GUIDE_URL == (
        "https://github.com/SpoddyCoder/cleave/blob/main/docs/user-guide/README.md"
    )


def test_prompt_shows_link_with_open_focused() -> None:
    modal = MagicMock()
    opened: list[str] = []
    UserGuideLink(modal, on_notification=MagicMock(), open_url=opened.append).prompt()

    title, options, kwargs = _last_prompt(modal)
    assert title == USER_GUIDE_TITLE
    assert kwargs["body"] == USER_GUIDE_BODY
    assert kwargs["banner"] is Logo.FULL
    assert [line.value for line in kwargs["labeled_lines"]] == [USER_GUIDE_URL]
    assert [option.label for option in options] == [
        CLOSE_LABEL,
        COPY_LINK_LABEL,
        OPEN_LABEL,
    ]
    assert options[kwargs["initial_focus_index"]].label == OPEN_LABEL
    assert _option(options, OPEN_LABEL).role is ButtonRole.PRIMARY
    assert opened == []

    _option(options, OPEN_LABEL).action()
    assert opened == [USER_GUIDE_URL]
    assert modal.prompt_buttons.call_count == 1


def test_copy_link_copies_and_notifies(
    clipboard: system_clipboard.MemoryClipboard,
) -> None:
    modal = MagicMock()
    notify = MagicMock()
    UserGuideLink(modal, on_notification=notify, open_url=MagicMock()).prompt()
    _, options, _ = _last_prompt(modal)

    _option(options, COPY_LINK_LABEL).action()
    assert clipboard.text == USER_GUIDE_URL
    notify.assert_called_once_with(LINK_COPIED)


def test_no_browser_offers_copy_link(
    clipboard: system_clipboard.MemoryClipboard,
) -> None:
    def fail(_url: str) -> None:
        raise OSError("no web browser found")

    modal = MagicMock()
    UserGuideLink(modal, on_notification=MagicMock(), open_url=fail).prompt()
    _, options, _ = _last_prompt(modal)
    _option(options, OPEN_LABEL).action()

    title, options, kwargs = _last_prompt(modal)
    assert title == USER_GUIDE_TITLE
    assert kwargs["body"] == NO_BROWSER_BODY
    assert [option.label for option in options] == [CLOSE_LABEL, COPY_LINK_LABEL]
    assert options[kwargs["initial_focus_index"]].role is ButtonRole.PRIMARY

    _option(options, COPY_LINK_LABEL).action()
    assert clipboard.text == USER_GUIDE_URL
