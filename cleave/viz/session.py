"""Live tuning session state and config bootstrap."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Literal

from cleave.config import (
    CleaveConfig,
    RenderOverlayAnimationType,
    RenderOverlaySlideDirection,
    RenderTextLayerConfig,
    TimelineFadeGroupConfig,
)
from cleave.config_schema.render.overlays import RenderOverlayAnimationEasing
from cleave.config_schema.editor import (
    DEFAULT_FULL_MIX_AUDIO_GAIN,
    DEFAULT_MIX_BLEND_PCT,
    DEFAULT_STEM_AUDIO_GAIN,
)
from cleave.config_schema.mixer import DEFAULT_MIXER_AUDIO_LINE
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
    DEFAULT_LAYER_PLACED,
    DEFAULT_LAYER_PLACEMENT,
    DEFAULT_LAYER_OPACITY,
    DEFAULT_NEW_LAYER_STEM,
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
from cleave.stem_presence import StemPresenceCache, StemSnap
from cleave.config_schema.render import (
    DEFAULT_RENDER_OVERLAYS_LOCKED,
    DEFAULT_RENDER_LAYOUT_LOCKED,
    DEFAULT_RENDER_LAYOUT_WASHOUT_GUARDS,
    DEFAULT_RENDER_LAYOUT_TRANSITION,
    default_split_density,
    DEFAULT_RENDER_LAYOUT_TRANSITION_UNIT,
    DEFAULT_RENDER_LAYOUT_AUTO_VISIBILITY,
    DEFAULT_RENDER_LAYOUT_STEM_SENSITIVITY,
    DEFAULT_RENDER_LAYOUT_STEM_HOLD_BARS,
    DEFAULT_RENDER_LAYOUT_STEM_HOLD_SEC,
    DEFAULT_RENDER_LAYOUT_STEM_SNAP,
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
    default_render_overlay_animation_runtime_values,
    default_render_overlay_card_runtime_values,
    default_render_overlay_closing_animation_runtime_values,
    default_render_overlays_runtime_values,
    default_render_layout_runtime_values,
    default_render_post_fx_runtime_values,
)
from cleave.config_schema.timeline import (
    DEFAULT_TIMELINE_HARD_CROSSFADE,
    DEFAULT_TIMELINE_SOFT_CROSSFADE,
    DEFAULT_TIMELINE_ENABLED,
    DEFAULT_TIMELINE_FADES_ENABLED,
    DEFAULT_TIMELINE_HARD_FADE_IN,
    DEFAULT_TIMELINE_HARD_FADE_OUT,
    DEFAULT_TIMELINE_SOFT_FADE_IN,
    DEFAULT_TIMELINE_SOFT_FADE_OUT,
    DEFAULT_TIMELINE_LOCKED,
    DEFAULT_TIMELINE_BAR_PHASE,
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
from cleave.placement import CardPlacement, Placement
from cleave.preset_library import PresetCollection
from cleave.preset_playlist import PresetPlaylist, preset_browse_floor
from cleave.projectm_health import PresetFailureNotifyTracker, ProjectMLogNotifyTracker
from cleave.song_length import SongLengthUnit
from cleave.song_markers import SongMarker
from cleave.timeline import ClipGrip, SlotCue, TimelineLane, copy_lane, empty_lane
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
class OverlayAnimationRuntime:
    type: RenderOverlayAnimationType
    slide_direction: RenderOverlaySlideDirection
    duration: float
    easing: RenderOverlayAnimationEasing
    appear_at: float
    display_time: float


@dataclass
class OverlayClosingAnimationRuntime:
    type: RenderOverlayAnimationType
    slide_direction: RenderOverlaySlideDirection
    duration: float
    easing: RenderOverlayAnimationEasing
    ends_at: float | None
    display_time: float


def default_overlay_animation_runtime() -> OverlayAnimationRuntime:
    return OverlayAnimationRuntime(
        **default_render_overlay_animation_runtime_values()
    )


def default_overlay_closing_animation_runtime() -> (
    OverlayClosingAnimationRuntime
):
    return OverlayClosingAnimationRuntime(
        **default_render_overlay_closing_animation_runtime_values()
    )


@dataclass
class OverlayCardRuntime:
    enabled: bool
    placement: CardPlacement
    title_font_size: int
    title_font: str
    title_margin_bottom: int
    body_font_size: int
    body_font: str
    body_content: str
    opacity_pct: int
    border_width: int
    title_content: str
    title_colour: tuple[int, int, int]
    title_background_colour: tuple[int, int, int] | None
    body_colour: tuple[int, int, int]
    body_background_colour: tuple[int, int, int] | None
    background_colour: tuple[int, int, int]
    background_padding: int
    border_colour: tuple[int, int, int]
    animation: OverlayAnimationRuntime | OverlayClosingAnimationRuntime


@dataclass
class OverlaysRuntime:
    opening_card: OverlayCardRuntime
    closing_card: OverlayCardRuntime
    # Front to back. An edit swaps the layer for a changed copy.
    text_layers: list[RenderTextLayerConfig] = field(default_factory=list)
    # Track id and start of the clip last added or edited. Not saved.
    selected_text_clip: tuple[str, float] | None = None
    locked: bool = DEFAULT_RENDER_OVERLAYS_LOCKED


def _card_runtime_from_values(values: dict[str, Any]) -> OverlayCardRuntime:
    values = dict(values)
    animation_values = dict(values.pop("animation"))
    if "appear_at" in animation_values:
        animation: OverlayAnimationRuntime | OverlayClosingAnimationRuntime = (
            OverlayAnimationRuntime(**animation_values)
        )
    else:
        animation = OverlayClosingAnimationRuntime(**animation_values)
    return OverlayCardRuntime(animation=animation, **values)


def default_overlay_card_runtime(
    *, closing: bool = False
) -> OverlayCardRuntime:
    return _card_runtime_from_values(
        default_render_overlay_card_runtime_values(closing=closing)
    )


def default_overlays_runtime() -> OverlaysRuntime:
    values = default_render_overlays_runtime_values()
    return OverlaysRuntime(
        opening_card=_card_runtime_from_values(dict(values["opening_card"])),
        closing_card=_card_runtime_from_values(dict(values["closing_card"])),
        locked=values["locked"],
    )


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
    locked: bool = DEFAULT_RENDER_LAYOUT_LOCKED
    washout_guards: bool = DEFAULT_RENDER_LAYOUT_WASHOUT_GUARDS
    auto_visibility: bool = DEFAULT_RENDER_LAYOUT_AUTO_VISIBILITY
    stem_sensitivity: int = DEFAULT_RENDER_LAYOUT_STEM_SENSITIVITY
    stem_hold_bars: int = DEFAULT_RENDER_LAYOUT_STEM_HOLD_BARS
    stem_hold_sec: float = DEFAULT_RENDER_LAYOUT_STEM_HOLD_SEC
    stem_snap: StemSnap = DEFAULT_RENDER_LAYOUT_STEM_SNAP
    # Stack only: all three stand down while the layout is split or the
    # Washout Guards are off.
    highlight_rolloff: HighlightRolloffRuntime = field(
        default_factory=default_highlight_rolloff_runtime
    )
    chroma_boost: ChromaBoostRuntime = field(default_factory=default_chroma_boost_runtime)
    limiter: VisualLimiterRuntime = field(default_factory=default_visual_limiter_runtime)

    @property
    def split(self) -> bool:
        return self.mode == "split"

    @property
    def guards_live(self) -> bool:
        """Whether the Washout Guards may run: stack, with their switch on."""
        return self.washout_guards and not self.split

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
    enabled: bool = DEFAULT_TIMELINE_FADES_ENABLED
    fade_in: float = DEFAULT_TIMELINE_SOFT_FADE_IN
    fade_out: float = DEFAULT_TIMELINE_SOFT_FADE_OUT
    fade_unit: SongLengthUnit = DEFAULT_TIMELINE_FADE_UNIT
    crossfade: bool = DEFAULT_TIMELINE_SOFT_CROSSFADE


def default_hard_timeline_fade_group_runtime() -> TimelineFadeGroupRuntime:
    return TimelineFadeGroupRuntime(
        fade_in=DEFAULT_TIMELINE_HARD_FADE_IN,
        fade_out=DEFAULT_TIMELINE_HARD_FADE_OUT,
        crossfade=DEFAULT_TIMELINE_HARD_CROSSFADE,
    )


def default_soft_timeline_fade_group_runtime() -> TimelineFadeGroupRuntime:
    return TimelineFadeGroupRuntime(
        fade_in=DEFAULT_TIMELINE_SOFT_FADE_IN,
        fade_out=DEFAULT_TIMELINE_SOFT_FADE_OUT,
        crossfade=DEFAULT_TIMELINE_SOFT_CROSSFADE,
    )


@dataclass
class TimelineRuntime:
    enabled: bool = DEFAULT_TIMELINE_ENABLED
    locked: bool = DEFAULT_TIMELINE_LOCKED
    lanes: dict[str, TimelineLane] = field(default_factory=dict)
    panel_open: bool = False
    focus_row: int = 0
    armed_slots: set[str] = field(default_factory=set)
    recording: bool = False
    record_buffer: dict[str, list[SlotCue]] = field(default_factory=dict)
    record_baseline: dict[str, float] = field(default_factory=dict)
    record_start_sec: float | None = None
    record_slot_start_sec: dict[str, float] = field(default_factory=dict)
    record_high_water_mark: float | None = None
    override_slots: set[str] = field(default_factory=set)
    override_visible: dict[str, bool] = field(default_factory=dict)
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
    # The row and time under the pointer where the row has no clip.
    strip_hover_gap: tuple[int, float] | None = None
    # Visible time window of the strip (zoom and pan). Not persisted.
    strip_view: StripView = field(default_factory=StripView)
    bar_phase_offset: int = DEFAULT_TIMELINE_BAR_PHASE
    show_bar_grid: bool = DEFAULT_TIMELINE_SHOW_BAR_GRID
    show_preset_names: bool = DEFAULT_TIMELINE_SHOW_PRESET_NAMES
    glide: float = DEFAULT_TIMELINE_GLIDE
    glide_unit: SongLengthUnit = DEFAULT_TIMELINE_GLIDE_UNIT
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
class TuningSession:
    layer_z_order: list[str]
    layers: dict[str, LayerRuntime] = field(default_factory=dict)
    solo_slot: str | None = None
    audition: LayerAudition | None = None
    overlays: OverlaysRuntime = field(
        default_factory=default_overlays_runtime
    )
    overlay_preview: bool = False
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
    # Layout > Mixer shows each card's audio line (gain and mix blend).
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

    @property
    def borrowed_slot(self) -> str | None:
        """The layer lent to the preset browser while it has none of its own."""
        audition = self.audition
        return audition.slot if audition is not None and audition.borrowed else None

    def layer_in_split(self, slot: str) -> bool:
        """Whether *slot* fills a region of the split layout.

        A placed layer never does: it sits in its box over the regions, with
        its own blend mode, opacity, and clip fades, as in stack.
        """
        return self.layout.split and not self.layers[slot].placed

    @property
    def has_bar_grid(self) -> bool:
        """Whether the song's analysis found bars."""
        return self.signals is not None and bool(self.signals.downbeat_times)


def _card_runtime_from_cfg(card: Any) -> OverlayCardRuntime:
    anim = card.animation
    if hasattr(anim, "appear_at"):
        animation: OverlayAnimationRuntime | OverlayClosingAnimationRuntime = (
            replace(
                default_overlay_animation_runtime(),
                type=anim.type,
                slide_direction=anim.slide_direction,
                duration=anim.duration,
                easing=anim.easing,
                appear_at=anim.appear_at,
                display_time=anim.display_time,
            )
        )
        closing = False
    else:
        animation = replace(
            default_overlay_closing_animation_runtime(),
            type=anim.type,
            slide_direction=anim.slide_direction,
            duration=anim.duration,
            easing=anim.easing,
            ends_at=anim.ends_at,
            display_time=anim.display_time,
        )
        closing = True
    return replace(
        default_overlay_card_runtime(closing=closing),
        enabled=card.enabled,
        placement=card.placement,
        title_font_size=card.title.font_size,
        title_font=card.title.font,
        title_margin_bottom=card.title.margin_bottom,
        body_font_size=card.body.font_size,
        body_font=card.body.font,
        body_content=card.body.content,
        opacity_pct=int(round(card.background.opacity * 100)),
        border_width=card.background.border.width,
        title_content=card.title.content,
        title_colour=card.title.colour,
        title_background_colour=card.title.background_colour,
        body_colour=card.body.colour,
        body_background_colour=card.body.background_colour,
        background_colour=card.background.colour,
        background_padding=card.background.padding,
        border_colour=card.background.border.colour,
        animation=animation,
    )


def overlays_runtime_from_cfg(cfg: CleaveConfig) -> OverlaysRuntime:
    overlays = cfg.render.overlays if cfg.render is not None else None
    if overlays is not None:
        return replace(
            default_overlays_runtime(),
            opening_card=_card_runtime_from_cfg(overlays.opening_card),
            closing_card=_card_runtime_from_cfg(overlays.closing_card),
            text_layers=list(overlays.text_layers),
            locked=overlays.locked,
        )
    return default_overlays_runtime()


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
            auto_visibility=layout.auto_visibility,
            stem_sensitivity=layout.stem_sensitivity,
            stem_hold_bars=layout.stem_hold_bars,
            stem_hold_sec=layout.stem_hold_sec,
            stem_snap=layout.stem_snap,
            seed=layout.seed,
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
    timeline = cfg.timeline
    enabled = True if timeline is None else timeline.enabled
    locked = False if timeline is None else timeline.locked
    source_lanes = {} if timeline is None else timeline.lanes
    cuts = None if timeline is None else timeline.cuts
    placement_snap = (
        DEFAULT_TIMELINE_PLACEMENT_SNAP
        if timeline is None
        else timeline.placement_snap
    )
    marker_snap = (
        DEFAULT_TIMELINE_MARKER_SNAP if timeline is None else timeline.marker_snap
    )
    markers_move_clips = (
        DEFAULT_TIMELINE_MARKERS_MOVE_CLIPS
        if timeline is None
        else timeline.markers_move_clips
    )
    bar_phase = DEFAULT_TIMELINE_BAR_PHASE if timeline is None else timeline.bar_phase
    show_bar_grid = (
        DEFAULT_TIMELINE_SHOW_BAR_GRID if timeline is None else timeline.show_bar_grid
    )
    show_preset_names = (
        DEFAULT_TIMELINE_SHOW_PRESET_NAMES
        if timeline is None
        else timeline.show_preset_names
    )
    glide = DEFAULT_TIMELINE_GLIDE if timeline is None else timeline.glide
    glide_unit = (
        DEFAULT_TIMELINE_GLIDE_UNIT if timeline is None else timeline.glide_unit
    )
    lanes: dict[str, TimelineLane] = {}
    for slot in cfg.layer_z_order:
        if slot in source_lanes:
            lanes[slot] = copy_lane(source_lanes[slot])
        else:
            lanes[slot] = empty_lane()
    if cuts is None:
        return TimelineRuntime(
            enabled=enabled,
            locked=locked,
            lanes=lanes,
            panel_open=enabled,
            placement_snap=placement_snap,
            marker_snap=marker_snap,
            markers_move_clips=markers_move_clips,
            bar_phase_offset=bar_phase,
            show_bar_grid=show_bar_grid,
            show_preset_names=show_preset_names,
            glide=glide,
            glide_unit=glide_unit,
        )
    return TimelineRuntime(
        enabled=enabled,
        locked=locked,
        lanes=lanes,
        panel_open=enabled,
        placement_snap=placement_snap,
        marker_snap=marker_snap,
        markers_move_clips=markers_move_clips,
        bar_phase_offset=bar_phase,
        show_bar_grid=show_bar_grid,
        show_preset_names=show_preset_names,
        glide=glide,
        glide_unit=glide_unit,
        hard_cut_fades=_fade_group_runtime_from_cfg(cuts.hard),
        soft_cut_fades=_fade_group_runtime_from_cfg(cuts.soft),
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
        layer_z_order=list(cfg.layer_z_order),
        overlays=overlays_runtime_from_cfg(cfg),
        post_fx=post_fx_runtime_from_cfg(cfg),
        layout=layout_runtime_from_cfg(cfg),
        timeline=timeline_runtime_from_cfg(cfg),
        mixer_audio_line=cfg.mixer_audio_line,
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
            )
            for slot, layer_cfg in cfg.layers.items()
        },
    )


def add_layer_to_session(
    session: TuningSession,
    slot: str,
    runtime: LayerRuntime,
) -> None:
    session.layers[slot] = runtime
    session.layer_z_order.append(slot)
    session.timeline.lanes[slot] = empty_lane()


def new_layer_runtime(
    slot: str,
    playlist: PresetPlaylist,
    preset_root: Path,
    audio_gain: float,
) -> LayerRuntime:
    """Session runtime for a newly added layer (not YAML LayerConfig)."""
    del slot
    preset = playlist.current if playlist.current is not None else preset_root
    return LayerRuntime(
        playlist=playlist,
        layer_preset=playlist.anchor,
        browse_floor=preset_browse_floor(preset, preset_root),
        stem=DEFAULT_NEW_LAYER_STEM,
        audio_gain=audio_gain,
        blend_mode=DEFAULT_BLEND_MODE[DEFAULT_NEW_LAYER_STEM],
    )


def remove_layer_from_session(session: TuningSession, slot: str) -> None:
    session.layer_z_order.remove(slot)
    del session.layers[slot]
    session.timeline.lanes.pop(slot, None)
    session.timeline.record_buffer.pop(slot, None)
    if session.solo_slot == slot:
        session.solo_slot = None
    if session.audition is not None and session.audition.slot == slot:
        session.audition = None
