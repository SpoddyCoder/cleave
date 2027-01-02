"""The stem project: four visualizers following their stems in a split screen,
and Cleave Effects on the vocals. About 25 s."""
import sys; sys.path.insert(0, __file__.rsplit("/", 1)[0])
from common import *

PROJECT = "buttercup-24"
VOCALS = "layer_3"


def split_on(rt, loop):
    """Split screen on, as a new project with stems starts."""
    rt.controls.layout.set_mode("split")


# One bright preset each, so the four regions tell apart.
PRESETS = {
    "layer_1": "Fractal/Lattice/va ultramix - 48.milk",
    "layer_2": "Dancer/Whirl/ORB - Flashbang negative.milk",
    "layer_3": "Dancer/Glowsticks Mirror/22.milk",
    "layer_4": "Particles/Points Trails/117.milk",
}
SINGING = 130.0   # all four stems play here


def presets(rt, loop):
    root = Path(os.environ["CAPTURE_DIR"]) / "data" / "presets" / CREAM
    for slot, name in PRESETS.items():
        rt.controls.layer_mutations.set_preset_switching_trigger(slot, "off")
        rt.controls.layer_mutations.browse_to_preset(slot, root / name)


STEPS = setup(SINGING) + [
    ("call", strip_open), ("call", split_on), ("call", presets), *opened("split_screen"), ("wait", 60),
    ("call", clear_toast), ("wait", 5), ("shot", "stems_split"),
    ("call", lambda rt, loop: rt.controls.layout.set_mode("stack")), ("wait", 40),
    # Raise pulse and grit a little so the Effects page shows values.
    *opened(f"layer:{VOCALS}:effects"), *[("key", "down")] * 5, ("wait", 4),
    *[("key", "right")] * 6, *[("key", "down")] * 3, *[("key", "right")] * 3, ("call", clear_toast), ("wait", 30),
    ("shot", "effects"),
]
