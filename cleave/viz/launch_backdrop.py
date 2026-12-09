"""A projectM animation behind the screens shown before the editor opens.

The splash, the file picker, and the progress dialogs on the loading window
draw over it. How strongly it shows comes from
:func:`cleave.viz.theme.launch_backdrop`, read every frame. It plays the
style's preset, else Cleave's own, or a random one from the user's packs
(:mod:`cleave.splash_preset`), chosen on a worker thread, with Cleave's own
when the packs have none. Nothing draws until the first choice is made, and
:meth:`LaunchBackdrop.next_preset` keeps the current one playing until the
next is chosen. Each preset first runs :data:`WARMUP_SEC` of its own time
hidden, a few frames per draw, so the feedback it builds on is in place
before it shows. projectM's first frame of a preset also draws a stray
waveform line straight onto the window, so :meth:`LaunchBackdrop.render` runs
before the window is cleared for the frame and :meth:`LaunchBackdrop.blend`
after it. projectM and its
framebuffer start on the first frame and are released before the editor draws,
so the editor never runs one more projectM than its layers.
"""

from __future__ import annotations

import time
from pathlib import Path

from OpenGL.GL import (
    GL_COLOR_BUFFER_BIT,
    GL_DEPTH_BUFFER_BIT,
    glClear,
    glClearColor,
    glViewport,
)

from cleave.gl_compositor import GlCompositor, LayerFbo
from cleave.gl_state import reset_gl_for_projectm
from cleave.projectm import ProjectM, ProjectMLibraryError
from cleave.splash_preset import SplashPick, default_splash_preset
from cleave.viz.theme import launch_backdrop

LAYER_NAME = "launch-backdrop"
_FPS = 60
# Preset time each preset runs hidden first, so the bare frames a preset draws
# before its feedback builds up (a lone waveform line, say) never show.
WARMUP_SEC = 1.0
# Hidden warm-up frames rendered per draw, so the warm-up takes a fraction of
# its preset time without stalling one frame.
_WARMUP_FRAMES_PER_DRAW = 6
# Then the animation fades up from the background over this long.
FADE_IN_SEC = 1.5
# A long blocking step does not make projectM leap forward when it resumes.
_MAX_STEP_SEC = 0.1


class LaunchBackdrop:
    """projectM playing into its own framebuffer, blended over the background.

    A projectM that fails to start leaves the background plain and is not
    retried until :meth:`release`.
    """

    def __init__(self, *, random_preset: bool) -> None:
        self._random_preset = random_preset
        self._pick = SplashPick() if random_preset else None
        self._pm: ProjectM | None = None
        self._fbo: LayerFbo | None = None
        self._compositor: GlCompositor | None = None
        self._preset: Path | None = None
        self._failed = False
        self._frame_time = 0.0
        self._last_tick: float | None = None

    @property
    def random_preset(self) -> bool:
        """Whether it starts on a random preset rather than Cleave's own."""
        return self._random_preset

    @property
    def running(self) -> bool:
        return self._pm is not None

    @property
    def playing(self) -> Path | None:
        """The preset on screen; None before it starts or after a failed load."""
        if self._pm is None or self._pm.load_failed:
            return None
        return self._preset

    @property
    def fade(self) -> float:
        """How far the animation has faded up, from 0 to 1."""
        return max(0.0, min(1.0, (self._frame_time - WARMUP_SEC) / FADE_IN_SEC))

    def next_preset(self) -> None:
        """Choose another random preset; the current one plays until it is chosen."""
        self._pick = SplashPick()

    def render(self, compositor: GlCompositor, width: int, height: int) -> None:
        """Render this frame's projectM frames into the backdrop's framebuffer.

        Call before the window is cleared: projectM can draw onto the window too.
        """
        style = launch_backdrop()
        if style.opacity <= 0.0 or width <= 0 or height <= 0:
            return
        if style.preset is not None:
            preset = style.preset
        elif self._pick is None:
            preset = default_splash_preset()
        elif self._pick.ready:
            preset = self._pick.preset or default_splash_preset()
        elif self._pm is not None:
            preset = self._preset
        else:
            return
        if self._pm is not None and preset != self._preset:
            self.release()
        if not self._start(compositor, width, height, preset):
            return
        pm, fbo = self._pm, self._fbo
        assert pm is not None and fbo is not None
        if (fbo.width, fbo.height) != (width, height):
            compositor.resize_layer_fbo(LAYER_NAME, width, height)
            pm.set_window_size(width, height)
        if self._frame_time < WARMUP_SEC:
            self._warm_up(pm, fbo)
        else:
            self._advance()
            self._render(pm, fbo)
        pm.drain_log_lines()

    def blend(self, compositor: GlCompositor) -> None:
        """Blend the last rendered frame over the default framebuffer."""
        if self._fbo is None:
            return
        style = launch_backdrop()
        compositor.draw_layer_to_display(self._fbo, style.opacity * self.fade)

    def release(self) -> None:
        """Destroy projectM and the framebuffer. The next :meth:`render` starts over."""
        if self._pm is not None:
            self._pm.destroy()
            self._pm = None
        if self._fbo is not None and self._compositor is not None:
            try:
                self._compositor.remove_layer_fbo(LAYER_NAME)
            except ValueError:
                pass
        self._fbo = None
        self._compositor = None
        self._preset = None
        self._failed = False
        self._frame_time = 0.0
        self._last_tick = None

    def _start(
        self,
        compositor: GlCompositor,
        width: int,
        height: int,
        preset: Path | None,
    ) -> bool:
        if self._pm is not None:
            return True
        if self._failed:
            return False
        try:
            pm = ProjectM()
        except (ProjectMLibraryError, RuntimeError, OSError):
            self._failed = True
            return False
        pm.set_window_size(width, height)
        pm.set_fps(_FPS)
        if preset is not None:
            pm.load_preset(preset)
        self._pm = pm
        self._preset = preset
        self._compositor = compositor
        self._fbo = compositor.create_layer_fbo(LAYER_NAME, width, height)
        return True

    def _render(self, pm: ProjectM, fbo: LayerFbo) -> None:
        with fbo:
            glViewport(0, 0, fbo.width, fbo.height)
            glClearColor(0.0, 0.0, 0.0, 1.0)
            glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
            if not pm.load_failed:
                reset_gl_for_projectm()
                pm.set_frame_time(self._frame_time)
                pm.render_to_fbo(fbo.fbo_id)

    def _warm_up(self, pm: ProjectM, fbo: LayerFbo) -> None:
        """Run the next few hidden frames at the backdrop's frame rate."""
        for _ in range(_WARMUP_FRAMES_PER_DRAW):
            self._render(pm, fbo)
            self._frame_time = min(WARMUP_SEC, self._frame_time + 1.0 / _FPS)
            if self._frame_time >= WARMUP_SEC:
                break
        # Wall time spent warming up does not count towards the fade.
        self._last_tick = time.perf_counter()

    def _advance(self) -> None:
        now = time.perf_counter()
        if self._last_tick is not None:
            self._frame_time += min(_MAX_STEP_SEC, max(0.0, now - self._last_tick))
        self._last_tick = now
