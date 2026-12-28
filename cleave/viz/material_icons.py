"""Material Icons rendering for the live tuning overlay."""

from __future__ import annotations

from pathlib import Path

import pygame

from cleave.paths import resource_dir
from cleave.viz.theme import tuning_ui_metrics

_FONT_RELATIVE = Path("assets/fonts/MaterialIcons-Regular.ttf")


def font_path() -> Path:
    """Return the bundled Material Icons TTF (checkout or frozen resources)."""
    return resource_dir() / _FONT_RELATIVE


FOLDER_GLYPH = "\ue2c7"
FILE_GLYPH = "\ue24d"
SKIP_PREVIOUS_GLYPH = "\ue045"
PLAY_GLYPH = "\ue037"
PAUSE_GLYPH = "\ue034"
FAST_REWIND_GLYPH = "\ue020"
FAST_FORWARD_GLYPH = "\ue01f"
# priority_high: a bare exclamation mark, for a layer or preset with a problem.
PROBLEM_GLYPH = "\ue645"
RECORD_GLYPH = "\ue061"
GRID_GLYPH = "\ue3ec"
# apps: nine squares, for the placement grid.
PLACEMENT_GRID_GLYPH = "\ue5c3"
# picture_in_picture_alt: marks a placed layer beside its name.
PLACED_LAYER_GLYPH = "\ue911"
REPLAY_GLYPH = "\ue042"
SKIP_NEXT_GLYPH = "\ue044"
LOCK_GLYPH = "\ue897"
LOCK_OPEN_GLYPH = "\ue898"
POWER_GLYPH = "\ue8ac"
TEXT_GLYPH = "\ue264"
ADD_GLYPH = "\ue145"
DELETE_GLYPH = "\ue872"
EDIT_GLYPH = "\ue3c9"
CHEVRON_RIGHT_GLYPH = "\ue5cc"
# Solo is a letter, as on a mixing desk, drawn in the bold text face.
SOLO_GLYPH = "S"
SETTINGS_GLYPH = "\ue8b8"
VISIBILITY_GLYPH = "\ue8f4"
# Overlay's preview cards button is a plain eye too.
PREVIEW_GLYPH = VISIBILITY_GLYPH
VISIBILITY_OFF_GLYPH = "\ue8f5"
# A layer's on/off icon while the timeline (timeline) or its stem (graphic_eq)
# decides when it shows.
TIMELINE_OWNED_GLYPH = "\ue922"
STEM_OWNED_GLYPH = "\ue1b8"
ARROW_UPWARD_GLYPH = "\ue5d8"
ARROW_DOWNWARD_GLYPH = "\ue5db"
ARROW_BACK_GLYPH = "\ue5c4"
ARROW_FORWARD_GLYPH = "\ue5c8"
DRAG_INDICATOR_GLYPH = "\ue945"
# Layout mode: stack (layers), split (four vertical strips, as the default split).
# The font has no four-bar icon, so ``paint_box`` draws the split mark itself; its
# code point is private and in no bundled font.
LAYERS_GLYPH = "\ue53b"
SPLIT_STRIPS_GLYPH = "\U000ff000"
# Layout > Mixer meter icons: audio (volume_up), light (lightbulb), limiter
# gain reduction (vertical_align_center), limiter drive (speed), split regions
# (view_quilt).
AUDIO_METER_GLYPH = "\ue050"
LIGHT_METER_GLYPH = "\ue0f0"
LIMITER_METER_GLYPH = "\ue259"
DRIVE_METER_GLYPH = "\ue9e4"
REGIONS_METER_GLYPH = "\ue8f1"
# The Mixer's audio line faders: gain (tune) and mix blend (call_merge).
GAIN_FADER_GLYPH = "\ue429"
MIX_FADER_GLYPH = "\ue0b3"
# The Mixer's opacity fader (opacity).
OPACITY_FADER_GLYPH = "\ue91c"
# Classic ↵ return corner (subdirectory_arrow_left). Material Icons is single-weight;
# bold is faked in render_action_enter_icon via offset blits.
RETURN_ARROW_GLYPH = "\ue5d9"
_RETURN_ARROW_BOLD_PAD = 1


def is_letter_icon(text: str) -> bool:
    """True for a button marked with letters (S, M, FX), not an icon glyph."""
    return text.isascii() and text.isalpha()


_font_cache: dict[int, pygame.font.Font] = {}


def material_font(size: int) -> pygame.font.Font:
    if size not in _font_cache:
        _font_cache[size] = pygame.font.Font(str(font_path()), size)
    return _font_cache[size]


def _icon_height(line_height: int) -> int:
    return line_height + 1


def _bar_width(h: int) -> int:
    return max(2, (h + 4) // 7)


def _triangle_width(h: int) -> int:
    return (h * 3) // 4


def _transport_slot_width(icon_h: int) -> int:
    bar_w = _bar_width(icon_h)
    inner_gap = max(1, bar_w // 2)
    tri_w = _triangle_width(icon_h)
    return max(tri_w, 2 * bar_w + inner_gap, bar_w + inner_gap + tri_w)


def render_glyph(
    glyph: str,
    *,
    color: tuple[int, int, int],
    line_height: int,
) -> pygame.Surface:
    icon_h = _icon_height(line_height)
    font = material_font(icon_h)
    glyph_surf = font.render(glyph, True, color)
    surf = pygame.Surface((glyph_surf.get_width(), line_height), pygame.SRCALPHA)
    y = (line_height - glyph_surf.get_height()) // 2
    surf.blit(glyph_surf, (0, y))
    return surf


def render_transport_icons(
    *,
    color: tuple[int, int, int],
    line_height: int,
    paused: bool,
) -> pygame.Surface:
    icon_h = _icon_height(line_height)
    gap = max(8, line_height // 2)
    slot_w = _transport_slot_width(icon_h)
    total_w = 3 * slot_w + 2 * gap
    surf = pygame.Surface((total_w, line_height), pygame.SRCALPHA)

    center_glyph = PAUSE_GLYPH if paused else PLAY_GLYPH
    glyphs = (SKIP_PREVIOUS_GLYPH, center_glyph, SKIP_NEXT_GLYPH)
    font = material_font(icon_h)

    for i, glyph in enumerate(glyphs):
        glyph_surf = font.render(glyph, True, color)
        slot_x = i * (slot_w + gap)
        x = slot_x + (slot_w - glyph_surf.get_width()) // 2
        y = (line_height - glyph_surf.get_height()) // 2
        surf.blit(glyph_surf, (x, y))
    return surf


def row_icon_prefix_width(line_height: int) -> int:
    icon_h = _icon_height(line_height)
    font = material_font(icon_h)
    return font.size(FOLDER_GLYPH)[0] + tuning_ui_metrics().icon_label_gap


def _suffix_icon_width(line_height: int, glyph: str) -> int:
    icon_h = _icon_height(line_height)
    font = material_font(icon_h)
    return font.size(glyph)[0]


def visibility_icon_slot_width(line_height: int) -> int:
    """Side of an icon button's square box on a row *line_height* tall.

    The same rule as ``icon_button``: the box is as tall as its row, and square.
    """
    return line_height


def visibility_icon_prefix_width(line_height: int) -> int:
    return visibility_icon_slot_width(line_height) + tuning_ui_metrics().icon_label_gap


def track_header_lock_suffix_width(line_height: int) -> int:
    return tuning_ui_metrics().icon_suffix_gap + _suffix_icon_width(line_height, LOCK_GLYPH)


def render_action_enter_icon(
    *,
    color: tuple[int, int, int],
    line_height: int,
) -> pygame.Surface:
    """Bold-looking return corner for focused action rows."""
    icon_h = _icon_height(line_height)
    font = material_font(icon_h)
    glyph_surf = font.render(RETURN_ARROW_GLYPH, True, color)
    pad = _RETURN_ARROW_BOLD_PAD
    surf = pygame.Surface(
        (glyph_surf.get_width() + pad, line_height), pygame.SRCALPHA
    )
    y = (line_height - glyph_surf.get_height()) // 2
    # Offset blits thicken strokes; Material Icons has no bold face.
    for dx, dy in ((0, 0), (pad, 0), (0, pad), (pad, pad)):
        surf.blit(glyph_surf, (dx, y + dy))
    return surf


def action_enter_icon_suffix_width(line_height: int) -> int:
    """Gap plus bold return-arrow width for focused action rows."""
    return (
        tuning_ui_metrics().icon_suffix_gap
        + _suffix_icon_width(line_height, RETURN_ARROW_GLYPH)
        + _RETURN_ARROW_BOLD_PAD
    )
