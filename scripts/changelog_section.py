#!/usr/bin/env python3
"""Print a CHANGELOG.md section body, or a version's GitHub Release notes.

A dated section opens with a summary: one sentence, then a few highlight
bullets, before its first ``### `` group. The release notes are that summary
plus a link to the full section in CHANGELOG.md at the release tag.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CHANGELOG_PATH = REPO_ROOT / "CHANGELOG.md"

_HEADING_RE = re.compile(r"^## \[([^\]]+)\](?:\s+-.*)?\s*$", re.MULTILINE)
_LINK_REF_RE = re.compile(r"^\[[^\]]+\]:\s+\S+")
_GROUP_RE = re.compile(r"^### ", re.MULTILINE)


class ChangelogSectionError(LookupError):
    """Raised when a changelog section is missing or empty."""


def normalize_version(version: str) -> str:
    version = version.strip()
    if len(version) >= 2 and version[0] in "vV" and version[1].isdigit():
        return version[1:]
    return version


def _find_section(text: str, version: str) -> tuple[str, str]:
    """The heading text and body of ``## [version]``."""
    wanted = normalize_version(version)
    matches = list(_HEADING_RE.finditer(text))
    for i, match in enumerate(matches):
        if match.group(1) != wanted:
            continue
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = _strip_link_refs(text[start:end])
        if not body:
            raise ChangelogSectionError(f"changelog section [{wanted}] is empty")
        return match.group(0).strip()[3:], body
    raise ChangelogSectionError(f"changelog section [{wanted}] not found")


def extract_section(text: str, version: str) -> str:
    """Return the body under ``## [version]`` (heading excluded).

    ``version`` may be ``0.1.0`` or ``v0.1.0``. Raises
    ``ChangelogSectionError`` if the section is missing or empty.
    """
    return _find_section(text, version)[1]


def extract_summary(text: str, version: str) -> str:
    """Return the summary above the first ``### `` group of ``## [version]``.

    Raises ``ChangelogSectionError`` if the section has no summary.
    """
    body = extract_section(text, version)
    group = _GROUP_RE.search(body)
    summary = (body[: group.start()] if group else body).strip()
    if not summary or summary.startswith("- "):
        raise ChangelogSectionError(
            f"changelog section [{normalize_version(version)}] has no summary "
            "sentence before its first ### group"
        )
    return summary


def github_anchor(heading: str) -> str:
    """The anchor GitHub gives a Markdown heading's text."""
    slug = re.sub(r"[^\w\- ]", "", heading.strip().lower())
    return slug.replace(" ", "-")


def repo_url(text: str, version: str) -> str:
    """The GitHub repository URL from the version's link reference."""
    wanted = re.escape(normalize_version(version))
    match = re.search(
        rf"^\[{wanted}\]:\s+(https://github\.com/[^/\s]+/[^/\s]+)/releases/tag/",
        text,
        re.MULTILINE,
    )
    if match is None:
        raise ChangelogSectionError(
            f"no [{normalize_version(version)}]: .../releases/tag/ link at the "
            "foot of the changelog"
        )
    return match.group(1)


def release_notes(text: str, version: str) -> str:
    """The GitHub Release body: the summary, then a link to the full section."""
    wanted = normalize_version(version)
    heading, _body = _find_section(text, wanted)
    summary = extract_summary(text, wanted)
    url = f"{repo_url(text, wanted)}/blob/v{wanted}/CHANGELOG.md#{github_anchor(heading)}"
    return f"{summary}\n\nFull list of changes: [CHANGELOG.md]({url})"


def _strip_link_refs(block: str) -> str:
    lines = block.strip().splitlines()
    while lines and (not lines[-1].strip() or _LINK_REF_RE.match(lines[-1])):
        lines.pop()
    return "\n".join(lines).strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Print a CHANGELOG.md section body for a version or tag."
    )
    parser.add_argument(
        "version",
        help="Version or tag, e.g. 0.1.0 or v0.1.0",
    )
    parser.add_argument(
        "-f",
        "--file",
        type=Path,
        default=CHANGELOG_PATH,
        help="Changelog path (default: repo-root CHANGELOG.md)",
    )
    parser.add_argument(
        "--release-notes",
        action="store_true",
        help="Print the GitHub Release body: the section's summary and a link "
        "to the full section",
    )
    args = parser.parse_args(argv)
    try:
        text = args.file.read_text(encoding="utf-8")
        if args.release_notes:
            print(release_notes(text, args.version))
        else:
            print(extract_section(text, args.version))
    except ChangelogSectionError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
