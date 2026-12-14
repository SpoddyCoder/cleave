"""Editor window geometry in the user config: restored size and maximised state.

The window owns this section. Settings changes rewrite ``editor:`` and leave
``window:`` alone, so the size the user dragged to survives them.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from cleave.config_schema.descriptors import (
    FieldDescriptor,
    ParseCtx,
    PersistCtx,
    as_mapping,
    dump_fields,
    dump_scalar,
    parse_field,
    require_non_negative_number,
)

WINDOW_SECTION_KEY = "window"

# Size used when the desktop is unknown (headless) or a saved section lacks a value.
DEFAULT_WINDOW_WIDTH = 1920
DEFAULT_WINDOW_HEIGHT = 1080
DEFAULT_WINDOW_MAXIMISED = False
# First launch: the window is this share of the desktop's usable height (the
# area the taskbar leaves), and at most this share of its usable width.
FIRST_LAUNCH_HEIGHT_FRACTION = 0.9
FIRST_LAUNCH_WIDTH_FRACTION = 0.95
# Smallest window at 100% UI scale. Scaled with the UI and capped at the desktop.
WINDOW_MIN_WIDTH = 1024
WINDOW_MIN_HEIGHT = 600
# Gap kept around a saved size that is opened on a smaller desktop.
WINDOW_DESKTOP_MARGIN = 64


@dataclass(frozen=True)
class WindowGeometry:
    """Restored (not maximised) window size, and whether it was maximised."""

    width: int = DEFAULT_WINDOW_WIDTH
    height: int = DEFAULT_WINDOW_HEIGHT
    maximised: bool = DEFAULT_WINDOW_MAXIMISED


def clamp_window_width(value: int | float) -> int:
    return max(WINDOW_MIN_WIDTH, int(round(value)))


def clamp_window_height(value: int | float) -> int:
    return max(WINDOW_MIN_HEIGHT, int(round(value)))


def _parse_bool(raw: Any, _ctx: ParseCtx, label: str) -> bool:
    if not isinstance(raw, bool):
        raise ValueError(f"{label} must be true or false")
    return raw


WINDOW_FIELDS: tuple[FieldDescriptor, ...] = (
    FieldDescriptor(
        "width",
        DEFAULT_WINDOW_WIDTH,
        lambda raw, ctx, label: clamp_window_width(
            int(require_non_negative_number(raw, label, as_int=True))
        ),
        lambda value, _ctx: clamp_window_width(value),
    ),
    FieldDescriptor(
        "height",
        DEFAULT_WINDOW_HEIGHT,
        lambda raw, ctx, label: clamp_window_height(
            int(require_non_negative_number(raw, label, as_int=True))
        ),
        lambda value, _ctx: clamp_window_height(value),
    ),
    FieldDescriptor(
        "maximised",
        DEFAULT_WINDOW_MAXIMISED,
        _parse_bool,
        dump_scalar,
    ),
)


def parse_window_section(data: dict[str, Any]) -> WindowGeometry:
    window = as_mapping(data.get(WINDOW_SECTION_KEY), WINDOW_SECTION_KEY)
    ctx = ParseCtx()
    parsed = {
        field.yaml_key: parse_field(window, field, ctx, WINDOW_SECTION_KEY)
        for field in WINDOW_FIELDS
    }
    return WindowGeometry(
        width=parsed["width"],
        height=parsed["height"],
        maximised=parsed["maximised"],
    )


def dump_window_section(geometry: WindowGeometry) -> dict[str, Any]:
    values = {
        "width": geometry.width,
        "height": geometry.height,
        "maximised": geometry.maximised,
    }
    return dump_fields(WINDOW_FIELDS, values, PersistCtx(cfg=None, session=None))


def fit_window_to_desktop(
    geometry: WindowGeometry,
    desktop: tuple[int, int] | None,
) -> WindowGeometry:
    """Shrink a saved size that does not fit the desktop, and open it maximised.

    No desktop size (headless) keeps the saved geometry.
    """
    if desktop is None:
        return geometry
    desk_w, desk_h = desktop
    max_w = max(1, desk_w - WINDOW_DESKTOP_MARGIN)
    max_h = max(1, desk_h - WINDOW_DESKTOP_MARGIN)
    if geometry.width <= max_w and geometry.height <= max_h:
        return geometry
    return WindowGeometry(
        width=min(geometry.width, max_w),
        height=min(geometry.height, max_h),
        maximised=True,
    )


def first_launch_geometry(
    usable: tuple[int, int],
    *,
    chrome_height: int,
    side_width: int,
    preview_aspect: float,
) -> WindowGeometry:
    """Window that opens with a *preview_aspect* preview, sized to the desktop.

    *usable* is the desktop area the taskbar leaves. The height is
    FIRST_LAUNCH_HEIGHT_FRACTION of it. *chrome_height* (menu bar, transport,
    and timeline) comes off the height, and *side_width* (the navigator and
    inspector column) is added to the preview's width. A window wider than
    FIRST_LAUNCH_WIDTH_FRACTION of the usable width is narrowed to it, and
    its height follows so the preview keeps its shape. Never maximised.
    """
    usable_w, usable_h = (max(1, int(usable[0])), max(1, int(usable[1])))
    chrome_height = max(0, int(chrome_height))
    side_width = max(0, int(side_width))
    aspect = preview_aspect if preview_aspect > 0 else 16 / 9
    height = int(usable_h * FIRST_LAUNCH_HEIGHT_FRACTION)
    width = side_width + round(max(1, height - chrome_height) * aspect)
    max_width = int(usable_w * FIRST_LAUNCH_WIDTH_FRACTION)
    if width > max_width:
        width = max_width
        height = chrome_height + round(max(1, width - side_width) / aspect)
    return WindowGeometry(
        width=clamp_window_width(width),
        height=clamp_window_height(height),
        maximised=False,
    )


def window_minimum_size(
    ui_scale: float,
    desktop: tuple[int, int] | None,
) -> tuple[int, int]:
    """Minimum window size at *ui_scale* (1.0 is 100%), capped at the desktop."""
    width = round(WINDOW_MIN_WIDTH * ui_scale)
    height = round(WINDOW_MIN_HEIGHT * ui_scale)
    if desktop is not None:
        width = min(width, desktop[0])
        height = min(height, desktop[1])
    return (max(1, width), max(1, height))
