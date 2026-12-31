"""Render layout row mutations: the Split Screen page, the Washout Guards page, and the Mixer's Split screen card."""

from __future__ import annotations

import random
from collections.abc import Callable

from cleave.config_schema.render import (
    CHROMA_BOOST_APPLY_MODES,
    CHROMA_BOOST_VARIANTS,
    HIGHLIGHT_ROLLOFF_APPLY_MODES,
    HIGHLIGHT_ROLLOFF_CURVES,
    LAYOUT_MODES,
    LayoutMode,
    SPLIT_PATTERNS,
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
    clamp_split_opacity_pct,
    LAYOUT_TRANSITION_MAX,
    clamp_layout_transition,
)
from cleave.blend_modes import BLEND_MODES
from cleave.choice import step_choice
from cleave.config_schema.render.layout import SPLIT_SEED_MAX
from cleave.song_length import (
    SONG_LENGTH_UNITS,
    SongLengthUnit,
    convert_song_length,
    step_song_length,
)
from cleave.viz.stack_bindings import StackBindings
from cleave.viz.edit_history import (
    SPLIT_SCREEN_SCOPE,
    EditHistory,
    recording_layer_edit,
)
from cleave.viz.session import TuningSession
from cleave.viz.split_group import set_split_screen, switching_renumbers
from cleave.viz.strip_rows import GUARDS_IDLE_REASON
from cleave.viz.take_waits import SWITCH_SPLIT_SCREEN, waits_for_take


def per_layer_rolloff_live(session: TuningSession) -> bool:
    """Whether highlight rolloff runs on each layer: Washout Guards live, as set."""
    hr = session.layout.highlight_rolloff
    return session.guards_live and hr.enabled and hr.mode == "per_layer"


def per_layer_chroma_live(session: TuningSession) -> bool:
    """Whether chroma boost runs on each layer: Washout Guards live, as set."""
    cb = session.layout.chroma_boost
    return session.guards_live and cb.enabled and cb.mode == "per_layer"


class LayoutControls:
    """Mutations for the Split Screen page, its card on the Mixer, and the Washout Guards."""

    def __init__(
        self,
        session: TuningSession,
        *,
        bindings: StackBindings | None = None,
        history: EditHistory | None = None,
        on_notification: Callable[[str], None] | None = None,
        before_change: Callable[[], None] = lambda: None,
        on_reordered: Callable[[], None] = lambda: None,
    ) -> None:
        """``before_change`` runs before split screen is switched, so a move under
        way is confirmed first, and ``on_reordered`` after."""
        self.session = session
        self._history = history
        self._notify = on_notification
        self._before_change = before_change
        self._on_reordered = on_reordered
        self._bindings = bindings
        self._per_layer_rolloff = per_layer_rolloff_live(session)
        self._per_layer_chroma = per_layer_chroma_live(session)

    def reconcile(self) -> None:
        """Once a frame: catch per-layer rolloff or chroma boost turning on or off while paused.

        Both passes on each layer are baked into the held layer textures, so
        a paused frame has to be redrawn or restored when one starts or
        stops, whether its row, the mode, Generate, or Undo changed it.
        """
        rolloff = per_layer_rolloff_live(self.session)
        chroma = per_layer_chroma_live(self.session)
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
        """Turn split screen on or off, as one undo step with the change of order
        that goes with it."""
        if mode not in LAYOUT_MODES:
            raise ValueError(f"unknown layout mode: {mode!r}")
        on = mode == "split"
        if on == self.session.layout.split:
            return
        self._before_change()
        if switching_renumbers(self.session, on) and waits_for_take(
            self.session, SWITCH_SPLIT_SCREEN, self._notify
        ):
            return
        label = f"Turn split screen {'on' if on else 'off'}"
        with recording_layer_edit(self._history, label, SPLIT_SCREEN_SCOPE):
            set_split_screen(self.session, on)
        self._on_reordered()

    def set_washout_guards(self, enabled: bool) -> None:
        """Switch every Washout Guard on or off; each keeps its own setting."""
        self.session.layout.washout_guards = bool(enabled)

    def toggle_washout_guards(self) -> None:
        """Switch them from an icon or key, or say why that is refused."""
        if self.session.mixer_locked:
            return
        if not self.session.guards_act:
            if self._notify is not None:
                self._notify(GUARDS_IDLE_REASON)
            return
        self.set_washout_guards(not self.session.layout.washout_guards)

    def step_mode(self, *, delta: int) -> None:
        self.set_mode(step_choice(LAYOUT_MODES, self.session.layout.mode, delta))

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
        layout.transition = step_song_length(
            layout.transition,
            layout.transition_unit,
            forward=forward,
            large=large,
            max_seconds=LAYOUT_TRANSITION_MAX,
        )

    def set_transition_unit(self, unit: SongLengthUnit) -> None:
        """Count the transition in *unit*, keeping its length as near as it goes."""
        layout = self.session.layout
        if unit == layout.transition_unit:
            return
        layout.transition = convert_song_length(
            layout.transition,
            layout.transition_unit,
            unit,
            self.session.song_tempo,
            max_seconds=LAYOUT_TRANSITION_MAX,
        )
        layout.transition_unit = unit

    def step_transition_unit(self, *, delta: int) -> None:
        layout = self.session.layout
        self.set_transition_unit(
            step_choice(SONG_LENGTH_UNITS, layout.transition_unit, delta)
        )

    def step_invert(self, *, forward: bool) -> None:
        self.session.layout.invert = forward

    def step_pattern(self, *, delta: int) -> None:
        layout = self.session.layout
        layout.change_pattern(step_choice(SPLIT_PATTERNS, layout.pattern, delta))

    def set_pattern(self, pattern: SplitPattern) -> None:
        if pattern not in SPLIT_PATTERNS:
            raise ValueError(f"unknown split pattern: {pattern!r}")
        self.session.layout.change_pattern(pattern)

    def set_feather_pct(self, feather_pct: int) -> None:
        self.session.layout.feather_pct = clamp_split_feather_pct(
            feather_pct
        )

    def step_split_blend(self, *, delta: int) -> None:
        """How the split screen, as one layer, goes over what is behind it."""
        layout = self.session.layout
        if not self.session.mixer_locked:
            layout.split_blend_mode = step_choice(
                BLEND_MODES, layout.split_blend_mode, delta
            )

    def set_split_opacity_pct(self, opacity_pct: int) -> None:
        if not self.session.mixer_locked:
            self.session.layout.split_opacity_pct = clamp_split_opacity_pct(opacity_pct)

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
