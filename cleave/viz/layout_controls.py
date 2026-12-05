"""Render layout row mutations: the Layout page, the Regions page, and the Washout Guards page."""

from __future__ import annotations

import random

from cleave.config_schema.render import (
    CHROMA_BOOST_APPLY_MODES,
    CHROMA_BOOST_VARIANTS,
    HIGHLIGHT_ROLLOFF_APPLY_MODES,
    HIGHLIGHT_ROLLOFF_CURVES,
    LAYERS_SHOW_CHOICES,
    LAYOUT_MODES,
    STEM_HOLD_BARS_CHOICES,
    STEM_HOLD_SEC_CHOICES,
    LayoutMode,
    clamp_stem_hold_bars,
    clamp_stem_hold_sec,
    clamp_stem_sensitivity,
    LAYOUT_TRANSITION_STEP,
    LAYOUT_TRANSITION_STEP_LARGE,
    LAYOUT_TRANSITION_UNITS,
    SPLIT_PATTERNS,
    LayoutTransitionUnit,
    SplitPattern,
    clamp_chroma_boost_amount_pct,
    clamp_highlight_rolloff_ceiling_pct,
    clamp_highlight_rolloff_softness_pct,
    clamp_highlight_rolloff_strength_pct,
    clamp_highlight_rolloff_threshold_pct,
    clamp_split_density,
    clamp_visual_limiter_ratio,
    clamp_visual_limiter_release,
    clamp_visual_limiter_threshold,
    clamp_split_feather_pct,
    clamp_layout_transition,
    layout_transition_steps,
)
from cleave.choice import step_choice
from cleave.config_schema.render.layout import SPLIT_SEED_MAX
from cleave.split_transition import transition_seconds
from cleave.stem_presence import STEM_SNAPS
from cleave.viz.stack_bindings import StackBindings
from cleave.viz.session import LayoutRuntime, TuningSession


def per_layer_rolloff_live(layout: LayoutRuntime) -> bool:
    """Whether highlight rolloff runs on each layer: Washout Guards live, as set."""
    hr = layout.highlight_rolloff
    return layout.guards_live and hr.enabled and hr.mode == "per_layer"


def per_layer_chroma_live(layout: LayoutRuntime) -> bool:
    """Whether chroma boost runs on each layer: Washout Guards live, as set."""
    cb = layout.chroma_boost
    return layout.guards_live and cb.enabled and cb.mode == "per_layer"


class LayoutControls:
    """Mutations for the Layout page, its Regions page, and its Washout Guards page."""

    def __init__(
        self,
        session: TuningSession,
        *,
        bindings: StackBindings | None = None,
    ) -> None:
        self.session = session
        self._bindings = bindings
        self._per_layer_rolloff = per_layer_rolloff_live(session.layout)
        self._per_layer_chroma = per_layer_chroma_live(session.layout)

    def reconcile(self) -> None:
        """Once a frame: catch per-layer rolloff or chroma boost turning on or off while paused.

        Both passes on each layer are baked into the held layer textures, so
        a paused frame has to be redrawn or restored when one starts or
        stops, whether its row, the mode, Generate, or Undo changed it.
        """
        layout = self.session.layout
        rolloff = per_layer_rolloff_live(layout)
        chroma = per_layer_chroma_live(layout)
        rolloff_changed = rolloff != self._per_layer_rolloff
        chroma_changed = chroma != self._per_layer_chroma
        self._per_layer_rolloff = rolloff
        self._per_layer_chroma = chroma
        bindings = self._bindings
        if (
            bindings is None
            or bindings.is_paused is None
            or not (rolloff_changed or chroma_changed)
            or not bindings.is_paused()
        ):
            return
        if rolloff_changed and bindings.on_highlight_rolloff_per_layer_change is not None:
            bindings.on_highlight_rolloff_per_layer_change(rolloff)
        if chroma_changed and bindings.on_chroma_boost_per_layer_change is not None:
            bindings.on_chroma_boost_per_layer_change(chroma)

    def set_mode(self, mode: LayoutMode) -> None:
        if mode not in LAYOUT_MODES:
            raise ValueError(f"unknown layout mode: {mode!r}")
        self.session.layout.mode = mode

    def set_washout_guards(self, enabled: bool) -> None:
        """Switch every Washout Guard on or off; each keeps its own setting."""
        self.session.layout.washout_guards = bool(enabled)

    def step_mode(self, *, delta: int) -> None:
        layout = self.session.layout
        layout.mode = step_choice(LAYOUT_MODES, layout.mode, delta)

    def set_density(self, density: float) -> None:
        self.session.layout.density = clamp_split_density(density)

    def set_invert(self, invert: bool) -> None:
        self.session.layout.invert = bool(invert)

    def set_transition(self, transition: float) -> None:
        layout = self.session.layout
        layout.transition = clamp_layout_transition(transition, layout.transition_unit)

    def step_transition(self, *, forward: bool, large: bool) -> None:
        """The next length: one step of beats or bars, or 0.1s (1s when large)."""
        layout = self.session.layout
        steps = layout_transition_steps(layout.transition_unit)
        if steps is not None:
            index = steps.index(clamp_layout_transition(layout.transition, layout.transition_unit))
            index = max(0, min(len(steps) - 1, index + (1 if forward else -1)))
            layout.transition = steps[index]
            return
        step = LAYOUT_TRANSITION_STEP_LARGE if large else LAYOUT_TRANSITION_STEP
        self.set_transition(layout.transition + (step if forward else -step))

    def set_transition_unit(self, unit: LayoutTransitionUnit) -> None:
        """Count the transition in *unit*, keeping its length as near as it goes."""
        layout = self.session.layout
        if unit == layout.transition_unit:
            return
        tempo = self.session.song_tempo
        seconds = transition_seconds(layout.transition, layout.transition_unit, tempo)
        per_unit = transition_seconds(1.0, unit, tempo)
        layout.transition_unit = unit
        layout.transition = clamp_layout_transition(
            seconds / per_unit if per_unit > 0.0 else seconds, unit
        )

    def step_transition_unit(self, *, delta: int) -> None:
        layout = self.session.layout
        self.set_transition_unit(
            step_choice(LAYOUT_TRANSITION_UNITS, layout.transition_unit, delta)
        )

    def step_layers_show(self, *, delta: int) -> None:
        layout = self.session.layout
        layout.layers_show = step_choice(LAYERS_SHOW_CHOICES, layout.layers_show, delta)

    def set_stem_sensitivity(self, sensitivity: int) -> None:
        self.session.layout.stem_sensitivity = clamp_stem_sensitivity(sensitivity)

    def step_stem_hold_bars(self, *, forward: bool) -> None:
        layout = self.session.layout
        layout.stem_hold_bars = step_choice(
            STEM_HOLD_BARS_CHOICES, layout.stem_hold_bars, 1 if forward else -1
        )

    def set_stem_hold_bars(self, bars: int) -> None:
        self.session.layout.stem_hold_bars = clamp_stem_hold_bars(bars)

    def step_stem_hold_sec(self, *, forward: bool) -> None:
        layout = self.session.layout
        layout.stem_hold_sec = step_choice(
            STEM_HOLD_SEC_CHOICES, layout.stem_hold_sec, 1 if forward else -1
        )

    def set_stem_hold_sec(self, seconds: float) -> None:
        self.session.layout.stem_hold_sec = clamp_stem_hold_sec(seconds)

    def step_stem_snap(self, *, delta: int) -> None:
        layout = self.session.layout
        layout.stem_snap = step_choice(STEM_SNAPS, layout.stem_snap, delta)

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

    def set_chroma_boost_enabled(self, enabled: bool) -> None:
        self.session.layout.chroma_boost.enabled = enabled

    def step_chroma_boost_mode(self, *, forward: bool) -> None:
        cb = self.session.layout.chroma_boost
        cb.mode = step_choice(CHROMA_BOOST_APPLY_MODES, cb.mode, 1 if forward else -1)

    def step_chroma_boost_variant(self, *, forward: bool) -> None:
        cb = self.session.layout.chroma_boost
        cb.variant = step_choice(
            CHROMA_BOOST_VARIANTS, cb.variant, 1 if forward else -1
        )

    def set_chroma_boost_amount_pct(self, amount_pct: int) -> None:
        self.session.layout.chroma_boost.amount_pct = (
            clamp_chroma_boost_amount_pct(amount_pct)
        )

    def set_limiter_enabled(self, enabled: bool) -> None:
        self.session.layout.limiter.enabled = enabled

    def set_limiter_threshold(self, value: float) -> None:
        self.session.layout.limiter.threshold = clamp_visual_limiter_threshold(value)

    def set_limiter_ratio(self, value: float) -> None:
        self.session.layout.limiter.ratio = clamp_visual_limiter_ratio(value)

    def set_limiter_release(self, value: float) -> None:
        self.session.layout.limiter.release = clamp_visual_limiter_release(value)
