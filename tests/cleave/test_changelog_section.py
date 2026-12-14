"""Tests for scripts/changelog_section.py and CHANGELOG.md."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from cleave import __version__
from cleave.build_version import is_dev_version

REPO_ROOT = Path(__file__).resolve().parents[2]
_SCRIPT = REPO_ROOT / "scripts" / "changelog_section.py"


def _load_changelog_section():
    spec = importlib.util.spec_from_file_location("changelog_section", _SCRIPT)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


changelog_section = _load_changelog_section()


_SAMPLE = """# Changelog

## [Unreleased]

## [0.2.0] - 2026-09-01

Two arrives.

- **Two**, the highlight.

### Added

- Two.

## [0.1.0] - 2026-08-31

### Added

- One.

[unreleased]: https://github.com/org/repo/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/org/repo/releases/tag/v0.2.0
[0.1.0]: https://github.com/org/repo/releases/tag/v0.1.0
"""


def test_extract_section_returns_body_without_heading() -> None:
    body = changelog_section.extract_section(_SAMPLE, "0.2.0")
    assert body.startswith("Two arrives.")
    assert "### Added" in body
    assert "- Two." in body
    assert "0.2.0" not in body
    assert "One." not in body
    assert "unreleased" not in body.lower()


def test_extract_section_accepts_v_prefix() -> None:
    body = changelog_section.extract_section(_SAMPLE, "v0.1.0")
    assert "- One." in body
    assert "Two." not in body
    assert "[0.1.0]:" not in body


def test_extract_section_unknown_version_raises() -> None:
    with pytest.raises(changelog_section.ChangelogSectionError, match="9.9.9"):
        changelog_section.extract_section(_SAMPLE, "9.9.9")


def test_extract_section_empty_raises() -> None:
    with pytest.raises(changelog_section.ChangelogSectionError, match="empty"):
        changelog_section.extract_section(_SAMPLE, "Unreleased")


def test_main_prints_section(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    path = tmp_path / "CHANGELOG.md"
    path.write_text(_SAMPLE, encoding="utf-8")
    assert changelog_section.main(["0.1.0", "-f", str(path)]) == 0
    assert "- One." in capsys.readouterr().out


def test_main_errors_on_unknown_version(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    path = tmp_path / "CHANGELOG.md"
    path.write_text(_SAMPLE, encoding="utf-8")
    assert changelog_section.main(["1.2.3", "--file", str(path)]) == 1
    err = capsys.readouterr().err
    assert "error:" in err
    assert "1.2.3" in err


def test_changelog_has_section_for_current_version() -> None:
    text = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    if is_dev_version(__version__):
        assert "\n## [Unreleased]\n" in text
        return
    body = changelog_section.extract_section(text, __version__)
    assert "\n### " in body
    # A release section opens with the summary its GitHub Release shows.
    assert changelog_section.extract_summary(text, __version__)
    assert changelog_section.release_notes(text, __version__)


def test_extract_summary_stops_at_first_group() -> None:
    summary = changelog_section.extract_summary(_SAMPLE, "0.2.0")
    assert summary == "Two arrives.\n\n- **Two**, the highlight."


def test_extract_summary_without_summary_raises() -> None:
    with pytest.raises(changelog_section.ChangelogSectionError, match="no summary"):
        changelog_section.extract_summary(_SAMPLE, "0.1.0")


def test_github_anchor_matches_dated_heading() -> None:
    assert changelog_section.github_anchor("[0.5.0] - 2026-12-14") == "050---2026-12-14"


def test_release_notes_are_summary_and_link() -> None:
    notes = changelog_section.release_notes(_SAMPLE, "v0.2.0")
    assert notes.startswith("Two arrives.")
    assert "- **Two**, the highlight." in notes
    assert "### Added" not in notes
    assert notes.endswith(
        "Full list of changes: [CHANGELOG.md]"
        "(https://github.com/org/repo/blob/v0.2.0/CHANGELOG.md#020---2026-09-01)"
    )


def test_main_prints_release_notes(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    path = tmp_path / "CHANGELOG.md"
    path.write_text(_SAMPLE, encoding="utf-8")
    assert changelog_section.main(["--release-notes", "0.2.0", "-f", str(path)]) == 0
    out = capsys.readouterr().out
    assert out.startswith("Two arrives.")
    assert "Full list of changes" in out


def test_main_release_notes_error_without_summary(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    path = tmp_path / "CHANGELOG.md"
    path.write_text(_SAMPLE, encoding="utf-8")
    assert changelog_section.main(["--release-notes", "0.1.0", "-f", str(path)]) == 1
    assert "no summary" in capsys.readouterr().err
