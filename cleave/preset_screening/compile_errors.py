"""The compile-error check: presets that load with some of their code broken.

Since libprojectM 4.2 a preset whose expression code fails to compile still
loads: projectM logs a warning and skips that code block. The preset often
sits still or looks plain. This check fails a preset when its init,
per-frame, or per-pixel code does not compile. A custom wave or shape whose
code does not compile only loses that wave or shape, so it passes with the
line kept in the detail.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from cleave.preset_screening.checks import clip_detail
from cleave.preset_screening.protocol import CheckOutcome
from cleave.projectm import ProjectMLogLine

_MAIN_BLOCK = re.compile(
    r"^\[(?:PerFrameContext|PerPixelContext)\] Could not compile "
    r"(?P<block>per-frame INIT|per-frame init|per-frame|per-pixel) code"
    r"(?:[.:]\s*(?P<message>.*))?$",
    re.DOTALL,
)
_CUSTOM = re.compile(
    r"^\[(?:ShapePerFrameContext|WaveformPerFrameContext|WaveformPerPointContext)\] "
    r"(?P<text>Could not compile custom .*)$",
    re.DOTALL,
)
_POSITION = re.compile(r"\s*\(L(\d+) C(\d+)\)\s*$")

BLOCK_ORDER = ("init", "per-frame", "per-pixel")
"""Main code blocks in the order the detail names them."""


def _block_name(raw: str) -> str:
    return "init" if "init" in raw.lower() else raw


def _message(raw: str | None) -> str:
    text = " ".join((raw or "").split())
    text = _POSITION.sub(r" (L\1 C\2)", text).strip()
    return text or "could not compile"


def compile_error_outcome(lines: Sequence[ProjectMLogLine]) -> CheckOutcome:
    """The compile-error verdict from a preset load's log lines.

    Fails when the init, per-frame, or per-pixel code did not compile, with
    a detail such as ``per-frame: syntax error, unexpected ... (L3 C12)``.
    Custom wave and shape compile failures pass with their text kept.
    """
    failed: dict[str, list[str]] = {}
    custom: list[str] = []
    for line in lines:
        text = line.text.strip()
        main = _MAIN_BLOCK.match(text)
        if main is not None:
            block = _block_name(main.group("block"))
            failed.setdefault(block, []).append(_message(main.group("message")))
            continue
        other = _CUSTOM.match(text)
        if other is not None:
            custom.append(other.group("text"))
    if failed:
        parts = [
            f"{block}: {message}"
            for block in BLOCK_ORDER
            for message in failed.get(block, ())
        ]
        return CheckOutcome("compile_error", False, clip_detail("; ".join(parts + custom)))
    return CheckOutcome("compile_error", True, clip_detail("; ".join(custom)))
