"""Stand-in checker child speaking the worker protocol, for scan tests.

Each preset's path names what it does: ``crash`` exits mid-preset, ``hang``
sleeps forever, ``bad`` fails to load (only the load-error verdict, as the
real runner answers), ``dark`` fails the too-dark check, ``broken`` fails the
compile-error check, ``shader`` the shader-error check, ``notex`` the
missing-texture check, ``meet`` waits until three checkers each hold a
``meet`` preset, anything else passes.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

MEET_COUNT = 3


def _meet(preset: Path) -> None:
    """Return once ``MEET_COUNT`` checkers have arrived; one alone waits forever."""
    preset.with_suffix(".arrived").touch()
    while len(list(preset.parent.glob("*.arrived"))) < MEET_COUNT:
        time.sleep(0.01)


def main() -> None:
    request = json.loads(sys.stdin.readline())
    out = sys.stdout
    out.write(json.dumps({"type": "ready", "message": "fake"}) + "\n")
    out.flush()
    for line in sys.stdin:
        if not line.strip():
            continue
        job = json.loads(line)
        name = os.path.basename(job["path"])
        out.write(json.dumps({"type": "start", "hash": job["hash"]}) + "\n")
        out.flush()
        if name.startswith("crash"):
            os._exit(1)
        if name.startswith("hang"):
            time.sleep(60)
        if name.startswith("slow"):
            time.sleep(0.3)
        if name.startswith("meet"):
            _meet(Path(job["path"]))
        if name.startswith("bad"):
            outcomes = [{"check": "load_error", "passed": False, "detail": "parse error"}]
        else:
            dark = name.startswith("dark")
            broken = name.startswith("broken")
            shader = name.startswith("shader")
            notex = name.startswith("notex")
            outcomes = [
                {
                    "check": check,
                    "passed": not (
                        (dark and check == "too_dark")
                        or (broken and check == "compile_error")
                        or (shader and check == "shader_error")
                        or (notex and check == "missing_texture")
                    ),
                    "detail": f"level {request.get('dark_level', 0)}" if dark else "",
                }
                for check in request["checks"]
            ]
        out.write(
            json.dumps({"type": "result", "hash": job["hash"], "outcomes": outcomes}) + "\n"
        )
        out.flush()
    out.write(json.dumps({"type": "done"}) + "\n")
    out.flush()


if __name__ == "__main__":
    main()
