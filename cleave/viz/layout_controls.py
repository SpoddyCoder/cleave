"""Render layout row mutations: stack or split, the Regions page, and the Stack page."""

from __future__ import annotations

import random

from cleave.config_schema.render import (
    HIGHLIGHT_ROLLOFF_APPLY_MODES,
    HIGHLIGHT_ROLLOFF_CURVES,
    LAYOUT_MODES,
    LayoutMode,
    SPLIT_TRANSITION_STEP,
    SPLIT_TRANSITION_STEP_LARGE,
    SPLIT_TRANSITION_UNITS,
    SPLIT_PATTERNS,
    SplitTransitionUnit,
    SplitPattern,
    clamp_highlight_rolloff_ceiling_pct,
    clamp_highlight_rolloff_desaturation_pct,
    clamp_highlight_rolloff_softness_pct,
    clamp_highlight_rolloff_strength_pct,
    clamp_highlight_rolloff_threshold_pct,
    clamp_split_density,
    clamp_visual_limiter_ratio,
    clamp_visual_limiter_release,
    clamp_visual_limiter_threshold,
    clamp_split_feather_pct,
    clamp_split_transition,
    split_transition_steps,
)
from cleave.choice import step_choice
from cleave.config_schema.render.layout import SPLIT_SEED_MAX
from cleave.split_transition import transition_seconds
from cleave.viz.post_fx_bindings import PostFxBindings
from cleave.viz.session import LayoutRuntime, TuningSession


def per_layer_rolloff_live(layout: LayoutRuntime) -> bool:
    """Whether highlight rolloff runs on each layer: stack only, as set."""
    hr = layout.highlight_rolloff
    return not layout.split and hr.enabled and hr.mode == "per_layer"


class LayoutControls:
    """Mutations for the Layout page, its Regions page, and its Stack page."""

    def __init__(
        self,
        session: TuningSession,
        *,
        bindings: PostFxBindings | None = None,
    ) -> None:
        self.session = session
        self._bindings = bindings
        self._per_layer_rolloff = per_layer_rolloff_live(session.layout)

    def reconcile(self) -> None:
        """Once a frame: catch per-layer rolloff turning on or off while paused.

        Rolloff on each layer is baked into the held layer textures, so a
        paused frame has to be redrawn or restored when it starts or stops,
        whether the row, the mode, Generate, or Undo changed it.
        """
        now = per_layer_rolloff_live(self.session.layout)
        if now == self._per_layer_rolloff:
            return
        self._per_layer_rolloff = now
        bindings = self._bindings
        if (
            bindings is None
            or bindings.is_paused is None
            or not bindings.is_paused()
            or bindings.on_highlight_rolloff_per_layer_change is None
        ):
            return
        bindings.on_highlight_rolloff_per_layer_change(now)

    def set_mode(self, mode: LayoutMode) -> None:
        if mode not in LAYOUT_MODES:
            raise ValueError(f"unknown layout mode: {mode!r}")
        self.session.layout.mode = mode

    def step_mode(self, *, delta: int) -> None:
        layout = self.session.layout
        layout.mode = step_choice(LAYOUT_MODES, layout.mode, delta)

    def set_density(self, density: float) -> None:
        self.session.layout.density = clamp_split_density(density)

    def set_invert(self, invert: bool) -> None:
        self.session.layout.invert = bool(invert)

    def set_transition(self, transition: float) -> None:
        layout = self.session.layout
        layout.transition = clamp_split_transition(transition, layout.transition_unit)

    def step_transition(self, *, forward: bool, large: bool) -> None:
        """The next length: one step of beats or bars, or 0.1s (1s when large)."""
        layout = self.session.layout
        steps = split_transition_steps(layout.transition_unit)
        if steps is not None:
            index = steps.index(clamp_split_transition(layout.transition, layout.transition_unit))
            index = max(0, min(len(steps) - 1, index + (1 if forward else -1)))
            layout.transition = steps[index]
            return
        step = SPLIT_TRANSITION_STEP_LARGE if large else SPLIT_TRANSITION_STEP
        self.set_transition(layout.transition + (step if forward else -step))

    def set_transition_unit(self, unit: SplitTransitionUnit) -> None:
        """Count the transition in *unit*, keeping its length as near as it goes."""
        layout = self.session.layout
        if unit == layout.transition_unit:
            return
        tempo = self.session.song_tempo
        seconds = transition_seconds(layout.transition, layout.transition_unit, tempo)
        per_unit = transition_seconds(1.0, unit, tempo)
        layout.transition_unit = unit
        layout.transition = clamp_split_transition(
            seconds / per_unit if per_unit > 0.0 else seconds, unit
        )

    def step_transition_unit(self, *, delta: int) -> None:
        layout = self.session.layout
        self.set_transition_unit(
            step_choice(SPLIT_TRANSITION_UNITS, layout.transition_unit, delta)
        )

    def step_invert(self, *, forward: bool) -> None:
        self.session.layout.invert = forward

    def step_pattern(self, *, delta: int) -> None:
        layout = self.session.layout
        layout.pattern = step_choice(SPLIT_PATTERNS, layout.pattern, delta)

    def set_pattern(self, pattern: SplitPattern) -> None:
        if pattern not in SPLIT_PATTERNS:
            raise ValueError(f"unknown split pattern: {pattern!r}")
        self.session.layout.pattern = pattern

    def set_feather_pct(self, feather_pct: int) -> None:
        self.session.layout.feather_pct = clamp_split_feather_pct(
            feather_pct
        )

    def set_seed(self, seed: int) -> None:
        self.session.layout.seed = int(seed)

    def respin_seed(self) -> None:
        self.session.layout.seed = random.randint(0, SPLIT_SEED_MAX)

    def toggle_locked(self) -> None:
        layout = self.session.layout
        layout.locked = not layout.locked

    def set_highlight_rolloff_enabled(self, enabled: bool) -> None:
        self.session.layout.highlight_rolloff.enabled = enabled

    def step_highlight_rolloff_mode(self, *, forward: bool) -> None:
        hr = self.session.layout.highlight_rolloff
        hr.mode = step_choice(
            HIGHLIGHT_ROLLOFF_APPLY_MODES, hr.mode, 1 if forward else -1
        )

    def step_highlight_rolloff_curve(self, *, forward: bool) -> None:
        hr = self.session.layout.highlight_rolloff
        hr.curve = step_choice(HIGHLIGHT_ROLLOFF_CURVES, hr.curve, 1 if forward else -1)

    def set_highlight_rolloff_threshold_pct(self, threshold_pct: int) -> None:
        hr = self.session.layout.highlight_rolloff
        hr.threshold_pct = clamp_highlight_rolloff_threshold_pct(threshold_pct)
        hr.ceiling_pct = clamp_highlight_rolloff_ceiling_pct(
            hr.ceiling_pct, threshold_pct=hr.threshold_pct
        )

    def set_highlight_rolloff_ceiling_pct(self, ceiling_pct: int) -> None:
        hr = self.session.layout.highlight_rolloff
        hr.ceiling_pct = clamp_highlight_rolloff_ceiling_pct(
            ceiling_pct, threshold_pct=hr.threshold_pct
        )

    def set_highlight_rolloff_strength_pct(self, strength_pct: int) -> None:
        self.session.layout.highlight_rolloff.strength_pct = (
            clamp_highlight_rolloff_strength_pct(strength_pct)
        )

    def set_highlight_rolloff_softness_pct(self, softness_pct: int) -> None:
        self.session.layout.highlight_rolloff.softness_pct = (
            clamp_highlight_rolloff_softness_pct(softness_pct)
        )

    def set_highlight_rolloff_desaturation_pct(self, desaturation_pct: int) -> None:
        self.session.layout.highlight_rolloff.desaturation_pct = (
            clamp_highlight_rolloff_desaturation_pct(desaturation_pct)
        )

    def set_limiter_enabled(self, enabled: bool) -> None:
        self.session.layout.limiter.enabled = enabled

    def set_limiter_threshold(self, value: float) -> None:
        self.session.layout.limiter.threshold = clamp_visual_limiter_threshold(value)

    def set_limiter_ratio(self, value: float) -> None:
        self.session.layout.limiter.ratio = clamp_visual_limiter_ratio(value)

    def set_limiter_release(self, value: float) -> None:
        self.session.layout.limiter.release = clamp_visual_limiter_release(value)
