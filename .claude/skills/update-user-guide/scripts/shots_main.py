"""The overview, dialogs, menus, and pages, on the full mix project. About 40 s. Run with harness.py."""
import sys; sys.path.insert(0, __file__.rsplit("/", 1)[0])
from common import *

STEPS = full_mix_show(100.0) + opened("timeline") + [
    ("call", run("timeline.generate")), ("wait", 25), ("shot", "gen_dialog"),
    *ESC,
    # Seeking can reload a preset and bring the warning toast back: best_of clears it.
    *best_of("clip", lambda t: click_clip(MAIN, t), (115.0, 183.0, 202.0)), ("shot", "overview"),
    ("call", lambda rt, loop: click_clip(MAIN, BEST["clip"], button=3)(rt, loop)), ("wait", 12), ("shot", "clip_menu"), *ESC,
    *menu("project"), ("shot", "menu_project"), *ESC,
    ("click", 300, 490, 3), ("wait", 12), ("shot", "preview_menu"), *ESC,
    ("call", run("project.render")), ("wait", 20), ("shot", "render_dialog"), *ESC,
    ("call", run("presets.screen")), ("wait", 20), ("shot", "screen_dialog"), *ESC,
    *opened("layers"), ("call", run("layers.randomize_presets")), ("wait", 20), ("shot", "randomize_dialog"), *ESC,
    *opened("timeline.song_markers"), ("wait", 10), ("shot", "song_markers"),
    *opened(f"layer:{SECOND}:milkdrop_preset"), ("wait", 10), ("shot", "help_focus"),
    ("call", lambda rt, loop: rt.controls.preset_browser.open(SECOND)), ("wait", 60),
    ("key", "backspace"), ("wait", 60), ("shot", "browser"), *ESC, ("wait", 30),
]
