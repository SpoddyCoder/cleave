"""Split wipes to and from an empty frame show only the moving layer and black."""

from __future__ import annotations

import numpy as np
import pytest

pygame = pytest.importorskip("pygame")

from OpenGL.GL import (  # noqa: E402
    GL_COLOR_BUFFER_BIT,
    GL_FRAMEBUFFER,
    GL_RGB,
    GL_UNSIGNED_BYTE,
    glBindFramebuffer,
    glClear,
    glClearColor,
    glReadPixels,
)

from cleave.gl_compositor import GlCompositor  # noqa: E402
from cleave.gl_masked_compositor import GlMaskedCompositor  # noqa: E402
from cleave.layer_composite import LayerCompositeRequest  # noqa: E402
from cleave.split_mask import SplitMaskParams  # noqa: E402
from cleave.split_transition import MaskTransition, mask_transition_kind  # noqa: E402

W, H = 160, 90
_NONE = (False, False, False)
_COLOURS = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


@pytest.fixture
def gl_context():
    pygame.init()
    pygame.display.set_mode((W, H), pygame.OPENGL | pygame.DOUBLEBUF | pygame.HIDDEN)
    comp = GlCompositor(
        content_width=W, content_height=H, display_width=W, display_height=H
    )
    comp.init()
    masked = GlMaskedCompositor(W, H)
    masked.init()
    try:
        yield comp, masked
    finally:
        masked.release()
        comp.destroy()
        pygame.quit()


@pytest.mark.parametrize("arriving", [True, False])
@pytest.mark.parametrize("slot", [0, 1])
@pytest.mark.parametrize("invert", [False, True])
@pytest.mark.parametrize("feather_pct", [0, 50])
@pytest.mark.parametrize("mask_type", ["strips", "bars", "radial", "checker", "plasma"])
def test_wipe_with_an_empty_frame_shows_one_layer_and_black(
    gl_context, mask_type, feather_pct, invert, slot, arriving
) -> None:
    comp, masked = gl_context
    layers = []
    for index, colour in enumerate(_COLOURS):
        layer = comp.create_layer_fbo(
            f"l{index}", W, H, opacity=1.0, blend_mode="screen"
        )
        glBindFramebuffer(GL_FRAMEBUFFER, layer.fbo_id)
        glClearColor(*colour, 1.0)
        glClear(GL_COLOR_BUFFER_BIT)
        layers.append(layer)
    # Invert reverses which layer owns a slot's region.
    owner = 2 - slot if invert else slot
    one = tuple(index == slot for index in range(3))
    before, after = (_NONE, one) if arriving else (one, _NONE)
    params = SplitMaskParams(
        mask_type=mask_type, feather_pct=feather_pct, density=2.0, invert=invert, seed=3
    )
    lit = []
    for t_sec in (1.0, 1.25, 1.5, 1.75):
        transition = None
        if t_sec == 1.0:
            transition = MaskTransition(
                kind=mask_transition_kind(mask_type),
                start_sec=1.0,
                duration=1.0,
                from_slots=before,
            )
        masked.composite(
            LayerCompositeRequest(
                target_fbo_id=comp.content_fbo_id,
                layers=layers,
                color_format=comp.color_format,
                mask=params,
                active_slots=after,
                song_time_sec=t_sec,
                transition=transition,
            )
        )
        glBindFramebuffer(GL_FRAMEBUFFER, comp.content_fbo_id)
        frame = np.frombuffer(
            glReadPixels(0, 0, W, H, GL_RGB, GL_UNSIGNED_BYTE), dtype=np.uint8
        ).reshape(-1, 3)
        others = [index for index in range(3) if index != owner]
        assert frame[:, others].max() == 0
        lit.append(float(frame[:, owner].mean()) / 255.0)
    if not arriving:
        lit.reverse()
        assert lit[-1] == pytest.approx(1.0, abs=0.02)
    else:
        assert lit[0] == pytest.approx(0.0, abs=0.02)
    assert lit == sorted(lit)
    assert lit[1] < lit[2]
