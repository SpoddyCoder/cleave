"""Shared tint, hover, button, and row band drawing on pygame surfaces (the timeline strip)."""

from __future__ import annotations

import pygame

from cleave.viz.button_paint import ButtonLook
from cleave.viz.row_paint import RowLook
from cleave.viz.theme import palette


def blit_tint(
    surface: pygame.Surface,
    rect: tuple[int, int, int, int] | pygame.Rect,
    color: tuple[int, int, int],
    *,
    alpha: int,
) -> None:
    if isinstance(rect, pygame.Rect):
        x, y, w, h = rect.x, rect.y, rect.w, rect.h
    else:
        x, y, w, h = rect
    if w <= 0 or h <= 0 or alpha < 2:
        return
    tint = pygame.Surface((w, h), pygame.SRCALPHA)
    tint.fill((*color, alpha))
    surface.blit(tint, (x, y))


def blit_hover(
    surface: pygame.Surface, rect: tuple[int, int, int, int] | pygame.Rect
) -> None:
    """The shell's icon hover on the strip: violet wash and its 1px outline."""
    blit_tint(surface, rect, palette().icon_hover_bg, alpha=palette().icon_hover_bg_alpha)
    r = pygame.Rect(rect)
    if r.w > 0 and r.h > 0:
        pygame.draw.rect(surface, palette().icon_hover_edge, r, 1)


def blit_button(
    surface: pygame.Surface,
    rect: tuple[int, int, int, int] | pygame.Rect,
    look: ButtonLook,
    *,
    gloss: float = 0.0,
) -> None:
    """A framed button on the strip: *look*'s gradient and border, as
    ``button_paint.paint_look`` draws them.

    The outer glow is left out: the strip redraws only the buttons' own rects.
    *gloss* is the strength of ``paint_gloss``'s shine down the upper half.
    """
    r = pygame.Rect(rect)
    if r.w <= 0 or r.h <= 0:
        return
    _blit_ramp(surface, r, (*look.top, 255), (*look.bottom, 255))
    if gloss > 0 and r.w > 2 and r.h > 2:
        white = (255, 255, 255)
        shine = pygame.Rect(r.x + 1, r.y + 1, r.w - 2, max(1, (r.h - 2) // 2))
        _blit_ramp(surface, shine, _rgba8((white, gloss)), _rgba8((white, gloss * 0.15)))
        blit_tint(
            surface,
            (shine.x, shine.y, shine.w, 1),
            white,
            alpha=_rgba8((white, gloss * 2.2))[3],
        )
    pygame.draw.rect(surface, look.border, r, 1)


def _blit_ramp(
    surface: pygame.Surface,
    rect: pygame.Rect,
    top: tuple[int, int, int, int],
    bottom: tuple[int, int, int, int],
) -> None:
    """A vertical gradient from *top* to *bottom* over *rect*."""
    ramp = pygame.Surface((1, 2), pygame.SRCALPHA)
    ramp.set_at((0, 0), top)
    ramp.set_at((0, 1), bottom)
    surface.blit(pygame.transform.smoothscale(ramp, rect.size), rect.topleft)


def _rgba8(color: tuple[tuple[int, int, int], float]) -> tuple[int, int, int, int]:
    rgb, alpha = color
    return (*rgb, max(0, min(255, round(alpha * 255))))


def blit_row_band(
    surface: pygame.Surface, rect: pygame.Rect, look: RowLook, *, bar_px: int
) -> None:
    """A row look's band and marker bar, as ``row_paint.paint_look`` draws them.

    The edge is left to ``draw_row_edge``, so it can go over the row's content.
    """
    if rect.w <= 0 or rect.h <= 0:
        return
    ramp = pygame.Surface((2, 1) if not look.vertical else (1, 2), pygame.SRCALPHA)
    ramp.set_at((0, 0), _rgba8(look.start))
    ramp.set_at((1, 0) if not look.vertical else (0, 1), _rgba8(look.end))
    surface.blit(pygame.transform.smoothscale(ramp, rect.size), rect.topleft)
    if look.bar is not None:
        surface.fill(look.bar, pygame.Rect(rect.x, rect.y, min(rect.w, bar_px), rect.h))


def draw_row_edge(surface: pygame.Surface, rect: pygame.Rect, look: RowLook) -> None:
    """A row look's 1px edge, if it has one."""
    if look.edge is None or rect.w <= 0 or rect.h <= 0:
        return
    pygame.draw.rect(surface, look.edge, rect, 1)
