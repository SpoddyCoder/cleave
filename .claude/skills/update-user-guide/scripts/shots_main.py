"""Timeline, dialogs, menus, and pages. About 40 s. Run with harness.py."""
import sys; sys.path.insert(0, __file__.rsplit("/", 1)[0])
from common import *

VOCALS = "layer_3"   # slot of the clip the overview selects; check the project YAML
STEPS = setup(100.0) + opened("timeline") + [
    ("call", run("timeline.generate")), ("wait", 25), ("shot", "gen_dialog"),
    ("key", "return"), ("wait", 200), ("call", strip_open), ("wait", 20), ("call", clear_toast), ("wait", 10),
    # Seeking can reload a preset and bring the warning toast back: clear it again.
    ("call", click_clip(VOCALS, 185.0)), ("wait", 40), ("call", clear_toast), ("wait", 10), ("shot", "overview"),
    ("call", click_clip(VOCALS, 185.0, button=3)), ("wait", 12), ("shot", "clip_menu"), *ESC,
    *menu("project"), ("shot", "menu_project"), *ESC,
    ("click", 300, 490, 3), ("wait", 12), ("shot", "preview_menu"), *ESC,
    ("call", run("project.render")), ("wait", 20), ("shot", "render_dialog"), *ESC,
    ("call", run("presets.screen")), ("wait", 20), ("shot", "screen_dialog"), *ESC,
    *opened("layers"), ("call", run("layers.randomize_presets")), ("wait", 20), ("shot", "randomize_dialog"), *ESC,
    *opened("timeline.song_markers"), ("wait", 10), ("shot", "song_markers"),
    *opened(f"layer:{VOCALS}:milkdrop_preset"), ("wait", 10), ("shot", "help_focus"),
    ("key", "down"), ("wait", 5), ("key", "return"), ("wait", 60),
    ("key", "backspace"), ("wait", 60), ("shot", "browser"), *ESC, ("wait", 30),
]
