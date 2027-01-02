"""Drive the live editor through scripted steps, save window captures, then quit.

Usage (from the repo root, always backgrounded and under a hard limit; see SKILL.md):

    CAPTURE_DIR=<work dir> GALLIUM_DRIVER=d3d12 timeout 120 \
        /home/fernpa/anaconda3/envs/cleave/bin/python \
        .claude/skills/update-user-guide/scripts/harness.py <steps.py> [project-slug]

CAPTURE_DIR holds data/ and config/ (made by setup_capture.sh) and receives
out/<name>.png. The editor quits on its own as soon as the last step runs.

A steps module may set PROJECT, the project to open (the full mix one unless it
does), and defines STEPS, a list of tuples:
  ("wait", frames)
  ("key", "name", ["ctrl", "shift", "alt"])   pygame key name: "h", "f10", "return"
  ("move", x, y)
  ("click", x, y [, button])                  1 left, 3 right
  ("dclick", x, y)
  ("wheel", x, y, dy)
  ("call", fn)                                fn(rt, loop)
  ("shot", "name")                            full window -> out/<name>.png

Two stall guards end a stuck run early (exit 3 or a faulthandler dump):
a Python watchdog thread, and faulthandler's C-level timer, which still
fires when a native call (projectM, GL) holds the GIL. Both re-arm every
frame, so they only trip when no frame has run for STALL_SEC (default 30).
"""

from __future__ import annotations

import faulthandler
import importlib.util
import os
import sys
import threading
import time
import traceback
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
WORK = Path(os.environ["CAPTURE_DIR"]).resolve()
os.environ["CLEAVE_DATA"] = str(WORK / "data")
os.environ["XDG_CONFIG_HOME"] = str(WORK / "config")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
STALL_SEC = float(os.environ.get("STALL_SEC", "30"))

sys.path.insert(0, str(REPO))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pygame  # noqa: E402
from OpenGL import GL  # noqa: E402
from PIL import Image  # noqa: E402

from cleave.viz import live_frame_loop as lfl  # noqa: E402
from cleave.viz import mix_player as _mp  # noqa: E402

_mp.MixPlayer.start = lambda self: None  # silent: no audio device

spec = importlib.util.spec_from_file_location("shot_steps", sys.argv[1])
steps_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(steps_module)
STEPS = list(steps_module.STEPS)
OUT = WORK / "out"
OUT.mkdir(parents=True, exist_ok=True)

_MODS = {"ctrl": pygame.KMOD_CTRL, "shift": pygame.KMOD_SHIFT, "alt": pygame.KMOD_ALT}
_state = {"wait": 30, "shot": None, "beat": time.monotonic(), "n": 0}


def _watchdog() -> None:
    while True:
        time.sleep(2)
        idle = time.monotonic() - _state["beat"]
        if idle > STALL_SEC:
            print(f"WATCHDOG: no frame for {idle:.0f}s, {len(STEPS)} steps left; next: {STEPS[:1]}", flush=True)
            faulthandler.dump_traceback(all_threads=True)
            os._exit(3)


threading.Thread(target=_watchdog, daemon=True).start()
# Covers start-up until the first frame; re-armed with STALL_SEC every frame.
faulthandler.dump_traceback_later(90, exit=True)

_real_flip = pygame.display.flip


def _flip() -> None:
    name = _state["shot"]
    if name is not None:
        _state["shot"] = None
        w, h = pygame.display.get_surface().get_size()
        GL.glReadBuffer(GL.GL_BACK)
        GL.glBindFramebuffer(GL.GL_READ_FRAMEBUFFER, 0)
        data = GL.glReadPixels(0, 0, w, h, GL.GL_RGB, GL.GL_UNSIGNED_BYTE)
        img = Image.frombytes("RGB", (w, h), data).transpose(Image.FLIP_TOP_BOTTOM)
        img.save(OUT / f"{name}.png")
        print("shot", name, w, h, flush=True)
    _real_flip()


pygame.display.flip = _flip


def _post_key(name: str, mods: list[str]) -> None:
    key = pygame.key.key_code(name)
    mod = 0
    for m in mods:
        mod |= _MODS[m]
    pygame.key.set_mods(mod)
    uni = name if len(name) == 1 and not mod else ""
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=key, mod=mod, unicode=uni, scancode=0))
    pygame.event.post(pygame.event.Event(pygame.KEYUP, key=key, mod=mod, unicode=uni, scancode=0))


def _post_mouse(kind: str, x: float, y: float, button: int = 1) -> None:
    pos = (int(x), int(y))
    pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0), touch=False))
    if kind == "move":
        return
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=button, touch=False))
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=button, touch=False))


def _run_step(loop, step: tuple) -> None:
    kind = step[0]
    if kind == "wait":
        _state["wait"] = step[1]
    elif kind == "key":
        pygame.key.set_mods(0)
        _post_key(step[1], step[2] if len(step) > 2 else [])
        _state["wait"] = 3
    elif kind in ("move", "click"):
        _post_mouse(kind, step[1], step[2], step[3] if len(step) > 3 else 1)
        _state["wait"] = 3
    elif kind == "dclick":
        _post_mouse("click", step[1], step[2])
        _post_mouse("click", step[1], step[2])
        _state["wait"] = 3
    elif kind == "wheel":
        _post_mouse("move", step[1], step[2])
        pygame.event.post(pygame.event.Event(
            pygame.MOUSEWHEEL, x=0, y=step[3], flipped=False,
            precise_x=0.0, precise_y=float(step[3]), touch=False,
        ))
        _state["wait"] = 3
    elif kind == "call":
        step[1](loop.rt, loop)
        _state["wait"] = 2
    elif kind == "shot":
        _state["shot"] = step[1]
        _state["wait"] = 1
    else:
        raise ValueError(f"unknown step {step!r}")


_real_run_frame = lfl.LiveFrameLoop.run_frame


def _run_frame(self) -> None:
    _state["beat"] = time.monotonic()
    faulthandler.dump_traceback_later(STALL_SEC, exit=True)
    _state["n"] += 1
    if _state["wait"] > 0:
        _state["wait"] -= 1
    else:
        while STEPS and _state["wait"] == 0:
            step = STEPS.pop(0)
            try:
                _run_step(self, step)
            except Exception:
                print("STEP FAILED", step, flush=True)
                traceback.print_exc()
                os._exit(4)
    _real_run_frame(self)
    if not STEPS and _state["wait"] == 0 and _state["shot"] is None:
        print("done", _state["n"], "frames", flush=True)
        os._exit(0)


lfl.LiveFrameLoop.run_frame = _run_frame

from cleave.viz import launch  # noqa: E402

slug = sys.argv[2] if len(sys.argv) > 2 else os.environ.get("CAPTURE_PROJECT", getattr(steps_module, "PROJECT", "buttercup"))
launch(WORK / "data" / "projects" / slug)
print("launch returned before the steps finished", flush=True)
os._exit(5)
