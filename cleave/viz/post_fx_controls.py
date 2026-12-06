"""Render post-FX row mutations for live tuning."""

from __future__ import annotations

from cleave.config_schema.render import (
    BLOOM_BLENDS,
    FADE_CURVES,
    clamp_bloom_radius_pct,
    clamp_bloom_strength_pct,
    clamp_bloom_threshold_pct,
    clamp_fade_in_end,
    clamp_fade_out_start,
    clamp_fade_seconds,
)
from cleave.choice import step_choice
from cleave.viz.session import FadeSideRuntime, TuningSession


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

    def _fade_side(self, side: str) -> FadeSideRuntime:
        fade = self.session.post_fx.fade
        if side == "fade_in":
            return fade.fade_in
        if side == "fade_out":
            return fade.fade_out
        raise ValueError(
            f"fade side must be 'fade_in' or 'fade_out', got {side!r}"
        )
