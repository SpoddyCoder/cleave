"""Project live tuning session state into overlay view state."""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Collection
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

from cleave.layer_order import text_layer_id_of, text_layer_key
from cleave.viz.clip_presets import (
    ClipPresetView,
    clip_preset_view,
    is_each_clip,
    row_switching_clips,
)
from cleave.config_schema.mixer import DEFAULT_MIXER_AUDIO_LINE, DEFAULT_MIXER_LOCKED
from cleave.config_schema.editor import (
    DEFAULT_FULL_MIX_AUDIO_GAIN,
    DEFAULT_STEM_AUDIO_GAIN,
    DEFAULT_AUDIO_LATENCY_MS,
    DEFAULT_TAP_LATENCY_MS,
    DEFAULT_HELP_SIDE,
    DEFAULT_HIGHLIGHT_NEW_PAGE,
    DEFAULT_SHOW_FPS,
    DEFAULT_SHOW_TOOLTIPS,
    DEFAULT_ANIMATED_SPLASH,
    DEFAULT_SPLASH_PRESET,
    DEFAULT_CHECK_FOR_UPDATES,
    DEFAULT_CRASH_LOG,
    DEFAULT_HOLD_SPLASH,
    DEFAULT_HIGH_PRECISION_RENDERING,
    DEFAULT_SIMULATED_SCREEN,
    DEFAULT_NAVIGATOR_EXPAND_CLICK,
    DEFAULT_NAVIGATOR_SECTIONS,
    DEFAULT_THEME,
    DEFAULT_UI_SCALE,
    DEFAULT_NAVIGATOR_SIDE,
    DEFAULT_NOTIFICATION_DISPLAY_SEC,
)
from cleave.config_schema.preset_screening import (
    DEFAULT_DARK_LEVEL,
    DEFAULT_DARK_THRESHOLD,
    DEFAULT_VET_COMPILE_ERRORS,
    DEFAULT_VET_MISSING_TEXTURES,
    DEFAULT_VET_SHADER_ERRORS,
    DEFAULT_VET_LOAD_ERRORS,
    DEFAULT_VET_TOO_DARK,
    DEFAULT_VET_FADED,
    DEFAULT_VET_WHITEOUT,
    DEFAULT_FADED_BRIGHTNESS,
    DEFAULT_FADED_CONTRAST,
    DEFAULT_FADED_THRESHOLD,
    DEFAULT_WHITEOUT_DURATION,
    DEFAULT_WHITEOUT_THRESHOLD,
    ScreeningSettings,
)
from cleave.config_schema.project_render import (
    DEFAULT_HDR_PEAK_NITS,
    DEFAULT_PROJECT_RENDER_FORMAT,
    DEFAULT_PROJECT_RENDER_QUALITY,
    DEFAULT_RENDER_FPS,
    DEFAULT_SDR_WHITE_NITS,
    ProjectRenderFormat,
    ProjectRenderQuality,
    render_format_is_hdr,
)
from cleave.config_schema.project_resolution import (
    DEFAULT_RESOLUTION_HEIGHT,
    DEFAULT_RESOLUTION_WIDTH,
)
from cleave.config_schema.render import (
    DEFAULT_CHROMA_BOOST_AMOUNT_PCT,
    DEFAULT_CHROMA_BOOST_APPLY_MODE,
    DEFAULT_CHROMA_BOOST_ENABLED,
    DEFAULT_CHROMA_BOOST_VARIANT,
    DEFAULT_BLOOM_BLEND,
    DEFAULT_BLOOM_ENABLED,
    DEFAULT_BLOOM_RADIUS_PCT,
    DEFAULT_BLOOM_STRENGTH_PCT,
    DEFAULT_BLOOM_THRESHOLD_PCT,
    DEFAULT_FADE_CURVE,
    DEFAULT_COLOUR_ENABLED,
    DEFAULT_COLOUR_BRIGHTNESS_PCT,
    DEFAULT_COLOUR_CONTRAST_PCT,
    DEFAULT_COLOUR_SATURATION_PCT,
    DEFAULT_COLOUR_HUE_DEG,
    DEFAULT_COLOUR_TEMPERATURE_PCT,
    DEFAULT_COLOUR_SHADOWS_PCT,
    DEFAULT_COLOUR_MIDTONES_PCT,
    DEFAULT_COLOUR_HIGHLIGHTS_PCT,
    DEFAULT_MIRROR_ENABLED,
    DEFAULT_MIRROR_FLIP,
    DEFAULT_MIRROR_MODE,
    DEFAULT_MIRROR_ROTATION_DEG,
    DEFAULT_MIRROR_SEGMENTS,
    DEFAULT_MIRROR_SPIN_DEG_PER_SEC,
    DEFAULT_MIRROR_ZOOM_PCT,
    DEFAULT_FADE_ENABLED,
    DEFAULT_FADE_IN_END,
    DEFAULT_FADE_IN_START,
    DEFAULT_FADE_OUT_END,
    DEFAULT_FADE_OUT_START,
    DEFAULT_HIGHLIGHT_ROLLOFF_APPLY_MODE,
    DEFAULT_HIGHLIGHT_ROLLOFF_CEILING_PCT,
    DEFAULT_HIGHLIGHT_ROLLOFF_CURVE,
    DEFAULT_HIGHLIGHT_ROLLOFF_ENABLED,
    DEFAULT_HIGHLIGHT_ROLLOFF_SOFTNESS_PCT,
    DEFAULT_HIGHLIGHT_ROLLOFF_STRENGTH_PCT,
    DEFAULT_HIGHLIGHT_ROLLOFF_THRESHOLD_PCT,
    DEFAULT_VISUAL_LIMITER_ENABLED,
    DEFAULT_VISUAL_LIMITER_RATIO,
    DEFAULT_VISUAL_LIMITER_RELEASE,
    DEFAULT_VISUAL_LIMITER_THRESHOLD,
    LayoutMode,
    SplitPattern,
    default_render_layout_runtime_values,
    default_render_post_fx_runtime_values,
)
from cleave.blend_modes import BlendMode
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
)
from cleave.preset_library import (
    BlacklistReason,
    LibraryOverview,
    PresetLibrary,
    collection_key,
)
from cleave.viz.preset_schedule import ClipPresetRow, clip_preset_row, timer_first_times
from cleave.viz.row_fill_controls import row_clips_text
from cleave.viz.text_items import (
    TextClipGroup,
    TextLayerLook,
    blank_text_clip,
    blank_text_layer,
    text_clip_group,
    text_clip_look,
)
from cleave.viz.timeline_clip_edits import row_clips, selected_clip, selected_clips
from cleave.viz.preset_browser import BrowserCrumb, mark_missing_crumbs
from cleave.preset_playlist import (
    PresetPlaylist,
    preset_filename_display,
    preset_position_display,
    scan_preset_playlist,
)
from cleave.viz.panel_notification import PanelNotificationActive
from cleave.song_length import SongLengthUnit
from cleave.stem_presence import StemHoldUnit, StemSnap, stem_hold_unit
from cleave.timeline import TimelineClip
from cleave.viz.config_save import ConfigSaveController
from cleave.viz.editor_mode_controls import is_preset_curation_mode
from cleave.viz.on_screen import (
    ON_SCREEN,
    OnScreen,
    layer_on_screen,
    text_on_screen,
)
from cleave.viz.playback import PlaybackState, current_sec
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_lanes import any_row_follows
from cleave.config import TextLayerConfig
from cleave.text_layers import TextClip
from cleave.viz.session import (
    BloomRuntime,
    ChromaBoostRuntime,
    FadeRuntime,
    FadeSideRuntime,
    MirrorRuntime,
    ColourRuntime,
    HighlightRolloffRuntime,
    LayerRuntime,
    LayoutRuntime,
    TimelineFadeGroupRuntime,
    TuningSession,
    VisualLimiterRuntime,
)
from cleave.preset_list_entry import PresetListEntry
from cleave.viz.user_presets import (
    path_list_identity,
    preset_list_display_names,
    preset_list_identity,
)

if TYPE_CHECKING:
    from cleave.config import EditorConfig
    from cleave.viz.focus_nav import FocusCursor
    from cleave.viz.layer import StemLayer

_RO_POST_FX_DEFAULTS = default_render_post_fx_runtime_values()
_RO_LAYOUT_DEFAULTS = default_render_layout_runtime_values()


def directory_crumbs(
    playlist: PresetPlaylist, preset_root: Path, label: str
) -> tuple[BrowserCrumb, ...]:
    """Folders from the top-level pack down to *playlist*'s folder, with the
    ones that are not on disk marked (``mark_missing_crumbs``)."""
    return mark_missing_crumbs(_directory_crumbs(playlist, preset_root, label))


def _directory_crumbs(
    playlist: PresetPlaylist, preset_root: Path, label: str
) -> tuple[BrowserCrumb, ...]:
    if playlist.collection is not None:
        return (BrowserCrumb(label),)
    root = preset_root.resolve()
    folder = playlist.current_dir.resolve()
    try:
        parts = folder.relative_to(root).parts
    except ValueError:
        # A folder outside the preset root: one crumb, the whole path.
        return (BrowserCrumb(label, folder),)
    if not parts:
        return (BrowserCrumb(label, folder),)
    crumbs: list[BrowserCrumb] = []
    path = root
    for part in parts:
        path = path / part
        crumbs.append(BrowserCrumb(part, path))
    return tuple(crumbs)


@dataclass
class TrackBlock:
    runtime: LayerRuntime
    preset_dir_label: str
    preset_label: str
    # The directory row's path as folders a click can jump to, with the ones
    # not on disk marked missing; a collection is one crumb with no path, and
    # a folder outside the preset root one crumb for the whole path.
    preset_dir_crumbs: tuple[BrowserCrumb, ...] = ()
    preset_dir_position: str = ""
    preset_dir_can_go_up: bool = False
    preset_dir_can_go_down: bool = False
    preset_position: str = ""
    preset_markers: str = ""
    preset_tags: tuple[str, ...] = ()
    # Why the preset is blacklisted (reason, detail), for the [B] tooltip.
    preset_blacklist: tuple[BlacklistReason, str] | None = None
    preset_list_labels: list[str] = field(default_factory=list)
    preset_list_markers: list[str] = field(default_factory=list)
    preset_list_tags: list[tuple[str, ...]] = field(default_factory=list)
    preset_list_blacklist: list[tuple[BlacklistReason, str] | None] = field(
        default_factory=list
    )
    # On a layer whose presets change on each clip: where each list entry's
    # clip starts, in list order. Empty otherwise.
    preset_list_clip_starts: tuple[float, ...] = ()
    # On a timer layer: when each list entry first shows, None for never.
    preset_list_first_times: tuple[float | None, ...] = ()
    # Why the directory row's folder cannot be browsed (None: fine).
    preset_dir_problem: str | None = None
    # Why the preset row's file, or each list entry's, cannot play (None: fine).
    preset_problem: str | None = None
    preset_list_problems: tuple[str | None, ...] = ()
    # The driving stem has no sound in this project's audio.
    stem_silent: bool = False
    preset_empty: bool = False
    # Whether the layer is on screen at the playhead, and why not.
    on_screen: OnScreen = ON_SCREEN
    # The layer's own switch is off.
    switched_off: bool = False
    # Mixer, while the clips set the layer's level at the playhead:
    # opacity times the clip level, and the clip's blend mode (None: the
    # layer's own). Both None while they do not.
    mixer_level_pct: int | None = None
    mixer_clip_blend: str | None = None
    # The mixer's M: the layer is off.
    muted: bool = False
    # Index into runtime.preset_list of the currently playing preset, when present.
    # Baked at structure build (signature includes auto_preset_path / playlist).
    active_preset_list_index: int | None = None


@dataclass
class TextLayerBlock:
    """A text layer, and the clips its pages edit."""

    layer: TextLayerConfig
    # None on a layer with no clips.
    group: TextClipGroup | None
    song_duration: float
    on_screen: OnScreen = ON_SCREEN

    @property
    def clip(self) -> TextClip | None:
        """The clip on show."""
        return None if self.group is None else self.group.lead

    @property
    def runtime(self) -> TextLayerLook:
        """The look the rows show."""
        if self.group is None:
            return text_clip_look(blank_text_clip())
        return self.group.look

    @property
    def multiple(self) -> bool:
        """Whether the pages edit several selected clips."""
        return self.group is not None and self.group.multiple

    @property
    def elsewhere(self) -> int:
        """How many of the clips the pages edit are on other text layers."""
        if self.group is None:
            return 0
        return sum(layer.id != self.layer.id for layer, _ in self.group.clips)


@dataclass
class TextLayersBlock:
    # Front to back, by row key.
    text_layers: dict[str, TextLayerBlock] = field(default_factory=dict)
    # Hold text on screen is on.
    hold: bool = False
    song_duration: float = math.inf

    def text_layer(self, key: str) -> TextLayerBlock:
        """The layer, or a blank one for a row that outlives it by a frame."""
        block = self.text_layers.get(key)
        if block is not None:
            return block
        layer = blank_text_layer(text_layer_id_of(key) or "gone")
        return TextLayerBlock(layer, None, self.song_duration)

    @property
    def can_hold(self) -> bool:
        """Whether any text layer is on, to hold on screen."""
        return any(block.layer.enabled for block in self.text_layers.values())

    @classmethod
    def from_session(
        cls, session: TuningSession, song_duration: float, position_sec: float
    ) -> TextLayersBlock:
        return cls(
            text_layers={
                text_layer_key(layer.id): TextLayerBlock(
                    layer,
                    group,
                    song_duration,
                    text_on_screen(session, layer, position_sec),
                )
                for layer in session.text.text_layers
                for group in (
                    text_clip_group(session, layer, position_sec, song_duration),
                )
            },
            hold=session.hold_text,
            song_duration=song_duration,
        )


@dataclass
class FadeSideBlock:
    start: float = DEFAULT_FADE_IN_START
    end: float = DEFAULT_FADE_IN_END
    type: str = DEFAULT_FADE_CURVE

    @classmethod
    def from_runtime(cls, side: FadeSideRuntime) -> FadeSideBlock:
        return cls(start=side.start, end=side.end, type=side.type)


def _default_fade_out_side() -> FadeSideBlock:
    return FadeSideBlock(
        start=DEFAULT_FADE_OUT_START,
        end=DEFAULT_FADE_OUT_END,
        type=DEFAULT_FADE_CURVE,
    )


@dataclass
class FadeBlock:
    enabled: bool = DEFAULT_FADE_ENABLED
    fade_in: FadeSideBlock = field(default_factory=FadeSideBlock)
    fade_out: FadeSideBlock = field(default_factory=_default_fade_out_side)

    @classmethod
    def from_runtime(cls, fade: FadeRuntime) -> FadeBlock:
        return cls(
            enabled=fade.enabled,
            fade_in=FadeSideBlock.from_runtime(fade.fade_in),
            fade_out=FadeSideBlock.from_runtime(fade.fade_out),
        )


@dataclass
class BloomBlock:
    enabled: bool = DEFAULT_BLOOM_ENABLED
    threshold_pct: int = DEFAULT_BLOOM_THRESHOLD_PCT
    radius_pct: float = DEFAULT_BLOOM_RADIUS_PCT
    strength_pct: int = DEFAULT_BLOOM_STRENGTH_PCT
    blend: str = DEFAULT_BLOOM_BLEND

    @classmethod
    def from_runtime(cls, bloom: BloomRuntime) -> BloomBlock:
        return cls(
            enabled=bloom.enabled,
            threshold_pct=bloom.threshold_pct,
            radius_pct=bloom.radius_pct,
            strength_pct=bloom.strength_pct,
            blend=bloom.blend,
        )


@dataclass
class MirrorBlock:
    enabled: bool = DEFAULT_MIRROR_ENABLED
    mode: str = DEFAULT_MIRROR_MODE
    flip: bool = DEFAULT_MIRROR_FLIP
    segments: int = DEFAULT_MIRROR_SEGMENTS
    rotation_deg: int = DEFAULT_MIRROR_ROTATION_DEG
    spin_deg_per_sec: int = DEFAULT_MIRROR_SPIN_DEG_PER_SEC
    zoom_pct: int = DEFAULT_MIRROR_ZOOM_PCT

    @classmethod
    def from_runtime(cls, mirror: MirrorRuntime) -> MirrorBlock:
        return cls(
            enabled=mirror.enabled,
            mode=mirror.mode,
            flip=mirror.flip,
            segments=mirror.segments,
            rotation_deg=mirror.rotation_deg,
            spin_deg_per_sec=mirror.spin_deg_per_sec,
            zoom_pct=mirror.zoom_pct,
        )


@dataclass
class ColourBlock:
    enabled: bool = DEFAULT_COLOUR_ENABLED
    brightness_pct: int = DEFAULT_COLOUR_BRIGHTNESS_PCT
    contrast_pct: int = DEFAULT_COLOUR_CONTRAST_PCT
    saturation_pct: int = DEFAULT_COLOUR_SATURATION_PCT
    hue_deg: int = DEFAULT_COLOUR_HUE_DEG
    temperature_pct: int = DEFAULT_COLOUR_TEMPERATURE_PCT
    shadows_pct: int = DEFAULT_COLOUR_SHADOWS_PCT
    midtones_pct: int = DEFAULT_COLOUR_MIDTONES_PCT
    highlights_pct: int = DEFAULT_COLOUR_HIGHLIGHTS_PCT

    @classmethod
    def from_runtime(cls, colour: ColourRuntime) -> ColourBlock:
        return cls(
            enabled=colour.enabled,
            brightness_pct=colour.brightness_pct,
            contrast_pct=colour.contrast_pct,
            saturation_pct=colour.saturation_pct,
            hue_deg=colour.hue_deg,
            temperature_pct=colour.temperature_pct,
            shadows_pct=colour.shadows_pct,
            midtones_pct=colour.midtones_pct,
            highlights_pct=colour.highlights_pct,
        )


@dataclass
class HighlightRolloffBlock:
    enabled: bool = DEFAULT_HIGHLIGHT_ROLLOFF_ENABLED
    mode: str = DEFAULT_HIGHLIGHT_ROLLOFF_APPLY_MODE
    curve: str = DEFAULT_HIGHLIGHT_ROLLOFF_CURVE
    threshold_pct: int = DEFAULT_HIGHLIGHT_ROLLOFF_THRESHOLD_PCT
    ceiling_pct: int = DEFAULT_HIGHLIGHT_ROLLOFF_CEILING_PCT
    strength_pct: int = DEFAULT_HIGHLIGHT_ROLLOFF_STRENGTH_PCT
    softness_pct: int = DEFAULT_HIGHLIGHT_ROLLOFF_SOFTNESS_PCT

    @classmethod
    def from_runtime(cls, rolloff: HighlightRolloffRuntime) -> HighlightRolloffBlock:
        return cls(
            enabled=rolloff.enabled,
            mode=rolloff.mode,
            curve=rolloff.curve,
            threshold_pct=rolloff.threshold_pct,
            ceiling_pct=rolloff.ceiling_pct,
            strength_pct=rolloff.strength_pct,
            softness_pct=rolloff.softness_pct,
        )


@dataclass
class ChromaBoostBlock:
    enabled: bool = DEFAULT_CHROMA_BOOST_ENABLED
    mode: str = DEFAULT_CHROMA_BOOST_APPLY_MODE
    variant: str = DEFAULT_CHROMA_BOOST_VARIANT
    amount_pct: int = DEFAULT_CHROMA_BOOST_AMOUNT_PCT

    @classmethod
    def from_runtime(cls, boost: ChromaBoostRuntime) -> ChromaBoostBlock:
        return cls(
            enabled=boost.enabled,
            mode=boost.mode,
            variant=boost.variant,
            amount_pct=boost.amount_pct,
        )


@dataclass
class VisualLimiterBlock:
    enabled: bool = DEFAULT_VISUAL_LIMITER_ENABLED
    threshold: float = DEFAULT_VISUAL_LIMITER_THRESHOLD
    ratio: float = DEFAULT_VISUAL_LIMITER_RATIO
    release: float = DEFAULT_VISUAL_LIMITER_RELEASE

    @classmethod
    def from_runtime(cls, limiter: VisualLimiterRuntime) -> VisualLimiterBlock:
        return cls(
            enabled=limiter.enabled,
            threshold=limiter.threshold,
            ratio=limiter.ratio,
            release=limiter.release,
        )


@dataclass
class PostFxBlock:
    fade: FadeBlock = field(default_factory=FadeBlock)
    bloom: BloomBlock = field(default_factory=BloomBlock)
    mirror: MirrorBlock = field(default_factory=MirrorBlock)
    colour: ColourBlock = field(default_factory=ColourBlock)
    solo: bool = False
    locked: bool = _RO_POST_FX_DEFAULTS["locked"]

    @classmethod
    def from_session(cls, session: TuningSession) -> PostFxBlock:
        pp = session.post_fx
        return cls(
            fade=FadeBlock.from_runtime(pp.fade),
            bloom=BloomBlock.from_runtime(pp.bloom),
            mirror=MirrorBlock.from_runtime(pp.mirror),
            colour=ColourBlock.from_runtime(pp.colour),
            solo=session.post_fx_solo,
            locked=pp.locked,
        )


@dataclass
class LayoutBlock:
    mode: LayoutMode = _RO_LAYOUT_DEFAULTS["mode"]
    pattern: SplitPattern = _RO_LAYOUT_DEFAULTS["pattern"]
    density: float = _RO_LAYOUT_DEFAULTS["density"]
    feather_pct: int = _RO_LAYOUT_DEFAULTS["feather_pct"]
    invert: bool = _RO_LAYOUT_DEFAULTS["invert"]
    transition: float = _RO_LAYOUT_DEFAULTS["transition"]
    transition_unit: SongLengthUnit = _RO_LAYOUT_DEFAULTS[
        "transition_unit"
    ]
    seed: int = _RO_LAYOUT_DEFAULTS["seed"]
    split_blend_mode: BlendMode = _RO_LAYOUT_DEFAULTS["split_blend_mode"]
    split_opacity_pct: int = _RO_LAYOUT_DEFAULTS["split_opacity_pct"]
    locked: bool = _RO_LAYOUT_DEFAULTS["locked"]
    washout_guards: bool = _RO_LAYOUT_DEFAULTS["washout_guards"]
    highlight_rolloff: HighlightRolloffBlock = field(
        default_factory=HighlightRolloffBlock
    )
    chroma_boost: ChromaBoostBlock = field(default_factory=ChromaBoostBlock)
    limiter: VisualLimiterBlock = field(default_factory=VisualLimiterBlock)

    @property
    def split(self) -> bool:
        return self.mode == "split"

    @property
    def split_solid(self) -> bool:
        """``LayoutRuntime.split_solid``, for the panel."""
        return self.split_blend_mode == "solid" and self.split_opacity_pct >= 100

    @classmethod
    def from_runtime(cls, layout: LayoutRuntime) -> LayoutBlock:
        return cls(
            mode=layout.mode,
            pattern=layout.pattern,
            density=layout.density,
            feather_pct=layout.feather_pct,
            invert=layout.invert,
            transition=layout.transition,
            transition_unit=layout.transition_unit,
            seed=layout.seed,
            split_blend_mode=layout.split_blend_mode,
            split_opacity_pct=layout.split_opacity_pct,
            locked=layout.locked,
            washout_guards=layout.washout_guards,
            highlight_rolloff=HighlightRolloffBlock.from_runtime(
                layout.highlight_rolloff
            ),
            chroma_boost=ChromaBoostBlock.from_runtime(layout.chroma_boost),
            limiter=VisualLimiterBlock.from_runtime(layout.limiter),
        )


@dataclass
class TimelineFadeGroupBlock:
    enabled: bool = DEFAULT_TIMELINE_SOFT_FADES_ENABLED
    fade_in: float = DEFAULT_TIMELINE_SOFT_FADE_IN
    fade_out: float = DEFAULT_TIMELINE_SOFT_FADE_OUT
    fade_unit: SongLengthUnit = DEFAULT_TIMELINE_FADE_UNIT
    crossfade: bool = DEFAULT_TIMELINE_SOFT_CROSSFADE

    @classmethod
    def from_runtime(cls, group: TimelineFadeGroupRuntime) -> TimelineFadeGroupBlock:
        return cls(
            enabled=group.enabled,
            fade_in=group.fade_in,
            fade_out=group.fade_out,
            fade_unit=group.fade_unit,
            crossfade=group.crossfade,
        )


def default_hard_timeline_fade_group_block() -> TimelineFadeGroupBlock:
    return TimelineFadeGroupBlock(
        enabled=DEFAULT_TIMELINE_HARD_FADES_ENABLED,
        fade_in=DEFAULT_TIMELINE_HARD_FADE_IN,
        fade_out=DEFAULT_TIMELINE_HARD_FADE_OUT,
        crossfade=DEFAULT_TIMELINE_HARD_CROSSFADE,
    )


def default_soft_timeline_fade_group_block() -> TimelineFadeGroupBlock:
    return TimelineFadeGroupBlock(
        enabled=DEFAULT_TIMELINE_SOFT_FADES_ENABLED,
        fade_in=DEFAULT_TIMELINE_SOFT_FADE_IN,
        fade_out=DEFAULT_TIMELINE_SOFT_FADE_OUT,
        crossfade=DEFAULT_TIMELINE_SOFT_CROSSFADE,
    )


@dataclass
class TimelineBlock:
    bar_phase_offset: int = DEFAULT_TIMELINE_BAR_PHASE
    bar_phase_moves: BarPhaseMoves = DEFAULT_TIMELINE_BAR_PHASE_MOVES
    bar_phase_moves_off_grid: bool = DEFAULT_TIMELINE_BAR_PHASE_MOVES_OFF_GRID
    show_bar_grid: bool = DEFAULT_TIMELINE_SHOW_BAR_GRID
    show_preset_names: bool = DEFAULT_TIMELINE_SHOW_PRESET_NAMES
    glide: float = DEFAULT_TIMELINE_GLIDE
    glide_unit: SongLengthUnit = DEFAULT_TIMELINE_GLIDE_UNIT
    placement_snap: str = DEFAULT_TIMELINE_PLACEMENT_SNAP
    marker_snap: bool = DEFAULT_TIMELINE_MARKER_SNAP
    markers_move_clips: bool = DEFAULT_TIMELINE_MARKERS_MOVE_CLIPS
    hard_cut_fades: TimelineFadeGroupBlock = field(
        default_factory=default_hard_timeline_fade_group_block
    )
    soft_cut_fades: TimelineFadeGroupBlock = field(
        default_factory=default_soft_timeline_fade_group_block
    )
    locked: bool = DEFAULT_TIMELINE_LOCKED
    song_marker_times: tuple[float, ...] = ()
    song_marker_types: tuple[str, ...] = ()
    song_marker_intensities: tuple[str, ...] = ()
    # Each layer row's clip count and where the clips come from.
    row_clips: dict[str, str] = field(default_factory=dict)
    # Selected strip clip per slot, for the timeline row inspector page.
    selected_clips: dict[str, TimelineClip] = field(default_factory=dict)
    # The selected clip's preset, on layers whose presets change on each clip.
    selected_clip_presets: dict[str, ClipPresetView] = field(default_factory=dict)
    # What plays during the selected clip, on every layer with one.
    selected_clip_preset_rows: dict[str, ClipPresetRow] = field(default_factory=dict)
    # Several selected clips, shown on the row page of each layer they touch.
    clip_group: ClipGroupView | None = None
    stem_sensitivity: int = DEFAULT_TIMELINE_STEM_SENSITIVITY
    stem_hold_bars: int = DEFAULT_TIMELINE_STEM_HOLD_BARS
    stem_hold_sec: float = DEFAULT_TIMELINE_STEM_HOLD_SEC
    stem_snap: StemSnap = DEFAULT_TIMELINE_STEM_SNAP
    # The song has a bar grid; without one the hold counts in seconds.
    has_bars: bool = True
    # Some layer follows its stem, so the stem settings do something.
    any_row_follows: bool = True

    @property
    def stem_hold_unit(self) -> StemHoldUnit | None:
        """What the hold row counts in; None while layers change at song markers."""
        return stem_hold_unit(self.stem_snap, self.has_bars)

    @classmethod
    def from_session(
        cls, session: TuningSession, duration_sec: float
    ) -> TimelineBlock:
        tl = session.timeline
        markers = session.song_markers.markers
        selected = selected_timeline_clips(session, duration_sec)
        return cls(
            bar_phase_offset=tl.bar_phase_offset,
            bar_phase_moves=tl.bar_phase_moves,
            bar_phase_moves_off_grid=tl.bar_phase_moves_off_grid,
            show_bar_grid=tl.show_bar_grid,
            show_preset_names=tl.show_preset_names,
            glide=tl.glide,
            glide_unit=tl.glide_unit,
            placement_snap=tl.placement_snap,
            marker_snap=tl.marker_snap,
            markers_move_clips=tl.markers_move_clips,
            hard_cut_fades=TimelineFadeGroupBlock.from_runtime(tl.hard_cut_fades),
            soft_cut_fades=TimelineFadeGroupBlock.from_runtime(tl.soft_cut_fades),
            locked=tl.locked,
            song_marker_times=tuple(session.song_markers.times),
            song_marker_types=tuple(m.marker_type for m in markers),
            song_marker_intensities=tuple(m.intensity for m in markers),
            row_clips={
                slot: row_clips_text(session, slot, duration_sec)
                for slot in session.layer_z_order
            },
            selected_clips=selected,
            selected_clip_presets={
                slot: clip_preset_view(session, slot, clip, duration_sec)
                for slot, clip in selected.items()
                if is_each_clip(session, slot)
            },
            selected_clip_preset_rows={
                slot: clip_preset_row(
                    session, slot, row_clips(session, slot, duration_sec), clip
                )
                for slot, clip in selected.items()
            },
            clip_group=clip_group_view(session, duration_sec),
            stem_sensitivity=tl.stem_sensitivity,
            stem_hold_bars=tl.stem_hold_bars,
            stem_hold_sec=tl.stem_hold_sec,
            stem_snap=tl.stem_snap,
            has_bars=session.has_bar_grid,
            any_row_follows=any_row_follows(session),
        )


# What a row shows where several selected clips differ.
MIXED_VALUE = "mixed"


@dataclass(frozen=True)
class ClipGroupView:
    """Several selected clips: the values they share, and where they differ."""

    # The anchor clip, whose values the rows show and cycle from.
    lead: TimelineClip
    # Fields that differ across the clips: level, blend, cut_in, cut_out.
    mixed: frozenset[str]
    slots: frozenset[str]
    count: int
    start: float
    end: float
    # Whether any of them has an end cue of its own, so Cut out can apply.
    any_end_cue: bool


def clip_group_view(session: TuningSession, duration_sec: float) -> ClipGroupView | None:
    """The selection as a group, or None unless several clips are selected."""
    if not session.timeline.clip_selection.multiple:
        return None
    found = selected_clips(session, duration_sec)
    if len(found) < 2:
        return None
    anchor = session.timeline.clip_selection.anchor
    lead = next(
        (clip for slot, clip in found if (slot, clip.start) == anchor), found[0][1]
    )
    clips = [clip for _, clip in found]
    ended = [clip for clip in clips if clip.has_end_cue]
    mixed = {
        name
        for name, values in (
            ("level", {round(clip.level, 2) for clip in clips}),
            ("blend", {clip.blend for clip in clips}),
            ("cut_in", {clip.cut_in or "none" for clip in clips}),
            ("cut_out", {clip.cut_out or "none" for clip in ended}),
        )
        if len(values) > 1
    }
    return ClipGroupView(
        lead=lead,
        mixed=frozenset(mixed),
        slots=frozenset(slot for slot, _ in found),
        count=len(found),
        start=min(clip.start for clip in clips),
        end=max(clip.end for clip in clips),
        any_end_cue=bool(ended),
    )


def selected_timeline_clips(
    session: TuningSession, duration_sec: float
) -> dict[str, TimelineClip]:
    """Each layer's selected strip clip, when that clip still exists."""
    clips: dict[str, TimelineClip] = {}
    for slot in session.layer_z_order:
        clip = selected_clip(session, slot, duration_sec)
        if clip is not None:
            clips[slot] = clip
    return clips


@dataclass
class SettingsBlock:
    editor_mode: str = "visualizer"
    navigator_side: str = DEFAULT_NAVIGATOR_SIDE
    help_side: str = DEFAULT_HELP_SIDE
    navigator_sections: str = DEFAULT_NAVIGATOR_SECTIONS
    navigator_expand_click: str = DEFAULT_NAVIGATOR_EXPAND_CLICK
    highlight_new_page: bool = DEFAULT_HIGHLIGHT_NEW_PAGE
    show_tooltips: bool = DEFAULT_SHOW_TOOLTIPS
    show_fps: bool = DEFAULT_SHOW_FPS
    animated_splash: bool = DEFAULT_ANIMATED_SPLASH
    splash_preset: str = DEFAULT_SPLASH_PRESET
    check_for_updates: bool = DEFAULT_CHECK_FOR_UPDATES
    crash_log: bool = DEFAULT_CRASH_LOG
    frame_timer: bool = False
    hold_splash: bool = DEFAULT_HOLD_SPLASH
    high_precision_rendering: str = DEFAULT_HIGH_PRECISION_RENDERING
    simulated_screen: str = DEFAULT_SIMULATED_SCREEN
    vet_load_errors: bool = DEFAULT_VET_LOAD_ERRORS
    vet_compile_errors: bool = DEFAULT_VET_COMPILE_ERRORS
    vet_shader_errors: bool = DEFAULT_VET_SHADER_ERRORS
    vet_missing_textures: bool = DEFAULT_VET_MISSING_TEXTURES
    vet_too_dark: bool = DEFAULT_VET_TOO_DARK
    vet_whiteout: bool = DEFAULT_VET_WHITEOUT
    vet_faded: bool = DEFAULT_VET_FADED
    dark_level: str = DEFAULT_DARK_LEVEL
    dark_threshold: int = DEFAULT_DARK_THRESHOLD
    whiteout_threshold: int = DEFAULT_WHITEOUT_THRESHOLD
    whiteout_duration: int = DEFAULT_WHITEOUT_DURATION
    faded_brightness: int = DEFAULT_FADED_BRIGHTNESS
    faded_contrast: int = DEFAULT_FADED_CONTRAST
    faded_threshold: int = DEFAULT_FADED_THRESHOLD
    notification_display_sec: int = DEFAULT_NOTIFICATION_DISPLAY_SEC
    theme: str = DEFAULT_THEME
    ui_scale: int = DEFAULT_UI_SCALE
    audio_latency_ms: int = DEFAULT_AUDIO_LATENCY_MS
    tap_latency_ms: int = DEFAULT_TAP_LATENCY_MS

    @classmethod
    def from_session(
        cls,
        session: TuningSession,
        editor: EditorConfig,
        screening: ScreeningSettings | None = None,
        *,
        frame_timer: bool = False,
    ) -> SettingsBlock:
        checks = screening or ScreeningSettings()
        return cls(
            editor_mode=session.settings.editor_mode,
            navigator_side=editor.navigator_side,
            help_side=editor.help_side,
            navigator_sections=editor.navigator_sections,
            navigator_expand_click=editor.navigator_expand_click,
            highlight_new_page=editor.highlight_new_page,
            show_tooltips=editor.show_tooltips,
            show_fps=editor.show_fps,
            animated_splash=editor.animated_splash,
            splash_preset=editor.splash_preset,
            check_for_updates=editor.check_for_updates,
            crash_log=editor.crash_log,
            frame_timer=frame_timer,
            hold_splash=editor.hold_splash,
            high_precision_rendering=editor.high_precision_rendering,
            simulated_screen=editor.simulated_screen,
            vet_load_errors=checks.vet_load_errors,
            vet_compile_errors=checks.vet_compile_errors,
            vet_shader_errors=checks.vet_shader_errors,
            vet_missing_textures=checks.vet_missing_textures,
            vet_too_dark=checks.vet_too_dark,
            vet_whiteout=checks.vet_whiteout,
            vet_faded=checks.vet_faded,
            dark_level=checks.dark_level,
            dark_threshold=checks.dark_threshold,
            whiteout_threshold=checks.whiteout_threshold,
            whiteout_duration=checks.whiteout_duration,
            faded_brightness=checks.faded_brightness,
            faded_contrast=checks.faded_contrast,
            faded_threshold=checks.faded_threshold,
            notification_display_sec=editor.notification_display_sec,
            theme=editor.theme,
            ui_scale=editor.ui_scale,
            audio_latency_ms=editor.audio_latency_ms,
            tap_latency_ms=editor.tap_latency_ms,
        )


@dataclass
class ProjectBlock:
    full_mix_audio_gain: float = DEFAULT_FULL_MIX_AUDIO_GAIN
    stem_audio_gain: float = DEFAULT_STEM_AUDIO_GAIN
    width: int = DEFAULT_RESOLUTION_WIDTH
    height: int = DEFAULT_RESOLUTION_HEIGHT
    fps: int = DEFAULT_RENDER_FPS
    quality: ProjectRenderQuality = DEFAULT_PROJECT_RENDER_QUALITY
    format: ProjectRenderFormat = DEFAULT_PROJECT_RENDER_FORMAT
    hdr_peak_nits: int = DEFAULT_HDR_PEAK_NITS
    sdr_white_nits: int = DEFAULT_SDR_WHITE_NITS

    @classmethod
    def from_session(cls, session: TuningSession) -> ProjectBlock:
        project = session.project
        return cls(
            full_mix_audio_gain=project.full_mix_audio_gain,
            stem_audio_gain=project.stem_audio_gain,
            width=project.resolution.width,
            height=project.resolution.height,
            fps=project.render.fps,
            quality=project.render.quality,
            format=project.render.format,
            hdr_peak_nits=project.render.hdr_peak_nits,
            sdr_white_nits=project.render.sdr_white_nits,
        )


@dataclass
class TuningViewState:
    layer_z_order: tuple[str, ...]
    tracks: dict[str, TrackBlock]
    paused: bool
    position_sec: float
    focus_cursor: FocusCursor
    moving_row: str | None
    move_mode_preset: tuple[str, int] | None = None
    persistent_notification_message: str | None = None
    persistent_notification_elapsed_sec: float = 0.0
    notification_message: str | None = None
    notification_remaining_sec: float = 0.0
    notification_elapsed_sec: float = 0.0
    config_dirty: bool = False
    solo_slot: str | None = None
    solo_active: bool = False
    # Every layer's row key, front to back, with the Post-FX line among them.
    layer_order: tuple[str, ...] = ()
    # The layers above the Post-FX line.
    above_post_fx: frozenset[str] = frozenset()
    text: TextLayersBlock = field(default_factory=TextLayersBlock)
    post_fx: PostFxBlock = field(
        default_factory=PostFxBlock
    )
    layout: LayoutBlock = field(
        default_factory=LayoutBlock
    )
    timeline: TimelineBlock = field(
        default_factory=TimelineBlock
    )
    settings: SettingsBlock = field(default_factory=SettingsBlock)
    project: ProjectBlock = field(default_factory=ProjectBlock)
    preset_library: LibraryOverview = field(default_factory=LibraryOverview)
    timeline_recording: bool = False
    help_visible: bool = False
    mixer_locked: bool = DEFAULT_MIXER_LOCKED
    # The Mixer cards show their audio line (gain and mix blend).
    mixer_audio_line: bool = DEFAULT_MIXER_AUDIO_LINE
    # The lists where the split screen is folded (``ShellFocusState.folded_split``).
    folded_split: frozenset[str] = frozenset()
    fps: float | None = None

    def layer_in_split(self, slot: str) -> bool:
        """``TuningSession.layer_in_split``, for the panel."""
        return (
            self.layout.split
            and self.tracks[slot].runtime.in_split
            and not self.tracks[slot].runtime.placed
        )

    @property
    def split_group(self) -> tuple[str, ...] | None:
        """``TuningSession.split_group``, for the panel."""
        if not self.layout.split:
            return None
        return tuple(slot for slot in self.layer_z_order if self.layer_in_split(slot))

    @property
    def guards_act(self) -> bool:
        """``TuningSession.guards_act``, for the panel."""
        group = self.split_group
        if not group:
            return True
        behind = self.layer_z_order[self.layer_z_order.index(group[-1]) + 1 :]
        covered = self.layout.split_solid and group[0] not in self.above_post_fx
        return any(
            not self.tracks[slot].runtime.placed
            and slot not in self.above_post_fx
            and slot not in group
            and not (covered and slot in behind)
            for slot in self.layer_z_order
        )

    @property
    def every_layer_in_split(self) -> bool:
        """Whether no visualizer uses its own blend mode, opacity, or clip fades.
        False with none in the split."""
        return bool(self.split_group) and all(self.layer_in_split(slot) for slot in self.layer_z_order)

    @property
    def focus_descriptor(self) -> RowDescriptor:
        from cleave.viz.focus_nav import cursor_main_descriptor

        return cursor_main_descriptor(self.focus_cursor)

    @focus_descriptor.setter
    def focus_descriptor(self, descriptor: RowDescriptor) -> None:
        from cleave.viz.focus_nav import MainFocus

        object.__setattr__(self, "focus_cursor", MainFocus(descriptor))

    @property
    def timeline_submenu_focused(self) -> bool:
        from cleave.viz.focus_nav import cursor_timeline_submenu_focused

        return cursor_timeline_submenu_focused(self.focus_cursor)

    @timeline_submenu_focused.setter
    def timeline_submenu_focused(self, value: bool) -> None:
        from cleave.viz.focus_nav import (
            MainFocus,
            TimelineFocus,
            cursor_timeline_row,
        )

        if value:
            row = (
                cursor_timeline_row(self.focus_cursor)
                if isinstance(self.focus_cursor, TimelineFocus)
                else 0
            )
            object.__setattr__(self, "focus_cursor", TimelineFocus(row))
        elif isinstance(self.focus_cursor, TimelineFocus):
            object.__setattr__(
                self,
                "focus_cursor",
                MainFocus(RowDescriptor(RowKind.TIMELINE_HEADER)),
            )


@lru_cache(maxsize=64)
def _preset_list_identity(
    entries: tuple[PresetListEntry, ...],
) -> dict[str, int | str]:
    """Digest of a preset list, kept per list content.

    The key hashes the frozen entries, so an unchanged list costs no digest.
    """
    return preset_list_identity(entries)


@lru_cache(maxsize=64)
def _playlist_paths_identity(paths: tuple[Path, ...]) -> dict[str, int | str]:
    """Digest of a preset folder's paths, kept per folder content."""
    return path_list_identity([str(path) for path in paths])


def view_state_structure_signature(
    session: TuningSession,
    config_save: ConfigSaveController,
    *,
    duration_sec: float = math.inf,
    position_sec: float = 0.0,
) -> str:
    layers: dict[str, object] = {}
    for slot in session.layer_z_order:
        layer = session.layers[slot]
        playlist = layer.playlist
        layers[slot] = {
            "preset_switching": layer.preset_switching,
            "preset_switching_trigger": layer.preset_switching_trigger,
            "preset_duration": layer.preset_duration,
            "soft_cut_duration": layer.soft_cut_duration,
            "hard_cut_duration": layer.hard_cut_duration,
            "hard_cut_sensitivity": layer.hard_cut_sensitivity,
            "hard_cut_enabled": layer.hard_cut_enabled,
            "easter_egg": layer.easter_egg,
            "preset_start_clean": layer.preset_start_clean,
            # A placed layer shows its box rows, and each one outside the split
            # screen its blend, opacity, and fades.
            "placed": layer.placed,
            "in_split": layer.in_split,
            "effects": sorted(layer.effects.keys()),
            "preset_list": _preset_list_identity(tuple(layer.preset_list)),
            "playlist": {
                "current_dir": str(playlist.current_dir),
                "collection": collection_key(playlist.collection),
                "paths": _playlist_paths_identity(tuple(playlist.paths)),
                "index": playlist.index,
            },
            "auto_preset_path": (
                None
                if layer.auto_preset_path is None
                else str(layer.auto_preset_path)
            ),
            "switching_paused": layer.switching_paused,
            "switching_list_index": layer.switching_list_index,
        }
    layout = session.layout
    tl = session.timeline
    payload = {
        "layer_order": session.layer_order,
        "settings": {
            "editor_mode": session.settings.editor_mode,
        },
        "project": {
            # An HDR format shows the peak brightness and SDR white rows.
            "render_hdr": render_format_is_hdr(session.project.render.format),
        },
        "layers": layers,
        "text": {
            # The rows follow the clips the pages edit: whether any has a title,
            # has a body, has both, animates, or slides, and what belongs to one clip alone.
            "text_layers": [
                {
                    "id": layer.id,
                    "enabled": layer.enabled,
                    "has_clip": group is not None,
                    "has_title": group is not None and group.has_title,
                    "has_body": group is not None and group.has_body,
                    "has_title_gap": group is not None and group.has_title_gap,
                    "animates": group is not None and group.animates,
                    "slides": group is not None and group.slides,
                    "several": group is not None and group.multiple,
                }
                for layer in session.text.text_layers
                for group in (
                    text_clip_group(session, layer, position_sec, duration_sec),
                )
            ],
        },
        "layout": {
            # mode picks each layer's blend and opacity rows; guards_act the
            # Washout Guards page's settings or its notice; pattern gates the
            # plasma-only seed row.
            "mode": layout.mode,
            "guards_act": session.guards_act,
            "pattern": layout.pattern,
            "highlight_rolloff_enabled": layout.highlight_rolloff.enabled,
            "chroma_boost_enabled": layout.chroma_boost.enabled,
            "limiter_enabled": layout.limiter.enabled,
        },
        "post_fx": {
            # mode picks the Mirror page's flip row or its kaleidoscope rows.
            "mirror_mode": session.post_fx.mirror.mode,
        },
        "timeline": {
            # The hold row's unit: bars, seconds, or none at song markers.
            "stem_hold_unit": stem_hold_unit(tl.stem_snap, session.has_bar_grid),
            "song_marker_count": len(session.song_markers.times),
            "hard_cut_fades_enabled": tl.hard_cut_fades.enabled,
            "soft_cut_fades_enabled": tl.soft_cut_fades.enabled,
            # A selected clip gates the timeline row page's clip rows, and
            # several selected clips swap in the group's rows.
            "selected_clip_slots": sorted(
                selected_timeline_clips(session, duration_sec)
            ),
            "clip_group_slots": sorted(
                group.slots
                if (group := clip_group_view(session, duration_sec)) is not None
                else ()
            ),
        },
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


@dataclass(frozen=True)
class _ViewStateStructure:
    """Track blocks, rebuilt only when the structure signature changes.

    The section blocks are cheap and come from the session every frame
    (``<Block>.from_session`` / ``from_runtime``).
    """

    signature: str
    layer_z_order: tuple[str, ...]
    tracks: dict[str, TrackBlock]


class TuningViewStateBuilder:
    """Build TuningViewState from session and UI state."""

    def __init__(
        self,
        session: TuningSession,
        playback: PlaybackState,
        duration_sec: float,
        preset_root,
        library: PresetLibrary,
        *,
        get_focus_cursor: Callable[[], FocusCursor],
        get_moving_row: Callable[[], str | None],
        get_move_mode_preset: Callable[[], tuple[str, int] | None],
        config_save: ConfigSaveController,
        get_notification: Callable[[], PanelNotificationActive],
        layers_by_slot: dict[str, StemLayer] | None = None,
        get_screening_settings: Callable[[], ScreeningSettings] | None = None,
        get_frame_timer: Callable[[], bool] = lambda: False,
        get_folded_split: Callable[[], Collection[str]] = frozenset,
    ) -> None:
        self.session = session
        self.playback = playback
        self.duration_sec = duration_sec
        self.preset_root = preset_root
        self._library = library
        self._get_focus_cursor = get_focus_cursor
        self._get_moving_row = get_moving_row
        self._get_move_mode_preset = get_move_mode_preset
        self._config_save = config_save
        self._get_notification = get_notification
        self._layers_by_slot = layers_by_slot
        self._get_screening_settings = get_screening_settings
        self._get_frame_timer = get_frame_timer
        self._get_folded_split = get_folded_split
        self._auto_display_cache: dict[Path, PresetPlaylist] = {}
        self._preset_list_label_cache: dict[
            tuple[PresetListEntry, ...], list[str]
        ] = {}
        self._preset_list_marker_cache: dict[
            tuple[tuple[PresetListEntry, ...], int],
            tuple[
                list[str],
                list[tuple[str, ...]],
                list[tuple[BlacklistReason, str] | None],
            ],
        ] = {}
        self._list_basenames_cache: dict[
            tuple[PresetListEntry, ...], frozenset[str]
        ] = {}
        self._structure: _ViewStateStructure | None = None

    def invalidate_structure(self) -> None:
        """Rebuild the track blocks on the next ``build``."""
        self._structure = None

    def _sync_auto_preset_paths(self) -> None:
        """Mirror the playing switching preset onto session for panel display."""
        if not isinstance(self._layers_by_slot, dict) or not self._layers_by_slot:
            return
        from cleave.viz.preset_switching import (
            playing_switching_preset_path,
            switching_list_index,
        )

        for slot, stem in self._layers_by_slot.items():
            runtime = self.session.layers.get(slot)
            if runtime is None:
                continue
            playing = playing_switching_preset_path(stem)
            if playing is not None:
                stem.auto_preset_path = playing
            runtime.auto_preset_path = stem.auto_preset_path
            runtime.switching_paused = stem.switching_paused
            runtime.switching_list_index = switching_list_index(stem)
            revision = stem.pm.failure_revision
            if runtime.failed_presets_revision != revision:
                runtime.failed_presets = dict(stem.pm.failed_presets)
                runtime.failed_presets_revision = revision

    def _preset_list_basenames(self, layer: LayerRuntime) -> frozenset[str]:
        """File names in *layer*'s preset list: each project copy and its original."""
        key = tuple(layer.preset_list)
        names = self._list_basenames_cache.get(key)
        if names is None:
            names = frozenset(
                name
                for entry in key
                for name in (entry.file.name, entry.display_name)
            )
            self._list_basenames_cache[key] = names
        return names

    def _display_playlist(self, layer: LayerRuntime) -> PresetPlaylist:
        """Playlist for dir/file rows: playing auto-switch preset when set."""
        auto = layer.auto_preset_path
        if auto is None or auto == layer.playlist.current:
            # Browsing (folder or collection): count within what is browsed.
            return layer.playlist
        cached = self._auto_display_cache.get(auto)
        if cached is not None:
            return cached
        try:
            playlist = scan_preset_playlist(auto, catalog=layer.playlist.catalog)
        except (OSError, ValueError):
            return layer.playlist
        self._auto_display_cache[auto] = playlist
        return playlist

    def _preset_markers(self, layer: LayerRuntime, playlist: PresetPlaylist) -> str:
        """Markers for the current preset row; ``[L]`` is never shown in curation."""
        current = playlist.current
        if current is None:
            return ""
        in_list = (
            not is_preset_curation_mode(self.session.settings.editor_mode)
            and current.name in self._preset_list_basenames(layer)
        )
        return self._library.marker(current, in_preset_list=in_list).strip()

    def _preset_problem(
        self, layer: LayerRuntime, playlist: PresetPlaylist
    ) -> str | None:
        """The preset row's file problem; none inside a missing folder, whose
        directory row carries the mark."""
        current = playlist.current
        health = self.session.preset_health
        if current is None or (
            playlist.collection is None
            and health.dir_problem(playlist.current_dir) is not None
        ):
            return None
        return health.file_problem(layer, current)

    def _preset_list_first_times(self, slot: str) -> tuple[float | None, ...]:
        layer = self.session.layers[slot]
        if layer.preset_switching_trigger != "timer":
            return ()
        return timer_first_times(
            row_clips(self.session, slot, self.duration_sec),
            layer.preset_duration,
            len(layer.preset_list),
        )

    def _preset_list_clip_starts(self, slot: str) -> tuple[float, ...]:
        if not is_each_clip(self.session, slot):
            return ()
        return tuple(
            clip.start
            for clip in row_switching_clips(self.session, slot, self.duration_sec)
            if clip.preset is not None
        )

    def _preset_list_labels(self, entries: list[PresetListEntry]) -> list[str]:
        entries_key = tuple(entries)
        labels = self._preset_list_label_cache.get(entries_key)
        if labels is None:
            labels = preset_list_display_names(entries)
            self._preset_list_label_cache[entries_key] = labels
        return labels

    def _preset_tags(self, playlist: PresetPlaylist) -> tuple[str, ...]:
        current = playlist.current
        return () if current is None else self._library.tags_of(current)

    def _preset_blacklist(
        self, playlist: PresetPlaylist
    ) -> tuple[BlacklistReason, str] | None:
        current = playlist.current
        return None if current is None else self._library.blacklist_reason(current)

    def _preset_list_curation(
        self, entries: list[PresetListEntry]
    ) -> tuple[
        list[str], list[tuple[str, ...]], list[tuple[BlacklistReason, str] | None]
    ]:
        """Each entry's markers, tags, and blacklist reason, cached until curation changes."""
        key = (tuple(entries), self._library.revision)
        cached = self._preset_list_marker_cache.get(key)
        if cached is None:
            cached = (
                [self._library.marker(entry.file).strip() for entry in entries],
                [self._library.tags_of(entry.file) for entry in entries],
                [self._library.blacklist_reason(entry.file) for entry in entries],
            )
            self._preset_list_marker_cache[key] = cached
        return cached

    def _timeline_block(self) -> TimelineBlock:
        """The timeline block, with each selected clip's preset curation marks."""
        block = TimelineBlock.from_session(self.session, self.duration_sec)
        rows = block.selected_clip_preset_rows
        for slot, row in rows.items():
            if row.file is None:
                continue
            rows[slot] = replace(
                row,
                markers=self._library.marker(row.file).strip(),
                tags=self._library.tags_of(row.file),
                blacklist=self._library.blacklist_reason(row.file),
            )
        return block

    @staticmethod
    def _active_preset_list_index(layer: LayerRuntime) -> int | None:
        """Return the preset_list index to highlight, if any.

        While switching runs, that is the list position (paused: where it
        resumes), not the preset being browsed. Otherwise the list item that
        matches the playing preset. Computed only when the view structure rebuilds (``auto_preset_path`` and
        playlist index are part of ``view_state_structure_signature``), so the
        draw path can read a precomputed index without resolving paths per frame.
        """
        paths = layer.preset_list
        if not paths:
            return None
        if layer.switching_list_index is not None:
            return min(layer.switching_list_index, len(paths) - 1)
        active = layer.auto_preset_path
        if active is None:
            current = layer.playlist.current
            if current is not None:
                active = current.resolve()
            elif layer.preset_switching == "on":
                return 0
            else:
                return None
        target = active.resolve()
        target_str = str(target)
        target_posix = target.as_posix()
        for index, entry in enumerate(paths):
            if entry.path in (target_str, target_posix):
                return index
        for index, entry in enumerate(paths):
            if entry.source in (target_str, target_posix):
                return index
        for index, entry in enumerate(paths):
            try:
                if entry.file.resolve() == target:
                    return index
            except OSError:
                continue
        if layer.preset_switching == "on" and layer.auto_preset_path is None:
            return 0
        return None

    def _build_structure(
        self,
        *,
        signature: str,
    ) -> _ViewStateStructure:
        layer_z_order = self.session.layer_z_order
        tracks: dict[str, TrackBlock] = {}
        for slot in layer_z_order:
            layer = self.session.layers[slot]
            display = self._display_playlist(layer)
            # Directory row always reflects browse navigation (Left/Right, Enter, Backspace).
            # The file row alone follows auto_preset_path when switching plays
            # a cast/list preset outside the browse directory.
            directory = layer.playlist.directory_display(
                self.preset_root,
                browse_floor=layer.browse_floor,
            )
            list_markers, list_tags, list_blacklist = self._preset_list_curation(
                layer.preset_list
            )
            tracks[slot] = TrackBlock(
                runtime=layer,
                preset_dir_label=directory.path,
                preset_dir_crumbs=directory_crumbs(
                    layer.playlist,
                    self.preset_root,
                    directory.path,
                ),
                preset_dir_position=directory.position,
                preset_dir_can_go_up=directory.can_go_up,
                preset_dir_can_go_down=directory.can_go_down,
                preset_label=preset_filename_display(display),
                preset_position=preset_position_display(display),
                preset_markers=self._preset_markers(layer, display),
                preset_tags=self._preset_tags(display),
                preset_blacklist=self._preset_blacklist(display),
                preset_empty=not display.paths,
                preset_list_labels=self._preset_list_labels(layer.preset_list),
                preset_list_markers=list_markers,
                preset_list_tags=list_tags,
                preset_list_blacklist=list_blacklist,
                preset_list_clip_starts=self._preset_list_clip_starts(slot),
                preset_list_first_times=self._preset_list_first_times(slot),
                preset_dir_problem=self.session.preset_health.browse_problem(
                    layer.playlist
                ),
                preset_problem=self._preset_problem(layer, display),
                preset_list_problems=self.session.preset_health.list_problems(
                    slot, layer
                ),
                active_preset_list_index=self._active_preset_list_index(layer),
            )

        return _ViewStateStructure(
            signature=signature,
            layer_z_order=layer_z_order,
            tracks=tracks,
        )

    def _patch_tracks(
        self,
        structure: _ViewStateStructure,
        *,
        position_sec: float,
    ) -> dict[str, TrackBlock]:
        from cleave.viz.mixer_controls import mixer_channel_state

        tracks: dict[str, TrackBlock] = {}
        for slot in structure.layer_z_order:
            base = structure.tracks[slot]
            layer = self.session.layers[slot]
            display = self._display_playlist(layer)
            channel = mixer_channel_state(self.session, slot, position_sec)
            list_markers, list_tags, list_blacklist = self._preset_list_curation(
                layer.preset_list
            )
            tracks[slot] = replace(
                base,
                on_screen=layer_on_screen(
                    self.session, slot, position_sec, self.duration_sec
                ),
                switched_off=not layer.enabled,
                mixer_level_pct=channel.level_pct,
                mixer_clip_blend=channel.clip_blend,
                muted=channel.muted,
                preset_label=preset_filename_display(display),
                preset_position=preset_position_display(display),
                preset_markers=self._preset_markers(layer, display),
                preset_tags=self._preset_tags(display),
                preset_blacklist=self._preset_blacklist(display),
                preset_list_labels=self._preset_list_labels(layer.preset_list),
                preset_list_markers=list_markers,
                preset_list_tags=list_tags,
                preset_list_blacklist=list_blacklist,
                preset_list_clip_starts=self._preset_list_clip_starts(slot),
                preset_list_first_times=self._preset_list_first_times(slot),
                preset_dir_problem=self.session.preset_health.browse_problem(
                    layer.playlist
                ),
                preset_problem=self._preset_problem(layer, display),
                preset_list_problems=self.session.preset_health.list_problems(
                    slot, layer
                ),
                stem_silent=layer.stem in self.session.silent_stems,
            )
        return tracks

    def build(
        self,
        *,
        paused: bool,
        position_sec: float | None = None,
        fps: float | None = None,
    ) -> TuningViewState:
        if position_sec is None:
            position_sec = current_sec(self.playback, self.duration_sec)

        self._sync_auto_preset_paths()

        notification = self._get_notification()
        notification_message = notification.message
        notification_remaining_sec = notification.remaining_sec
        notification_elapsed_sec = notification.elapsed_sec
        persistent_notification_message = notification.persistent_message
        persistent_notification_elapsed_sec = notification.persistent_elapsed_sec
        signature = view_state_structure_signature(
            self.session,
            self._config_save,
            duration_sec=self.duration_sec,
            position_sec=position_sec,
        )
        if self._structure is None or self._structure.signature != signature:
            self._structure = self._build_structure(
                signature=signature,
            )
        structure = self._structure

        tracks = self._patch_tracks(
            structure, position_sec=position_sec
        )

        session = self.session
        tl = session.timeline
        return TuningViewState(
            layer_z_order=structure.layer_z_order,
            tracks=tracks,
            paused=paused,
            position_sec=position_sec,
            focus_cursor=self._get_focus_cursor(),
            moving_row=self._get_moving_row(),
            move_mode_preset=self._get_move_mode_preset(),
            persistent_notification_message=persistent_notification_message,
            persistent_notification_elapsed_sec=persistent_notification_elapsed_sec,
            notification_message=notification_message,
            notification_remaining_sec=notification_remaining_sec,
            notification_elapsed_sec=notification_elapsed_sec,
            config_dirty=self._config_save.config_dirty,
            solo_slot=session.solo_slot,
            solo_active=session.solo_slot is not None,
            layer_order=tuple(session.layer_order),
            above_post_fx=frozenset(filter(session.above_post_fx, session.layer_order)),
            text=TextLayersBlock.from_session(
                session, self.duration_sec, position_sec
            ),
            post_fx=PostFxBlock.from_session(session),
            layout=LayoutBlock.from_runtime(session.layout),
            timeline=self._timeline_block(),
            settings=SettingsBlock.from_session(
                session,
                self._config_save.cfg.editor,
                None
                if self._get_screening_settings is None
                else self._get_screening_settings(),
                frame_timer=self._get_frame_timer(),
            ),
            project=ProjectBlock.from_session(session),
            preset_library=self._library.overview(),
            timeline_recording=tl.recording,
            help_visible=self.session.help_visible,
            mixer_audio_line=session.mixer_audio_line,
            mixer_locked=session.mixer_locked,
            folded_split=frozenset(self._get_folded_split()),
            fps=fps,
        )
