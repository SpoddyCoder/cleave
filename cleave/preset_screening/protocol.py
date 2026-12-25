"""JSON lines between the editor (or CLI) and the checker child process.

The parent sends one :class:`CheckRequest` line on stdin, then one
:class:`PresetJob` line per preset as the child becomes free, and closes
stdin when there is no more work. The child answers on stdout with
``ready``, then ``start`` and ``result`` per preset, ``heartbeat`` while it
works, and ``done`` (or ``error``) at the end.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Literal

from cleave.preset_screening.checks import CHECK_IDS, CheckId


@dataclass(frozen=True)
class PresetJob:
    hash: str
    path: str


@dataclass(frozen=True)
class CheckRequest:
    """The first line: which checks to run, where textures live, and the
    render checks' thresholds."""

    checks: tuple[CheckId, ...]
    texture_paths: tuple[str, ...] = ()
    dark_level: float = 0.0
    dark_share: float = 1.0
    white_share: float = 1.0
    white_run_sec: float = 0.0
    faded_brightness: float = 1.0
    faded_contrast: float = 0.0
    faded_share: float = 1.0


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
    """``result``: numbers that are no check's verdict (preset traits)."""


class ProtocolError(ValueError):
    """A line that is not a checker message."""


def encode_request(request: CheckRequest) -> str:
    return json.dumps(
        {
            "checks": list(request.checks),
            "texture_paths": list(request.texture_paths),
            "dark_level": request.dark_level,
            "dark_share": request.dark_share,
            "white_share": request.white_share,
            "white_run_sec": request.white_run_sec,
            "faded_brightness": request.faded_brightness,
            "faded_contrast": request.faded_contrast,
            "faded_share": request.faded_share,
        }
    )


def decode_request(line: str) -> CheckRequest:
    try:
        raw = json.loads(line)
        checks = tuple(_check_id(item) for item in raw["checks"])
        textures = tuple(str(item) for item in raw.get("texture_paths", ()))
        dark_level = float(raw.get("dark_level", 0.0))
        dark_share = float(raw.get("dark_share", 1.0))
        white_share = float(raw.get("white_share", 1.0))
        white_run_sec = float(raw.get("white_run_sec", 0.0))
        faded_brightness = float(raw.get("faded_brightness", 1.0))
        faded_contrast = float(raw.get("faded_contrast", 0.0))
        faded_share = float(raw.get("faded_share", 1.0))
    except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        raise ProtocolError(f"bad check request: {exc}") from exc
    return CheckRequest(
        checks=checks,
        texture_paths=textures,
        dark_level=dark_level,
        dark_share=dark_share,
        white_share=white_share,
        white_run_sec=white_run_sec,
        faded_brightness=faded_brightness,
        faded_contrast=faded_contrast,
        faded_share=faded_share,
    )


def encode_job(job: PresetJob) -> str:
    return json.dumps({"hash": job.hash, "path": job.path})


def decode_job(line: str) -> PresetJob:
    try:
        raw = json.loads(line)
        return PresetJob(hash=str(raw["hash"]), path=str(raw["path"]))
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        raise ProtocolError(f"bad preset line: {line[:80]!r}") from exc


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
    if event.extra:
        payload["extra"] = event.extra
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
            extra=dict(raw.get("extra", {})),
        )
    except (json.JSONDecodeError, KeyError, TypeError, ValueError, AttributeError) as exc:
        if isinstance(exc, ProtocolError):
            raise
        raise ProtocolError(f"bad checker line: {line[:80]!r}") from exc
