"""Mixer, preset list menu, and the credits, on the full mix project. About 25 s."""
import sys; sys.path.insert(0, __file__.rsplit("/", 1)[0])
from common import *

IDLE = (300, 150)   # empty space by the preview, so nothing is hovered
STEPS = full_mix_show(60.0) + best_of("pages", seek, (105.0, 125.0, 180.0, 200.0)) + [
    # The project remembers whether the Mixer's audio line shows; check the shot.
    # The strip is hidden for this one, so every card and Output fit.
    *opened("mixer"), ("key", "a"), ("call", lambda rt, loop: rt.controls.show_timeline_strip(False)),
    ("move", *IDLE), ("wait", 20), ("shot", "mixer"), ("call", strip_open), ("wait", 10),
    *opened(f"layer:{MAIN}:preset_list"), ("wait", 20),
    ("click", 1120, 830, 3), ("wait", 12), ("shot", "preset_list_menu"), *ESC,
    ("move", *IDLE), ("call", seek(20.0)), *opened("layers.text_layer:text_1"), ("call", preview_cards),
    ("wait", 60), ("call", clear_toast), ("wait", 5), ("shot", "text_layer"),
    ("call", lambda rt, loop: rt.controls.text_layers.set_hold(False)),
]
