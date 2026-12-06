"""Render post-FX row mutations for live tuning."""

from __future__ import annotations

from cleave.config_schema.render import (
    BLOOM_BLENDS,
    FADE_CURVES,
    MIRROR_MODES,
    clamp_bloom_radius_pct,
    clamp_bloom_strength_pct,
    clamp_bloom_threshold_pct,
    clamp_colour_hue_deg,
    clamp_colour_saturation_pct,
    clamp_colour_signed_pct,
    clamp_fade_in_end,
    clamp_fade_out_start,
    clamp_fade_seconds,
    clamp_mirror_rotation_deg,
    clamp_mirror_segments,
    clamp_mirror_spin_deg_per_sec,
    clamp_mirror_zoom_pct,
)

from cleave.choice import step_choice
from cleave.viz.session import FadeSideRuntime, TuningSession

# Colour's settings that run from -100% to +100% around 0.
COLOUR_SIGNED_FIELDS = frozenset(
    {
        "brightness_pct",
        "contrast_pct",
        "temperature_pct",
        "shadows_pct",
        "midtones_pct",
        "highlights_pct",
    }
)


class PostFxControls:
    """Mutations for render post-FX rows."""

    def __init__(self, session: TuningSession) -> None:
        self.session = session

    def enter_solo(self) -> None:
        if self.session.post_fx_solo:
            return
        self.session.post_fx_solo = True

    def exit_solo(self) -> None:
        if not self.session.post_fx_solo:
            return
        self.session.post_fx_solo = False

    def set_fade_enabled(self, enabled: bool) -> None:
        self.session.post_fx.fade.enabled = enabled

    def set_fade_start(self, side: str, value: float) -> None:
        window = self._fade_side(side)
        if side == "fade_in":
            window.start = clamp_fade_seconds(value)
            window.end = clamp_fade_in_end(window.end, start=window.start)
            return
        window.start = clamp_fade_out_start(value, end=window.end)

    def set_fade_end(self, side: str, value: float) -> None:
        window = self._fade_side(side)
        if side == "fade_in":
            window.end = clamp_fade_in_end(value, start=window.start)
            return
        window.end = clamp_fade_seconds(value)
        window.start = clamp_fade_out_start(window.start, end=window.end)

    def step_fade_type(self, side: str, *, delta: int) -> None:
        window = self._fade_side(side)
        window.type = step_choice(FADE_CURVES, window.type, delta)

    def set_bloom_enabled(self, enabled: bool) -> None:
        self.session.post_fx.bloom.enabled = enabled

    def set_bloom_threshold_pct(self, value: int) -> None:
        self.session.post_fx.bloom.threshold_pct = clamp_bloom_threshold_pct(value)

    def set_bloom_radius_pct(self, value: float) -> None:
        self.session.post_fx.bloom.radius_pct = clamp_bloom_radius_pct(value)

    def set_bloom_strength_pct(self, value: int) -> None:
        self.session.post_fx.bloom.strength_pct = clamp_bloom_strength_pct(value)

    def step_bloom_blend(self, *, delta: int) -> None:
        bloom = self.session.post_fx.bloom
        bloom.blend = step_choice(BLOOM_BLENDS, bloom.blend, delta)

    def set_mirror_enabled(self, enabled: bool) -> None:
        self.session.post_fx.mirror.enabled = enabled

    def step_mirror_mode(self, *, delta: int) -> None:
        mirror = self.session.post_fx.mirror
        mirror.mode = step_choice(MIRROR_MODES, mirror.mode, delta)

    def set_mirror_flip(self, flip: bool) -> None:
        self.session.post_fx.mirror.flip = flip

    def set_mirror_segments(self, value: int) -> None:
        self.session.post_fx.mirror.segments = clamp_mirror_segments(value)

    def set_mirror_rotation_deg(self, value: int) -> None:
        self.session.post_fx.mirror.rotation_deg = clamp_mirror_rotation_deg(value)

    def set_mirror_spin_deg_per_sec(self, value: int) -> None:
        self.session.post_fx.mirror.spin_deg_per_sec = clamp_mirror_spin_deg_per_sec(value)

    def set_mirror_zoom_pct(self, value: int) -> None:
        self.session.post_fx.mirror.zoom_pct = clamp_mirror_zoom_pct(value)

    def set_colour_enabled(self, enabled: bool) -> None:
        self.session.post_fx.colour.enabled = enabled

    def set_colour_signed_pct(self, field: str, value: int) -> None:
        """Set one of Colour's -100..100 settings: brightness_pct,
        contrast_pct, temperature_pct, shadows_pct, midtones_pct, or
        highlights_pct."""
        if field not in COLOUR_SIGNED_FIELDS:
            raise ValueError(f"not a signed colour setting: {field}")
        setattr(self.session.post_fx.colour, field, clamp_colour_signed_pct(value))

    def set_colour_saturation_pct(self, value: int) -> None:
        self.session.post_fx.colour.saturation_pct = clamp_colour_saturation_pct(value)

    def set_colour_hue_deg(self, value: int) -> None:
        self.session.post_fx.colour.hue_deg = clamp_colour_hue_deg(value)

    def _fade_side(self, side: str) -> FadeSideRuntime:
        fade = self.session.post_fx.fade
        if side == "fade_in":
            return fade.fade_in
        if side == "fade_out":
            return fade.fade_out
        raise ValueError(
            f"fade side must be 'fade_in' or 'fade_out', got {side!r}"
        )
