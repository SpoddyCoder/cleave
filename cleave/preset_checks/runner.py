"""Run presets through libprojectM off screen and judge them.

Needs a current OpenGL context (the worker's hidden window). Each preset is
loaded, then stepped at a fixed :data:`CHECK_FPS` with the test clip, and
libprojectM's switch-failed events and log lines decide the load-error check.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from cleave.preset_checks.audio import frame_pcm
from cleave.preset_checks.checks import (
    CHECK_FPS,
    CHECK_HEIGHT,
    CHECK_WIDTH,
    LOAD_ERROR_FRAMES,
    CheckId,
)
from cleave.preset_checks.protocol import CheckOutcome
from cleave.projectm import (
    PROJECTM_LOG_LEVEL_ERROR,
    ProjectM,
    ProjectMLogLine,
)

DETAIL_MAX_CHARS = 400
SHADER_ERROR_PREFIX = "shader error: "


def load_error_outcome(
    failure: str | None, lines: Sequence[ProjectMLogLine]
) -> CheckOutcome:
    """The load-error verdict from a switch failure and the load's log lines.

    A switch failure fails. Error lines (shader compile or translate) are
    recorded in the detail but pass: projectM falls back to a default shader,
    so the preset still shows. Warnings pass with their text kept.
    """
    if failure is not None:
        return CheckOutcome("load_error", False, _clip(failure or "failed to load"))
    errors = [line.text for line in lines if line.level >= PROJECTM_LOG_LEVEL_ERROR]
    warnings = [line.text for line in lines if line.level < PROJECTM_LOG_LEVEL_ERROR]
    parts = [SHADER_ERROR_PREFIX + text for text in errors] + warnings
    return CheckOutcome("load_error", True, _clip("; ".join(parts)))


def _clip(text: str) -> str:
    text = " ".join(text.split())
    if len(text) <= DETAIL_MAX_CHARS:
        return text
    return text[: DETAIL_MAX_CHARS - 1] + "…"


class PresetRunner:
    """One projectM instance rendering into a small framebuffer."""

    def __init__(self, texture_paths: Sequence[str] = ()) -> None:
        from OpenGL.GL import (
            GL_COLOR_ATTACHMENT0,
            GL_FRAMEBUFFER,
            GL_RGBA,
            GL_RGBA8,
            GL_TEXTURE_2D,
            GL_UNSIGNED_BYTE,
            glBindFramebuffer,
            glBindTexture,
            glFramebufferTexture2D,
            glGenFramebuffers,
            glGenTextures,
            glTexImage2D,
        )

        self._texture = int(glGenTextures(1))
        glBindTexture(GL_TEXTURE_2D, self._texture)
        glTexImage2D(
            GL_TEXTURE_2D, 0, GL_RGBA8, CHECK_WIDTH, CHECK_HEIGHT, 0,
            GL_RGBA, GL_UNSIGNED_BYTE, None,
        )
        glBindTexture(GL_TEXTURE_2D, 0)
        self._fbo = int(glGenFramebuffers(1))
        glBindFramebuffer(GL_FRAMEBUFFER, self._fbo)
        glFramebufferTexture2D(
            GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, self._texture, 0
        )
        glBindFramebuffer(GL_FRAMEBUFFER, 0)
        self._pm = ProjectM()
        self._pm.set_window_size(CHECK_WIDTH, CHECK_HEIGHT)
        self._pm.set_fps(CHECK_FPS)
        self._pm.set_preset_duration(1e6)
        self._pm.set_hard_cut_enabled(False)
        self._pm.lock_preset(True)
        if texture_paths:
            self._pm.set_texture_paths(list(texture_paths))
        self._time = 0.0

    def check(self, path: Path, checks: Sequence[CheckId]) -> tuple[CheckOutcome, ...]:
        pm = self._pm
        pm.drain_log_lines()
        pm.drain_preset_failures()
        pm.load_preset(path, smooth=False)
        failure: str | None = None
        for item in pm.drain_preset_failures():
            if not item.exhausted:
                failure = item.message.replace(str(path), path.name)
        lines = list(pm.drain_log_lines())
        if failure is None:
            for frame in range(LOAD_ERROR_FRAMES):
                self._step(frame)
            lines.extend(pm.drain_log_lines())
            for item in pm.drain_preset_failures():
                if not item.exhausted:
                    failure = item.message
        outcomes: list[CheckOutcome] = []
        for check_id in checks:
            if check_id == "load_error":
                outcomes.append(load_error_outcome(failure, lines))
        return tuple(outcomes)

    def _step(self, frame: int) -> None:
        from OpenGL.GL import (
            GL_COLOR_BUFFER_BIT,
            GL_FRAMEBUFFER,
            glBindFramebuffer,
            glClear,
            glClearColor,
            glViewport,
        )

        pm = self._pm
        pm.feed_pcm(frame_pcm(frame, CHECK_FPS), channels=2)
        self._time += 1.0 / CHECK_FPS
        pm.set_frame_time(self._time)
        glBindFramebuffer(GL_FRAMEBUFFER, self._fbo)
        glViewport(0, 0, CHECK_WIDTH, CHECK_HEIGHT)
        glClearColor(0.0, 0.0, 0.0, 1.0)
        glClear(GL_COLOR_BUFFER_BIT)
        pm.render_to_fbo(self._fbo)
        glBindFramebuffer(GL_FRAMEBUFFER, 0)

    def close(self) -> None:
        self._pm.destroy()
