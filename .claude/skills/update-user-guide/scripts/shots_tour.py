"""Every navigator page, config page, and menu, for checking the guide's text. About 20 s."""
import sys; sys.path.insert(0, __file__.rsplit("/", 1)[0])
from common import *

PAGES = [
    "mixer", "mixer.washout_guards", "split_screen", "split_screen.animation", "layers",
    "layer:layer_1", "layer:layer_1:milkdrop_preset", "layer:layer_1:preset_list", "layer:layer_1:effects",
    "timeline", "timeline.grid", "timeline.visualizer_cuts", "timeline.song_markers",
    "post_fx.mirror", "post_fx.bloom", "post_fx.colour", "post_fx.fade",
    "layers.text_layer:text_1", "layers.text_layer:text_1:style",
    "layers.text_layer:text_1:placement", "layers.text_layer:text_1:animation",
    "layers.text_layer:text_1:clip", "layers.text_layer:text_1:clip:style",
]
CONFIG = ["page.project.settings", "page.presets.library", "page.presets.screening",
          "page.settings.general", "page.settings.ui", "page.settings.latency", "page.settings.dev_tools"]
STEPS = full_mix_show()
for p in PAGES:
    STEPS += opened(p) + [("shot", "tour_" + p.replace(":", "_").replace(".", "_"))]
for p in CONFIG:
    STEPS += [("call", run(p)), ("wait", 15), ("shot", "tour_" + p.replace(".", "_"))]
for m in MENU_X:
    STEPS += menu(m) + [("shot", "menu_" + m), *ESC]
