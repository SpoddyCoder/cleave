"""Stem layer data class."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from cleave.gl_compositor import LayerFbo
from cleave.preset_playlist import PresetPlaylist
from cleave.preset_rotation import PresetRotation
from cleave.projectm import ProjectM
from cleave.projectm_playlist import ProjectMPlaylist


@dataclass
class StemLayer:
    slot: str
    pm: ProjectM
    fbo: LayerFbo
    playlist: PresetPlaylist
    projectm_playlist: ProjectMPlaylist | None = None
    auto_preset_path: Path | None = None
    visibility_level: float = 1.0
    limiter_gain: float = 1.0
    preset_rotation: PresetRotation | None = None
    list_switch_index: int = 0
    switching_paused: bool = False
    # projectM trigger: list index to resume at when browsing ends the pause.
    resume_list_index: int | None = None
    # The preset browser borrowed the layer, and that is what paused switching.
    paused_by_borrow: bool = False
    # The canvas changed shape, so a paused frame must redraw its held picture,
    # which would otherwise show squashed.
    reshaped: bool = False
    # Whether the per layer Washout Guards worked on the picture last drawn: a
    # layer above the Post-FX line goes without.
    guarded: bool = True
