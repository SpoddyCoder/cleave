"""Mixer, preset list menu, effects, and the credits, with every layer following its stem. About 25 s."""
import sys; sys.path.insert(0, __file__.rsplit("/", 1)[0])
from common import *

LIST_LAYER = "layer_1"   # a layer with preset switching on, so it has a Preset List
VOCALS = "layer_3"
IDLE = (300, 150)   # empty space by the preview, so nothing is hovered
STEPS = setup(60.0) + best_of("pages", seek, (20.0, 45.0, 75.0, 90.0, 110.0, 125.0, 145.0, 160.0, 180.0, 230.0, 255.0)) + [
    # The project remembers whether the Mixer's audio line shows; check the shot.
    # The strip is hidden for this one, so every card and Output fit.
    *opened("mixer"), ("key", "a"), ("call", lambda rt, loop: rt.controls.show_timeline_strip(False)),
    ("move", *IDLE), ("wait", 20), ("shot", "mixer"), ("call", strip_open), ("wait", 10),
    *opened(f"layer:{LIST_LAYER}:preset_list"), ("wait", 20),
    ("click", 1120, 830, 3), ("wait", 12), ("shot", "preset_list_menu"), *ESC,
    # Before Effects, which scrolls the inspector.
    ("move", *IDLE), ("call", seek(20.0)), *opened("layers.text_layer:text_1"), ("call", preview_cards),
    ("wait", 60), ("call", clear_toast), ("wait", 5), ("shot", "text_layer"),
    ("call", lambda rt, loop: rt.controls.text_layers.set_hold(False)),
    ("call", lambda rt, loop: seek(BEST["pages"])(rt, loop)), ("wait", 40), ("call", clear_toast),
    # Raise pulse and grit a little so the Effects page shows values.
    *opened(f"layer:{VOCALS}:effects"), *[("key", "down")] * 5, ("wait", 4),
    *[("key", "right")] * 6, *[("key", "down")] * 3, *[("key", "right")] * 3, ("wait", 30), ("shot", "effects"),
]
