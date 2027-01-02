"""Editor settings row specs."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import TYPE_CHECKING

from cleave.config_schema.editor import (
    HIGH_PRECISION_RENDERINGS,
    NAVIGATOR_EXPAND_CLICKS,
    NAVIGATOR_SECTIONS,
    navigator_follows_selection,
    navigator_sections_label,
    SIMULATED_SCREENS,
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
from cleave.simulated_screen import (
    SIMULATED_SCREEN_ENV,
    environment_simulated_screen,
    format_screen_size,
    launched_simulated_screen,
)
from cleave.gl_color_format import probed_high_precision_support
from cleave.preset_screening.checks import (
    CHECK_FINDS,
    CHECK_LOOKS,
    CheckId,
    recommendation,
)
from cleave.preset_library import (
    BLACKLIST_REASON_COLLECTION,
    BlacklistReason,
    FavouriteTag,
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

def _format_library_tagged(state: TuningViewState, _desc: RowDescriptor) -> str:
    return f"{state.preset_library.tagged:,}"

def _library_tag_label(_state: TuningViewState, desc: RowDescriptor) -> str:
    return desc.tag or ""

def _format_library_tag(state: TuningViewState, desc: RowDescriptor) -> str:
    # The cursor can rest on a tag for a moment after it is deleted.
    return f"{state.preset_library.tags.get(desc.tag or '', 0):,}"

def _browse_library_tag(controls: TuningControls, desc: RowDescriptor) -> None:
    if desc.tag is not None:
        controls.browse_library(FavouriteTag(desc.tag))

def _library_tag_tooltip(_state: TuningViewState, desc: RowDescriptor) -> str:
    return f"Double-click to open {desc.tag} in the preset browser"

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

LIBRARY_COUNT_TOOLTIP = "Double-click to open in the preset browser"

def _library_count_spec(
    label: str,
    title: str,
    counts: str,
    format_value: Callable[[TuningViewState, RowDescriptor], str],
    browse: Callable[[TuningControls, RowDescriptor], None],
    *,
    note: str | None = None,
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
            counts,
            *((note,) if note else ()),
            _LIBRARY_BROWSE_HELP,
        ),
        is_pinned=True,
        parent_group="presets",
    )

_LIBRARY_BROWSE_HELP = (
    "Enter or a double-click opens them in the preset browser, which plays "
    "each preset you move to on its own. Use on visualizer… puts one on a visualizer; "
    "Esc goes back to your mix."
)

_KEEP_LOOKING = (
    "Look through them and unblacklist the ones you like: screening leaves "
    "those alone after that."
)


def _blacklisted_spec(label: str, title: str, check: CheckId) -> RowSpec:
    return _library_count_spec(
        label,
        title,
        f"Presets the {label} test blacklisted. {CHECK_LOOKS[check]}",
        _format_blacklisted(check),
        _browse_library_in(BLACKLIST_REASON_COLLECTION[check]),
        note=None if check == "load_error" else _KEEP_LOOKING,
    )


_AS_YOU_GO_QUICK = (
    "Quick: it needs no playback, and a preset screened before costs nothing."
)

_AS_YOU_GO_COST: dict[CheckId, str] = {
    "load_error": _AS_YOU_GO_QUICK,
    "shader_error": _AS_YOU_GO_QUICK,
    "missing_texture": _AS_YOU_GO_QUICK,
    "compile_error": _AS_YOU_GO_QUICK,
    "too_dark": (
        "Each chosen preset not screened before plays off screen for about 4 "
        "seconds, faster than real time. The Too dark settings below say what "
        "counts."
    ),
    "whiteout": (
        "Each chosen preset not screened before plays off screen for about 10 "
        "seconds, faster than real time. The Whiteout settings below say what "
        "counts."
    ),
    "faded": (
        "Each chosen preset not screened before plays off screen for about 8 "
        "to 15 seconds, faster than real time, sharing the run with whiteout. "
        "The Faded settings below say what counts."
    ),
}


def _vet_help(check: CheckId) -> tuple[str, ...]:
    return (
        CHECK_FINDS[check],
        f"{CHECK_LOOKS[check]} {recommendation(check)}",
        _AS_YOU_GO_COST[check],
    )

def _format_settings_navigator_side(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return state.settings.navigator_side

def _format_settings_navigator_sections(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return navigator_sections_label(state.settings.navigator_sections)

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

def _apply_settings_navigator_sections(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.settings.step_navigator_sections(forward=forward)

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

def _format_settings_general_check_for_updates(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return on_off_text(state.settings.check_for_updates)

def _apply_settings_general_check_for_updates(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.settings.set_check_for_updates(forward)

def _format_settings_general_show_fps(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return on_off_text(state.settings.show_fps)

def _apply_settings_general_show_fps(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.settings.set_show_fps(forward)

def _format_settings_general_animated_splash(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return on_off_text(state.settings.animated_splash)

def _apply_settings_general_animated_splash(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.settings.set_animated_splash(forward)

def _format_settings_general_splash_preset(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return state.settings.splash_preset

def _apply_settings_general_splash_preset(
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

def _format_settings_general_high_precision(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    mode = state.settings.high_precision_rendering
    text = high_precision_rendering_label(mode)
    support = probed_high_precision_support()
    if mode == "auto" and support is not None and not support.supported:
        return f"{text} (8-bit)"
    return text

def _apply_settings_general_high_precision(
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

def _format_settings_dev_tools_frame_timer(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return on_off_text(state.settings.frame_timer)

def _apply_settings_dev_tools_frame_timer(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.settings.set_frame_timer(forward)

def _format_settings_dev_tools_hold_splash(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    return on_off_text(state.settings.hold_splash)

def _apply_settings_dev_tools_hold_splash(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.settings.set_hold_splash(forward)

def _format_settings_dev_tools_simulated_screen(
    state: TuningViewState, _desc: RowDescriptor
) -> str:
    from_env = environment_simulated_screen()
    if from_env is not None:
        return f"{format_screen_size(from_env)} ({SIMULATED_SCREEN_ENV})"
    setting = state.settings.simulated_screen
    launched = launched_simulated_screen()
    launched_text = "off" if launched is None else format_screen_size(launched)
    if setting != launched_text:
        return f"{setting} (next start)"
    return setting

def _apply_settings_dev_tools_simulated_screen(
    controls: TuningControls, _desc: RowDescriptor, forward: bool, _large: bool,
) -> None:
    controls.settings.step_simulated_screen(forward=forward)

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
    RowKind.SETTINGS_NAVIGATOR_SECTIONS: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="navigator sections",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_settings_navigator_sections,
        apply_horizontal=_apply_settings_navigator_sections,
        choice=options_choice(
            NAVIGATOR_SECTIONS,
            lambda s, _d: s.settings.navigator_sections,
            navigator_sections_label,
            combo=True,
        ),
        help_title="Navigator Sections",
        help_entries=(("Left/Right", "choose what stays open"),),
        help_description=(
            "Which navigator sections stay open. A shorter navigator leaves more room for the inspector.",
            "Keep open: sections stay as you leave them.",
            "One at a time: only the section and layer you are working on are open.",
            "Compact: only the sections and your layers are listed. Open their pages with the tabs under the inspector title, or click a row's arrow to list them; it stays open until you close it.",
            "Also under View > Navigator sections.",
        ),
        is_pinned=True,
        repeatable=True,
        parent_group="settings_ui",
    ),
    RowKind.SETTINGS_NAVIGATOR_EXPAND_CLICK: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="navigator row click",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_settings_navigator_expand_click,
        apply_horizontal=_apply_settings_navigator_expand_click,
        choice=options_choice(
            NAVIGATOR_EXPAND_CLICKS,
            lambda s, _d: s.settings.navigator_expand_click,
            navigator_expand_click_label,
            combo=True,
        ),
        help_title="Navigator Row Click",
        help_entries=(("Left/Right", "choose how rows open"),),
        help_description=(
            "What clicking a navigator row with pages under it does:",
            "Dbl-click: a click selects; a double-click opens or closes.",
            "Click / dbl-click: a click opens; a double-click closes.",
            "Click: each click opens or closes.",
            "Arrow only: a click selects; only the arrow opens or closes.",
            "The arrow always toggles the row with a single click.",
            "Not while navigator sections is one at a time: a click then always opens the row. In compact, a click opens only Layers and the split screen; use the arrow for the rest.",
        ),
        available=lambda s, _d: not navigator_follows_selection(
            s.settings.navigator_sections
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
    RowKind.SETTINGS_GENERAL_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="General",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="General",
        help_description=(
            "Rendering precision, the splash, and the check for new releases.",
        ),
        is_pinned=True,
        parent_group="settings",
    ),
    RowKind.SETTINGS_GENERAL_RENDERING_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Rendering",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Rendering",
        help_description=(
            "How the picture is drawn, and how fast.",
        ),
        is_pinned=True,
        parent_group="settings_general",
    ),
    RowKind.SETTINGS_GENERAL_STARTUP_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Startup",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Startup",
        help_description=(
            "What Cleave shows and checks when it opens.",
        ),
        is_pinned=True,
        parent_group="settings_general",
    ),
    RowKind.SETTINGS_GENERAL_HIGH_PRECISION: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="high precision rendering",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_settings_general_high_precision,
        apply_horizontal=_apply_settings_general_high_precision,
        choice=options_choice(
            HIGH_PRECISION_RENDERINGS,
            lambda s, _d: s.settings.high_precision_rendering,
            high_precision_rendering_label,
        ),
        help_title="High Precision Rendering",
        help_entries=(("Left/Right", "off / auto"),),
        help_description=(
            "Auto draws every visualizer, the mix, and Post-FX at 16 bits per channel, in the preview and the render, on a graphics card that can. Presets then draw their trails at 10 bits, for smooth gradients and clean fades to black, and bright visualizers keep their detail past white instead of clipping. The output is still 8-bit video, finished with a fine grain so gradients do not band.",
            "Off draws everything at 8 bits. It is lighter on weak integrated graphics, at the cost of banding and harder clipping.",
            "Without a graphics card, or on one without 16-bit buffers, auto draws at 8 bits and shows auto (8-bit).",
            "Applies to this computer, not the project.",
        ),
        is_pinned=True,
        parent_group="settings_general",
    ),
    RowKind.SETTINGS_GENERAL_SHOW_FPS: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="show FPS",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_settings_general_show_fps,
        apply_horizontal=_apply_settings_general_show_fps,
        choice=bool_choice(lambda s, _d: s.settings.show_fps),
        help_title="Show FPS",
        help_entries=(("Left/Right", "off / on"),),
        help_description=(
            "Shows how many frames per second the editor is drawing, in the top right corner of the preview. If it is low, try a lower View > Preview quality. It is never part of a render or a grabbed still. View > Show FPS is the same setting.",
        ),
        is_pinned=True,
        parent_group="settings_general",
    ),
    RowKind.SETTINGS_GENERAL_ANIMATED_SPLASH: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="animated splash",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_settings_general_animated_splash,
        apply_horizontal=_apply_settings_general_animated_splash,
        choice=bool_choice(lambda s, _d: s.settings.animated_splash),
        help_title="Animated Splash",
        help_entries=(("Left/Right", "off / on"),),
        help_description=(
            "Plays a faint Milkdrop preset behind the splash, the file picker, and the progress boxes before the editor opens; splash preset picks which. Off shows them on the plain background. Takes effect the next time Cleave starts or opens a project.",
        ),
        is_pinned=True,
        parent_group="settings_general",
    ),
    RowKind.SETTINGS_GENERAL_SPLASH_PRESET: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="splash preset",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_settings_general_splash_preset,
        apply_horizontal=_apply_settings_general_splash_preset,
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
        parent_group="settings_general",
    ),
    RowKind.SETTINGS_GENERAL_CHECK_FOR_UPDATES: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="check for updates at launch",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_settings_general_check_for_updates,
        apply_horizontal=_apply_settings_general_check_for_updates,
        choice=bool_choice(lambda s, _d: s.settings.check_for_updates),
        help_title="Check For Updates At Launch",
        help_entries=(("Left/Right", "off / on"),),
        help_description=(
            "When Cleave opens, asks GitHub once a day whether a newer release is out, and if one is, shows Update available in the menu bar. Off stops the check when Cleave opens; Help > Check for updates still asks whenever you choose it. Development builds never check when they open.",
        ),
        is_pinned=True,
        parent_group="settings_general",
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
    RowKind.SETTINGS_UI_APPEARANCE_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Appearance",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Appearance",
        help_description=(
            "The editor's size and colours.",
        ),
        is_pinned=True,
        parent_group="settings_ui",
    ),
    RowKind.SETTINGS_UI_PANELS_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Panels",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Panels",
        help_description=(
            "Where the panels sit, and what a click in the navigator opens.",
        ),
        is_pinned=True,
        parent_group="settings_ui",
    ),
    RowKind.SETTINGS_UI_MESSAGES_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Messages and tips",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Messages And Tips",
        help_description=(
            "How the editor tells you things: notifications, new pages, and tooltips.",
        ),
        is_pinned=True,
        parent_group="settings_ui",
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
            "What your presets folder holds: how many presets and favourites, "
            "how many are tagged and with what, then how many are blacklisted "
            "and why. A preset with copies in several packs counts once.",
            "Double-click a count to look through those presets in the preset "
            "browser.",
            "Check for new presets, Manage preset tags, and the curation backup "
            "are in the Presets menu.",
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
            "How many presets your presets folder holds. The row under it counts "
            "your favourites.",
        ),
        is_pinned=True,
        parent_group="presets",
    ),
    RowKind.PRESETS_LIBRARY_FAVOURITES: _library_count_spec(
        "favourites",
        "Favourites",
        "Presets you have marked as favourites.",
        _format_library_favourites,
        _browse_library_in("all_favourites"),
    ),
    RowKind.PRESETS_LIBRARY_TAGGED_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Tagged",
        present_style=RowPresentStyle.HEADING_VALUE,
        format_value=_format_library_tagged,
        fit_strategy=FitStrategy.NONE,
        help_title="Tagged",
        help_description=(
            "How many presets have a tag. The rows under it count the presets "
            "with each one. A preset with several tags counts under each, but "
            "once in the total.",
            "To add, rename, or delete tags, use Manage preset tags in the "
            "Presets menu.",
        ),
        is_pinned=True,
        parent_group="presets",
    ),
    RowKind.PRESETS_LIBRARY_TAG: replace(
        _library_count_spec(
            "tag",
            "Tag",
            "Presets with this tag. Each tag is a folder under Favourites in "
            "the preset browser.",
            _format_library_tag,
            _browse_library_tag,
        ),
        format_label=_library_tag_label,
        tooltip=_library_tag_tooltip,
    ),
    RowKind.PRESETS_BLACKLISTED_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Blacklisted",
        present_style=RowPresentStyle.HEADING_VALUE,
        format_value=_format_blacklisted_total,
        fit_strategy=FitStrategy.NONE,
        help_title="Blacklisted",
        help_description=(
            "Presets Cleave leaves out whenever it picks presets for you. The "
            "number beside the heading is the total; the rows under it say why: "
            "blacklisted by you, or found by a screening test.",
            "To start a reason over, use Reset blacklists under the counts.",
        ),
        is_pinned=True,
        parent_group="presets",
    ),
    RowKind.PRESETS_BLACKLISTED_MANUAL: _library_count_spec(
        "by you",
        "Blacklisted By You",
        "Presets you blacklisted yourself.",
        _format_blacklisted("manual"),
        _browse_library_in(BLACKLIST_REASON_COLLECTION["manual"]),
    ),
    RowKind.PRESETS_BLACKLISTED_LOAD_ERROR: _blacklisted_spec(
        "load errors", "Load Errors", "load_error"
    ),
    RowKind.PRESETS_BLACKLISTED_SHADER_ERROR: _blacklisted_spec(
        "shader errors", "Shader Errors", "shader_error"
    ),
    RowKind.PRESETS_BLACKLISTED_MISSING_TEXTURE: _blacklisted_spec(
        "missing textures", "Missing Textures", "missing_texture"
    ),
    RowKind.PRESETS_BLACKLISTED_COMPILE_ERROR: _blacklisted_spec(
        "compile errors", "Compile Errors", "compile_error"
    ),
    RowKind.PRESETS_BLACKLISTED_TOO_DARK: _blacklisted_spec(
        "too dark", "Too Dark", "too_dark"
    ),
    RowKind.PRESETS_BLACKLISTED_WHITEOUT: _blacklisted_spec(
        "whiteout", "Whiteout", "whiteout"
    ),
    RowKind.PRESETS_BLACKLISTED_FADED: _blacklisted_spec("faded", "Faded", "faded"),
    RowKind.PRESETS_IMPORT_FAVOURITES: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Import Cleave favourites",
        present_style=RowPresentStyle.FULL_LINE,
        apply_action=_run_command("presets.import_favourites"),
        fit_strategy=FitStrategy.NONE,
        help_title="Import Cleave Favourites",
        help_entries=(("Enter", "see what it adds and import"),),
        help_description=(
            "Adds the presets Cleave's author likes best to your favourites, "
            "so Generate timeline has good ones to pick from before you have "
            "curated any. They come from Cleave Presets, Milkdrop Original, "
            "Cream of the Crop, and projectM Classic.",
            "Later versions of Cleave may ship more. Import again to add just "
            "the new ones; any you have unfavourited stay off.",
        ),
        is_pinned=True,
        parent_group="presets",
    ),
    RowKind.PRESETS_RESET_FAVOURITES: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Reset favourites",
        present_style=RowPresentStyle.FULL_LINE,
        apply_action=_run_command("presets.reset_favourites"),
        fit_strategy=FitStrategy.NONE,
        help_title="Reset Favourites",
        help_entries=(("Enter", "choose which tags to reset"),),
        help_description=(
            "Clears your favourites by tag, and deletes the tags. Start over "
            "with all of them, or pick the ones to go. You can import Cleave's "
            "favourites again afterwards.",
            "Your preset curation is saved to the backups folder first, so "
            "Restore preset curation can bring them back.",
        ),
        is_pinned=True,
        parent_group="presets",
    ),
    RowKind.PRESETS_IMPORT_BLACKLISTS: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Import Cleave blacklists",
        present_style=RowPresentStyle.FULL_LINE,
        apply_action=_run_command("presets.import_blacklists"),
        fit_strategy=FitStrategy.NONE,
        help_title="Import Cleave Blacklists",
        help_entries=(("Enter", "choose lists to import"),),
        help_description=(
            "Imports the blacklists Cleave ships for Milkdrop Original, Cream "
            "of the Crop, projectM Classic, and En D: one per screening test, "
            "and one its author picked by hand. The dialog asks which lists, starting on the recommended ones, "
            "and whether to merge them with your blacklist or clear it first.",
            "Each screening list brings its test's results too, so Screen presets skips "
            "the presets it covers. Your preset curation is saved to the "
            "backups folder first.",
        ),
        is_pinned=True,
        parent_group="presets",
    ),
    RowKind.PRESETS_RESET_BLACKLISTS: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Reset blacklists",
        present_style=RowPresentStyle.FULL_LINE,
        apply_action=_run_command("presets.reset_blacklists"),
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
        parent_group="presets",
    ),
    RowKind.PRESETS_SCREENING_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Screening",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Screening",
        help_description=(
            "Keeps broken and bad-looking presets out of the lists Cleave fills "
            "for you, by blacklisting them.",
            "The switches under Screen errors as you go and Screen visuals as "
            "you go screen each preset as Cleave picks it. Screen presets, at "
            "the top of the page, screens your whole library at once. Too "
            "dark, Whiteout, and Faded set what counts as a problem for both.",
        ),
        is_pinned=True,
        parent_group="presets",
    ),
    RowKind.PRESETS_SCREEN_ERRORS_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Screen errors as you go",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Screen Errors As You Go",
        help_description=(
            "Screens each preset as Cleave picks it for you (Populate list, "
            "Generate timeline, Randomize presets) for code, "
            "shaders, or textures that are broken or missing. It reads the "
            "preset without playing it, so it is quick. A preset that fails is "
            "blacklisted and swapped for another from the same folder.",
            "Recommended: load errors and shader errors on. Missing textures and "
            "compile errors off: many of the presets they find still look fine.",
        ),
        is_pinned=True,
        parent_group="presets",
    ),
    RowKind.PRESETS_SCREEN_VISUALS_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Screen visuals as you go",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Screen Visuals As You Go",
        help_description=(
            "Screens each preset as Cleave picks it for you by playing it off "
            "screen for a few seconds and judging the picture: too dark, washed "
            "out to white, or faded. It is slower than screening for errors, but "
            "a preset screened before costs nothing. A preset that fails is "
            "blacklisted and swapped for another from the same folder.",
            "A few of the presets it finds still look fine, but the vast "
            "majority are not worth using. Recommended: all on.",
            "The Too dark, Whiteout, and Faded settings below say what counts.",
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
            "count as too dark. Applies to screening as you go and Screen presets "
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
            "count as washed out. Applies to screening as you go and Screen presets "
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
            "instead. Applies to screening as you go and Screen presets alike.",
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
            "Screens your whole library, or part of it, once, and blacklists "
            "what it finds with the reason. The dialog asks which presets and "
            "which tests, starting on the recommended ones, and says about how "
            "long it will take.",
            "Error screening is quick. Visual screening plays each preset, so "
            "it takes longer.",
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
            "recommended defaults, after asking first. The as-you-go "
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
        help_title="Load Errors As You Go",
        help_entries=(("Left/Right", "off / on"),),
        help_description=_vet_help("load_error"),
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
        help_title="Compile Errors As You Go",
        help_entries=(("Left/Right", "off / on"),),
        help_description=_vet_help("compile_error"),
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
        help_title="Shader Errors As You Go",
        help_entries=(("Left/Right", "off / on"),),
        help_description=_vet_help("shader_error"),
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
        help_title="Missing Textures As You Go",
        help_entries=(("Left/Right", "off / on"),),
        help_description=_vet_help("missing_texture"),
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
        help_title="Too Dark As You Go",
        help_entries=(("Left/Right", "off / on"),),
        help_description=_vet_help("too_dark"),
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
            "Applies to Screen presets and to screening as you go. Running "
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
            "Applies to Screen presets and to screening as you go. Running "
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
        help_title="Whiteout As You Go",
        help_entries=(("Left/Right", "off / on"),),
        help_description=_vet_help("whiteout"),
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
            "Applies to Screen presets and to screening as you go. Running "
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
            "Applies to Screen presets and to screening as you go. Running "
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
        help_title="Faded As You Go",
        help_entries=(("Left/Right", "off / on"),),
        help_description=_vet_help("faded"),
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
            "Applies to Screen presets and to screening as you go. Running "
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
            "Applies to Screen presets and to screening as you go. Running "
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
            "Applies to Screen presets and to screening as you go. Running "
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
    RowKind.SETTINGS_DEV_TOOLS_DIAGNOSTICS_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Diagnostics",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Diagnostics",
        help_description=(
            "Records and measurements for tracking down a problem.",
        ),
        is_pinned=True,
        parent_group="settings_dev_tools",
    ),
    RowKind.SETTINGS_DEV_TOOLS_TESTING_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Testing",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Testing",
        help_description=(
            "Checks how Cleave opens, on your screen or another size.",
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
    RowKind.SETTINGS_DEV_TOOLS_FRAME_TIMER: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="frame timer",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_settings_dev_tools_frame_timer,
        apply_horizontal=_apply_settings_dev_tools_frame_timer,
        choice=bool_choice(lambda s, _d: s.settings.frame_timer),
        help_title="Frame Timer",
        help_entries=(("Left/Right", "off / on"),),
        help_description=(
            "Shows how long each part of a frame takes, over the preview. The same as F3.",
            "Not saved: it is off the next time a project opens.",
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
            "Handy for previewing presets on the splash.",
            "Takes effect the next time Cleave starts.",
        ),
        is_pinned=True,
        parent_group="settings_dev_tools",
    ),
    RowKind.SETTINGS_DEV_TOOLS_SIMULATED_SCREEN: RowSpec(
        affordance=RowAffordance.VALUE_STEP,
        panel_label="simulated screen",
        present_style=RowPresentStyle.LABELED_VALUE,
        format_value=_format_settings_dev_tools_simulated_screen,
        apply_horizontal=_apply_settings_dev_tools_simulated_screen,
        choice=options_choice(
            SIMULATED_SCREENS,
            lambda s, _d: s.settings.simulated_screen,
        ),
        help_title="Simulated Screen",
        help_entries=(("Left/Right", "off / a screen size"),),
        help_description=(
            "Opens Cleave as though your screen were another size, to check how the window first opens and how the editor lays out on screens you do not have.",
            "The window sizes and centres itself within the simulated screen, less room for a taskbar. A simulated screen bigger than yours can run off its edge.",
            "While a screen is simulated, Cleave does not save the window size, and shows a reminder when a project opens.",
            "Pair it with Reset to fresh install to see the first launch. Takes effect the next time Cleave starts.",
        ),
        is_pinned=True,
        parent_group="settings_dev_tools",
    ),
    RowKind.SETTINGS_DEV_TOOLS_FRESH_INSTALL: RowSpec(
        affordance=RowAffordance.COMMAND,
        panel_label="Reset to fresh install",
        present_style=RowPresentStyle.FULL_LINE,
        apply_action=_run_command("settings.reset_fresh_install"),
        fit_strategy=FitStrategy.NONE,
        help_title="Fresh Install Reset",
        help_entries=(("Enter", "reset settings on the next start"),),
        help_description=(
            "Puts Cleave's settings back as a new install has them, the next time Cleave starts: the window opens at its first-launch size, every setting returns to its default, and the welcome, latency, and preview quality steps run again.",
            "Your projects, presets, preset curation, and downloads are kept, as are your presets folder and the simulated screen.",
            "Your current settings file is copied to the backups folder first. Choose it again before restarting to cancel.",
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
            "The editor's colour scheme. It does not affect the visualizers or text layers. Add your own with theme files in the themes folder, then use Reload themes.",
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
            "Scales all editor text and spacing, for high-DPI screens or viewing from a distance. Text layers are unaffected.",
        ),
        is_pinned=True,
        repeatable=True,
        parent_group="settings_ui",
    ),
    RowKind.SETTINGS_LATENCY_TIMING_HEADER: RowSpec(
        affordance=RowAffordance.HEADING,
        panel_label="Timing",
        present_style=RowPresentStyle.HEADING,
        fit_strategy=FitStrategy.NONE,
        help_title="Timing",
        help_description=(
            "How late you hear the song, and how late your taps land.",
        ),
        is_pinned=True,
        parent_group="settings_latency",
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
