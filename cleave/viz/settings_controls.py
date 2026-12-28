"""Settings row mutations for live tuning."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from cleave.config import CleaveConfig, EditorPreviewQuality
from cleave.config_schema.preset_screening import (
    DARK_LEVELS,
    DARK_THRESHOLD_STEP,
    FADED_BRIGHTNESS_STEP,
    FADED_THRESHOLD_STEP,
    WHITEOUT_THRESHOLD_STEP,
    ScreeningSettings,
    clamp_dark_threshold,
    clamp_faded_brightness,
    clamp_faded_contrast,
    clamp_faded_threshold,
    clamp_whiteout_duration,
    clamp_whiteout_threshold,
    step_to_multiple,
    with_default_dials,
)
from cleave.config_schema.editor import (
    COLUMN_SIDES,
    HIGH_PRECISION_RENDERINGS,
    DEFAULT_NAVIGATOR_HEIGHT,
    DEFAULT_TIMELINE_HEIGHT,
    NAVIGATOR_EXPAND_CLICKS,
    NAVIGATOR_SECTIONS,
    NavigatorSections,
    SIMULATED_SCREENS,
    SPLASH_PRESETS,
    clamp_audio_latency_ms,
    clamp_tap_latency_ms,
    clamp_navigator_height,
    clamp_timeline_height,
    clamp_ui_scale,
    clamp_help_width,
    clamp_inspector_width,
    clamp_notification_display_sec,
    default_help_width,
    default_inspector_width,
)
from cleave.user_config import persist_editor_settings
from cleave.choice import step_choice
from cleave.viz.overlay_profiler import OverlayProfiler
from cleave.viz.session import TuningSession
from cleave.viz.theme import (
    palette_for_theme,
    set_palette,
    set_ui_scale_percent,
    theme_ids,
)
from cleave.viz.tooltips import set_tooltips_enabled

class SettingsControls:
    """Mutations for settings rows."""

    def __init__(
        self,
        session: TuningSession,
        cfg: CleaveConfig,
        *,
        on_notification: Callable[[str], None] | None = None,
        on_notification_display_changed: Callable[[int], None] | None = None,
        on_high_precision_changed: Callable[[], None] | None = None,
        screening_settings: Callable[[], ScreeningSettings] | None = None,
        save_screening_settings: Callable[[ScreeningSettings], None] | None = None,
        overlay_profiler: OverlayProfiler | None = None,
    ) -> None:
        self.session = session
        self.cfg = cfg
        self._screening_settings = screening_settings
        self._save_screening_settings = save_screening_settings
        self._on_notification = on_notification
        self._on_notification_display_changed = on_notification_display_changed
        self._on_high_precision_changed = on_high_precision_changed
        self._overlay_profiler = overlay_profiler or OverlayProfiler(enabled=False)

    def adjust_audio_latency_ms(self, *, forward: bool, large: bool) -> None:
        step = 50 if large else 10
        delta = step if forward else -step
        current = self.cfg.editor.audio_latency_ms
        new_value = clamp_audio_latency_ms(current + delta)
        self.cfg.editor = replace(self.cfg.editor, audio_latency_ms=new_value)
        persist_editor_settings(self.cfg)

    def set_audio_latency_ms(self, ms: int) -> None:
        self.cfg.editor = replace(
            self.cfg.editor,
            audio_latency_ms=clamp_audio_latency_ms(ms),
        )
        persist_editor_settings(self.cfg)

    def adjust_tap_latency_ms(self, *, forward: bool, large: bool) -> None:
        step = 50 if large else 10
        delta = step if forward else -step
        current = self.cfg.editor.tap_latency_ms
        new_value = clamp_tap_latency_ms(current + delta)
        self.cfg.editor = replace(self.cfg.editor, tap_latency_ms=new_value)
        persist_editor_settings(self.cfg)

    def set_tap_latency_ms(self, ms: int) -> None:
        self.cfg.editor = replace(
            self.cfg.editor,
            tap_latency_ms=clamp_tap_latency_ms(ms),
        )
        persist_editor_settings(self.cfg)

    def set_preview_quality(self, mode: EditorPreviewQuality) -> None:
        if mode == self.cfg.editor.preview_quality:
            return
        self.cfg.editor = replace(self.cfg.editor, preview_quality=mode)
        persist_editor_settings(self.cfg)

    def step_navigator_side(self, *, forward: bool) -> None:
        self._step_column_side("navigator_side", forward=forward)

    def step_help_side(self, *, forward: bool) -> None:
        self._step_column_side("help_side", forward=forward)

    def set_navigator_sections(self, mode: NavigatorSections) -> None:
        if mode == self.cfg.editor.navigator_sections:
            return
        self.cfg.editor = replace(self.cfg.editor, navigator_sections=mode)
        persist_editor_settings(self.cfg)

    def step_navigator_sections(self, *, forward: bool) -> None:
        current = self.cfg.editor.navigator_sections
        self.set_navigator_sections(
            step_choice(NAVIGATOR_SECTIONS, current, 1 if forward else -1)
        )

    def step_navigator_expand_click(self, *, forward: bool) -> None:
        current = self.cfg.editor.navigator_expand_click
        new_mode = step_choice(NAVIGATOR_EXPAND_CLICKS, current, 1 if forward else -1)
        if new_mode == current:
            return
        self.cfg.editor = replace(self.cfg.editor, navigator_expand_click=new_mode)
        persist_editor_settings(self.cfg)

    def set_highlight_new_page(self, on: bool) -> None:
        if self.cfg.editor.highlight_new_page == on:
            return
        self.cfg.editor = replace(self.cfg.editor, highlight_new_page=on)
        persist_editor_settings(self.cfg)

    def set_show_tooltips(self, on: bool) -> None:
        if self.cfg.editor.show_tooltips == on:
            return
        self.cfg.editor = replace(self.cfg.editor, show_tooltips=on)
        set_tooltips_enabled(on)
        persist_editor_settings(self.cfg)

    def set_check_for_updates(self, on: bool) -> None:
        if self.cfg.editor.check_for_updates == on:
            return
        self.cfg.editor = replace(self.cfg.editor, check_for_updates=on)
        persist_editor_settings(self.cfg)

    def set_show_fps(self, on: bool) -> None:
        if self.cfg.editor.show_fps == on:
            return
        self.cfg.editor = replace(self.cfg.editor, show_fps=on)
        persist_editor_settings(self.cfg)

    def set_show_timeline_strip(self, on: bool) -> None:
        if self.cfg.editor.show_timeline_strip == on:
            return
        self.cfg.editor = replace(self.cfg.editor, show_timeline_strip=on)
        persist_editor_settings(self.cfg)

    def set_animated_splash(self, on: bool) -> None:
        if self.cfg.editor.animated_splash == on:
            return
        self.cfg.editor = replace(self.cfg.editor, animated_splash=on)
        persist_editor_settings(self.cfg)

    def step_splash_preset(self, *, forward: bool) -> None:
        current = self.cfg.editor.splash_preset
        new_mode = step_choice(SPLASH_PRESETS, current, 1 if forward else -1)
        if new_mode == current:
            return
        self.cfg.editor = replace(self.cfg.editor, splash_preset=new_mode)
        persist_editor_settings(self.cfg)

    def set_vet_load_errors(self, on: bool) -> None:
        """Turn vet on pick for load errors on or off (user config, app-wide)."""
        if self._screening_settings is None or self._save_screening_settings is None:
            return
        current = self._screening_settings()
        if current.vet_load_errors == on:
            return
        self._save_screening_settings(replace(current, vet_load_errors=on))

    def set_vet_compile_errors(self, on: bool) -> None:
        """Turn vet on pick for compile errors on or off (user config, app-wide)."""
        self._set_screening("vet_compile_errors", on)

    def set_vet_shader_errors(self, on: bool) -> None:
        """Turn vet on pick for shader errors on or off (user config, app-wide)."""
        self._set_screening("vet_shader_errors", on)

    def set_vet_missing_textures(self, on: bool) -> None:
        """Turn vet on pick for missing textures on or off (user config, app-wide)."""
        self._set_screening("vet_missing_textures", on)

    def set_vet_too_dark(self, on: bool) -> None:
        """Turn vet on pick for too dark on or off (user config, app-wide)."""
        self._set_screening("vet_too_dark", on)

    def set_vet_whiteout(self, on: bool) -> None:
        """Turn vet on pick for whiteout on or off (user config, app-wide)."""
        self._set_screening("vet_whiteout", on)

    def set_vet_faded(self, on: bool) -> None:
        """Turn vet on pick for faded on or off (user config, app-wide)."""
        self._set_screening("vet_faded", on)

    def step_dark_level(self, *, forward: bool) -> None:
        """Step how dim the too-dark check fails (user config, app-wide)."""
        if self._screening_settings is None:
            return
        current = self._screening_settings().dark_level
        self._set_screening(
            "dark_level", step_choice(DARK_LEVELS, current, 1 if forward else -1)
        )

    def screening(self) -> ScreeningSettings:
        """The saved check settings, or the defaults when there is no store."""
        if self._screening_settings is None:
            return ScreeningSettings()
        return self._screening_settings()

    def adjust_dark_threshold(self, *, forward: bool) -> None:
        """Step the dark threshold to the next multiple of the step."""
        current = self.screening().dark_threshold
        self.set_dark_threshold(
            step_to_multiple(current, DARK_THRESHOLD_STEP, forward=forward)
        )

    def set_dark_threshold(self, percent: int | float) -> None:
        """Set how much of the watched time a preset must be dark to fail."""
        self._set_screening("dark_threshold", clamp_dark_threshold(percent))

    def adjust_whiteout_threshold(self, *, forward: bool) -> None:
        """Step the whiteout share to the next multiple of the step."""
        current = self.screening().whiteout_threshold
        self.set_whiteout_threshold(step_to_multiple(current, WHITEOUT_THRESHOLD_STEP, forward=forward))

    def set_whiteout_threshold(self, percent: int | float) -> None:
        """Set how much of the frame stays white for the whiteout check to fail."""
        self._set_screening("whiteout_threshold", clamp_whiteout_threshold(percent))

    def adjust_whiteout_duration(self, *, forward: bool) -> None:
        current = self.screening().whiteout_duration
        self.set_whiteout_duration(current + (1 if forward else -1))

    def set_whiteout_duration(self, seconds: int | float) -> None:
        """Set how long a preset must stay white for the whiteout check to fail."""
        self._set_screening("whiteout_duration", clamp_whiteout_duration(seconds))

    def adjust_faded_brightness(self, *, forward: bool) -> None:
        """Step the faded brightness to the next multiple of the step."""
        current = self.screening().faded_brightness
        self.set_faded_brightness(
            step_to_multiple(current, FADED_BRIGHTNESS_STEP, forward=forward)
        )

    def set_faded_brightness(self, percent: int | float) -> None:
        """Set how bright a frame must be for the faded check to count it."""
        self._set_screening("faded_brightness", clamp_faded_brightness(percent))

    def adjust_faded_contrast(self, *, forward: bool) -> None:
        current = self.screening().faded_contrast
        self.set_faded_contrast(current + (1 if forward else -1))

    def set_faded_contrast(self, percent: int | float) -> None:
        """Set the most detail a frame may have for the faded check to count it."""
        self._set_screening("faded_contrast", clamp_faded_contrast(percent))

    def adjust_faded_threshold(self, *, forward: bool) -> None:
        """Step the faded threshold to the next multiple of the step."""
        current = self.screening().faded_threshold
        self.set_faded_threshold(
            step_to_multiple(current, FADED_THRESHOLD_STEP, forward=forward)
        )

    def set_faded_threshold(self, percent: int | float) -> None:
        """Set how much of the watched time a preset must be faded to fail."""
        self._set_screening("faded_threshold", clamp_faded_threshold(percent))

    def screening_dials_at_defaults(self) -> bool:
        """True when every Too dark, Whiteout, and Faded setting is its default."""
        current = self.screening()
        return with_default_dials(current) == current

    def reset_screening_dials(self) -> None:
        """Put the Too dark, Whiteout, and Faded settings back to their defaults.

        The as-you-go switches and learned rates stay as they are.
        """
        if self._screening_settings is None or self._save_screening_settings is None:
            return
        current = self._screening_settings()
        reset = with_default_dials(current)
        if reset != current:
            self._save_screening_settings(reset)

    def _set_screening(self, field: str, value: object) -> None:
        if self._screening_settings is None or self._save_screening_settings is None:
            return
        current = self._screening_settings()
        if getattr(current, field) == value:
            return
        self._save_screening_settings(replace(current, **{field: value}))

    def step_high_precision_rendering(self, *, forward: bool) -> None:
        """Step Auto / Off; the buffers change format at once."""
        current = self.cfg.editor.high_precision_rendering
        new_mode = step_choice(
            HIGH_PRECISION_RENDERINGS, current, 1 if forward else -1
        )
        if new_mode == current:
            return
        self.cfg.editor = replace(self.cfg.editor, high_precision_rendering=new_mode)
        persist_editor_settings(self.cfg)
        if self._on_high_precision_changed is not None:
            self._on_high_precision_changed()

    def set_crash_log(self, on: bool) -> None:
        """Save the crash log choice. It takes effect the next time the editor starts."""
        if self.cfg.editor.crash_log == on:
            return
        self.cfg.editor = replace(self.cfg.editor, crash_log=on)
        persist_editor_settings(self.cfg)

    @property
    def frame_timer(self) -> bool:
        """Whether the frame timer shows over the preview."""
        return self._overlay_profiler.enabled

    def set_frame_timer(self, on: bool) -> None:
        """Show or hide the frame timer, like F3. It is not saved: Cleave starts with it off."""
        if self._overlay_profiler.enabled != on:
            self._overlay_profiler.toggle()

    def set_hold_splash(self, on: bool) -> None:
        """Save the hold splash choice. The splash reads it the next time Cleave starts."""
        if self.cfg.editor.hold_splash == on:
            return
        self.cfg.editor = replace(self.cfg.editor, hold_splash=on)
        persist_editor_settings(self.cfg)

    def step_simulated_screen(self, *, forward: bool) -> None:
        """Save the simulated screen. The window reads it the next time Cleave starts."""
        current = self.cfg.editor.simulated_screen
        new_screen = step_choice(SIMULATED_SCREENS, current, 1 if forward else -1)
        if new_screen == current:
            return
        self.cfg.editor = replace(self.cfg.editor, simulated_screen=new_screen)
        persist_editor_settings(self.cfg)

    def _step_column_side(self, field: str, *, forward: bool) -> None:
        current = getattr(self.cfg.editor, field)
        new_side = step_choice(COLUMN_SIDES, current, 1 if forward else -1)
        if new_side == current:
            return
        self.cfg.editor = replace(self.cfg.editor, **{field: new_side})
        persist_editor_settings(self.cfg)

    def set_shell_column_widths(self, insp: int, help_width: int) -> None:
        self.cfg.editor = replace(
            self.cfg.editor,
            inspector_width=clamp_inspector_width(
                insp, self.cfg.editor.ui_scale
            ),
            help_width=clamp_help_width(help_width, self.cfg.editor.ui_scale),
        )
        persist_editor_settings(self.cfg)

    def set_navigator_height(self, height: int) -> None:
        self.cfg.editor = replace(
            self.cfg.editor, navigator_height=clamp_navigator_height(height)
        )
        persist_editor_settings(self.cfg)

    def set_timeline_height(self, height: int) -> None:
        self.cfg.editor = replace(
            self.cfg.editor, timeline_height=clamp_timeline_height(height)
        )
        persist_editor_settings(self.cfg)

    def reset_splitter(self, which: str) -> None:
        """Put one splitter back at its default: ``insp``, ``help``, ``nav``, or ``timeline``."""
        if which == "nav":
            self.set_navigator_height(DEFAULT_NAVIGATOR_HEIGHT)
        elif which == "timeline":
            self.set_timeline_height(DEFAULT_TIMELINE_HEIGHT)
        elif which == "insp":
            self.set_shell_column_widths(
                default_inspector_width(self.cfg.editor.ui_scale),
                self.cfg.editor.help_width,
            )
        elif which == "help":
            self.set_shell_column_widths(
                self.cfg.editor.inspector_width,
                default_help_width(self.cfg.editor.ui_scale),
            )

    def reset_panel_layout(self) -> None:
        """Put every column width and band height back at its default."""
        self.cfg.editor = replace(
            self.cfg.editor,
            inspector_width=default_inspector_width(self.cfg.editor.ui_scale),
            help_width=default_help_width(self.cfg.editor.ui_scale),
            navigator_height=DEFAULT_NAVIGATOR_HEIGHT,
            timeline_height=DEFAULT_TIMELINE_HEIGHT,
        )
        persist_editor_settings(self.cfg)

    def step_theme(self, *, forward: bool) -> None:
        current = self.cfg.editor.theme
        new_theme = step_choice(theme_ids(), current, 1 if forward else -1)
        if new_theme == current:
            return
        self.cfg.editor = replace(self.cfg.editor, theme=new_theme)
        set_palette(palette_for_theme(new_theme))
        persist_editor_settings(self.cfg)

    def adjust_ui_scale(self, *, forward: bool, large: bool) -> None:
        step = 50 if large else 10
        self.set_ui_scale(self.cfg.editor.ui_scale + (step if forward else -step))

    def set_ui_scale(self, percent: int | float) -> None:
        current = self.cfg.editor.ui_scale
        new_value = clamp_ui_scale(percent)
        if new_value == current:
            return
        self.cfg.editor = replace(
            self.cfg.editor,
            ui_scale=new_value,
            inspector_width=default_inspector_width(new_value),
            help_width=default_help_width(new_value),
        )
        set_ui_scale_percent(new_value)
        persist_editor_settings(self.cfg)

    def adjust_notification_display_sec(self, *, forward: bool, large: bool) -> None:
        step = 5 if large else 1
        delta = step if forward else -step
        self.set_notification_display_sec(
            self.cfg.editor.notification_display_sec + delta
        )

    def set_notification_display_sec(self, sec: int | float) -> None:
        current = self.cfg.editor.notification_display_sec
        new_value = clamp_notification_display_sec(sec)
        if new_value == current:
            return
        self.cfg.editor = replace(
            self.cfg.editor, notification_display_sec=new_value
        )
        persist_editor_settings(self.cfg)
        if self._on_notification_display_changed is not None:
            self._on_notification_display_changed(new_value)

