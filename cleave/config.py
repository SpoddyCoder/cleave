"""Load Cleave YAML configuration for Milkdrop preset and compositor settings."""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, TextIO

if TYPE_CHECKING:
    from cleave.user_config import UserConfig

import yaml

# Avoid PyYAML folding long preset paths across lines (can corrupt mid-token paths).
_YAML_DUMP_WIDTH = 2**31 - 1

from cleave.blend_modes import BlendMode
from cleave.config_schema.text_layers import (
    TextAlign,
    TextAnimationEasing,
)
from cleave.paths import default_preset_root, default_texture_paths, resource_dir
from cleave.layer_colour import LayerColour
from cleave.layer_order import complete_layer_order, visualizer_slots
from cleave.placement import CardPlacement, Placement
from cleave.preset_library import PresetCollection
from cleave.preset_list_entry import PresetListEntry
from cleave.effects.constants import clamp_effect_pct
from cleave.stems import (
    DEFAULT_STEM_COUNT,
    STEM_COUNTS,
    StemCount,
    StemSource,
    split_count_for,
    stem_control_label,
    stem_sources,
)
from cleave.project import (
    DEFAULT_PROJECT_SLUG,
    ProjectManifest,
    ProjectRenderSettings,
    load_manifest,
    manifest_path,
)
from cleave.config_schema.descriptors import (
    ParseCtx,
    as_mapping,
    require_non_negative_number,
)
from cleave.config_schema.editor import (
    AUDIO_GAIN_MAX,
    AUDIO_GAIN_MIN,
    DEFAULT_FULL_MIX_AUDIO_GAIN,
    DEFAULT_MIX_BLEND_PCT,
    DEFAULT_STEM_AUDIO_GAIN,
    DEFAULT_NOTIFICATION_DISPLAY_SEC,
    DEFAULT_AUDIO_LATENCY_MS,
    DEFAULT_TAP_LATENCY_MS,
    DEFAULT_HELP_WIDTH,
    DEFAULT_NAVIGATOR_HEIGHT,
    DEFAULT_TIMELINE_HEIGHT,
    DEFAULT_THEME,
    DEFAULT_UI_SCALE,
    DEFAULT_INSPECTOR_WIDTH,
    DEFAULT_HELP_SIDE,
    DEFAULT_HIGHLIGHT_NEW_PAGE,
    DEFAULT_SHOW_FPS,
    DEFAULT_SHOW_TIMELINE_STRIP,
    DEFAULT_SHOW_TOOLTIPS,
    DEFAULT_ANIMATED_SPLASH,
    DEFAULT_SPLASH_PRESET,
    DEFAULT_CHECK_FOR_UPDATES,
    DEFAULT_CRASH_LOG,
    DEFAULT_HOLD_SPLASH,
    DEFAULT_HIGH_PRECISION_RENDERING,
    DEFAULT_SIMULATED_SCREEN,
    SimulatedScreen,
    DEFAULT_NAVIGATOR_EXPAND_CLICK,
    DEFAULT_NAVIGATOR_SECTIONS,
    HighPrecisionRendering,
    SplashPreset,
    NavigatorExpandClick,
    NavigatorSections,
    DEFAULT_NAVIGATOR_SIDE,
    DEFAULT_EDITOR_PREVIEW_QUALITY,
    EDITOR_PREVIEW_QUALITIES,
    ColumnSide,
    EditorPreviewQuality,
    clamp_audio_gain,
    editor_config_from_settings,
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
    DEFAULT_LAYER_SLOTS,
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
    parse_layers_section,
)
from cleave.config_schema.project_render import (
    DEFAULT_HDR_PEAK_NITS,
    DEFAULT_PROJECT_RENDER_FORMAT,
    DEFAULT_PROJECT_RENDER_QUALITY,
    DEFAULT_RENDER_FPS,
    DEFAULT_SDR_WHITE_NITS,
    ProjectRenderFormat,
    ProjectRenderQuality,
)
from cleave.config_schema.project_resolution import (
    DEFAULT_RESOLUTION_HEIGHT,
    DEFAULT_RESOLUTION_WIDTH,
)
from cleave.song_length import SongLengthUnit
from cleave.stem_presence import StemSnap
from cleave.config_schema.render import (
    CHROMA_BOOST_APPLY_MODES,
    CHROMA_BOOST_VARIANTS,
    DEFAULT_HIGHLIGHT_ROLLOFF_APPLY_MODE,
    DEFAULT_HIGHLIGHT_ROLLOFF_CURVE,
    DEFAULT_RENDER_LAYOUT_LOCKED,
    DEFAULT_RENDER_LAYOUT_SPLIT_BLEND_MODE,
    DEFAULT_RENDER_LAYOUT_SPLIT_OPACITY_PCT,
    DEFAULT_RENDER_LAYOUT_TRANSITION,
    DEFAULT_RENDER_LAYOUT_TRANSITION_UNIT,
    DEFAULT_RENDER_LAYOUT_WASHOUT_GUARDS,
    DEFAULT_RENDER_POST_FX_LOCKED,
    DEFAULT_TEXT_ANIMATION_TYPE,
    DEFAULT_TEXT_BACKGROUND_COLOUR,
    DEFAULT_TEXT_BACKGROUND_OPACITY,
    DEFAULT_TEXT_BACKGROUND_PADDING,
    DEFAULT_TEXT_BODY_FONT_SIZE,
    DEFAULT_TEXT_BORDER_COLOUR,
    DEFAULT_TEXT_BORDER_WIDTH,
    DEFAULT_TEXT_COLOUR,
    DEFAULT_TEXT_FONT,
    DEFAULT_TEXT_SLIDE_DIRECTION,
    DEFAULT_TEXT_TITLE_FONT_SIZE,
    DEFAULT_TEXT_TITLE_MARGIN_BOTTOM,
    DEFAULT_VISUAL_LIMITER_ENABLED,
    DEFAULT_VISUAL_LIMITER_RATIO,
    DEFAULT_VISUAL_LIMITER_RELEASE,
    DEFAULT_VISUAL_LIMITER_THRESHOLD,
    HIGHLIGHT_ROLLOFF_APPLY_MODES,
    HIGHLIGHT_ROLLOFF_CURVES,
    TEXT_ANIMATION_TYPES,
    TEXT_SLIDE_DIRECTIONS,
    BloomBlend,
    ChromaBoostApplyMode,
    ChromaBoostVariant,
    FadeCurve,
    HighlightRolloffApplyMode,
    HighlightRolloffCurve,
    LayoutMode,
    MirrorMode,
    SplitPattern,
    TextAnimationType,
    TextSlideDirection,
    default_chroma_boost_runtime_values,
    default_highlight_rolloff_runtime_values,
    parse_render_section,
)
from cleave.text_layers import TextClips
from cleave.config_schema.mixer import (
    DEFAULT_MIXER_AUDIO_LINE,
    DEFAULT_MIXER_LOCKED,
    parse_mixer_audio_line,
    parse_mixer_locked,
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
    parse_timeline_section,
)
from cleave.timeline import TimelineLane

VIZ_CONFIG_FILENAME = "cleave-viz.yaml"


_TEMPLATE_FILENAMES: dict[StemCount, str] = {
    0: "cleave-viz-mix.yaml",
    4: VIZ_CONFIG_FILENAME,
    6: "cleave-viz-6.yaml",
}


def bundled_viz_template_path(stem_count: StemCount = DEFAULT_STEM_COUNT) -> Path:
    """Return the shipped creative YAML template for a *stem_count* project.

    The 4-stem template has a layer per stem; the 6-stem one adds guitar and
    piano layers. A full mix project's has one layer, on the full mix. None
    is ever an active session.
    """
    name = _TEMPLATE_FILENAMES[stem_count]
    return resource_dir() / "assets" / "project-templates" / name


@dataclass(frozen=True)
class PathsConfig:
    preset_root: Path
    texture_paths: tuple[Path, ...]


@dataclass(frozen=True)
class LayerConfig:
    preset: Path
    stem: StemSource
    # Where the layer browses when that is not the preset's own folder: another
    # folder, or a collection such as a favourite tag.
    preset_folder: Path | PresetCollection | None = None
    enabled: bool = DEFAULT_LAYER_ENABLED
    opacity: float = DEFAULT_LAYER_OPACITY
    audio_gain: float | None = None
    mix_blend_pct: int = DEFAULT_MIX_BLEND_PCT
    effects: dict[str, dict[str, int]] = field(default_factory=dict)
    colour: LayerColour = DEFAULT_LAYER_COLOUR
    blend_mode: BlendMode = DEFAULT_BLEND_MODE[DEFAULT_NEW_LAYER_STEM]
    locked: bool = DEFAULT_LAYER_LOCKED
    follow_stem: bool = DEFAULT_LAYER_FOLLOW_STEM
    # Empty while it goes by its stem.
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
    preset_switching_list: list[PresetListEntry] = field(default_factory=list)
    # The layer's own clips. None while it follows its stem.
    lane: TimelineLane | None = None
    placed: bool = DEFAULT_LAYER_PLACED
    placement: Placement = DEFAULT_LAYER_PLACEMENT
    edge_softness_pct: int = DEFAULT_EDGE_SOFTNESS_PCT
    in_split: bool = DEFAULT_LAYER_IN_SPLIT


@dataclass(frozen=True)
class EditorConfig:
    preview_quality: EditorPreviewQuality = DEFAULT_EDITOR_PREVIEW_QUALITY
    notification_display_sec: int = DEFAULT_NOTIFICATION_DISPLAY_SEC
    audio_latency_ms: int = DEFAULT_AUDIO_LATENCY_MS
    tap_latency_ms: int = DEFAULT_TAP_LATENCY_MS
    inspector_width: int = DEFAULT_INSPECTOR_WIDTH
    help_width: int = DEFAULT_HELP_WIDTH
    navigator_height: int = DEFAULT_NAVIGATOR_HEIGHT
    timeline_height: int = DEFAULT_TIMELINE_HEIGHT
    theme: str = DEFAULT_THEME
    ui_scale: int = DEFAULT_UI_SCALE
    navigator_side: ColumnSide = DEFAULT_NAVIGATOR_SIDE
    help_side: ColumnSide = DEFAULT_HELP_SIDE
    navigator_sections: NavigatorSections = DEFAULT_NAVIGATOR_SECTIONS
    navigator_expand_click: NavigatorExpandClick = DEFAULT_NAVIGATOR_EXPAND_CLICK
    highlight_new_page: bool = DEFAULT_HIGHLIGHT_NEW_PAGE
    show_tooltips: bool = DEFAULT_SHOW_TOOLTIPS
    show_fps: bool = DEFAULT_SHOW_FPS
    show_timeline_strip: bool = DEFAULT_SHOW_TIMELINE_STRIP
    animated_splash: bool = DEFAULT_ANIMATED_SPLASH
    splash_preset: SplashPreset = DEFAULT_SPLASH_PRESET
    check_for_updates: bool = DEFAULT_CHECK_FOR_UPDATES
    crash_log: bool = DEFAULT_CRASH_LOG
    hold_splash: bool = DEFAULT_HOLD_SPLASH
    high_precision_rendering: HighPrecisionRendering = DEFAULT_HIGH_PRECISION_RENDERING
    simulated_screen: SimulatedScreen = DEFAULT_SIMULATED_SCREEN


@dataclass(frozen=True)
class TextBlockConfig:
    """Words and their look. ``align`` lines up lines of different lengths."""

    content: str
    font: str
    font_size: int
    colour: tuple[int, int, int]
    background_colour: tuple[int, int, int] | None = None
    margin_bottom: int = 0
    align: TextAlign = "left"


@dataclass(frozen=True)
class TextBorderConfig:
    colour: tuple[int, int, int]
    width: int


@dataclass(frozen=True)
class TextBackgroundConfig:
    padding: int
    colour: tuple[int, int, int]
    opacity: float
    border: TextBorderConfig


@dataclass(frozen=True)
class TextAnimationConfig:
    type: TextAnimationType
    slide_direction: TextSlideDirection
    duration: float
    easing: TextAnimationEasing
    appear_at: float
    display_time: float


@dataclass(frozen=True)
class TextCardConfig:
    """One clip of a text layer, as it is drawn. Only one of ``title`` and
    ``body`` can be None."""

    enabled: bool
    title: TextBlockConfig | None
    body: TextBlockConfig | None
    animation: TextAnimationConfig
    placement: CardPlacement
    background: TextBackgroundConfig


@dataclass(frozen=True)
class TextLayerAnimationConfig:
    """How a clip comes and goes. The clip has the times."""

    type: TextAnimationType
    slide_direction: TextSlideDirection
    duration: float
    easing: TextAnimationEasing


@dataclass(frozen=True)
class TextLayerTitleConfig:
    """The look of a clip's title."""

    font: str
    font_size: int
    colour: tuple[int, int, int]
    background_colour: tuple[int, int, int] | None
    margin_bottom: int


@dataclass(frozen=True)
class TextLayerBodyConfig:
    """The look of a clip's body."""

    font: str
    font_size: int
    colour: tuple[int, int, int]
    background_colour: tuple[int, int, int] | None
    align: TextAlign


@dataclass(frozen=True)
class TextLayerConfig:
    """A row of text clips, each with its own look. Swapped whole when edited."""

    id: str
    name: str
    enabled: bool
    locked: bool
    clips: TextClips


@dataclass(frozen=True)
class HighlightRolloffConfig:
    enabled: bool
    mode: HighlightRolloffApplyMode
    curve: HighlightRolloffCurve
    threshold_pct: int
    ceiling_pct: int
    strength_pct: int
    softness_pct: int


@dataclass(frozen=True)
class ChromaBoostConfig:
    enabled: bool
    mode: ChromaBoostApplyMode
    variant: ChromaBoostVariant
    amount_pct: int


@dataclass(frozen=True)
class FadeSideConfig:
    start: float
    end: float
    type: FadeCurve


@dataclass(frozen=True)
class FadeConfig:
    enabled: bool
    fade_in: FadeSideConfig
    fade_out: FadeSideConfig


@dataclass(frozen=True)
class VisualLimiterConfig:
    """Live visual limiter knobs under ``render.layout.limiter``."""

    enabled: bool = DEFAULT_VISUAL_LIMITER_ENABLED
    threshold: float = DEFAULT_VISUAL_LIMITER_THRESHOLD
    ratio: float = DEFAULT_VISUAL_LIMITER_RATIO
    release: float = DEFAULT_VISUAL_LIMITER_RELEASE


@dataclass(frozen=True)
class BloomConfig:
    enabled: bool
    threshold_pct: int
    radius_pct: float
    strength_pct: int
    blend: BloomBlend


@dataclass(frozen=True)
class MirrorConfig:
    enabled: bool
    mode: MirrorMode
    flip: bool
    segments: int
    rotation_deg: int
    spin_deg_per_sec: int
    zoom_pct: int


@dataclass(frozen=True)
class ColourConfig:
    enabled: bool
    brightness_pct: int
    contrast_pct: int
    saturation_pct: int
    hue_deg: int
    temperature_pct: int
    shadows_pct: int
    midtones_pct: int
    highlights_pct: int


@dataclass(frozen=True)
class RenderPostFxConfig:
    fade: FadeConfig
    bloom: BloomConfig
    mirror: MirrorConfig
    colour: ColourConfig
    locked: bool = DEFAULT_RENDER_POST_FX_LOCKED


@dataclass(frozen=True)
class RenderLayoutConfig:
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
    # All three stand down while the Washout Guards are off, or with nothing for
    # them to act on (``TuningSession.guards_act``).
    highlight_rolloff: HighlightRolloffConfig = field(
        default_factory=lambda: HighlightRolloffConfig(
            **default_highlight_rolloff_runtime_values()
        )
    )
    chroma_boost: ChromaBoostConfig = field(
        default_factory=lambda: ChromaBoostConfig(
            **default_chroma_boost_runtime_values()
        )
    )
    limiter: VisualLimiterConfig = field(default_factory=VisualLimiterConfig)


@dataclass(frozen=True)
class RenderConfig:
    post_fx: RenderPostFxConfig | None = None
    layout: RenderLayoutConfig | None = None


@dataclass(frozen=True)
class TimelineFadeGroupConfig:
    enabled: bool = DEFAULT_TIMELINE_SOFT_FADES_ENABLED
    fade_in: float = DEFAULT_TIMELINE_SOFT_FADE_IN
    fade_out: float = DEFAULT_TIMELINE_SOFT_FADE_OUT
    fade_unit: SongLengthUnit = DEFAULT_TIMELINE_FADE_UNIT
    crossfade: bool = DEFAULT_TIMELINE_SOFT_CROSSFADE


def default_hard_timeline_fade_group_config() -> TimelineFadeGroupConfig:
    return TimelineFadeGroupConfig(
        enabled=DEFAULT_TIMELINE_HARD_FADES_ENABLED,
        fade_in=DEFAULT_TIMELINE_HARD_FADE_IN,
        fade_out=DEFAULT_TIMELINE_HARD_FADE_OUT,
        crossfade=DEFAULT_TIMELINE_HARD_CROSSFADE,
    )


def default_soft_timeline_fade_group_config() -> TimelineFadeGroupConfig:
    return TimelineFadeGroupConfig(
        enabled=DEFAULT_TIMELINE_SOFT_FADES_ENABLED,
        fade_in=DEFAULT_TIMELINE_SOFT_FADE_IN,
        fade_out=DEFAULT_TIMELINE_SOFT_FADE_OUT,
        crossfade=DEFAULT_TIMELINE_SOFT_CROSSFADE,
    )


@dataclass(frozen=True)
class TimelineCutsConfig:
    hard: TimelineFadeGroupConfig = field(
        default_factory=default_hard_timeline_fade_group_config
    )
    soft: TimelineFadeGroupConfig = field(
        default_factory=default_soft_timeline_fade_group_config
    )



@dataclass(frozen=True)
class TimelineConfig:
    locked: bool = DEFAULT_TIMELINE_LOCKED
    cuts: TimelineCutsConfig = field(default_factory=TimelineCutsConfig)
    placement_snap: TimelinePlacementSnap = DEFAULT_TIMELINE_PLACEMENT_SNAP
    marker_snap: bool = DEFAULT_TIMELINE_MARKER_SNAP
    markers_move_clips: bool = DEFAULT_TIMELINE_MARKERS_MOVE_CLIPS
    bar_phase: int = DEFAULT_TIMELINE_BAR_PHASE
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


@dataclass
class CleaveConfig:
    paths: PathsConfig
    layers: dict[str, LayerConfig]
    editor: EditorConfig
    config_path: Path
    user_config_path: Path
    # Every layer and the Post-FX line, front to back: see ``cleave.layer_order``.
    layer_order: list[str] = field(default_factory=lambda: list(DEFAULT_LAYER_SLOTS))
    # In the order they have there.
    text_layers: tuple[TextLayerConfig, ...] = ()
    render: RenderConfig | None = None
    timeline: TimelineConfig | None = None
    mixer_audio_line: bool = DEFAULT_MIXER_AUDIO_LINE
    mixer_locked: bool = DEFAULT_MIXER_LOCKED
    full_mix_audio_gain: float = DEFAULT_FULL_MIX_AUDIO_GAIN
    stem_audio_gain: float = DEFAULT_STEM_AUDIO_GAIN
    resolution_width: int = DEFAULT_RESOLUTION_WIDTH
    resolution_height: int = DEFAULT_RESOLUTION_HEIGHT
    render_fps: int = DEFAULT_RENDER_FPS
    render_quality: ProjectRenderQuality = DEFAULT_PROJECT_RENDER_QUALITY
    render_format: ProjectRenderFormat = DEFAULT_PROJECT_RENDER_FORMAT
    render_hdr_peak_nits: int = DEFAULT_HDR_PEAK_NITS
    render_sdr_white_nits: int = DEFAULT_SDR_WHITE_NITS
    project_slug: str = DEFAULT_PROJECT_SLUG
    stem_count: StemCount = DEFAULT_STEM_COUNT

    def __post_init__(self) -> None:
        self.layer_order = complete_layer_order(
            self.layer_order, (layer.id for layer in self.text_layers)
        )

    @property
    def layer_z_order(self) -> tuple[str, ...]:
        """The visualizers, front to back."""
        return visualizer_slots(self.layer_order)

    def layers_in_z_order(self) -> list[tuple[str, LayerConfig]]:
        """Return layers in compositor draw order (bottom-to-top)."""
        return [(name, self.layers[name]) for name in reversed(self.layer_z_order)]


def render_fps(cfg: CleaveConfig) -> int:
    """Offline render output frame rate from project.yaml."""
    return cfg.render_fps


def project_resolution(cfg: CleaveConfig) -> tuple[int, int]:
    """Project resolution from project.yaml (render output and live preview)."""
    return cfg.resolution_width, cfg.resolution_height


def _expand_path(path: Path | str) -> Path:
    return Path(os.path.expanduser(str(path))).resolve()


def project_viz_config_path(project_dir: Path) -> Path:
    """Return the default per-project visualizer config path."""
    return project_dir.resolve() / VIZ_CONFIG_FILENAME


def ensure_project_viz_config(
    project_dir: Path, stem_count: StemCount = DEFAULT_STEM_COUNT
) -> Path:
    """Copy the *stem_count* template into *project_dir* when cleave-viz.yaml is missing."""
    dst = project_viz_config_path(project_dir)
    if dst.is_file():
        return dst

    src = bundled_viz_template_path(stem_count)
    if not src.is_file():
        raise FileNotFoundError(f"config template not found: {src}")

    project_dir.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(src.read_bytes())
    return dst


def remap_layers_to_stem_count(project_dir: Path, stem_count: StemCount) -> bool:
    """Move layers whose stem a *stem_count* split lacks onto ``other``.

    A 4-stem split folds guitar and piano into ``other``, so their layers
    follow it. Their Cleave Effects are cleared, since drivers depend on the
    stem. True when cleave-viz.yaml changed.
    """
    path = project_viz_config_path(project_dir)
    if not path.is_file():
        return False
    with path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    layers = data.get("layers") if isinstance(data, dict) else None
    if not isinstance(layers, list):
        return False
    allowed = stem_sources(stem_count)
    changed = False
    for layer in layers:
        if not isinstance(layer, dict):
            continue
        stem = layer.get("stem")
        if isinstance(stem, str) and stem not in allowed:
            layer["stem"] = "other"
            layer.pop("effects", None)
            changed = True
    if changed:
        with path.open("w", encoding="utf-8") as fh:
            dump_yaml(data, fh)
    return changed


def drive_layer_from_stem(config_path: Path, slot: str, stem: StemSource) -> bool:
    """Drive the visualizer *slot* in the YAML at *config_path* from *stem*.

    As in the editor, its Cleave Effects are cleared, since drivers depend on
    the stem. False when the file has no such visualizer.
    """
    with config_path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    layers = data.get("layers") if isinstance(data, dict) else None
    for layer in layers if isinstance(layers, list) else ():
        if isinstance(layer, dict) and layer.get("id") == slot:
            layer["stem"] = stem
            layer.pop("effects", None)
            with config_path.open("w", encoding="utf-8") as fh:
                dump_yaml(data, fh)
            return True
    return False


def _validate_layer_stems(
    layers: Mapping[str, LayerConfig], stem_count: StemCount
) -> None:
    allowed = stem_sources(stem_count)
    for slot, layer in layers.items():
        if layer.stem not in allowed:
            raise ValueError(
                f"layers.{slot}.stem {stem_control_label(layer.stem)!r} is not "
                f"in this project; separate it into "
                f"{split_count_for(layer.stem)} stems from the Project menu"
            )


def find_config_path(
    config_path: Path | None = None,
    project_root: Path | None = None,
) -> Path | None:
    """Locate config: CLI override, then project cleave-viz.yaml."""
    if config_path is not None:
        return _expand_path(config_path)

    root = project_root.resolve() if project_root is not None else Path.cwd()
    local_path = root / VIZ_CONFIG_FILENAME
    if not local_path.is_file():
        return None
    resolved = local_path.resolve()
    if any(
        resolved == bundled_viz_template_path(count).resolve()
        for count in STEM_COUNTS
    ):
        return None
    return resolved


def _parse_paths(data: dict[str, Any], user_cfg: UserConfig) -> PathsConfig:
    raw_paths = data.get("paths")
    if raw_paths is None:
        paths: dict[str, Any] = {}
    else:
        paths = as_mapping(raw_paths, "paths")

    if "preset_root" in paths:
        preset_root = _expand_path(paths["preset_root"])
    elif user_cfg.preset_root is not None:
        preset_root = user_cfg.preset_root
    else:
        preset_root = default_preset_root()

    if "texture_paths" in paths:
        raw_texture_paths = paths["texture_paths"]
        if not isinstance(raw_texture_paths, list):
            raise ValueError("paths.texture_paths must be a list")
        if not raw_texture_paths:
            raise ValueError("paths.texture_paths must not be empty")
        texture_paths = tuple(_expand_path(path) for path in raw_texture_paths)
    elif user_cfg.texture_paths is not None:
        texture_paths = user_cfg.texture_paths
    else:
        texture_paths = default_texture_paths()

    return PathsConfig(preset_root=preset_root, texture_paths=texture_paths)


def missing_preset_anchors(
    preset_by_slot: Mapping[str, Path | None],
) -> list[tuple[str, Path | None]]:
    """Layer slots whose current playlist preset is missing on disk."""
    return [
        (slot, path)
        for slot, path in preset_by_slot.items()
        if path is None or not path.exists()
    ]


def missing_preset_anchor_notification(
    preset_by_slot: Mapping[str, Path | None],
    layer_z_order: Sequence[str],
) -> str | None:
    """Short panel/stderr message naming the panel layers whose preset anchor is missing."""
    missing = missing_preset_anchors(preset_by_slot)
    if not missing:
        return None
    numbers = sorted(
        layer_z_order.index(slot) + 1 for slot, _ in missing if slot in layer_z_order
    )
    if len(numbers) == 1:
        return f"Visualizer {numbers[0]}: missing preset anchor"
    joined = ", ".join(str(n) for n in numbers)
    return f"Visualizers {joined}: missing preset anchors"


def _validate_presets(layers: dict[str, LayerConfig]) -> None:
    """Reject existing anchors that are neither a directory nor a ``.milk`` file.

    Missing anchors are allowed (restored projects may lack browse packs); callers
    surface them via :func:`missing_preset_anchor_notification`.
    """
    invalid: list[str] = []

    for name, layer in layers.items():
        preset = layer.preset
        if not preset.exists():
            continue
        if preset.is_dir():
            continue
        if preset.is_file():
            if preset.suffix.lower() != ".milk":
                invalid.append(f"{name}: {preset}")
            continue
        invalid.append(f"{name}: {preset}")

    if invalid:
        raise ValueError(
            "preset must be a .milk file or directory:\n  "
            + "\n  ".join(invalid)
        )


def _parse_layers(
    data: dict[str, Any], preset_root: Path, cfg_dir: Path | None = None
) -> tuple[dict[str, LayerConfig], tuple[TextLayerConfig, ...], list[str]]:
    ctx = ParseCtx(preset_root=preset_root, cfg_dir=cfg_dir)
    return parse_layers_section(data, ctx)


def _manifest_for_config(
    config_path: Path, project_root: Path | None
) -> ProjectManifest | None:
    directories: list[Path] = []
    if project_root is not None:
        directories.append(project_root.resolve())
    directories.append(config_path.parent)
    seen: set[Path] = set()
    for directory in directories:
        resolved = directory.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        if manifest_path(resolved).is_file():
            return load_manifest(resolved)
    return None


def load_config(
    config_path: Path | None = None,
    project_root: Path | None = None,
    user_config_path: Path | None = None,
) -> CleaveConfig:
    """Load, parse, and validate Cleave YAML configuration."""
    from cleave.user_config import load_user_config

    user_cfg = load_user_config(user_config_path)
    path = find_config_path(config_path, project_root)
    if path is None:
        raise FileNotFoundError(
            f"no {VIZ_CONFIG_FILENAME} found; create one in the project directory"
        )
    if not path.is_file():
        raise FileNotFoundError(f"config file not found: {path}")

    with path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh)

    if not isinstance(data, dict):
        raise ValueError(f"config root must be a mapping: {path}")

    paths = _parse_paths(data, user_cfg)
    editor = editor_config_from_settings(user_cfg.editor)
    render = parse_render_section(data)
    layers, text_layers, layer_order = _parse_layers(data, paths.preset_root, path.parent)
    timeline = parse_timeline_section(data)
    mixer_audio_line = parse_mixer_audio_line(data)
    mixer_locked = parse_mixer_locked(data)
    _validate_presets(layers)

    manifest = _manifest_for_config(path, project_root)
    if manifest is not None and manifest.audio_gain is not None:
        full_mix_audio_gain = manifest.audio_gain.full_mix
        stem_audio_gain = manifest.audio_gain.stems
    else:
        full_mix_audio_gain = DEFAULT_FULL_MIX_AUDIO_GAIN
        stem_audio_gain = DEFAULT_STEM_AUDIO_GAIN
    if manifest is not None and manifest.resolution is not None:
        resolution_width = manifest.resolution.width
        resolution_height = manifest.resolution.height
    else:
        resolution_width = DEFAULT_RESOLUTION_WIDTH
        resolution_height = DEFAULT_RESOLUTION_HEIGHT
    if manifest is not None and manifest.render is not None:
        render_settings = manifest.render
    else:
        render_settings = ProjectRenderSettings()
    project_slug = manifest.slug if manifest is not None else DEFAULT_PROJECT_SLUG
    if manifest is not None:
        from cleave.model_weights import stem_count_for_model

        stem_count = stem_count_for_model(manifest.demucs_model)
    else:
        stem_count = DEFAULT_STEM_COUNT
    _validate_layer_stems(layers, stem_count)

    return CleaveConfig(
        paths=paths,
        layers=layers,
        editor=editor,
        config_path=path,
        user_config_path=user_cfg.path,
        layer_order=layer_order,
        text_layers=text_layers,
        render=render,
        timeline=timeline,
        mixer_audio_line=mixer_audio_line,
        mixer_locked=mixer_locked,
        full_mix_audio_gain=full_mix_audio_gain,
        stem_audio_gain=stem_audio_gain,
        resolution_width=resolution_width,
        resolution_height=resolution_height,
        render_fps=render_settings.fps,
        render_quality=render_settings.quality,
        render_format=render_settings.format,
        render_hdr_peak_nits=render_settings.hdr_peak_nits,
        render_sdr_white_nits=render_settings.sdr_white_nits,
        project_slug=project_slug,
        stem_count=stem_count,
    )


def dump_yaml(data: Any, fh: TextIO) -> None:
    """Write Cleave config YAML without folding long scalar values."""
    yaml.safe_dump(
        data,
        fh,
        default_flow_style=False,
        sort_keys=False,
        width=_YAML_DUMP_WIDTH,
    )
