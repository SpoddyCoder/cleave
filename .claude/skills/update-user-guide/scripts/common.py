"""Step helpers for capture scripts. Import with ``from common import *``.

Coordinates assume the 1800 x 1080 window that setup_capture.sh configures,
with the default layout: navigator and inspector column on the left (about
0-493), preview in the middle, help column on the right (about 1340-1800).
Check a probe shot before trusting any x, y: the UI moves between releases.
"""

import os
from pathlib import Path

from PIL import Image, ImageStat

from cleave.viz.commands import command_by_id

# Menu bar title centres at y=20 (File ... Help).
MENU_X = {"file": 63, "edit": 120, "view": 177, "project": 248, "presets": 336, "settings": 427, "help": 505}
ESC = [("key", "escape"), ("wait", 6)]


def pause(rt, loop):
    if not rt.playback.paused:
        rt.controls.transport.toggle_pause()


def clear_toast(rt, loop):
    """Dismiss the warning over the top of the preview, if one shows."""
    rt.controls.dismiss_notification()


def seek(t):
    def _f(rt, loop):
        rt.controls.seek_to(t)
    return _f


def run(command_id):
    """Run a menu or inspector command by id (see cleave/viz/commands.py)."""
    def _f(rt, loop):
        command_by_id(command_id).run(rt.controls)
    return _f


def help_on(rt, loop):
    rt.controls.session.help_visible = True


def help_off(rt, loop):
    rt.controls.session.help_visible = False


def nav(node_id, enter=False):
    def _f(rt, loop):
        rt.controls.navigator.select(node_id)
        if enter:
            rt.controls.navigator.activate()
    return _f


def opened(node_id):
    """Select a navigator node and open its page in the inspector.

    Ids: mixer, mixer.washout_guards, split_screen, split_screen.animation, layers, layer:<slot>,
    layer:<slot>:milkdrop_preset / preset_list / effects, timeline,
    timeline.grid / visualizer_cuts / song_markers, post_fx.<mirror|bloom|colour|fade>,
    layers.text_layer:<id> (text_1 is a new project's credits),
    layers.text_layer:<id>:style / placement / animation, and its clip on show
    layers.text_layer:<id>:clip, :clip:style and so on. Slots are layer_1.. in the project YAML,
    not the stack order shown in the navigator.
    """
    return [("call", nav(node_id, enter=True)), ("wait", 12)]


def menu(name):
    return [("click", MENU_X[name], 20), ("wait", 10)]


def strip_open(rt, loop):
    """Show the timeline strip, in case the saved preference hides it."""
    rt.controls.show_timeline_strip(True)


def setup(t=60.0):
    """Let the project settle, pause, show help, seek, and clear the toast."""
    return [
        ("wait", 60), ("call", pause), ("call", help_on), ("call", seek(t)), ("wait", 30),
        ("call", clear_toast), ("wait", 10),
    ]


def generate():
    """Generate a timeline with the dialog's current choices and show the strip."""
    return [
        ("call", run("timeline.generate")), ("wait", 25), ("key", "return"), ("wait", 200),
        ("call", strip_open), ("wait", 20), ("call", clear_toast), ("wait", 10),
    ]


def click_clip(slot, near_sec, button=1):
    """Seek into the *slot* clip nearest *near_sec* and click it on the strip.

    A generated timeline is random, so find a real clip rather than click a
    fixed point. The row's place comes from the strip's last frame, text rows
    included, so show the strip first. Leaves the clip selected (button 1) or
    its menu open (3).
    """
    def _f(rt, loop):
        import pygame
        from cleave.timeline import lane_clips
        from cleave.viz.row_lanes import row_lane
        from cleave.viz.strip_rows import strip_row_of
        from cleave.viz.timeline_strip_layout import time_to_x

        session = rt.controls.session
        dur = rt.controls.duration_sec
        clips = lane_clips(row_lane(session, slot), duration_sec=dur)
        clip = min(clips, key=lambda c: abs((c.start + c.end) / 2 - near_sec))
        mid = (clip.start + clip.end) / 2
        rt.controls.seek_to(mid)
        strip = rt.timeline_overlay.layout
        row = strip_row_of(session, slot)
        x = strip.panel_x + time_to_x(mid, strip.bar_left, strip.bar_width, 0.0, dur)
        y = strip.panel_y + strip.row_y(row) + strip.row_h // 2
        pos = (int(x), int(y))
        pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0), touch=False))
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=button, touch=False))
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=button, touch=False))
    return _f


# The preview's picture in a shot, for judging how it looks.
PREVIEW_BOX = (10, 310, 590, 630)
# The time each best_of settled on, by name.
BEST = {}


def colourfulness(shot):
    """How vivid and varied the preview is in a saved shot: low for a washed-out,
    flat, or black one."""
    path = Path(os.environ["CAPTURE_DIR"]) / "out" / f"{shot}.png"
    im = Image.open(path).convert("RGB").crop(PREVIEW_BOX)
    _hue, saturation, value = ImageStat.Stat(im.convert("HSV")).mean
    spread = sum(ImageStat.Stat(im).stddev) / 3
    pale = max(0.0, value - saturation) / 255
    return spread * (saturation / 255) * (value / 255) * (1.0 - pale)


def best_of(name, go, times):
    """Try *go(t)* (a ``call`` step) at each time and stay at the most colourful.

    Shots of each try are left as try_<name>_<n>.png.
    """
    shots = {t: f"try_{name}_{i}" for i, t in enumerate(times)}
    steps = []
    for t, shot in shots.items():
        steps += [("call", go(t)), ("wait", 40), ("call", clear_toast), ("wait", 5), ("shot", shot), ("wait", 2)]

    def _best(rt, loop):
        t = max(shots, key=lambda t: colourfulness(shots[t]))
        BEST[name] = t
        print("best", name, t, flush=True)
        go(t)(rt, loop)

    return [*steps, ("call", _best), ("wait", 40), ("call", clear_toast), ("wait", 10)]


def preview_cards(rt, loop):
    """Hold the credits on screen, as View > Hold text on screen does."""
    rt.controls.text_layers.set_hold(True)


# The full mix show most shots are of: one visualizer cut at each section, and a
# second that comes in for the busy ones. Times are the markers in setup_capture.sh.
MAIN = "layer_1"
SECOND = "layer_2"
CUTS = (38.5, 77.0, 96.2, 134.7, 173.2, 192.4, 211.7, 240.5)
SECOND_CLIPS = ((96.2, 134.7), (173.2, 211.7))
# One preset for each of the nine clips, so none is spare. The chorus
# has a dark middle, where the second visualizer shows.
CREAM = "presets-cream-of-the-crop"
MAIN_PRESETS = (
    "Fractal/Lattice/va ultramix - 48.milk",
    "Waveform/Wire Flat Double/Goody's Fatal Color Attraction (pliant reality remix) PS2-0.milk",
    "Drawing/Trails/Tripgnosis - Astral Chords.milk",
    "Hypnotic/Radial Warp/suksma - dual duel - bmw.milk",
    "Geometric/Wire Trace/EoS - pointfield 07 insek.milk",
    "Waveform/Wire Circular/shifter - spasmic comet neon.milk",
    "Dancer/Glowsticks Mirror/22.milk",
    "Particles/Points Trails/117.milk",
    "Waveform/Wire Circular/Stahlregen & Geiss + TobiasWolfBoi - Space Gelatin (Color Xplosion 2-9).milk",
)
# The second visualizer keeps one preset, mostly black so the first shows through.
SECOND_PRESET = "cleave-presets/Scenes/Cleave - Pulse Rings.milk"
SECOND_NAME = "Rings"


def build_show(rt, loop):
    """Arrange the project as "A good first project" in the guide does, by the
    same edits, so a step that stops working shows up here."""
    from cleave.preset_list_entry import PresetListEntry
    from cleave.timeline import add_clip

    root = Path(os.environ["CAPTURE_DIR"]) / "data" / "presets"
    controls = rt.controls
    session = controls.session
    mutations = controls.layer_mutations
    duration = controls.duration_sec
    session.layers[MAIN].preset_list[:] = [PresetListEntry(root / CREAM / name) for name in MAIN_PRESETS]
    mutations.set_preset_switching_trigger(MAIN, "timeline")
    for t in CUTS:
        assert controls.clip_editor.split_at(MAIN, t), t
    assert controls.layer_lifecycle.add(name=SECOND_NAME) == SECOND
    controls.row_fill._fill((SECOND,), "nothing", "Clear row")
    lane = session.timeline.lanes[SECOND]
    for start, end in SECOND_CLIPS:
        lane = add_clip(lane, start, end, 1.0, duration_sec=duration)
    session.timeline.lanes[SECOND] = lane
    mutations.browse_to_preset(SECOND, root / SECOND_PRESET)


def full_mix_show(t=60.0):
    """setup(), then build_show() with the strip open."""
    return [*setup(t), ("call", build_show), ("call", strip_open), ("call", seek(t)), ("wait", 60), ("call", clear_toast), ("wait", 10)]
