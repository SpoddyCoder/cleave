from __future__ import annotations

import subprocess
import sys

import pytest

from cleave import web_browser

URL = "https://example.com/guide"


class _FakeProcess:
    def __init__(self, returncode: int | None, stderr: str = "") -> None:
        self.returncode = returncode
        self._stderr = stderr

    def communicate(self, timeout: float | None = None) -> tuple[str, str]:
        if self.returncode is None:
            raise subprocess.TimeoutExpired("launcher", timeout or 0)
        return "", self._stderr


def _linux(
    monkeypatch: pytest.MonkeyPatch,
    *,
    wsl: bool,
    tools: set[str],
    process: _FakeProcess,
) -> list[list[str]]:
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(web_browser, "is_wsl", lambda: wsl)
    monkeypatch.setattr(
        web_browser.shutil,
        "which",
        lambda name: f"/usr/bin/{name}" if name in tools else None,
    )
    launched: list[list[str]] = []

    def popen(command: list[str], **_kwargs: object) -> _FakeProcess:
        launched.append(command)
        return process

    monkeypatch.setattr(web_browser.subprocess, "Popen", popen)
    return launched


def test_wsl_opens_in_windows_browser(monkeypatch: pytest.MonkeyPatch) -> None:
    launched = _linux(
        monkeypatch,
        wsl=True,
        tools={"explorer.exe", "gio"},
        process=_FakeProcess(returncode=1),
    )
    web_browser.open_url(URL)
    assert launched == [["explorer.exe", URL]]


def test_gio_failure_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    launched = _linux(
        monkeypatch,
        wsl=False,
        tools={"gio"},
        process=_FakeProcess(returncode=2, stderr="Operation not supported\n"),
    )
    with pytest.raises(OSError, match="Operation not supported"):
        web_browser.open_url(URL)
    assert launched == [["gio", "open", "--", URL]]


def test_launcher_still_running_counts_as_opened(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    launched = _linux(
        monkeypatch,
        wsl=False,
        tools={"xdg-open", "gio"},
        process=_FakeProcess(returncode=None),
    )
    web_browser.open_url(URL)
    assert launched == [["xdg-open", URL]]


def test_no_launcher_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    _linux(monkeypatch, wsl=False, tools=set(), process=_FakeProcess(returncode=0))
    with pytest.raises(OSError, match="no web browser found"):
        web_browser.open_url(URL)
