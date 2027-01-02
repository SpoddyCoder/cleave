"""The new project dialog, as it shows over the loading window. About 15 s.

Run it as the harness is run, but without a steps file:

    CAPTURE_DIR=<work dir> GALLIUM_DRIVER=d3d12 timeout 120 <python> shot_new_project.py

Opens a song that has no project yet, saves out/new_project.png once the dialog
has settled, and exits without answering it.
"""

import faulthandler
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
WORK = Path(os.environ["CAPTURE_DIR"]).resolve()
os.environ["CLEAVE_DATA"] = str(WORK / "data")
os.environ["XDG_CONFIG_HOME"] = str(WORK / "config")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, str(REPO))

import pygame  # noqa: E402
from OpenGL import GL  # noqa: E402
from PIL import Image  # noqa: E402

from cleave.viz import loading_modal  # noqa: E402

SETTLE_FRAMES = 60
faulthandler.dump_traceback_later(60, exit=True)
state = {"open": False, "frames": 0}
real_flip = pygame.display.flip
real_choose = loading_modal.choose_split


def choose(window, default):
    state["open"] = True
    return real_choose(window, default)


def flip():
    if state["open"]:
        state["frames"] += 1
        if state["frames"] == SETTLE_FRAMES:
            w, h = pygame.display.get_surface().get_size()
            GL.glReadBuffer(GL.GL_BACK)
            GL.glBindFramebuffer(GL.GL_READ_FRAMEBUFFER, 0)
            data = GL.glReadPixels(0, 0, w, h, GL.GL_RGB, GL.GL_UNSIGNED_BYTE)
            out = WORK / "out"
            out.mkdir(exist_ok=True)
            Image.frombytes("RGB", (w, h), data).transpose(Image.FLIP_TOP_BOTTOM).save(out / "new_project.png")
            print("shot new_project", w, h, flush=True)
            os._exit(0)
    real_flip()


loading_modal.choose_split = choose
pygame.display.flip = flip

from cleave.cli import main  # noqa: E402

main(["play", str(next((WORK / "song").glob("new-song.*")))])
print("the editor returned before the dialog showed", flush=True)
os._exit(5)
