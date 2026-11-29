"""Render post-FX row mutations for live tuning."""

from __future__ import annotations

from cleave.config_schema.render import (
    CHROMA_BOOST_APPLY_MODES,
    CHROMA_BOOST_VARIANTS,
    FADE_CURVES,
    clamp_chroma_boost_amount_pct,
    clamp_fade_in_end,
    clamp_fade_out_start,
    clamp_fade_seconds,
)
from cleave.choice import step_choice
from cleave.viz.post_fx_bindings import PostFxBindings
from cleave.viz.session import (
    ChromaBoostRuntime,
    FadeSideRuntime,
    TuningSession,
)


def _per_layer(block: ChromaBoostRuntime) -> bool:
    return block.enabled and block.mode == "per_layer"


class PostFxControls:
    """Mutations for render post-FX rows."""

    def __init__(
        self,
        session: TuningSession,
        *,
        bindings: PostFxBindings | None = None,
    ) -> None:
        self.session = session
        self._bindings = bindings

    def enter_solo(self) -> None:
        if self.session.post_fx_solo:
            return
        self.session.post_fx_solo = True

    def exit_solo(self) -> None:
        if not self.session.post_fx_solo:
            return
        self.session.post_fx_solo = False

    def _paused(self) -> bool:
        bindings = self._bindings
        return (
            bindings is not None
            and bindings.is_paused is not None
            and bindings.is_paused()
        )

    def _sync_chroma_boost_per_layer(self, was_per_layer: bool) -> None:
        now = _per_layer(self.session.post_fx.chroma_boost)
        if now == was_per_layer or not self._paused():
            return
        assert self._bindings is not None
        if self._bindings.on_chroma_boost_per_layer_change is not None:
            self._bindings.on_chroma_boost_per_layer_change(now)

    def set_fade_enabled(self, enabled: bool) -> None:
        self.session.post_fx.fade.enabled = enabled

    def set_chroma_boost_enabled(self, enabled: bool) -> None:
        cb = self.session.post_fx.chroma_boost
        was_per_layer = _per_layer(cb)
        cb.enabled = enabled
        self._sync_chroma_boost_per_layer(was_per_layer)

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

    def _fade_side(self, side: str) -> FadeSideRuntime:
        fade = self.session.post_fx.fade
        if side == "fade_in":
            return fade.fade_in
        if side == "fade_out":
            return fade.fade_out
        raise ValueError(
            f"fade side must be 'fade_in' or 'fade_out', got {side!r}"
        )

    def set_chroma_boost_amount_pct(self, amount_pct: int) -> None:
        self.session.post_fx.chroma_boost.amount_pct = (
            clamp_chroma_boost_amount_pct(amount_pct)
        )

    def step_chroma_boost_mode(self, *, forward: bool) -> None:
        cb = self.session.post_fx.chroma_boost
        was_per_layer = _per_layer(cb)
        cb.mode = step_choice(CHROMA_BOOST_APPLY_MODES, cb.mode, 1 if forward else -1)
        self._sync_chroma_boost_per_layer(was_per_layer)

    def step_chroma_boost_variant(self, *, forward: bool) -> None:
        cb = self.session.post_fx.chroma_boost
        cb.variant = step_choice(
            CHROMA_BOOST_VARIANTS, cb.variant, 1 if forward else -1
        )
