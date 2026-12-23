"""SDL window calls pygame 2 does not expose: minimum size, flags, display bounds, frame, position.

Binds through ctypes to the SDL2 library pygame already loaded. On Windows
``SDL2.dll`` is already in the process, so loading it by name returns that
module. Elsewhere the library sits in ``pygame_ce.libs`` next to the package.
When the library or the window cannot be found, every call is a no-op.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import functools
import glob
import os
import sys

SDL_WINDOW_FULLSCREEN = 0x00000001
SDL_WINDOW_MINIMIZED = 0x00000040
SDL_WINDOW_MAXIMIZED = 0x00000080
SDL_WINDOW_FULLSCREEN_DESKTOP = SDL_WINDOW_FULLSCREEN | 0x00001000


def _sdl_library_candidates() -> list[str]:
    import pygame

    package_dir = os.path.dirname(pygame.__file__)
    if sys.platform == "win32":
        # The bare name resolves to the module pygame already loaded.
        return ["SDL2.dll", os.path.join(package_dir, "SDL2.dll")]
    patterns = (
        os.path.join(package_dir, os.pardir, "pygame_ce.libs", "libSDL2-2*.so*"),
        os.path.join(package_dir, ".dylibs", "libSDL2*.dylib"),
        os.path.join(package_dir, "libSDL2*"),
    )
    found: list[str] = []
    for pattern in patterns:
        found.extend(sorted(glob.glob(pattern)))
    system = ctypes.util.find_library("SDL2")
    if system:
        found.append(system)
    return found


@functools.cache
def _sdl() -> ctypes.CDLL | None:
    for candidate in _sdl_library_candidates():
        try:
            lib = ctypes.CDLL(candidate)
        except OSError:
            continue
        try:
            lib.SDL_GL_GetCurrentWindow.restype = ctypes.c_void_p
            lib.SDL_GL_GetCurrentWindow.argtypes = []
            lib.SDL_SetWindowMinimumSize.restype = None
            lib.SDL_SetWindowMinimumSize.argtypes = [
                ctypes.c_void_p,
                ctypes.c_int,
                ctypes.c_int,
            ]
            lib.SDL_GetWindowFlags.restype = ctypes.c_uint32
            lib.SDL_GetWindowFlags.argtypes = [ctypes.c_void_p]
        except AttributeError:
            continue
        return lib
    return None


def _current_window() -> tuple[ctypes.CDLL, int] | None:
    lib = _sdl()
    if lib is None:
        return None
    window = lib.SDL_GL_GetCurrentWindow()
    if not window:
        return None
    return lib, window


def set_minimum_size(width: int, height: int) -> bool:
    """Stop the GL window shrinking below *width* x *height*. False when unavailable."""
    found = _current_window()
    if found is None:
        return False
    lib, window = found
    lib.SDL_SetWindowMinimumSize(window, max(1, int(width)), max(1, int(height)))
    return True


# (x, y, w, h) in desktop pixels.
DisplayRect = tuple[int, int, int, int]


class _SdlRect(ctypes.Structure):
    _fields_ = [
        ("x", ctypes.c_int),
        ("y", ctypes.c_int),
        ("w", ctypes.c_int),
        ("h", ctypes.c_int),
    ]


def _bound(name: str, restype, argtypes: list) -> object | None:
    """*name* from the SDL library with its signature set, or None when missing."""
    lib = _sdl()
    if lib is None:
        return None
    try:
        func = getattr(lib, name)
    except AttributeError:
        return None
    func.restype = restype
    func.argtypes = argtypes
    return func


def _display_rect(name: str, display_index: int) -> DisplayRect | None:
    get_bounds = _bound(name, ctypes.c_int, [ctypes.c_int, ctypes.POINTER(_SdlRect)])
    if get_bounds is None:
        return None
    rect = _SdlRect()
    if get_bounds(int(display_index), ctypes.byref(rect)) != 0:
        return None
    if rect.w <= 0 or rect.h <= 0:
        return None
    return (int(rect.x), int(rect.y), int(rect.w), int(rect.h))


def display_bounds(display_index: int = 0) -> DisplayRect | None:
    """(x, y, w, h) of the whole of *display_index*, or None when unavailable.

    Needs the SDL video subsystem started (``pygame.init``), not a window.
    """
    return _display_rect("SDL_GetDisplayBounds", display_index)


def usable_display_bounds(display_index: int = 0) -> DisplayRect | None:
    """(x, y, w, h) of *display_index* less the taskbar and docks, or None.

    Needs the SDL video subsystem started (``pygame.init``), not a window.
    Equals ``display_bounds`` where SDL cannot see the taskbar (WSL).
    """
    return _display_rect("SDL_GetDisplayUsableBounds", display_index)


def window_borders() -> tuple[int, int, int, int] | None:
    """Frame (top, left, bottom, right) around the GL window, or None when unknown."""
    found = _current_window()
    get_borders = _bound(
        "SDL_GetWindowBordersSize",
        ctypes.c_int,
        [ctypes.c_void_p, *([ctypes.POINTER(ctypes.c_int)] * 4)],
    )
    if found is None or get_borders is None:
        return None
    _lib, window = found
    sides = [ctypes.c_int(0) for _ in range(4)]
    if get_borders(window, *(ctypes.byref(side) for side in sides)) != 0:
        return None
    top, left, bottom, right = (max(0, int(side.value)) for side in sides)
    return (top, left, bottom, right)


def set_window_position(x: int, y: int) -> bool:
    """Move the GL window's content area to (*x*, *y*). False when unavailable."""
    found = _current_window()
    set_position = _bound(
        "SDL_SetWindowPosition", None, [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
    )
    if found is None or set_position is None:
        return False
    _lib, window = found
    set_position(window, int(x), int(y))
    return True


def window_flags() -> int | None:
    """SDL flags of the GL window, or None when unavailable."""
    found = _current_window()
    if found is None:
        return None
    lib, window = found
    return int(lib.SDL_GetWindowFlags(window))


def swap_interval() -> int | None:
    """The GL swap interval: 0 vsync off, 1 on, -1 adaptive. None when unavailable.

    SDL also reports 0 when the driver does not say.
    """
    found = _current_window()
    get_interval = _bound("SDL_GL_GetSwapInterval", ctypes.c_int, [])
    if found is None or get_interval is None:
        return None
    return int(get_interval())
