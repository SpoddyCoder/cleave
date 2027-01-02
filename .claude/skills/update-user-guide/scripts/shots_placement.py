"""A placed equalizer dragged into a corner on the preview, with its handles. About 20 s."""
import sys; sys.path.insert(0, __file__.rsplit("/", 1)[0])
import pygame
from common import *

from cleave.placement import Placement
from cleave.viz.session import set_layer_order

LAYER = SECOND
PRESET = "cleave-presets/Spectrum and Meters/Cleave - LED Bars.milk"


def place(rt, loop):
    """Give LAYER an equalizer in a box near the bottom right, in front of the other."""
    controls = rt.controls
    mutations = controls.layer_mutations
    mutations.set_preset_switching_trigger(LAYER, "off")
    mutations.browse_to_preset(LAYER, Path(os.environ["CAPTURE_DIR"]) / "data" / "presets" / PRESET)
    controls.session.layers[LAYER].placement = Placement(0.66, 0.68, 0.4, 0.3)
    mutations.set_placed(LAYER, True)
    mutations.set_blend(LAYER, "solid")
    order = [key for key in controls.session.layer_order if key != LAYER]
    order.insert(order.index(MAIN), LAYER)
    set_layer_order(controls.session, order)
    controls.session.layers[LAYER].opacity_pct = 100


def _at(loop, x, y):
    """The window pixel at a share of the frame."""
    fx, fy, fw, fh = loop.shell.placement._frame()
    return (int(fx + x * fw), int(fy + y * fh))


def mouse(kind, x, y):
    """Press, move, or let go at a share of the frame, as separate steps of a drag."""
    def _f(rt, loop):
        pos = _at(loop, x, y)
        if kind == "move":
            event = pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(1, 0, 0), touch=False)
        else:
            code = pygame.MOUSEBUTTONDOWN if kind == "down" else pygame.MOUSEBUTTONUP
            event = pygame.event.Event(code, pos=pos, button=1, touch=False)
        pygame.event.post(event)
    return _f


STEPS = full_mix_show(110.0) + [
    ("call", place), *opened(f"layer:{LAYER}:placement"), ("wait", 60), ("call", clear_toast),
    # Into the corner, where it catches on the safe margin both ways. The shot
    # is taken with the button still down, so the guide lines show.
    ("call", mouse("move", 0.66, 0.68)), ("wait", 3), ("call", mouse("down", 0.66, 0.68)), ("wait", 3),
    ("call", mouse("move", 0.70, 0.74)), ("wait", 3), ("call", mouse("move", 0.752, 0.797)), ("wait", 40),
    ("shot", "placement_drag"), ("wait", 2), ("call", mouse("up", 0.752, 0.797)), ("wait", 5),
]
