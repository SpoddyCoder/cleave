"""Live layer sync handlers for tuning controls."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from cleave.stems import StemSource
from cleave.preset_playlist import PresetPlaylist


@dataclass(frozen=True)
class LiveLayerBindings:
    on_preset_change: Callable[[str, PresetPlaylist], None]
    on_preset_reload: Callable[[str, PresetPlaylist], None]
    on_preset_switching_change: Callable[[str], None]
    on_switching_resume: Callable[[str], None]
    lock_preset_for_modal: Callable[[str], None]
    unlock_preset_after_modal: Callable[[str], None]
    on_stem_change: Callable[[str, StemSource], None]
    on_opacity_change: Callable[[str, int], None]
    on_layer_enabled_change: Callable[[str, bool], None]
    on_timeline_enabled_change: Callable[[], None]
    on_solo_change: Callable[[], None]
    on_audition_change: Callable[[], None]
    on_borrow_preset: Callable[[str, Path], None]
    on_borrow_end: Callable[[str, bool], None]
    on_audio_gain_change: Callable[[str, float], None]
    on_seek: Callable[[float], None]
