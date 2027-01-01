"""How big a text or card is, and where its text breaks.

A card is laid out in units: pixels on a frame whose shorter side is 1080.
Text is measured at one large size and scaled, so a card has the same line
breaks and covers the same share of the frame at every resolution. No OpenGL
or session imports.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache

import pygame

from cleave.config import (
    TextBackgroundConfig,
    TextBlockConfig,
    TextCardConfig,
)
from cleave.placement import Placement, card_box

# The frame's shorter side, in units.
CARD_FRAME_UNITS = 1080
LINE_GAP = 3
# Text is measured this large, where rounding to whole pixels hardly shows.
_MEASURE_PX = 100
# A line may run over its width by this much before it breaks, so a width that
# was rounded as it was stored still fits the text it was taken from.
_WRAP_SLACK = 1.005


def card_font(block: TextBlockConfig, px: int, *, bold: bool) -> pygame.font.Font:
    if not pygame.font.get_init():
        pygame.font.init()
    return pygame.font.SysFont(block.font, px, bold=bold)


# No font has this character, so it draws as the font's missing character box.
_NO_CHARACTER = "\U0010ffff"


def missing_characters(text: str, font: str) -> str:
    """The characters of *text* that *font* draws as a box, each once."""
    if not pygame.font.get_init():
        pygame.font.init()
    sample = pygame.font.SysFont(font, 24)

    def drawn(character: str) -> tuple[tuple[int, int], bytes]:
        surface = sample.render(character, True, (255, 255, 255), (0, 0, 0))
        return surface.get_size(), pygame.image.tobytes(surface, "RGB")

    box = drawn(_NO_CHARACTER)
    return "".join(
        character
        for character in dict.fromkeys(text)
        if not character.isspace()
        and not unicodedata.category(character).startswith("C")
        and drawn(character) == box
    )


@dataclass(frozen=True)
class TextLines:
    """A text block's lines and size, in units."""

    lines: tuple[str, ...]
    width: float
    line_height: float

    @property
    def height(self) -> float:
        return len(self.lines) * self.line_height + (len(self.lines) - 1) * LINE_GAP


@dataclass(frozen=True)
class CardLayout:
    """A card's text and full size, in units. ``px_per_unit`` draws it."""

    title: TextLines | None
    body: TextLines | None
    content_width: float
    width: float
    height: float
    px_per_unit: float
    wrapped: bool


def _break_line(line: str, font: pygame.font.Font, room: float) -> list[str]:
    """*line* over as many lines as *room* needs, breaking a word only when it
    does not fit on a line of its own."""

    def fits(text: str) -> bool:
        return font.size(text)[0] <= room

    if fits(line):
        return [line]
    lines: list[str] = []
    current = ""
    for word in re.findall(r"\s*\S+", line):
        if fits(current + word):
            current += word
            continue
        if current:
            lines.append(current)
            word = word.lstrip()
        while len(word) > 1 and not fits(word):
            count = 1
            while count < len(word) - 1 and fits(word[: count + 1]):
                count += 1
            lines.append(word[:count])
            word = word[count:]
        current = word
    lines.append(current)
    return lines


# Units do not change with a card's scale, so scaling one measures nothing again.
@lru_cache(maxsize=1024)
def _text_lines(
    block: TextBlockConfig, wrap_width: float | None, *, bold: bool
) -> TextLines:
    font = card_font(block, _MEASURE_PX, bold=bold)
    units = block.font_size / _MEASURE_PX
    lines = block.content.splitlines() or [""]
    if wrap_width is not None and units > 0:
        room = max(0.0, wrap_width) / units * _WRAP_SLACK
        lines = [part for line in lines for part in _break_line(line, font, room)]
    return TextLines(
        tuple(lines),
        max(font.size(line)[0] for line in lines) * units,
        font.get_linesize() * units,
    )


# Room for every clip of a long selection, whose places a page compares.
@lru_cache(maxsize=1024)
def _card_layout(
    title: TextBlockConfig | None,
    body: TextBlockConfig | None,
    background: TextBackgroundConfig,
    scale: float,
    wrap_width: float | None,
    frame_w: int,
    frame_h: int,
) -> CardLayout:
    px_per_unit = min(frame_w, frame_h) / CARD_FRAME_UNITS * scale
    edges = 2 * (background.padding + background.border.width)
    # The wrap width is the whole card's, so its text gets what the edges leave.
    # Rounded, so that a card scaled with its wrap width keeps the same room.
    room = (
        None
        if wrap_width is None
        else round(wrap_width * frame_w / px_per_unit - edges, 3)
    )
    title_lines = None if title is None else _text_lines(title, room, bold=True)
    body_lines = None if body is None else _text_lines(body, room, bold=False)
    blocks = [lines for lines in (title_lines, body_lines) if lines is not None]
    content_width = max(lines.width for lines in blocks)
    height = sum(lines.height for lines in blocks)
    if title is not None and body is not None:
        height += title.margin_bottom
    if room is not None:
        # One character may still need more than a very narrow card has.
        content_width = max(room, content_width / _WRAP_SLACK)
    return CardLayout(
        title=title_lines,
        body=body_lines,
        content_width=content_width,
        width=content_width + edges,
        height=height + edges,
        px_per_unit=px_per_unit,
        wrapped=room is not None,
    )


def card_layout(cfg: TextCardConfig, frame_w: int, frame_h: int) -> CardLayout:
    """*cfg*'s card on a frame of this size. Cached: the preview asks every frame."""
    return _card_layout(
        cfg.title,
        cfg.body,
        cfg.background,
        cfg.placement.scale,
        cfg.placement.held_width,
        frame_w,
        frame_h,
    )


def card_size(cfg: TextCardConfig, frame_w: int, frame_h: int) -> tuple[float, float]:
    """The card's width and height as shares of the frame."""
    layout = card_layout(cfg, frame_w, frame_h)
    return (
        layout.width * layout.px_per_unit / frame_w,
        layout.height * layout.px_per_unit / frame_h,
    )


def card_rest_box(cfg: TextCardConfig, frame_w: int, frame_h: int) -> Placement:
    """Where the card sits once its animation has settled."""
    return card_box(cfg.placement, *card_size(cfg, frame_w, frame_h))
