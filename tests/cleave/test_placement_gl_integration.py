"""OpenGL integration: placed layers draw only in their box, in every blend mode."""

from __future__ import annotations

import numpy as np
import pytest

pygame = pytest.importorskip("pygame")
from OpenGL.GL import (  # noqa: E402
    GL_COLOR_BUFFER_BIT,
    GL_FLOAT,
    GL_FRAMEBUFFER,
    GL_RGBA,
    GL_SCISSOR_TEST,
    glBindFramebuffer,
    glClear,
    glClearColor,
    glDisable,
    glEnable,
    glReadPixels,
    glScissor,
)

from cleave.blend_modes import BLEND_MODES  # noqa: E402
from cleave.gl_color_format import RGBA8, RGBA16F, GlColorFormat  # noqa: E402
from cleave.gl_compositor import GlCompositor, LayerFbo  # noqa: E402
from cleave.gl_post_process import GlPostProcess  # noqa: E402
from cleave.layer_composite import LayerCompositeRequest  # noqa: E402
from cleave.placement import FULL_FRAME, Placement, box_pixels  # noqa: E402

W, H = 80, 40
STEP = 2.0 / 255.0 + 1e-6
GREY = (0.6, 0.4, 0.2)
TOP = (0.3, 0.7, 0.5)
# Off-centre both ways, so a flipped axis shows.
BOX = Placement(0.3, 0.25, 0.4, 0.3)


@pytest.fixture(scope="module", params=[RGBA8, RGBA16F], ids=["rgba8", "rgba16f"])
def _gl(request):
    color_format: GlColorFormat = request.param
    pygame.init()
    pygame.display.set_mode((W, H), pygame.OPENGL | pygame.DOUBLEBUF | pygame.HIDDEN)
    comp = GlCompositor(content_width=W, content_height=H, color_format=color_format)
    comp.init()
    pp = GlPostProcess(color_format)
    pp.init()
    try:
        yield comp, pp
    finally:
        pp.destroy()
        comp.destroy()
        pygame.quit()


@pytest.fixture
def gl_context(_gl):
    comp, _ = _gl
    yield _gl
    for layer in list(comp._layers):
        comp.remove_layer_fbo(layer.name)


def _layer(
    comp: GlCompositor,
    name: str,
    rgb: tuple[float, float, float],
    mode: str = "screen",
    *,
    alpha: float = 1.0,
    placement: Placement | None = None,
) -> LayerFbo:
    layer = comp.create_layer_fbo(name, 32, 12, blend_mode=mode)  # type: ignore[arg-type]
    glBindFramebuffer(GL_FRAMEBUFFER, layer.fbo_id)
    glClearColor(*rgb, alpha)
    glClear(GL_COLOR_BUFFER_BIT)
    glBindFramebuffer(GL_FRAMEBUFFER, 0)
    layer.placement = placement
    return layer


def _frame(gl_context, layers: list[LayerFbo]) -> np.ndarray:
    """The RGB frame with *layers* stacked, bottom first. Row 0 is the top."""
    comp, pp = gl_context
    comp.composite(
        LayerCompositeRequest(
            target_fbo_id=comp.content_fbo_id,
            layers=list(reversed(layers)),
            color_format=comp.color_format,
            shader_blend=pp,
        )
    )
    glBindFramebuffer(GL_FRAMEBUFFER, comp.content_fbo_id)
    raw = glReadPixels(0, 0, W, H, GL_RGBA, GL_FLOAT)
    glBindFramebuffer(GL_FRAMEBUFFER, 0)
    return np.frombuffer(raw, dtype=np.float32).reshape(H, W, 4)[::-1, :, :3]


def _box_mask(box: Placement) -> np.ndarray:
    x, y, width, height = box_pixels(box, W, H)
    mask = np.zeros((H, W), dtype=bool)
    mask[max(0, y) : max(0, y + height), max(0, x) : max(0, x + width)] = True
    return mask


@pytest.mark.parametrize("box", [BOX, Placement(1.0, 0.0, 0.5, 0.5)], ids=["in", "off"])
@pytest.mark.parametrize("mode", BLEND_MODES)
def test_every_blend_mode_stays_in_the_box(gl_context, mode: str, box: Placement) -> None:
    comp, _ = gl_context
    bottom = _layer(comp, "a", GREY)
    below = _frame(gl_context, [bottom])
    top = _layer(comp, "b", TOP, mode)
    full = _frame(gl_context, [bottom, top])
    assert np.abs(full - below).max() > 0.05

    top.placement = box
    placed = _frame(gl_context, [bottom, top])
    mask = _box_mask(box)
    assert np.array_equal(placed[~mask], below[~mask])
    assert np.allclose(placed[mask], full[mask], atol=STEP)


@pytest.mark.parametrize("mode", BLEND_MODES)
def test_a_box_the_size_of_the_frame_matches_an_unplaced_layer(
    gl_context, mode: str
) -> None:
    comp, _ = gl_context
    bottom = _layer(comp, "a", GREY)
    top = _layer(comp, "b", TOP, mode)
    unplaced = _frame(gl_context, [bottom, top])
    top.placement = FULL_FRAME
    assert np.array_equal(_frame(gl_context, [bottom, top]), unplaced)


@pytest.mark.parametrize("mode", BLEND_MODES)
def test_the_picture_maps_to_the_box_the_right_way_up(gl_context, mode: str) -> None:
    comp, _ = gl_context
    layer = _layer(comp, "a", (0.0, 0.0, 0.0), mode, placement=BOX)
    # Light only the top left quarter of the picture (GL rows start at the bottom).
    glBindFramebuffer(GL_FRAMEBUFFER, layer.fbo_id)
    glEnable(GL_SCISSOR_TEST)
    glScissor(0, 6, 16, 6)
    glClearColor(1.0, 1.0, 1.0, 1.0)
    glClear(GL_COLOR_BUFFER_BIT)
    glDisable(GL_SCISSOR_TEST)
    glBindFramebuffer(GL_FRAMEBUFFER, 0)
    layers = [layer]
    if mode == "multiply":
        # Black below leaves multiply nothing to show.
        layers = [_layer(comp, "b", (1.0, 1.0, 1.0)), layer]
    frame = _frame(gl_context, layers)
    x, y, width, height = box_pixels(BOX, W, H)
    quarters = [
        frame[y + dy, x + dx, 0]
        for dy in (height // 4, 3 * height // 4)
        for dx in (width // 4, 3 * width // 4)
    ]
    assert quarters == pytest.approx([1.0, 0.0, 0.0, 0.0], abs=STEP)


@pytest.mark.parametrize("softness", [0.0, 0.5])
def test_the_beat_flash_is_clipped_to_the_box(gl_context, softness: float) -> None:
    comp, _ = gl_context
    bottom = _layer(comp, "a", GREY)
    below = _frame(gl_context, [bottom])
    top = _layer(comp, "b", (0.0, 0.0, 0.0), placement=BOX)
    top.flash_alpha = 0.5
    top.edge_softness = softness
    frame = _frame(gl_context, [bottom, top])
    mask = _box_mask(BOX)
    assert np.array_equal(frame[~mask], below[~mask])
    x, y, width, height = box_pixels(BOX, W, H)
    lift = (frame - below)[y : y + height, x : x + width, 2]
    assert lift[height // 2, width // 2] > 0.4
    if softness:
        assert lift[0].max() < 0.15
    else:
        assert lift.min() > 0.4


@pytest.mark.parametrize("mode", BLEND_MODES)
def test_soft_edges_fade_the_layer_out(gl_context, mode: str) -> None:
    comp, _ = gl_context
    bottom = _layer(comp, "a", GREY)
    below = _frame(gl_context, [bottom])
    top = _layer(comp, "b", TOP, mode, placement=BOX)
    hard = _frame(gl_context, [bottom, top])
    top.edge_softness = 1.0
    soft = _frame(gl_context, [bottom, top])

    x, y, width, height = box_pixels(BOX, W, H)
    fade = height / 2
    for px, py in ((x + width // 2, y + 2), (x + 1, y + height // 2), (x + 3, y + 1)):
        inset = min(px - x, py - y, x + width - 1 - px, y + height - 1 - py) + 0.5
        expected = _frame_at_opacity(gl_context, bottom, top, inset / fade)[py, px]
        assert soft[py, px] == pytest.approx(expected, abs=2 * STEP)
    middle = (y + height // 2, x + width // 2)
    assert soft[middle] == pytest.approx(hard[middle], abs=0.1)
    assert np.array_equal(soft[~_box_mask(BOX)], below[~_box_mask(BOX)])


def _frame_at_opacity(gl_context, bottom, top, opacity: float) -> np.ndarray:
    top.edge_softness, top.opacity = 0.0, opacity
    try:
        return _frame(gl_context, [bottom, top])
    finally:
        top.edge_softness, top.opacity = 1.0, 1.0


@pytest.mark.parametrize("below", [(1.0, 1.0, 1.0), (0.0, 0.0, 0.0), GREY])
@pytest.mark.parametrize("alpha", [0.0, 0.3, 1.0])
def test_solid_covers_whatever_the_preset_left_in_alpha(
    gl_context, below: tuple[float, float, float], alpha: float
) -> None:
    comp, _ = gl_context
    bottom = _layer(comp, "a", below)
    top = _layer(comp, "b", TOP, "solid", alpha=alpha)
    assert _frame(gl_context, [bottom, top])[H // 2, W // 2] == pytest.approx(TOP, abs=STEP)
    top.opacity = 0.5
    half = [(s + d) / 2 for s, d in zip(TOP, below)]
    assert _frame(gl_context, [bottom, top])[H // 2, W // 2] == pytest.approx(half, abs=STEP)


def test_solid_leaves_later_layers_drawing_as_usual(gl_context) -> None:
    comp, _ = gl_context
    solid = _layer(comp, "a", GREY, "solid")
    multiply = _layer(comp, "b", TOP, "multiply", alpha=1.0)
    expected = np.multiply(GREY, TOP)
    frame = _frame(gl_context, [solid, multiply])
    assert frame[H // 2, W // 2] == pytest.approx(expected, abs=STEP)
