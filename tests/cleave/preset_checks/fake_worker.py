"""Stand-in checker child speaking the worker protocol, for scan tests.

Each preset's path names what it does: ``crash`` exits mid-preset, ``hang``
sleeps forever, ``bad`` fails the load-error check, anything else passes.
"""

from __future__ import annotations

import json
import os
import sys
import time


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
        passed = not name.startswith("bad")
        outcomes = [
            {"check": check, "passed": passed, "detail": "" if passed else "parse error"}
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
