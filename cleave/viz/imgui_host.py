"""ImGui context, font, renderer, and raw mouse queue for the live window.

The shell decides which events reach this host. Keyboard stays in
``input_dispatch``.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import Any

import pygame
from OpenGL.GL import (
    GL_ARRAY_BUFFER,
    GL_ARRAY_BUFFER_BINDING,
    GL_BACK,
    GL_CULL_FACE,
    GL_CURRENT_PROGRAM,
    GL_FRONT,
    GL_POLYGON_MODE,
    glBindBuffer,
    glDisable,
    glEnable,
    glGetIntegerv,
    glIsEnabled,
    glPolygonMode,
    glUseProgram,
)
from imgui_bundle import imgui
from imgui_bundle.python_backends.opengl_backend_programmable import (
    ProgrammablePipelineRenderer,
)

from cleave.gl_state import restore_gl_state, save_gl_state
from cleave.viz.brand import enable_logo_textures, release_logo_textures
from cleave.viz.imgui_theme import (
    apply_imgui_style_scale,
    apply_imgui_theme,
    set_heading_font,
)
from cleave.viz.overlay_primitives import overlay_font_path
from cleave.viz.navigator import TWISTY_EXPANDED
from cleave.viz.pointer_cursor import PointerCursors, requested_pointer
from cleave.viz.theme import (
    shell_scale,
    tuning_ui_metrics,
    ui_scale_generation,
)

RENDERER_CLASS = ProgrammablePipelineRenderer

PLAY_GLYPH = "\u25b6"
PAUSE_GLYPH = "\u275a\u275a"

_IMGUI_BUTTON = {1: 0, 2: 2, 3: 1}
_GL_LIBS: list[Any] = []
_ContextGetter = Callable[[], int | None]


class _HeadlessRenderer:
    """No GL device objects. Used only when ``create`` has no current context.

    Claims ``RendererHasTextures`` like the GL renderer, so ImGui builds font
    glyphs on demand, then accepts each texture request without uploading it.
    """

    def __init__(self) -> None:
        io = imgui.get_io()
        io.backend_flags = int(io.backend_flags) | int(
            imgui.BackendFlags_.renderer_has_textures
        )

    def shutdown(self) -> None:
        io = imgui.get_io()
        io.backend_flags = int(io.backend_flags) & ~int(
            imgui.BackendFlags_.renderer_has_textures
        )

    def render(self, _draw_data: Any) -> None:
        status = imgui.ImTextureStatus
        for tex in imgui.get_platform_io().textures:
            if tex.status == status.want_create:
                tex.set_tex_id(1)
                tex.status = status.ok
            elif tex.status == status.want_updates:
                tex.status = status.ok
            elif tex.status == status.want_destroy:
                tex.set_tex_id(0)
                tex.status = status.destroyed


def mouse_button(event: pygame.event.Event) -> int | None:
    """ImGui button index for a pygame mouse button event, or None."""
    return _IMGUI_BUTTON.get(getattr(event, "button", 0))


def _context_pointer(getter: _ContextGetter) -> int:
    try:
        handle = getter()
    except Exception:
        return 0
    if not handle:
        return 0
    return int(handle)


def _dlopen_mode(*, resident_only: bool) -> int | None:
    lazy = getattr(os, "RTLD_LAZY", None)
    if resident_only:
        noload = getattr(os, "RTLD_NOLOAD", None)
        if lazy is None or noload is None:
            return None
        return lazy | noload
    glob = getattr(os, "RTLD_GLOBAL", None)
    if glob is None:
        return None
    if lazy is None:
        return glob
    return lazy | glob


def _open_gl_lib(name: str, *, resident_only: bool) -> Any | None:
    import ctypes

    mode = _dlopen_mode(resident_only=resident_only)
    if mode is None:
        return None
    try:
        return ctypes.CDLL(name, mode=mode)
    except OSError:
        return None


def _live_getter(
    names: tuple[str, ...], symbol: str, *, resident_only: bool
) -> _ContextGetter | None:
    """Load *symbol* and return it only when it reports a current context."""
    import ctypes

    for name in names:
        lib = _open_gl_lib(name, resident_only=resident_only)
        if lib is None:
            continue
        fn = getattr(lib, symbol, None)
        if fn is None:
            continue
        fn.restype = ctypes.c_void_p
        fn.argtypes = ()
        _GL_LIBS.append(lib)
        if _context_pointer(fn):
            return fn
    return None


def _native_context_getter() -> _ContextGetter | None:
    """``glXGetCurrentContext`` or ``eglGetCurrentContext``, whichever is current.

    ``WAYLAND_DISPLAY`` makes PyOpenGL install ``EGLPlatform``, whose
    ``GetCurrentContext`` is ``eglGetCurrentContext`` and stays null for the
    GLX context pygame already made current. moderngl shares that context but
    does not expose the native pointer. Already-resident libraries are tried
    first so a second ``libGL`` does not hide pygame's context.
    """
    probes = (
        (("libGLX.so.0", "libGL.so.1"), "glXGetCurrentContext"),
        (("libEGL.so.1",), "eglGetCurrentContext"),
    )
    for resident_only in (True, False):
        for names, symbol in probes:
            getter = _live_getter(names, symbol, resident_only=resident_only)
            if getter is not None:
                return getter
    return None


def _install_pyopengl_context(getter: _ContextGetter) -> None:
    """Point PyOpenGL's context lookup at *getter*. OpenGL is already imported."""
    import OpenGL.platform as gl_platform

    gl_platform.GetCurrentContext = getter
    gl_platform.CurrentContextIsValid = getter
    plat = gl_platform.PLATFORM
    if plat is None:
        return
    plat.GetCurrentContext = getter
    plat.CurrentContextIsValid = getter


def _gl_context_current() -> bool:
    """True when PyOpenGL's ``GetCurrentContext`` sees the current context.

    ``glGetString`` is not enough: it skips ``contextdata.getContext``, and
    ``glVertexAttribPointer`` does not.
    """
    import OpenGL.platform as gl_platform

    if _context_pointer(gl_platform.GetCurrentContext):
        return True
    getter = _native_context_getter()
    if getter is None:
        return False
    _install_pyopengl_context(getter)
    return bool(_context_pointer(gl_platform.GetCurrentContext))


def _select_renderer_class() -> type[ProgrammablePipelineRenderer] | type[_HeadlessRenderer]:
    if _gl_context_current():
        return RENDERER_CLASS
    return _HeadlessRenderer


def _merge_icon_font(fonts: Any, size_pixels: float) -> None:
    """Merge Material Icons into the font just added.

    Glyphs rasterize on first use, so only the icons the shell draws reach the
    atlas. The text font is the first source, so it wins for any shared code point.
    """
    from cleave.viz.material_icons import font_path

    config = imgui.ImFontConfig()
    config.merge_mode = True
    config.pixel_snap_h = True
    fonts.add_font_from_file_ttf(str(font_path()), size_pixels, config)


def _shell_font_size() -> float:
    return float(tuning_ui_metrics().font_size)


def _load_shell_fonts() -> None:
    """Replace the atlas fonts with the shell font, its bold heading face, and
    merged icons in each.

    Dear ImGui 1.92 loads glyphs on demand at any size, so the ellipsis,
    disclosure triangles, transport marks, and menu check need no glyph ranges.
    """
    io = imgui.get_io()
    io.fonts.clear()
    font_size = _shell_font_size()
    font = io.fonts.add_font_from_file_ttf(str(overlay_font_path()), font_size)
    io.font_default = font
    _merge_icon_font(io.fonts, font_size)
    heading = io.fonts.add_font_from_file_ttf(str(overlay_font_path(bold=True)), font_size)
    _merge_icon_font(io.fonts, font_size)
    set_heading_font(heading)
    _apply_shell_font_size()


def _apply_shell_font_size() -> None:
    """Size every chrome font from the live UI scale."""
    imgui.get_style().font_size_base = _shell_font_size()


def _keep_keyboard_nav_off() -> None:
    nav = int(imgui.ConfigFlags_.nav_enable_keyboard)
    io = imgui.get_io()
    io.config_flags = int(io.config_flags) & ~nav


def _gl_int(param: int) -> int:
    value = glGetIntegerv(param)
    try:
        return int(value[0])
    except (TypeError, IndexError):
        return int(value)


class _ExtraGlState:
    __slots__ = ("program", "array_buffer", "cull", "polygon_front", "polygon_back")

    def __init__(self) -> None:
        self.program = _gl_int(GL_CURRENT_PROGRAM)
        self.array_buffer = _gl_int(GL_ARRAY_BUFFER_BINDING)
        self.cull = bool(glIsEnabled(GL_CULL_FACE))
        polygon = glGetIntegerv(GL_POLYGON_MODE)
        try:
            self.polygon_front = int(polygon[0])
            self.polygon_back = int(polygon[1])
        except (TypeError, IndexError):
            self.polygon_front = int(polygon)
            self.polygon_back = self.polygon_front

    def restore(self) -> None:
        glUseProgram(self.program)
        glBindBuffer(GL_ARRAY_BUFFER, self.array_buffer)
        if self.cull:
            glEnable(GL_CULL_FACE)
        else:
            glDisable(GL_CULL_FACE)
        glPolygonMode(GL_FRONT, self.polygon_front)
        glPolygonMode(GL_BACK, self.polygon_back)


class ImGuiHost:
    """One ImGui context, font atlas, and renderer for the editor window."""

    def __init__(
        self,
        context: Any,
        renderer: Any,
        display_size: tuple[int, int],
    ) -> None:
        self._context = context
        self.renderer = renderer
        self.display_size = display_size
        self._mouse_pos: tuple[float, float] | None = None
        self._buttons: list[tuple[int, bool]] = []
        self._held: set[int] = set()
        self._wheel_x = 0.0
        self._wheel_y = 0.0
        # Font and style match this UI scale generation.
        self._ui_scale_generation = ui_scale_generation()
        self.pointer = PointerCursors()

    @classmethod
    def create(cls) -> ImGuiHost:
        """Build the context, font, theme, and renderer. Call with the live GL window."""
        context = imgui.create_context()
        try:
            io = imgui.get_io()
            _keep_keyboard_nav_off()
            io.set_ini_filename(os.devnull)
            _load_shell_fonts()
            apply_imgui_style_scale(shell_scale())
            apply_imgui_theme()
            renderer_class = _select_renderer_class()
            renderer = renderer_class()
            enable_logo_textures(renderer_class is RENDERER_CLASS)
        except Exception:
            imgui.destroy_context(context)
            raise
        surface = pygame.display.get_surface()
        if surface is None:
            display_size = (1, 1)
        else:
            display_size = surface.get_size()
        return cls(context, renderer, display_size)

    def set_display_size(self, width: int, height: int) -> None:
        """Track the window size; the window owns it and pushes every change."""
        self.display_size = (int(width), int(height))

    def apply_ui_scale(self) -> None:
        """Resize the shell font and style sizes to the live UI scale.

        Call between frames only. Glyphs at the new size rasterize on demand.
        """
        _apply_shell_font_size()
        apply_imgui_style_scale(shell_scale())
        self._ui_scale_generation = ui_scale_generation()

    @property
    def mouse_pos(self) -> tuple[float, float] | None:
        return self._mouse_pos

    @property
    def queued_buttons(self) -> list[tuple[int, bool]]:
        """Button events waiting for the next frame, as ``(imgui_button, down)``."""
        return list(self._buttons)

    def button_held(self, button: int) -> bool:
        return button in self._held

    def press_button(self, button: int) -> None:
        self._held.add(button)

    def release_button(self, button: int) -> None:
        self._held.discard(button)

    def process_mouse_event(self, event: pygame.event.Event) -> None:
        """Record position, a button edge, or wheel. No shell policy."""
        if event.type == pygame.MOUSEMOTION:
            self._mouse_pos = (float(event.pos[0]), float(event.pos[1]))
            return
        if event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
            button = mouse_button(event)
            if button is None:
                return
            down = event.type == pygame.MOUSEBUTTONDOWN
            self._buttons.append((button, down))
            return
        if event.type == pygame.MOUSEWHEEL:
            self._wheel_x += float(event.x)
            self._wheel_y += float(event.y)

    def begin_frame(self, dt: float) -> None:
        if self._ui_scale_generation != ui_scale_generation():
            self.apply_ui_scale()
        self._submit_input(dt)
        _keep_keyboard_nav_off()
        apply_imgui_theme()
        imgui.new_frame()

    def end_frame(self) -> None:
        imgui.render()
        self.pointer.apply(requested_pointer())
        self._render_draw_data()

    def release_pointer(self) -> None:
        """Drop queued input and release every button on the next frame.

        Call when a new screen takes over the host. A screen that opens on a
        press (the picker's double-click) leaves its release to a loop that
        does not feed ImGui, so ImGui would still hold the button and drop the
        next press as a repeat. ImGui ignores a release of a button it does
        not hold.
        """
        self._buttons = [(button, False) for button in sorted(_IMGUI_BUTTON.values())]
        self._held.clear()
        self._wheel_x = 0.0
        self._wheel_y = 0.0

    def destroy(self) -> None:
        release_logo_textures()
        renderer = self.renderer
        self.renderer = None
        if renderer is not None:
            renderer.shutdown()
        context = self._context
        self._context = None
        if context is not None:
            imgui.destroy_context(context)

    def _submit_input(self, dt: float) -> None:
        io = imgui.get_io()
        width, height = self.display_size
        io.display_size = imgui.ImVec2(float(width), float(height))
        io.display_framebuffer_scale = imgui.ImVec2(1.0, 1.0)
        io.delta_time = dt if dt > 0.0 else 1.0 / 60.0
        mouse_x, mouse_y = self._mouse_xy()
        io.add_mouse_pos_event(mouse_x, mouse_y)
        for button, down in self._buttons:
            io.add_mouse_button_event(button, down)
        self._buttons.clear()
        if self._wheel_x or self._wheel_y:
            io.add_mouse_wheel_event(self._wheel_x, self._wheel_y)
            self._wheel_x = 0.0
            self._wheel_y = 0.0

    def _mouse_xy(self) -> tuple[float, float]:
        if self._mouse_pos is not None:
            return self._mouse_pos
        pos = pygame.mouse.get_pos()
        return (float(pos[0]), float(pos[1]))

    def _render_draw_data(self) -> None:
        renderer = self.renderer
        if renderer is None:
            return
        if not isinstance(renderer, ProgrammablePipelineRenderer):
            renderer.render(imgui.get_draw_data())
            return
        saved = save_gl_state()
        extra = _ExtraGlState()
        try:
            renderer.render(imgui.get_draw_data())
        finally:
            restore_gl_state(saved)
            extra.restore()
