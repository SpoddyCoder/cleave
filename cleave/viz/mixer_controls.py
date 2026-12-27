"""Layout > Mixer: each layer's blend mode, opacity, solo, and mute in one place."""

from __future__ import annotations

from dataclasses import dataclass

from cleave.blend_modes import BlendMode
from cleave.viz.layer_mutations import LayerMutations
from cleave.viz.layer_visibility import (
    timeline_blend_at,
    stem_presence_applies,
    stem_presence_playing,
    timeline_drives_level,
    timeline_level_multiplier,
)
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_spec import section_lock_blocks_mutation
from cleave.viz.session import TuningSession


@dataclass(frozen=True)
class MixerChannelState:
    """What one mixer card shows beyond the layer's own settings."""

    # Opacity times the clip level while the timeline drives the layer; None otherwise.
    level_pct: int | None
    # The clip's blend mode at the playhead; None keeps the layer's own.
    clip_blend: str | None
    # The user has hidden the layer: its switch, or a timeline override that hides it.
    muted: bool
    # M holds a timeline override.
    mute_override: bool
    # The layer follows its stem, which is quiet at the playhead, so it is out.
    stem_out: bool = False


def mixer_channel_state(
    session: TuningSession, slot: str, t_sec: float
) -> MixerChannelState:
    """The mixer card state for *slot* at song time *t_sec*."""
    layer = session.layers[slot]
    tl = session.timeline
    level_pct: int | None = None
    clip_blend: str | None = None
    if timeline_drives_level(session, slot):
        level = timeline_level_multiplier(session, slot, t_sec)
        level_pct = round(layer.opacity_pct * level)
        clip_blend = timeline_blend_at(session, slot, t_sec)
    if tl.enabled:
        overridden = slot in tl.override_slots
        muted = overridden and not tl.override_visible.get(slot, True)
        return MixerChannelState(level_pct, clip_blend, muted, overridden)
    stem_out = stem_presence_applies(session, slot) and not stem_presence_playing(
        session, slot, t_sec
    )
    return MixerChannelState(
        level_pct, clip_blend, not layer.enabled, False, stem_out=stem_out
    )


class MixerControls:
    """Edits from the mixer cards, refused while the Layout or the layer is locked.

    Blend mode and opacity are refused for a layer in the split too, which uses
    it at full opacity with screen blend; audio gain is not. A placed layer
    keeps its own.
    """

    def __init__(
        self,
        session: TuningSession,
        layer_mutations: LayerMutations,
    ) -> None:
        self.session = session
        self._layer_mutations = layer_mutations

    def _locked(self, slot: str) -> bool:
        return section_lock_blocks_mutation(
            self.session, RowDescriptor(RowKind.MIXER_CHANNEL, slot=slot)
        )

    def _in_split(self, slot: str) -> bool:
        return self.session.layer_in_split(slot)

    def set_opacity(self, slot: str, pct: int) -> None:
        if not self._locked(slot) and not self._in_split(slot):
            self._layer_mutations.set_opacity(slot, pct)

    def step_opacity(self, slot: str, delta: int) -> None:
        self.set_opacity(slot, self.session.layers[slot].opacity_pct + delta)

    def set_audio_gain(self, slot: str, value: float) -> None:
        """The audio meter's handle; gain feeds the preset under split too."""
        if not self._locked(slot):
            self._layer_mutations.set_audio_gain(slot, value)

    def toggle_audio_line(self) -> None:
        """Show or hide the audio line (gain and mix blend) on every card."""
        self.session.mixer_audio_line = not self.session.mixer_audio_line

    def set_mix_blend(self, slot: str, pct: float) -> None:
        """The audio line's mix fader; it feeds the preset under split too."""
        if not self._locked(slot):
            self._layer_mutations.set_mix_blend(slot, pct)

    def step_blend(self, slot: str, delta: int) -> None:
        if not self._locked(slot) and not self._in_split(slot):
            self._layer_mutations.step_blend(slot, delta=delta)

    def _stacked_slots(self) -> list[str]:
        """The layers that use their own blend mode and opacity: all but those
        in the split."""
        return [slot for slot in self.session.layers if not self._in_split(slot)]

    def set_all_refusal(self) -> str | None:
        """Why Set all to cannot change any layer, or None when it can."""
        stacked = self._stacked_slots()
        if not stacked:
            return "Split uses every layer at full opacity with screen blend"
        if all(self._locked(slot) for slot in stacked):
            return "Locked: unlock Layout and the layers to change"
        return None

    def set_blend_all(self, mode: BlendMode) -> None:
        """Give every unlocked layer *mode*, but those in the split."""
        for slot in self._stacked_slots():
            if not self._locked(slot):
                self._layer_mutations.set_blend(slot, mode)

    def set_opacity_all(self, pct: int) -> None:
        """Give every unlocked layer *pct* opacity, but those in the split."""
        for slot in self.session.layers:
            self.set_opacity(slot, pct)

    def shared_blend(self) -> BlendMode | None:
        """The blend mode of every layer Set all to changes, or None when they differ."""
        modes = {self.session.layers[slot].blend_mode for slot in self._stacked_slots()}
        return next(iter(modes)) if len(modes) == 1 else None

    def shared_opacity(self) -> int | None:
        """The opacity of every layer Set all to changes, or None when they differ."""
        levels = {self.session.layers[slot].opacity_pct for slot in self._stacked_slots()}
        return next(iter(levels)) if len(levels) == 1 else None

    def toggle_solo(self, slot: str) -> None:
        """Solo plays one layer on its own, so the locks do not hold it."""
        if self.session.solo_slot == slot:
            self._layer_mutations.exit_solo(slot)
        else:
            self._layer_mutations.enter_solo(slot)

    def toggle_mute(self, slot: str) -> None:
        """Hide or show *slot*.

        With the timeline off this is the layer's switch. With it on, muting
        holds a hidden override and unmuting hands the layer back to the timeline.
        """
        if self._locked(slot):
            return
        tl = self.session.timeline
        if not tl.enabled:
            layer = self.session.layers[slot]
            self._layer_mutations.set_enabled(slot, not layer.enabled)
            return
        muted = slot in tl.override_slots and not tl.override_visible.get(slot, True)
        self._layer_mutations.set_timeline_mute(slot, not muted)
