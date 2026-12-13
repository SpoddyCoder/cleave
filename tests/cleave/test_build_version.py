import subprocess
from pathlib import Path

import pytest

from cleave import build_version
from cleave.build_version import (
    artifact_version,
    file_version,
    format_version,
    git_describe,
    is_dev_version,
    is_release_build,
    parse_describe,
    release_tag,
    target_version,
)

_DEV = "0.5.0.dev0"
_RELEASE = "0.5.0"


def test_target_strips_the_dev_suffix() -> None:
    assert target_version(_DEV) == "0.5.0"
    assert target_version(_RELEASE) == "0.5.0"
    assert release_tag(_DEV) == "v0.5.0"
    assert is_dev_version(_DEV)
    assert not is_dev_version(_RELEASE)


def test_parse_describe() -> None:
    info = parse_describe("v0.4.0-404-g9b1f65f6-dirty")
    assert info is not None
    assert (info.tag, info.count, info.commit, info.dirty) == ("v0.4.0", 404, "9b1f65f6", True)
    assert parse_describe("v0.4.0") is None
    assert parse_describe(None) is None


def test_release_build_shows_the_tag_only() -> None:
    describe = "v0.5.0-0-g9b1f65f6"
    assert is_release_build(describe, _RELEASE)
    assert format_version(describe, _RELEASE) == "v0.5.0"
    assert artifact_version(describe, _RELEASE) == "0.5.0"
    assert file_version(describe, _RELEASE) == "0.5.0.65535"


@pytest.mark.parametrize(
    ("describe", "version"),
    [
        ("v0.5.0-0-g9b1f65f6-dirty", _RELEASE),
        ("v0.5.0-2-g9b1f65f6", _RELEASE),
        ("v0.4.0-0-g9b1f65f6", _RELEASE),
        ("v0.4.0-0-g9b1f65f6", _DEV),
    ],
)
def test_anything_else_is_not_a_release_build(describe: str, version: str) -> None:
    assert not is_release_build(describe, version)


def test_dev_build_shows_target_count_and_hash() -> None:
    describe = "v0.4.0-404-g9b1f65f6"
    assert format_version(describe, _DEV) == "v0.5.0-dev.404 (9b1f65f6)"
    assert format_version(f"{describe}-dirty", _DEV) == "v0.5.0-dev.404 (9b1f65f6-dirty)"
    assert artifact_version(describe, _DEV) == "0.5.0-dev.404"
    assert file_version(describe, _DEV) == "0.5.0.404"


def test_dev_file_version_stays_below_the_release() -> None:
    assert file_version("v0.4.0-99999-gabc1234", _DEV) == "0.5.0.65534"


def test_unknown_build_is_a_dev_build_of_the_target() -> None:
    assert format_version(None, _DEV) == "v0.5.0-dev"
    assert artifact_version(None, _DEV) == "0.5.0-dev"
    assert file_version(None, _DEV) == "0.5.0.0"


def test_frozen_uses_the_stamp_and_never_runs_git(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(build_version.sys, "frozen", True, raising=False)
    monkeypatch.setattr(build_version, "git_describe", lambda: pytest.fail("git ran"))
    monkeypatch.setattr(build_version, "_stamped_describe", lambda: "v0.4.0-1-gabc1234")
    assert build_version.build_describe() == "v0.4.0-1-gabc1234"
    monkeypatch.setattr(build_version, "_stamped_describe", lambda: None)
    assert build_version.build_describe() is None


def test_source_prefers_git_over_a_stale_stamp(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(build_version, "_stamped_describe", lambda: "v0.0.1-0-gabc1234")
    monkeypatch.setattr(build_version, "git_describe", lambda: "v0.4.0-3-gabc1234")
    assert build_version.build_describe() == "v0.4.0-3-gabc1234"
    monkeypatch.setattr(build_version, "git_describe", lambda: None)
    assert build_version.build_describe() == "v0.0.1-0-gabc1234"


def test_git_describe_without_a_checkout_is_none(tmp_path: Path) -> None:
    assert git_describe(tmp_path) is None


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


def test_git_describe_is_long_on_and_past_a_tag(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "a")
    _git(tmp_path, "tag", "v1.2.3")
    assert git_describe(tmp_path).startswith("v1.2.3-0-g")
    _git(tmp_path, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "b")
    assert git_describe(tmp_path).startswith("v1.2.3-1-g")
