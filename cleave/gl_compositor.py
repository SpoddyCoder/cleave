"""OpenGL FBO layer stack and layer blend compositing."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum

import numpy
import pygame

from cleave.blend_modes import BlendMode, is_shader_blend
from cleave.gl_color_format import (
    RGBA8,
    GlColorFormat,
    require_supported_color_format,
)
from cleave.gl_fit import present_dest_rect
from cleave.gl_post_process import GlPostProcess
from cleave.layer_blend import (
    LAYER_FLASH_MIN_ALPHA,
    LAYER_FLASH_RGB,
    apply_flash_blend,
    apply_layer_blend_mode,
    opacity_as_alpha,
)
from cleave.layer_colour import NEUTRAL_LAYER_COLOUR, LayerColour
from cleave.layer_composite import LayerCompositeRequest, LayerShaderBlend
from cleave.placement import (
    Placement,
    PixelBox,
    box_pixels,
    edge_softness_pixels,
)
from cleave.viz.theme import palette
from OpenGL.GL import (
    GL_BLEND,
    GL_BLEND_EQUATION_RGB,
    GL_CLAMP_TO_EDGE,
    GL_COLOR_BUFFER_BIT,
    GL_COLOR_ATTACHMENT0,
    GL_DEPTH_ATTACHMENT,
    GL_DEPTH_COMPONENT24,
    GL_DEPTH_TEST,
    GL_DRAW_FRAMEBUFFER,
    GL_FRAMEBUFFER,
    GL_FRAMEBUFFER_COMPLETE,
    GL_FUNC_ADD,
    GL_LINEAR,
    GL_MODELVIEW,
    GL_ONE_MINUS_SRC_ALPHA,
    GL_PROJECTION,
    GL_QUADS,
    GL_RGBA,
    GL_RGBA8,
    GL_READ_FRAMEBUFFER,
    GL_RENDERBUFFER,
    GL_SCISSOR_TEST,
    GL_SRC_ALPHA,
    GL_SRC_COLOR,
    GL_TEXTURE0,
    GL_TEXTURE_2D,
    GL_TEXTURE_MAG_FILTER,
    GL_TEXTURE_MIN_FILTER,
    GL_TEXTURE_WRAP_S,
    GL_TEXTURE_WRAP_T,
    GL_UNSIGNED_BYTE,
    GL_UNSIGNED_SHORT,
    GL_ZERO,
    GL_BLEND_DST_ALPHA,
    GL_BLEND_SRC_ALPHA,
    glActiveTexture,
    glBegin,
    glBindFramebuffer,
    glBindRenderbuffer,
    glBindTexture,
    glBlendEquation,
    glBlendFunc,
    glBlitFramebuffer,
    glClear,
    glClearColor,
    glColor4f,
    glDeleteFramebuffers,
    glDeleteRenderbuffers,
    glDeleteTextures,
    glDisable,
    glEnable,
    glEnd,
    glFramebufferRenderbuffer,
    glFramebufferTexture2D,
    glGenFramebuffers,
    glGenRenderbuffers,
    glGenTextures,
    glGetIntegerv,
    glIsEnabled,
    glLoadIdentity,
    glMatrixMode,
    glOrtho,
    glReadBuffer,
    glReadPixels,
    glRenderbufferStorage,
    glTexCoord2f,
    glTexImage2D,
    glTexParameteri,
    glTexSubImage2D,
    glVertex2f,
    glViewport,
    glUseProgram,
    glCheckFramebufferStatus,
)


def _gl_name(gen_fn, count: int = 1) -> int:
    # PyOpenGL may return int, a 1-element sequence, or a 0-d numpy scalar.
    names = gen_fn(count)
    try:
        return int(names[0])
    except (TypeError, IndexError):
        return int(names)


class OverlayTextureSlot(Enum):
    """Stable GL overlay texture bucket (one texture per slot)."""

    TIMELINE = "timeline"
    FULL_VIEWPORT = "full_viewport"


@dataclass
class _OverlaySlotState:
    texture_id: int = 0
    capacity_w: int = 0
    capacity_h: int = 0


def _overlay_surface_rgba(surface: pygame.Surface) -> bytes:
    """RGBA pixel bytes with Y flipped for OpenGL upload."""
    return pygame.image.tobytes(surface, "RGBA", True)


def _overlay_subimage_y(dest_y: int, active_h: int, capacity_h: int) -> int:
    """Map top-left *dest_y* to glTexSubImage2D's bottom-origin row."""
    return capacity_h - dest_y - active_h


def _blit_color(
    src_fbo: int, src_w: int, src_h: int, dst_fbo: int, dst_w: int, dst_h: int
) -> None:
    """Scale the colour of *src_fbo* into *dst_fbo*; no-op without a source."""
    if not src_fbo or src_w <= 0 or src_h <= 0:
        return
    # glBlitFramebuffer honours the scissor test; a prior pass may leave it on.
    scissor = bool(glIsEnabled(GL_SCISSOR_TEST))
    glDisable(GL_SCISSOR_TEST)
    glBindFramebuffer(GL_READ_FRAMEBUFFER, src_fbo)
    glReadBuffer(GL_COLOR_ATTACHMENT0)
    glBindFramebuffer(GL_DRAW_FRAMEBUFFER, dst_fbo)
    glBlitFramebuffer(
        0, 0, src_w, src_h, 0, 0, dst_w, dst_h, GL_COLOR_BUFFER_BIT, GL_LINEAR
    )
    glBindFramebuffer(GL_FRAMEBUFFER, 0)
    if scissor:
        glEnable(GL_SCISSOR_TEST)


@dataclass
class _RolloffSourceSlot:
    texture_id: int = 0
    fbo_id: int = 0
    depth_rbo_id: int = 0
    width: int = 0
    height: int = 0

    def destroy(self) -> None:
        if self.texture_id:
            glDeleteTextures(1, [self.texture_id])
            self.texture_id = 0
        if self.depth_rbo_id:
            glDeleteRenderbuffers(1, [self.depth_rbo_id])
            self.depth_rbo_id = 0
        if self.fbo_id:
            glDeleteFramebuffers(1, [self.fbo_id])
            self.fbo_id = 0


@dataclass
class LayerFbo:
    """Off-screen RGBA framebuffer for one compositor layer."""

    name: str
    width: int
    height: int
    fbo_id: int
    texture_id: int
    depth_rbo_id: int
    enabled: bool = True
    opacity: float = 1.0
    flash_alpha: float = 0.0
    bloom_strength: float = 0.0
    hue_rgb: tuple[float, float, float] = (1.0, 1.0, 1.0)
    hue_mix: float = 0.0
    grit_strength: float = 0.0
    aberration_px: float = 0.0
    # The layer's own colour, and the one its texture is drawn in now. They
    # differ when it is changed while paused, with no new frame to colour.
    colour: LayerColour = NEUTRAL_LAYER_COLOUR
    drawn_colour: LayerColour = NEUTRAL_LAYER_COLOUR
    blend_mode: BlendMode = "screen"
    # The box the layer is drawn in, or None for the full frame, and how much
    # of the way to the box's middle its edges fade (0 to 1).
    placement: Placement | None = None
    edge_softness: float = 0.0
    # The texture's alpha says how much of each pixel the picture fills, with its
    # colour already scaled by it. A projectM texture's alpha means nothing.
    has_alpha: bool = False

    @property
    def full_frame_width(self) -> float:
        """Width the canvas would have at the same scale if it filled the frame."""
        if self.placement is None:
            return self.width
        return self.width / self.placement.width

    def bind(self) -> None:
        glBindFramebuffer(GL_FRAMEBUFFER, self.fbo_id)

    def unbind(self) -> None:
        glBindFramebuffer(GL_FRAMEBUFFER, 0)

    def destroy(self) -> None:
        if self.texture_id:
            glDeleteTextures(1, [self.texture_id])
            self.texture_id = 0
        if self.depth_rbo_id:
            glDeleteRenderbuffers(1, [self.depth_rbo_id])
            self.depth_rbo_id = 0
        if self.fbo_id:
            glDeleteFramebuffers(1, [self.fbo_id])
            self.fbo_id = 0

    def __enter__(self) -> LayerFbo:
        self.bind()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.unbind()


class GlCompositor:
    """Unmasked layer stack into a content FBO, then present to display.

    Implements ``LayerCompositor``. ``composite`` takes layers in z-order
    (first = topmost) and draws bottom-to-top. Layer blend mode ``screen``
    treats each pixel's RGB as its compositing weight (black is fully
    transparent). Stem composite and post-FX always render into the content FBO;
    ``present_content()`` blits to the default framebuffer, aspect-fit into the
    present rect (the visualiser column) or stretched to the display when there
    is none. The tuning overlay uses SRCALPHA blending on the
    display framebuffer after present.
    """

    def __init__(
        self,
        content_width: int = 1280,
        content_height: int = 720,
        *,
        display_width: int | None = None,
        display_height: int | None = None,
        bg: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 1.0),
        color_format: GlColorFormat = RGBA8,
    ) -> None:
        self.content_width = content_width
        self.content_height = content_height
        self.display_width = (
            display_width if display_width is not None else content_width
        )
        self.display_height = (
            display_height if display_height is not None else content_height
        )
        self.bg = bg
        self._color_format = color_format
        self._initialized = False
        self._layers: list[LayerFbo] = []
        self._rolloff_sources: dict[str, _RolloffSourceSlot] = {}
        self._chroma_sources: dict[str, _RolloffSourceSlot] = {}
        # Each coloured layer's picture before its colour, so a paused frame
        # can be coloured again.
        self._colour_sources: dict[str, _RolloffSourceSlot] = {}
        self._overlay_slots: dict[OverlayTextureSlot, _OverlaySlotState] = {}
        self._texture_realloc_count = 0
        self._content_fbo_id: int = 0
        self._content_texture_id: int = 0
        self._content_depth_rbo_id: int = 0
        self._present_rect: tuple[int, int, int, int] | None = None
        self._split_buffer: LayerFbo | None = None
        # The split screen's own picture, while this frame has one that goes over
        # other layers as a layer does. Set by ``LayerFramePipeline.composite``.
        self.split_picture: LayerFbo | None = None

    def init(self) -> None:
        """Initialize GL state after a pygame OPENGL context exists."""
        require_supported_color_format(
            self._color_format, self.content_width, self.content_height
        )
        self.setup_gl_state()
        self._allocate_content_fbo()
        self._initialized = True

    def setup_gl_state(self) -> None:
        glEnable(GL_BLEND)
        glEnable(GL_TEXTURE_2D)
        glDisable(GL_DEPTH_TEST)
        self._set_display_projection()
        glViewport(0, 0, self.display_width, self.display_height)

    def _set_content_projection(self) -> None:
        glMatrixMode(GL_PROJECTION)
        glLoadIdentity()
        glOrtho(0, self.content_width, self.content_height, 0, -1, 1)
        glMatrixMode(GL_MODELVIEW)
        glLoadIdentity()

    def _set_display_projection(self) -> None:
        glMatrixMode(GL_PROJECTION)
        glLoadIdentity()
        glOrtho(0, self.display_width, self.display_height, 0, -1, 1)
        glMatrixMode(GL_MODELVIEW)
        glLoadIdentity()

    def _allocate_content_fbo(self) -> None:
        width = self.content_width
        height = self.content_height
        texture_id = self._create_rgba_texture(width, height)
        depth_rbo_id = _gl_name(glGenRenderbuffers)
        glBindRenderbuffer(GL_RENDERBUFFER, depth_rbo_id)
        glRenderbufferStorage(GL_RENDERBUFFER, GL_DEPTH_COMPONENT24, width, height)

        fbo_id = _gl_name(glGenFramebuffers)
        glBindFramebuffer(GL_FRAMEBUFFER, fbo_id)
        glFramebufferTexture2D(
            GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, texture_id, 0
        )
        glFramebufferRenderbuffer(
            GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, GL_RENDERBUFFER, depth_rbo_id
        )
        status = glCheckFramebufferStatus(GL_FRAMEBUFFER)
        glBindFramebuffer(GL_FRAMEBUFFER, 0)
        glBindRenderbuffer(GL_RENDERBUFFER, 0)
        glBindTexture(GL_TEXTURE_2D, 0)

        if status != GL_FRAMEBUFFER_COMPLETE:
            glDeleteTextures(1, [texture_id])
            glDeleteRenderbuffers(1, [depth_rbo_id])
            glDeleteFramebuffers(1, [fbo_id])
            raise RuntimeError(
                f"content FBO incomplete ({width}x{height}): status 0x{status:x}"
            )

        self._content_fbo_id = fbo_id
        self._content_texture_id = texture_id
        self._content_depth_rbo_id = depth_rbo_id

    def split_buffer(self) -> LayerFbo:
        """The buffer the split screen draws into to go over other layers, in the
        content frame's size and format. Made when first asked for."""
        self._ensure_init()
        if self._split_buffer is None:
            width, height = self.content_width, self.content_height
            fbo_id, texture_id, depth_rbo_id = self._allocate_layer_framebuffer(
                "split screen", width, height
            )
            self._split_buffer = LayerFbo(
                name="split screen",
                width=width,
                height=height,
                fbo_id=fbo_id,
                texture_id=texture_id,
                depth_rbo_id=depth_rbo_id,
                has_alpha=True,
            )
        return self._split_buffer

    def _destroy_content_fbo(self) -> None:
        if self._split_buffer is not None:
            self._split_buffer.destroy()
            self._split_buffer = None
            self.split_picture = None
        if self._content_texture_id:
            glDeleteTextures(1, [self._content_texture_id])
            self._content_texture_id = 0
        if self._content_depth_rbo_id:
            glDeleteRenderbuffers(1, [self._content_depth_rbo_id])
            self._content_depth_rbo_id = 0
        if self._content_fbo_id:
            glDeleteFramebuffers(1, [self._content_fbo_id])
            self._content_fbo_id = 0

    def _ensure_init(self) -> None:
        if not self._initialized:
            self.init()

    @property
    def content_texture_id(self) -> int:
        """Read-only GL texture id for the composited content FBO."""
        return self._content_texture_id

    @property
    def content_fbo_id(self) -> int:
        """Read-only GL framebuffer id for the composited content target."""
        return self._content_fbo_id

    @staticmethod
    def _apply_src_alpha_blend() -> None:
        """SRCALPHA blend for pygame overlay textures."""
        glBlendEquation(GL_FUNC_ADD)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)

    @staticmethod
    def _configure_texture_params() -> None:
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)

    def _create_rgba_texture(self, width: int, height: int) -> int:
        fmt = self._color_format
        texture_id = _gl_name(glGenTextures)
        glBindTexture(GL_TEXTURE_2D, texture_id)
        glTexImage2D(
            GL_TEXTURE_2D,
            0,
            fmt.internal_format,
            width,
            height,
            0,
            GL_RGBA,
            fmt.pixel_type,
            None,
        )
        self._configure_texture_params()
        return texture_id

    def _allocate_layer_framebuffer(
        self,
        name: str,
        width: int,
        height: int,
    ) -> tuple[int, int, int]:
        texture_id = self._create_rgba_texture(width, height)
        depth_rbo_id = _gl_name(glGenRenderbuffers)
        glBindRenderbuffer(GL_RENDERBUFFER, depth_rbo_id)
        glRenderbufferStorage(GL_RENDERBUFFER, GL_DEPTH_COMPONENT24, width, height)

        fbo_id = _gl_name(glGenFramebuffers)
        glBindFramebuffer(GL_FRAMEBUFFER, fbo_id)
        glFramebufferTexture2D(
            GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, texture_id, 0
        )
        glFramebufferRenderbuffer(
            GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, GL_RENDERBUFFER, depth_rbo_id
        )
        status = glCheckFramebufferStatus(GL_FRAMEBUFFER)
        glBindFramebuffer(GL_FRAMEBUFFER, 0)
        glBindRenderbuffer(GL_RENDERBUFFER, 0)
        glBindTexture(GL_TEXTURE_2D, 0)

        if status != GL_FRAMEBUFFER_COMPLETE:
            glDeleteTextures(1, [texture_id])
            glDeleteRenderbuffers(1, [depth_rbo_id])
            glDeleteFramebuffers(1, [fbo_id])
            raise RuntimeError(
                f"FBO incomplete for layer {name!r} ({width}x{height}): status 0x{status:x}"
            )

        return fbo_id, texture_id, depth_rbo_id

    def create_layer_fbo(
        self,
        name: str,
        width: int,
        height: int,
        opacity: float = 1.0,
        blend_mode: BlendMode = "screen",
    ) -> LayerFbo:
        self._ensure_init()

        fbo_id, texture_id, depth_rbo_id = self._allocate_layer_framebuffer(
            name, width, height
        )

        layer = LayerFbo(
            name=name,
            width=width,
            height=height,
            fbo_id=fbo_id,
            texture_id=texture_id,
            depth_rbo_id=depth_rbo_id,
            enabled=True,
            opacity=opacity,
            blend_mode=blend_mode,
        )
        self._layers.append(layer)
        return layer

    @property
    def color_format(self) -> GlColorFormat:
        return self._color_format

    def set_color_format(self, color_format: GlColorFormat) -> None:
        """Switch content/layer attachment format; no-op when unchanged."""
        if color_format is self._color_format:
            return
        require_supported_color_format(
            color_format, self.content_width, self.content_height
        )
        self._color_format = color_format
        if not self._initialized:
            return
        self._destroy_content_fbo()
        self._allocate_content_fbo()
        for layer in self._layers:
            self._replace_layer_framebuffer(layer, layer.width, layer.height)

    def set_content_size(self, width: int, height: int) -> None:
        """Reallocate the content FBO; no-op when unchanged. Same GL context."""
        width = int(width)
        height = int(height)
        if width == self.content_width and height == self.content_height:
            return
        if self._initialized:
            require_supported_color_format(self._color_format, width, height)
        self.content_width = width
        self.content_height = height
        if not self._initialized:
            return
        self._destroy_content_fbo()
        self._allocate_content_fbo()

    def set_display_size(self, width: int, height: int) -> None:
        """Update the display viewport; no-op when unchanged. Same GL context."""
        width = int(width)
        height = int(height)
        if width == self.display_width and height == self.display_height:
            return
        self.display_width = width
        self.display_height = height
        if self._initialized:
            self.setup_gl_state()

    def _replace_layer_framebuffer(
        self,
        layer: LayerFbo,
        width: int,
        height: int,
    ) -> None:
        """Reallocate *layer* FBO and rolloff/chroma sources; keep compositor fields.

        The old pixels are scaled into the new buffers, so a paused frame (which
        projectM does not redraw) keeps its picture through a resize.
        """
        name = layer.name
        fbo_id, texture_id, depth_rbo_id = self._allocate_layer_framebuffer(
            name, width, height
        )
        _blit_color(layer.fbo_id, layer.width, layer.height, fbo_id, width, height)
        layer.destroy()
        layer.width = width
        layer.height = height
        layer.fbo_id = fbo_id
        layer.texture_id = texture_id
        layer.depth_rbo_id = depth_rbo_id
        self._rolloff_sources[name] = self._resized_source(
            self._rolloff_sources.get(name), f"{name}_rolloff_source", width, height
        )
        self._chroma_sources[name] = self._resized_source(
            self._chroma_sources.get(name), f"{name}_chroma_source", width, height
        )
        self._resize_colour_source(name, width, height)

    def _resized_source(
        self,
        old: _RolloffSourceSlot | None,
        label: str,
        width: int,
        height: int,
    ) -> _RolloffSourceSlot:
        """A *width* x *height* source slot holding *old*'s pixels, scaled."""
        fbo_id, texture_id, depth_rbo_id = self._allocate_layer_framebuffer(
            label, width, height
        )
        if old is not None:
            _blit_color(old.fbo_id, old.width, old.height, fbo_id, width, height)
            old.destroy()
        return _RolloffSourceSlot(
            texture_id=texture_id,
            fbo_id=fbo_id,
            depth_rbo_id=depth_rbo_id,
            width=width,
            height=height,
        )

    def resize_layer_fbo(self, name: str, width: int, height: int) -> None:
        """Resize an existing layer FBO, preserving compositor state fields."""
        for layer in self._layers:
            if layer.name != name:
                continue
            if layer.width == width and layer.height == height:
                return
            self._replace_layer_framebuffer(layer, width, height)
            return

        raise ValueError(f"no layer FBO named {name!r}")

    def remove_layer_fbo(self, name: str) -> None:
        """Destroy the named FBO and remove it from the compositor stack."""
        self._destroy_rolloff_source(name)
        self._destroy_chroma_source(name)
        self._destroy_colour_source(name)
        for i, fbo in enumerate(self._layers):
            if fbo.name == name:
                fbo.destroy()
                del self._layers[i]
                return
        raise ValueError(f"no layer FBO named {name!r}")

    def _ensure_rolloff_source(self, name: str, width: int, height: int) -> _RolloffSourceSlot:
        if not hasattr(self, "_rolloff_sources"):
            self._rolloff_sources = {}
        slot = self._rolloff_sources.get(name)
        if slot is not None and slot.width == width and slot.height == height:
            return slot

        if slot is not None:
            slot.destroy()

        fbo_id, texture_id, depth_rbo_id = self._allocate_layer_framebuffer(
            f"{name}_rolloff_source", width, height
        )
        slot = _RolloffSourceSlot(
            texture_id=texture_id,
            fbo_id=fbo_id,
            depth_rbo_id=depth_rbo_id,
            width=width,
            height=height,
        )
        self._rolloff_sources[name] = slot
        return slot

    def rolloff_source_texture_id(self, name: str) -> int:
        slot = self._rolloff_sources.get(name)
        return 0 if slot is None else slot.texture_id

    def copy_layer_to_rolloff_source(
        self,
        post_process: GlPostProcess,
        name: str,
        layer_texture_id: int,
        width: int,
        height: int,
    ) -> None:
        dest = self._ensure_rolloff_source(name, width, height)
        post_process.copy_texture(layer_texture_id, dest.texture_id, width, height)

    def restore_layer_from_rolloff_source(
        self,
        post_process: GlPostProcess,
        name: str,
        layer_texture_id: int,
        width: int,
        height: int,
    ) -> None:
        source_id = self.rolloff_source_texture_id(name)
        if source_id == 0:
            return
        post_process.copy_texture(source_id, layer_texture_id, width, height)

    def _ensure_chroma_source(self, name: str, width: int, height: int) -> _RolloffSourceSlot:
        if not hasattr(self, "_chroma_sources"):
            self._chroma_sources = {}
        slot = self._chroma_sources.get(name)
        if slot is not None and slot.width == width and slot.height == height:
            return slot

        if slot is not None:
            slot.destroy()

        fbo_id, texture_id, depth_rbo_id = self._allocate_layer_framebuffer(
            f"{name}_chroma_source", width, height
        )
        slot = _RolloffSourceSlot(
            texture_id=texture_id,
            fbo_id=fbo_id,
            depth_rbo_id=depth_rbo_id,
            width=width,
            height=height,
        )
        self._chroma_sources[name] = slot
        return slot

    def chroma_source_texture_id(self, name: str) -> int:
        slot = self._chroma_sources.get(name)
        return 0 if slot is None else slot.texture_id

    def copy_layer_to_chroma_source(
        self,
        post_process: GlPostProcess,
        name: str,
        layer_texture_id: int,
        width: int,
        height: int,
    ) -> None:
        dest = self._ensure_chroma_source(name, width, height)
        post_process.copy_texture(layer_texture_id, dest.texture_id, width, height)

    def restore_layer_from_chroma_source(
        self,
        post_process: GlPostProcess,
        name: str,
        layer_texture_id: int,
        width: int,
        height: int,
    ) -> None:
        source_id = self.chroma_source_texture_id(name)
        if source_id == 0:
            return
        post_process.copy_texture(source_id, layer_texture_id, width, height)

    def _resize_colour_source(self, name: str, width: int, height: int) -> None:
        """Resize *name*'s colour source, for a layer that has one."""
        sources = getattr(self, "_colour_sources", {})
        if name in sources:
            sources[name] = self._resized_source(
                sources[name], f"{name}_colour_source", width, height
            )

    def copy_layer_to_colour_source(
        self, post_process: GlPostProcess, layer: LayerFbo
    ) -> None:
        """Keep *layer*'s picture as it is before its colour."""
        source = self._colour_sources.get(layer.name)
        if source is None or (source.width, source.height) != (
            layer.width,
            layer.height,
        ):
            source = self._resized_source(
                source, f"{layer.name}_colour_source", layer.width, layer.height
            )
            self._colour_sources[layer.name] = source
        post_process.copy_texture(
            layer.texture_id, source.texture_id, layer.width, layer.height
        )

    def colour_source_texture_id(self, name: str) -> int:
        source = self._colour_sources.get(name)
        return 0 if source is None else source.texture_id

    def _destroy_colour_source(self, name: str) -> None:
        source = getattr(self, "_colour_sources", {}).pop(name, None)
        if source is not None:
            source.destroy()

    def _destroy_chroma_source(self, name: str) -> None:
        sources = getattr(self, "_chroma_sources", None)
        if sources is None:
            return
        slot = sources.pop(name, None)
        if slot is not None:
            slot.destroy()

    def _destroy_rolloff_source(self, name: str) -> None:
        sources = getattr(self, "_rolloff_sources", None)
        if sources is None:
            return
        slot = sources.pop(name, None)
        if slot is not None:
            slot.destroy()

    def _bind_content_fbo(self) -> None:
        glBindFramebuffer(GL_FRAMEBUFFER, self._content_fbo_id)
        glUseProgram(0)
        # libprojectM leaves the active texture unit on a non-zero unit during
        # soft-cut transitions; fixed-function compositing samples unit 0, so
        # reset it or an empty unit reads as white and floods the frame.
        glActiveTexture(GL_TEXTURE0)
        glEnable(GL_TEXTURE_2D)
        glViewport(0, 0, self.content_width, self.content_height)
        self._set_content_projection()

    def _bind_default_framebuffer(self) -> None:
        glBindFramebuffer(GL_FRAMEBUFFER, 0)
        glUseProgram(0)
        glActiveTexture(GL_TEXTURE0)
        glEnable(GL_TEXTURE_2D)
        glViewport(0, 0, self.display_width, self.display_height)
        self._set_display_projection()

    @staticmethod
    def _lerp_tint_rgb(
        hue_rgb: tuple[float, float, float],
        hue_mix: float,
    ) -> tuple[float, float, float]:
        if hue_mix <= 0.0:
            return (1.0, 1.0, 1.0)
        return tuple(1.0 + (c - 1.0) * hue_mix for c in hue_rgb)

    @staticmethod
    def _layer_gl_color(
        tint_rgb: tuple[float, float, float],
        opacity: float,
    ) -> tuple[float, float, float, float]:
        """Map layer opacity to glColor4f for the layer blend.

        GL_MODULATE multiplies texture RGB by glColor RGB, so opacity is baked
        into RGB for every mode; alpha also carries it for ``multiply``.
        """
        return (
            tint_rgb[0] * opacity,
            tint_rgb[1] * opacity,
            tint_rgb[2] * opacity,
            opacity,
        )

    @staticmethod
    def _draw_textured_quad(
        texture_id: int,
        x: float,
        y: float,
        width: int,
        height: int,
        rgba: tuple[float, float, float, float],
        tex_uv: tuple[float, float, float, float] | None = None,
    ) -> None:
        if tex_uv is None:
            u0, v0, u1, v1 = 0.0, 0.0, 1.0, 1.0
        else:
            u0, v0, u1, v1 = tex_uv
        glBindTexture(GL_TEXTURE_2D, texture_id)
        glColor4f(*rgba)
        glBegin(GL_QUADS)
        # Flip V: OpenGL textures are bottom-origin; ortho uses top-left origin.
        glTexCoord2f(u0, 1.0 - v0)
        glVertex2f(x, y)
        glTexCoord2f(u1, 1.0 - v0)
        glVertex2f(x + float(width), y)
        glTexCoord2f(u1, 1.0 - v1)
        glVertex2f(x + float(width), y + float(height))
        glTexCoord2f(u0, 1.0 - v1)
        glVertex2f(x, y + float(height))
        glEnd()
        glBindTexture(GL_TEXTURE_2D, 0)

    @staticmethod
    def _draw_soft_box(
        texture_id: int | None,
        box: PixelBox,
        softness_px: float,
        rgba: tuple[float, float, float, float],
        edge_rgba: tuple[float, float, float, float],
    ) -> None:
        """Draw *box* in *rgba*, blending to *edge_rgba* at its edges.

        Four trapezoids around an inner rectangle: the colour in each is linear
        in the distance to its own edge, so the fade follows the nearest edge.
        Without a texture the box is plain colour.
        """
        x0, y0 = float(box.x), float(box.y)
        x1, y1 = x0 + box.width, y0 + box.height
        s = softness_px
        outer = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
        inner = ((x0 + s, y0 + s), (x1 - s, y0 + s), (x1 - s, y1 - s), (x0 + s, y1 - s))

        def vertex(point: tuple[float, float], colour: tuple[float, ...]) -> None:
            px, py = point
            glColor4f(*colour)
            # Flip V, as in _draw_textured_quad.
            glTexCoord2f((px - x0) / box.width, 1.0 - (py - y0) / box.height)
            glVertex2f(px, py)

        if texture_id is None:
            glDisable(GL_TEXTURE_2D)
        else:
            glBindTexture(GL_TEXTURE_2D, texture_id)
        glBegin(GL_QUADS)
        for point in inner:
            vertex(point, rgba)
        for i in range(4):
            j = (i + 1) % 4
            vertex(outer[i], edge_rgba)
            vertex(outer[j], edge_rgba)
            vertex(inner[j], rgba)
            vertex(inner[i], rgba)
        glEnd()
        if texture_id is None:
            glEnable(GL_TEXTURE_2D)
        else:
            glBindTexture(GL_TEXTURE_2D, 0)

    @staticmethod
    def _draw_solid_quad(
        x: float,
        y: float,
        width: int,
        height: int,
        rgba: tuple[float, float, float, float],
    ) -> None:
        glDisable(GL_TEXTURE_2D)
        glColor4f(*rgba)
        glBegin(GL_QUADS)
        glVertex2f(x, y)
        glVertex2f(x + float(width), y)
        glVertex2f(x + float(width), y + float(height))
        glVertex2f(x, y + float(height))
        glEnd()
        glEnable(GL_TEXTURE_2D)

    @staticmethod
    def _gl_int(param: int) -> int:
        value = glGetIntegerv(param)
        try:
            return int(value[0])
        except (TypeError, IndexError):
            return int(value)

    @classmethod
    def _push_blend_state(cls) -> tuple[bool, int, int, int]:
        enabled = bool(glIsEnabled(GL_BLEND))
        return (
            enabled,
            cls._gl_int(GL_BLEND_SRC_ALPHA),
            cls._gl_int(GL_BLEND_DST_ALPHA),
            cls._gl_int(GL_BLEND_EQUATION_RGB),
        )

    @staticmethod
    def _pop_blend_state(enabled: bool, src: int, dst: int, equation: int) -> None:
        if enabled:
            glEnable(GL_BLEND)
        else:
            glDisable(GL_BLEND)
        glBlendEquation(equation)
        glBlendFunc(src, dst)

    def draw_layer(
        self, layer: LayerFbo, shader_blend: LayerShaderBlend | None = None
    ) -> None:
        """Stack *layer* onto the content FBO, then its beat flash.

        Both are drawn only inside the layer's box, and fade at its soft edges.

        A shader blend mode goes through *shader_blend* (a pass that writes the
        content texture); without one it draws as screen.
        """
        if not layer.enabled:
            return
        if layer.opacity <= 0.0 and layer.flash_alpha < LAYER_FLASH_MIN_ALPHA:
            return
        self._ensure_init()
        if layer.placement is None:
            box = PixelBox(0, 0, self.content_width, self.content_height)
            softness_px = 0.0
        else:
            box = box_pixels(layer.placement, self.content_width, self.content_height)
            softness_px = edge_softness_pixels(
                layer.edge_softness, box.width, box.height
            )
        if (
            layer.opacity > 0.0
            and shader_blend is not None
            and is_shader_blend(layer.blend_mode)
        ):
            tint_rgb = self._lerp_tint_rgb(layer.hue_rgb, layer.hue_mix)
            r, g, b, _ = self._layer_gl_color(tint_rgb, layer.opacity)
            shader_blend.apply_shader_blend(
                layer.blend_mode,
                self._content_texture_id,
                self.content_width,
                self.content_height,
                layer.texture_id,
                layer.width,
                layer.height,
                rgb_scale=(r, g, b),
                box=box,
                edge_softness_px=softness_px,
            )
            self._bind_content_fbo()
        elif layer.opacity > 0.0:
            self._bind_content_fbo()
            glEnable(GL_BLEND)
            apply_layer_blend_mode(layer.blend_mode)
            tint_rgb = self._lerp_tint_rgb(layer.hue_rgb, layer.hue_mix)
            rgba = self._layer_gl_color(tint_rgb, layer.opacity)
            with opacity_as_alpha(layer.blend_mode == "solid" and not layer.has_alpha):
                if softness_px > 0.0:
                    self._draw_soft_box(
                        layer.texture_id, box, softness_px, rgba, (0.0, 0.0, 0.0, 0.0)
                    )
                else:
                    self._draw_textured_quad(layer.texture_id, *box, rgba)
        if layer.flash_alpha >= LAYER_FLASH_MIN_ALPHA:
            self._bind_content_fbo()
            blend_enabled, blend_src, blend_dst, blend_equation = (
                self._push_blend_state()
            )
            try:
                glEnable(GL_BLEND)
                apply_flash_blend()
                rgba = (*LAYER_FLASH_RGB, layer.flash_alpha)
                if softness_px > 0.0:
                    self._draw_soft_box(
                        None, box, softness_px, rgba, (*LAYER_FLASH_RGB, 0.0)
                    )
                else:
                    self._draw_solid_quad(*box, rgba)
            finally:
                self._pop_blend_state(
                    blend_enabled, blend_src, blend_dst, blend_equation
                )
                glColor4f(1.0, 1.0, 1.0, 1.0)

    def composite(self, request: LayerCompositeRequest) -> None:
        """Clear to background and stack ``request.layers`` (z-order, top first)."""
        self._ensure_init()
        if request.color_format is not self._color_format:
            self.set_color_format(request.color_format)
        self._bind_content_fbo()
        glClearColor(*self.bg)
        glClear(GL_COLOR_BUFFER_BIT)
        self.draw_layers(request.layers, request.shader_blend)

    def draw_layers(
        self, layers: Sequence[LayerFbo], shader_blend: LayerShaderBlend | None = None
    ) -> None:
        """Stack *layers* (z-order, top first) over what the content FBO holds."""
        for layer in reversed(layers):
            self.draw_layer(layer, shader_blend)

    def apply_frame_fade(self, alpha: float) -> None:
        """Multiply content-target RGB by *alpha* (render fade in/out)."""
        if alpha >= 1.0:
            return
        self._ensure_init()
        self._bind_content_fbo()
        if alpha <= 0.0:
            glClearColor(0.0, 0.0, 0.0, 1.0)
            glClear(GL_COLOR_BUFFER_BIT)
            return
        blend_enabled, blend_src, blend_dst, blend_equation = self._push_blend_state()
        try:
            glEnable(GL_BLEND)
            glBlendEquation(GL_FUNC_ADD)
            glBlendFunc(GL_ZERO, GL_SRC_COLOR)
            self._draw_solid_quad(
                0.0,
                0.0,
                self.content_width,
                self.content_height,
                (alpha, alpha, alpha, 1.0),
            )
        finally:
            self._pop_blend_state(blend_enabled, blend_src, blend_dst, blend_equation)
            glColor4f(1.0, 1.0, 1.0, 1.0)

    def set_present_rect(self, rect: tuple[int, int, int, int] | None) -> None:
        """Confine the content blit to *rect*, or the full display when None.

        Offline render leaves this unset so ``read_rgba_frame`` stays full-frame.
        """
        self._present_rect = rect

    def present_content(self) -> None:
        """Clear to the shell background and blit the content texture.

        With no present rect, stretch to the full display. With a rect,
        aspect-fit the content inside that rect.
        """
        self._ensure_init()
        self._bind_default_framebuffer()
        glDisable(GL_BLEND)
        red, green, blue = palette().background
        glClearColor(red / 255.0, green / 255.0, blue / 255.0, 1.0)
        glClear(GL_COLOR_BUFFER_BIT)
        dest = present_dest_rect(
            self._present_rect,
            self.display_width,
            self.display_height,
            self.content_width,
            self.content_height,
        )
        if dest is not None:
            x, y, width, height = dest
            self._draw_textured_quad(
                self._content_texture_id,
                x,
                y,
                width,
                height,
                (1.0, 1.0, 1.0, 1.0),
            )
        glEnable(GL_BLEND)

    def draw_layer_to_display(self, layer: LayerFbo, opacity: float) -> None:
        """Blend *layer* over the whole default framebuffer at *opacity*.

        Does not clear: the caller has already painted what it draws over.
        """
        if opacity <= 0.0:
            return
        self._ensure_init()
        self._bind_default_framebuffer()
        glEnable(GL_BLEND)
        self._apply_src_alpha_blend()
        self._draw_textured_quad(
            layer.texture_id,
            0.0,
            0.0,
            self.display_width,
            self.display_height,
            (1.0, 1.0, 1.0, min(1.0, opacity)),
        )
        glColor4f(1.0, 1.0, 1.0, 1.0)

    def read_rgba_frame(self) -> bytes:
        """Read RGBA pixels from the default framebuffer for ffmpeg rawvideo."""
        self._ensure_init()
        width = self.display_width
        height = self.display_height
        raw = glReadPixels(0, 0, width, height, GL_RGBA, GL_UNSIGNED_BYTE)
        row_stride = width * 4
        rows = [
            raw[row * row_stride : (row + 1) * row_stride] for row in range(height)
        ]
        return b"".join(reversed(rows))

    def read_content_rgba(self) -> tuple[bytes, int, int]:
        """Read the composited content FBO, top row first, with its size."""
        self._ensure_init()
        width = self.content_width
        height = self.content_height
        self._bind_content_fbo()
        try:
            raw = glReadPixels(0, 0, width, height, GL_RGBA, GL_UNSIGNED_BYTE)
        finally:
            glBindFramebuffer(GL_FRAMEBUFFER, 0)
        row_stride = width * 4
        rows = [
            raw[row * row_stride : (row + 1) * row_stride] for row in range(height)
        ]
        return b"".join(reversed(rows)), width, height

    def read_content_rgba16(self) -> bytes:
        """Read the content FBO as 16-bit RGBA, top row first, for ffmpeg.

        Little-endian ``rgba64le`` rawvideo, for the 10-bit render formats.
        The text layers are already composited into the content FBO.
        GL clamps the 16-bit float buffer to 0..1 as it normalises.
        """
        self._ensure_init()
        width = self.content_width
        height = self.content_height
        self._bind_content_fbo()
        try:
            raw = glReadPixels(0, 0, width, height, GL_RGBA, GL_UNSIGNED_SHORT)
        finally:
            glBindFramebuffer(GL_FRAMEBUFFER, 0)
        # PyOpenGL hands back an array for non-byte types; either way the
        # memory is GL's rows, bottom first.
        if isinstance(raw, (bytes, bytearray)):
            pixels = numpy.frombuffer(raw, dtype=numpy.uint16)
        else:
            pixels = numpy.ascontiguousarray(raw, dtype=numpy.uint16)
        rows = pixels.reshape(height, width * 4)[::-1]
        return rows.astype("<u2", copy=False).tobytes()

    def _overlay_slot_state(self, slot: OverlayTextureSlot) -> _OverlaySlotState:
        state = self._overlay_slots.get(slot)
        if state is None:
            state = _OverlaySlotState()
            self._overlay_slots[slot] = state
        return state

    def _destroy_overlay_slot(self, slot: OverlayTextureSlot) -> None:
        state = self._overlay_slots.pop(slot, None)
        if state is None or not state.texture_id:
            return
        glDeleteTextures(1, [state.texture_id])

    def overlay_texture_capacity(self, slot: OverlayTextureSlot) -> tuple[int, int]:
        """Current GL texture size for *slot* (0, 0) when not allocated yet."""
        self._ensure_init()
        state = self._overlay_slot_state(slot)
        return (state.capacity_w, state.capacity_h)

    def ensure_overlay_texture(
        self,
        slot: OverlayTextureSlot,
        capacity_w: int,
        capacity_h: int,
    ) -> int:
        """Allocate or grow a slot texture; capacity never shrinks until destroy()."""
        self._ensure_init()
        state = self._overlay_slot_state(slot)
        if (
            state.texture_id
            and state.capacity_w >= capacity_w
            and state.capacity_h >= capacity_h
        ):
            return state.texture_id

        if state.texture_id:
            glDeleteTextures(1, [state.texture_id])
            state.texture_id = 0
            self._texture_realloc_count += 1

        texture_id = _gl_name(glGenTextures)
        glBindTexture(GL_TEXTURE_2D, texture_id)
        glTexImage2D(
            GL_TEXTURE_2D,
            0,
            GL_RGBA8,
            capacity_w,
            capacity_h,
            0,
            GL_RGBA,
            GL_UNSIGNED_BYTE,
            None,
        )
        self._configure_texture_params()
        glBindTexture(GL_TEXTURE_2D, 0)
        state.texture_id = texture_id
        state.capacity_w = capacity_w
        state.capacity_h = capacity_h
        return texture_id

    def consume_texture_reallocs(self) -> int:
        """Return overlay texture realloc count since last consume and reset."""
        count = self._texture_realloc_count
        self._texture_realloc_count = 0
        return count

    def _upload_overlay_subimage(
        self,
        texture_id: int,
        dest_x: int,
        dest_y: int,
        active_w: int,
        active_h: int,
        data: bytes,
        capacity_h: int,
    ) -> None:
        gl_y = _overlay_subimage_y(dest_y, active_h, capacity_h)
        glBindTexture(GL_TEXTURE_2D, texture_id)
        glTexSubImage2D(
            GL_TEXTURE_2D,
            0,
            dest_x,
            gl_y,
            active_w,
            active_h,
            GL_RGBA,
            GL_UNSIGNED_BYTE,
            data,
        )
        glBindTexture(GL_TEXTURE_2D, 0)

    def upload_overlay_region(
        self,
        slot: OverlayTextureSlot,
        surface: pygame.Surface,
        dest_x: int = 0,
        dest_y: int = 0,
        active_w: int | None = None,
        active_h: int | None = None,
    ) -> int:
        """Upload a pygame surface region into a stable slot texture."""
        self._ensure_init()
        if not surface.get_flags() & pygame.SRCALPHA:
            surface = surface.convert_alpha()
        surf_w, surf_h = surface.get_size()
        upload_w = surf_w if active_w is None else active_w
        upload_h = surf_h if active_h is None else active_h
        if upload_w < surf_w or upload_h < surf_h:
            surface = surface.subsurface((0, 0, upload_w, upload_h))
            surf_w, surf_h = upload_w, upload_h
        needed_w = dest_x + upload_w
        needed_h = dest_y + upload_h
        texture_id = self.ensure_overlay_texture(slot, needed_w, needed_h)
        state = self._overlay_slot_state(slot)
        data = _overlay_surface_rgba(surface)
        self._upload_overlay_subimage(
            texture_id,
            dest_x,
            dest_y,
            upload_w,
            upload_h,
            data,
            state.capacity_h,
        )
        return texture_id

    def upload_overlay_texture(self, surface: pygame.Surface) -> int:
        """Upload a pygame SRCALPHA surface as a GL texture (Y-flipped for GL)."""
        self._ensure_init()
        if not surface.get_flags() & pygame.SRCALPHA:
            surface = surface.convert_alpha()
        width, height = surface.get_size()
        data = _overlay_surface_rgba(surface)
        slot = OverlayTextureSlot.FULL_VIEWPORT
        state = self._overlay_slot_state(slot)

        if (
            state.texture_id
            and state.capacity_w == width
            and state.capacity_h == height
        ):
            self._upload_overlay_subimage(
                state.texture_id, 0, 0, width, height, data, height
            )
            return state.texture_id

        self._destroy_overlay_slot(slot)
        texture_id = self.ensure_overlay_texture(slot, width, height)
        self._upload_overlay_subimage(
            texture_id, 0, 0, width, height, data, height
        )
        return texture_id

    def _draw_overlay_quad(
        self,
        texture_id: int,
        x: int,
        y: int,
        width: int,
        height: int,
        alpha: float,
        tex_uv: tuple[float, float, float, float] | None = None,
    ) -> None:
        blend_enabled, blend_src, blend_dst, blend_equation = self._push_blend_state()
        try:
            glEnable(GL_BLEND)
            self._apply_src_alpha_blend()
            self._draw_textured_quad(
                texture_id,
                float(x),
                float(y),
                width,
                height,
                (1.0, 1.0, 1.0, alpha),
                tex_uv,
            )
        finally:
            self._pop_blend_state(blend_enabled, blend_src, blend_dst, blend_equation)
            glColor4f(1.0, 1.0, 1.0, 1.0)

    def draw_content_overlay(
        self,
        texture_id: int,
        x: int,
        y: int,
        width: int,
        height: int,
        alpha: float = 1.0,
    ) -> None:
        """Draw *texture_id* onto the content FBO with SRCALPHA blending."""
        self._ensure_init()
        self._bind_content_fbo()
        self._draw_overlay_quad(texture_id, x, y, width, height, alpha)

    def draw_overlay(
        self,
        texture_id: int,
        x: int,
        y: int,
        width: int,
        height: int,
        alpha: float = 1.0,
        tex_uv: tuple[float, float, float, float] | None = None,
    ) -> None:
        """Draw *texture_id* onto the display framebuffer with SRCALPHA blending."""
        self._ensure_init()
        self._bind_default_framebuffer()
        self._draw_overlay_quad(texture_id, x, y, width, height, alpha, tex_uv)

    def destroy(self) -> None:
        for layer in self._layers:
            layer.destroy()
        self._layers.clear()
        for name in list(getattr(self, "_rolloff_sources", {})):
            self._destroy_rolloff_source(name)
        for name in list(getattr(self, "_chroma_sources", {})):
            self._destroy_chroma_source(name)
        for name in list(getattr(self, "_colour_sources", {})):
            self._destroy_colour_source(name)
        self._destroy_content_fbo()
        for slot in list(self._overlay_slots):
            self._destroy_overlay_slot(slot)
        self._initialized = False

    def __enter__(self) -> GlCompositor:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.destroy()
