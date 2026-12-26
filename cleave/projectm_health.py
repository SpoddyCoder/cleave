"""Drain projectM preset load failures and log messages for live stem layers."""

from __future__ import annotations

import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from cleave.preset_screening.missing_textures import (
    missing_texture_name,
    missing_texture_names,
)
from cleave.preset_screening.shader_errors import is_shader_line, shader_failure
from cleave.projectm import ProjectMLogLine, drain_log_lines
from cleave.viz.layer import StemLayer
from cleave.viz.preset_switching import (
    EMPTY_PRESET_LIST_NOTIFICATION,
    layer_notification,
)

PRESET_FAILURE_REPEAT_SEC = 10.0
PROJECTM_LOG_NOTIFICATION_PREFIX = "projectM: "


@dataclass
class PresetFailureNotifyTracker:
    """The last failure toasted per layer slot: ``(preset key, when)``."""

    last_notify: dict[str, tuple[str, float]] = field(default_factory=dict)


def failure_reason(message: str, filename: str) -> str:
    """libprojectM's failure text, readable: no ``[Context]`` tag, the file's
    name instead of its path, and no full stop."""
    text = message.strip()
    if text.startswith("[") and "] " in text:
        text = text.split("] ", 1)[1]
    if filename:
        text = text.replace(filename, Path(filename).name)
    return text.rstrip(".") or "unknown error"


def preset_failure_text(filename: str, message: str) -> str:
    """Such as ``Failed to load x.milk: Could not compile per-frame code: ...``."""
    name = Path(filename).name if filename else "preset"
    return f"Failed to load {name}: {failure_reason(message, filename)}"


@dataclass
class ProjectMLogNotifyTracker:
    """Messages already toasted, keyed by layer slot (``None`` when unattributed).

    A layer's messages are forgotten when it loads another preset
    (``preset_serials`` holds the :attr:`ProjectM.preset_serial` last seen), so
    each preset reports its own warnings, such as a texture an earlier preset
    also lacked.
    """

    seen_messages: set[tuple[str | None, str]] = field(default_factory=set)
    preset_serials: dict[str, int] = field(default_factory=dict)

    def note_preset(self, slot: str, serial: int) -> None:
        """Forget *slot*'s toasted messages when its preset serial moved on."""
        if self.preset_serials.get(slot) == serial:
            return
        self.preset_serials[slot] = serial
        self.seen_messages = {key for key in self.seen_messages if key[0] != slot}


def log_toasts(lines: Sequence[ProjectMLogLine]) -> list[str]:
    """One-line toasts for a batch of libprojectM log lines.

    A shader failure becomes one toast naming the stages and the first
    compiler error, such as ``Shader error in warp: array index must be < 5``,
    and missing textures one listing their names. Any other line shows only its
    first line, behind :data:`PROJECTM_LOG_NOTIFICATION_PREFIX`.
    """
    toasts: list[str] = []
    failure = shader_failure(lines)
    if failure is not None:
        text = "Shader error"
        if failure.stages:
            text += " in " + ", ".join(failure.stages)
        if failure.message:
            text += f": {failure.message}"
        toasts.append(text)
    names = missing_texture_names(lines)
    if names:
        noun = "Missing texture" if len(names) == 1 else "Missing textures"
        toasts.append(f"{noun}: {', '.join(names)}")
    for line in lines:
        if is_shader_line(line.text) or missing_texture_name(line.text) is not None:
            continue
        lines_of_text = line.text.strip().splitlines()
        if lines_of_text:
            toasts.append(f"{PROJECTM_LOG_NOTIFICATION_PREFIX}{lines_of_text[0].strip()}")
    return toasts


def drain_projectm_log_notifications(
    layers: Sequence[StemLayer] = (),
    *,
    layer_z_order: Sequence[str] = (),
    on_notification: Callable[[str], None] | None = None,
    log_notify_tracker: ProjectMLogNotifyTracker | None = None,
    unnamed_slot: str | None = None,
) -> None:
    """Drain queued Warning+ libprojectM logs as one-line toasts (:func:`log_toasts`);
    each toast shows once per layer and preset (unattributed ones once per session).

    Lines emitted inside a layer's libprojectM call carry that layer's panel number,
    except *unnamed_slot* (a layer the preset browser borrows).
    """
    tracker = (
        log_notify_tracker
        if log_notify_tracker is not None
        else ProjectMLogNotifyTracker()
    )
    pending: list[tuple[str | None, str]] = [
        (None, toast) for toast in log_toasts(drain_log_lines())
    ]
    for layer in layers:
        tracker.note_preset(layer.slot, layer.pm.preset_serial)
        pending.extend((layer.slot, toast) for toast in log_toasts(layer.pm.drain_log_lines()))
    for slot, toast in pending:
        key = (slot, toast)
        if key in tracker.seen_messages:
            continue
        tracker.seen_messages.add(key)
        formatted = toast
        if slot is not None and slot != unnamed_slot and slot in layer_z_order:
            formatted = layer_notification(layer_z_order, slot, formatted)
        if on_notification is not None:
            on_notification(formatted)
        else:
            print(formatted, file=sys.stderr, flush=True)


def drain_stem_layers_preset_failures(
    layers: list[StemLayer],
    *,
    layer_z_order: Sequence[str],
    on_notification: Callable[[str], None] | None = None,
    failure_notify_tracker: PresetFailureNotifyTracker | None = None,
    unnamed_slot: str | None = None,
) -> None:
    """Drain queued preset failures; toast each one with libprojectM's reason.

    A layer that fails on the same preset again within
    :data:`PRESET_FAILURE_REPEAT_SEC` is not toasted again. A failure on
    *unnamed_slot* (a layer the preset browser borrows) names no layer.
    """
    tracker = (
        failure_notify_tracker
        if failure_notify_tracker is not None
        else PresetFailureNotifyTracker()
    )
    now = time.monotonic()
    for layer in layers:
        failures = layer.pm.drain_preset_failures()
        for failure in failures:
            if failure.exhausted:
                if on_notification is not None:
                    on_notification(
                        layer_notification(
                            layer_z_order,
                            layer.slot,
                            EMPTY_PRESET_LIST_NOTIFICATION,
                        )
                    )
                continue
            if on_notification is None:
                continue
            last = tracker.last_notify.get(layer.slot)
            if (
                last is not None
                and last[0] == failure.filename
                and now - last[1] < PRESET_FAILURE_REPEAT_SEC
            ):
                continue
            text = preset_failure_text(failure.filename, failure.message)
            on_notification(
                text
                if layer.slot == unnamed_slot
                else layer_notification(layer_z_order, layer.slot, text)
            )
            tracker.last_notify[layer.slot] = (failure.filename, now)
