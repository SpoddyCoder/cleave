"""Live tuning session state and config bootstrap."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Literal

from cleave.config import (
    CleaveConfig,
    TextLayerConfig,
    TimelineConfig,
    TimelineFadeGroupConfig,
)
from cleave.config_schema.editor import (
    DEFAULT_FULL_MIX_AUDIO_GAIN,
    DEFAULT_MIX_BLEND_PCT,
    DEFAULT_STEM_AUDIO_GAIN,
)
from cleave.config_schema.mixer import DEFAULT_MIXER_AUDIO_LINE, DEFAULT_MIXER_LOCKED
from cleave.config_schema.project_render import (
    DEFAULT_HDR_PEAK_NITS,
    DEFAULT_PROJECT_RENDER_FORMAT,
    DEFAULT_PROJECT_RENDER_QUALITY,
    DEFAULT_PROJECT_RENDER_START_SEC,
    DEFAULT_RENDER_FPS,
    DEFAULT_SDR_WHITE_NITS,
    ProjectRenderFormat,
    ProjectRenderQuality,
)
from cleave.config_schema.project_resolution import (
    DEFAULT_RESOLUTION_HEIGHT,
    DEFAULT_RESOLUTION_WIDTH,
)
from cleave.config_schema.layers import (
    DEFAULT_BLEND_MODE,
    DEFAULT_LAYER_ENABLED,
    DEFAULT_EDGE_SOFTNESS_PCT,
    DEFAULT_LAYER_COLOUR,
    DEFAULT_LAYER_LOCKED,
    DEFAULT_LAYER_FOLLOW_STEM,
    DEFAULT_LAYER_IN_SPLIT,
    DEFAULT_LAYER_PLACED,
    DEFAULT_LAYER_PLACEMENT,
    DEFAULT_LAYER_OPACITY,
    DEFAULT_NEW_LAYER_STEM,
    DEFAULT_VISUALIZER_NAME,
    DEFAULT_PRESET_SWITCHING,
    DEFAULT_PRESET_SWITCHING_TRIGGER,
    DEFAULT_PRESET_DURATION,
    DEFAULT_SOFT_CUT_DURATION,
    DEFAULT_HARD_CUT_DURATION,
    DEFAULT_HARD_CUT_SENSITIVITY,
    DEFAULT_HARD_CUT_ENABLED,
    DEFAULT_EASTER_EGG,
    DEFAULT_PRESET_START_CLEAN,
    PresetSwitchingMode,
    PresetSwitchingTrigger,
)
from cleave.layer_order import (
    POST_FX_LINE,
    SPLIT_SCREEN,
    complete_layer_order,
    gathered,
    is_gathered,
    text_layer_key,
    visualizer_slots,
)
from cleave.stem_presence import StemPresenceCache, StemSnap
from cleave.config_schema.render import (
    DEFAULT_RENDER_LAYOUT_LOCKED,
    DEFAULT_RENDER_LAYOUT_SPLIT_BLEND_MODE,
    DEFAULT_RENDER_LAYOUT_SPLIT_OPACITY_PCT,
    DEFAULT_RENDER_LAYOUT_WASHOUT_GUARDS,
    DEFAULT_RENDER_LAYOUT_TRANSITION,
    default_split_density,
    DEFAULT_RENDER_LAYOUT_TRANSITION_UNIT,
    DEFAULT_RENDER_POST_FX_LOCKED,
    DEFAULT_VISUAL_LIMITER_ENABLED,
    DEFAULT_VISUAL_LIMITER_RATIO,
    DEFAULT_VISUAL_LIMITER_RELEASE,
    DEFAULT_VISUAL_LIMITER_THRESHOLD,
    BloomBlend,
    FadeCurve,
    MirrorMode,
    HighlightRolloffApplyMode,
    HighlightRolloffCurve,
    LayoutMode,
    SplitPattern,
    default_chroma_boost_runtime_values,
    default_highlight_rolloff_runtime_values,
    default_render_layout_runtime_values,
    default_render_post_fx_runtime_values,
)
from cleave.config_schema.timeline import (
    DEFAULT_TIMELINE_HARD_CROSSFADE,
    DEFAULT_TIMELINE_SOFT_CROSSFADE,
    DEFAULT_TIMELINE_STEM_HOLD_BARS,
    DEFAULT_TIMELINE_STEM_HOLD_SEC,
    DEFAULT_TIMELINE_STEM_SENSITIVITY,
    DEFAULT_TIMELINE_STEM_SNAP,
    DEFAULT_TIMELINE_HARD_FADES_ENABLED,
    DEFAULT_TIMELINE_SOFT_FADES_ENABLED,
    DEFAULT_TIMELINE_HARD_FADE_IN,
    DEFAULT_TIMELINE_HARD_FADE_OUT,
    DEFAULT_TIMELINE_SOFT_FADE_IN,
    DEFAULT_TIMELINE_SOFT_FADE_OUT,
    DEFAULT_TIMELINE_LOCKED,
    DEFAULT_TIMELINE_BAR_PHASE,
    DEFAULT_TIMELINE_BAR_PHASE_MOVES,
    DEFAULT_TIMELINE_BAR_PHASE_MOVES_OFF_GRID,
    BarPhaseMoves,
    DEFAULT_TIMELINE_MARKER_SNAP,
    DEFAULT_TIMELINE_MARKERS_MOVE_CLIPS,
    DEFAULT_TIMELINE_PLACEMENT_SNAP,
    DEFAULT_TIMELINE_SHOW_BAR_GRID,
    DEFAULT_TIMELINE_FADE_UNIT,
    DEFAULT_TIMELINE_GLIDE,
    DEFAULT_TIMELINE_GLIDE_UNIT,
    DEFAULT_TIMELINE_SHOW_PRESET_NAMES,
    TimelinePlacementSnap,
)
from cleave.stems import DEFAULT_STEM_COUNT, StemSource, stem_sources
from cleave.preset_list_entry import PresetListEntry
from cleave.layer_colour import LayerColour
from cleave.placement import Placement
from cleave.preset_library import PresetCollection
from cleave.preset_playlist import PresetPlaylist, preset_browse_floor
from cleave.projectm_health import PresetFailureNotifyTracker, ProjectMLogNotifyTracker
from cleave.song_length import SongLengthUnit
from cleave.song_markers import SongMarker
from cleave.timeline import (
    ClipGrip,
    SlotCue,
    TimelineLane,
    copy_lane,
    empty_lane,
)
from cleave.viz.clip_selection import EMPTY_SELECTION, ClipSelection
from cleave.viz.layer_problems import PresetHealth
from cleave.viz.timeline_view import StripView
from cleave.blend_modes import BlendMode
from cleave.signals import Signals
from cleave.song_tempo import SongTempo
from cleave.timeline_presets.mask_options import (
    DEFAULT_TIMELINE_PRESET_MASK_CHANGES,
    DEFAULT_TIMELINE_PRESET_MASK_PATTERN,
    TimelinePresetMaskChanges,
    TimelinePresetMaskPattern,
)
from cleave.timeline_presets.mode import (
    DEFAULT_TIMELINE_PRESET_MODE,
    TimelinePresetMode,
)
from cleave.timeline_presets.cue_snap import (
    DEFAULT_TIMELINE_PRESET_CUE_SNAP,
    TimelinePresetCueSnap,
)
from cleave.timeline_presets.density import (
    DEFAULT_TIMELINE_PRESET_DENSITY,
    TimelinePresetDensity,
)
from cleave.timeline_presets.frame_fill import (
    DEFAULT_TIMELINE_PRESET_FRAME_FILL,
    FrameFill,
)
from cleave.timeline_presets.layer_setup import (
    DEFAULT_TIMELINE_PRESET_FULL_OPACITY,
    DEFAULT_TIMELINE_PRESET_SWITCHING,
    TimelinePresetSwitching,
)
from cleave.timeline_presets.repopulate import (
    DEFAULT_TIMELINE_PRESET_REPOPULATE,
    TimelinePresetDirectory,
    TimelinePresetRepopulate,
)
from cleave.timeline_presets.timeline_cuts import (
    DEFAULT_TIMELINE_PRESET_TIMELINE_CUTS,
    TimelinePresetTimelineCuts,
)


@dataclass
class TextLayersRuntime:
    # Front to back. An edit swaps the layer for a changed copy.
    text_layers: list[TextLayerConfig] = field(default_factory=list)
    # Track id and start of the clip last added or edited. Not saved.
    selected_text_clip: tuple[str, float] | None = None


@dataclass
class HighlightRolloffRuntime:
    enabled: bool
    mode: HighlightRolloffApplyMode
    curve: HighlightRolloffCurve
    threshold_pct: int
    ceiling_pct: int
    strength_pct: int
    softness_pct: int


def default_highlight_rolloff_runtime() -> HighlightRolloffRuntime:
    return HighlightRolloffRuntime(**default_highlight_rolloff_runtime_values())


@dataclass
class ChromaBoostRuntime:
    enabled: bool
    mode: str
    variant: str
    amount_pct: int


def default_chroma_boost_runtime() -> ChromaBoostRuntime:
    return ChromaBoostRuntime(**default_chroma_boost_runtime_values())


@dataclass
class FadeSideRuntime:
    start: float
    end: float
    type: FadeCurve


@dataclass
class FadeRuntime:
    enabled: bool
    fade_in: FadeSideRuntime
    fade_out: FadeSideRuntime


@dataclass
class VisualLimiterRuntime:
    enabled: bool = DEFAULT_VISUAL_LIMITER_ENABLED
    threshold: float = DEFAULT_VISUAL_LIMITER_THRESHOLD
    ratio: float = DEFAULT_VISUAL_LIMITER_RATIO
    release: float = DEFAULT_VISUAL_LIMITER_RELEASE


def default_visual_limiter_runtime() -> VisualLimiterRuntime:
    return VisualLimiterRuntime()


@dataclass
class BloomRuntime:
    enabled: bool
    threshold_pct: int
    radius_pct: float
    strength_pct: int
    blend: BloomBlend


@dataclass
class MirrorRuntime:
    enabled: bool
    mode: MirrorMode
    flip: bool
    segments: int
    rotation_deg: int
    spin_deg_per_sec: int
    zoom_pct: int


@dataclass
class ColourRuntime:
    enabled: bool
    brightness_pct: int
    contrast_pct: int
    saturation_pct: int
    hue_deg: int
    temperature_pct: int
    shadows_pct: int
    midtones_pct: int
    highlights_pct: int


@dataclass
class PostFxRuntime:
    fade: FadeRuntime
    bloom: BloomRuntime
    mirror: MirrorRuntime
    colour: ColourRuntime
    locked: bool = DEFAULT_RENDER_POST_FX_LOCKED

    @property
    def any_on(self) -> bool:
        """Whether any effect is switched on."""
        return any(
            effect.enabled for effect in (self.mirror, self.bloom, self.colour, self.fade)
        )


def _fade_runtime_from_values(values: dict[str, Any]) -> FadeRuntime:
    return FadeRuntime(
        enabled=values["enabled"],
        fade_in=FadeSideRuntime(**values["fade_in"]),
        fade_out=FadeSideRuntime(**values["fade_out"]),
    )


def default_post_fx_runtime() -> PostFxRuntime:
    values = default_render_post_fx_runtime_values()
    fade = _fade_runtime_from_values(values.pop("fade"))
    bloom = BloomRuntime(**values.pop("bloom"))
    mirror = MirrorRuntime(**values.pop("mirror"))
    colour = ColourRuntime(**values.pop("colour"))
    return PostFxRuntime(fade=fade, bloom=bloom, mirror=mirror, colour=colour, **values)


@dataclass
class LayoutRuntime:
    mode: LayoutMode
    pattern: SplitPattern
    density: float
    feather_pct: int
    invert: bool
    seed: int
    transition: float = DEFAULT_RENDER_LAYOUT_TRANSITION
    transition_unit: SongLengthUnit = (
        DEFAULT_RENDER_LAYOUT_TRANSITION_UNIT
    )
    split_blend_mode: BlendMode = DEFAULT_RENDER_LAYOUT_SPLIT_BLEND_MODE
    split_opacity_pct: int = DEFAULT_RENDER_LAYOUT_SPLIT_OPACITY_PCT
    locked: bool = DEFAULT_RENDER_LAYOUT_LOCKED
    washout_guards: bool = DEFAULT_RENDER_LAYOUT_WASHOUT_GUARDS
    # All three stand down while ``TuningSession.guards_live`` is off.
    highlight_rolloff: HighlightRolloffRuntime = field(
        default_factory=default_highlight_rolloff_runtime
    )
    chroma_boost: ChromaBoostRuntime = field(default_factory=default_chroma_boost_runtime)
    limiter: VisualLimiterRuntime = field(default_factory=default_visual_limiter_runtime)

    @property
    def split(self) -> bool:
        return self.mode == "split"

    @property
    def split_solid(self) -> bool:
        """Whether the regions of the split screen hide what is behind them."""
        return self.split_blend_mode == "solid" and self.split_opacity_pct >= 100

    def change_pattern(self, pattern: SplitPattern) -> None:
        """Switch to *pattern*; density follows its default unless hand-set."""
        if self.density == default_split_density(self.pattern):
            self.density = default_split_density(pattern)
        self.pattern = pattern


def default_layout_runtime() -> LayoutRuntime:
    values = default_render_layout_runtime_values()
    return LayoutRuntime(
        highlight_rolloff=HighlightRolloffRuntime(**values.pop("highlight_rolloff")),
        chroma_boost=ChromaBoostRuntime(**values.pop("chroma_boost")),
        limiter=VisualLimiterRuntime(**values.pop("limiter")),
        **values,
    )


@dataclass
class TimelineFadeGroupRuntime:
    enabled: bool = DEFAULT_TIMELINE_SOFT_FADES_ENABLED
    fade_in: float = DEFAULT_TIMELINE_SOFT_FADE_IN
    fade_out: float = DEFAULT_TIMELINE_SOFT_FADE_OUT
    fade_unit: SongLengthUnit = DEFAULT_TIMELINE_FADE_UNIT
    crossfade: bool = DEFAULT_TIMELINE_SOFT_CROSSFADE


def default_hard_timeline_fade_group_runtime() -> TimelineFadeGroupRuntime:
    return TimelineFadeGroupRuntime(
        enabled=DEFAULT_TIMELINE_HARD_FADES_ENABLED,
        fade_in=DEFAULT_TIMELINE_HARD_FADE_IN,
        fade_out=DEFAULT_TIMELINE_HARD_FADE_OUT,
        crossfade=DEFAULT_TIMELINE_HARD_CROSSFADE,
    )


def default_soft_timeline_fade_group_runtime() -> TimelineFadeGroupRuntime:
    return TimelineFadeGroupRuntime(
        enabled=DEFAULT_TIMELINE_SOFT_FADES_ENABLED,
        fade_in=DEFAULT_TIMELINE_SOFT_FADE_IN,
        fade_out=DEFAULT_TIMELINE_SOFT_FADE_OUT,
        crossfade=DEFAULT_TIMELINE_SOFT_CROSSFADE,
    )


@dataclass
class TimelineRuntime:
    locked: bool = DEFAULT_TIMELINE_LOCKED
    # The clips of each layer that has its own. One that follows its stem has no
    # lane here: ``row_lanes`` gives every row's, whoever placed its clips.
    lanes: dict[str, TimelineLane] = field(default_factory=dict)
    panel_open: bool = False
    focus_row: int = 0
    armed_slots: set[str] = field(default_factory=set)
    recording: bool = False
    record_buffer: dict[str, list[SlotCue]] = field(default_factory=dict)
    record_baseline: dict[str, float] = field(default_factory=dict)
    record_start_sec: float | None = None
    record_slot_start_sec: dict[str, float] = field(default_factory=dict)
    arm_flash_start_ms: dict[str, int] = field(default_factory=dict)
    clip_selection: ClipSelection = EMPTY_SELECTION
    selected_clip_flash_start_ms: int | None = None
    # Bumped on each new clip selection so the inspector title swipes. Not
    # persisted.
    selected_clip_serial: int = 0
    # Strip control under the mouse: (target, row). Row is None for the
    # corner buttons. Not persisted.
    strip_hover: tuple[str, int | None] | None = None
    # Clip under the mouse: (row, clip start, edge or None for the body).
    # Not persisted.
    strip_hover_clip: tuple[int, float, ClipGrip | None] | None = None
    # Song marker under the mouse, or being dragged. Not persisted.
    strip_hover_marker: int | None = None
    # The row under the pointer, where it has no clip.
    strip_hover_gap: int | None = None
    # Visible time window of the strip (zoom and pan). Not persisted.
    strip_view: StripView = field(default_factory=StripView)
    bar_phase_offset: int = DEFAULT_TIMELINE_BAR_PHASE
    bar_phase_moves: BarPhaseMoves = DEFAULT_TIMELINE_BAR_PHASE_MOVES
    bar_phase_moves_off_grid: bool = DEFAULT_TIMELINE_BAR_PHASE_MOVES_OFF_GRID
    show_bar_grid: bool = DEFAULT_TIMELINE_SHOW_BAR_GRID
    show_preset_names: bool = DEFAULT_TIMELINE_SHOW_PRESET_NAMES
    glide: float = DEFAULT_TIMELINE_GLIDE
    glide_unit: SongLengthUnit = DEFAULT_TIMELINE_GLIDE_UNIT
    stem_sensitivity: int = DEFAULT_TIMELINE_STEM_SENSITIVITY
    stem_hold_bars: int = DEFAULT_TIMELINE_STEM_HOLD_BARS
    stem_hold_sec: float = DEFAULT_TIMELINE_STEM_HOLD_SEC
    stem_snap: StemSnap = DEFAULT_TIMELINE_STEM_SNAP
    placement_snap: TimelinePlacementSnap = DEFAULT_TIMELINE_PLACEMENT_SNAP
    marker_snap: bool = DEFAULT_TIMELINE_MARKER_SNAP
    markers_move_clips: bool = DEFAULT_TIMELINE_MARKERS_MOVE_CLIPS
    # Grid and marker snap to go back to when snap is turned on again
    # (``placement_snap.toggle_snap``). Not persisted.
    last_snap: tuple[TimelinePlacementSnap, bool] = (
        "beat",
        DEFAULT_TIMELINE_MARKER_SNAP,
    )
    timeline_preset_density: TimelinePresetDensity = DEFAULT_TIMELINE_PRESET_DENSITY
    timeline_preset_frame_fill: FrameFill = DEFAULT_TIMELINE_PRESET_FRAME_FILL
    timeline_preset_cue_snap: TimelinePresetCueSnap = DEFAULT_TIMELINE_PRESET_CUE_SNAP
    timeline_preset_timeline_cuts: TimelinePresetTimelineCuts = (
        DEFAULT_TIMELINE_PRESET_TIMELINE_CUTS
    )
    timeline_preset_repopulate: TimelinePresetRepopulate = (
        DEFAULT_TIMELINE_PRESET_REPOPULATE
    )
    # None until the user picks one in the dialog: the default then follows how
    # many favourites they have (``default_timeline_preset_directory``).
    timeline_preset_directory: TimelinePresetDirectory | None = None
    timeline_preset_full_opacity: bool = DEFAULT_TIMELINE_PRESET_FULL_OPACITY
    timeline_preset_switching: TimelinePresetSwitching = (
        DEFAULT_TIMELINE_PRESET_SWITCHING
    )
    timeline_preset_mode: TimelinePresetMode = DEFAULT_TIMELINE_PRESET_MODE
    timeline_preset_mask_pattern: TimelinePresetMaskPattern = (
        DEFAULT_TIMELINE_PRESET_MASK_PATTERN
    )
    timeline_preset_mask_changes: TimelinePresetMaskChanges = (
        DEFAULT_TIMELINE_PRESET_MASK_CHANGES
    )
    hard_cut_fades: TimelineFadeGroupRuntime = field(
        default_factory=default_hard_timeline_fade_group_runtime
    )
    soft_cut_fades: TimelineFadeGroupRuntime = field(
        default_factory=default_soft_timeline_fade_group_runtime
    )

    def in_take(self, slot: str) -> bool:
        """Whether a take is recording over *slot*'s clips now."""
        return self.recording and slot in self.record_baseline


def default_timeline_runtime() -> TimelineRuntime:
    return TimelineRuntime()


@dataclass
class SongMarkerRuntime:
    """Project-scoped song markers held live; not part of viz YAML."""

    markers: list[SongMarker] = field(default_factory=list)
    selected_index: int | None = None
    # Ticks when the selection last changed; the strip flashes it for a while.
    selected_flash_start_ms: int | None = None

    @property
    def times(self) -> list[float]:
        return [m.time for m in self.markers]

    @times.setter
    def times(self, values: list[float]) -> None:
        """Replace markers with standard-typed times (tests and simple loaders)."""
        self.markers = [SongMarker(float(t)) for t in values]


def default_song_marker_runtime() -> SongMarkerRuntime:
    return SongMarkerRuntime()


EditorMode = Literal["visualizer", "preset_curation"]


@dataclass
class ProjectRenderRuntime:
    quality: ProjectRenderQuality = DEFAULT_PROJECT_RENDER_QUALITY
    start_sec: int = DEFAULT_PROJECT_RENDER_START_SEC
    end_sec: int | None = None
    fps: int = DEFAULT_RENDER_FPS
    format: ProjectRenderFormat = DEFAULT_PROJECT_RENDER_FORMAT
    hdr_peak_nits: int = DEFAULT_HDR_PEAK_NITS
    sdr_white_nits: int = DEFAULT_SDR_WHITE_NITS


@dataclass
class ProjectResolutionRuntime:
    width: int = DEFAULT_RESOLUTION_WIDTH
    height: int = DEFAULT_RESOLUTION_HEIGHT


@dataclass
class ProjectRuntime:
    full_mix_audio_gain: float = DEFAULT_FULL_MIX_AUDIO_GAIN
    stem_audio_gain: float = DEFAULT_STEM_AUDIO_GAIN
    resolution: ProjectResolutionRuntime = field(
        default_factory=ProjectResolutionRuntime
    )
    render: ProjectRenderRuntime = field(default_factory=ProjectRenderRuntime)

    def default_audio_gain(self, stem: StemSource) -> float:
        """The default audio gain for a layer driven by *stem*."""
        if stem == "full_mix":
            return self.full_mix_audio_gain
        return self.stem_audio_gain


@dataclass
class SettingsRuntime:
    editor_mode: EditorMode = "visualizer"


@dataclass(frozen=True)
class BrowseSnapshot:
    """A layer's browse folder or collection and position, to put back later."""

    current_dir: Path
    paths: tuple[Path, ...]
    index: int
    collection: PresetCollection | None
    browse_floor: Path


@dataclass
class LayerRuntime:
    playlist: PresetPlaylist
    browse_floor: Path
    stem: StemSource
    opacity_pct: int = int(round(DEFAULT_LAYER_OPACITY * 100))
    effects: dict[str, dict[str, int]] = field(default_factory=dict)
    colour: LayerColour = DEFAULT_LAYER_COLOUR
    blend_mode: BlendMode = DEFAULT_BLEND_MODE[DEFAULT_NEW_LAYER_STEM]
    audio_gain: float = DEFAULT_FULL_MIX_AUDIO_GAIN
    mix_blend_pct: int = DEFAULT_MIX_BLEND_PCT
    enabled: bool = DEFAULT_LAYER_ENABLED
    locked: bool = DEFAULT_LAYER_LOCKED
    # Cleave places the row's clips where the stem plays. While off, the row has
    # its own, in ``timeline.lanes``. Turn it off through ``give_own_clips``.
    follow_stem: bool = DEFAULT_LAYER_FOLLOW_STEM
    # The user's name for it, or empty while it goes by its stem.
    name: str = DEFAULT_VISUALIZER_NAME
    preset_switching: PresetSwitchingMode = DEFAULT_PRESET_SWITCHING
    preset_switching_trigger: PresetSwitchingTrigger = DEFAULT_PRESET_SWITCHING_TRIGGER
    preset_duration: float = DEFAULT_PRESET_DURATION
    soft_cut_duration: float = DEFAULT_SOFT_CUT_DURATION
    hard_cut_duration: float = DEFAULT_HARD_CUT_DURATION
    hard_cut_sensitivity: float = DEFAULT_HARD_CUT_SENSITIVITY
    hard_cut_enabled: bool = DEFAULT_HARD_CUT_ENABLED
    easter_egg: float = DEFAULT_EASTER_EGG
    preset_start_clean: bool = DEFAULT_PRESET_START_CLEAN
    preset_list: list[PresetListEntry] = field(default_factory=list)
    # The box the layer is drawn in while ``placed``; the full frame otherwise.
    # Drawing code reads them through ``layer_placement.placement_at``.
    placed: bool = DEFAULT_LAYER_PLACED
    placement: Placement = DEFAULT_LAYER_PLACEMENT
    edge_softness_pct: int = DEFAULT_EDGE_SOFTNESS_PCT
    # Whether it holds a region while split screen is on. ``split_group`` changes
    # it, since the order of the layers goes with it.
    in_split: bool = DEFAULT_LAYER_IN_SPLIT
    # The layer's own preset (file or folder), saved as ``preset:``. While a
    # list plays (``plays_list``), browsing is a preview and leaves it alone.
    # None means "follow the browse playlist".
    layer_preset: Path | None = None
    # Playing auto-switch preset (panel display); not persisted. Mirrored from
    # StemLayer.auto_preset_path while the live layer map is available.
    auto_preset_path: Path | None = None
    # Browse pause while switching is on; not persisted. Mirrored from
    # StemLayer.switching_paused while the live layer map is available.
    switching_paused: bool = False
    # Switching-list index playing, or resuming after a browse pause; not
    # persisted. Mirrored from the live StemLayer.
    switching_list_index: int | None = None
    # Browse position while switching last ran, put back when a browse pause
    # resumes, so the directory row returns with the switching list; not
    # persisted.
    resume_browse: BrowseSnapshot | None = None
    # Presets whose last load failed on this layer, by preset_failure_key, with
    # libprojectM's reason; not persisted. Mirrored from the live ProjectM.
    failed_presets: dict[str, str] = field(default_factory=dict)
    failed_presets_revision: int = 0

    @property
    def plays_list(self) -> bool:
        """True when switching plays the preset list. With switching off, or on
        with an empty list, the layer plays the preset it browses."""
        return (
            self.preset_switching == "on"
            and self.preset_switching_trigger != "off"
            and bool(self.preset_list)
        )

    def home_folder(self) -> Path | PresetCollection:
        """The folder or collection the layer browses, as saved with the project.

        Browsing during a preview does not move it: it is where the browse
        position goes back to when switching resumes.
        """
        if self.switching_paused and self.resume_browse is not None:
            browse: BrowseSnapshot | PresetPlaylist = self.resume_browse
        else:
            browse = self.playlist
        return browse.collection if browse.collection is not None else browse.current_dir

    def browse_snapshot(self) -> BrowseSnapshot:
        playlist = self.playlist
        return BrowseSnapshot(
            current_dir=playlist.current_dir,
            paths=playlist.paths,
            index=playlist.index,
            collection=playlist.collection,
            browse_floor=self.browse_floor,
        )

    def restore_browse(self, snapshot: BrowseSnapshot) -> None:
        """Put the browse position from *snapshot* back, without loading."""
        playlist = self.playlist
        playlist.replace_with(
            PresetPlaylist(
                current_dir=snapshot.current_dir,
                paths=snapshot.paths,
                index=snapshot.index,
                catalog=playlist.catalog,
                collection=snapshot.collection,
            )
        )
        self.browse_floor = snapshot.browse_floor


@dataclass(frozen=True)
class LayerAudition:
    """A layer shown on its own while the preset browser tries presets on it.

    Only the picture follows it: the strip, recording, and playback keep to
    the mix. Never saved.

    A *borrowed* layer stands in for no layer at all, when the browser opened
    from the preset library: it draws plainly and hears the full mix, and its
    own session state is left alone.
    """

    slot: str
    borrowed: bool = False


@dataclass
class SplitMemory:
    """Orders to go back to, each with the one it was changed to: from before
    split screen was turned on, and from before each visualizer was placed. One
    counts only while the order is still what it was changed to. Never saved."""

    split_on: tuple[tuple[str, ...], tuple[str, ...]] | None = None
    # The visualizers that turning it on left on the other side of the Post-FX
    # line, and so out of it.
    left_out: tuple[str, ...] = ()
    placed: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = field(
        default_factory=dict
    )


@dataclass
class TuningSession:
    # Every layer and the Post-FX line, front to back: see ``cleave.layer_order``.
    # What the list given leaves out is filled in. Only ``set_layer_order`` and
    # the functions that add and remove a layer change it.
    layer_order: list[str]
    layers: dict[str, LayerRuntime] = field(default_factory=dict)
    solo_slot: str | None = None
    audition: LayerAudition | None = None
    text: TextLayersRuntime = field(
        default_factory=TextLayersRuntime
    )
    hold_text: bool = False
    post_fx: PostFxRuntime = field(
        default_factory=default_post_fx_runtime
    )
    post_fx_solo: bool = False
    layout: LayoutRuntime = field(
        default_factory=default_layout_runtime
    )
    timeline: TimelineRuntime = field(default_factory=default_timeline_runtime)
    song_markers: SongMarkerRuntime = field(default_factory=default_song_marker_runtime)
    settings: SettingsRuntime = field(default_factory=SettingsRuntime)
    project: ProjectRuntime = field(default_factory=ProjectRuntime)
    # Holds the Mixer cards and the Washout Guards. The split screen has its own
    # lock, ``layout.locked``.
    mixer_locked: bool = DEFAULT_MIXER_LOCKED
    # The Mixer shows each card's audio line (gain and mix blend).
    mixer_audio_line: bool = DEFAULT_MIXER_AUDIO_LINE
    help_visible: bool = False
    preset_failure_notify_tracker: PresetFailureNotifyTracker = field(
        default_factory=PresetFailureNotifyTracker
    )
    projectm_log_notify_tracker: ProjectMLogNotifyTracker = field(
        default_factory=ProjectMLogNotifyTracker
    )
    # The project's stems plus full_mix (4 or 6 stems); not persisted.
    stem_sources: tuple[StemSource, ...] = stem_sources(DEFAULT_STEM_COUNT)
    # Stems with no sound in this project's audio; not persisted.
    silent_stems: frozenset[StemSource] = frozenset()
    preset_health: PresetHealth = field(default_factory=PresetHealth)
    # The song's beat and bar, for the mask's transition in beats or bars; not persisted.
    song_tempo: SongTempo = field(default_factory=SongTempo)
    # The song's stem envelopes and bars, for layers that follow their stems;
    # not persisted.
    signals: Signals | None = None
    stem_presence: StemPresenceCache = field(default_factory=StemPresenceCache)
    # The same for layers that are off, which only the strip shows. A cache
    # holds one result, so sharing one would rebuild both every frame.
    off_stem_presence: StemPresenceCache = field(default_factory=StemPresenceCache)
    split_memory: SplitMemory = field(default_factory=SplitMemory, repr=False)
    # Per layer that follows its stem and changes preset on each clip: the
    # stem's clips and the preset list, then the clips with the list on them.
    # Kept by ``row_lane``; not persisted.
    dealt_lanes: dict[str, tuple[TimelineLane, list[PresetListEntry], TimelineLane]] = (
        field(default_factory=dict, repr=False)
    )

    def __post_init__(self) -> None:
        self.layer_order = complete_layer_order(
            self.layer_order, (layer.id for layer in self.text.text_layers)
        )
        self.gather_split()

    def gather_split(self) -> None:
        """Bring the visualizers of the split screen together, which a project
        file may have apart."""
        if self.layout.split:
            self.leave_out_of_split()
        self.layer_order[:] = gathered(self.layer_order, self.split_group or ())

    @property
    def split_group(self) -> tuple[str, ...] | None:
        """The visualizers in the split screen, front to back, or None while it is
        off. They are next to each other in ``layer_order``."""
        return self.split_members if self.layout.split else None

    @property
    def split_members(self) -> tuple[str, ...]:
        """The visualizers in the split screen, or while it is off, those that
        turning it on would put in it."""
        members = self._split_candidates()
        return members if self.layout.split else self._on_one_side(members)

    def _split_candidates(self) -> tuple[str, ...]:
        return tuple(
            slot
            for slot in self.layer_z_order
            if (layer := self.layers.get(slot)) is not None
            and layer.in_split
            and not layer.placed
        )

    def _on_one_side(self, slots: tuple[str, ...]) -> tuple[str, ...]:
        """Those of *slots* below the Post-FX line, or all when none is."""
        line = self.layer_order.index(POST_FX_LINE)
        below = tuple(s for s in slots if self.layer_order.index(s) > line)
        return below or slots

    def leave_out_of_split(self) -> tuple[str, ...]:
        """Take out of the split screen the visualizers above the Post-FX line,
        when others that would be in it are below. Without this, bringing them
        together would carry those across the line. Returns the ones taken out."""
        slots = self._split_candidates()
        stay = self._on_one_side(slots)
        left_out = tuple(slot for slot in slots if slot not in stay)
        for slot in left_out:
            self.layers[slot].in_split = False
        return left_out

    @property
    def layer_z_order(self) -> tuple[str, ...]:
        """The visualizers, front to back."""
        return visualizer_slots(self.layer_order)

    @property
    def borrowed_slot(self) -> str | None:
        """The layer lent to the preset browser while it has none of its own."""
        audition = self.audition
        return audition.slot if audition is not None and audition.borrowed else None

    def above_post_fx(self, key: str) -> bool:
        """Whether the layer *key* names is above the Post-FX line, so Post-FX
        and the Washout Guards leave it alone. None is while one preset is judged
        plainly."""
        if not render_sections_active(self) or key not in self.layer_order:
            return False
        order = self.layer_order
        return order.index(key) < order.index(POST_FX_LINE)

    def drawn_layers(self, *, above_post_fx: bool) -> tuple[str, ...]:
        """What is drawn on one side of the Post-FX line, front to back: the row
        keys of the layers, with :data:`SPLIT_SCREEN` in place of the visualizers
        in the split screen. While one preset is judged plainly, the visualizers
        alone, all below the line."""
        if not render_sections_active(self):
            return () if above_post_fx else self.layer_z_order
        line = self.layer_order.index(POST_FX_LINE)
        side = self.layer_order[:line] if above_post_fx else self.layer_order[line + 1 :]
        group = (self.split_group or ()) if self.draws_split else ()
        return tuple(
            SPLIT_SCREEN if group and key == group[0] else key
            for key in side
            if key not in group[1:]
        )

    @property
    def draws_split(self) -> bool:
        """Whether the split screen is drawn. It is not while nobody is in it, nor
        while one preset is judged plainly."""
        return bool(self.split_group) and render_sections_active(self)

    @property
    def split_above_post_fx(self) -> bool:
        """Whether the split screen is above the Post-FX line."""
        group = self.split_group
        return bool(group) and self.above_post_fx(group[0])

    @property
    def behind_split(self) -> tuple[str, ...]:
        """The layers behind the split screen, front to back. Whether it hides
        them is ``layer_visibility.hidden_by_split``."""
        group = self.split_group
        if not group:
            return ()
        after = self.layer_order[self.layer_order.index(group[-1]) + 1 :]
        return tuple(key for key in after if key != POST_FX_LINE)

    def stands_apart(self, slot: str) -> bool:
        """Whether *slot* sits over the picture instead of building it: in a box
        of its own, or above the Post-FX line."""
        return self.layers[slot].placed or self.above_post_fx(slot)

    def layer_in_split(self, slot: str) -> bool:
        """Whether *slot* holds a region of the split screen.

        One left out of it or placed never does: it draws on its own, with its
        own blend mode, opacity, and clip fades, as with split screen off.
        """
        layer = self.layers[slot]
        return self.layout.split and layer.in_split and not layer.placed

    def stacks(self, slot: str) -> bool:
        """Whether *slot* helps build the picture by adding its light to what is
        behind it, or has light added over it, so the frame can wash out. One in
        the split screen does not, nor one behind it while it is solid at full
        opacity, nor one apart from the picture. The limiter dims only these."""
        if self.stands_apart(slot) or self.layer_in_split(slot):
            return False
        covered = self.layout.split_solid and not self.split_above_post_fx
        return not covered or slot not in self.behind_split

    def guarded(self, slot: str) -> bool:
        """Whether the per layer Washout Guards act on *slot*. A placed one counts
        only while no split screen is part of the picture they work on."""
        if self.split_group and not self.split_above_post_fx:
            return self.stacks(slot)
        return not self.above_post_fx(slot)

    @property
    def guards_act(self) -> bool:
        """Whether the Washout Guards have anything to act on. The regions of a
        split never add up, so they need a visualizer over it, or behind it where
        it lets that show. That goes by how the layers are set up and not by the playhead, so the look does not jump
        as clips come and go."""
        return not self.split_group or any(map(self.stacks, self.layer_z_order))

    @property
    def guards_live(self) -> bool:
        """Whether the Washout Guards may run: their switch on, with something to
        act on."""
        return self.layout.washout_guards and self.guards_act

    @property
    def has_bar_grid(self) -> bool:
        """Whether the song's analysis found bars."""
        return self.signals is not None and bool(self.signals.downbeat_times)


def is_preset_curation_mode(editor_mode: str) -> bool:
    return editor_mode == "preset_curation"


def render_sections_active(session: TuningSession) -> bool:
    """False while one preset is judged plainly: in preset curation, and on a
    layer the preset browser borrows. Text, post-FX, and timeline must not
    affect output then."""
    return (
        not is_preset_curation_mode(session.settings.editor_mode)
        and session.borrowed_slot is None
    )


def set_layer_order(session: TuningSession, order: Sequence[str]) -> None:
    """Put the layers and the Post-FX line in *order*, front to back, which has
    each of them once and keeps the split screen together. The text layers' own
    list follows it."""
    if sorted(order) != sorted(session.layer_order):
        raise ValueError(f"not an order of this session's layers: {list(order)}")
    before = list(session.layer_order)
    session.layer_order[:] = order
    if not is_gathered(session.layer_order, session.split_group or ()):
        session.layer_order[:] = before
        raise ValueError(f"an order that breaks up the split screen: {list(order)}")
    place = {key: index for index, key in enumerate(order)}
    session.text.text_layers.sort(key=lambda layer: place[text_layer_key(layer.id)])


def order_before(session: TuningSession, saved: Sequence[str]) -> list[str]:
    """*saved*, the order from before a move began, or the order now when a layer
    has come or gone since."""
    if sorted(saved) == sorted(session.layer_order):
        return list(saved)
    return list(session.layer_order)


def add_text_layer_to_session(
    session: TuningSession, layer: TextLayerConfig, *, behind: str | None = None
) -> None:
    """Add *layer* just behind the one the key *behind* names, or by default
    just above the Post-FX line."""
    order = session.layer_order
    at = order.index(POST_FX_LINE) if behind is None else order.index(behind) + 1
    order.insert(at, text_layer_key(layer.id))
    session.text.text_layers.append(layer)
    set_layer_order(session, list(order))


def remove_text_layer_from_session(
    session: TuningSession, layer: TextLayerConfig
) -> None:
    session.text.text_layers.remove(layer)
    session.layer_order.remove(text_layer_key(layer.id))


def text_layers_runtime_from_cfg(cfg: CleaveConfig) -> TextLayersRuntime:
    return TextLayersRuntime(text_layers=list(cfg.text_layers))


def post_fx_runtime_from_cfg(
    cfg: CleaveConfig,
) -> PostFxRuntime:
    post_fx = cfg.render.post_fx if cfg.render is not None else None
    if post_fx is not None:
        base = default_post_fx_runtime()
        fin = post_fx.fade.fade_in
        fout = post_fx.fade.fade_out
        return replace(
            base,
            locked=post_fx.locked,
            fade=replace(
                base.fade,
                enabled=post_fx.fade.enabled,
                fade_in=replace(
                    base.fade.fade_in,
                    start=fin.start,
                    end=fin.end,
                    type=fin.type,
                ),
                fade_out=replace(
                    base.fade.fade_out,
                    start=fout.start,
                    end=fout.end,
                    type=fout.type,
                ),
            ),
            bloom=BloomRuntime(
                enabled=post_fx.bloom.enabled,
                threshold_pct=post_fx.bloom.threshold_pct,
                radius_pct=post_fx.bloom.radius_pct,
                strength_pct=post_fx.bloom.strength_pct,
                blend=post_fx.bloom.blend,
            ),
            mirror=MirrorRuntime(
                enabled=post_fx.mirror.enabled,
                mode=post_fx.mirror.mode,
                flip=post_fx.mirror.flip,
                segments=post_fx.mirror.segments,
                rotation_deg=post_fx.mirror.rotation_deg,
                spin_deg_per_sec=post_fx.mirror.spin_deg_per_sec,
                zoom_pct=post_fx.mirror.zoom_pct,
            ),
            colour=ColourRuntime(
                enabled=post_fx.colour.enabled,
                brightness_pct=post_fx.colour.brightness_pct,
                contrast_pct=post_fx.colour.contrast_pct,
                saturation_pct=post_fx.colour.saturation_pct,
                hue_deg=post_fx.colour.hue_deg,
                temperature_pct=post_fx.colour.temperature_pct,
                shadows_pct=post_fx.colour.shadows_pct,
                midtones_pct=post_fx.colour.midtones_pct,
                highlights_pct=post_fx.colour.highlights_pct,
            ),
        )
    return default_post_fx_runtime()


def layout_runtime_from_cfg(
    cfg: CleaveConfig,
) -> LayoutRuntime:
    layout = cfg.render.layout if cfg.render is not None else None
    if layout is not None:
        return replace(
            default_layout_runtime(),
            mode=layout.mode,
            locked=layout.locked,
            washout_guards=layout.washout_guards,
            pattern=layout.pattern,
            feather_pct=layout.feather_pct,
            density=layout.density,
            invert=layout.invert,
            transition=layout.transition,
            transition_unit=layout.transition_unit,
            seed=layout.seed,
            split_blend_mode=layout.split_blend_mode,
            split_opacity_pct=layout.split_opacity_pct,
            highlight_rolloff=replace(
                default_highlight_rolloff_runtime(),
                enabled=layout.highlight_rolloff.enabled,
                mode=layout.highlight_rolloff.mode,
                curve=layout.highlight_rolloff.curve,
                threshold_pct=layout.highlight_rolloff.threshold_pct,
                ceiling_pct=layout.highlight_rolloff.ceiling_pct,
                strength_pct=layout.highlight_rolloff.strength_pct,
                softness_pct=layout.highlight_rolloff.softness_pct,
            ),
            chroma_boost=replace(
                default_chroma_boost_runtime(),
                enabled=layout.chroma_boost.enabled,
                mode=layout.chroma_boost.mode,
                variant=layout.chroma_boost.variant,
                amount_pct=layout.chroma_boost.amount_pct,
            ),
            limiter=replace(
                default_visual_limiter_runtime(),
                enabled=layout.limiter.enabled,
                threshold=layout.limiter.threshold,
                ratio=layout.limiter.ratio,
                release=layout.limiter.release,
            ),
        )
    return default_layout_runtime()


def _fade_group_runtime_from_cfg(
    group: TimelineFadeGroupConfig,
) -> TimelineFadeGroupRuntime:
    return TimelineFadeGroupRuntime(
        enabled=group.enabled,
        fade_in=group.fade_in,
        fade_out=group.fade_out,
        fade_unit=group.fade_unit,
        crossfade=group.crossfade,
    )


def timeline_runtime_from_cfg(cfg: CleaveConfig) -> TimelineRuntime:
    timeline = cfg.timeline if cfg.timeline is not None else TimelineConfig()
    return TimelineRuntime(
        locked=timeline.locked,
        lanes={
            slot: copy_lane(cfg.layers[slot].lane or empty_lane())
            for slot in cfg.layer_z_order
            if not cfg.layers[slot].follow_stem
        },
        panel_open=cfg.editor.show_timeline_strip,
        placement_snap=timeline.placement_snap,
        marker_snap=timeline.marker_snap,
        markers_move_clips=timeline.markers_move_clips,
        bar_phase_offset=timeline.bar_phase,
        bar_phase_moves=timeline.bar_phase_moves,
        bar_phase_moves_off_grid=timeline.bar_phase_moves_off_grid,
        show_bar_grid=timeline.show_bar_grid,
        show_preset_names=timeline.show_preset_names,
        glide=timeline.glide,
        glide_unit=timeline.glide_unit,
        stem_sensitivity=timeline.stem_sensitivity,
        stem_hold_bars=timeline.stem_hold_bars,
        stem_hold_sec=timeline.stem_hold_sec,
        stem_snap=timeline.stem_snap,
        hard_cut_fades=_fade_group_runtime_from_cfg(timeline.cuts.hard),
        soft_cut_fades=_fade_group_runtime_from_cfg(timeline.cuts.soft),
    )


def _audio_gain(cfg: CleaveConfig, slot: str) -> float:
    layer = cfg.layers[slot]
    if layer.audio_gain is not None:
        return layer.audio_gain
    if layer.stem == "full_mix":
        return cfg.full_mix_audio_gain
    return cfg.stem_audio_gain


def set_layer_stem(
    project: ProjectRuntime, layer: LayerRuntime, stem: StemSource
) -> bool:
    """Drive *layer* from *stem*; True when its audio gain changed too.

    A layer whose gain is its old source's default moves to the new source's
    default. A gain the user set stays.
    """
    following = layer.audio_gain == project.default_audio_gain(layer.stem)
    layer.stem = stem
    if not following:
        return False
    gain = project.default_audio_gain(stem)
    if gain == layer.audio_gain:
        return False
    layer.audio_gain = gain
    return True


_active_stem_sources: tuple[StemSource, ...] = stem_sources(DEFAULT_STEM_COUNT)


def active_stem_sources() -> tuple[StemSource, ...]:
    """Stem choices of the session built last (one live project per process)."""
    return _active_stem_sources


def session_from_cfg(
    cfg: CleaveConfig,
    playlists: dict[str, PresetPlaylist],
) -> TuningSession:
    global _active_stem_sources
    preset_root = cfg.paths.preset_root
    _active_stem_sources = stem_sources(cfg.stem_count)
    return TuningSession(
        stem_sources=_active_stem_sources,
        layer_order=list(cfg.layer_order),
        text=text_layers_runtime_from_cfg(cfg),
        post_fx=post_fx_runtime_from_cfg(cfg),
        layout=layout_runtime_from_cfg(cfg),
        timeline=timeline_runtime_from_cfg(cfg),
        mixer_audio_line=cfg.mixer_audio_line,
        mixer_locked=cfg.mixer_locked,
        project=ProjectRuntime(
            full_mix_audio_gain=cfg.full_mix_audio_gain,
            stem_audio_gain=cfg.stem_audio_gain,
            resolution=ProjectResolutionRuntime(
                width=cfg.resolution_width,
                height=cfg.resolution_height,
            ),
            render=ProjectRenderRuntime(
                fps=cfg.render_fps,
                quality=cfg.render_quality,
                format=cfg.render_format,
                hdr_peak_nits=cfg.render_hdr_peak_nits,
                sdr_white_nits=cfg.render_sdr_white_nits,
            ),
        ),
        layers={
            slot: LayerRuntime(
                playlist=playlists[slot],
                layer_preset=playlists[slot].anchor,
                browse_floor=preset_browse_floor(
                    layer_cfg.preset_folder
                    if isinstance(layer_cfg.preset_folder, Path)
                    else layer_cfg.preset,
                    preset_root,
                ),
                stem=layer_cfg.stem,
                opacity_pct=int(layer_cfg.opacity * 100),
                effects={
                    effect_id: dict(drivers)
                    for effect_id, drivers in layer_cfg.effects.items()
                },
                colour=layer_cfg.colour,
                blend_mode=layer_cfg.blend_mode,
                audio_gain=_audio_gain(cfg, slot),
                mix_blend_pct=layer_cfg.mix_blend_pct,
                enabled=layer_cfg.enabled,
                locked=layer_cfg.locked,
                follow_stem=layer_cfg.follow_stem,
                name=layer_cfg.name,
                preset_switching=layer_cfg.preset_switching,
                preset_switching_trigger=layer_cfg.preset_switching_trigger,
                preset_duration=layer_cfg.preset_duration,
                soft_cut_duration=layer_cfg.soft_cut_duration,
                hard_cut_duration=layer_cfg.hard_cut_duration,
                hard_cut_sensitivity=layer_cfg.hard_cut_sensitivity,
                hard_cut_enabled=layer_cfg.hard_cut_enabled,
                easter_egg=layer_cfg.easter_egg,
                preset_start_clean=layer_cfg.preset_start_clean,
                preset_list=list(layer_cfg.preset_switching_list),
                placed=layer_cfg.placed,
                placement=layer_cfg.placement,
                edge_softness_pct=layer_cfg.edge_softness_pct,
                in_split=layer_cfg.in_split,
            )
            for slot, layer_cfg in cfg.layers.items()
        },
    )


def add_layer_to_session(
    session: TuningSession,
    slot: str,
    runtime: LayerRuntime,
) -> None:
    """Add it behind every other layer, or to the front of the split screen."""
    group = session.split_group
    session.layers[slot] = runtime
    at = session.layer_order.index(group[0]) if group else len(session.layer_order)
    session.layer_order.insert(at, slot)


def new_layer_runtime(
    slot: str,
    playlist: PresetPlaylist,
    preset_root: Path,
    audio_gain: float,
    stem: StemSource = DEFAULT_NEW_LAYER_STEM,
    name: str = "",
) -> LayerRuntime:
    """Session runtime for a newly added layer (not YAML LayerConfig)."""
    del slot
    preset = playlist.current if playlist.current is not None else preset_root
    return LayerRuntime(
        playlist=playlist,
        layer_preset=playlist.anchor,
        browse_floor=preset_browse_floor(preset, preset_root),
        name=name,
        stem=stem,
        audio_gain=audio_gain,
        blend_mode=DEFAULT_BLEND_MODE[stem],
    )


def remove_layer_from_session(session: TuningSession, slot: str) -> None:
    session.layer_order.remove(slot)
    del session.layers[slot]
    session.timeline.lanes.pop(slot, None)
    session.timeline.record_buffer.pop(slot, None)
    if session.solo_slot == slot:
        session.solo_slot = None
    if session.audition is not None and session.audition.slot == slot:
        session.audition = None
