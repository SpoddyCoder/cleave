"""Is a newer Cleave release out? Ask GitHub, compare, and remember.

The frozen editor has no other way to learn about a release. The editor runs
:class:`UpdateCheckJob` on a background thread once a day at launch (release
builds only, while ``editor.check_for_updates`` is on) and on demand from
Help > Check for updates. A failed check (offline, rate-limited, no release)
is quiet at launch and reported on demand. What the last check found lives in
the user config (:class:`UpdateCheckState`).
"""

from __future__ import annotations

import json
import re
import threading
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone

from cleave.about import ABOUT_URL
from cleave.build_version import target_version
from cleave.config_schema.update_check import UpdateCheckState

LATEST_RELEASE_API = "https://api.github.com/repos/SpoddyCoder/cleave/releases/latest"
CHECK_INTERVAL = timedelta(days=1)
"""The launch check runs at most this often."""
SUMMARY_MAX_CHARS = 140
_TIMEOUT_S = 10
_USER_AGENT = "Cleave"
_VERSION_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")
_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")


class UpdateCheckError(RuntimeError):
    """GitHub could not say which release is the latest."""


@dataclass(frozen=True)
class ReleaseInfo:
    """The latest release: its version (``0.6.0``) and a short line about it."""

    version: str
    summary: str | None = None


def parse_version(text: str) -> tuple[int, int, int] | None:
    """``(0, 6, 0)`` from ``v0.6.0`` or ``0.6.0``; None for anything else."""
    match = _VERSION_RE.match(text.strip())
    if match is None:
        return None
    return int(match[1]), int(match[2]), int(match[3])


def is_newer(candidate: str, current: str) -> bool:
    """True when release *candidate* is above *current* (a dev build's target counts)."""
    new = parse_version(candidate)
    have = parse_version(target_version(current))
    return new is not None and have is not None and new > have


def release_page_url(version: str) -> str:
    """The GitHub Release page for *version*."""
    return f"{ABOUT_URL}/releases/tag/v{version}"


def release_summary(body: str | None) -> str | None:
    """The first line of release notes that says something, as plain text."""
    if not body:
        return None
    for raw in body.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        line = re.sub(r"^[-*+]\s+", "", line)
        line = _LINK_RE.sub(r"\1", line)
        line = line.replace("**", "").replace("__", "").replace("`", "").strip()
        if not line:
            continue
        if len(line) > SUMMARY_MAX_CHARS:
            cut = line[: SUMMARY_MAX_CHARS - 1].rsplit(" ", 1)[0].rstrip(" ,;:.")
            line = f"{cut}…"
        return line
    return None


def parse_release(payload: object) -> ReleaseInfo:
    """The release in a GitHub ``releases/latest`` response."""
    if not isinstance(payload, dict):
        raise UpdateCheckError("unexpected reply from GitHub")
    tag = payload.get("tag_name")
    if not isinstance(tag, str):
        raise UpdateCheckError("the latest release has no tag")
    version = parse_version(tag)
    if version is None:
        raise UpdateCheckError(f"unexpected release tag {tag}")
    body = payload.get("body")
    return ReleaseInfo(
        version=".".join(str(part) for part in version),
        summary=release_summary(body if isinstance(body, str) else None),
    )


def fetch_latest_release(url: str = LATEST_RELEASE_API) -> ReleaseInfo:
    """Ask GitHub for the latest release. Raises UpdateCheckError on any failure."""
    request = urllib.request.Request(
        url,
        headers={"User-Agent": _USER_AGENT, "Accept": "application/vnd.github+json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=_TIMEOUT_S) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except (OSError, ValueError) as exc:
        # URLError and HTTPError are OSErrors; JSON and decode errors ValueErrors.
        raise UpdateCheckError(str(exc)) from exc
    return parse_release(payload)


def launch_check_due(
    state: UpdateCheckState, now: datetime, *, interval: timedelta = CHECK_INTERVAL
) -> bool:
    """True when the last check is at least *interval* old, never ran, or is in the future."""
    last = state.last_checked
    if last is None:
        return True
    elapsed = now - last
    return elapsed >= interval or elapsed < timedelta(0)


def record_check(
    state: UpdateCheckState, release: ReleaseInfo, now: datetime
) -> UpdateCheckState:
    """*state* after a check at *now* found *release*. A skipped version stays skipped."""
    return replace(
        state,
        last_checked=now,
        latest_version=release.version,
        release_summary=release.summary,
    )


def offered_version(state: UpdateCheckState, current: str) -> str | None:
    """The release to tell the user about: newer than *current* and not skipped."""
    latest = state.latest_version
    if latest is None or latest == state.dismissed_version:
        return None
    return latest if is_newer(latest, current) else None


def about_line(state: UpdateCheckState, current: str) -> str | None:
    """What Help > About Cleave says about the last check, or None before one."""
    if state.latest_version is None or state.last_checked is None:
        return None
    checked = state.last_checked.astimezone().strftime("%d %b %Y").lstrip("0")
    if is_newer(state.latest_version, current):
        return f"Update available: v{state.latest_version} (checked {checked})"
    return f"Latest release: v{state.latest_version} (checked {checked})"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class CheckOutcome:
    """A finished check: the release found, or the error."""

    release: ReleaseInfo | None
    error: str | None = None


class UpdateCheckJob:
    """One check at a time on a daemon thread; :meth:`poll` hands back the outcome."""

    def __init__(self, fetch: Callable[[], ReleaseInfo] = fetch_latest_release) -> None:
        self._fetch = fetch
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._outcome: CheckOutcome | None = None

    @property
    def running(self) -> bool:
        return self._thread is not None

    def start(self) -> bool:
        """Start a check. False when one is already running."""
        if self._thread is not None:
            return False
        self._thread = threading.Thread(
            target=self._run, name="cleave-update-check", daemon=True
        )
        self._thread.start()
        return True

    def _run(self) -> None:
        try:
            outcome = CheckOutcome(release=self._fetch())
        except UpdateCheckError as exc:
            outcome = CheckOutcome(release=None, error=str(exc))
        except Exception as exc:  # noqa: BLE001 - a check must never take down the editor
            outcome = CheckOutcome(release=None, error=str(exc) or type(exc).__name__)
        with self._lock:
            self._outcome = outcome

    def poll(self) -> CheckOutcome | None:
        """The outcome once the check has finished, then None until the next one."""
        with self._lock:
            outcome = self._outcome
            self._outcome = None
        if outcome is not None:
            self._thread = None
        return outcome
