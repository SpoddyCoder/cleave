"""Drain projectM preset load failures and log messages for live stem layers."""

from __future__ import annotations

import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from cleave.projectm import drain_log_messages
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
    """Messages already toasted, keyed by layer slot (``None`` when unattributed)."""

    seen_messages: set[tuple[str | None, str]] = field(default_factory=set)


def drain_projectm_log_notifications(
    layers: Sequence[StemLayer] = (),
    *,
    layer_z_order: Sequence[str] = (),
    on_notification: Callable[[str], None] | None = None,
    log_notify_tracker: ProjectMLogNotifyTracker | None = None,
) -> None:
    """Drain queued Warning+ libprojectM logs; toast once per layer and message per session.

    Lines emitted inside a layer's libprojectM call carry that layer's panel number.
    """
    tracker = (
        log_notify_tracker
        if log_notify_tracker is not None
        else ProjectMLogNotifyTracker()
    )
    pending: list[tuple[str | None, str]] = [
        (None, message) for message in drain_log_messages()
    ]
    for layer in layers:
        pending.extend((layer.slot, message) for message in layer.pm.drain_log_messages())
    for slot, message in pending:
        key = (slot, message)
        if key in tracker.seen_messages:
            continue
        tracker.seen_messages.add(key)
        formatted = f"{PROJECTM_LOG_NOTIFICATION_PREFIX}{message}"
        if slot is not None and slot in layer_z_order:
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
    on_load_failure: Callable[[str, str, str], None] | None = None,
) -> None:
    """Drain queued preset failures; toast each one with libprojectM's reason.

    A layer that fails on the same preset again within
    :data:`PRESET_FAILURE_REPEAT_SEC` is not toasted again. *on_load_failure*
    gets ``(slot, filename, message)`` for every preset that failed to load.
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
            if on_load_failure is not None and failure.filename:
                on_load_failure(layer.slot, failure.filename, failure.message)
            if on_notification is None:
                continue
            last = tracker.last_notify.get(layer.slot)
            if (
                last is not None
                and last[0] == failure.filename
                and now - last[1] < PRESET_FAILURE_REPEAT_SEC
            ):
                continue
            on_notification(
                layer_notification(
                    layer_z_order,
                    layer.slot,
                    preset_failure_text(failure.filename, failure.message),
                )
            )
            tracker.last_notify[layer.slot] = (failure.filename, now)
