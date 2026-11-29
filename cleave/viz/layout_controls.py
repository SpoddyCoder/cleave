"""Render layout row mutations for live tuning: stack or split, and the regions."""

from __future__ import annotations

import random

from cleave.config_schema.render import (
    LAYOUT_MODES,
    LayoutMode,
    SPLIT_TRANSITION_STEP,
    SPLIT_TRANSITION_STEP_LARGE,
    SPLIT_TRANSITION_UNITS,
    SPLIT_PATTERNS,
    SplitTransitionUnit,
    SplitPattern,
    clamp_split_density,
    clamp_split_feather_pct,
    clamp_split_transition,
    split_transition_steps,
)
from cleave.choice import step_choice
from cleave.config_schema.render.layout import SPLIT_SEED_MAX
from cleave.split_transition import transition_seconds
from cleave.viz.session import TuningSession


class LayoutControls:
    """Mutations for the Layout page and its Regions page."""

    def __init__(self, session: TuningSession) -> None:
        self.session = session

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
