"""First-run offer to lower the preview quality on a computer with no graphics card.

When the editor finds a software OpenGL renderer on the first run, it asks
once whether to set the preview quality to Performance. Either answer (or
Esc) marks the step done in the user config, so it never asks again; quitting
before answering asks again next launch. Like the latency setup prompt, it
waits until no other dialog is open.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

import yaml

from cleave.config_schema.editor import (
    DEFAULT_EDITOR_PREVIEW_QUALITY,
    EDITOR_PREVIEW_QUALITY_LABELS,
    SOFTWARE_RENDERER_PREVIEW_QUALITY,
)
from cleave.user_config import persist_first_run_state, saved_first_run_state
from cleave.viz.modal import ButtonRole, ModalHost, ModalOption

PREVIEW_QUALITY_SETUP_TITLE = "No graphics card found"
_SOFTWARE_LABEL = EDITOR_PREVIEW_QUALITY_LABELS[SOFTWARE_RENDERER_PREVIEW_QUALITY]
_DEFAULT_LABEL = EDITOR_PREVIEW_QUALITY_LABELS[DEFAULT_EDITOR_PREVIEW_QUALITY]
_BODY = (
    "Cleave could not find a graphics card, so it draws the preview on the "
    "CPU, which can stutter. Set the preview quality to "
    f"{_SOFTWARE_LABEL} for a smoother preview? Renders are not affected, "
    "and you can change it any time in View > Preview quality."
)
USE_SOFTWARE_QUALITY_LABEL = f"Use {_SOFTWARE_LABEL}"
KEEP_DEFAULT_QUALITY_LABEL = f"Keep {_DEFAULT_LABEL}"


def mark_preview_quality_detected() -> None:
    """Record that the first-run preview quality check is done."""
    try:
        persist_first_run_state(
            replace(saved_first_run_state(), preview_quality_detected=True)
        )
    except (OSError, ValueError, yaml.YAMLError):
        return


class PreviewQualitySetupFlow:
    """The first-run preview quality offer.

    :meth:`request` arms it; :meth:`tick` opens it once no other dialog is on
    screen. *set_quality* applies the lower quality when the user accepts.
    """

    def __init__(
        self,
        modal_host: ModalHost,
        *,
        set_quality: Callable[[], None],
        busy: Callable[[], bool],
    ) -> None:
        self._modal_host = modal_host
        self._set_quality = set_quality
        self._busy = busy
        self._pending = False

    @property
    def pending(self) -> bool:
        return self._pending

    def request(self) -> None:
        self._pending = True

    def tick(self) -> None:
        if not self._pending or self._modal_host.active or self._busy():
            return
        self._pending = False
        self._modal_host.prompt_buttons(
            PREVIEW_QUALITY_SETUP_TITLE,
            [
                ModalOption(KEEP_DEFAULT_QUALITY_LABEL, mark_preview_quality_detected),
                ModalOption(USE_SOFTWARE_QUALITY_LABEL, self._accept, ButtonRole.PRIMARY),
            ],
            on_dismiss=mark_preview_quality_detected,
            initial_focus_index=1,
            body=_BODY,
            help=(_BODY,),
        )

    def _accept(self) -> None:
        mark_preview_quality_detected()
        self._set_quality()
