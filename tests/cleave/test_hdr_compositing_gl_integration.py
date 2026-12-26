"""OpenGL integration: 16-bit buffers keep chroma where 8-bit clamps to white,
the display transform, the output dither, and the 16-bit readback."""

from __future__ import annotations

import struct

import pytest

pygame = pytest.importorskip("pygame")
from OpenGL.GL import (  # noqa: E402
    GL_COLOR_BUFFER_BIT,
    GL_FLOAT,
    GL_FRAMEBUFFER,
    GL_RGBA,
    GL_UNSIGNED_BYTE,
    glBindFramebuffer,
    glClear,
    glClearColor,
    glReadPixels,
)

from cleave.gl_color_format import RGBA16F, RGBA8  # noqa: E402
from cleave.gl_compositor import GlCompositor, LayerFbo  # noqa: E402
from cleave.gl_post_process import GlPostProcess  # noqa: E402
from cleave.layer_composite import LayerCompositeRequest  # noqa: E402

W, H = 64, 64
CENTER = (W // 2, H // 2)

# HDR layer energy (>1) on float FBOs; 8-bit clears clamp to [0,1] and stack to white.
HDR_LAYER_COLORS = (
    (1.5, 0.4, 0.2),
    (0.3, 1.3, 0.2),
    (0.2, 0.3, 1.5),
)


def _channel_spread(rgb: tuple[float, ...]) -> float:
    return max(rgb[:3]) - min(rgb[:3])


def _fill_layer_fbo(layer: LayerFbo, rgba: tuple[float, float, float, float]) -> None:
    glBindFramebuffer(GL_FRAMEBUFFER, layer.fbo_id)
    glClearColor(*rgba)
    glClear(GL_COLOR_BUFFER_BIT)
    glBindFramebuffer(GL_FRAMEBUFFER, 0)


def _read_content_pixel_u8(comp: GlCompositor, x: int, y: int) -> tuple[float, float, float]:
    glBindFramebuffer(GL_FRAMEBUFFER, comp.content_fbo_id)
    raw = glReadPixels(x, y, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE)
    glBindFramebuffer(GL_FRAMEBUFFER, 0)
    b = bytes(raw)
    return (b[0] / 255.0, b[1] / 255.0, b[2] / 255.0)


def _read_content_pixel_float(
    comp: GlCompositor, x: int, y: int
) -> tuple[float, float, float]:
    glBindFramebuffer(GL_FRAMEBUFFER, comp.content_fbo_id)
    raw = glReadPixels(x, y, 1, 1, GL_RGBA, GL_FLOAT)
    glBindFramebuffer(GL_FRAMEBUFFER, 0)
    r, g, b, _a = struct.unpack("4f", bytes(raw))
    return (r, g, b)


def _composite(comp: GlCompositor, layers: list[LayerFbo]) -> None:
    """Stack *layers* in the given draw order via the z-order contract."""
    comp.composite(
        LayerCompositeRequest(
            target_fbo_id=comp.content_fbo_id,
            layers=list(reversed(layers)),
            color_format=comp.color_format,
        )
    )


def _make_bright_layers(comp: GlCompositor) -> list[LayerFbo]:
    layers: list[LayerFbo] = []
    for idx, color in enumerate(HDR_LAYER_COLORS):
        layer = comp.create_layer_fbo(
            f"layer_{idx}",
            W,
            H,
            opacity=1.0,
            blend_mode="screen",
        )
        _fill_layer_fbo(layer, (*color, 1.0))
        layers.append(layer)
    return layers


@pytest.fixture
def gl_context_8bit():
    pygame.init()
    pygame.display.set_mode((W * 2, H * 2), pygame.OPENGL | pygame.DOUBLEBUF | pygame.HIDDEN)
    comp = GlCompositor(
        content_width=W,
        content_height=H,
        display_width=W * 2,
        display_height=H * 2,
        color_format=RGBA8,
    )
    comp.init()
    pp = GlPostProcess(color_format=RGBA8)
    pp.init()
    try:
        yield comp, pp
    finally:
        pp.destroy()
        comp.destroy()
        pygame.quit()


@pytest.fixture
def gl_context_float():
    pygame.init()
    pygame.display.set_mode((W * 2, H * 2), pygame.OPENGL | pygame.DOUBLEBUF | pygame.HIDDEN)
    comp = GlCompositor(
        content_width=W,
        content_height=H,
        display_width=W * 2,
        display_height=H * 2,
        color_format=RGBA16F,
    )
    comp.init()
    pp = GlPostProcess(color_format=RGBA16F)
    pp.init()
    try:
        yield comp, pp
    finally:
        pp.destroy()
        comp.destroy()
        pygame.quit()


def test_float_compositor_layer_fbo_end_to_end(gl_context_float) -> None:
    """Float layer FBOs accept glClear fills and composite without error."""
    comp, _pp = gl_context_float
    layers = _make_bright_layers(comp)
    _composite(comp, layers)
    rgb = _read_content_pixel_float(comp, *CENTER)
    assert _channel_spread(rgb) > 0.1
    assert max(rgb) > 1.0


def test_stack_bright_layers_8bit_clamps_to_white(gl_context_8bit) -> None:
    comp, _pp = gl_context_8bit
    _composite(comp, _make_bright_layers(comp))
    rgb = _read_content_pixel_u8(comp, *CENTER)
    assert _channel_spread(rgb) == pytest.approx(0.0, abs=1e-6)
    assert rgb == pytest.approx((1.0, 1.0, 1.0), abs=1.0 / 255.0)


def test_stack_bright_layers_float_retains_chroma(gl_context_float) -> None:
    comp, _pp = gl_context_float
    _composite(comp, _make_bright_layers(comp))
    rgb = _read_content_pixel_float(comp, *CENTER)
    assert _channel_spread(rgb) > 0.1


def test_display_transform_maps_hdr_with_hue(gl_context_float) -> None:
    comp, pp = gl_context_float
    _composite(comp, _make_bright_layers(comp))
    before = _read_content_pixel_float(comp, *CENTER)
    assert _channel_spread(before) > 0.1
    assert max(before) > 1.0

    from cleave.viz.post_fx import apply_display_transform

    apply_display_transform(
        pp, comp.content_texture_id, comp.content_width, comp.content_height
    )
    after = _read_content_pixel_float(comp, *CENTER)
    assert _channel_spread(after) > 0.1
    assert max(after) < max(before)


def test_display_transform_present_not_flat_white(gl_context_float) -> None:
    comp, pp = gl_context_float
    layer = comp.create_layer_fbo("moderate_hdr", W, H, opacity=1.0, blend_mode="screen")
    _fill_layer_fbo(layer, (1.05, 1.0, 0.95, 1.0))
    _composite(comp, [layer])

    from cleave.viz.post_fx import apply_display_transform

    apply_display_transform(
        pp, comp.content_texture_id, comp.content_width, comp.content_height
    )
    comp.present_content()
    frame = comp.read_rgba_frame()
    cx = (comp.display_width // 2) * 4
    row = comp.display_height // 2
    row_stride = comp.display_width * 4
    offset = (comp.display_height - 1 - row) * row_stride + cx
    r, g, b = frame[offset], frame[offset + 1], frame[offset + 2]
    assert max(r, g, b) - min(r, g, b) > 5


def test_composite_rolloff_maps_hdr_with_hue(gl_context_float) -> None:
    comp, pp = gl_context_float
    _composite(comp, _make_bright_layers(comp))
    before = _read_content_pixel_float(comp, *CENTER)
    assert _channel_spread(before) > 0.1
    assert max(before) > 1.0

    pp.apply_highlight_rolloff(
        comp.content_texture_id,
        comp.content_width,
        comp.content_height,
        threshold=0.78,
        ceiling=0.65,
        strength=0.7,
        softness=0.4,
        mode=0,
    )
    after = _read_content_pixel_float(comp, *CENTER)
    assert _channel_spread(after) > 0.02
    assert max(after) < 1.0


def test_float_external_texture_dtype_matches(gl_context_float) -> None:
    comp, pp = gl_context_float
    src = comp.create_layer_fbo("src", W, H)
    dest = comp.create_layer_fbo("dest", W, H)
    chroma = (1.5, 0.8, 0.4, 1.0)
    _fill_layer_fbo(src, chroma)
    pp.copy_texture(src.texture_id, dest.texture_id, W, H)

    glBindFramebuffer(GL_FRAMEBUFFER, dest.fbo_id)
    raw = glReadPixels(*CENTER, 1, 1, GL_RGBA, GL_FLOAT)
    glBindFramebuffer(GL_FRAMEBUFFER, 0)
    r, g, b, _a = struct.unpack("4f", bytes(raw))
    copied = (r, g, b)
    assert _channel_spread(copied) > 0.05
    assert copied == pytest.approx(chroma[:3], rel=0.02, abs=0.02)


def test_u8_external_texture_copy_preserves_chroma(gl_context_8bit) -> None:
    """Regression: 8-bit copy must use f1 internal ping-pong (not u1) or output is black."""
    comp, pp = gl_context_8bit
    src = comp.create_layer_fbo("src", W, H)
    dest = comp.create_layer_fbo("dest", W, H)
    chroma = (0.8, 0.2, 0.1, 1.0)
    _fill_layer_fbo(src, chroma)
    pp.copy_texture(src.texture_id, dest.texture_id, W, H)

    rgb = _read_content_pixel_u8_from_layer(dest)
    assert _channel_spread(rgb) > 0.05
    assert rgb == pytest.approx(chroma[:3], abs=2.0 / 255.0)


def _read_content_pixel_u8_from_layer(layer: LayerFbo) -> tuple[float, float, float]:
    glBindFramebuffer(GL_FRAMEBUFFER, layer.fbo_id)
    raw = glReadPixels(*CENTER, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE)
    glBindFramebuffer(GL_FRAMEBUFFER, 0)
    b = bytes(raw)
    return (b[0] / 255.0, b[1] / 255.0, b[2] / 255.0)


def test_present_then_read_rgba_frame_uses_default_framebuffer(gl_context_8bit) -> None:
    """Offline render reads 8-bit default FB after present (tone-mapped blit)."""
    comp, _pp = gl_context_8bit
    _composite(comp, _make_bright_layers(comp))
    comp.present_content()
    frame = comp.read_rgba_frame()
    assert len(frame) == comp.display_width * comp.display_height * 4
    cx = (comp.display_width // 2) * 4
    row = comp.display_height // 2
    row_stride = comp.display_width * 4
    # read_rgba_frame flips rows; center pixel is white after 8-bit stack.
    offset = (comp.display_height - 1 - row) * row_stride + cx
    assert frame[offset] == 255
    assert frame[offset + 1] == 255
    assert frame[offset + 2] == 255


def _fill_content_grey(comp: GlCompositor, value: float) -> None:
    layer = comp.create_layer_fbo("grey", W, H, opacity=1.0, blend_mode="screen")
    _fill_layer_fbo(layer, (value, value, value, 1.0))
    _composite(comp, [layer])


def _read_content_block_float(comp: GlCompositor) -> list[float]:
    glBindFramebuffer(GL_FRAMEBUFFER, comp.content_fbo_id)
    raw = glReadPixels(0, 0, W, H, GL_RGBA, GL_FLOAT)
    glBindFramebuffer(GL_FRAMEBUFFER, 0)
    values = struct.unpack(f"{W * H * 4}f", bytes(raw))
    return [values[i] for i in range(0, len(values), 4)]


def test_output_dither_adds_one_step_grain_on_16bit(gl_context_float) -> None:
    comp, pp = gl_context_float
    _fill_content_grey(comp, 0.5)
    pp.apply_output_dither(
        comp.content_texture_id, comp.content_width, comp.content_height
    )
    reds = _read_content_block_float(comp)
    step = 1.0 / 255.0
    assert max(reds) - min(reds) > step * 0.5
    assert all(abs(r - 0.5) <= step + 1e-3 for r in reds)
    assert sum(reds) / len(reds) == pytest.approx(0.5, abs=step * 0.25)


def test_output_dither_skips_8bit_buffers(gl_context_8bit) -> None:
    comp, pp = gl_context_8bit
    _fill_content_grey(comp, 0.5)
    before = _read_content_pixel_u8(comp, *CENTER)
    pp.apply_output_dither(
        comp.content_texture_id, comp.content_width, comp.content_height
    )
    assert _read_content_pixel_u8(comp, *CENTER) == before


def test_display_transform_runs_on_8bit_white(gl_context_8bit) -> None:
    from cleave.viz.post_fx import apply_display_transform

    comp, pp = gl_context_8bit
    _fill_content_grey(comp, 1.0)
    apply_display_transform(
        pp, comp.content_texture_id, comp.content_width, comp.content_height
    )
    rgb = _read_content_pixel_u8(comp, *CENTER)
    assert max(rgb) < 1.0
    _fill_content_grey(comp, 0.5)
    apply_display_transform(
        pp, comp.content_texture_id, comp.content_width, comp.content_height
    )
    assert _read_content_pixel_u8(comp, *CENTER) == pytest.approx(
        (0.5, 0.5, 0.5), abs=1.0 / 255.0
    )


def test_output_dither_10bit_grain_stays_within_one_10bit_step(
    gl_context_float,
) -> None:
    comp, pp = gl_context_float
    _fill_content_grey(comp, 0.5)
    pp.apply_output_dither(
        comp.content_texture_id, comp.content_width, comp.content_height, bits=10
    )
    reds = _read_content_block_float(comp)
    step = 1.0 / 1023.0
    assert max(reds) - min(reds) > step * 0.5
    # Half-float resolution near 0.5 is about 0.00049, so allow one ULP.
    assert all(abs(r - 0.5) <= step + 5e-4 for r in reds)


def _content_rgba16(comp: GlCompositor) -> list[tuple[int, int, int, int]]:
    data = comp.read_content_rgba16()
    assert len(data) == W * H * 8
    values = struct.unpack(f"<{W * H * 4}H", data)
    return [tuple(values[i : i + 4]) for i in range(0, len(values), 4)]


def test_read_content_rgba16_is_top_row_first_and_clamped(gl_context_float) -> None:
    from OpenGL.GL import GL_SCISSOR_TEST, glDisable, glEnable, glScissor

    comp, _pp = gl_context_float
    glBindFramebuffer(GL_FRAMEBUFFER, comp.content_fbo_id)
    glClearColor(0.5, 0.25, 1.5, 1.0)
    glClear(GL_COLOR_BUFFER_BIT)
    # GL's top row (y = H - 1) is the first row ffmpeg expects.
    glEnable(GL_SCISSOR_TEST)
    glScissor(0, H - 1, W, 1)
    glClearColor(0.0, 1.0, 0.0, 1.0)
    glClear(GL_COLOR_BUFFER_BIT)
    glDisable(GL_SCISSOR_TEST)
    glBindFramebuffer(GL_FRAMEBUFFER, 0)

    pixels = _content_rgba16(comp)
    assert pixels[0] == (0, 65535, 0, 65535)
    r, g, b, a = pixels[W * (H - 1)]
    assert abs(r - 32768) <= 1
    assert abs(g - 16384) <= 1
    assert (b, a) == (65535, 65535)


def test_read_content_rgba16_includes_overlay_cards(gl_context_float) -> None:
    comp, _pp = gl_context_float
    _fill_content_grey(comp, 0.0)
    card = pygame.Surface((8, 8), pygame.SRCALPHA)
    card.fill((255, 255, 255, 255))
    texture_id = comp.upload_overlay_texture(card)
    comp.draw_content_overlay(texture_id, 0, 0, 8, 8)

    pixels = _content_rgba16(comp)
    # The card sits at the top left of the frame, so in the first row read.
    assert pixels[0][:3] == (65535, 65535, 65535)
    assert pixels[W * (H - 1)][:3] == (0, 0, 0)
