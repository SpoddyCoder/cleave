"""Open a web page in the user's browser."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys

from cleave.file_manager import is_wsl

LAUNCH_CHECK_SEC = 1.0
"""How long to wait for a launcher that fails at once, such as ``gio open``
with no handler. A launcher still running after this counts as opened."""


def _launcher(url: str) -> list[str] | None:
    """The command that hands *url* to a browser, or None when there is none."""
    if sys.platform == "darwin":
        return ["open", url]
    if is_wsl() and shutil.which("explorer.exe"):
        return ["explorer.exe", url]
    for command in (["xdg-open", url], ["gio", "open", "--", url]):
        if shutil.which(command[0]):
            return command
    return None


def open_url(url: str) -> None:
    """Open *url* in the default browser; under WSL, the Windows one.

    Raises OSError when no browser can be started, or when the launcher fails
    within ``LAUNCH_CHECK_SEC``.
    """
    if sys.platform == "win32":
        os.startfile(url)  # type: ignore[attr-defined]
        return
    command = _launcher(url)
    if command is None:
        raise OSError("no web browser found")
    process = subprocess.Popen(
        command,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    if command[0] == "explorer.exe":
        # explorer.exe exits 1 even when it opens the page.
        return
    try:
        _, stderr = process.communicate(timeout=LAUNCH_CHECK_SEC)
    except subprocess.TimeoutExpired:
        return
    if process.returncode != 0:
        raise OSError(stderr.strip() or f"{command[0]} failed")
