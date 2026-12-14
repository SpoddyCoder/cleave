"""Which build this is: a release, or a dev build on the way to one.

``__version__`` names the version a build is heading for. On a pre-release
branch it carries a ``.dev0`` suffix (``0.5.0.dev0``); the release cut drops
it (``0.5.0``). The cut commit is the only commit whose ``__version__`` has no
suffix before its tag exists.

A release build is exactly the tag ``v{__version__}`` with a clean tree, and
shows ``v0.5.0``. Anything else is a dev build of the target version and shows
the commits since the last release tag plus the commit hash, such as
``v0.5.0-dev.404 (9b1f65f6)`` (``9b1f65f6-dirty`` with uncommitted changes).

Frozen builds have no git. The freeze workflow runs
``scripts/stamp_build_version.py`` first, which writes the ``git describe``
string to ``cleave/_build_version.py`` (gitignored). A source checkout asks
git first, so a stamp left over from a local freeze never goes stale there.
With neither, the build shows ``v0.5.0-dev``.
"""

from __future__ import annotations

import re
import subprocess
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from cleave import __version__

STAMP_MODULE = Path(__file__).resolve().parent / "_build_version.py"
_REPO_ROOT = Path(__file__).resolve().parent.parent
_DEV_SUFFIX_RE = re.compile(r"\.dev\d+$")
_DESCRIBE_RE = re.compile(
    r"^(?P<tag>v\d+\.\d+\.\d+)-(?P<count>\d+)-g(?P<commit>[0-9a-f]+)(?P<dirty>-dirty)?$"
)
# Windows file versions are four 16-bit parts. Dev builds use the commit count
# as the fourth; a release uses the top value so it sorts above every dev build
# of the same version.
FILE_VERSION_RELEASE_BUILD = 65535


def is_dev_version(version: str = __version__) -> bool:
    """True for a pre-release branch's ``X.Y.Z.devN``."""
    return _DEV_SUFFIX_RE.search(version) is not None


def target_version(version: str = __version__) -> str:
    """The release a build is heading for: ``0.5.0`` from ``0.5.0.dev0``."""
    return _DEV_SUFFIX_RE.sub("", version)


def release_tag(version: str = __version__) -> str:
    """Tag of the target release, such as ``v0.5.0``."""
    return f"v{target_version(version)}"


@dataclass(frozen=True)
class Describe:
    """A parsed ``git describe --long`` string."""

    tag: str
    count: int
    commit: str
    dirty: bool


def parse_describe(describe: str | None) -> Describe | None:
    if not describe:
        return None
    match = _DESCRIBE_RE.match(describe)
    if match is None:
        return None
    return Describe(
        tag=match["tag"],
        count=int(match["count"]),
        commit=match["commit"],
        dirty=match["dirty"] is not None,
    )


def git_describe(repo_root: Path = _REPO_ROOT) -> str | None:
    """``git describe --long`` of a checkout, or None without git or a release tag."""
    if not (repo_root / ".git").exists():
        return None
    kwargs: dict = {}
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    try:
        result = subprocess.run(
            ["git", "describe", "--tags", "--long", "--dirty", "--match", "v[0-9]*"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
            **kwargs,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    describe = result.stdout.strip()
    if result.returncode != 0 or not describe:
        return None
    return describe


def _stamped_describe() -> str | None:
    try:
        from cleave import _build_version  # type: ignore[attr-defined]
    except ImportError:
        return None
    return getattr(_build_version, "DESCRIBE", None) or None


def build_describe() -> str | None:
    """Frozen: the build-time stamp. Source: git, else the stamp. Else None."""
    if not getattr(sys, "frozen", False):
        describe = git_describe()
        if describe is not None:
            return describe
    return _stamped_describe()


def is_release_build(describe: str | None, version: str = __version__) -> bool:
    """A clean checkout of the tag ``v{version}``, with no dev suffix."""
    info = parse_describe(describe)
    return (
        info is not None
        and not is_dev_version(version)
        and info.tag == release_tag(version)
        and info.count == 0
        and not info.dirty
    )


def artifact_version(describe: str | None, version: str = __version__) -> str:
    """Version for file names: ``0.5.0``, or ``0.5.0-dev.404`` for a dev build."""
    target = target_version(version)
    if is_release_build(describe, version):
        return target
    info = parse_describe(describe)
    if info is None:
        return f"{target}-dev"
    return f"{target}-dev.{info.count}"


def file_version(describe: str | None, version: str = __version__) -> str:
    """Four-part numeric Windows file version: ``0.5.0.404`` or ``0.5.0.65535``."""
    target = target_version(version)
    if is_release_build(describe, version):
        return f"{target}.{FILE_VERSION_RELEASE_BUILD}"
    info = parse_describe(describe)
    count = 0 if info is None else min(info.count, FILE_VERSION_RELEASE_BUILD - 1)
    return f"{target}.{count}"


def format_version(describe: str | None, version: str = __version__) -> str:
    """``v0.5.0`` on a release build, else ``v0.5.0-dev.404 (9b1f65f6)``."""
    if is_release_build(describe, version):
        return release_tag(version)
    label = f"v{artifact_version(describe, version)}"
    info = parse_describe(describe)
    if info is None:
        return label
    commit = f"{info.commit}-dirty" if info.dirty else info.commit
    return f"{label} ({commit})"


@lru_cache(maxsize=1)
def display_version() -> str:
    """Version line for About, the splash and ``--version``."""
    return format_version(build_describe())


@lru_cache(maxsize=1)
def running_release_build() -> bool:
    """True when this build is a release, not a dev build."""
    return is_release_build(build_describe())
