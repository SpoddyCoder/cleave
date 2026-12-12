"""The default blacklist: presets Cleave ships as known to fail.

``assets/preset-screening/default-blacklist.txt`` applies to every project's
first preset fill and to the splash, on top of the user's own blacklist, so a
first run before any screening still avoids them. A preset the user has
exempted from the checks is not skipped.
"""

from __future__ import annotations

from pathlib import Path

from cleave.paths import resource_dir
from cleave.preset_library import PresetLibrary

BLACKLIST_NAME = "default-blacklist.txt"


def default_blacklist(path: Path | None = None) -> frozenset[str]:
    """Hashes in the default blacklist; empty when the file is missing."""
    source = path or resource_dir() / "assets" / "preset-screening" / BLACKLIST_NAME
    try:
        text = source.read_text(encoding="utf-8")
    except OSError:
        return frozenset()
    return frozenset(
        line.strip()
        for line in text.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    )


def is_blocked(
    digest: str, library: PresetLibrary | None, defaults: frozenset[str]
) -> bool:
    """True when the user's blacklist or *defaults* holds *digest*, unless exempt."""
    if library is None:
        return digest in defaults
    if library.blacklist_reason_of_hash(digest) is not None:
        return True
    return digest in defaults and not library.is_check_exempt_hash(digest)
