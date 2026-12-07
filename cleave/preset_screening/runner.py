"""Run presets through libprojectM off screen and judge them.

Needs a current OpenGL context (the worker's hidden window). Each preset is
loaded, then stepped at a fixed :data:`CHECK_FPS` with the test clip.
libprojectM's switch-failed events and log lines decide the load-error and
compile-error checks;
render checks read back sampled frames and stop as soon as they have decided.
A preset that fails to load gets only the load-error verdict.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import numpy as np

from cleave.gl_state import reset_gl_for_projectm
from cleave.preset_screening.audio import frame_pcm
from cleave.preset_screening.checks import (
    CHECK_FPS,
    CHECK_HEIGHT,
    CHECK_WIDTH,
    LOAD_ERROR_FRAMES,
    CheckId,
    clip_detail,
)
from cleave.preset_screening.compile_errors import compile_error_outcome
from cleave.preset_screening.dark import DarkAnalyser, luma
from cleave.preset_screening.faded import FadedAnalyser
from cleave.preset_screening.whiteout import WhiteoutAnalyser
from cleave.preset_screening.protocol import CheckOutcome, CheckRequest
from cleave.projectm import (
    PROJECTM_LOG_LEVEL_ERROR,
    ProjectM,
    ProjectMLogLine,
)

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
        return CheckOutcome("load_error", False, clip_detail(failure or "failed to load"))
    errors = [line.text for line in lines if line.level >= PROJECTM_LOG_LEVEL_ERROR]
    warnings = [line.text for line in lines if line.level < PROJECTM_LOG_LEVEL_ERROR]
    parts = [SHADER_ERROR_PREFIX + text for text in errors] + warnings
    return CheckOutcome("load_error", True, clip_detail("; ".join(parts)))


class PresetRunner:
    """One projectM instance rendering into a small framebuffer."""

    def __init__(
        self,
        request: CheckRequest,
    ) -> None:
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
        if request.texture_paths:
            self._pm.set_texture_paths(list(request.texture_paths))
        self._time = 0.0
        self._request = request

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
        if failure is not None:
            return (load_error_outcome(failure, lines),)
        analysers = self._analysers(checks)
        end = max((a.end_frame for a in analysers), default=LOAD_ERROR_FRAMES)
        frame = 0
        while frame < end:
            self._step(frame)
            if frame == LOAD_ERROR_FRAMES - 1:
                lines.extend(pm.drain_log_lines())
                for item in pm.drain_preset_failures():
                    if not item.exhausted:
                        failure = item.message
                if failure is not None:
                    return (load_error_outcome(failure, lines),)
                if all(a.decided for a in analysers):
                    break
            wanting = [a for a in analysers if not a.decided and a.wants(frame)]
            if wanting:
                frame_luma = luma(self._read_back())
                for analyser in wanting:
                    analyser.feed(frame_luma)
                if frame >= LOAD_ERROR_FRAMES and all(a.decided for a in analysers):
                    break
            frame += 1
        outcomes: list[CheckOutcome] = []
        for check_id in checks:
            if check_id == "load_error":
                outcomes.append(load_error_outcome(None, lines))
            elif check_id == "compile_error":
                outcomes.append(compile_error_outcome(lines))
        outcomes.extend(a.outcome() for a in analysers)
        return tuple(outcomes)

    def _analysers(
        self, checks: Sequence[CheckId]
    ) -> list[DarkAnalyser | WhiteoutAnalyser | FadedAnalyser]:
        """One analyser per requested render check, in :data:`CHECK_IDS` order."""
        out: list[DarkAnalyser | WhiteoutAnalyser | FadedAnalyser] = []
        if "too_dark" in checks:
            out.append(DarkAnalyser(self._request.dark_level, self._request.dark_share))
        if "whiteout" in checks:
            out.append(
                WhiteoutAnalyser(self._request.white_share, self._request.white_run_sec)
            )
        if "faded" in checks:
            request = self._request
            out.append(
                FadedAnalyser(request.faded_brightness, request.faded_contrast, request.faded_share)
            )
        return out

    def _read_back(self) -> np.ndarray:
        from OpenGL.GL import (
            GL_FRAMEBUFFER,
            GL_PACK_ALIGNMENT,
            GL_RGBA,
            GL_UNSIGNED_BYTE,
            glBindFramebuffer,
            glPixelStorei,
            glReadPixels,
        )

        glBindFramebuffer(GL_FRAMEBUFFER, self._fbo)
        glPixelStorei(GL_PACK_ALIGNMENT, 1)
        raw = glReadPixels(0, 0, CHECK_WIDTH, CHECK_HEIGHT, GL_RGBA, GL_UNSIGNED_BYTE)
        glBindFramebuffer(GL_FRAMEBUFFER, 0)
        return np.frombuffer(raw, dtype=np.uint8).reshape(CHECK_HEIGHT, CHECK_WIDTH, 4)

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
        reset_gl_for_projectm()
        pm.render_to_fbo(self._fbo)
        glBindFramebuffer(GL_FRAMEBUFFER, 0)

    def close(self) -> None:
        self._pm.destroy()
