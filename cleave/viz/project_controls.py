"""Project menu mutations for live tuning."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from cleave.config_schema.editor import clamp_audio_gain
from cleave.config_schema.project_resolution import (
    RESOLUTION_STEP,
    RESOLUTION_STEP_LARGE,
    clamp_resolution_height,
    clamp_resolution_width,
)
from cleave.viz.session import TuningSession

if TYPE_CHECKING:
    from cleave.viz.live_layer_bindings import LiveLayerBindings

_AUDIO_GAIN_STEP = 0.1
_AUDIO_GAIN_LARGE_STEP = 0.5


class ProjectControls:
    """Mutations for the Project > Settings page and the compositor format."""

    def __init__(
        self,
        session: TuningSession,
        *,
        on_compositor_format_changed: Callable[[], None] | None = None,
        get_layer_bindings: Callable[[], LiveLayerBindings | None] | None = None,
    ) -> None:
        self.session = session
        self._on_compositor_format_changed = on_compositor_format_changed
        self._get_layer_bindings = get_layer_bindings

    def adjust_full_mix_audio_gain(self, *, forward: bool, large: bool) -> None:
        self.set_full_mix_audio_gain(
            self.session.project.full_mix_audio_gain + _gain_delta(forward, large)
        )

    def set_full_mix_audio_gain(self, value: float) -> None:
        self._set_default_audio_gain(full_mix=True, value=value)

    def adjust_stem_audio_gain(self, *, forward: bool, large: bool) -> None:
        self.set_stem_audio_gain(
            self.session.project.stem_audio_gain + _gain_delta(forward, large)
        )

    def set_stem_audio_gain(self, value: float) -> None:
        self._set_default_audio_gain(full_mix=False, value=value)

    def _set_default_audio_gain(self, *, full_mix: bool, value: float) -> None:
        """Set a default; layers on that source still at the old one follow it."""
        project = self.session.project
        gain = clamp_audio_gain(value)
        old = project.full_mix_audio_gain if full_mix else project.stem_audio_gain
        if gain == old:
            return
        if full_mix:
            project.full_mix_audio_gain = gain
        else:
            project.stem_audio_gain = gain
        bindings = (
            self._get_layer_bindings() if self._get_layer_bindings is not None else None
        )
        for slot in self.session.layer_z_order:
            layer = self.session.layers[slot]
            if (layer.stem == "full_mix") != full_mix or layer.audio_gain != old:
                continue
            layer.audio_gain = gain
            if bindings is not None:
                bindings.on_audio_gain_change(slot, gain)

    def set_compositor_hdr(self, enabled: bool) -> None:
        project = self.session.project
        if project.compositor_hdr == enabled:
            return
        project.compositor_hdr = enabled
        if self._on_compositor_format_changed is not None:
            self._on_compositor_format_changed()

    def adjust_width(self, *, forward: bool, large: bool) -> None:
        step = RESOLUTION_STEP_LARGE if large else RESOLUTION_STEP
        delta = step if forward else -step
        self.set_width(self.session.project.resolution.width + delta)

    def set_width(self, width: int | float) -> None:
        self.session.project.resolution.width = clamp_resolution_width(width)

    def adjust_height(self, *, forward: bool, large: bool) -> None:
        step = RESOLUTION_STEP_LARGE if large else RESOLUTION_STEP
        delta = step if forward else -step
        self.set_height(self.session.project.resolution.height + delta)

    def set_height(self, height: int | float) -> None:
        self.session.project.resolution.height = clamp_resolution_height(height)


def _gain_delta(forward: bool, large: bool) -> float:
    step = _AUDIO_GAIN_LARGE_STEP if large else _AUDIO_GAIN_STEP
    return step if forward else -step
