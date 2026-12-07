"""The missing-texture check: presets that name a texture projectM cannot find.

projectM looks a preset's textures up in the configured texture folders. One
it cannot find is logged and left out, so the preset still plays, sometimes
with a plain patch where the image should be. Whether a texture is missing
depends on those folders, so the verdict's cache key carries them
(:func:`cleave.preset_screening.checks.cache_key`).
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from cleave.preset_screening.checks import clip_detail
from cleave.preset_screening.protocol import CheckOutcome
from cleave.projectm import ProjectMLogLine

_MISSING = re.compile(r'^\[TextureManager\] Failed to find requested texture "(?P<name>[^"]*)"')


def missing_texture_name(text: str) -> str | None:
    """The texture a "failed to find" log line names, or None for another line."""
    found = _MISSING.match(text.strip())
    return found.group("name") if found is not None else None


def missing_texture_names(lines: Sequence[ProjectMLogLine]) -> list[str]:
    """Each texture *lines* could not find, once, in the order asked for."""
    names: list[str] = []
    for line in lines:
        name = missing_texture_name(line.text)
        if name is not None and name not in names:
            names.append(name)
    return names


def missing_texture_outcome(lines: Sequence[ProjectMLogLine]) -> CheckOutcome:
    """The missing-texture verdict from a preset load's log lines.

    Fails when any texture was not found, with a detail such as
    ``missing: clouds2, worms`` (each name once, in the order asked for).
    """
    names = missing_texture_names(lines)
    if not names:
        return CheckOutcome("missing_texture", True, "")
    return CheckOutcome("missing_texture", False, clip_detail("missing: " + ", ".join(names)))
