"""Layered keyboard dispatch for the live tuning overlay."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pygame

from cleave.viz import split_trial
from cleave.viz.commands import (
    HELP_OVERLAY_ID,
    QUIT_ID,
    SAVE_ID,
    command_context,
    command_for_shortcut,
)
from cleave.viz.controls import SEEK_LONG, SEEK_TINY, TuningControls
from cleave.viz.editor_mode_controls import is_preset_curation_mode
from cleave.viz.key_repeat import delete_key_pressed, mod_alt, mod_ctrl, mod_shift
from cleave.viz.menu_bar import menu_index_for_mnemonic, menus_for_session
from cleave.viz.placement_controls import NUDGE_STEP, NUDGE_STEP_LARGE
from cleave.viz.shell_focus import (
    CycleStop,
    ShellRegion,
    cycle_stop_for_focus,
    escape_region,
    next_region,
)
from cleave.viz.timeline_controls import TimelineControls

if TYPE_CHECKING:
    from cleave.viz.app import LiveVisualizerRuntime


def timeline_submenu_routes_to_timeline(
    tl,
    *,
    timeline_controls: TimelineControls | None,
    region: ShellRegion,
) -> bool:
    """True when the open strip's Timeline region owns keyboard scope."""
    return (
        tl.panel_open
        and region is ShellRegion.TIMELINE
        and timeline_controls is not None
    )


def key_handler_for_runtime(
    runtime: LiveVisualizerRuntime, key: int
) -> TuningControls | TimelineControls:
    """Pick the context handler for a key (tests and dispatch)."""
    tl = runtime.seed.session.timeline
    if timeline_submenu_routes_to_timeline(
        tl,
        timeline_controls=runtime.timeline_controls,
        region=runtime.controls.shell_focus.region,
    ):
        return runtime.timeline_controls
    return runtime.controls


def _global_seek(
    runtime: LiveVisualizerRuntime, forward: bool, *, long: bool, tiny: bool
) -> None:
    timeline_controls = runtime.timeline_controls
    if timeline_controls is not None:
        timeline_controls.seek_step(forward, long=long, tiny=tiny)
        return
    delta_sec = SEEK_LONG if long else SEEK_TINY
    if not forward:
        delta_sec = -delta_sec
    runtime.controls.do_seek(delta_sec)


def _try_handle_global_seek(
    event: pygame.event.Event, runtime: LiveVisualizerRuntime
) -> bool:
    if event.key not in (pygame.K_LEFT, pygame.K_RIGHT):
        return False
    long = mod_ctrl(event.mod)
    tiny = mod_shift(event.mod)
    if not long and not tiny:
        return False
    forward = event.key == pygame.K_RIGHT
    _global_seek(runtime, forward, long=long, tiny=tiny)
    key_handler = key_handler_for_runtime(runtime, event.key)
    key_handler.arm_key_repeat(
        event.key,
        event.mod,
        on_repeat=lambda key, mod: _global_seek(
            runtime,
            key == pygame.K_RIGHT,
            long=mod_ctrl(mod),
            tiny=mod_shift(mod),
        ),
    )
    return True


def _is_alt_key(key: int) -> bool:
    return key in (pygame.K_LALT, pygame.K_RALT)


def _run_command_shortcut(
    event: pygame.event.Event, runtime: LiveVisualizerRuntime
) -> bool | None:
    """Resolved menu shortcuts. None when the key is not one of those.

    Quit returns False only when ``request_quit`` says leave now. The loop
    also reads ``consume_pending_exit`` for the menu Enter path. Digit jumps
    stay unresolved during a take.
    """
    ctx = command_context(runtime.controls)
    command = command_for_shortcut(
        event.key,
        event.mod,
        menus_for_session(runtime.seed.session),
        timeline_scope=ctx.timeline_scope,
        recording=ctx.timeline_recording,
    )
    if command is None:
        return None
    command.run(runtime.controls)
    if runtime.controls.pending_exit:
        return False
    return True


def _handle_menu_bar_keydown(
    event: pygame.event.Event, runtime: LiveVisualizerRuntime
) -> bool | None:
    """F10, Alt, Alt+letter mnemonics, and keys while the bar is focused.

    True = consumed, False = quit now, None = pass through.
    """
    menu = runtime.menu_bar
    if _is_alt_key(event.key):
        menu.note_alt_keydown()
        return True
    menu.cancel_alt_tap()
    if mod_alt(event.mod) and pygame.K_a <= event.key <= pygame.K_z:
        menus = menus_for_session(runtime.seed.session)
        letter = chr(ord("a") + (event.key - pygame.K_a))
        index = menu_index_for_mnemonic(menus, letter)
        if index is not None:
            menu.open_menu(index, menus)
            return True
    if (
        menu.focused
        and event.key in (pygame.K_UP, pygame.K_DOWN)
        and mod_ctrl(event.mod)
    ):
        return True
    if event.key == pygame.K_F10:
        menu.toggle_focus()
        return True
    if not menu.focused:
        return None
    consumed = menu.handle_keydown(
        event.key,
        menus_for_session(runtime.seed.session),
        command_context(runtime.controls),
        runtime.controls,
    )
    if runtime.controls.pending_exit:
        return False
    if consumed:
        return True
    return None


def _handle_take_keydown(
    event: pygame.event.Event, runtime: LiveVisualizerRuntime
) -> bool:
    """R, and during a take the keys that play and stop it, from every panel.

    Preset curation and the latency calibrations have no take keys.
    """
    if runtime.timeline_controls is None or runtime.controls.calibrating:
        return False
    if is_preset_curation_mode(runtime.seed.session.settings.editor_mode):
        return False
    return runtime.timeline_controls.handle_take_key(event)


def _handle_global_keydown(
    event: pygame.event.Event, runtime: LiveVisualizerRuntime
) -> bool | None:
    """Global shortcuts. True = handled, False = quit, None = pass through."""
    if is_preset_curation_mode(runtime.seed.session.settings.editor_mode):
        if _try_handle_global_seek(event, runtime):
            return True
        # Skip other globals (F3, ...); pass through to curation allowlist.
        return None

    if event.key == pygame.K_RETURN and mod_ctrl(event.mod):
        runtime.controls.song_markers.drop()
        return True

    if event.key == pygame.K_F3:
        runtime.overlay_profiler.toggle()
        state = "on" if runtime.overlay_profiler.enabled else "off"
        runtime.controls.show_notification(f"Frame timer {state}")
        return True

    if event.key == pygame.K_F4 and not mod_alt(event.mod):  # TRIAL
        runtime.controls.show_notification(
            f"Split screen trial: {split_trial.next_look()}"
        )
        return True

    if runtime.controls.tap_sync.active:
        if runtime.controls.tap_sync.handle_keydown(event):
            return True

    if _try_handle_global_seek(event, runtime):
        return True

    return None


_CURATION_SHELL_SUPPRESSED = frozenset(
    {
        pygame.K_l,
        pygame.K_m,
        pygame.K_s,
        pygame.K_v,
        pygame.K_e,
        pygame.K_p,
        pygame.K_DELETE,
    }
)


_REGION_KEYS = frozenset(
    {
        pygame.K_UP,
        pygame.K_DOWN,
        pygame.K_LEFT,
        pygame.K_RIGHT,
        pygame.K_RETURN,
        pygame.K_KP_ENTER,
        pygame.K_ESCAPE,
        pygame.K_PAGEUP,
        pygame.K_PAGEDOWN,
    }
)


def _strip_open(runtime: LiveVisualizerRuntime) -> bool:
    return bool(runtime.seed.session.timeline.panel_open)


def _current_stop(runtime: LiveVisualizerRuntime) -> CycleStop:
    return cycle_stop_for_focus(
        menu_focused=runtime.menu_bar.focused,
        region=runtime.controls.shell_focus.region,
        strip_open=_strip_open(runtime),
    )


def _strip_has_scope(runtime: LiveVisualizerRuntime) -> bool:
    return _strip_open(runtime) and (
        runtime.controls.shell_focus.region is ShellRegion.TIMELINE
    )


def _commit_cycle_stop(runtime: LiveVisualizerRuntime, stop: CycleStop) -> None:
    menu = runtime.menu_bar
    controls = runtime.controls
    if stop is CycleStop.MENU:
        menu.focus()
        return
    menu.blur()
    if stop is CycleStop.TIMELINE:
        if _strip_open(runtime):
            controls.set_shell_region(ShellRegion.TIMELINE)
            timeline = controls.session.timeline
            timeline.strip_view.reveal_row(timeline.focus_row)
        return
    controls.set_shell_region(_STOP_REGIONS[stop])


_STOP_REGIONS: dict[CycleStop, ShellRegion] = {
    CycleStop.NAVIGATOR: ShellRegion.NAVIGATOR,
    CycleStop.INSPECTOR: ShellRegion.INSPECTOR,
    CycleStop.PREVIEW: ShellRegion.PREVIEW,
}


def _handle_region_cycle(
    event: pygame.event.Event, runtime: LiveVisualizerRuntime
) -> bool:
    """Tab / Shift+Tab. Runs before the menu bar so Tab blurs it."""
    if event.key != pygame.K_TAB:
        return False
    delta = -1 if mod_shift(event.mod) else 1
    stop = next_region(
        _current_stop(runtime),
        strip_open=_strip_open(runtime),
        delta=delta,
    )
    _commit_cycle_stop(runtime, stop)
    return True


def _handle_ctrl_section_nav(
    event: pygame.event.Event, runtime: LiveVisualizerRuntime
) -> bool:
    """Ctrl+Up/Down across visible top-level navigator ids."""
    if event.key not in (pygame.K_UP, pygame.K_DOWN) or not mod_ctrl(event.mod):
        return False
    if runtime.menu_bar.focused:
        return False
    controls = runtime.controls
    delta = -1 if event.key == pygame.K_UP else 1
    controls.set_shell_region(ShellRegion.NAVIGATOR)
    controls.navigator.quick_step(delta)
    return True


_NUDGE_DIRECTIONS: dict[int, tuple[int, int]] = {
    pygame.K_LEFT: (-1, 0),
    pygame.K_RIGHT: (1, 0),
    pygame.K_UP: (0, -1),
    pygame.K_DOWN: (0, 1),
}


def _handle_preview_nudge(
    event: pygame.event.Event, runtime: LiveVisualizerRuntime
) -> bool:
    """Arrows move the box on the focused preview, further with Shift.

    Runs before the seek keys, which keep Shift+Left / Right while the preview
    shows no box.
    """
    if event.key not in _NUDGE_DIRECTIONS or mod_ctrl(event.mod) or mod_alt(event.mod):
        return False
    controls = runtime.controls
    if (
        controls.shell_focus.region is not ShellRegion.PREVIEW
        or runtime.menu_bar.focused
        or controls.calibrating
    ):
        return False

    def nudge(key: int, mod: int) -> bool:
        across, down = _NUDGE_DIRECTIONS[key]
        step = NUDGE_STEP_LARGE if mod_shift(mod) else NUDGE_STEP
        return controls.placement.nudge(across * step, down * step)

    if not nudge(event.key, event.mod):
        return False
    controls.arm_key_repeat(event.key, event.mod, on_repeat=nudge)
    return True


def _region_keydown(event: pygame.event.Event, runtime: LiveVisualizerRuntime) -> bool | None:
    """Navigator, inspector, and timeline own arrows, Enter, Esc, and PageUp/PageDown.

    Preview takes only Esc here, back to the navigator. Its arrows, which move
    a box, are ``_handle_preview_nudge``.

    Timeline returns None so ``key_handler_for_runtime`` runs timeline controls.
    None means the key is unowned and should fall through.
    """
    if event.key not in _REGION_KEYS:
        return None
    if runtime.menu_bar.focused:
        return None
    if _strip_has_scope(runtime):
        return None
    region = runtime.controls.shell_focus.region
    if region is ShellRegion.NAVIGATOR:
        if runtime.controls.navigator.handle_keydown(event):
            return True
        return None
    if region is ShellRegion.INSPECTOR:
        if runtime.controls.inspector.handle_keydown(event):
            return True
        return None
    if region is ShellRegion.PREVIEW and event.key == pygame.K_ESCAPE:
        runtime.controls.set_shell_region(escape_region(region))
        return True
    return None


def _handle_shell_hotkey(
    event: pygame.event.Event, runtime: LiveVisualizerRuntime
) -> bool:
    """Letter, Delete, and Backspace for the navigator or inspector."""
    if not _shell_columns_focused(runtime):
        return False
    if _curation_shell(runtime) and (
        event.key in _CURATION_SHELL_SUPPRESSED or delete_key_pressed(event)
    ):
        return True
    controls = runtime.controls
    region = controls.shell_focus.region
    if region is ShellRegion.INSPECTOR:
        return controls.inspector.handle_hotkey(event)
    if region is ShellRegion.NAVIGATOR:
        return controls.navigator.handle_hotkey(event)
    return False


def _shell_columns_focused(runtime: LiveVisualizerRuntime) -> bool:
    """Navigator or inspector has the shell, not the menu, help, or the strip."""
    if runtime.menu_bar.focused:
        return False
    if _strip_has_scope(runtime):
        return False
    return runtime.controls.shell_focus.region in (
        ShellRegion.NAVIGATOR,
        ShellRegion.INSPECTOR,
    )


def _curation_shell(runtime: LiveVisualizerRuntime) -> bool:
    return is_preset_curation_mode(
        runtime.seed.session.settings.editor_mode
    ) and _shell_columns_focused(runtime)


def _dismiss_timed_notification(
    event: pygame.event.Event, runtime: LiveVisualizerRuntime
) -> bool:
    """Plain Enter and keypad Enter clear the timed toast."""
    if event.key not in (pygame.K_RETURN, pygame.K_KP_ENTER):
        return False
    if mod_ctrl(event.mod) or mod_shift(event.mod) or mod_alt(event.mod):
        return False
    if runtime.controls.notification_active().message is None:
        return False
    runtime.controls.dismiss_notification()
    return True


def is_context_menu_key(event: pygame.event.Event) -> bool:
    """Shift+F10 or the Menu key: open the focused item's context menu."""
    if event.key == pygame.K_MENU:
        return True
    return event.key == pygame.K_F10 and mod_shift(event.mod)


def _open_focus_context_menu(
    event: pygame.event.Event, runtime: LiveVisualizerRuntime
) -> bool:
    if not is_context_menu_key(event):
        return False
    if runtime.shell_host is None:
        return False
    runtime.shell_host.open_focus_context_menu()
    return True


def _play_fullscreen_keydown(
    event: pygame.event.Event, runtime: LiveVisualizerRuntime
) -> bool:
    """Keys while Play full screen shows only the visualiser.

    Esc and Ctrl+F leave, Space plays or pauses, the seek keys seek, and
    Ctrl+Q quits. An open right-click menu takes every key but Ctrl+Q first.
    Every other key does nothing. Returns False to quit now.
    """
    window = runtime.controls.window
    if event.key == pygame.K_ESCAPE or (
        event.key == pygame.K_f and mod_ctrl(event.mod)
    ):
        window.request_play_fullscreen(False)
        return True
    if event.key == pygame.K_SPACE:
        timeline_controls = runtime.timeline_controls
        if timeline_controls is not None:
            timeline_controls.toggle_transport()
        else:
            runtime.controls.transport.toggle_pause()
        return True
    if _try_handle_global_seek(event, runtime):
        return True
    if event.key == pygame.K_q and mod_ctrl(event.mod):
        shortcut_result = _run_command_shortcut(event, runtime)
        return shortcut_result is not False
    return True


def _toggle_help_over_modal(
    event: pygame.event.Event, runtime: LiveVisualizerRuntime
) -> bool:
    """H shows or hides help over an open dialog, unless its field takes text."""
    if event.key != pygame.K_h or runtime.modal_host.typing_text:
        return False
    command = command_for_shortcut(event.key, event.mod)
    if command is None or command.id != HELP_OVERLAY_ID:
        return False
    command.run(runtime.controls)
    return True


def _popover_keydown(
    event: pygame.event.Event, runtime: LiveVisualizerRuntime
) -> bool:
    """Keys while a context menu or the placement grid is open.

    Save and Quit act on the whole project or app, not on what the popover is
    about, so they go on to the editor. Save leaves the popover open, and Quit
    closes it so the unsaved prompt does not open under it.
    """
    controls = runtime.controls
    menu, grid = controls.context_menu, controls.placement_grid
    if not (menu.is_open or grid.is_open):
        return False
    command = command_for_shortcut(
        event.key, event.mod, menus_for_session(runtime.seed.session)
    )
    if command is not None and command.id == SAVE_ID:
        return False
    if command is not None and command.id == QUIT_ID:
        menu.close()
        grid.close()
        return False
    return menu.handle_keydown(event) or grid.handle_keydown(event)


def dispatch_keydown(event: pygame.event.Event, runtime: LiveVisualizerRuntime) -> bool:
    """Handle a key-down event. Return False when the app should quit."""
    if event.type != pygame.KEYDOWN:
        return True

    if runtime.modal_host.active:
        runtime.menu_bar.cancel_alt_tap()
        if _toggle_help_over_modal(event, runtime):
            return True
        return runtime.controls.handle_modal_keydown(event)

    if _popover_keydown(event, runtime):
        runtime.menu_bar.cancel_alt_tap()
        return True

    if runtime.controls.window.play_fullscreen:
        runtime.menu_bar.cancel_alt_tap()
        return _play_fullscreen_keydown(event, runtime)

    if runtime.controls.inline_edit.handle_keydown(event):
        runtime.menu_bar.cancel_alt_tap()
        return True

    # The browser covers the navigator and inspector, so their Shift+F10
    # menus wait until it closes.
    if runtime.controls.preset_browser.handle_keydown(event):
        runtime.menu_bar.cancel_alt_tap()
        return True

    if event.key == pygame.K_ESCAPE and (
        runtime.controls.song_markers.drag_index is not None
    ):
        # Selecting the marker put focus on its inspector row, so Esc would
        # not reach the strip.
        runtime.controls.song_markers.cancel_drag()
        return True

    if event.key == pygame.K_ESCAPE and runtime.controls.placement.dragging:
        runtime.controls.placement.cancel_drag()
        return True

    if _open_focus_context_menu(event, runtime):
        runtime.menu_bar.cancel_alt_tap()
        return True

    if runtime.controls.project_switch.active:
        runtime.menu_bar.cancel_alt_tap()
        return runtime.controls.project_switch.handle_keydown(event)

    if (
        not _curation_shell(runtime)
        and runtime.controls.handle_move_mode_keydown(event)
    ):
        return True

    if _handle_region_cycle(event, runtime):
        return True

    menu_result = _handle_menu_bar_keydown(event, runtime)
    if menu_result is not None:
        return menu_result

    if _handle_take_keydown(event, runtime):
        return True

    shortcut_result = _run_command_shortcut(event, runtime)
    if shortcut_result is not None:
        return shortcut_result

    if _handle_ctrl_section_nav(event, runtime):
        return True

    if _handle_preview_nudge(event, runtime):
        return True

    global_result = _handle_global_keydown(event, runtime)
    if global_result is not None:
        return global_result

    if _dismiss_timed_notification(event, runtime):
        return True

    region_result = _region_keydown(event, runtime)
    if region_result is not None:
        return region_result

    if _handle_shell_hotkey(event, runtime):
        return True

    key_handler = key_handler_for_runtime(runtime, event.key)
    return key_handler.handle_keydown(event)


def dispatch_keyup(event: pygame.event.Event, runtime: LiveVisualizerRuntime) -> None:
    if event.type != pygame.KEYUP:
        return
    if runtime.controls.inline_edit.handle_keyup(event):
        return
    runtime.controls.preset_browser.handle_keyup(event)
    if runtime.modal_host.active:
        runtime.menu_bar.cancel_alt_tap()
    elif runtime.controls.project_switch.active:
        runtime.menu_bar.cancel_alt_tap()
        runtime.controls.project_switch.handle_keyup(event)
        return
    elif _is_alt_key(event.key):
        runtime.menu_bar.complete_alt_tap()
        return
    if runtime.modal_host.handle_keyup(event):
        return
    key_handler = key_handler_for_runtime(runtime, event.key)
    key_handler.handle_keyup(event)


def dispatch_window_event(event: pygame.event.Event, runtime: LiveVisualizerRuntime) -> None:
    """Clear a pending Alt tap when the window loses focus."""
    if event.type == pygame.WINDOWFOCUSLOST:
        runtime.menu_bar.cancel_alt_tap()
        return
    if event.type == pygame.ACTIVEEVENT and not getattr(event, "gain", True):
        runtime.menu_bar.cancel_alt_tap()
