"""Draws text layers, live and for offline export."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import pygame

from cleave.config import (
    TextAnimationConfig,
    TextBlockConfig,
    TextCardConfig,
    TextLayerConfig,
)
from cleave.config_schema.text_layers import TextAlign
from cleave.easing import (
    ease_out_back,
    ease_out_cubic,
    ease_out_expo,
    linear,
    smoothstep,
)
from cleave.gl_compositor import GlCompositor
from cleave.placement import card_box
from cleave.text_layers import TextClip
from cleave.viz.text_card_layout import LINE_GAP, TextLines, card_font, card_layout

_ALPHA_EPSILON = 0.01

# Each cascade part starts this fraction of the animation duration after the one before.
CARD_STAGGER_FRACTION = 0.2
CARD_BACK_OVERSHOOT = 1.525


def _ease_back(u: float) -> float:
    return ease_out_back(u, overshoot=CARD_BACK_OVERSHOOT)


CARD_EASING_FNS: dict[str, Callable[[float], float]] = {
    "linear": linear,
    "smooth": smoothstep,
    "cubic": ease_out_cubic,
    "expo": ease_out_expo,
    "back": _ease_back,
}

# Types whose parts come in one after another.
_STAGGERED_TYPES = ("cascade", "cascade-wipe")

CARD_LAYER_ORDER = ("background", "title_bar", "title", "body")


@dataclass(frozen=True)
class CardLayerSurface:
    surface: pygame.Surface
    rect: pygame.Rect


@dataclass(frozen=True)
class CardLayerSet:
    panel_w: int
    panel_h: int
    background: CardLayerSurface
    title_bar: CardLayerSurface | None
    title: CardLayerSurface | None
    body: CardLayerSurface | None
    settled_panel: pygame.Surface

    def active_layer_names(self) -> tuple[str, ...]:
        names: list[str] = ["background"]
        if self.title_bar is not None:
            names.append("title_bar")
        if self.title is not None:
            names.append("title")
        if self.body is not None:
            names.append("body")
        return tuple(names)

    def layer(self, name: str) -> CardLayerSurface | None:
        if name == "background":
            return self.background
        if name == "title_bar":
            return self.title_bar
        if name == "title":
            return self.title
        if name == "body":
            return self.body
        return None


@dataclass(frozen=True)
class LayerAnimState:
    offset_x: float = 0.0
    offset_y: float = 0.0
    alpha: float = 1.0
    wipe_progress: float | None = None


@dataclass(frozen=True)
class CardAnimationState:
    """Per-frame animation evaluation for a card."""

    visible: bool
    settled: bool
    panel_alpha: float
    panel_offset_x: float
    panel_offset_y: float
    layers: dict[str, LayerAnimState]


def _text_block_surface_key(
    block: TextBlockConfig | None,
) -> tuple | None:
    if block is None:
        return None
    return (
        block.content,
        block.font,
        block.font_size,
        block.colour,
        block.background_colour,
        block.margin_bottom,
        block.align,
    )


def panel_surface_key(
    cfg: TextCardConfig, frame_w: int, frame_h: int
) -> tuple:
    """Hashable key for cached panel surfaces (what they look like, not where)."""
    bg = cfg.background
    return (
        frame_w,
        frame_h,
        cfg.placement.scale,
        cfg.placement.held_width,
        _text_block_surface_key(cfg.title),
        _text_block_surface_key(cfg.body),
        bg.padding,
        bg.colour,
        bg.opacity,
        bg.border.colour,
        bg.border.width,
    )


def text_clip_card_config(
    layer: TextLayerConfig, clip: TextClip, song_duration: float | None
) -> TextCardConfig:
    """*clip* in its own look, with its title, its body, or both. One with
    neither has an empty line for a body, to have a size.

    A clip that runs past the song ends with it, so it still animates out.
    """
    look = clip.look
    title = None
    if clip.title:
        title = TextBlockConfig(
            content=clip.title,
            font=look.title.font,
            font_size=look.title.font_size,
            colour=look.title.colour,
            background_colour=look.title.background_colour,
            margin_bottom=look.title.margin_bottom,
            align=look.body.align,
        )
    body = None
    if title is None or clip.body.strip():
        body = TextBlockConfig(
            content=clip.body,
            font=look.body.font,
            font_size=look.body.font_size,
            colour=look.body.colour,
            background_colour=look.body.background_colour,
            align=look.body.align,
        )
    end = clip.end if song_duration is None else min(clip.end, song_duration)
    return TextCardConfig(
        enabled=layer.enabled,
        title=title,
        body=body,
        animation=TextAnimationConfig(
            type=look.animation.type,
            slide_direction=look.animation.slide_direction,
            duration=look.animation.duration,
            easing=look.animation.easing,
            appear_at=clip.start,
            display_time=end - clip.start,
        ),
        placement=look.placement,
        background=look.background,
    )


def _fit_duration(duration: float, display_time: float, *, parts: int = 1) -> float:
    """Shorten *duration* so entrance and exit (with cascade stagger) fit the window."""
    span_factor = 1.0 + CARD_STAGGER_FRACTION * max(0, parts - 1)
    room = display_time / 2.0
    if room <= 0.0:
        return duration
    return min(duration, room / span_factor)


def _fade_alpha(
    local_t: float, display_time: float, duration: float, easing: str
) -> float:
    fade = _fit_duration(duration, display_time)
    if fade <= 0.0:
        return 1.0
    ease = CARD_EASING_FNS[easing]
    phase_t = min(local_t, display_time - local_t)
    if phase_t >= fade:
        return 1.0
    return max(0.0, min(1.0, ease(phase_t / fade)))


def live_text_alpha(
    t_sec: float,
    cfg: TextCardConfig,
    *,
    enabled: bool,
    preview: bool,
) -> float:
    """Visibility multiplier for a live card at *t_sec*."""
    if not enabled:
        return 0.0
    if preview:
        return 1.0
    return text_visible_alpha(t_sec, cfg)


def text_visible_alpha(t_sec: float, cfg: TextCardConfig) -> float:
    """1 while the clip is on screen at *t_sec*, otherwise 0.

    A fade is part of the animation, in `card_animation_state`, not of this.
    """
    anim = cfg.animation
    local_t = t_sec - anim.appear_at
    if not cfg.enabled or local_t < 0.0 or local_t > anim.display_time:
        return 0.0
    return 1.0


def panel_position(
    cfg: TextCardConfig,
    panel_w: int,
    panel_h: int,
    screen_w: int,
    screen_h: int,
) -> tuple[int, int]:
    """Top-left pixel position for a panel of *panel_w* x *panel_h*."""
    box = card_box(cfg.placement, panel_w / screen_w, panel_h / screen_h)
    return (
        round(box.x * screen_w - panel_w / 2),
        round(box.y * screen_h - panel_h / 2),
    )


def _block_font(
    block: TextBlockConfig, scale: float, *, bold: bool
) -> pygame.font.Font:
    return card_font(block, max(1, round(block.font_size * scale)), bold=bold)


def _background_pixel_alpha(cfg: TextCardConfig) -> int:
    return int(round(255 * cfg.background.opacity))


def _slide_delta(
    direction: str, panel_w: float, panel_h: float, progress: float
) -> tuple[float, float]:
    """Offset from settled position; progress 0 = a full panel away, 1 = settled."""
    remaining = 1.0 - progress
    if direction == "left":
        return (-panel_w * remaining, 0.0)
    if direction == "right":
        return (panel_w * remaining, 0.0)
    if direction == "top":
        return (0.0, -panel_h * remaining)
    assert direction == "bottom"
    return (0.0, panel_h * remaining)


def _travel_from_edge(
    direction: str,
    pos: tuple[int, int],
    panel_w: int,
    panel_h: int,
    frame_w: int,
    frame_h: int,
) -> float:
    """How far a card at rest at *pos* is from being just off the frame."""
    if direction == "left":
        return max(0, pos[0] + panel_w)
    if direction == "right":
        return max(0, frame_w - pos[0])
    if direction == "top":
        return max(0, pos[1] + panel_h)
    assert direction == "bottom"
    return max(0, frame_h - pos[1])


def _wipe_source_rect(
    layer_w: int,
    layer_h: int,
    direction: str,
    progress: float,
) -> pygame.Rect | None:
    """Visible source rect for a directional wipe at *progress* in [0, 1]."""
    progress = max(0.0, min(1.0, progress))
    if progress <= 0.0:
        return None
    if progress >= 1.0:
        return pygame.Rect(0, 0, layer_w, layer_h)
    if direction == "left":
        return pygame.Rect(0, 0, max(1, int(round(layer_w * progress))), layer_h)
    if direction == "right":
        w = max(1, int(round(layer_w * progress)))
        return pygame.Rect(layer_w - w, 0, w, layer_h)
    if direction == "top":
        return pygame.Rect(0, 0, layer_w, max(1, int(round(layer_h * progress))))
    assert direction == "bottom"
    h = max(1, int(round(layer_h * progress)))
    return pygame.Rect(0, layer_h - h, layer_w, h)


def _motion_span(duration: float, layer_count: int, *, staggered: bool) -> float:
    if not staggered or layer_count <= 1:
        return duration
    return duration * (1.0 + CARD_STAGGER_FRACTION * (layer_count - 1))


def text_clip_motion_sec(clip: TextClip, song_duration: float) -> float:
    """How long *clip* takes to come on, and again to go off, as it plays: cut
    to fit a short clip, and counting every part of a cascade."""
    anim = clip.look.animation
    display_time = min(clip.end, song_duration) - clip.start
    if anim.type == "none" or display_time <= 0.0:
        return 0.0
    # The parts ``text_clip_card_config`` gives the clip: the panel, the title
    # and its background, and the body.
    parts = 1
    if clip.title:
        parts += 1 if clip.look.title.background_colour is None else 2
    if not clip.title or clip.body.strip():
        parts += 1
    staggered = anim.type in _STAGGERED_TYPES
    duration = _fit_duration(
        anim.duration, display_time, parts=parts if staggered else 1
    )
    return _motion_span(duration, parts, staggered=staggered)


def _layer_unit(
    phase_t: float,
    layer_index: int,
    *,
    duration: float,
    ease: Callable[[float], float],
) -> float:
    start = CARD_STAGGER_FRACTION * duration * layer_index
    local = phase_t - start
    if local <= 0.0:
        return 0.0
    return ease(min(1.0, local / duration))


def card_animation_state(
    local_t: float,
    cfg: TextCardConfig,
    *,
    panel_w: int,
    panel_h: int,
    layer_names: tuple[str, ...] = CARD_LAYER_ORDER,
    slide_travel: float | None = None,
) -> CardAnimationState:
    """Evaluate per-layer offset/alpha/wipe for *local_t* within the display window.

    A slide starts and ends *slide_travel* pixels away. None is the card's own
    size, which is how far a slide that also fades goes.
    """
    anim = cfg.animation
    anim_type = anim.type
    direction = anim.slide_direction
    display_time = anim.display_time

    invisible = CardAnimationState(
        visible=False,
        settled=False,
        panel_alpha=0.0,
        panel_offset_x=0.0,
        panel_offset_y=0.0,
        layers={name: LayerAnimState(alpha=0.0) for name in layer_names},
    )
    if local_t < 0.0 or local_t > display_time:
        return invisible

    staggered = anim_type in _STAGGERED_TYPES
    duration = _fit_duration(
        anim.duration,
        display_time,
        parts=len(layer_names) if staggered else 1,
    )
    ease = CARD_EASING_FNS[anim.easing]
    span = _motion_span(duration, len(layer_names), staggered=staggered)

    settled_layers = {name: LayerAnimState() for name in layer_names}
    settled = CardAnimationState(
        visible=True,
        settled=True,
        panel_alpha=1.0,
        panel_offset_x=0.0,
        panel_offset_y=0.0,
        layers=settled_layers,
    )

    if anim_type == "none":
        return settled

    if anim_type == "fade":
        alpha = _fade_alpha(local_t, display_time, anim.duration, anim.easing)
        return CardAnimationState(
            visible=alpha > _ALPHA_EPSILON,
            settled=alpha >= 1.0 - _ALPHA_EPSILON,
            panel_alpha=alpha,
            panel_offset_x=0.0,
            panel_offset_y=0.0,
            layers=settled_layers,
        )

    in_exit = local_t > display_time - span
    in_entrance = local_t < span
    if not in_entrance and not in_exit:
        return settled

    if in_entrance:
        phase_t = local_t
    else:
        phase_t = display_time - local_t

    if anim_type in ("slide", "slide-fade"):
        u = ease(min(1.0, phase_t / duration))
        travel_w = travel_h = slide_travel
        if slide_travel is None or anim_type == "slide-fade":
            travel_w, travel_h = panel_w, panel_h
        ox, oy = _slide_delta(direction, travel_w, travel_h, u)
        panel_alpha = max(0.0, min(1.0, u)) if anim_type == "slide-fade" else 1.0
        return CardAnimationState(
            visible=True,
            settled=False,
            panel_alpha=panel_alpha,
            panel_offset_x=ox,
            panel_offset_y=oy,
            layers=settled_layers,
        )

    if anim_type == "wipe":
        u = ease(min(1.0, phase_t / duration))
        progress = max(0.0, min(1.0, u))
        layers = {
            name: LayerAnimState(wipe_progress=progress) for name in layer_names
        }
        return CardAnimationState(
            visible=progress > _ALPHA_EPSILON,
            settled=False,
            panel_alpha=1.0,
            panel_offset_x=0.0,
            panel_offset_y=0.0,
            layers=layers,
        )

    # cascade / cascade-wipe
    layers: dict[str, LayerAnimState] = {}
    for index, name in enumerate(layer_names):
        layer_ease = _ease_back if name == "title_bar" else ease
        u = _layer_unit(phase_t, index, duration=duration, ease=layer_ease)
        if anim_type == "cascade-wipe":
            layers[name] = LayerAnimState(wipe_progress=max(0.0, min(1.0, u)))
        else:
            ox, oy = _slide_delta(direction, panel_w, panel_h, u)
            layers[name] = LayerAnimState(offset_x=ox, offset_y=oy, alpha=1.0)
    return CardAnimationState(
        visible=True,
        settled=False,
        panel_alpha=1.0,
        panel_offset_x=0.0,
        panel_offset_y=0.0,
        layers=layers,
    )


def _aligned(align: TextAlign, room: float) -> float:
    """How far in from the left something sits with *room* pixels to spare."""
    return room * {"left": 0.0, "centre": 0.5, "right": 1.0}[align]


def _text_surface(
    lines: TextLines,
    block: TextBlockConfig,
    scale: float,
    *,
    bold: bool,
) -> tuple[pygame.Surface, pygame.Surface | None]:
    """The text of *lines* at *scale* pixels per unit, and the fill behind it.

    Each line's fill is as wide as its text. None without a background colour.
    """
    font = _block_font(block, scale, bold=bold)
    pitch = (lines.line_height + LINE_GAP) * scale
    drawn = [
        # A line of only invisible characters has no width, which cannot be drawn.
        font.render(line if font.size(line)[0] > 0 else "", True, block.colour)
        for line in lines.lines
    ]
    tops = [int(round(index * pitch)) for index in range(len(drawn))]
    width = max(surf.get_width() for surf in drawn)
    size = (
        width,
        max(int(round(lines.height * scale)), tops[-1] + drawn[-1].get_height()),
    )
    text = pygame.Surface(size, pygame.SRCALPHA)
    fill = None
    if block.background_colour is not None:
        fill = pygame.Surface(size, pygame.SRCALPHA)
    for surf, top in zip(drawn, tops):
        left = int(round(_aligned(block.align, width - surf.get_width())))
        text.blit(surf, (left, top))
        if fill is not None:
            fill.fill(
                (*block.background_colour, 255),
                pygame.Rect((left, top), surf.get_size()),
            )
    return text, fill


def build_card_layers(
    cfg: TextCardConfig, frame_w: int, frame_h: int
) -> CardLayerSet:
    """Build cached layer surfaces and a settled full-panel composite, for an
    output frame of this size."""
    layout = card_layout(cfg, frame_w, frame_h)
    scale = layout.px_per_unit
    title_surf: pygame.Surface | None = None
    title_fill: pygame.Surface | None = None
    if cfg.title is not None and layout.title is not None:
        title_surf, title_fill = _text_surface(
            layout.title, cfg.title, scale, bold=True
        )
    body_surf: pygame.Surface | None = None
    body_fill: pygame.Surface | None = None
    if cfg.body is not None and layout.body is not None:
        body_surf, body_fill = _text_surface(
            layout.body, cfg.body, scale, bold=False
        )

    border = cfg.background.border.width
    border_width = max(1, int(round(border * scale))) if border > 0 else 0
    # Whole-pixel fonts can draw wider than their measure. The text may eat
    # into the padding, but the panel always holds it.
    drawn_w = max(
        surf.get_width() for surf in (title_surf, body_surf) if surf is not None
    )
    panel_w = max(int(round(layout.width * scale)), drawn_w + border_width * 2)
    panel_h = max(int(round(layout.height * scale)), border_width * 2 + 1)
    inner_w = panel_w - border_width * 2
    inner_h = panel_h - border_width * 2

    bg_alpha = _background_pixel_alpha(cfg)
    background = pygame.Surface((panel_w, panel_h), pygame.SRCALPHA)
    if bg_alpha >= 1:
        if border_width > 0:
            background.fill((*cfg.background.border.colour, bg_alpha))
        background.fill(
            (*cfg.background.colour, bg_alpha),
            pygame.Rect(border_width, border_width, inner_w, inner_h),
        )

    edge = (border + cfg.background.padding) * scale
    spare = layout.content_width * scale - drawn_w

    def text_rect(
        surf: pygame.Surface, block: TextBlockConfig, top: float
    ) -> pygame.Rect:
        # Share out what the drawn text differs from its measure by, so the
        # space on its left and right stays even. A wrapped card's spare width
        # goes where its alignment puts it.
        left = edge + spare / 2
        if layout.wrapped and spare > 0:
            left = edge + _aligned(block.align, spare)
        x = max(border_width, int(round(left)))
        x += int(round(_aligned(block.align, drawn_w - surf.get_width())))
        return pygame.Rect((x, int(round(top))), surf.get_size())

    title_layer: CardLayerSurface | None = None
    title_bar_layer: CardLayerSurface | None = None
    body_top = edge
    if cfg.title is not None and layout.title is not None and title_surf is not None:
        title_rect = text_rect(title_surf, cfg.title, edge)
        title_layer = CardLayerSurface(title_surf, title_rect)
        if title_fill is not None:
            title_bar_layer = CardLayerSurface(title_fill, title_rect.copy())
        body_top = edge + (layout.title.height + cfg.title.margin_bottom) * scale
    body_layer: CardLayerSurface | None = None
    if cfg.body is not None and body_surf is not None:
        if body_fill is not None:
            body_fill.blit(body_surf, (0, 0))
            body_surf = body_fill
        body_layer = CardLayerSurface(
            body_surf, text_rect(body_surf, cfg.body, body_top)
        )

    settled = background.copy()
    for layer in (title_bar_layer, title_layer, body_layer):
        if layer is not None:
            settled.blit(layer.surface, layer.rect.topleft)

    return CardLayerSet(
        panel_w=panel_w,
        panel_h=panel_h,
        background=CardLayerSurface(
            background, pygame.Rect(0, 0, panel_w, panel_h)
        ),
        title_bar=title_bar_layer,
        title=title_layer,
        body=body_layer,
        settled_panel=settled,
    )


def build_panel_surface(
    cfg: TextCardConfig, frame_w: int, frame_h: int
) -> pygame.Surface:
    """Static SRCALPHA panel with background, border, title, and body text."""
    return build_card_layers(cfg, frame_w, frame_h).settled_panel


def compose_animated_panel(
    layers: CardLayerSet,
    state: CardAnimationState,
    *,
    direction: str,
) -> pygame.Surface:
    """Blit animated layers into a working SRCALPHA surface the size of the panel."""
    panel_w = layers.panel_w
    panel_h = layers.panel_h
    # Expand working surface to hold slide offsets so we can crop later if needed.
    # Keep panel-sized and clip; offsets that leave the panel are discarded.
    out = pygame.Surface((panel_w, panel_h), pygame.SRCALPHA)
    for name in layers.active_layer_names():
        layer = layers.layer(name)
        if layer is None:
            continue
        anim = state.layers.get(name, LayerAnimState())
        if anim.alpha <= _ALPHA_EPSILON:
            continue
        if anim.wipe_progress is not None and anim.wipe_progress <= _ALPHA_EPSILON:
            continue

        src = layer.surface
        dest_x = int(round(layer.rect.x + anim.offset_x + state.panel_offset_x))
        dest_y = int(round(layer.rect.y + anim.offset_y + state.panel_offset_y))

        if anim.wipe_progress is not None:
            wipe_rect = _wipe_source_rect(
                src.get_width(), src.get_height(), direction, anim.wipe_progress
            )
            if wipe_rect is None:
                continue
            src = src.subsurface(wipe_rect)
            if direction == "right":
                dest_x += wipe_rect.x
            elif direction == "bottom":
                dest_y += wipe_rect.y

        if anim.alpha < 1.0 - _ALPHA_EPSILON:
            tmp = src.copy()
            tmp.set_alpha(int(round(255 * anim.alpha)))
            out.blit(tmp, (dest_x, dest_y))
        else:
            out.blit(src, (dest_x, dest_y))
    return out


def _clip_rect_to_bounds(
    rect: tuple[int, int, int, int],
    bounds_w: int,
    bounds_h: int,
) -> tuple[int, int, int, int] | None:
    """Intersection of *rect* with ``(0, 0, bounds_w, bounds_h)``."""
    x, y, w, h = rect
    if w <= 0 or h <= 0:
        return None
    left = max(x, 0)
    top = max(y, 0)
    right = min(x + w, bounds_w)
    bottom = min(y + h, bounds_h)
    clip_w = right - left
    clip_h = bottom - top
    if clip_w <= 0 or clip_h <= 0:
        return None
    return (left, top, clip_w, clip_h)


def composite_card_with_alpha(
    compositor: GlCompositor,
    cfg: TextCardConfig,
    alpha: float,
    width: int,
    height: int,
    *,
    panel: pygame.Surface | None = None,
    layers: CardLayerSet | None = None,
    t_sec: float | None = None,
    preview: bool = False,
) -> None:
    """Upload and draw the card at *alpha* visibility, times its animation's own
    fade at *t_sec*.

    *width* x *height* is the output frame the card is laid out in. When the
    compositor content is smaller (a live preview below the project
    resolution), the card is drawn scaled by the same factor so it covers the
    same share of the frame as in the render.
    """
    if alpha <= _ALPHA_EPSILON:
        return

    if layers is None:
        if panel is not None:
            # Settled-only path without layer metadata (tests / simple callers).
            panel_w, panel_h = panel.get_size()
            pos = panel_position(cfg, panel_w, panel_h, width, height)
            draw_alpha = alpha
            draw_surface = panel
            _upload_and_draw(
                compositor, draw_surface, pos, draw_alpha, width, height
            )
            return
        layers = build_card_layers(cfg, width, height)

    panel_w = layers.panel_w
    panel_h = layers.panel_h
    base_pos = panel_position(cfg, panel_w, panel_h, width, height)

    if preview or t_sec is None:
        _upload_and_draw(
            compositor, layers.settled_panel, base_pos, alpha, width, height
        )
        return

    local_t = t_sec - cfg.animation.appear_at
    anim_state = card_animation_state(
        local_t,
        cfg,
        panel_w=panel_w,
        panel_h=panel_h,
        layer_names=layers.active_layer_names(),
        # At full opacity it has to come from off the frame, wherever it sits.
        slide_travel=_travel_from_edge(
            cfg.animation.slide_direction, base_pos, panel_w, panel_h, width, height
        ),
    )
    if not anim_state.visible:
        return

    if anim_state.settled or cfg.animation.type == "fade":
        draw_alpha = alpha * anim_state.panel_alpha
        if draw_alpha <= _ALPHA_EPSILON:
            return
        pos = (
            int(round(base_pos[0] + anim_state.panel_offset_x)),
            int(round(base_pos[1] + anim_state.panel_offset_y)),
        )
        _upload_and_draw(
            compositor, layers.settled_panel, pos, draw_alpha, width, height
        )
        return

    if cfg.animation.type in ("slide", "slide-fade"):
        draw_alpha = alpha * anim_state.panel_alpha
        if draw_alpha <= _ALPHA_EPSILON:
            return
        pos = (
            int(round(base_pos[0] + anim_state.panel_offset_x)),
            int(round(base_pos[1] + anim_state.panel_offset_y)),
        )
        _upload_and_draw(
            compositor, layers.settled_panel, pos, draw_alpha, width, height
        )
        return

    composed = compose_animated_panel(
        layers, anim_state, direction=cfg.animation.slide_direction
    )
    draw_alpha = alpha * anim_state.panel_alpha
    if draw_alpha <= _ALPHA_EPSILON:
        return
    _upload_and_draw(compositor, composed, base_pos, draw_alpha, width, height)


def _upload_and_draw(
    compositor: GlCompositor,
    panel: pygame.Surface,
    pos: tuple[int, int],
    alpha: float,
    width: int,
    height: int,
) -> None:
    panel_w, panel_h = panel.get_size()
    clip = _clip_rect_to_bounds((pos[0], pos[1], panel_w, panel_h), width, height)
    if clip is None:
        return

    clip_x, clip_y, clip_w, clip_h = clip
    src_x = clip_x - pos[0]
    src_y = clip_y - pos[1]
    if src_x == 0 and src_y == 0 and clip_w == panel_w and clip_h == panel_h:
        draw_surface = panel
    else:
        draw_surface = panel.subsurface((src_x, src_y, clip_w, clip_h))

    texture_id = compositor.upload_overlay_texture(draw_surface)
    scale = compositor.content_width / width if width > 0 else 1.0
    if scale == 1.0:
        compositor.draw_content_overlay(
            texture_id, clip_x, clip_y, clip_w, clip_h, alpha=alpha
        )
        return
    left = round(clip_x * scale)
    top = round(clip_y * scale)
    right = round((clip_x + clip_w) * scale)
    bottom = round((clip_y + clip_h) * scale)
    compositor.draw_content_overlay(
        texture_id, left, top, right - left, bottom - top, alpha=alpha
    )


def composite_card(
    compositor: GlCompositor,
    cfg: TextCardConfig,
    t_sec: float,
    width: int,
    height: int,
    *,
    panel: pygame.Surface | None = None,
    layers: CardLayerSet | None = None,
) -> None:
    """Upload and draw the card when visible at *t_sec*."""
    composite_card_with_alpha(
        compositor,
        cfg,
        text_visible_alpha(t_sec, cfg),
        width,
        height,
        panel=panel,
        layers=layers,
        t_sec=t_sec,
    )
