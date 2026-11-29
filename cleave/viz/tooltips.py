"""Hover tooltips, gated by the Settings > UI > tooltips preference.

Every editor tooltip goes through ``show_tooltip`` so the one switch hides them all,
and every one draws in the same look wherever it is called from.
"""

from __future__ import annotations

from cleave.config_schema.editor import DEFAULT_SHOW_TOOLTIPS

_enabled: bool = DEFAULT_SHOW_TOOLTIPS


def set_tooltips_enabled(on: bool) -> None:
    global _enabled
    _enabled = bool(on)


def tooltips_enabled() -> bool:
    return _enabled


def draw_tooltip(text: str) -> None:
    """Draw *text* as this frame's tooltip in the floating surface's look.

    ``value`` text on ``surface_bg`` ink inside a ``surface_edge`` border. The
    colours are pushed here because a tooltip takes the style live at the call:
    the navigator pushes ``label`` text and the shell panels push a see-through
    border, which would otherwise leak into tooltips shown from inside them.
    Replaces any tooltip already set this frame, as ``imgui.set_tooltip`` does.
    """
    # Imported here: imgui_bundle pulls in matplotlib, which the play path
    # must not load before the window opens.
    from imgui_bundle import imgui

    from cleave.viz.imgui_theme import rgba
    from cleave.viz.theme import palette

    p = palette()
    imgui.push_style_color(imgui.Col_.text, rgba(p.value))
    imgui.push_style_color(imgui.Col_.popup_bg, rgba(p.surface_bg))
    imgui.push_style_color(imgui.Col_.border, rgba(p.surface_edge))
    imgui.push_style_var(imgui.StyleVar_.popup_border_size, 1.0)
    try:
        if imgui.internal.begin_tooltip_ex(
            imgui.internal.TooltipFlags_.override_previous, 0
        ):
            try:
                imgui.text_unformatted(text)
            finally:
                imgui.end_tooltip()
    finally:
        imgui.pop_style_var()
        imgui.pop_style_color(3)


def show_tooltip(text: str) -> None:
    """Show *text* as a tooltip for this frame, unless tooltips are off."""
    if not (_enabled and text):
        return
    draw_tooltip(text)
