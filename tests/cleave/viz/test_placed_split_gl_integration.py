"""OpenGL integration: placed layers sit over the split and hold no region."""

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
from cleave.placement import Placement, box_pixels  # noqa: E402
from cleave.preset_playlist import PresetPlaylist  # noqa: E402
from cleave.viz.layer import StemLayer  # noqa: E402
from cleave.viz.layer_pipeline import LayerFramePipeline  # noqa: E402
from cleave.viz.layer_placement import apply_layer_placements  # noqa: E402
from cleave.viz.session import LayerRuntime, TuningSession, set_layer_order  # noqa: E402

W, H = 160, 90
SLOTS = ("a", "b", "c")
COLOURS = {"a": (0.8, 0.0, 0.0), "b": (0.0, 0.8, 0.0), "c": (0.0, 0.0, 0.8)}
BOX = Placement(0.3, 0.3, 0.3, 0.3)
STEP = 2.0 / 255.0 + 1e-6
PATTERNS = ["strips", "bars", "radial", "checker", "plasma"]
FEATHERS = [0, 40]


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
    """Composites three flat-colour layers through the layer pipeline."""

    def __init__(self, gl, pattern: str, feather: int) -> None:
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

    def place(self, *slots: str) -> None:
        for slot in SLOTS:
            layer = self.session.layers[slot]
            layer.placed, layer.placement = slot in slots, BOX
            self.layers[slot].fbo.blend_mode = "solid" if slot in slots else "screen"
        # As placing one does, in front of the split.
        rest = [key for key in self.session.layer_order if key not in SLOTS]
        order = sorted(SLOTS, key=lambda slot: slot not in slots)
        set_layer_order(self.session, [*rest, *order])

    def draw(self, t_sec: float) -> np.ndarray:
        apply_layer_placements(self.session, self.layers, t_sec)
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
def frames(gl, pattern: str, feather: int):
    made = _Frames(gl, pattern, feather)
    yield made
    made.close()


def _in_box() -> np.ndarray:
    x, y, width, height = box_pixels(BOX, W, H)
    mask = np.zeros((H, W), dtype=bool)
    mask[y : y + height, x : x + width] = True
    return mask


@pytest.mark.parametrize("feather", FEATHERS)
@pytest.mark.parametrize("pattern", PATTERNS)
def test_the_other_layers_divide_the_whole_frame(frames) -> None:
    # The layer left out and the layer placed must give the same regions.
    frames.session.layers["b"].in_split = False
    frames.layers["b"].fbo.enabled = False
    without = frames.draw(1.0)
    frames.layers["b"].fbo.enabled = True
    frames.session.layers["b"].in_split = True
    frames.place("b")
    placed = frames.draw(1.0)
    inside = _in_box()
    assert np.allclose(placed[~inside], without[~inside], atol=STEP)
    # It sits over the regions.
    assert np.allclose(placed[inside], COLOURS["b"], atol=STEP)
    assert len(frames.masked.region_shares(1.0)) == 2


@pytest.mark.parametrize("feather", FEATHERS)
@pytest.mark.parametrize("pattern", PATTERNS)
def test_placing_and_unplacing_wipe_the_regions(frames) -> None:
    outside = ~_in_box()

    def green(frame: np.ndarray) -> float:
        return float(frame[outside][:, 1].mean())

    before = frames.draw(1.0)
    frames.place("b")
    shrinking = [green(frames.draw(t)) for t in (1.1, 1.35, 1.6, 1.85)]
    settled = frames.draw(2.5)
    # Wipe masks are drawn small, so the first frame is only close to the last.
    assert shrinking[0] <= green(before) + 0.02
    assert shrinking[0] > shrinking[1] > shrinking[2] > shrinking[3]
    assert green(settled) == 0.0
    frames.place()
    growing = [green(frames.draw(t)) for t in (2.6, 2.85, 3.1, 3.35)]
    assert growing == sorted(growing) and growing[-1] > growing[0]
    assert np.allclose(frames.draw(4.0), before, atol=STEP)


@pytest.mark.parametrize("feather", FEATHERS)
@pytest.mark.parametrize("pattern", ["strips", "plasma"])
def test_every_layer_placed_leaves_a_black_background(frames) -> None:
    frames.draw(1.0)
    frames.place(*SLOTS)
    frames.draw(1.1)
    frame = frames.draw(3.0)
    inside = _in_box()
    assert frame[~inside].max() == 0.0
    # The first layer is on top.
    assert np.allclose(frame[inside], COLOURS["a"], atol=STEP)
