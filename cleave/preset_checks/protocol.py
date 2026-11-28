"""JSON lines between the editor (or CLI) and the checker child process.

The parent sends one :class:`CheckRequest` line on stdin. The child answers
on stdout with ``ready``, then ``start`` and ``result`` per preset,
``heartbeat`` while it works, and ``done`` (or ``error``) at the end.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Literal

from cleave.preset_checks.checks import CHECK_IDS, CheckId


@dataclass(frozen=True)
class PresetJob:
    hash: str
    path: str


@dataclass(frozen=True)
class CheckRequest:
    presets: tuple[PresetJob, ...]
    checks: tuple[CheckId, ...]
    texture_paths: tuple[str, ...] = ()


@dataclass(frozen=True)
class CheckOutcome:
    """One check's answer for one preset, before it gets a cache key."""

    check: CheckId
    passed: bool
    detail: str = ""


EventType = Literal["ready", "start", "result", "heartbeat", "done", "error"]


@dataclass(frozen=True)
class WorkerEvent:
    type: EventType
    hash: str = ""
    outcomes: tuple[CheckOutcome, ...] = ()
    elapsed: float = 0.0
    message: str = ""
    """``ready``: the libprojectM version; ``error``: what went wrong."""
    extra: dict[str, object] = field(default_factory=dict)


class ProtocolError(ValueError):
    """A line that is not a checker message."""


def encode_request(request: CheckRequest) -> str:
    return json.dumps(
        {
            "presets": [{"hash": job.hash, "path": job.path} for job in request.presets],
            "checks": list(request.checks),
            "texture_paths": list(request.texture_paths),
        }
    )


def decode_request(line: str) -> CheckRequest:
    try:
        raw = json.loads(line)
        presets = tuple(
            PresetJob(hash=str(item["hash"]), path=str(item["path"]))
            for item in raw["presets"]
        )
        checks = tuple(_check_id(item) for item in raw["checks"])
        textures = tuple(str(item) for item in raw.get("texture_paths", ()))
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        raise ProtocolError(f"bad check request: {exc}") from exc
    return CheckRequest(presets=presets, checks=checks, texture_paths=textures)


def _check_id(raw: object) -> CheckId:
    if raw not in CHECK_IDS:
        raise ProtocolError(f"unknown check {raw!r}")
    return raw  # type: ignore[return-value]


def encode_event(event: WorkerEvent) -> str:
    payload: dict[str, object] = {"type": event.type}
    if event.hash:
        payload["hash"] = event.hash
    if event.outcomes:
        payload["outcomes"] = [
            {"check": o.check, "passed": o.passed, "detail": o.detail}
            for o in event.outcomes
        ]
    if event.elapsed:
        payload["elapsed"] = round(event.elapsed, 4)
    if event.message:
        payload["message"] = event.message
    return json.dumps(payload)


def decode_event(line: str) -> WorkerEvent:
    try:
        raw = json.loads(line)
        kind = raw["type"]
        if kind not in ("ready", "start", "result", "heartbeat", "done", "error"):
            raise ProtocolError(f"unknown event {kind!r}")
        outcomes = tuple(
            CheckOutcome(
                check=_check_id(item["check"]),
                passed=bool(item["passed"]),
                detail=str(item.get("detail", "")),
            )
            for item in raw.get("outcomes", ())
        )
        return WorkerEvent(
            type=kind,
            hash=str(raw.get("hash", "")),
            outcomes=outcomes,
            elapsed=float(raw.get("elapsed", 0.0)),
            message=str(raw.get("message", "")),
        )
    except (json.JSONDecodeError, KeyError, TypeError, ValueError, AttributeError) as exc:
        if isinstance(exc, ProtocolError):
            raise
        raise ProtocolError(f"bad checker line: {line[:80]!r}") from exc
