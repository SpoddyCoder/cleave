"""One-time notice that this computer renders at 8 bits per channel.

High precision rendering on auto falls back to 8-bit buffers when the GL
renderer is software or cannot draw 16-bit float buffers. The editor says so
once, in a toast, and records it in the user config so it never repeats.
"""

from __future__ import annotations

from dataclasses import replace

import yaml

from cleave.gl_color_format import HighPrecisionSupport
from cleave.user_config import persist_first_run_state, saved_first_run_state


def high_precision_fallback_notice(
    setting: str, support: HighPrecisionSupport, *, noticed: bool
) -> str | None:
    """The toast text when auto fell back to 8 bits and it was never shown."""
    if noticed or setting != "auto" or support.supported:
        return None
    return (
        f"Rendering at 8 bits per channel: {support.reason}. "
        "See Settings > Dev Tools"
    )


def mark_high_precision_fallback_noticed() -> None:
    """Record that the fallback notice was shown."""
    try:
        persist_first_run_state(
            replace(saved_first_run_state(), high_precision_fallback_noticed=True)
        )
    except (OSError, ValueError, yaml.YAMLError):
        return
