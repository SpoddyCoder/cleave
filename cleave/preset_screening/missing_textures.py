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


def missing_texture_outcome(lines: Sequence[ProjectMLogLine]) -> CheckOutcome:
    """The missing-texture verdict from a preset load's log lines.

    Fails when any texture was not found, with a detail such as
    ``missing: clouds2, worms`` (each name once, in the order asked for).
    """
    names: list[str] = []
    for line in lines:
        found = _MISSING.match(line.text.strip())
        if found is not None and found.group("name") not in names:
            names.append(found.group("name"))
    if not names:
        return CheckOutcome("missing_texture", True, "")
    return CheckOutcome("missing_texture", False, clip_detail("missing: " + ", ".join(names)))
