"""Timeline, dialogs, menus, and pages. About 40 s. Run with harness.py."""
import sys; sys.path.insert(0, __file__.rsplit("/", 1)[0])
from common import *

VOCALS = "layer_3"   # slot of the clip the overview selects; check the project YAML
STEPS = setup(100.0) + opened("timeline") + [
    ("call", run("timeline.generate")), ("wait", 25), ("shot", "gen_dialog"),
    ("key", "return"), ("wait", 200), ("call", strip_open), ("wait", 20), ("call", clear_toast), ("wait", 10),
    # Seeking can reload a preset and bring the warning toast back: best_of clears it.
    *best_of("clip", lambda t: click_clip(VOCALS, t), (120.0, 135.0, 170.0, 185.0, 220.0, 255.0)), ("shot", "overview"),
    ("call", lambda rt, loop: click_clip(VOCALS, BEST["clip"], button=3)(rt, loop)), ("wait", 12), ("shot", "clip_menu"), *ESC,
    *menu("project"), ("shot", "menu_project"), *ESC,
    ("click", 300, 490, 3), ("wait", 12), ("shot", "preview_menu"), *ESC,
    ("call", run("project.render")), ("wait", 20), ("shot", "render_dialog"), *ESC,
    ("call", run("presets.screen")), ("wait", 20), ("shot", "screen_dialog"), *ESC,
    *opened("layers"), ("call", run("layers.randomize_presets")), ("wait", 20), ("shot", "randomize_dialog"), *ESC,
    *opened("timeline.song_markers"), ("wait", 10), ("shot", "song_markers"),
    *opened(f"layer:{VOCALS}:milkdrop_preset"), ("wait", 10), ("shot", "help_focus"),
    ("call", lambda rt, loop: rt.controls.preset_browser.open(VOCALS)), ("wait", 60),
    ("key", "backspace"), ("wait", 60), ("shot", "browser"), *ESC, ("wait", 30),
]
