"""Aspect-fit math shared by presentation and live preview sizing."""

from __future__ import annotations


def aspect_fit_size(
    content_wh: tuple[float, float],
    rect_wh: tuple[float, float],
) -> tuple[float, float] | None:
    """Largest size with the aspect of *content_wh* that fits inside *rect_wh*.

    None when either size is empty.
    """
    content_w, content_h = content_wh
    rect_w, rect_h = rect_wh
    if rect_w <= 0 or rect_h <= 0 or content_w <= 0 or content_h <= 0:
        return None
    content_aspect = content_w / content_h
    if content_aspect >= rect_w / rect_h:
        fit_w = float(rect_w)
        return fit_w, fit_w / content_aspect
    fit_h = float(rect_h)
    return fit_h * content_aspect, fit_h


def present_dest_rect(
    present_rect: tuple[int, int, int, int] | None,
    display_width: int,
    display_height: int,
    content_width: int,
    content_height: int,
) -> tuple[float, float, float, float] | None:
    """Full-display stretch, or the content aspect-fit inside *present_rect*."""
    if present_rect is None:
        if display_width <= 0 or display_height <= 0:
            return None
        return (0.0, 0.0, float(display_width), float(display_height))
    rx, ry, rw, rh = present_rect
    fit = aspect_fit_size((content_width, content_height), (rw, rh))
    if fit is None:
        return None
    fit_w, fit_h = fit
    return (
        rx + (rw - fit_w) / 2.0,
        ry + (rh - fit_h) / 2.0,
        fit_w,
        fit_h,
    )
