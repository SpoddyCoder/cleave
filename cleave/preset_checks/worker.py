"""``cleave check-presets --worker``: the checker child process.

Some presets hang or crash libprojectM, so checks run here, never in the
editor. The parent (:mod:`cleave.preset_checks.scan`) restarts this process
after a crash and skips the preset it was on.
"""

from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path
from typing import TextIO

from cleave.preset_checks.checks import CHECK_HEIGHT, CHECK_WIDTH
from cleave.preset_checks.protocol import (
    ProtocolError,
    WorkerEvent,
    decode_job,
    decode_request,
    encode_event,
)

HEARTBEAT_SEC = 1.0


class _Channel:
    """Thread-safe event writer on the protocol stream."""

    def __init__(self, stream: TextIO) -> None:
        self._stream = stream
        self._lock = threading.Lock()

    def send(self, event: WorkerEvent) -> None:
        with self._lock:
            self._stream.write(encode_event(event) + "\n")
            self._stream.flush()


def _open_hidden_window() -> None:
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    import pygame

    pygame.init()
    pygame.display.set_mode((CHECK_WIDTH, CHECK_HEIGHT), pygame.OPENGL | pygame.HIDDEN)


def run_worker(stdin: TextIO | None = None, stdout: TextIO | None = None) -> int:
    """Read the request, then check and report each preset line until stdin closes."""
    channel = _Channel(stdout or sys.stdout)
    # Stray prints from libraries must not corrupt the protocol stream.
    sys.stdout = sys.stderr
    source = stdin or sys.stdin
    line = source.readline()
    try:
        request = decode_request(line)
    except ProtocolError as exc:
        channel.send(WorkerEvent("error", message=str(exc)))
        return 2
    try:
        _open_hidden_window()
        from cleave.preset_checks.runner import PresetRunner
        from cleave.projectm import library_version_string

        runner = PresetRunner(
            request.texture_paths, request.dark_level, request.white_share
        )
    except Exception as exc:  # noqa: BLE001 - any GL or library failure ends the run
        channel.send(WorkerEvent("error", message=f"could not start the checker: {exc}"))
        return 3
    channel.send(WorkerEvent("ready", message=library_version_string()))
    stop = threading.Event()

    def beat() -> None:
        while not stop.wait(HEARTBEAT_SEC):
            channel.send(WorkerEvent("heartbeat"))

    threading.Thread(target=beat, name="cleave-check-heartbeat", daemon=True).start()
    try:
        for line in source:
            if not line.strip():
                continue
            try:
                job = decode_job(line)
            except ProtocolError as exc:
                channel.send(WorkerEvent("error", message=str(exc)))
                return 2
            channel.send(WorkerEvent("start", hash=job.hash))
            started = time.perf_counter()
            outcomes = runner.check(Path(job.path), request.checks)
            channel.send(
                WorkerEvent(
                    "result",
                    hash=job.hash,
                    outcomes=outcomes,
                    elapsed=time.perf_counter() - started,
                )
            )
        channel.send(WorkerEvent("done"))
    finally:
        stop.set()
        runner.close()
    return 0
