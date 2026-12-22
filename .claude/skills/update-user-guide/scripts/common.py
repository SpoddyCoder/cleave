"""Step helpers for capture scripts. Import with ``from common import *``.

Coordinates assume the 1800 x 1080 window that setup_capture.sh configures,
with the default layout: navigator and inspector column on the left (about
0-493), preview in the middle, help column on the right (about 1340-1800).
Check a probe shot before trusting any x, y: the UI moves between releases.
"""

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

    Ids: layout, layout.mixer, layout.washout_guards, layers, layer:<slot>,
    layer:<slot>:milkdrop_preset / preset_list / effects, timeline,
    timeline.grid / clip_cuts / song_markers, post_fx.<fade|colour|bloom|mirror>,
    overlay.opening_card / closing_card. Slots are layer_1.. in the project
    YAML, not the stack order shown in the navigator.
    """
    return [("call", nav(node_id, enter=True)), ("wait", 12)]


def menu(name):
    return [("click", MENU_X[name], 20), ("wait", 10)]


def strip_open(rt, loop):
    """Open the timeline strip.

    Needed after Generate timeline on a project whose timeline was off,
    until the Generate strip bug in docs/dev/todos.md is fixed.
    """
    rt.controls.open_timeline_panel()


def setup(t=60.0):
    """Let the project settle, pause, show help, seek, and clear the toast."""
    return [
        ("wait", 60), ("call", pause), ("call", help_on), ("call", seek(t)), ("wait", 30),
        ("call", clear_toast), ("wait", 10),
    ]


def generate():
    """Generate a timeline with the dialog's current choices and open the strip."""
    return [
        ("call", run("timeline.generate")), ("wait", 25), ("key", "return"), ("wait", 200),
        ("call", strip_open), ("wait", 20), ("call", clear_toast), ("wait", 10),
    ]


# Timeline strip geometry for four layers at 1800 x 1080 with the strip
# fitted to its rows: the clip bar runs x 170-1790, rows start at y 951.
STRIP_X0, STRIP_X1, STRIP_ROW0, STRIP_ROW_H = 170, 1790, 951, 31


def click_clip(slot, near_sec, button=1):
    """Seek into the *slot* clip nearest *near_sec* and click it on the strip.

    A generated timeline is random, so find a real clip rather than click a
    fixed point. Leaves the clip selected (button 1) or its menu open (3).
    """
    def _f(rt, loop):
        import pygame
        from cleave.timeline import lane_clips

        session = rt.controls.session
        dur = rt.controls.duration_sec
        clips = lane_clips(session.timeline.lanes[slot], inherit=0.0, duration_sec=dur)
        clip = min(clips, key=lambda c: abs((c.start + c.end) / 2 - near_sec))
        mid = (clip.start + clip.end) / 2
        rt.controls.seek_to(mid)
        x = STRIP_X0 + mid / dur * (STRIP_X1 - STRIP_X0)
        y = STRIP_ROW0 + STRIP_ROW_H * list(session.layer_z_order).index(slot)
        pos = (int(x), int(y))
        pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0), touch=False))
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=button, touch=False))
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=button, touch=False))
    return _f
