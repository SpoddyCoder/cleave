"""OpenGL integration: visualizers join, leave, and reorder in the split screen."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pytest

pygame = pytest.importorskip("pygame")
from OpenGL.GL import (  # noqa: E402
    GL_COLOR_BUFFER_BIT,
    GL_FLOAT,
    GL_FRAMEBUFFER,
    GL_RGB,
    glBindFramebuffer,
    glClear,
    glClearColor,
    glReadPixels,
)

from cleave.gl_compositor import GlCompositor  # noqa: E402
from cleave.gl_masked_compositor import GlMaskedCompositor  # noqa: E402
from cleave.gl_post_process import GlPostProcess  # noqa: E402
from cleave.preset_playlist import PresetPlaylist  # noqa: E402
from cleave.viz.layer import StemLayer  # noqa: E402
from cleave.viz.layer_pipeline import LayerFramePipeline  # noqa: E402
from cleave.viz.session import (  # noqa: E402
    LayerRuntime,
    TuningSession,
    set_layer_order,
)

W, H = 160, 90
SLOTS = ("a", "b", "c")
COLOURS = {"a": (0.8, 0.0, 0.0), "b": (0.0, 0.8, 0.0), "c": (0.0, 0.0, 0.8)}
STEP = 2.0 / 255.0 + 1e-6


@pytest.fixture(scope="module")
def gl():
    pygame.init()
    pygame.display.set_mode((W, H), pygame.OPENGL | pygame.DOUBLEBUF | pygame.HIDDEN)
    comp = GlCompositor(content_width=W, content_height=H)
    comp.init()
    post = GlPostProcess()
    post.init()
    try:
        yield comp, post
    finally:
        post.destroy()
        comp.destroy()
        pygame.quit()


class _Frames:
    """Composites three flat-colour visualizers through the layer pipeline."""

    def __init__(self, gl, pattern: str, feather: int, invert: bool) -> None:
        self.comp, self.post = gl
        self.masked = GlMaskedCompositor(W, H)
        self.masked.init()
        playlist = PresetPlaylist(current_dir=Path("/tmp"), paths=(), index=0)
        self.session = TuningSession(
            layer_order=list(SLOTS),
            layers={
                slot: LayerRuntime(
                    playlist=playlist, browse_floor=Path("/tmp"), stem="drums"
                )
                for slot in SLOTS
            },
        )
        layout = self.session.layout
        layout.mode, layout.pattern, layout.feather_pct = "split", pattern, feather
        layout.invert = invert
        layout.transition_unit, layout.transition = "seconds", 1.0
        self.layers: dict[str, StemLayer] = {}
        for slot in SLOTS:
            fbo = self.comp.create_layer_fbo(slot, W, H, opacity=1.0)
            glBindFramebuffer(GL_FRAMEBUFFER, fbo.fbo_id)
            glClearColor(*COLOURS[slot], 1.0)
            glClear(GL_COLOR_BUFFER_BIT)
            self.layers[slot] = StemLayer(
                slot=slot, pm=MagicMock(), fbo=fbo, playlist=playlist
            )

    def arrange(self, order: str, out: str = "") -> None:
        for slot in SLOTS:
            self.session.layers[slot].in_split = slot not in out
        rest = [k for k in self.session.layer_order if k not in SLOTS]
        set_layer_order(self.session, [*rest, *order])

    def draw(self, t_sec: float) -> np.ndarray:
        LayerFramePipeline.composite(
            self.comp,
            self.layers,
            self.session,
            self.post,
            masked_compositor=self.masked,
            song_time_sec=t_sec,
        )
        glBindFramebuffer(GL_FRAMEBUFFER, self.comp.content_fbo_id)
        raw = glReadPixels(0, 0, W, H, GL_RGB, GL_FLOAT)
        glBindFramebuffer(GL_FRAMEBUFFER, 0)
        return np.frombuffer(raw, dtype=np.float32).reshape(H, W, 3)[::-1].copy()

    def close(self) -> None:
        self.masked.release()
        for slot in SLOTS:
            self.comp.remove_layer_fbo(slot)


@pytest.fixture
def frames(gl, pattern: str, feather: int, invert: bool):
    made = _Frames(gl, pattern, feather, invert)
    yield made
    made.close()


def _moved(one: np.ndarray, two: np.ndarray) -> float:
    """How far apart two frames are, from 0 to 1."""
    return float(np.abs(one - two).sum(axis=2).mean()) / 1.6


every_split = pytest.mark.parametrize(
    ("pattern", "feather", "invert"),
    [
        (pattern, feather, invert)
        for pattern in ("strips", "bars", "radial", "checker", "plasma")
        for feather in (0, 40)
        for invert in (False, True)
    ],
)


@every_split
@pytest.mark.parametrize(
    ("order", "out"),
    # From the back, the middle, and the front, to in front of the split.
    [("cab", "c"), ("bac", "b"), ("abc", "a")],
)
def test_leaving_and_joining_wipe_with_no_jump(frames, order, out) -> None:
    # Out of the split and unlit, so only the regions are in the picture.
    before = frames.draw(1.0)
    frames.arrange(order, out)
    frames.layers[out].fbo.opacity = 0.0
    frames.layers[out].fbo.enabled = False
    after = _settled(frames)
    frames.layers[out].fbo.enabled = True
    frames.arrange("abc")
    frames.draw(20.0)
    frames.layers[out].fbo.opacity = 1.0
    assert np.allclose(frames.draw(30.0), before, atol=STEP)

    frames.draw(30.9)
    frames.arrange(order, out)
    frames.layers[out].fbo.enabled = False
    # Wipe masks are drawn small, so the ends are only close.
    assert _moved(frames.draw(31.0), before) < 0.06
    frames.draw(31.25)
    halfway = frames.draw(31.5)
    assert _moved(halfway, before) > 0.03 and _moved(halfway, after) > 0.03
    frames.draw(31.75)
    assert _moved(frames.draw(31.98), after) < 0.06
    assert np.allclose(frames.draw(33.0), after, atol=STEP)

    frames.layers[out].fbo.enabled = True
    frames.arrange("abc")
    assert _moved(frames.draw(33.1), after) < 0.06
    for t_sec in (33.35, 33.6, 33.85):
        frames.draw(t_sec)
    assert _moved(frames.draw(34.08), before) < 0.06
    assert np.allclose(frames.draw(36.0), before, atol=STEP)


def _settled(frames: _Frames) -> np.ndarray:
    frames.draw(8.0)
    return frames.draw(10.0)


@pytest.mark.parametrize("pattern", ["strips", "plasma"])
@pytest.mark.parametrize("feather", [0, 40])
@pytest.mark.parametrize("invert", [False])
def test_a_visualizer_in_front_covers_the_split_and_one_behind_does_not(
    frames,
) -> None:
    for layer in frames.layers.values():
        layer.fbo.blend_mode = "solid"
    frames.arrange("abc", "a")
    _settled(frames)
    assert np.allclose(frames.draw(12.0), COLOURS["a"], atol=STEP)
    # Behind, it leaves the picture of the split as it was without it.
    frames.arrange("bca", "a")
    behind = _settled(frames)
    frames.layers["a"].fbo.enabled = False
    assert np.allclose(frames.draw(20.0), behind, atol=STEP)
    assert behind[..., 0].max() < STEP
    # Soloed, it is what there is to see.
    frames.layers["a"].fbo.enabled = True
    frames.session.solo_slot = "a"
    for slot in "bc":
        frames.layers[slot].fbo.enabled = False
    assert np.allclose(frames.draw(22.0), COLOURS["a"], atol=STEP)


@pytest.mark.parametrize("pattern", ["strips", "plasma"])
@pytest.mark.parametrize("feather", [0, 40])
@pytest.mark.parametrize("invert", [False, True])
def test_with_nobody_in_the_split_the_visualizers_stack(frames) -> None:
    for layer in frames.layers.values():
        layer.fbo.blend_mode = "add"
    frames.arrange("abc", "abc")
    assert np.allclose(_settled(frames), (0.8, 0.8, 0.8), atol=STEP)
