"""Stem split and signal analysis in a child ``cleave separate`` process.

Demucs and the signal extraction hold the GIL in long stretches (librosa's
pitch tracking especially), which would stall the editor's window if they ran
in its process. :func:`run_separate_in_child` runs ``cleave separate --worker``
instead and turns its progress lines into ``on_progress`` calls.

The child prints one JSON event per line on stdout, after
:data:`EVENT_PREFIX`: ``progress`` (``message``, ``fraction``), then ``done``
(``project_dir``) or ``error`` (``message``). Other stdout lines are ignored,
and the end of stderr explains a child that exits without an event.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import traceback
from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import IO, Any

from cleave.paths import is_frozen
from cleave.stems import StemCount, StemSource

EVENT_PREFIX = "CLEAVE_SEPARATE "
_STDERR_TAIL_LINES = 24


def format_event(kind: str, **fields: Any) -> str:
    return EVENT_PREFIX + json.dumps({"event": kind, **fields})


def parse_event(line: str) -> dict[str, Any] | None:
    """The event on *line*, or None for a line that is not one."""
    text = line.strip()
    if not text.startswith(EVENT_PREFIX):
        return None
    try:
        event = json.loads(text[len(EVENT_PREFIX) :])
    except ValueError:
        return None
    if not isinstance(event, dict) or not isinstance(event.get("event"), str):
        return None
    return event


def separate_worker_argv(
    target: Path | str,
    *,
    high_quality: bool,
    force: bool,
    stem_count: StemCount | None,
    beat_detection_stem: StemSource | None,
    frozen: bool | None = None,
    executable: str | None = None,
) -> list[str]:
    exe = sys.executable if executable is None else executable
    use_frozen = is_frozen() if frozen is None else frozen
    cmd = [exe] if use_frozen else [exe, "-m", "cleave"]
    cmd.extend(["separate", os.fspath(target), "--worker"])
    if high_quality:
        cmd.append("--high-quality")
    if force:
        cmd.append("--force")
    if stem_count is not None:
        cmd.extend(["--stems", str(stem_count)])
    if beat_detection_stem is not None:
        cmd.extend(["--beat-detection-stem", beat_detection_stem])
    return cmd


def run_worker(
    target: Path | str,
    *,
    high_quality: bool,
    force: bool,
    stem_count: StemCount | None,
    beat_detection_stem: StemSource | None,
    out: IO[str] | None = None,
) -> int:
    """Child side: split and analyse *target*, printing events. Returns the exit code."""
    from cleave.separate import run_separate

    stream = sys.stdout if out is None else out

    def emit(kind: str, **fields: Any) -> None:
        print(format_event(kind, **fields), file=stream, flush=True)

    def report(message: str, fraction: float | None) -> None:
        emit("progress", message=message, fraction=fraction)

    try:
        project_dir = run_separate(
            target,
            high_quality=high_quality,
            force=force,
            stem_count=stem_count,
            beat_detection_stem=beat_detection_stem,
            on_progress=report,
        )
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        emit("error", message=str(exc))
        return 1
    except Exception as exc:  # noqa: BLE001 - reported to the editor, traceback on stderr
        traceback.print_exc()
        emit("error", message=f"Stem split failed: {exc}")
        return 1
    emit("done", project_dir=os.fspath(project_dir))
    return 0


def _popen_kwargs() -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "bufsize": 1,
    }
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    else:
        kwargs["start_new_session"] = True
    return kwargs


def run_separate_in_child(
    target: Path | str,
    *,
    high_quality: bool = False,
    force: bool = False,
    stem_count: StemCount | None = None,
    beat_detection_stem: StemSource | None = None,
    on_progress: Callable[[str, float | None], object] | None = None,
) -> Path:
    """Run :func:`cleave.separate.run_separate` in a child process.

    Blocks until the child exits and returns the project directory. Raises
    :class:`RuntimeError` with the child's message when it fails.
    """
    argv = separate_worker_argv(
        target,
        high_quality=high_quality,
        force=force,
        stem_count=stem_count,
        beat_detection_stem=beat_detection_stem,
    )
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    env.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    try:
        proc = subprocess.Popen(argv, env=env, **_popen_kwargs())
    except OSError as exc:
        raise RuntimeError(f"Could not start the stem split: {exc}") from exc

    stderr_tail: deque[str] = deque(maxlen=_STDERR_TAIL_LINES)

    def read_stderr() -> None:
        assert proc.stderr is not None
        for raw in proc.stderr:
            text = raw.rstrip()
            if text:
                stderr_tail.append(text)

    reader = threading.Thread(
        target=read_stderr, name="cleave-separate-stderr", daemon=True
    )
    reader.start()
    project_dir: Path | None = None
    error: str | None = None
    assert proc.stdout is not None
    for raw in proc.stdout:
        event = parse_event(raw)
        if event is None:
            continue
        kind = event["event"]
        if kind == "progress" and on_progress is not None:
            fraction = event.get("fraction")
            on_progress(
                str(event.get("message", "")),
                None if fraction is None else float(fraction),
            )
        elif kind == "done":
            project_dir = Path(event["project_dir"])
        elif kind == "error":
            error = str(event.get("message", ""))
    code = proc.wait()
    reader.join(timeout=5)
    if code == 0 and project_dir is not None:
        return project_dir
    if error:
        raise RuntimeError(error)
    detail = stderr_tail[-1] if stderr_tail else f"exit code {code}"
    raise RuntimeError(f"Stem split failed: {detail}")
