"""The pre-project window, its splash, and its progress dialog.

``LoadingWindow`` is the pre-project pygame/GL handle: open the window,
play the projectM backdrop behind everything it draws
(:mod:`cleave.viz.launch_backdrop`), show the splash (:func:`show_splash`), show each phase as a progress dialog
(the same panel the editor uses, under the full logo), then hand the same
display to ``continue_launch``. A job that reports a fraction gets a bar; a
named wait has none.
"""

from __future__ import annotations

import functools
import os
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

import pygame
from OpenGL.GL import (
    GL_COLOR_BUFFER_BIT,
    GL_FRAMEBUFFER,
    glBindFramebuffer,
    glClear,
    glClearColor,
    glViewport,
)

from cleave.config_schema.editor import SplashPreset
from cleave.config_schema.project_resolution import (
    DEFAULT_RESOLUTION_HEIGHT,
    DEFAULT_RESOLUTION_WIDTH,
)
from cleave.config_schema.window import (
    ASSUMED_TITLE_BAR_PX,
    DesktopRect,
    WindowGeometry,
    centred_window_position,
    first_launch_geometry,
    fit_window_to_desktop,
    usable_desktop_area,
    window_minimum_size,
)
from cleave.gl_color_format import RGBA8
from cleave.gl_compositor import GlCompositor
from cleave.paths import themes_dir
from cleave.simulated_screen import (
    ScreenSize,
    note_launched_simulated_screen,
    requested_simulated_screen,
    simulated_display_area,
)
from cleave.viz.launch_backdrop import LaunchBackdrop
from cleave.viz.theme import (
    palette,
    palette_for_theme,
    set_palette,
    set_ui_scale_percent,
    ui_scale_percent,
)
from cleave.viz import sdl_window
from cleave.viz.user_themes import install_user_themes

if TYPE_CHECKING:
    from imgui_bundle import imgui

    from cleave.viz.imgui_host import ImGuiHost


@functools.cache
def _imgui():
    from imgui_bundle import imgui as imgui_mod

    return imgui_mod


@functools.cache
def _scrim_flags() -> int:
    imgui = _imgui()
    return (
        int(imgui.WindowFlags_.no_title_bar)
        | int(imgui.WindowFlags_.no_resize)
        | int(imgui.WindowFlags_.no_move)
        | int(imgui.WindowFlags_.no_saved_settings)
        | int(imgui.WindowFlags_.no_focus_on_appearing)
        | int(imgui.WindowFlags_.no_nav)
        | int(imgui.WindowFlags_.no_bring_to_front_on_focus)
        | int(imgui.WindowFlags_.no_scrollbar)
        | int(imgui.WindowFlags_.no_scroll_with_mouse)
    )


_SCRIM_WINDOW = "##loading-scrim"


def _style_color(slot: imgui.Col_) -> imgui.ImVec4:
    imgui = _imgui()
    color = imgui.get_style().color_(slot)
    return imgui.ImVec4(color.x, color.y, color.z, color.w)


def _raise_window(name: str) -> None:
    imgui = _imgui()
    imgui.internal.bring_window_to_display_front(
        imgui.internal.find_window_by_name(name)
    )


def _draw_scrim() -> None:
    imgui = _imgui()
    display = imgui.get_io().display_size
    imgui.set_next_window_pos(imgui.ImVec2(0.0, 0.0), imgui.Cond_.always)
    imgui.set_next_window_size(
        imgui.ImVec2(display.x, display.y), imgui.Cond_.always
    )
    imgui.push_style_color(
        imgui.Col_.window_bg,
        _style_color(imgui.Col_.modal_window_dim_bg),
    )
    imgui.push_style_var(imgui.StyleVar_.window_border_size, 0.0)
    try:
        imgui.begin(_SCRIM_WINDOW, None, _scrim_flags())
        try:
            _raise_window(_SCRIM_WINDOW)
        finally:
            imgui.end()
    finally:
        imgui.pop_style_var()
        imgui.pop_style_color()


def _clear_display(width: int, height: int) -> None:
    glBindFramebuffer(GL_FRAMEBUFFER, 0)
    glViewport(0, 0, width, height)
    red, green, blue = palette().background
    glClearColor(red / 255.0, green / 255.0, blue / 255.0, 1.0)
    glClear(GL_COLOR_BUFFER_BIT)


def present_frame(
    window: LoadingWindow,
    draw: Callable[[], None],
    *,
    scrim: bool = False,
    dt: float = 1.0 / 60.0,
) -> None:
    """Clear the framebuffer, play the backdrop, run one ImGui frame, and flip.

    ``draw`` runs inside the frame, after the scrim when ``scrim`` is set.
    No ImGui host skips the clear, the frame, and the callback.
    """
    window.apply_pending_resize()
    host = window.imgui
    if host is None:
        return
    # The backdrop renders before the clear, which wipes what projectM drew
    # onto the window outside its own framebuffer.
    if window.backdrop is not None:
        window.backdrop.render(
            window.compositor, window.display_width, window.display_height
        )
    _clear_display(window.display_width, window.display_height)
    if window.backdrop is not None:
        window.backdrop.blend(window.compositor)
    fade_in = 1.0
    host.begin_frame(dt)
    try:
        if window.backdrop is not None:
            draw_now_playing(window.backdrop)
        outro = window.splash_outro
        if outro is not None:
            fade_in = outro.progress()
            if fade_in >= 1.0:
                window.splash_outro = None
            else:
                outro.draw(1.0 - fade_in)
        imgui = _imgui()
        if fade_in < 1.0:
            imgui.push_style_var(imgui.StyleVar_.alpha, fade_in)
        try:
            if scrim:
                _draw_scrim()
            draw()
        finally:
            if fade_in < 1.0:
                imgui.pop_style_var()
    finally:
        host.end_frame()
    pygame.display.flip()


# The now-playing label's widest share of the window.
_NOW_PLAYING_WIDTH_FRACTION = 0.5


def now_playing_label(preset: Path) -> str:
    """The backdrop preset's name as the corner label shows it."""
    return preset.stem


def draw_now_playing(backdrop: LaunchBackdrop) -> None:
    """The backdrop preset's name in the bottom right corner, faded up with it."""
    from cleave.viz.imgui_theme import rgba
    from cleave.viz.modal_surface import ImGuiTextMeasure
    from cleave.viz.text_fit import fit_text_to_width
    from cleave.viz.theme import tuning_ui_metrics

    preset = backdrop.playing
    if preset is None:
        return
    imgui = _imgui()
    display = imgui.get_io().display_size
    pad = tuning_ui_metrics().padding
    text = fit_text_to_width(
        ImGuiTextMeasure(),
        now_playing_label(preset),
        int(display.x * _NOW_PLAYING_WIDTH_FRACTION),
    )
    if not text:
        return
    size = imgui.calc_text_size(text)
    imgui.get_background_draw_list().add_text(
        imgui.ImVec2(
            float(int(display.x - size.x - pad)), float(int(display.y - size.y - pad))
        ),
        imgui.get_color_u32(rgba(palette().muted, backdrop.fade)),
        text,
    )


@dataclass(frozen=True)
class _ProgressDraw:
    title: str
    body: str | None
    fraction: float | None

    def __call__(self) -> None:
        from cleave.viz.brand import Logo
        from cleave.viz.modal import ModalKind, ModalViewState
        from cleave.viz.modal_surface import ImGuiTextMeasure, ModalSurface
        from cleave.viz.top_layer import TopLayer

        view = ModalViewState(
            kind=ModalKind.PROGRESS,
            message=self.title,
            options=(),
            focus_index=0,
            body=self.body,
            progress_fraction=(
                None if self.fraction is None else max(0.0, min(1.0, self.fraction))
            ),
            banner=Logo.FULL,
        )
        layer = TopLayer()
        layer.push(ModalSurface(view, ImGuiTextMeasure()))
        layer.draw()


_SPLASH_FADE_IN_SEC = 0.6
_SPLASH_HOLD_SEC = 4.575
SPLASH_CROSSFADE_SEC = 0.6
"""How long the splash fades out while the next screen fades in over it."""

SPLASH_SEC = _SPLASH_FADE_IN_SEC + _SPLASH_HOLD_SEC + SPLASH_CROSSFADE_SEC
"""How long the launch splash shows unless a key or click ends it."""

# Splash logo size as a fraction of the window: the smaller fit wins.
_SPLASH_WIDTH_FRACTION = 0.315
_SPLASH_HEIGHT_FRACTION = 0.28
# Splash logo centre as a fraction of the window height, a little above middle.
_SPLASH_CENTRE_Y = 0.45
_SPLASH_FPS = 60
# Splash summary and credit sizes over the shell font size.
_SPLASH_SUMMARY_SCALE = 1.76
_SPLASH_CREDIT_SCALE = 1.125


def splash_alpha(elapsed: float) -> float:
    """Opacity of the splash *elapsed* seconds in: fade in, hold, fade out."""
    fade_in = elapsed / _SPLASH_FADE_IN_SEC
    fade_out = (SPLASH_SEC - elapsed) / SPLASH_CROSSFADE_SEC
    return max(0.0, min(1.0, fade_in, fade_out))


@dataclass
class SplashOutro:
    """The splash fading out under whatever the window draws next.

    The clock starts on the first frame that draws it, so a slow next
    screen still gets the whole crossfade.
    """

    splash: Callable[[float], Callable[[], None]]
    started: float | None = None

    def progress(self) -> float:
        """0 at the first frame, 1 once the crossfade has run."""
        now = time.monotonic()
        if self.started is None:
            self.started = now
        return min(1.0, (now - self.started) / SPLASH_CROSSFADE_SEC)

    def draw(self, alpha: float) -> None:
        self.splash(alpha)()


@dataclass(frozen=True)
class _SplashDraw:
    """The full logo, then the summary, the credit, and the version under it."""

    summary: str
    credit: str
    version: str
    alpha: float

    def __call__(self) -> None:
        from cleave.viz.brand import Logo, draw_logo, logo_size

        imgui = _imgui()
        display = imgui.get_io().display_size
        width, height = logo_size(
            Logo.FULL,
            display.y * _SPLASH_HEIGHT_FRACTION,
            display.x * _SPLASH_WIDTH_FRACTION,
        )
        x = int(display.x - width) // 2
        y = int(display.y * _SPLASH_CENTRE_Y - height / 2)
        draw = imgui.get_background_draw_list()
        draw_logo(
            draw,
            Logo.FULL,
            (x, y, width, height),
            backdrop=palette().background,
            alpha=self.alpha,
        )
        text_y = float(y + height + height // 6)
        lines = (
            (self.summary, palette().value, _SPLASH_SUMMARY_SCALE),
            (self.credit, palette().muted, _SPLASH_CREDIT_SCALE),
        )
        base = imgui.get_style().font_size_base
        for text, colour, scale in lines:
            imgui.push_font(None, base * scale)
            try:
                text_y = self._centred_line(draw, text, colour, text_y)
            finally:
                imgui.pop_font()
        text_y += imgui.get_text_line_height_with_spacing()
        self._centred_line(draw, self.version, palette().muted, text_y)

    def _centred_line(
        self, draw: imgui.ImDrawList, text: str, colour: tuple[int, int, int], y: float
    ) -> float:
        """One line centred across the window in the current font. Returns the next y."""
        from cleave.viz.imgui_theme import rgba

        imgui = _imgui()
        display = imgui.get_io().display_size
        text_w = imgui.calc_text_size(text).x
        draw.add_text(
            imgui.get_font(),
            imgui.get_font_size(),
            imgui.ImVec2(float(int((display.x - text_w) / 2)), y),
            imgui.get_color_u32(rgba(colour, self.alpha)),
            text,
        )
        return y + imgui.get_text_line_height_with_spacing()


def show_splash(window: LoadingWindow) -> None:
    """Show the full logo and version on the open window for a moment.

    The summary, credit, and version sit under the logo. It fades in and
    holds, then returns with ``window.splash_outro`` set, so the next screen
    fades in while the splash fades out under it (:data:`SPLASH_CROSSFADE_SEC`).
    A key or click ends it at once; closing the window ends it and sets
    ``quit_requested``. With ``window.hold_splash`` it holds until then,
    and Space plays another random preset behind it instead of ending it.
    """
    from cleave.about import ABOUT_SUMMARY, about_credit
    from cleave.build_version import display_version

    splash = functools.partial(
        _SplashDraw, ABOUT_SUMMARY, about_credit(), display_version()
    )
    clock = pygame.time.Clock()
    elapsed = 0.0
    hold_end = SPLASH_SEC - SPLASH_CROSSFADE_SEC
    while window.hold_splash or elapsed < hold_end:
        for event in pygame.event.get():
            window.note_event(event)
            if event.type == pygame.QUIT:
                window.quit_requested = True
                return
            if (
                window.hold_splash
                and event.type == pygame.KEYDOWN
                and event.key == pygame.K_SPACE
            ):
                if window.backdrop is not None:
                    window.backdrop.next_preset()
                continue
            if event.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
                window.clear()
                return
        dt = clock.tick(_SPLASH_FPS) / 1000.0
        elapsed = min(hold_end, elapsed + dt) if window.hold_splash else elapsed + dt
        present_frame(window, splash(splash_alpha(elapsed)), dt=dt)
    window.splash_outro = SplashOutro(splash)


_GL_DISPLAY_FLAGS = pygame.OPENGL | pygame.DOUBLEBUF | pygame.RESIZABLE
_LOADING_CAPTION = "Cleave"


def _set_gl_mode(width: int, height: int) -> None:
    try:
        pygame.display.set_mode((width, height), _GL_DISPLAY_FLAGS)
    except pygame.error as exc:
        pygame.quit()
        from cleave.viz import LaunchError

        raise LaunchError(f"failed to open OpenGL window: {exc}") from exc


@dataclass
class LoadingWindow:
    """OpenGL display and ImGui host for boot and stem-split progress."""

    compositor: GlCompositor
    display_width: int
    display_height: int
    overlay_surface: pygame.Surface
    quit_requested: bool = field(default=False)
    video_quit: bool = field(default=False)
    imgui: ImGuiHost | None = None
    # projectM behind the pre-editor screens; None draws the plain background.
    backdrop: LaunchBackdrop | None = None
    # Hold the splash until a key or click; Space plays another preset (Dev Tools).
    hold_splash: bool = False
    # The splash crossfading out under the next screen; None once it is done.
    splash_outro: SplashOutro | None = None
    # Latest size from a drag or maximise, applied once before the next draw.
    pending_size: tuple[int, int] | None = None
    # Size to reopen at: the last size while neither maximised nor fullscreen.
    restored_size: tuple[int, int] | None = None
    maximised: bool = False
    fullscreen: bool = False
    # UI scale percent the minimum window size was last set for.
    minimum_size_scale: int | None = None
    # Display size this run simulates (Settings > Dev Tools); None uses the real one.
    simulated_screen: ScreenSize | None = None

    def note_event(self, event: pygame.event.Event) -> None:
        """Track window size and maximised state. The last size in a burst wins."""
        if event.type == pygame.WINDOWMAXIMIZED:
            self.maximised = True
            return
        if event.type == pygame.WINDOWRESTORED:
            self.maximised = False
            return
        if event.type != pygame.WINDOWSIZECHANGED:
            return
        width = int(event.x)
        height = int(event.y)
        if width <= 0 or height <= 0:
            return
        self.pending_size = (width, height)
        if not self._size_is_transient():
            self.restored_size = (width, height)

    def _size_is_transient(self) -> bool:
        """True while maximised, fullscreen, or minimised, so the size is not kept.

        Reads SDL's live flags when they are available, because SDL may send
        the size change before or after the maximise event.
        """
        flags = sdl_window.window_flags()
        if flags is None:
            return self.maximised or self.fullscreen
        self.maximised = bool(flags & sdl_window.SDL_WINDOW_MAXIMIZED)
        transient = (
            sdl_window.SDL_WINDOW_MAXIMIZED
            | sdl_window.SDL_WINDOW_FULLSCREEN
            | sdl_window.SDL_WINDOW_MINIMIZED
        )
        return bool(flags & transient) or self.fullscreen

    def geometry(self) -> WindowGeometry:
        """Size and maximised state to reopen with."""
        width, height = self.restored_size or (self.display_width, self.display_height)
        return WindowGeometry(width=width, height=height, maximised=self.maximised)

    def sync_minimum_size(self) -> None:
        """Set the minimum window size for the live UI scale. No-op when unchanged."""
        percent = ui_scale_percent()
        if percent == self.minimum_size_scale:
            return
        self.minimum_size_scale = percent
        desktop = self.simulated_screen or _desktop_size()
        width, height = window_minimum_size(percent / 100.0, desktop)
        sdl_window.set_minimum_size(width, height)

    def toggle_fullscreen(self) -> None:
        """Switch between borderless desktop fullscreen and the windowed state.

        Leaving fullscreen returns to the earlier size or maximised state.
        The size change arrives as a normal resize event.
        """
        from pygame._sdl2.video import Window

        try:
            window = Window.from_display_module()
            if self.fullscreen:
                window.set_windowed()
            else:
                window.set_fullscreen(desktop=True)
        except pygame.error:
            return
        self.fullscreen = not self.fullscreen

    def apply_pending_resize(self) -> bool:
        """Resize the display viewport, overlay surface, and ImGui in place.

        Keeps the GL context: the window is never reopened with ``set_mode``.
        True when the size changed.
        """
        size = self.pending_size
        self.pending_size = None
        if size is None:
            return False
        width, height = size
        if width == self.display_width and height == self.display_height:
            return False
        self.compositor.set_display_size(width, height)
        self.overlay_surface = pygame.Surface((width, height), pygame.SRCALPHA)
        self.display_width = width
        self.display_height = height
        if self.imgui is not None:
            self.imgui.set_display_size(width, height)
        return True

    def update(
        self,
        title: str,
        body: str | None = None,
        fraction: float | None = None,
    ) -> bool:
        """Show *title* over *body* in a progress dialog and pump events.

        *fraction* draws a bar; None is a named wait. False if the user quit.
        """
        if not self.pump():
            return False
        self.show_progress(title, body, fraction)
        return True

    def show_progress(
        self,
        title: str,
        body: str | None = None,
        fraction: float | None = None,
        *,
        dt: float = 1.0 / 60.0,
    ) -> None:
        """Draw one frame of the progress dialog without pumping events."""
        present_frame(self, _ProgressDraw(title, body, fraction), dt=dt)

    def clear(self) -> bool:
        """Paint the empty window and pump events. False if the user quit."""
        if not self.pump():
            return False
        present_frame(self, lambda: None)
        return True

    def pump(self) -> bool:
        """Handle pending window events. False once the user has quit."""
        for event in pygame.event.get():
            self.note_event(event)
            if event.type == pygame.QUIT:
                self.quit_requested = True
                return False
        return not self.quit_requested

    def set_animated_splash(self, on: bool, preset: SplashPreset) -> None:
        """Play the backdrop on the next frames here, or show the plain background.

        *preset* picks Cleave's own preset or a random one from the user's packs.
        """
        random_preset = preset == "random"
        if self.backdrop is not None and (
            not on or self.backdrop.random_preset != random_preset
        ):
            self.backdrop.release()
            self.backdrop = None
        if on and self.backdrop is None:
            self.backdrop = LaunchBackdrop(random_preset=random_preset)

    def release_backdrop(self) -> None:
        """Stop the backdrop before the editor draws. The next frame here restarts it.

        Drops an unfinished splash crossfade, so it never shows after the editor.
        """
        self.splash_outro = None
        if self.backdrop is not None:
            self.backdrop.release()

    def release_imgui(self) -> None:
        """Destroy the ImGui host. A second call is a no-op."""
        host = self.imgui
        if host is None:
            return
        host.destroy()
        self.imgui = None

    def ensure_imgui(self) -> None:
        """Recreate the ImGui host after :meth:`release_imgui`.

        No-op when a host is already attached.
        """
        if self.imgui is not None:
            return
        from cleave.viz.imgui_host import ImGuiHost

        self.imgui = ImGuiHost.create()
        self.imgui.set_display_size(self.display_width, self.display_height)

    def close(self) -> None:
        # A simulated screen's size would not fit the real one next time.
        if not self.video_quit and self.simulated_screen is None:
            _persist_geometry(self.geometry())
        self.release_backdrop()
        self.release_imgui()
        self.compositor.destroy()
        self.video_quit = True
        pygame.quit()


def _desktop_size() -> tuple[int, int] | None:
    try:
        sizes = pygame.display.get_desktop_sizes()
    except pygame.error:
        return None
    if not sizes:
        return None
    width, height = sizes[0]
    if width <= 0 or height <= 0:
        return None
    return (int(width), int(height))


def _persist_geometry(geometry: WindowGeometry) -> None:
    """Save the window geometry. A bad user config is reported when it loads."""
    import yaml

    from cleave.user_config import persist_window_geometry

    try:
        persist_window_geometry(geometry)
    except (OSError, ValueError, yaml.YAMLError):
        return


def usable_area() -> DesktopRect | None:
    """The real main display less its taskbar (``usable_desktop_area``), or None headless.

    Ignores a simulated screen.
    """
    display = sdl_window.display_bounds()
    if display is None:
        size = _desktop_size()
        display = None if size is None else (0, 0, size[0], size[1])
    return usable_desktop_area(sdl_window.usable_display_bounds(), display)


def _simulated_usable_area(size: ScreenSize) -> DesktopRect:
    """A *size* display less its taskbar, centred in the real usable area."""
    display = simulated_display_area(usable_area(), size)
    area = usable_desktop_area(None, display)
    assert area is not None
    return area


def _first_launch_geometry(
    side_width: int, usable: tuple[int, int] | None
) -> WindowGeometry:
    """Window that opens a new project with a default-resolution preview.

    Sized for the menu bar, transport bar, and a four-stem timeline at the
    live UI scale, beside a *side_width* navigator column, in the *usable*
    desktop area. None (headless) gives the default geometry.
    """
    from cleave.stems import DEFAULT_STEM_COUNT
    from cleave.viz.shell_menu_bar import menu_bar_height_px
    from cleave.viz.timeline_strip_layout import timeline_band_height_px

    if usable is None:
        return WindowGeometry()
    # The transport bar is as tall as the menu bar.
    chrome_height = menu_bar_height_px() * 2 + timeline_band_height_px(
        DEFAULT_STEM_COUNT
    )
    return first_launch_geometry(
        usable,
        chrome_height=chrome_height,
        side_width=side_width,
        preview_aspect=DEFAULT_RESOLUTION_WIDTH / DEFAULT_RESOLUTION_HEIGHT,
    )


def _set_window_icon() -> None:
    """The C mark on the title bar and taskbar. Set before the window opens."""
    from cleave.viz.brand import window_icon

    try:
        pygame.display.set_icon(window_icon())
    except (OSError, pygame.error):
        return


def _place_window(area: DesktopRect, width: int, height: int) -> None:
    """Centre the open window, frame included, in the usable *area*."""
    x, y = centred_window_position(area, (width, height), sdl_window.window_borders())
    sdl_window.set_window_position(x, y)


def _maximise() -> None:
    from pygame._sdl2.video import Window

    try:
        Window.from_display_module().maximize()
    except pygame.error:
        return


def open_loading_window() -> LoadingWindow:
    """Open the GL window at the saved size and draw ``Loading...``.

    The window opens centred in the desktop area the taskbar leaves
    (``usable_area``), title bar included. With nothing saved it takes its
    first-launch size (``_first_launch_geometry``). A saved maximised state,
    or a saved size bigger than that area, opens maximised. Does not import
    torch.
    """
    from cleave.user_config import saved_editor_settings, saved_window_geometry
    from cleave.viz.imgui_host import ImGuiHost

    os.environ.setdefault("SDL_VIDEO_CENTERED", "1")
    pygame.init()
    _set_window_icon()
    editor = saved_editor_settings()
    set_ui_scale_percent(editor.ui_scale)
    simulated = requested_simulated_screen(editor.simulated_screen)
    note_launched_simulated_screen(simulated)
    area = usable_area() if simulated is None else _simulated_usable_area(simulated)
    area_size = None if area is None else (area[2], area[3])
    saved = saved_window_geometry()
    if saved is None:
        saved = _first_launch_geometry(editor.inspector_width, area_size)
    geometry = fit_window_to_desktop(saved, area_size)
    if simulated is not None and geometry.maximised and area is not None:
        # Maximising would fill the real display: fill the simulated one instead.
        geometry = WindowGeometry(
            width=area[2],
            height=max(1, area[3] - ASSUMED_TITLE_BAR_PX),
            maximised=False,
        )
    width, height = geometry.width, geometry.height
    _set_gl_mode(width, height)
    if area is not None and not geometry.maximised:
        _place_window(area, width, height)
    pygame.display.set_caption(_LOADING_CAPTION)
    compositor = GlCompositor(
        width,
        height,
        display_width=width,
        display_height=height,
        color_format=RGBA8,
    )
    compositor.init()
    install_user_themes(themes_dir())
    set_palette(palette_for_theme(editor.theme))
    imgui_host = ImGuiHost.create()
    imgui_host.set_display_size(width, height)
    overlay_surface = pygame.Surface((width, height), pygame.SRCALPHA)
    window = LoadingWindow(
        compositor=compositor,
        display_width=width,
        display_height=height,
        overlay_surface=overlay_surface,
        imgui=imgui_host,
        restored_size=(width, height),
        simulated_screen=simulated,
    )
    window.set_animated_splash(editor.animated_splash, editor.splash_preset)
    window.hold_splash = editor.hold_splash
    window.sync_minimum_size()
    if geometry.maximised:
        _maximise()
        window.maximised = True
    window.clear()
    return window
