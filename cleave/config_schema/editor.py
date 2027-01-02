"""Editor user-config YAML parse, serialize, and defaults."""

from __future__ import annotations

from typing import Any, Literal

from cleave.config_schema.descriptors import (
    FieldDescriptor,
    ParseCtx,
    PersistCtx,
    as_mapping,
    dump_fields,
    dump_scalar,
    parse_field,
    require_non_negative_number,
)

DEFAULT_FULL_MIX_AUDIO_GAIN = 1.0
DEFAULT_STEM_AUDIO_GAIN = 1.5
AUDIO_GAIN_MIN = 0.0
AUDIO_GAIN_MAX = 5.0
# Share of the full mix a layer feeds projectM on top of its stem, in percent.
DEFAULT_MIX_BLEND_PCT = 0
MIX_BLEND_MAX_PCT = 100

EditorPreviewQuality = Literal[
    "output", "full-quality", "balanced", "performance", "ultra-performance"
]

# Lowest to highest, so a forward step raises quality.
EDITOR_PREVIEW_QUALITIES: tuple[EditorPreviewQuality, ...] = (
    "ultra-performance",
    "performance",
    "balanced",
    "full-quality",
    "output",
)

# Menu labels, in sentence case.
EDITOR_PREVIEW_QUALITY_LABELS: dict[EditorPreviewQuality, str] = {
    "ultra-performance": "Ultra performance",
    "performance": "Performance",
    "balanced": "Balanced",
    "full-quality": "Full quality",
    "output": "Output",
}

DEFAULT_EDITOR_PREVIEW_QUALITY: EditorPreviewQuality = "full-quality"
# The first-run choice when the GL renderer is software (no graphics card).
SOFTWARE_RENDERER_PREVIEW_QUALITY: EditorPreviewQuality = "performance"
DEFAULT_AUDIO_LATENCY_MS = 0
MAX_AUDIO_LATENCY_MS = 2000
DEFAULT_TAP_LATENCY_MS = 0
# Taps may land before the sound (people tap ahead of a steady beat).
MIN_TAP_LATENCY_MS = -250
MAX_TAP_LATENCY_MS = 750
DEFAULT_NOTIFICATION_DISPLAY_SEC = 10
NOTIFICATION_DISPLAY_MAX_SEC = 20

# Wide enough for labels and stepped values, with room to spare at 100% UI scale.
# The navigator and the inspector share this stack width.
DEFAULT_INSPECTOR_WIDTH = 600
# The help column opens as wide as the navigator and inspector stack.
DEFAULT_HELP_WIDTH = DEFAULT_INSPECTOR_WIDTH
# Navigator height in the shared stack. 0 fits the navigator to its rows.
DEFAULT_NAVIGATOR_HEIGHT = 0
# Timeline band height. 0 fits the band to its rows.
DEFAULT_TIMELINE_HEIGHT = 0
# Editor chrome scale in percent: text plus the spacing around it.
DEFAULT_UI_SCALE = 100
UI_SCALE_MIN = 80
UI_SCALE_MAX = 200
# Colour theme of the editor chrome, by id. The editor resolves it against
# its themes; an id it does not know shows the default theme.
DEFAULT_THEME = "ultraviolet"
# Side columns stay at least this wide once the display can hold every open
# side column and the minimum visualiser. A narrower window skips the floor.
MIN_COLUMN_WIDTH = 60
# The navigator and inspector stack stays at least this wide at 100% UI
# scale, so inspector rows keep room for their value controls.
MIN_INSPECTOR_WIDTH = 390
# The help column stays at least this wide at 100% UI scale.
MIN_HELP_WIDTH = 240
# Navigator and inspector each stay at least this tall at 100% UI scale once
# the user drags the split between them.
MIN_PANE_HEIGHT = 100
# A splitter drag leaves the preview at least this wide.
MIN_VISUALISER_WIDTH = 100
# The timeline band can be dragged up to this share of the window height.
TIMELINE_MAX_SCREEN_FRACTION = 0.5

ColumnSide = Literal["left", "right"]

COLUMN_SIDES: tuple[ColumnSide, ...] = ("left", "right")
DEFAULT_NAVIGATOR_SIDE: ColumnSide = "right"
DEFAULT_HELP_SIDE: ColumnSide = "right"
# Flash the inspector title (and scroll a long one) when a new page opens.
DEFAULT_HIGHLIGHT_NEW_PAGE = True
# Show hover tooltips in the editor chrome.
DEFAULT_SHOW_TOOLTIPS = True
# Show the live frame rate over the preview.
DEFAULT_SHOW_FPS = False
# Whether the timeline strip shows along the bottom of the window.
DEFAULT_SHOW_TIMELINE_STRIP = True
# Play projectM behind the screens shown before the editor opens.
DEFAULT_ANIMATED_SPLASH = True
# Which preset the animated splash plays: Cleave's own, or a random one from the
# user's packs, which falls back to Cleave's own while there are none.
SplashPreset = Literal["default", "random"]

SPLASH_PRESETS: tuple[SplashPreset, ...] = ("default", "random")
DEFAULT_SPLASH_PRESET: SplashPreset = "random"
# Ask GitHub for a newer release when the editor starts, at most once a day.
DEFAULT_CHECK_FOR_UPDATES = True
# Write Python tracebacks to crash.log on a hard crash. Read at editor start.
DEFAULT_CRASH_LOG = False
# Hold the splash until a key or click, Space playing another preset.
DEFAULT_HOLD_SPLASH = False

# Render buffers at 16 bits per channel where the graphics card can (auto),
# or always at 8 (off), for weak integrated graphics. A machine setting.
HighPrecisionRendering = Literal["off", "auto"]

HIGH_PRECISION_RENDERINGS: tuple[HighPrecisionRendering, ...] = ("off", "auto")
HIGH_PRECISION_RENDERING_LABELS: dict[HighPrecisionRendering, str] = {
    "off": "off",
    "auto": "auto",
}
DEFAULT_HIGH_PRECISION_RENDERING: HighPrecisionRendering = "auto"

# Open the editor as though the display were this size (width x height), to
# check first-launch sizing and layout on one monitor. Read at editor start.
SimulatedScreen = Literal[
    "off", "1920x1080", "2560x1440", "3440x1440", "3840x2160", "5120x1440"
]

SIMULATED_SCREENS: tuple[SimulatedScreen, ...] = (
    "off",
    "1920x1080",
    "2560x1440",
    "3440x1440",
    "3840x2160",
    "5120x1440",
)
DEFAULT_SIMULATED_SCREEN: SimulatedScreen = "off"

# Which navigator sections stay open. ``keep-open`` leaves them to the user.
# ``one-at-a-time`` opens the selected page's section and closes the rest, and
# ``compact`` starts with only the roots and the layers listed, and opens a row
# only when the user does, never for the selected page.
NavigatorSections = Literal["keep-open", "one-at-a-time", "compact"]

NAVIGATOR_SECTIONS: tuple[NavigatorSections, ...] = (
    "keep-open",
    "one-at-a-time",
    "compact",
)
NAVIGATOR_SECTIONS_LABELS: dict[NavigatorSections, str] = {
    "keep-open": "keep open",
    "one-at-a-time": "one at a time",
    "compact": "compact",
}
DEFAULT_NAVIGATOR_SECTIONS: NavigatorSections = "keep-open"

# What a click on an expandable navigator row's label does, unless sections open
# one at a time, when a click always opens the row. The twisty
# button always opens or closes the row with one click.
NavigatorExpandClick = Literal[
    "dbl-click", "click-expand", "click-toggle", "button-only"
]

NAVIGATOR_EXPAND_CLICKS: tuple[NavigatorExpandClick, ...] = (
    "dbl-click",
    "click-expand",
    "click-toggle",
    "button-only",
)
NAVIGATOR_EXPAND_CLICK_LABELS: dict[NavigatorExpandClick, str] = {
    "dbl-click": "dbl-click",
    "click-expand": "click / dbl-click",
    "click-toggle": "click",
    "button-only": "arrow only",
}
DEFAULT_NAVIGATOR_EXPAND_CLICK: NavigatorExpandClick = "dbl-click"


def clamp_audio_gain(value: float) -> float:
    return max(AUDIO_GAIN_MIN, min(AUDIO_GAIN_MAX, float(value)))


def clamp_mix_blend_pct(value: float) -> int:
    return max(0, min(MIX_BLEND_MAX_PCT, int(round(float(value)))))


def scaled_floor(px: int, ui_scale: int) -> int:
    """*px* at *ui_scale* percent. Above 100% it grows so larger text still fits."""
    percent = max(DEFAULT_UI_SCALE, clamp_ui_scale(ui_scale))
    return int(round(px * percent / DEFAULT_UI_SCALE))


def min_inspector_width(ui_scale: int) -> int:
    """Narrowest navigator and inspector stack at *ui_scale* percent."""
    return scaled_floor(MIN_INSPECTOR_WIDTH, ui_scale)


def min_help_width(ui_scale: int) -> int:
    """Narrowest help column at *ui_scale* percent."""
    return scaled_floor(MIN_HELP_WIDTH, ui_scale)


def min_pane_height(ui_scale: int) -> int:
    """Shortest dragged navigator or inspector at *ui_scale* percent."""
    return scaled_floor(MIN_PANE_HEIGHT, ui_scale)


def clamp_help_width(value: int | float, ui_scale: int = DEFAULT_UI_SCALE) -> int:
    return max(min_help_width(ui_scale), int(round(value)))


def clamp_inspector_width(
    value: int | float, ui_scale: int = DEFAULT_UI_SCALE
) -> int:
    return max(min_inspector_width(ui_scale), int(round(value)))


def clamp_navigator_height(value: int | float) -> int:
    return max(0, int(round(value)))


def clamp_timeline_height(value: int | float) -> int:
    return max(0, int(round(value)))


def clamp_ui_scale(value: int | float) -> int:
    return max(UI_SCALE_MIN, min(UI_SCALE_MAX, int(round(value))))


def default_inspector_width(ui_scale: int) -> int:
    """Default navigator and inspector stack width at *ui_scale* percent.

    Above 100% the width grows with the scale so larger text fits. At or below
    100% it stays at DEFAULT_INSPECTOR_WIDTH.
    """
    percent = max(DEFAULT_UI_SCALE, clamp_ui_scale(ui_scale))
    return int(round(DEFAULT_INSPECTOR_WIDTH * percent / DEFAULT_UI_SCALE))


def default_help_width(ui_scale: int) -> int:
    """Default help column width at *ui_scale* percent: the stack's default."""
    return default_inspector_width(ui_scale)


def ui_scale_label(percent: int) -> str:
    return f"{percent}%"


def navigator_sections_label(mode: NavigatorSections) -> str:
    return NAVIGATOR_SECTIONS_LABELS[mode]


def navigator_follows_selection(mode: NavigatorSections) -> bool:
    """Whether the tree opens the selected page's section and closes the rest."""
    return mode == "one-at-a-time"


def navigator_opens_to_page(mode: NavigatorSections) -> bool:
    """Whether selecting a page opens the rows over it. Otherwise only the user
    opens rows, and the nearest row in view stands for the page."""
    return mode != "compact"


def navigator_fits_its_rows(mode: NavigatorSections) -> bool:
    """Whether a dragged navigator height is only a ceiling, so the room its
    rows do not need goes to the inspector."""
    return mode != "keep-open"


def navigator_expand_click_label(mode: NavigatorExpandClick) -> str:
    return NAVIGATOR_EXPAND_CLICK_LABELS[mode]


def high_precision_rendering_label(mode: HighPrecisionRendering) -> str:
    return HIGH_PRECISION_RENDERING_LABELS[mode]


def clamp_notification_display_sec(value: int | float) -> int:
    return max(0, min(NOTIFICATION_DISPLAY_MAX_SEC, int(round(value))))


def notification_display_label(sec: int) -> str:
    if sec <= 0:
        return "until dismissed"
    return f"{sec}s"


def clamp_audio_latency_ms(value: int | float) -> int:
    return max(0, min(int(round(value)), MAX_AUDIO_LATENCY_MS))


def clamp_tap_latency_ms(value: int | float) -> int:
    return max(MIN_TAP_LATENCY_MS, min(int(round(value)), MAX_TAP_LATENCY_MS))


def _parse_tap_latency_ms(raw: Any, ctx: ParseCtx, label: str) -> int:
    try:
        number = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a number") from exc
    return clamp_tap_latency_ms(number)


def _parse_editor_preview_quality(
    value: Any, ctx: ParseCtx, label: str = "editor.preview_quality"
) -> EditorPreviewQuality:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be a string")
    if value not in EDITOR_PREVIEW_QUALITIES:
        allowed = ", ".join(f"'{mode}'" for mode in EDITOR_PREVIEW_QUALITIES)
        raise ValueError(f"{label} must be one of: {allowed}")
    return value


def _parse_bool(value: Any, _ctx: ParseCtx, label: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{label} must be true or false")
    return value


def _parse_theme(value: Any, _ctx: ParseCtx, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a theme name")
    return value.strip()


def _parse_column_side(
    value: Any, ctx: ParseCtx, label: str
) -> ColumnSide:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be a string")
    if value not in COLUMN_SIDES:
        allowed = ", ".join(f"'{side}'" for side in COLUMN_SIDES)
        raise ValueError(f"{label} must be one of: {allowed}")
    return value


def _parse_high_precision_rendering(
    value: Any, _ctx: ParseCtx, label: str
) -> HighPrecisionRendering:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be a string")
    if value not in HIGH_PRECISION_RENDERINGS:
        allowed = ", ".join(f"'{mode}'" for mode in HIGH_PRECISION_RENDERINGS)
        raise ValueError(f"{label} must be one of: {allowed}")
    return value


def _parse_simulated_screen(
    value: Any, _ctx: ParseCtx, label: str
) -> SimulatedScreen:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be a string")
    if value not in SIMULATED_SCREENS:
        allowed = ", ".join(f"'{mode}'" for mode in SIMULATED_SCREENS)
        raise ValueError(f"{label} must be one of: {allowed}")
    return value


def _parse_splash_preset(value: Any, _ctx: ParseCtx, label: str) -> SplashPreset:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be a string")
    if value not in SPLASH_PRESETS:
        allowed = ", ".join(f"'{mode}'" for mode in SPLASH_PRESETS)
        raise ValueError(f"{label} must be one of: {allowed}")
    return value


def _parse_navigator_sections(
    value: Any, _ctx: ParseCtx, label: str
) -> NavigatorSections:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be a string")
    if value not in NAVIGATOR_SECTIONS:
        allowed = ", ".join(f"'{mode}'" for mode in NAVIGATOR_SECTIONS)
        raise ValueError(f"{label} must be one of: {allowed}")
    return value


def _parse_navigator_expand_click(
    value: Any, _ctx: ParseCtx, label: str
) -> NavigatorExpandClick:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be a string")
    if value not in NAVIGATOR_EXPAND_CLICKS:
        allowed = ", ".join(f"'{mode}'" for mode in NAVIGATOR_EXPAND_CLICKS)
        raise ValueError(f"{label} must be one of: {allowed}")
    return value


EDITOR_FIELDS: tuple[FieldDescriptor, ...] = (
    FieldDescriptor(
        "preview_quality",
        DEFAULT_EDITOR_PREVIEW_QUALITY,
        _parse_editor_preview_quality,
        dump_scalar,
    ),
    FieldDescriptor(
        "notification_display_sec",
        DEFAULT_NOTIFICATION_DISPLAY_SEC,
        lambda raw, ctx, label: clamp_notification_display_sec(
            int(require_non_negative_number(raw, label, as_int=True))
        ),
        lambda value, _ctx: clamp_notification_display_sec(value),
    ),
    FieldDescriptor(
        "audio_latency_ms",
        DEFAULT_AUDIO_LATENCY_MS,
        lambda raw, ctx, label: clamp_audio_latency_ms(
            int(require_non_negative_number(raw, label, as_int=True))
        ),
        lambda value, _ctx: clamp_audio_latency_ms(value),
    ),
    FieldDescriptor(
        "tap_latency_ms",
        DEFAULT_TAP_LATENCY_MS,
        _parse_tap_latency_ms,
        lambda value, _ctx: clamp_tap_latency_ms(value),
    ),
    FieldDescriptor(
        "inspector_width",
        DEFAULT_INSPECTOR_WIDTH,
        lambda raw, ctx, label: clamp_inspector_width(
            int(require_non_negative_number(raw, label, as_int=True))
        ),
        lambda value, _ctx: clamp_inspector_width(value),
    ),
    FieldDescriptor(
        "help_width",
        DEFAULT_HELP_WIDTH,
        lambda raw, ctx, label: clamp_help_width(
            int(require_non_negative_number(raw, label, as_int=True))
        ),
        lambda value, _ctx: clamp_help_width(value),
    ),
    FieldDescriptor(
        "navigator_height",
        DEFAULT_NAVIGATOR_HEIGHT,
        lambda raw, ctx, label: clamp_navigator_height(
            int(require_non_negative_number(raw, label, as_int=True))
        ),
        lambda value, _ctx: clamp_navigator_height(value),
    ),
    FieldDescriptor(
        "timeline_height",
        DEFAULT_TIMELINE_HEIGHT,
        lambda raw, ctx, label: clamp_timeline_height(
            int(require_non_negative_number(raw, label, as_int=True))
        ),
        lambda value, _ctx: clamp_timeline_height(value),
    ),
    FieldDescriptor(
        "theme",
        DEFAULT_THEME,
        _parse_theme,
        dump_scalar,
    ),
    FieldDescriptor(
        "ui_scale",
        DEFAULT_UI_SCALE,
        lambda raw, ctx, label: clamp_ui_scale(
            int(require_non_negative_number(raw, label, as_int=True))
        ),
        lambda value, _ctx: clamp_ui_scale(value),
    ),
    FieldDescriptor(
        "navigator_side",
        DEFAULT_NAVIGATOR_SIDE,
        lambda raw, ctx, label: _parse_column_side(raw, ctx, label),
        dump_scalar,
    ),
    FieldDescriptor(
        "help_side",
        DEFAULT_HELP_SIDE,
        lambda raw, ctx, label: _parse_column_side(raw, ctx, label),
        dump_scalar,
    ),
    FieldDescriptor(
        "navigator_sections",
        DEFAULT_NAVIGATOR_SECTIONS,
        _parse_navigator_sections,
        dump_scalar,
    ),
    FieldDescriptor(
        "navigator_expand_click",
        DEFAULT_NAVIGATOR_EXPAND_CLICK,
        _parse_navigator_expand_click,
        dump_scalar,
    ),
    FieldDescriptor(
        "highlight_new_page",
        DEFAULT_HIGHLIGHT_NEW_PAGE,
        _parse_bool,
        dump_scalar,
    ),
    FieldDescriptor(
        "show_tooltips",
        DEFAULT_SHOW_TOOLTIPS,
        _parse_bool,
        dump_scalar,
    ),
    FieldDescriptor(
        "show_fps",
        DEFAULT_SHOW_FPS,
        _parse_bool,
        dump_scalar,
    ),
    FieldDescriptor(
        "show_timeline_strip",
        DEFAULT_SHOW_TIMELINE_STRIP,
        _parse_bool,
        dump_scalar,
    ),
    FieldDescriptor(
        "animated_splash",
        DEFAULT_ANIMATED_SPLASH,
        _parse_bool,
        dump_scalar,
    ),
    FieldDescriptor(
        "splash_preset",
        DEFAULT_SPLASH_PRESET,
        _parse_splash_preset,
        dump_scalar,
    ),
    FieldDescriptor(
        "check_for_updates",
        DEFAULT_CHECK_FOR_UPDATES,
        _parse_bool,
        dump_scalar,
    ),
    FieldDescriptor(
        "crash_log",
        DEFAULT_CRASH_LOG,
        _parse_bool,
        dump_scalar,
    ),
    FieldDescriptor(
        "hold_splash",
        DEFAULT_HOLD_SPLASH,
        _parse_bool,
        dump_scalar,
    ),
    FieldDescriptor(
        "high_precision_rendering",
        DEFAULT_HIGH_PRECISION_RENDERING,
        _parse_high_precision_rendering,
        dump_scalar,
    ),
    FieldDescriptor(
        "simulated_screen",
        DEFAULT_SIMULATED_SCREEN,
        _parse_simulated_screen,
        dump_scalar,
    ),
)


def parse_editor_section(data: dict[str, Any]) -> Any:
    from cleave.user_config import EditorSettings

    editor = as_mapping(data.get("editor"), "editor")
    ctx = ParseCtx()
    parsed: dict[str, Any] = {}
    for field in EDITOR_FIELDS:
        parsed[field.yaml_key] = parse_field(editor, field, ctx, "editor")
    return EditorSettings(
        preview_quality=parsed["preview_quality"],
        notification_display_sec=parsed["notification_display_sec"],
        audio_latency_ms=parsed["audio_latency_ms"],
        tap_latency_ms=parsed["tap_latency_ms"],
        inspector_width=parsed["inspector_width"],
        help_width=parsed["help_width"],
        navigator_height=parsed["navigator_height"],
        timeline_height=parsed["timeline_height"],
        theme=parsed["theme"],
        ui_scale=parsed["ui_scale"],
        navigator_side=parsed["navigator_side"],
        help_side=parsed["help_side"],
        navigator_sections=parsed["navigator_sections"],
        navigator_expand_click=parsed["navigator_expand_click"],
        highlight_new_page=parsed["highlight_new_page"],
        show_tooltips=parsed["show_tooltips"],
        show_fps=parsed["show_fps"],
        show_timeline_strip=parsed["show_timeline_strip"],
        animated_splash=parsed["animated_splash"],
        splash_preset=parsed["splash_preset"],
        check_for_updates=parsed["check_for_updates"],
        crash_log=parsed["crash_log"],
        hold_splash=parsed["hold_splash"],
        high_precision_rendering=parsed["high_precision_rendering"],
        simulated_screen=parsed["simulated_screen"],
    )


def dump_editor_section(editor: Any) -> dict[str, Any]:
    values = {
        "preview_quality": editor.preview_quality,
        "notification_display_sec": editor.notification_display_sec,
        "audio_latency_ms": editor.audio_latency_ms,
        "tap_latency_ms": editor.tap_latency_ms,
        "inspector_width": editor.inspector_width,
        "help_width": editor.help_width,
        "navigator_height": editor.navigator_height,
        "timeline_height": editor.timeline_height,
        "theme": editor.theme,
        "ui_scale": editor.ui_scale,
        "navigator_side": editor.navigator_side,
        "help_side": editor.help_side,
        "navigator_sections": editor.navigator_sections,
        "navigator_expand_click": editor.navigator_expand_click,
        "highlight_new_page": editor.highlight_new_page,
        "show_tooltips": editor.show_tooltips,
        "show_fps": editor.show_fps,
        "show_timeline_strip": editor.show_timeline_strip,
        "animated_splash": editor.animated_splash,
        "splash_preset": editor.splash_preset,
        "check_for_updates": editor.check_for_updates,
        "crash_log": editor.crash_log,
        "hold_splash": editor.hold_splash,
        "high_precision_rendering": editor.high_precision_rendering,
        "simulated_screen": editor.simulated_screen,
    }
    ctx = PersistCtx(cfg=None, session=None)
    return dump_fields(EDITOR_FIELDS, values, ctx)


def editor_config_from_settings(editor: Any | None = None) -> Any:
    """Build ``EditorConfig`` from user-config settings only."""
    from cleave.config import EditorConfig
    from cleave.user_config import default_editor_settings

    if editor is None:
        editor = default_editor_settings()
    return EditorConfig(
        preview_quality=editor.preview_quality,
        notification_display_sec=editor.notification_display_sec,
        audio_latency_ms=editor.audio_latency_ms,
        tap_latency_ms=editor.tap_latency_ms,
        inspector_width=editor.inspector_width,
        help_width=editor.help_width,
        navigator_height=editor.navigator_height,
        timeline_height=editor.timeline_height,
        theme=editor.theme,
        ui_scale=editor.ui_scale,
        navigator_side=editor.navigator_side,
        help_side=editor.help_side,
        navigator_sections=editor.navigator_sections,
        navigator_expand_click=editor.navigator_expand_click,
        highlight_new_page=editor.highlight_new_page,
        show_tooltips=editor.show_tooltips,
        show_fps=editor.show_fps,
        show_timeline_strip=editor.show_timeline_strip,
        animated_splash=editor.animated_splash,
        splash_preset=editor.splash_preset,
        check_for_updates=editor.check_for_updates,
        crash_log=editor.crash_log,
        hold_splash=editor.hold_splash,
        high_precision_rendering=editor.high_precision_rendering,
        simulated_screen=editor.simulated_screen,
    )
