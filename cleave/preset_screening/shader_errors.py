"""The shader-error check: presets whose warp or composite shader does not build.

projectM translates a preset's HLSL warp and composite shaders to GLSL and
compiles them. When either step fails it logs the stage and draws that stage
with its plain default shader, so the preset still plays but often looks
nothing like its author meant. This check fails such a preset and names the
stages and the first compiler error in the detail.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from cleave.preset_screening.checks import clip_detail
from cleave.preset_screening.protocol import CheckOutcome
from cleave.projectm import ProjectMLogLine

_STAGE = re.compile(
    r"^\[(?:PerPixelMesh|FinalComposite)\] Error (?:compiling|loading) "
    r"(?P<stage>composite|warp)"
)
_MESSAGE = re.compile(
    r"^\[(?:MilkdropShader|Shader)\] (?P<text>Error (?:translating|compiling|linking).*)$",
    re.DOTALL,
)
_COMPILER_ERROR = re.compile(r"(?:^|\n)\s*(?:\d+:\d+\(\d+\):\s*)?error:\s*(?P<text>[^\n]+)")

STAGE_ORDER = ("warp", "composite")
"""Shader stages in the order the detail names them."""


def _first_error(text: str) -> str:
    """The first compiler ``error:`` in *text*, past the warnings, or its first line."""
    found = _COMPILER_ERROR.search(text)
    if found is not None:
        return found.group("text").strip()
    return text.splitlines()[0].strip()


def shader_error_outcome(lines: Sequence[ProjectMLogLine]) -> CheckOutcome:
    """The shader-error verdict from a preset load's log lines.

    Fails when the warp or composite shader did not translate or compile,
    with a detail such as ``warp, composite: array index must be < 5``.
    """
    stages: set[str] = set()
    messages: list[str] = []
    for line in lines:
        text = line.text.strip()
        stage = _STAGE.match(text)
        if stage is not None:
            stages.add(stage.group("stage"))
            continue
        message = _MESSAGE.match(text)
        if message is not None:
            messages.append(_first_error(message.group("text")))
    if not stages and not messages:
        return CheckOutcome("shader_error", True, "")
    named = ", ".join(stage for stage in STAGE_ORDER if stage in stages) or "shader"
    detail = f"{named}: {messages[0]}" if messages else named
    return CheckOutcome("shader_error", False, clip_detail(detail))
