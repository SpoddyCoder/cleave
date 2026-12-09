"""Editor settings row specs."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from cleave.config_schema.editor import (
    HIGH_PRECISION_RENDERINGS,
    NAVIGATOR_EXPAND_CLICKS,
    SPLASH_PRESETS,
    high_precision_rendering_label,
    navigator_expand_click_label,
    ui_scale_label,
    notification_display_label,
)
from cleave.config_schema.preset_screening import (
    DARK_LEVELS,
    DARK_THRESHOLD_MAX,
    DARK_THRESHOLD_MIN,
    FADED_BRIGHTNESS_MAX,
    FADED_BRIGHTNESS_MIN,
    FADED_CONTRAST_MAX,
    FADED_CONTRAST_MIN,
    FADED_THRESHOLD_MAX,
    FADED_THRESHOLD_MIN,
    WHITEOUT_DURATION_MAX,
    WHITEOUT_DURATION_MIN,
    WHITEOUT_THRESHOLD_MAX,
    WHITEOUT_THRESHOLD_MIN,
    dark_level_label,
)
from cleave.crash_log import crash_log_active
from cleave.gl_color_format import probed_high_precision_support
from cleave.preset_library import (
    BLACKLIST_REASON_COLLECTION,
    BlacklistReason,
    PresetCollection,
)
from cleave.viz.commands import command_by_id
from cleave.viz.row_kinds import RowAffordance, RowDescriptor, RowKind
from cleave.config_schema.editor import (
    MAX_AUDIO_LATENCY_MS,
    MAX_TAP_LATENCY_MS,
    MIN_TAP_LATENCY_MS,
    NOTIFICATION_DISPLAY_MAX_SEC,
    UI_SCALE_MAX,
    UI_SCALE_MIN,
)
from cleave.viz.numeric_entry import NumericEntry
from cleave.viz.row_spec import FitStrategy, RowPresentStyle, RowSpec
from cleave.viz.theme import theme_ids, theme_label
from cleave.viz.tuning_view_state import TuningViewState

from cleave.config_schema.editor import COLUMN_SIDES
from cleave.viz.row_specs.common import bool_choice, on_off_text, options_choice
if TYPE_CHECKING:
    from cleave.viz.controls import TuningControls

def _format_library_presets(state: TuningViewState, _desc: RowDescriptor) -> str:
    return f"{state.preset_library.presets:,}"

def _format_library_favourites(state: TuningViewState, _desc: RowDescriptor) -> str:
    return f"{state.preset_library.favourites:,}"

def _format_library_tags(state: TuningViewState, _desc: RowDescriptor) -> str:
    return f"{state.preset_library.tags:,}"

def _format_library_roles(state: TuningViewState, _desc: RowDescriptor) -> str:
    return f"{state.preset_library.with_role:,}"

def _format_blacklisted_total(state: TuningViewState, _desc: RowDescriptor) -> str:
    return f"{state.preset_library.blacklisted_total:,}"

def _format_blacklisted(
    reason: BlacklistReason,
) -> Callable[[TuningViewState, RowDescriptor], str]:
    def format_value(state: TuningViewState, _desc: RowDescriptor) -> str:
        return f"{state.preset_library.blacklisted.get(reason, 0):,}"

    return format_value

def _browse_library_in(
    collection: PresetCollection,
) -> Callable[[TuningControls, RowDescriptor], None]:
    def action(controls: TuningControls, _desc: RowDescriptor) -> None:
        controls.browse_library(collection)

    return action

def _browse_library_roles(controls: TuningControls, _desc: RowDescriptor) -> None:
    # Roles are four top-level folders, not one, so show them side by side.
    controls.browse_library(None, select="bed")

LIBRARY_COUNT_TOOLTIP = "Double-click to open in the preset browser"

def _library_count_spec(
    label: str,
    title: str,
    format_value: Callable[[TuningViewState, RowDescriptor], str],
    browse: Callable[[TuningControls, RowDescriptor], None],
    where: str,
) -> RowSpec:
    return RowSpec(
        affordance=RowAffordance.DISPLAY,
        panel_label=label,
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=format_value,
        apply_action=browse,
        activate_on_double_click=True,
        tooltip=lambda _s, _d: LIBRARY_COUNT_TOOLTIP,
        help_title=title,
        help_entries=(("Enter", "open in the preset browser"),),
        help_description=(
            f"Enter or a double-click opens the preset browser {where}, on "
            "Layer 1. Layer 1 plays each preset you move to; Esc puts its "
            "preset back.",
        ),
        is_pinned=True,
        parent_group="presets",
    )

def _format_settings_navigator_side(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return state.settings.navigator_side

def _format_settings_navigator_expand_click(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return navigator_expand_click_label(state.settings.navigator_expand_click)

def _format_settings_help_side(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return state.settings.help_side

def _format_settings_ui_notification_display(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return notification_display_label(state.settings.notification_display_sec)

def _format_settings_ui_theme(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return theme_label(state.settings.theme)

def _format_settings_ui_scale(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return ui_scale_label(state.settings.ui_scale)

def _format_settings_audio_latency_ms(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return f"{state.settings.audio_latency_ms} ms"

def _format_settings_tap_latency_ms(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return f"{state.settings.tap_latency_ms:+d} ms"

def _apply_settings_navigator_side(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.settings.step_navigator_side(forward=forward)

def _apply_settings_navigator_expand_click(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.settings.step_navigator_expand_click(forward=forward)

def _apply_settings_help_side(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.settings.step_help_side(forward=forward)

def _apply_settings_ui_notification_display(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, large: bool,
) -> None:
    controls.settings.adjust_notification_display_sec(forward=forward, large=large)

def _format_settings_ui_highlight_new_page(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return on_off_text(state.settings.highlight_new_page)

def _apply_settings_ui_highlight_new_page(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.settings.set_highlight_new_page(forward)

def _format_settings_ui_show_tooltips(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return on_off_text(state.settings.show_tooltips)

def _apply_settings_ui_show_tooltips(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.settings.set_show_tooltips(forward)

def _format_settings_ui_animated_splash(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return on_off_text(state.settings.animated_splash)

def _apply_settings_ui_animated_splash(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.settings.set_animated_splash(forward)

def _format_settings_ui_splash_preset(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return state.settings.splash_preset

def _apply_settings_ui_splash_preset(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.settings.step_splash_preset(forward=forward)

def _format_presets_vet_load_errors(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return on_off_text(state.settings.vet_load_errors)

def _apply_presets_vet_load_errors(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.settings.set_vet_load_errors(forward)

def _format_presets_vet_compile_errors(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return on_off_text(state.settings.vet_compile_errors)

def _apply_presets_vet_compile_errors(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.settings.set_vet_compile_errors(forward)

def _format_presets_vet_shader_errors(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return on_off_text(state.settings.vet_shader_errors)

def _apply_presets_vet_shader_errors(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.settings.set_vet_shader_errors(forward)

def _format_presets_vet_missing_textures(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return on_off_text(state.settings.vet_missing_textures)

def _apply_presets_vet_missing_textures(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.settings.set_vet_missing_textures(forward)

def _format_presets_vet_too_dark(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return on_off_text(state.settings.vet_too_dark)

def _apply_presets_vet_too_dark(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.settings.set_vet_too_dark(forward)

def _format_presets_dark_level(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return dark_level_label(state.settings.dark_level)

def _apply_presets_dark_level(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.settings.step_dark_level(forward=forward)

def _format_presets_vet_whiteout(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return on_off_text(state.settings.vet_whiteout)

def _apply_presets_vet_whiteout(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.settings.set_vet_whiteout(forward)

def _format_presets_dark_threshold(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return f"{state.settings.dark_threshold}%"

def _apply_presets_dark_threshold(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.settings.adjust_dark_threshold(forward=forward)

def _format_presets_whiteout_duration(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return f"{state.settings.whiteout_duration}s"

def _apply_presets_whiteout_duration(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.settings.adjust_whiteout_duration(forward=forward)

def _format_presets_whiteout_threshold(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return f"{state.settings.whiteout_threshold}%"

def _apply_presets_whiteout_threshold(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.settings.adjust_whiteout_threshold(forward=forward)

def _format_presets_vet_faded(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return on_off_text(state.settings.vet_faded)

def _apply_presets_vet_faded(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.settings.set_vet_faded(forward)

def _format_presets_faded_brightness(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return f"{state.settings.faded_brightness}%"

def _apply_presets_faded_brightness(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.settings.adjust_faded_brightness(forward=forward)

def _format_presets_faded_contrast(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return f"{state.settings.faded_contrast}%"

def _apply_presets_faded_contrast(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.settings.adjust_faded_contrast(forward=forward)

def _format_presets_faded_threshold(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return f"{state.settings.faded_threshold}%"

def _apply_presets_faded_threshold(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.settings.adjust_faded_threshold(forward=forward)

def _run_command(
    command_id: str,
) -> Callable[[TuningControls, RowDescriptor], None]:
    """Row apply action that runs the inspector button *command_id*."""

    def apply(controls: TuningControls, _desc: RowDescriptor) -> None:
        command_by_id(command_id).run(controls)

    return apply

def _format_settings_dev_tools_high_precision(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    mode = state.settings.high_precision_rendering
    text = high_precision_rendering_label(mode)
    support = probed_high_precision_support()
    if mode == "auto" and support is not None and not support.supported:
        return f"{text} (8-bit)"
    return text

def _apply_settings_dev_tools_high_precision(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.settings.step_high_precision_rendering(forward=forward)

def _format_settings_dev_tools_crash_log(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    text = on_off_text(state.settings.crash_log)
    if state.settings.crash_log != crash_log_active():
        return f"{text} (next start)"
    return text

def _apply_settings_dev_tools_crash_log(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.settings.set_crash_log(forward)

def _format_settings_dev_tools_hold_splash(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return on_off_text(state.settings.hold_splash)

def _apply_settings_dev_tools_hold_splash(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.settings.set_hold_splash(forward)

def _apply_settings_ui_open_themes_folder(
    controls: TuningControls, _desc: RowDescriptor
) -> None:
    command_by_id("settings.open_themes_folder").run(controls)

def _apply_settings_ui_reload_themes(
    controls: TuningControls, _desc: RowDescriptor
) -> None:
    command_by_id("settings.reload_themes").run(controls)

def _apply_settings_measure_audio_latency(
    controls: TuningControls, _desc: RowDescriptor
) -> None:
    command_by_id("settings.measure_latency").run(controls)

def _apply_settings_calibrate_tap_timing(
    controls: TuningControls, _desc: RowDescriptor
) -> None:
    command_by_id("settings.calibrate_tap_timing").run(controls)

def _apply_settings_ui_theme(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.settings.step_theme(forward=forward)

def _apply_settings_ui_scale(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, large: bool,
) -> None:
    controls.settings.adjust_ui_scale(forward=forward, large=large)

def _apply_settings_audio_latency_ms(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    controls.settings.adjust_audio_latency_ms(forward=forward, large=large)
    controls.on_audio_latency_changed()

def _apply_settings_tap_latency_ms(
    controls: TuningControls,
    _desc: RowDescriptor,
    forward: bool,
    large: bool,
) -> None:
    controls.settings.adjust_tap_latency_ms(forward=forward, large=large)
    controls.on_tap_latency_changed()

def _write_audio_latency_ms(
    controls: TuningControls, _desc: RowDescriptor, value: float
) -> None:
    controls.settings.set_audio_latency_ms(int(value))
    controls.on_audio_latency_changed()


def _write_tap_latency_ms(
    controls: TuningControls, _desc: RowDescriptor, value: float
) -> None:
    controls.settings.set_tap_latency_ms(int(value))
    controls.on_tap_latency_changed()


_NOTIFICATION_DISPLAY_ENTRY = NumericEntry(
    read=lambda c, _d: c.settings.cfg.editor.notification_display_sec,
    write=lambda c, _d, v: c.settings.set_notification_display_sec(v),
    minimum=0,
    maximum=NOTIFICATION_DISPLAY_MAX_SEC,
    unit="s",
)
_UI_SCALE_ENTRY = NumericEntry(
    read=lambda c, _d: c.settings.cfg.editor.ui_scale,
    write=lambda c, _d, v: c.settings.set_ui_scale(v),
    minimum=UI_SCALE_MIN,
    maximum=UI_SCALE_MAX,
    unit="%",
)
_DARK_THRESHOLD_ENTRY = NumericEntry(
    read=lambda c, _d: c.settings.screening().dark_threshold,
    write=lambda c, _d, v: c.settings.set_dark_threshold(v),
    minimum=DARK_THRESHOLD_MIN,
    maximum=DARK_THRESHOLD_MAX,
    unit="%",
)
_WHITEOUT_DURATION_ENTRY = NumericEntry(
    read=lambda c, _d: c.settings.screening().whiteout_duration,
    write=lambda c, _d, v: c.settings.set_whiteout_duration(v),
    minimum=WHITEOUT_DURATION_MIN,
    maximum=WHITEOUT_DURATION_MAX,
    unit="s",
)
_WHITEOUT_THRESHOLD_ENTRY = NumericEntry(
    read=lambda c, _d: c.settings.screening().whiteout_threshold,
    write=lambda c, _d, v: c.settings.set_whiteout_threshold(v),
    minimum=WHITEOUT_THRESHOLD_MIN,
    maximum=WHITEOUT_THRESHOLD_MAX,
    unit="%",
)
# Typical settings for each screening test setting, shown as a table in the
# help column. Counts are from the 720p calibration (500 Cream of the Crop
# presets; see docs/dev/plans-completed/preset-screening-plan.md).
_DARK_LEVEL_GUIDE: tuple[tuple[str, str], ...] = (
    ("lenient", "near black: only presets that stay black (about 3 in 500)."),
    ("normal", "very dim: adds presets too faint to make out (about 7 in 500)."),
    ("strict", "dim: adds dark but readable presets (about 13 in 500). Murky goes further (about 20)."),
)
_DARK_THRESHOLD_GUIDE: tuple[tuple[str, str], ...] = (
    ("lenient", "95-100%: only presets that are dark the whole time."),
    ("normal", "85-90%: dark nearly all the time; a moment of light passes."),
    ("strict", "60-80%: also presets dark most of the time with short bursts."),
)
_WHITEOUT_THRESHOLD_GUIDE: tuple[tuple[str, str], ...] = (
    ("lenient", "95%: only a fully white picture (none in 500)."),
    ("normal", "90%: almost all white (about 2 in 500)."),
    ("strict", "85%: white with a little detail left (about 3 in 500). Below 80%, bright phases count."),
)
_WHITEOUT_DURATION_GUIDE: tuple[tuple[str, str], ...] = (
    ("lenient", "7-10s: only presets that wash out and stay that way."),
    ("normal", "5s: white for half of the 10 seconds watched."),
    ("strict", "2-4s: also presets that go white often but not for long."),
)
_FADED_BRIGHTNESS_GUIDE: tuple[tuple[str, str], ...] = (
    ("lenient", "60-90%: only pale, near-white pictures."),
    ("normal", "40-50%: pale and mid-tone pictures."),
    ("strict", "20-35%: darker plain pictures too; in tests this added little."),
)
_FADED_CONTRAST_GUIDE: tuple[tuple[str, str], ...] = (
    ("lenient", "2-6%: only near-blank fields of one colour."),
    ("normal", "7-8%: near-blank pale or plain fields (about 1 in 500)."),
    ("strict", "9-12%: adds faded, hazy presets with soft shapes (about 8 in 500 at 10% with a 50% threshold). Above 12%, detailed presets start to count."),
)
_FADED_THRESHOLD_GUIDE: tuple[tuple[str, str], ...] = (
    ("lenient", "85-100%: only presets faded nearly all the time."),
    ("normal", "70-80%: faded most of the time; real detail for a few seconds passes."),
    ("strict", "50-60%: also presets that flicker between faded and detailed."),
)
_FADED_BRIGHTNESS_ENTRY = NumericEntry(
    read=lambda c, _d: c.settings.screening().faded_brightness,
    write=lambda c, _d, v: c.settings.set_faded_brightness(v),
    minimum=FADED_BRIGHTNESS_MIN,
    maximum=FADED_BRIGHTNESS_MAX,
    unit="%",
)
_FADED_CONTRAST_ENTRY = NumericEntry(
    read=lambda c, _d: c.settings.screening().faded_contrast,
    write=lambda c, _d, v: c.settings.set_faded_contrast(v),
    minimum=FADED_CONTRAST_MIN,
    maximum=FADED_CONTRAST_MAX,
    unit="%",
)
_FADED_THRESHOLD_ENTRY = NumericEntry(
    read=lambda c, _d: c.settings.screening().faded_threshold,
    write=lambda c, _d, v: c.settings.set_faded_threshold(v),
    minimum=FADED_THRESHOLD_MIN,
    maximum=FADED_THRESHOLD_MAX,
    unit="%",
)
_AUDIO_LATENCY_ENTRY = NumericEntry(
    read=lambda c, _d: c.settings.cfg.editor.audio_latency_ms,
    write=_write_audio_latency_ms,
    minimum=0,
    maximum=MAX_AUDIO_LATENCY_MS,
    unit="ms",
)
_TAP_LATENCY_ENTRY = NumericEntry(
    read=lambda c, _d: c.settings.cfg.editor.tap_latency_ms,
    write=_write_tap_latency_ms,
    minimum=MIN_TAP_LATENCY_MS,
    maximum=MAX_TAP_LATENCY_MS,
    unit="ms",
)


SPECS: dict[RowKind, RowSpec] = {
    RowKind.SETTINGS_NAVIGATOR_SIDE: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="navigator side",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_settings_navigator_side,
        apply_horizontal=_apply_settings_navigator_side,
        choice=options_choice(COLUMN_SIDES, lambda s, _d: s.settings.navigator_side),
        help_title="Navigator Side",
        help_entries=(("Left/Right", "choose side"),),
        help_description=(
            "Which side of the window holds the navigator and inspector.",
        ),
        is_pinned=True,
        repeatable=True,
        parent_group="settings_ui",
    ),
    RowKind.SETTINGS_NAVIGATOR_EXPAND_CLICK: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="navigator expand",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_settings_navigator_expand_click,
        apply_horizontal=_apply_settings_navigator_expand_click,
        choice=options_choice(
            NAVIGATOR_EXPAND_CLICKS,
            lambda s, _d: s.settings.navigator_expand_click,
            navigator_expand_click_label,
            combo=True,
        ),
        help_title="Navigator Expand",
        help_entries=(("Left/Right", "choose how rows open"),),
        help_description=(
            "What clicking a navigator row with pages under it does:",
            "Dbl-click: a click selects; a double-click opens or closes.",
            "Click / dbl-click: a click opens; a double-click closes.",
            "Click: each click opens or closes.",
            "Arrow only: a click selects; only the arrow opens or closes.",
            "The arrow always toggles the row with a single click.",
        ),
        is_pinned=True,
        repeatable=True,
        parent_group="settings_ui",
    ),
    RowKind.SETTINGS_HELP_SIDE: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="help side",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_settings_help_side,
        apply_horizontal=_apply_settings_help_side,
        choice=options_choice(COLUMN_SIDES, lambda s, _d: s.settings.help_side),
        help_title="Help Side",
        help_entries=(("Left/Right", "choose side"),),
        help_description=(
            "Which side of the window holds the help column. When it shares a side with the navigator, help goes on the outside edge.",
        ),
        is_pinned=True,
        repeatable=True,
        parent_group="settings_ui",
    ),
    RowKind.SETTINGS_UI_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="UI",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="UI",
        help_description=(
            "Editor appearance and layout.",
        ),
        is_pinned=True,
        parent_group="settings",
    ),
    RowKind.SETTINGS_UI_NOTIFICATION_DISPLAY: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="notification time",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_settings_ui_notification_display,
        apply_horizontal=_apply_settings_ui_notification_display,
        numeric=_NOTIFICATION_DISPLAY_ENTRY,
        help_title="Notification Time",
        help_entries=(
            ("Left/Right", "adjust time"),
            ("PgUp/PgDn", "large step"),
        ),
        help_description=(
            "How long notifications stay up. Until dismissed keeps each one until you press Enter or click it.",
        ),
        is_pinned=True,
        repeatable=True,
        parent_group="settings_ui",
    ),
    RowKind.SETTINGS_UI_HIGHLIGHT_NEW_PAGE: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="highlight new page",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_settings_ui_highlight_new_page,
        apply_horizontal=_apply_settings_ui_highlight_new_page,
        choice=bool_choice(lambda s, _d: s.settings.highlight_new_page),
        help_title="Highlight New Page",
        help_entries=(("Left/Right", "off / on"),),
        help_description=(
            "Swipes a coloured bar in behind the inspector title when a new page opens and keeps it there, and scrolls a title too long for the column to its end, then back to its start after two seconds. Off keeps the bar there from the start and shows the start of a long title, with no movement.",
        ),
        is_pinned=True,
        parent_group="settings_ui",
    ),
    RowKind.SETTINGS_UI_SHOW_TOOLTIPS: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="tooltips",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_settings_ui_show_tooltips,
        apply_horizontal=_apply_settings_ui_show_tooltips,
        choice=bool_choice(lambda s, _d: s.settings.show_tooltips),
        help_title="Tooltips",
        help_entries=(("Left/Right", "off / on"),),
        help_description=(
            "Shows short tips when hovering over icons and strip labels, and explains why a greyed-out menu item is unavailable.",
        ),
        is_pinned=True,
        parent_group="settings_ui",
    ),
    RowKind.SETTINGS_UI_ANIMATED_SPLASH: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="animated splash",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_settings_ui_animated_splash,
        apply_horizontal=_apply_settings_ui_animated_splash,
        choice=bool_choice(lambda s, _d: s.settings.animated_splash),
        help_title="Animated Splash",
        help_entries=(("Left/Right", "off / on"),),
        help_description=(
            "Plays a faint Milkdrop preset behind the splash, the file picker, and the progress boxes before the editor opens; splash preset picks which. Off shows them on the plain background. Takes effect the next time Cleave starts or opens a project.",
        ),
        is_pinned=True,
        parent_group="settings_ui",
    ),
    RowKind.SETTINGS_UI_SPLASH_PRESET: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="splash preset",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_settings_ui_splash_preset,
        apply_horizontal=_apply_settings_ui_splash_preset,
        choice=options_choice(
            SPLASH_PRESETS,
            lambda s, _d: s.settings.splash_preset,
        ),
        help_title="Splash Preset",
        help_entries=(("Left/Right", "default / random"),),
        help_description=(
            "Which preset the animated splash plays.",
            "Default: the preset that comes with Cleave.",
            "Random: a different one from your packs each time, your favourites first and never a blacklisted one. Until you have preset packs, it plays the default.",
            "Takes effect the next time Cleave starts or opens a project.",
        ),
        is_pinned=True,
        parent_group="settings_ui",
    ),
    RowKind.SETTINGS_LATENCY_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Latency",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Latency",
        help_description=(
            "Timing corrections for the preview and the markers and clips you tap.",
        ),
        is_pinned=True,
        parent_group="settings",
    ),
    RowKind.PRESETS_LIBRARY_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Library",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Library",
        help_description=(
            "The presets Cleave knows about and the tags on your favourites.",
            "The counts cover the presets folder; a preset with copies in "
            "several packs counts once.",
            "Check for new presets, Manage preset tags, and the curation backup are "
            "in the Presets menu.",
        ),
        is_pinned=True,
        parent_group="presets",
    ),
    RowKind.PRESETS_LIBRARY_PRESETS_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Presets",
        present_style=RowPresentStyle.HEADING_VALUE,
        format_value=_format_library_presets,
        fit_strategy=FitStrategy.NONE,
        help_title="Presets",
        help_description=(
            "How many presets your presets folder holds, then how many are "
            "favourites, how many tags you have, and how many presets have a "
            "role.",
        ),
        is_pinned=True,
        parent_group="presets",
    ),
    RowKind.PRESETS_LIBRARY_FAVOURITES: _library_count_spec(
        "favourites",
        "Library Favourites",
        _format_library_favourites,
        _browse_library_in("all_favourites"),
        "in All favourites",
    ),
    RowKind.PRESETS_LIBRARY_TAGS: _library_count_spec(
        "tags",
        "Library Tags",
        _format_library_tags,
        _browse_library_in("favourites"),
        "in Favourites, where each tag is a folder",
    ),
    RowKind.PRESETS_LIBRARY_ROLES: _library_count_spec(
        "with a role",
        "Presets With A Role",
        _format_library_roles,
        _browse_library_roles,
        "at the top of your presets folder, on the first role folder",
    ),
    RowKind.PRESETS_BLACKLISTED_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Blacklisted",
        present_style=RowPresentStyle.HEADING_VALUE,
        format_value=_format_blacklisted_total,
        fit_strategy=FitStrategy.NONE,
        help_title="Blacklisted",
        help_description=(
            "Presets Cleave leaves out of the lists it fills and of preset "
            "switching. The number beside the heading is the total; the rows "
            "under it say why. By you counts the ones you blacklisted; load "
            "errors, compile errors, shader errors, missing textures, too dark, "
            "whiteout, and faded count the ones each screening test found.",
            "Shader errors and missing textures still play, so look through "
            "those folders and unblacklist any you like: screening leaves "
            "them alone after that.",
        ),
        is_pinned=True,
        parent_group="presets",
    ),
    RowKind.PRESETS_BLACKLISTED_MANUAL: _library_count_spec(
        "by you",
        "Blacklisted By You",
        _format_blacklisted("manual"),
        _browse_library_in(BLACKLIST_REASON_COLLECTION["manual"]),
        "in Blacklisted by you",
    ),
    RowKind.PRESETS_BLACKLISTED_LOAD_ERROR: _library_count_spec(
        "load errors",
        "Blacklisted For Load Errors",
        _format_blacklisted("load_error"),
        _browse_library_in(BLACKLIST_REASON_COLLECTION["load_error"]),
        "on the presets the load error test blacklisted",
    ),
    RowKind.PRESETS_BLACKLISTED_COMPILE_ERROR: _library_count_spec(
        "compile errors",
        "Blacklisted For Compile Errors",
        _format_blacklisted("compile_error"),
        _browse_library_in(BLACKLIST_REASON_COLLECTION["compile_error"]),
        "on the presets the compile error test blacklisted",
    ),
    RowKind.PRESETS_BLACKLISTED_SHADER_ERROR: _library_count_spec(
        "shader errors",
        "Blacklisted For Shader Errors",
        _format_blacklisted("shader_error"),
        _browse_library_in(BLACKLIST_REASON_COLLECTION["shader_error"]),
        "on the presets the shader error test blacklisted",
    ),
    RowKind.PRESETS_BLACKLISTED_MISSING_TEXTURE: _library_count_spec(
        "missing textures",
        "Blacklisted For Missing Textures",
        _format_blacklisted("missing_texture"),
        _browse_library_in(BLACKLIST_REASON_COLLECTION["missing_texture"]),
        "on the presets the missing texture test blacklisted",
    ),
    RowKind.PRESETS_BLACKLISTED_TOO_DARK: _library_count_spec(
        "too dark",
        "Blacklisted As Too Dark",
        _format_blacklisted("too_dark"),
        _browse_library_in(BLACKLIST_REASON_COLLECTION["too_dark"]),
        "on the presets the too dark test blacklisted",
    ),
    RowKind.PRESETS_BLACKLISTED_WHITEOUT: _library_count_spec(
        "whiteout",
        "Blacklisted For Whiteout",
        _format_blacklisted("whiteout"),
        _browse_library_in(BLACKLIST_REASON_COLLECTION["whiteout"]),
        "on the presets the whiteout test blacklisted",
    ),
    RowKind.PRESETS_BLACKLISTED_FADED: _library_count_spec(
        "faded",
        "Blacklisted As Faded",
        _format_blacklisted("faded"),
        _browse_library_in(BLACKLIST_REASON_COLLECTION["faded"]),
        "on the presets the faded test blacklisted",
    ),
    RowKind.PRESETS_SCREENING_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Screening",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Screening",
        help_description=(
            "Keeps broken presets out of the lists Cleave fills for you.",
            "Screen as you go screens each preset as Cleave chooses it. Screen "
            "presets, at the foot of the page, screens your whole library once. "
            "Too dark, Whiteout, and Faded set what counts as a problem for both.",
        ),
        is_pinned=True,
        parent_group="presets",
    ),
    RowKind.PRESETS_SCREEN_AS_YOU_GO_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Screen as you go",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Screen As You Go",
        help_description=(
            "Screens each preset as Cleave chooses it for you: when you "
            "populate a preset list, generate a timeline, or start a new "
            "project. A preset that fails is blacklisted and swapped for "
            "another from the same folder or role.",
            "Presets screened before cost nothing; the first screening of a "
            "preset adds a moment to the job. To screen your whole library at "
            "once instead, use Screen presets at the foot of the page.",
        ),
        is_pinned=True,
        parent_group="presets",
    ),
    RowKind.PRESETS_TOO_DARK_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Too dark",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Too Dark",
        help_description=(
            "How dim a preset must stay, and for how much of the time, to "
            "count as too dark. Applies to Screen as you go and Screen presets "
            "alike.",
        ),
        is_pinned=True,
        parent_group="presets",
    ),
    RowKind.PRESETS_WHITEOUT_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Whiteout",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Whiteout",
        help_description=(
            "How much of the picture must turn white, and for how long, to "
            "count as washed out. Applies to Screen as you go and Screen presets "
            "alike.",
        ),
        is_pinned=True,
        parent_group="presets",
    ),
    RowKind.PRESETS_FADED_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Faded",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Faded",
        help_description=(
            "How bright and how featureless the picture must be, and for how "
            "much of the time, to count as faded: pale, dull, or a plain field "
            "of colour. A preset that turns fully white counts as a whiteout "
            "instead. Applies to Screen as you go and Screen presets alike.",
        ),
        is_pinned=True,
        parent_group="presets",
    ),
    RowKind.PRESETS_SCREEN: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Screen presets",
        present_style=RowPresentStyle.FULL_LINE,
        apply_action=_run_command("presets.screen"),
        fit_strategy=FitStrategy.NONE,
        help_title="Screen Presets",
        help_entries=(("Enter", "choose what to screen"),),
        help_description=(
            "Finds presets that fail to load, have broken code, show nothing, "
            "wash out to white, or stay faded, and blacklists them with the reason. The dialog asks what to screen and says about "
            "how long it will take.",
            "It can also find presets with a broken shader or a missing "
            "texture. Those still play, so they are off until you tick them.",
        ),
        is_pinned=True,
        parent_group="presets",
    ),
    RowKind.PRESETS_RESET_SCREENING: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Reset to default settings",
        present_style=RowPresentStyle.FULL_LINE,
        apply_action=_run_command("presets.reset_screening"),
        fit_strategy=FitStrategy.NONE,
        help_title="Reset To Default Settings",
        help_entries=(("Enter", "reset, after asking"),),
        help_description=(
            "Puts the Too dark, Whiteout, and Faded settings back to the "
            "recommended defaults, after asking first. The Screen as you go "
            "switches stay as they are.",
            "Presets screened before keep their results until you run Screen "
            "presets again, which then judges them at the defaults.",
        ),
        is_pinned=True,
        parent_group="presets",
    ),
    RowKind.PRESETS_VET_LOAD_ERRORS: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="load errors",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_presets_vet_load_errors,
        apply_horizontal=_apply_presets_vet_load_errors,
        choice=bool_choice(lambda s, _d: s.settings.vet_load_errors),
        help_title="Screen As You Go: Load Errors",
        help_entries=(("Left/Right", "off / on"),),
        help_description=(
            "Screens each preset as Cleave chooses it (Populate list, Generate "
            "timeline, a new project) and swaps any that fail to load for "
            "another from the same folder. Failures are blacklisted.",
            "Costs a few seconds to start screening, then a fraction of a second "
            "for each chosen preset not screened before.",
        ),
        is_pinned=True,
        parent_group="presets",
    ),
    RowKind.PRESETS_VET_COMPILE_ERRORS: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="compile errors",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_presets_vet_compile_errors,
        apply_horizontal=_apply_presets_vet_compile_errors,
        choice=bool_choice(lambda s, _d: s.settings.vet_compile_errors),
        help_title="Screen As You Go: Compile Errors",
        help_entries=(("Left/Right", "off / on"),),
        help_description=(
            "Screens each preset as Cleave chooses it (Populate list, Generate "
            "timeline, a new project) and swaps any whose start-up, per-frame, "
            "or per-pixel code is broken for another from the same folder. "
            "Such presets play without that code and often sit still or look "
            "plain. Failures are blacklisted.",
            "Costs the same as screening for load errors, and shares its run "
            "when both are on.",
        ),
        is_pinned=True,
        parent_group="presets",
    ),
    RowKind.PRESETS_VET_SHADER_ERRORS: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="shader errors",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_presets_vet_shader_errors,
        apply_horizontal=_apply_presets_vet_shader_errors,
        choice=bool_choice(lambda s, _d: s.settings.vet_shader_errors),
        help_title="Screen As You Go: Shader Errors",
        help_entries=(("Left/Right", "off / on"),),
        help_description=(
            "Screens each preset as Cleave chooses it (Populate list, Generate "
            "timeline, a new project) and swaps any whose warp or composite "
            "shader is broken for another from the same folder. Failures are "
            "blacklisted.",
            "Such presets still play, with a plain shader in place of their "
            "own, and some still look good. Off by default.",
            "Costs the same as screening for load errors, and shares its run "
            "when both are on.",
        ),
        is_pinned=True,
        parent_group="presets",
    ),
    RowKind.PRESETS_VET_MISSING_TEXTURES: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="missing textures",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_presets_vet_missing_textures,
        apply_horizontal=_apply_presets_vet_missing_textures,
        choice=bool_choice(lambda s, _d: s.settings.vet_missing_textures),
        help_title="Screen As You Go: Missing Textures",
        help_entries=(("Left/Right", "off / on"),),
        help_description=(
            "Screens each preset as Cleave chooses it (Populate list, Generate "
            "timeline, a new project) and swaps any that ask for a texture "
            "image not in your texture folders for another from the same "
            "folder. Failures are blacklisted.",
            "Such presets still play without the image, and many still look "
            "good. Adding texture folders changes the result, so presets are "
            "screened again after you change them. Off by default.",
            "Costs the same as screening for load errors, and shares its run "
            "when both are on.",
        ),
        is_pinned=True,
        parent_group="presets",
    ),
    RowKind.PRESETS_VET_TOO_DARK: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="too dark",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_presets_vet_too_dark,
        apply_horizontal=_apply_presets_vet_too_dark,
        choice=bool_choice(lambda s, _d: s.settings.vet_too_dark),
        help_title="Screen As You Go: Too Dark",
        help_entries=(("Left/Right", "off / on"),),
        help_description=(
            "Screens each preset as Cleave chooses it (Populate list, Generate "
            "timeline, a new project) and swaps any that show nothing (black, or "
            "too dim to read) for another from the same folder. Failures are "
            "blacklisted. The Too dark settings below say what counts.",
            "Each chosen preset not screened before plays off screen for about 4 "
            "seconds of preset time, run faster than real time, after a few "
            "seconds to start screening.",
        ),
        is_pinned=True,
        parent_group="presets",
    ),
    RowKind.PRESETS_DARK_LEVEL: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="level",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_presets_dark_level,
        apply_horizontal=_apply_presets_dark_level,
        choice=options_choice(
            DARK_LEVELS, lambda s, _d: s.settings.dark_level, dark_level_label
        ),
        help_title="Too Dark Level",
        help_entries=(("Left/Right", "catch fewer / more"),),
        help_mode_entries=_DARK_LEVEL_GUIDE,
        help_description=(
            "How dim a preset must stay for the too dark test to blacklist "
            "it. Near black catches only presets that stay black. Very dim, "
            "the default, adds presets too faint to make out. Dim adds dark "
            "but readable ones, such as shifter - ice ripples. Murky adds "
            "muddy ones: faint glows or trails on black, or a dull dark "
            "colour field. It can also catch vivid deep blue or purple "
            "presets, which the test sees as dimmer than they look. Thin "
            "bright lines on black pass at every level.",
            "Applies to Screen presets and to Screen as you go. Running "
            "Screen presets again after loosening this restores presets it no "
            "longer counts as too dark.",
            "Typical settings (counts are from screening 500 presets):",
        ),
        is_pinned=True,
        parent_group="presets",
    ),
    RowKind.PRESETS_DARK_THRESHOLD: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="threshold",
        help_title="Too Dark Threshold",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_presets_dark_threshold,
        apply_horizontal=_apply_presets_dark_threshold,
        numeric=_DARK_THRESHOLD_ENTRY,
        help_entries=(("Left/Right", "adjust share (5%)"),),
        help_mode_entries=_DARK_THRESHOLD_GUIDE,
        help_description=(
            "The share of the time a preset must be dark for the too dark "
            "test to blacklist it. The test watches each preset from 3 to "
            "10 seconds in, after its fade-in. Lower catches more: at 90%, the "
            "default, a preset that shows something for more than a moment "
            "passes; at 50%, one that stays dark for half the time fails. "
            "100% fails only presets that never show anything.",
            "Applies to Screen presets and to Screen as you go. Running "
            "Screen presets again after raising this restores presets it no "
            "longer counts as too dark.",
            "Typical settings (counts are from screening 500 presets):",
        ),
        is_pinned=True,
        repeatable=True,
        parent_group="presets",
    ),
    RowKind.PRESETS_VET_WHITEOUT: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="whiteout",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_presets_vet_whiteout,
        apply_horizontal=_apply_presets_vet_whiteout,
        choice=bool_choice(lambda s, _d: s.settings.vet_whiteout),
        help_title="Screen As You Go: Whiteout",
        help_entries=(("Left/Right", "off / on"),),
        help_description=(
            "Screens each preset as Cleave chooses it (Populate list, Generate "
            "timeline, a new project) and swaps any that wash out to white and "
            "stay there for another from the same folder. Failures are "
            "blacklisted. The Whiteout settings below say what counts.",
            "Each chosen preset not screened before plays off screen for about 10 "
            "seconds of preset time, run faster than real time, after a few "
            "seconds to start screening.",
        ),
        is_pinned=True,
        parent_group="presets",
    ),
    RowKind.PRESETS_WHITEOUT_THRESHOLD: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="threshold",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_presets_whiteout_threshold,
        apply_horizontal=_apply_presets_whiteout_threshold,
        numeric=_WHITEOUT_THRESHOLD_ENTRY,
        help_title="Whiteout Threshold",
        help_entries=(("Left/Right", "adjust share (5%)"),),
        help_mode_entries=_WHITEOUT_THRESHOLD_GUIDE,
        help_description=(
            "How much of the picture must be white for the whiteout test to "
            "blacklist a preset, for as long as the duration below says. Lower "
            "catches more: 95% "
            "catches only presets that go fully white, 85% also catches ones "
            "with a little detail left, and below about 80% presets with "
            "bright phases start to count. A preset that flashes white on "
            "beats and recovers passes at every level.",
            "Applies to Screen presets and to Screen as you go. Running "
            "Screen presets again after loosening this restores presets it no "
            "longer counts as washed out.",
            "Typical settings (counts are from screening 500 presets):",
        ),
        is_pinned=True,
        repeatable=True,
        parent_group="presets",
    ),
    RowKind.PRESETS_WHITEOUT_DURATION: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="duration",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_presets_whiteout_duration,
        apply_horizontal=_apply_presets_whiteout_duration,
        numeric=_WHITEOUT_DURATION_ENTRY,
        help_title="Whiteout Duration",
        help_entries=(("Left/Right", "adjust time (1s)"),),
        help_mode_entries=_WHITEOUT_DURATION_GUIDE,
        help_description=(
            "The whiteout test watches each preset from 5 to 15 seconds in, "
            "after its opening, and blacklists it when it stays white without "
            "a break for this long. Shorter catches more: presets that go "
            "white often but not for long. Longer catches only presets that "
            "wash out and stay that way.",
            "Applies to Screen presets and to Screen as you go. Running "
            "Screen presets again after raising this restores presets it no "
            "longer counts as washed out.",
            "Typical settings (counts are from screening 500 presets):",
        ),
        is_pinned=True,
        repeatable=True,
        parent_group="presets",
    ),
    RowKind.PRESETS_VET_FADED: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="faded",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_presets_vet_faded,
        apply_horizontal=_apply_presets_vet_faded,
        choice=bool_choice(lambda s, _d: s.settings.vet_faded),
        help_title="Screen As You Go: Faded",
        help_entries=(("Left/Right", "off / on"),),
        help_description=(
            "Screens each preset as Cleave chooses it (Populate list, Generate "
            "timeline, a new project) and swaps any that stay pale, dull, or "
            "plain for another from the same folder. Failures are blacklisted. "
            "The Faded settings below say what counts.",
            "Each chosen preset not screened before plays off screen for about "
            "8 to 15 seconds of preset time, run faster than real time, after a "
            "few seconds to start screening. With whiteout on too, both share one "
            "run.",
        ),
        is_pinned=True,
        parent_group="presets",
    ),
    RowKind.PRESETS_FADED_BRIGHTNESS: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="brightness",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_presets_faded_brightness,
        apply_horizontal=_apply_presets_faded_brightness,
        numeric=_FADED_BRIGHTNESS_ENTRY,
        help_title="Faded Brightness",
        help_entries=(("Left/Right", "adjust level (5%)"),),
        help_mode_entries=_FADED_BRIGHTNESS_GUIDE,
        help_description=(
            "How bright the picture must be, on average, before the faded test "
            "looks at it. Lower catches more: at 45%, the default, pale and "
            "mid-tone fields count; raise it to catch only pale, near-white "
            "ones. Dark presets are left to the too dark test.",
            "Applies to Screen presets and to Screen as you go. Running "
            "Screen presets again after raising this restores presets it no "
            "longer counts as faded.",
            "Typical settings (counts are from screening 500 presets):",
        ),
        is_pinned=True,
        repeatable=True,
        parent_group="presets",
    ),
    RowKind.PRESETS_FADED_CONTRAST: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="contrast",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_presets_faded_contrast,
        apply_horizontal=_apply_presets_faded_contrast,
        numeric=_FADED_CONTRAST_ENTRY,
        help_title="Faded Contrast",
        help_entries=(("Left/Right", "adjust contrast (1%)"),),
        help_mode_entries=_FADED_CONTRAST_GUIDE,
        help_description=(
            "The most contrast a picture may have and still count as faded, "
            "measured against its brightness. Fine lines barely count, so a "
            "pale field with thin linework stays faded. Higher catches more: "
            "8%, the default, catches near-blank pale or plain fields; around "
            "10% adds faded, hazy presets with soft shapes. Well above that, "
            "detailed presets start to count.",
            "Applies to Screen presets and to Screen as you go. Running "
            "Screen presets again after lowering this restores presets it no "
            "longer counts as faded.",
            "Typical settings (counts are from screening 500 presets):",
        ),
        is_pinned=True,
        repeatable=True,
        parent_group="presets",
    ),
    RowKind.PRESETS_FADED_THRESHOLD: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="threshold",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_presets_faded_threshold,
        apply_horizontal=_apply_presets_faded_threshold,
        numeric=_FADED_THRESHOLD_ENTRY,
        help_title="Faded Threshold",
        help_entries=(("Left/Right", "adjust share (5%)"),),
        help_mode_entries=_FADED_THRESHOLD_GUIDE,
        help_description=(
            "The share of the time a preset must be faded for the faded test to "
            "blacklist it. The test watches each preset from 5 to 15 seconds "
            "in. Lower catches more: at 70%, the default, a preset that shows "
            "real detail for more than about 3 seconds passes; at 50%, one "
            "that flickers between faded and detailed fails.",
            "Applies to Screen presets and to Screen as you go. Running "
            "Screen presets again after raising this restores presets it no "
            "longer counts as faded.",
            "Typical settings (counts are from screening 500 presets):",
        ),
        is_pinned=True,
        repeatable=True,
        parent_group="presets",
    ),
    RowKind.SETTINGS_DEV_TOOLS_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Dev Tools",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Dev Tools",
        help_description=(
            "Diagnostics and resets for tracking down problems in Cleave itself.",
        ),
        is_pinned=True,
        parent_group="settings",
    ),
    RowKind.SETTINGS_DEV_TOOLS_HIGH_PRECISION: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="high precision rendering",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_settings_dev_tools_high_precision,
        apply_horizontal=_apply_settings_dev_tools_high_precision,
        choice=options_choice(
            HIGH_PRECISION_RENDERINGS,
            lambda s, _d: s.settings.high_precision_rendering,
            high_precision_rendering_label,
        ),
        help_title="High Precision Rendering",
        help_entries=(("Left/Right", "off / auto"),),
        help_description=(
            "Auto draws every layer, the mix, and Post-FX at 16 bits per channel, in the preview and the render, on a graphics card that can. Presets then draw their trails at 10 bits, for smooth gradients and clean fades to black, and bright layers keep their detail past white instead of clipping. The output is still 8-bit video, finished with a fine grain so gradients do not band.",
            "Off draws everything at 8 bits. It is lighter on weak integrated graphics, at the cost of banding and harder clipping.",
            "Without a graphics card, or on one without 16-bit buffers, auto draws at 8 bits and shows auto (8-bit).",
            "Applies to this computer, not the project.",
        ),
        is_pinned=True,
        parent_group="settings_dev_tools",
    ),
    RowKind.SETTINGS_DEV_TOOLS_CRASH_LOG: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="crash log",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_settings_dev_tools_crash_log,
        apply_horizontal=_apply_settings_dev_tools_crash_log,
        choice=bool_choice(lambda s, _d: s.settings.crash_log),
        help_title="Crash Log",
        help_entries=(("Left/Right", "off / on"),),
        help_description=(
            "Records what Cleave was doing when it crashed, in crash.log next to config.yaml:",
            "Windows: %APPDATA%\\Cleave.",
            "Linux: ~/.config/cleave.",
            "Takes effect the next time Cleave starts.",
        ),
        is_pinned=True,
        parent_group="settings_dev_tools",
    ),
    RowKind.SETTINGS_DEV_TOOLS_OPEN_CRASH_LOG_FOLDER: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Open crash log folder",
        present_style=RowPresentStyle.FULL_LINE,
        apply_action=_run_command("settings.open_crash_log_folder"),
        fit_strategy=FitStrategy.NONE,
        help_title="Open Crash Log Folder",
        help_entries=(("Enter", "open the folder"),),
        help_description=(
            "Opens the folder holding crash.log and config.yaml. Once crash.log passes 1 MB, Cleave trims it to the newest entries on the next start.",
        ),
        is_pinned=True,
        parent_group="settings_dev_tools",
    ),
    RowKind.SETTINGS_DEV_TOOLS_HOLD_SPLASH: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="hold splash",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_settings_dev_tools_hold_splash,
        apply_horizontal=_apply_settings_dev_tools_hold_splash,
        choice=bool_choice(lambda s, _d: s.settings.hold_splash),
        help_title="Hold Splash",
        help_entries=(("Left/Right", "off / on"),),
        help_description=(
            "Keeps the splash on screen when Cleave starts, playing presets behind the logo, until you move on.",
            "Space plays another random preset. Any other key or a click goes on to the file picker.",
            "Handy for looking through presets to pick ones for the splash blacklist.",
            "Takes effect the next time Cleave starts.",
        ),
        is_pinned=True,
        parent_group="settings_dev_tools",
    ),
    RowKind.SETTINGS_DEV_TOOLS_RESET_BLACKLISTS: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Reset blacklists",
        present_style=RowPresentStyle.FULL_LINE,
        apply_action=_run_command("settings.reset_blacklists"),
        fit_strategy=FitStrategy.NONE,
        help_title="Reset Blacklists",
        help_entries=(("Enter", "choose which blacklists to reset"),),
        help_description=(
            "Takes presets off the blacklist by why they are there: blacklisted "
            "by you, or by each screening test. Resetting a test's list also "
            "forgets its results, so the next screening looks at every preset again.",
            "Your preset curation is saved to the backups folder first, so "
            "Restore preset curation can bring the marks back.",
        ),
        is_pinned=True,
        parent_group="settings_dev_tools",
    ),
    RowKind.SETTINGS_UI_THEME: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="theme",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_settings_ui_theme,
        apply_horizontal=_apply_settings_ui_theme,
        choice=options_choice(
            theme_ids,
            lambda s, _d: s.settings.theme,
            theme_label,
            combo=True,
        ),
        help_title="Theme",
        help_entries=(("Left/Right", "choose theme"),),
        help_description=(
            "The editor's colour scheme. It does not affect the visuals or credits cards. Add your own with theme files in the themes folder, then use Reload themes.",
        ),
        is_pinned=True,
        repeatable=True,
        parent_group="settings_ui",
    ),
    RowKind.SETTINGS_UI_OPEN_THEMES_FOLDER: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Open themes folder",
        present_style=RowPresentStyle.FULL_LINE,
        apply_action=_apply_settings_ui_open_themes_folder,
        fit_strategy=FitStrategy.NONE,
        help_title="Open Themes Folder",
        help_entries=(("Enter", "open the folder"),),
        help_description=(
            "Opens the folder for custom themes. Each .yaml file there starts from a built-in theme and overrides only the colours it lists; the user guide lists the colour names.",
        ),
        is_pinned=True,
        parent_group="settings_ui",
    ),
    RowKind.SETTINGS_UI_RELOAD_THEMES: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Reload themes",
        present_style=RowPresentStyle.FULL_LINE,
        apply_action=_apply_settings_ui_reload_themes,
        fit_strategy=FitStrategy.NONE,
        help_title="Reload Themes",
        help_entries=(("Enter", "read the theme files again"),),
        help_description=(
            "Rereads the themes folder so edits to a theme file apply immediately. Any errors in the files are reported in a message.",
        ),
        is_pinned=True,
        parent_group="settings_ui",
    ),
    RowKind.SETTINGS_UI_SCALE: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="UI scale",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_settings_ui_scale,
        apply_horizontal=_apply_settings_ui_scale,
        numeric=_UI_SCALE_ENTRY,
        help_title="UI Scale",
        help_entries=(
            ("Left/Right", "adjust scale (10%)"),
            ("PgUp/PgDn", "large step (50%)"),
        ),
        help_description=(
            "Scales all editor text and spacing, for high-DPI screens or viewing from a distance. Credits cards are unaffected.",
        ),
        is_pinned=True,
        repeatable=True,
        parent_group="settings_ui",
    ),
    RowKind.SETTINGS_AUDIO_LATENCY_MS: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="audio latency",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_settings_audio_latency_ms,
        apply_horizontal=_apply_settings_audio_latency_ms,
        numeric=_AUDIO_LATENCY_ENTRY,
        help_title="Audio Latency",
        help_entries=(
            ("Left/Right", "adjust audio latency (10 ms)"),
            ("PgUp/PgDn", "large step (50 ms)"),
        ),
        help_description=(
            "Delays the preview to match late sound, such as from wireless headphones. Preview only; renders are unaffected.",
        ),
        is_pinned=True,
        repeatable=True,
        parent_group="settings_latency",
    ),
    RowKind.SETTINGS_MEASURE_AUDIO_LATENCY: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Measure audio latency",
        present_style=RowPresentStyle.FULL_LINE,
        apply_action=_apply_settings_measure_audio_latency,
        fit_strategy=FitStrategy.NONE,
        help_title="Measure Audio Latency",
        help_entries=(("Enter", "start the test"),),
        help_description=(
            "Flashes the preview on a beep each bar. Adjust until they land together.",
        ),
        is_pinned=True,
        parent_group="settings_latency",
    ),
    RowKind.SETTINGS_CALIBRATE_TAP_TIMING: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Calibrate tap timing",
        present_style=RowPresentStyle.FULL_LINE,
        apply_action=_apply_settings_calibrate_tap_timing,
        fit_strategy=FitStrategy.NONE,
        help_title="Calibrate Tap Timing",
        help_entries=(("Enter", "start the test"),),
        help_description=(
            "Plays a click track. Press Enter on each long low tone until your timing settles.",
        ),
        is_pinned=True,
        parent_group="settings_latency",
    ),
    RowKind.SETTINGS_TAP_LATENCY_MS: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="tap latency",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_settings_tap_latency_ms,
        apply_horizontal=_apply_settings_tap_latency_ms,
        numeric=_TAP_LATENCY_ENTRY,
        help_title="Tap Latency",
        help_entries=(
            ("Left/Right", "adjust tap latency (10 ms)"),
            ("PgUp/PgDn", "large step (50 ms)"),
        ),
        help_description=(
            "Moves song markers and recorded clips you tap during playback back by this much, so they land on the beat. Below zero if you tap early.",
        ),
        is_pinned=True,
        repeatable=True,
        parent_group="settings_latency",
    ),
}
