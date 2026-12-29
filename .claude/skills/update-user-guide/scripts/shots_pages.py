"""Mixer, preset list menu, effects, and a credits card, with every layer following its stem. About 25 s."""
import sys; sys.path.insert(0, __file__.rsplit("/", 1)[0])
from common import *

LIST_LAYER = "layer_1"   # a layer with preset switching on, so it has a Preset List
VOCALS = "layer_3"
STEPS = setup(60.0) + best_of("pages", seek, (45.0, 60.0, 90.0, 125.0, 160.0, 200.0)) + [
    # The project remembers whether the Mixer's audio line shows; check the shot.
    *opened("layout.mixer"), ("key", "a"), ("move", 1050, 574), ("wait", 20), ("shot", "mixer"),
    *opened(f"layer:{LIST_LAYER}:preset_list"), ("wait", 20),
    ("click", 800, 830, 3), ("wait", 12), ("shot", "preset_list_menu"), *ESC,
    # Raise pulse and grit a little so the Effects page shows values.
    *opened(f"layer:{VOCALS}:effects"), ("key", "down"), ("wait", 4),
    *[("key", "right")] * 6, *[("key", "down")] * 3, *[("key", "right")] * 3, ("wait", 30), ("shot", "effects"),
    ("call", seek(9.0)), *opened("overlay.text_layer:text_1"), ("call", preview_cards), ("wait", 60), ("shot", "overlay_card"),
]
