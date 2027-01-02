"""Menu command registry for the live editor.

Static rows match the menu taxonomy. Settings and Project menus open their
pages in the inspector. Layer-focus commands are shortcut-only: they are
not menu rows. Layer focus is built from a z-order of ``(slot, stem_label)``
pairs so stem names stay with the project.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, replace
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Literal

import pygame

from cleave.config_schema.editor import (
    DEFAULT_NAVIGATOR_SECTIONS,
    DEFAULT_SHOW_FPS,
    NAVIGATOR_SECTIONS,
    NAVIGATOR_SECTIONS_LABELS,
    NavigatorSections,
    EDITOR_PREVIEW_QUALITIES,
    EDITOR_PREVIEW_QUALITY_LABELS,
    EditorPreviewQuality,
)
from cleave.config_schema.layers import MAX_LAYER_COUNT
from cleave.layer_names import visualizer_tag
from cleave.layer_order import text_layer_id_of
from cleave.viz.config_pages import CONFIG_PAGES, ConfigPage
from cleave.viz.context_menu import ContextMenuItem
from cleave.viz.editor_mode_controls import is_preset_curation_mode
from cleave.viz.key_repeat import mod_alt, mod_ctrl, mod_shift, number_row_key
from cleave.viz.navigator import (
    layer_node_id,
    layer_slot_of,
    text_key_of,
    timeline_row_slot_of,
)
from cleave.viz.row_fill_controls import (
    RowFillState,
    follow_label,
    whole_song_label,
)
from cleave.viz.shell_focus import ShellRegion
from cleave.viz.strip_rows import row_locked
from cleave.viz.text_items import selected_text_clips
from cleave.viz.text_layer_controls import can_hold_text
from cleave.viz.take_waits import (
    CHANGE_PRESETS,
    DELETE_LAYERS,
    EDIT_CLIPS,
    FILL_ROWS,
    wait_text,
    waits_for_take,
)
from cleave.viz.theme import palette
from cleave.viz.clip_presets import (
    clips_lock_reason,
    row_lock_reason,
    text_clips_lock_reason,
)

if TYPE_CHECKING:
    from cleave.viz.controls import TuningControls
    from cleave.viz.preset_clipboard import PresetEditTarget

CommandKind = Literal["command", "jump", "check"]
LabelRole = tuple[int, int, int]

HELP_OVERLAY_ID = "help.overlay"
SAVE_ID = "file.save"
QUIT_ID = "file.quit"

_RESOLVED_SHORTCUT_IDS = frozenset(
    {
        "file.new",
        "file.open",
        SAVE_ID,
        QUIT_ID,
        "project.render",
        HELP_OVERLAY_ID,
        "view.fullscreen_editor",
        "view.play_fullscreen",
        "view.timeline_strip",
        "page.settings.ui",
        "layers.add",
        "edit.undo",
        "edit.redo",
        "view.page_back",
        "view.page_forward",
    }
)


# Clipboard shortcuts act on presets in the inspector and on clips on the strip.
_CLIPBOARD_IDS = frozenset(
    {"edit.cut", "edit.copy", "edit.paste", "edit.paste_after", "edit.duplicate"}
)
# Shortcuts that act only on the strip, so they resolve only while it has scope.
_STRIP_SHORTCUT_IDS = frozenset({"edit.select_all"})


@dataclass(frozen=True)
class CommandContext:
    """Snapshot ``enabled``, ``checked``, and ``label_role`` read."""

    editor_mode: str = "visualizer"
    solo_slot: str | None = None
    config_dirty: bool = False
    render_busy: bool = False
    # A project backup is being written.
    project_backup_busy: bool = False
    # Help > Check for updates is waiting for GitHub.
    update_check_busy: bool = False
    # A check for new presets or a screening is running.
    preset_jobs_busy: bool = False
    selected_slot: str | None = None
    can_remove_layer: bool = False
    selected_layer_locked: bool = False
    timeline_scope: bool = False
    timeline_recording: bool = False
    timeline_locked: bool = False
    # Why Delete visualizer, or Delete text layer, is refused on the page's layer:
    # its lock. None while that is off.
    layer_delete_lock: str | None = None
    text_delete_lock: str | None = None
    # Which lock, the timeline's or the text's own, holds the page's clips.
    text_clips_lock: str | None = None
    # Its pages edit several selected clips.
    several_text_clips: bool = False
    # Hold text on screen, and whether any text layer is on for it to hold.
    hold_text: bool = False
    can_hold_text: bool = False
    can_undo: bool = False
    can_redo: bool = False
    # The section the top Undo / Redo entry edits is locked.
    undo_locked: bool = False
    redo_locked: bool = False
    # The focused preset list entry or Milkdrop Preset row, for the clipboard.
    preset_target: PresetEditTarget | None = None
    # Why Paste cannot run, or None when the clipboard holds a preset.
    preset_paste_hint: str | None = "Nothing copied"
    # The preset browser is open on a preset.
    browser_preset_selected: bool = False
    # The focused strip row while the strip has the keys: Cut, Copy, Paste,
    # and Duplicate act on clips there instead of on presets.
    clip_row: str | None = None
    # Whether a take or a lock holds its clips: the timeline's or its own.
    clip_locked: bool = False
    # The lock is that row's own, a layer's or a text's.
    clip_layer_locked: bool = False
    # What fills the layer row whose page is open, or None on any other page.
    row_fill: RowFillState | None = None
    # That row's layer is locked.
    row_layer_locked: bool = False
    # Selected clips those act on (the selection, when it touches the row).
    clip_targets: int = 0
    # Why Paste cannot put clips there, or None when it can.
    clip_paste_hint: str | None = "No clips copied"
    help_visible: bool = False
    fullscreen: bool = False
    # Pages the history's Back and Forward would show, None where there is none.
    page_back_id: str | None = None
    page_forward_id: str | None = None
    # An open project and stem split (PyTorch, Demucs) installed.
    can_reseparate: bool = False
    # The project has stems, not only the full mix.
    separated: bool = True
    preview_quality: EditorPreviewQuality = "full-quality"
    show_fps: bool = DEFAULT_SHOW_FPS
    timeline_strip_shown: bool = False
    # A latency calibration has the preview and has closed the strip.
    calibrating: bool = False
    navigator_sections: NavigatorSections = DEFAULT_NAVIGATOR_SECTIONS


def _disabled(_ctx: CommandContext) -> bool:
    return False


def _enabled(_ctx: CommandContext) -> bool:
    return True


def _noop(_controls: TuningControls) -> None:
    return None


@dataclass(frozen=True)
class Command:
    id: str
    label: str
    kind: CommandKind
    shortcut: str | None = None
    enabled: Callable[[CommandContext], bool] = _enabled
    run: Callable[[TuningControls], None] = _noop
    checked: Callable[[CommandContext], bool] | None = None
    label_role: Callable[[CommandContext], LabelRole] | None = None
    locked: Callable[[CommandContext], bool] = _disabled
    # For a button whose words follow what it would do now.
    live_label: Callable[[CommandContext], str] | None = None
    # What a take keeps waiting, as ``take_waits`` words it (``_waits``).
    waits: str | None = None
    # What its button on a page runs, when that is not ``run``.
    run_on_page: Callable[[TuningControls], None] | None = None

    # Which layer's lock refuses it, or None. Running it says the same.
    lock_reason: Callable[[CommandContext], str | None] | None = None

    def refusal(self, ctx: CommandContext) -> str | None:
        """Why a take, or a layer's lock, keeps this from working, or None."""
        locked = None if self.lock_reason is None else self.lock_reason(ctx)
        return self.wait_reason(ctx) or locked

    def wait_reason(self, ctx: CommandContext) -> str | None:
        """Why a take keeps this waiting, or None. Running it says the same."""
        if self.waits is None or not ctx.timeline_recording:
            return None
        return wait_text(self.waits)

    def label_in(self, ctx: CommandContext) -> str:
        return self.label if self.live_label is None else self.live_label(ctx)


class MenuSeparator:
    """Visual break between menu items."""


SEPARATOR = MenuSeparator()


@dataclass(frozen=True)
class MenuSubmenu:
    """A menu row that opens its commands in a list beside it."""

    id: str
    label: str
    items: tuple[Command, ...]


MenuItem = Command | MenuSeparator | MenuSubmenu


@dataclass(frozen=True)
class Menu:
    label: str
    items: tuple[MenuItem, ...]
    # Index in ``label`` of the Alt+letter mnemonic, underlined in the bar.
    mnemonic_at: int = 0


def command_context(controls: TuningControls) -> CommandContext:
    """Read the fields menu predicates need from tuning controls."""
    session = controls.session
    selected_slot = layer_slot_of(controls.shell_focus.selected_id)
    text_key = text_key_of(controls.shell_focus.selected_id)
    lifecycle = controls.layer_lifecycle
    timeline = session.timeline
    timeline_scope = (
        controls.shell_focus.region is ShellRegion.TIMELINE
        or bool(timeline.recording)
    )
    page_back_id, page_forward_id = controls.navigator.history_targets()
    clip_row = controls.strip_clip_row()
    filled_slot = timeline_row_slot_of(controls.shell_focus.selected_id)
    if filled_slot not in session.layers:
        filled_slot = None
    return CommandContext(
        editor_mode=session.settings.editor_mode,
        solo_slot=session.solo_slot,
        config_dirty=bool(controls.config_dirty),
        render_busy=bool(controls.project_render.busy),
        project_backup_busy=bool(controls.project_backup.busy),
        # Command fakes without an update notice read as idle.
        update_check_busy=bool(
            getattr(getattr(controls, "updates", None), "checking", False)
        ),
        preset_jobs_busy=bool(getattr(controls, "preset_jobs_busy", False)),
        selected_slot=selected_slot,
        can_remove_layer=lifecycle.can_remove(),
        selected_layer_locked=(
            selected_slot is not None
            and selected_slot in session.layers
            and bool(session.layers[selected_slot].locked)
        ),
        timeline_scope=timeline_scope,
        timeline_recording=bool(timeline.recording),
        timeline_locked=bool(timeline.locked),
        layer_delete_lock=(
            None
            if selected_slot is None
            else row_lock_reason(session, selected_slot, "delete it")
        ),
        text_delete_lock=(
            None if text_key is None else row_lock_reason(session, text_key, "delete it")
        ),
        text_clips_lock=(
            None if text_key is None else text_clips_lock_reason(session, (text_key,))
        ),
        several_text_clips=(
            text_key is not None and len(selected_text_clips(session, text_key)) > 1
        ),
        hold_text=session.hold_text,
        can_hold_text=can_hold_text(session),
        can_undo=controls.edit_history.can_undo,
        can_redo=controls.edit_history.can_redo,
        undo_locked=controls.edit_history.undo_locked,
        redo_locked=controls.edit_history.redo_locked,
        preset_target=controls.preset_edit_target(),
        preset_paste_hint=controls.preset_clipboard.paste_hint(),
        browser_preset_selected=_browser_preset(controls) is not None,
        clip_row=clip_row,
        clip_locked=clip_row is not None
        and not controls.clip_editor_for(clip_row).row_allowed(clip_row),
        clip_layer_locked=row_locked(session, clip_row),
        row_fill=None if filled_slot is None else controls.row_fill.state(filled_slot),
        row_layer_locked=filled_slot is not None
        and bool(session.layers[filled_slot].locked),
        clip_targets=(
            0
            if clip_row is None
            else len(controls.clip_editor_for(clip_row).targets(clip_row))
        ),
        clip_paste_hint=controls.clip_clipboard.paste_hint(clip_row),
        help_visible=bool(session.help_visible),
        # Command fakes without window controls read as windowed.
        fullscreen=bool(getattr(getattr(controls, "window", None), "fullscreen", False)),
        page_back_id=page_back_id,
        page_forward_id=page_forward_id,
        can_reseparate=(
            getattr(controls, "project_dir", None) is not None
            and stem_split_installed()
        ),
        # Command fakes without stems read as separated.
        separated=len(getattr(controls.session, "stem_sources", ())) != 1,
        preview_quality=controls.cfg.editor.preview_quality,
        show_fps=controls.cfg.editor.show_fps,
        timeline_strip_shown=bool(timeline.panel_open),
        # Command fakes without calibrations read as idle.
        calibrating=bool(getattr(controls, "calibrating", False)),
        navigator_sections=controls.cfg.editor.navigator_sections,
    )


@cache
def stem_split_installed() -> bool:
    """True when PyTorch is importable. Checks without importing it."""
    from importlib.util import find_spec

    return find_spec("torch") is not None


def command_menu_item(
    command: Command,
    controls: TuningControls,
    *,
    item_id: str | None = None,
    label: str | None = None,
    enabled: bool = True,
    disabled_hint: str | None = None,
) -> ContextMenuItem:
    """Context menu row for *command*: its label, shortcut, enabled state, and check.

    *enabled* False also disables it, for a reason the command does not know.
    *disabled_hint* says why when the row is disabled, unless a take or a
    layer's lock is why.
    """
    ctx = command_context(controls)
    live = enabled and bool(command.enabled(ctx))
    return ContextMenuItem(
        id=item_id or command.id,
        label=label or command.label_in(ctx),
        run=lambda: command.run(controls),
        enabled=live,
        checked=None if command.checked is None else bool(command.checked(ctx)),
        shortcut=command.shortcut,
        hint=None if live else command.refusal(ctx) or disabled_hint,
    )


def _when_enabled(
    enabled: Callable[[CommandContext], bool],
    action: Callable[[TuningControls], None],
) -> Callable[[TuningControls], None]:
    def run(controls: TuningControls) -> None:
        if not enabled(command_context(controls)):
            return
        action(controls)

    return run


def _waits(verb: str, command: Command) -> Command:
    """*command*, greyed out during a take, when running it says to stop first."""

    def run(controls: TuningControls) -> None:
        if not waits_for_take(controls.session, verb, controls.show_notification):
            command.run(controls)

    return replace(
        command,
        enabled=lambda ctx: not ctx.timeline_recording and command.enabled(ctx),
        run=run,
        waits=verb,
    )


def _stops_take(
    action: Callable[[TuningControls], None],
) -> Callable[[TuningControls], None]:
    """*action*, after a running take is stopped and kept."""

    def run(controls: TuningControls) -> None:
        controls.stop_take()
        action(controls)

    return run


def _project_switch_enabled(ctx: CommandContext) -> bool:
    return not is_preset_curation_mode(ctx.editor_mode) and not ctx.render_busy


def _run_new(controls: TuningControls) -> None:
    controls.project_switch.prompt_new()


def _run_open(controls: TuningControls) -> None:
    controls.project_switch.prompt_open()


def _reseparate_enabled(ctx: CommandContext) -> bool:
    return ctx.can_reseparate and _project_switch_enabled(ctx)


def _run_reseparate(controls: TuningControls) -> None:
    from cleave.stems import project_stem_count
    from cleave.viz.stem_count_prompt import prompt_split

    project_dir = controls.project_dir
    if project_dir is None or controls.modal_host.active:
        return
    prompt_split(
        controls.modal_host,
        lambda count: controls.project_switch.request_reseparate(project_dir, count),
        current=project_stem_count(project_dir),
    )


def _save_enabled(ctx: CommandContext) -> bool:
    return not is_preset_curation_mode(ctx.editor_mode) and ctx.solo_slot is None


def _save_label_role(ctx: CommandContext) -> LabelRole:
    if ctx.config_dirty:
        return palette().config_dirty
    return palette().value


def _render_enabled(ctx: CommandContext) -> bool:
    return not is_preset_curation_mode(ctx.editor_mode) and not ctx.render_busy


def _run_save(controls: TuningControls) -> None:
    controls.prompt_save_config()


def _run_quit(controls: TuningControls) -> None:
    controls.request_quit()


def _run_render(controls: TuningControls) -> None:
    controls.project_render.prompt()


def _project_backup_enabled(ctx: CommandContext) -> bool:
    return _project_switch_enabled(ctx) and not ctx.project_backup_busy


def _run_project_backup(controls: TuningControls) -> None:
    controls.project_backup.prompt_back_up()


def _run_project_restore(controls: TuningControls) -> None:
    controls.project_backup.prompt_restore()


def _curation_checked(ctx: CommandContext) -> bool:
    return is_preset_curation_mode(ctx.editor_mode)


def _run_curation(controls: TuningControls) -> None:
    controls.editor_mode.toggle_editor_mode()


def _run_back_to_editor(controls: TuningControls) -> None:
    controls.editor_mode.request_exit_to_visualizer()


def _run_measure_latency(controls: TuningControls) -> None:
    controls.av_sync.prompt_start()


def _run_calibrate_tap_timing(controls: TuningControls) -> None:
    controls.tap_sync.prompt_start()


def _run_check_new_presets(controls: TuningControls) -> None:
    controls.new_presets.prompt()


def _preset_jobs_idle(ctx: CommandContext) -> bool:
    return not ctx.preset_jobs_busy


def _run_screen_presets(controls: TuningControls) -> None:
    controls.preset_screening.prompt()


RESET_SCREENING_TITLE = "Reset screening settings?"
RESET_SCREENING_LABEL = "Reset"
RESET_SCREENING_BODY = (
    "Puts the Too dark, Whiteout, and Faded settings back to their defaults. "
    "The as-you-go switches stay as they are. Run Screen presets again "
    "to apply them to presets screened before."
)
RESET_SCREENING_DONE = "Screening settings reset to their defaults"
RESET_SCREENING_ALREADY = "Screening settings are already at their defaults"


def _run_reset_screening(controls: TuningControls) -> None:
    settings = controls.settings
    if settings.screening_dials_at_defaults():
        controls.show_notification(RESET_SCREENING_ALREADY)
        return

    def reset() -> None:
        settings.reset_screening_dials()
        controls.show_notification(RESET_SCREENING_DONE)

    controls.modal_host.prompt_confirm(
        RESET_SCREENING_TITLE,
        RESET_SCREENING_LABEL,
        reset,
        body=RESET_SCREENING_BODY,
    )


def _run_manage_tags(controls: TuningControls) -> None:
    controls.tag_manager.prompt()


def _run_back_up_curation(controls: TuningControls) -> None:
    controls.curation_backup.prompt_back_up()


def _run_restore_curation(controls: TuningControls) -> None:
    controls.curation_backup.prompt_restore()


def _run_reset_favourites(controls: TuningControls) -> None:
    controls.favourites_reset.prompt()


def _run_reset_blacklists(controls: TuningControls) -> None:
    controls.blacklist_reset.prompt()


def _run_import_blacklists(controls: TuningControls) -> None:
    controls.default_blacklists.prompt()


def _run_import_favourites(controls: TuningControls) -> None:
    controls.shipped_favourites.prompt()


def _run_download_packages(controls: TuningControls) -> None:
    controls.prompt_download_packages()


def _run_download_preset_packs(controls: TuningControls) -> None:
    controls.prompt_download_preset_packs()


def _run_open_crash_log_folder(controls: TuningControls) -> None:
    from cleave.crash_log import open_crash_log_folder

    try:
        open_crash_log_folder(controls.cfg.user_config_path)
    except OSError as exc:
        controls.show_notification(f"Could not open the crash log folder: {exc}")


FRESH_INSTALL_TITLE = "Reset to fresh install"
FRESH_INSTALL_LABEL = "Reset"
FRESH_INSTALL_BODY = (
    "The next time Cleave starts, its settings return to a new install's. "
    "Projects, presets, and curation are kept. Your settings file is "
    "backed up first."
)
FRESH_INSTALL_PENDING_TITLE = "Fresh install reset pending"
FRESH_INSTALL_PENDING_LABEL = "Cancel reset"
FRESH_INSTALL_PENDING_BODY = (
    "Cleave resets its settings the next time it starts. Cancel the reset "
    "to keep them."
)


def _run_reset_fresh_install(controls: TuningControls) -> None:
    import yaml

    from cleave.paths import backups_dir
    from cleave.user_config import (
        cancel_fresh_install,
        fresh_install_pending,
        request_fresh_install,
    )

    path = controls.cfg.user_config_path

    if fresh_install_pending(path):

        def cancel() -> None:
            try:
                cancel_fresh_install(path)
            except (OSError, ValueError, yaml.YAMLError) as exc:
                controls.show_notification(f"Could not cancel the reset: {exc}")
                return
            controls.show_notification("Fresh install reset cancelled")

        controls.modal_host.prompt_confirm(
            FRESH_INSTALL_PENDING_TITLE,
            FRESH_INSTALL_PENDING_LABEL,
            cancel,
            body=FRESH_INSTALL_PENDING_BODY,
        )
        return

    def reset() -> None:
        try:
            backup = request_fresh_install(backups_dir(), path)
        except (OSError, ValueError, yaml.YAMLError) as exc:
            controls.show_notification(f"Could not reset to a fresh install: {exc}")
            return
        message = "Settings reset to a fresh install on the next start"
        if backup is not None:
            message += f". Previous settings saved as {backup}"
        controls.show_notification(message)

    controls.modal_host.prompt_confirm(
        FRESH_INSTALL_TITLE,
        FRESH_INSTALL_LABEL,
        reset,
        body=FRESH_INSTALL_BODY,
        destructive=True,
    )


def _run_open_themes_folder(controls: TuningControls) -> None:
    controls.theme_files.open_folder()


def _run_reload_themes(controls: TuningControls) -> None:
    controls.theme_files.reload()


def _run_about(controls: TuningControls) -> None:
    controls.prompt_about()


def _run_user_guide(controls: TuningControls) -> None:
    controls.user_guide.prompt()


def _run_check_for_updates(controls: TuningControls) -> None:
    controls.updates.check_now()


def _check_for_updates_enabled(ctx: CommandContext) -> bool:
    return not ctx.update_check_busy


def _help_checked(ctx: CommandContext) -> bool:
    return ctx.help_visible


def _fullscreen_checked(ctx: CommandContext) -> bool:
    return ctx.fullscreen


def _layers_editable(ctx: CommandContext) -> bool:
    return not is_preset_curation_mode(ctx.editor_mode)


def _delete_enabled(ctx: CommandContext) -> bool:
    return (
        ctx.selected_slot is not None
        and ctx.can_remove_layer
        and ctx.layer_delete_lock is None
        and not is_preset_curation_mode(ctx.editor_mode)
    )


def _delete_lock(ctx: CommandContext) -> str | None:
    return None if is_preset_curation_mode(ctx.editor_mode) else ctx.layer_delete_lock


def _delete_runs(ctx: CommandContext) -> bool:
    """On a locked layer it runs too: it says why."""
    return _delete_lock(ctx) is not None or _delete_enabled(ctx)


def _layer_unlocked(ctx: CommandContext) -> bool:
    return ctx.selected_slot is not None and not ctx.selected_layer_locked


def _layer_locked(ctx: CommandContext) -> bool:
    return ctx.selected_layer_locked


def _timeline_locked(ctx: CommandContext) -> bool:
    return ctx.timeline_locked


def _text_shown(ctx: CommandContext) -> bool:
    """Preset curation has no text. A locked layer's commands run, to say why."""
    return not is_preset_curation_mode(ctx.editor_mode)


def _text_delete_enabled(ctx: CommandContext) -> bool:
    return _text_shown(ctx) and ctx.text_delete_lock is None


def _text_clips_enabled(ctx: CommandContext) -> bool:
    return _text_shown(ctx) and ctx.text_clips_lock is None


def _run_delete_text_layer(controls: TuningControls) -> None:
    item = text_key_of(controls.shell_focus.selected_id)
    controls.text_layers.prompt_delete(text_layer_id_of(item) or "")


def _run_add_text_clip(controls: TuningControls) -> None:
    controls.add_text_clip(text_key_of(controls.shell_focus.selected_id) or "")


def _run_fill_text_clip(controls: TuningControls) -> None:
    item = text_key_of(controls.shell_focus.selected_id)
    controls.text_layers.prompt_fill(text_layer_id_of(item) or "")


def _run_delete_text_clip(controls: TuningControls) -> None:
    controls.delete_text_clip(text_key_of(controls.shell_focus.selected_id) or "")


def _selected_slot(controls: TuningControls) -> str:
    return command_context(controls).selected_slot


def _run_populate_presets(controls: TuningControls) -> None:
    controls.preset_list.prompt_populate(_selected_slot(controls))


def _randomize_enabled(ctx: CommandContext) -> bool:
    return not is_preset_curation_mode(ctx.editor_mode)


def _run_randomize_presets(controls: TuningControls) -> None:
    """Open Randomize presets on the selected layer, or on every layer when
    no layer is selected (the Layers page)."""
    controls.preset_randomize.prompt(command_context(controls).selected_slot)


def _run_resume_switching(controls: TuningControls) -> None:
    controls.preset_list.resume(_selected_slot(controls))


def _run_add(controls: TuningControls) -> None:
    if controls.preset_browser.active:
        # It covers the navigator, where the menu opens.
        controls.show_notification("Close the preset browser to add a layer")
        return
    controls.add_layer_menu.open_from_row(keyboard=True)


def _run_add_on_page(controls: TuningControls) -> None:
    controls.add_layer_menu.open_from_page()


def _run_delete(controls: TuningControls) -> None:
    slot = command_context(controls).selected_slot
    if slot is None:
        return
    controls.layer_lifecycle.prompt_delete(slot)


def _timeline_actions_enabled(ctx: CommandContext) -> bool:
    return (
        not is_preset_curation_mode(ctx.editor_mode) and not ctx.timeline_locked
    )


def _run_generate(controls: TuningControls) -> None:
    controls.prompt_generate_timeline()


def _run_fill_all_rows(controls: TuningControls) -> None:
    controls.prompt_fill_all_rows()


def _row_fill_enabled(ctx: CommandContext) -> bool:
    return ctx.row_fill is not None and ctx.row_fill.refusal is None


def _clear_row_enabled(ctx: CommandContext) -> bool:
    return _row_fill_enabled(ctx) and ctx.row_fill.has_clips


def _row_fill_locked(ctx: CommandContext) -> bool:
    return ctx.timeline_locked or ctx.row_layer_locked


def _strip_row_slot(controls: TuningControls) -> str:
    return timeline_row_slot_of(controls.shell_focus.selected_id) or ""


def _run_row_follow(controls: TuningControls) -> None:
    controls.row_fill.toggle_follow(_strip_row_slot(controls))


def _run_row_whole_song(controls: TuningControls) -> None:
    controls.row_fill.prompt_whole_song(_strip_row_slot(controls))


def _run_row_clear(controls: TuningControls) -> None:
    controls.row_fill.prompt_clear(_strip_row_slot(controls))


def _run_snap_clips(controls: TuningControls) -> None:
    controls.prompt_snap_clips()


def _run_snap_to_markers(controls: TuningControls) -> None:
    controls.prompt_snap_clips_to_song_markers()


def _run_snap_song_markers(controls: TuningControls) -> None:
    controls.prompt_snap_song_markers()


def _run_set_visualizer_cuts(controls: TuningControls) -> None:
    controls.prompt_set_visualizer_cuts()


def _undo_runs(ctx: CommandContext) -> bool:
    """A locked step runs too: it names the lock instead of undoing."""
    return ctx.can_undo and not is_preset_curation_mode(ctx.editor_mode)


def _undo_enabled(ctx: CommandContext) -> bool:
    return _undo_runs(ctx) and not ctx.undo_locked


def _redo_runs(ctx: CommandContext) -> bool:
    """As ``_undo_runs``, for Redo."""
    return ctx.can_redo and not is_preset_curation_mode(ctx.editor_mode)


def _redo_enabled(ctx: CommandContext) -> bool:
    return _redo_runs(ctx) and not ctx.redo_locked


def _browser_preset(controls: TuningControls) -> Path | None:
    browser = controls.preset_browser.browser
    return browser.selected_preset() if browser is not None else None


def _list_target(ctx: CommandContext) -> PresetEditTarget | None:
    """The focused preset list entry when it can be edited."""
    target = ctx.preset_target
    if target is None or target.index is None or target.locked:
        return None
    if ctx.timeline_recording:
        return None
    if is_preset_curation_mode(ctx.editor_mode):
        return None
    return target


def _cut_enabled(ctx: CommandContext) -> bool:
    if ctx.clip_row is not None:
        return ctx.clip_targets > 0 and not ctx.clip_locked
    return _list_target(ctx) is not None


def _copy_enabled(ctx: CommandContext) -> bool:
    if ctx.clip_row is not None:
        return ctx.clip_targets > 0
    return ctx.browser_preset_selected or ctx.preset_target is not None


def _paste_enabled(ctx: CommandContext) -> bool:
    if ctx.clip_row is not None:
        return ctx.clip_paste_hint is None and not ctx.clip_locked
    if ctx.preset_paste_hint is not None:
        return False
    target = ctx.preset_target
    if target is not None and target.index is None:
        return not target.locked
    return _list_target(ctx) is not None


def _cut_runs(ctx: CommandContext) -> bool:
    """On a locked layer's row the keys run too: they say why."""
    return ctx.clip_layer_locked or _cut_enabled(ctx)


def _paste_runs(ctx: CommandContext) -> bool:
    """As ``_cut_runs``, for Paste."""
    return ctx.clip_layer_locked or _paste_enabled(ctx)


def _edit_waits(controls: TuningControls) -> bool:
    """Whether a take keeps a clipboard edit waiting: one to clips while the
    strip has the keys, else one to a preset list. Says so when it does."""
    if controls.shell_focus.region is ShellRegion.TIMELINE:
        verb = EDIT_CLIPS
    else:
        target = controls.preset_edit_target()
        if target is None or target.index is None:
            return False
        verb = CHANGE_PRESETS
    return waits_for_take(controls.session, verb, controls.show_notification)


def _edit_unless_waiting(
    enabled: Callable[[CommandContext], bool],
    action: Callable[[TuningControls], None],
) -> Callable[[TuningControls], None]:
    run = _when_enabled(enabled, action)

    def run_unless_waiting(controls: TuningControls) -> None:
        if not (controls.session.timeline.recording and _edit_waits(controls)):
            run(controls)

    return run_unless_waiting


def _refuse_locked_row(controls: TuningControls) -> bool:
    """Say why and return True when the focused row's layer is locked."""
    clip_row = controls.strip_clip_row()
    if clip_row is None or not command_context(controls).clip_layer_locked:
        return False
    reason = clips_lock_reason(controls.session, (clip_row,))
    if reason is not None:
        controls.show_notification(reason)
    return True


def _paste_after_enabled(ctx: CommandContext) -> bool:
    if ctx.clip_row is not None:
        return False
    return ctx.preset_paste_hint is None and _list_target(ctx) is not None


def _run_cut(controls: TuningControls) -> None:
    if _refuse_locked_row(controls):
        return
    clip_row = controls.strip_clip_row()
    if clip_row is not None:
        controls.clip_clipboard.cut(clip_row)
        return
    target = controls.preset_edit_target()
    if target is not None and target.index is not None:
        controls.preset_clipboard.cut_entry(target.slot, target.index)


def _run_copy(controls: TuningControls) -> None:
    clip_row = controls.strip_clip_row()
    if clip_row is not None:
        controls.clip_clipboard.copy(clip_row)
        return
    path = _browser_preset(controls)
    if path is not None:
        controls.preset_clipboard.copy_path(path)
        return
    target = controls.preset_edit_target()
    if target is None:
        return
    if target.index is None:
        controls.preset_clipboard.copy_current(target.slot)
    else:
        controls.preset_clipboard.copy_entry(target.slot, target.index)


def _run_paste(controls: TuningControls) -> None:
    if _refuse_locked_row(controls):
        return
    if controls.strip_clip_row() is not None:
        controls.paste_clips_at_playhead()
        return
    target = controls.preset_edit_target()
    if target is None:
        return
    if target.index is None:
        controls.preset_clipboard.paste_preview(target.slot)
    else:
        controls.preset_clipboard.paste_over(target.slot, target.index)


def _run_paste_after(controls: TuningControls) -> None:
    target = controls.preset_edit_target()
    if target is not None and target.index is not None:
        controls.preset_clipboard.paste_after(target.slot, target.index)


def _run_duplicate(controls: TuningControls) -> None:
    if _refuse_locked_row(controls):
        return
    clip_row = controls.strip_clip_row()
    if clip_row is not None:
        controls.clip_clipboard.duplicate(clip_row)
        return
    target = controls.preset_edit_target()
    if target is not None and target.index is not None:
        controls.preset_list.duplicate(target.slot, target.index)


def _run_undo(controls: TuningControls) -> None:
    controls.undo()


def _run_redo(controls: TuningControls) -> None:
    controls.redo()


def _run_open_page(page_id: str) -> Callable[[TuningControls], None]:
    """Show a Settings, Project, or Presets page in the inspector."""

    def run(controls: TuningControls) -> None:
        controls.navigator.open_page(page_id)

    return run


def _project_page_enabled(ctx: CommandContext) -> bool:
    return not is_preset_curation_mode(ctx.editor_mode)


_PAGE_SHORTCUTS: dict[str, str] = {"settings.ui": "Ctrl+,"}


def page_command_id(page_id: str) -> str:
    """Command id for the menu row that opens *page_id*."""
    return f"page.{page_id}"


def _page_command(page: ConfigPage) -> Command:
    enabled = _project_page_enabled if page.menu == "Project" else _enabled
    return Command(
        id=page_command_id(page.id),
        label=page.label,
        kind="jump",
        shortcut=_PAGE_SHORTCUTS.get(page.id),
        enabled=enabled,
        run=_when_enabled(enabled, _run_open_page(page.id)),
    )


def _page_commands(menu: str) -> tuple[Command, ...]:
    return tuple(_page_command(page) for page in CONFIG_PAGES if page.menu == menu)


def _run_focus_node(node_id: str) -> Callable[[TuningControls], None]:
    """Select a navigator node and focus its inspector."""

    def run(controls: TuningControls) -> None:
        controls.navigator.select(node_id)
        controls.navigator.activate()

    return run


def _toggle_help(controls: TuningControls) -> None:
    session = controls.session
    if not session.help_visible:
        session.help_visible = True
        return
    # TuningControls.close_help restores the subject when Help is focused.
    # Command fakes that only flip the flag have no close_help method.
    if getattr(type(controls), "close_help", None) is None:
        session.help_visible = False
        return
    controls.close_help()


_NEW = Command(
    id="file.new",
    label="New project…",
    kind="command",
    shortcut="Ctrl+N",
    enabled=_project_switch_enabled,
    run=_when_enabled(_project_switch_enabled, _stops_take(_run_new)),
)
_OPEN = Command(
    id="file.open",
    label="Open project…",
    kind="command",
    shortcut="Ctrl+O",
    enabled=_project_switch_enabled,
    run=_when_enabled(_project_switch_enabled, _stops_take(_run_open)),
)
_SAVE = Command(
    id=SAVE_ID,
    label="Save",
    kind="command",
    shortcut="Ctrl+S",
    enabled=_save_enabled,
    run=_when_enabled(_save_enabled, _run_save),
    label_role=_save_label_role,
)
_QUIT = Command(
    id=QUIT_ID,
    label="Quit",
    kind="command",
    shortcut="Ctrl+Q",
    enabled=_enabled,
    run=_run_quit,
)
_USER_GUIDE = Command(
    id="help.user_guide",
    label="User guide…",
    kind="command",
    enabled=_enabled,
    run=_run_user_guide,
)
_CHECK_FOR_UPDATES = Command(
    id="help.check_for_updates",
    label="Check for updates",
    kind="command",
    enabled=_check_for_updates_enabled,
    run=_run_check_for_updates,
)
_ABOUT = Command(
    id="help.about",
    label="About Cleave",
    kind="command",
    enabled=_enabled,
    run=_run_about,
)

_SEPARATE = Command(
    id="project.separate",
    label="Re-separate stems…",
    live_label=lambda ctx: (
        "Re-separate stems…" if ctx.separated else "Separate stems…"
    ),
    kind="command",
    enabled=_reseparate_enabled,
    run=_when_enabled(_reseparate_enabled, _stops_take(_run_reseparate)),
)
_RENDER = Command(
    id="project.render",
    label="Render…",
    kind="command",
    shortcut="Ctrl+R",
    enabled=_render_enabled,
    run=_when_enabled(_render_enabled, _stops_take(_run_render)),
)
_BACKUP = Command(
    id="project.backup",
    label="Back up…",
    kind="command",
    enabled=_project_backup_enabled,
    run=_when_enabled(_project_backup_enabled, _stops_take(_run_project_backup)),
)
_RESTORE = Command(
    id="project.restore",
    label="Restore…",
    kind="command",
    enabled=_project_backup_enabled,
    run=_when_enabled(_project_backup_enabled, _stops_take(_run_project_restore)),
)

# Opens the menu of layer types, which says what a take or the limit rules out.
_ADD = Command(
    id="layers.add",
    label="Add layer",
    kind="command",
    shortcut="Ctrl+L",
    enabled=_layers_editable,
    run=_when_enabled(_layers_editable, _run_add),
    run_on_page=_when_enabled(_layers_editable, _run_add_on_page),
)
_DELETE = _waits(
    DELETE_LAYERS,
    Command(
        id="layers.delete",
        label="Delete visualizer…",
        kind="command",
        enabled=_delete_enabled,
        run=_when_enabled(_delete_runs, _run_delete),
        locked=lambda ctx: _delete_lock(ctx) is not None,
        lock_reason=_delete_lock,
    ),
)
_POPULATE_PRESETS = _waits(
    CHANGE_PRESETS,
    Command(
        id="layers.populate_presets",
        label="Populate list…",
        kind="command",
        enabled=_layer_unlocked,
        run=_when_enabled(_layer_unlocked, _run_populate_presets),
        locked=_layer_locked,
    ),
)
_RANDOMIZE_PRESETS = _waits(
    CHANGE_PRESETS,
    Command(
        id="layers.randomize_presets",
        label="Randomize presets…",
        kind="command",
        enabled=_randomize_enabled,
        run=_when_enabled(_randomize_enabled, _run_randomize_presets),
    ),
)
_OPEN_MIXER = Command(
    id="layers.mixer",
    label="Mixer",
    kind="jump",
    enabled=_layers_editable,
    run=_when_enabled(_layers_editable, _run_focus_node("mixer")),
)
_RESUME_SWITCHING = Command(
    id="layers.resume_switching",
    label="Resume switching",
    kind="command",
    enabled=_layer_unlocked,
    run=_when_enabled(_layer_unlocked, _run_resume_switching),
    locked=_layer_locked,
)
_CURATION = Command(
    id="presets.curation_mode",
    label="Preset curation mode",
    kind="check",
    enabled=_enabled,
    run=_run_curation,
    checked=_curation_checked,
)
_BACK_TO_EDITOR = Command(
    id="view.back_to_editor",
    label="Back to editor",
    kind="command",
    enabled=_curation_checked,
    run=_when_enabled(_curation_checked, _run_back_to_editor),
)

_GENERATE = _waits(
    "generate a timeline",
    Command(
        id="timeline.generate",
        label="Generate timeline…",
        kind="command",
        enabled=_timeline_actions_enabled,
        run=_when_enabled(_timeline_actions_enabled, _run_generate),
        locked=_timeline_locked,
    ),
)
# On a text layer's page.
_DELETE_TEXT_LAYER = Command(
    id="text_layer.delete",
    label="Delete text layer…",
    kind="command",
    enabled=_text_delete_enabled,
    run=_when_enabled(_text_shown, _run_delete_text_layer),
    locked=lambda ctx: ctx.text_delete_lock is not None,
    lock_reason=lambda ctx: ctx.text_delete_lock,
)
_ADD_TEXT_CLIP = _waits(
    EDIT_CLIPS,
    Command(
        id="text_layer.add_clip",
        label="Add clip…",
        kind="command",
        enabled=_text_clips_enabled,
        run=_when_enabled(_text_shown, _run_add_text_clip),
        locked=lambda ctx: ctx.text_clips_lock is not None,
        lock_reason=lambda ctx: ctx.text_clips_lock,
    ),
)
_FILL_TEXT_CLIP = _waits(
    EDIT_CLIPS,
    Command(
        id="text_layer.fill_lyrics",
        label="Fill with lyrics…",
        kind="command",
        enabled=_text_clips_enabled,
        run=_when_enabled(_text_shown, _run_fill_text_clip),
        locked=lambda ctx: ctx.text_clips_lock is not None,
        lock_reason=lambda ctx: ctx.text_clips_lock,
    ),
)
_DELETE_TEXT_CLIP = _waits(
    EDIT_CLIPS,
    Command(
        id="text_layer.delete_clip",
        label="Delete clip…",
        live_label=lambda ctx: (
            "Delete clips…" if ctx.several_text_clips else "Delete clip…"
        ),
        kind="command",
        enabled=_text_clips_enabled,
        run=_when_enabled(_text_shown, _run_delete_text_clip),
        locked=lambda ctx: ctx.text_clips_lock is not None,
        lock_reason=lambda ctx: ctx.text_clips_lock,
    ),
)
_FILL_ALL_ROWS = _waits(
    FILL_ROWS,
    Command(
        id="timeline.fill_all_rows",
        label="Fill all rows…",
        kind="command",
        enabled=_timeline_actions_enabled,
        run=_when_enabled(_timeline_actions_enabled, _run_fill_all_rows),
        locked=_timeline_locked,
    ),
)
# On the page of a layer's strip row.
_ROW_FOLLOW = _waits(
    FILL_ROWS,
    Command(
        id="timeline.row.follow",
        label="Follow stem",
        kind="command",
        enabled=_row_fill_enabled,
        run=_when_enabled(_row_fill_enabled, _run_row_follow),
        locked=_row_fill_locked,
        live_label=lambda ctx: follow_label(ctx.row_fill),
    ),
)
_ROW_WHOLE_SONG = _waits(
    FILL_ROWS,
    Command(
        id="timeline.row.whole_song",
        label="Fill whole song",
        kind="command",
        enabled=_row_fill_enabled,
        run=_when_enabled(_row_fill_enabled, _run_row_whole_song),
        locked=_row_fill_locked,
        live_label=lambda ctx: whole_song_label(ctx.row_fill),
    ),
)
_ROW_CLEAR = _waits(
    FILL_ROWS,
    Command(
        id="timeline.row.clear",
        label="Clear row…",
        kind="command",
        enabled=_clear_row_enabled,
        run=_when_enabled(_clear_row_enabled, _run_row_clear),
        locked=_row_fill_locked,
    ),
)
_SNAP = _waits(
    EDIT_CLIPS,
    Command(
        id="timeline.snap_clips",
        label="Snap clips…",
        kind="command",
        enabled=_timeline_actions_enabled,
        run=_when_enabled(_timeline_actions_enabled, _run_snap_clips),
        locked=_timeline_locked,
    ),
)
_SNAP_TO_MARKERS = _waits(
    EDIT_CLIPS,
    Command(
        id="timeline.snap_to_markers",
        label="Snap clips to markers…",
        kind="command",
        enabled=_timeline_actions_enabled,
        run=_when_enabled(_timeline_actions_enabled, _run_snap_to_markers),
        locked=_timeline_locked,
    ),
)
_SNAP_SONG_MARKERS = _waits(
    EDIT_CLIPS,
    Command(
        id="timeline.snap_song_markers",
        label="Snap song markers…",
        kind="command",
        enabled=_timeline_actions_enabled,
        run=_when_enabled(_timeline_actions_enabled, _run_snap_song_markers),
        locked=_timeline_locked,
    ),
)
_SET_VISUALIZER_CUTS = _waits(
    EDIT_CLIPS,
    Command(
        id="timeline.set_visualizer_cuts",
        label="Set visualizer cuts…",
        kind="command",
        enabled=_timeline_actions_enabled,
        run=_when_enabled(_timeline_actions_enabled, _run_set_visualizer_cuts),
        locked=_timeline_locked,
    ),
)
_UNDO = _waits(
    "undo",
    Command(
        id="edit.undo",
        label="Undo",
        kind="command",
        shortcut="Ctrl+Z",
        enabled=_undo_enabled,
        run=_when_enabled(_undo_runs, _run_undo),
    ),
)
_REDO = _waits(
    "redo",
    Command(
        id="edit.redo",
        label="Redo",
        kind="command",
        shortcut="Ctrl+Y",
        enabled=_redo_enabled,
        run=_when_enabled(_redo_runs, _run_redo),
    ),
)

CUT = Command(
    id="edit.cut",
    label="Cut",
    kind="command",
    shortcut="Ctrl+X",
    enabled=_cut_enabled,
    run=_edit_unless_waiting(_cut_runs, _run_cut),
)
COPY = Command(
    id="edit.copy",
    label="Copy",
    kind="command",
    shortcut="Ctrl+C",
    enabled=_copy_enabled,
    run=_when_enabled(_copy_enabled, _run_copy),
)
PASTE = Command(
    id="edit.paste",
    label="Paste",
    kind="command",
    shortcut="Ctrl+V",
    enabled=_paste_enabled,
    run=_edit_unless_waiting(_paste_runs, _run_paste),
)
PASTE_AFTER = Command(
    id="edit.paste_after",
    label="Paste after",
    kind="command",
    shortcut="Ctrl+Shift+V",
    enabled=_paste_after_enabled,
    run=_edit_unless_waiting(_paste_after_enabled, _run_paste_after),
)
DUPLICATE = Command(
    id="edit.duplicate",
    label="Duplicate",
    kind="command",
    shortcut="Ctrl+D",
    enabled=_cut_enabled,
    run=_edit_unless_waiting(_cut_runs, _run_duplicate),
)

def _select_all_enabled(ctx: CommandContext) -> bool:
    return ctx.timeline_scope


def _run_select_all(controls: TuningControls) -> None:
    controls.clip_editor_for(controls.strip_clip_row()).select_all()


SELECT_ALL = _waits(
    "select clips",
    Command(
        id="edit.select_all",
        label="Select all clips",
        kind="command",
        shortcut="Ctrl+A",
        enabled=_select_all_enabled,
        run=_when_enabled(_select_all_enabled, _run_select_all),
    ),
)

_MEASURE_LATENCY = Command(
    id="settings.measure_latency",
    label="Measure audio latency…",
    kind="command",
    enabled=_enabled,
    run=_run_measure_latency,
)

_CALIBRATE_TAP_TIMING = Command(
    id="settings.calibrate_tap_timing",
    label="Calibrate tap timing…",
    kind="command",
    enabled=_enabled,
    run=_run_calibrate_tap_timing,
)

_CHECK_NEW_PRESETS = Command(
    id="presets.check_new",
    label="Check for new presets…",
    kind="command",
    enabled=_preset_jobs_idle,
    run=_run_check_new_presets,
)

_DOWNLOAD_PRESET_PACKS = Command(
    id="presets.download_packs",
    label="Download preset packs…",
    kind="command",
    enabled=_preset_jobs_idle,
    run=_run_download_preset_packs,
)

_SCREEN_PRESETS = Command(
    id="presets.screen",
    label="Screen presets…",
    kind="command",
    enabled=_preset_jobs_idle,
    run=_run_screen_presets,
)

_IMPORT_FAVOURITES = Command(
    id="presets.import_favourites",
    label="Import Cleave favourites…",
    kind="command",
    enabled=_preset_jobs_idle,
    run=_run_import_favourites,
)

_IMPORT_BLACKLISTS = Command(
    id="presets.import_blacklists",
    label="Import Cleave blacklists…",
    kind="command",
    enabled=_preset_jobs_idle,
    run=_run_import_blacklists,
)

_RESET_SCREENING = Command(
    id="presets.reset_screening",
    label="Reset to default settings…",
    kind="command",
    enabled=_enabled,
    run=_run_reset_screening,
)

_MANAGE_TAGS = Command(
    id="presets.manage_tags",
    label="Manage preset tags…",
    kind="command",
    enabled=_enabled,
    run=_run_manage_tags,
)

_BACK_UP_CURATION = Command(
    id="presets.back_up_curation",
    label="Back up preset curation…",
    kind="command",
    enabled=_enabled,
    run=_run_back_up_curation,
)

_RESTORE_CURATION = Command(
    id="presets.restore_curation",
    label="Restore preset curation…",
    kind="command",
    enabled=_enabled,
    run=_run_restore_curation,
)

_RESET_FAVOURITES = Command(
    id="presets.reset_favourites",
    label="Reset favourites…",
    kind="command",
    enabled=_preset_jobs_idle,
    run=_run_reset_favourites,
)

_RESET_BLACKLISTS = Command(
    id="presets.reset_blacklists",
    label="Reset blacklists…",
    kind="command",
    enabled=_preset_jobs_idle,
    run=_run_reset_blacklists,
)

_RESET_FRESH_INSTALL = Command(
    id="settings.reset_fresh_install",
    label="Reset to fresh install…",
    kind="command",
    enabled=_enabled,
    run=_run_reset_fresh_install,
)

_DOWNLOAD_PACKAGES = Command(
    id="file.download_packages",
    label="Download packages…",
    kind="command",
    enabled=_enabled,
    run=_run_download_packages,
)

_OPEN_CRASH_LOG_FOLDER = Command(
    id="settings.open_crash_log_folder",
    label="Open crash log folder",
    kind="command",
    enabled=_enabled,
    run=_run_open_crash_log_folder,
)

_OPEN_THEMES_FOLDER = Command(
    id="settings.open_themes_folder",
    label="Open themes folder",
    kind="command",
    enabled=_enabled,
    run=_run_open_themes_folder,
)

_RELOAD_THEMES = Command(
    id="settings.reload_themes",
    label="Reload themes",
    kind="command",
    enabled=_enabled,
    run=_run_reload_themes,
)

_HELP_OVERLAY = Command(
    id=HELP_OVERLAY_ID,
    label="Help",
    kind="check",
    shortcut="H",
    enabled=_enabled,
    run=_toggle_help,
    checked=_help_checked,
)

def _toggle_fullscreen_editor(controls: TuningControls) -> None:
    controls.window.request_fullscreen_toggle()


def _play_fullscreen(controls: TuningControls) -> None:
    controls.context_menu.close()
    controls.window.request_play_fullscreen(True)


_FULLSCREEN_EDITOR = Command(
    id="view.fullscreen_editor",
    label="Full screen editor",
    kind="check",
    shortcut="F11",
    enabled=_enabled,
    run=_toggle_fullscreen_editor,
    checked=_fullscreen_checked,
)

_PLAY_FULLSCREEN = Command(
    id="view.play_fullscreen",
    label="Play full screen",
    kind="command",
    shortcut="Ctrl+F",
    enabled=_enabled,
    run=_play_fullscreen,
)

def _reset_panel_layout(controls: TuningControls) -> None:
    controls.settings.reset_panel_layout()


def _preview_quality_checked(
    mode: EditorPreviewQuality,
) -> Callable[[CommandContext], bool]:
    def checked(ctx: CommandContext) -> bool:
        return ctx.preview_quality == mode

    return checked


def _set_preview_quality(
    mode: EditorPreviewQuality,
) -> Callable[[TuningControls], None]:
    def run(controls: TuningControls) -> None:
        controls.settings.set_preview_quality(mode)
        controls.layer_lifecycle.apply_preview_resolutions()

    return run


def preview_quality_command_id(mode: EditorPreviewQuality) -> str:
    return f"view.preview_quality.{mode}"


# Highest quality first, as a menu reads down from the usual choice.
PREVIEW_QUALITY_COMMANDS: tuple[Command, ...] = tuple(
    Command(
        id=preview_quality_command_id(mode),
        label=EDITOR_PREVIEW_QUALITY_LABELS[mode],
        kind="check",
        enabled=_enabled,
        run=_set_preview_quality(mode),
        checked=_preview_quality_checked(mode),
    )
    for mode in reversed(EDITOR_PREVIEW_QUALITIES)
)

_PREVIEW_QUALITY = MenuSubmenu(
    id="view.preview_quality",
    label="Preview quality",
    items=PREVIEW_QUALITY_COMMANDS,
)


def _navigator_sections_checked(
    mode: NavigatorSections,
) -> Callable[[CommandContext], bool]:
    def checked(ctx: CommandContext) -> bool:
        return ctx.navigator_sections == mode

    return checked


def _set_navigator_sections(
    mode: NavigatorSections,
) -> Callable[[TuningControls], None]:
    def run(controls: TuningControls) -> None:
        controls.settings.set_navigator_sections(mode)

    return run


NAVIGATOR_SECTIONS_COMMANDS: tuple[Command, ...] = tuple(
    Command(
        id=f"view.navigator_sections.{mode}",
        label=NAVIGATOR_SECTIONS_LABELS[mode].capitalize(),
        kind="check",
        enabled=_enabled,
        run=_set_navigator_sections(mode),
        checked=_navigator_sections_checked(mode),
    )
    for mode in NAVIGATOR_SECTIONS
)

_NAVIGATOR_SECTIONS = MenuSubmenu(
    id="view.navigator_sections",
    label="Navigator sections",
    items=NAVIGATOR_SECTIONS_COMMANDS,
)


def _toggle_show_fps(controls: TuningControls) -> None:
    controls.settings.set_show_fps(not controls.cfg.editor.show_fps)


_SHOW_FPS = Command(
    id="view.show_fps",
    label="Show FPS",
    kind="check",
    enabled=_enabled,
    run=_toggle_show_fps,
    checked=lambda ctx: ctx.show_fps,
)


def _timeline_strip_enabled(ctx: CommandContext) -> bool:
    return not is_preset_curation_mode(ctx.editor_mode) and not ctx.calibrating


def _toggle_timeline_strip(controls: TuningControls) -> None:
    controls.show_timeline_strip(not controls.session.timeline.panel_open)


_TIMELINE_STRIP = Command(
    id="view.timeline_strip",
    label="Timeline strip",
    kind="check",
    shortcut="Ctrl+T",
    enabled=_timeline_strip_enabled,
    run=_when_enabled(_timeline_strip_enabled, _toggle_timeline_strip),
    checked=lambda ctx: ctx.timeline_strip_shown,
)

def _hold_text_enabled(ctx: CommandContext) -> bool:
    return _text_shown(ctx) and ctx.can_hold_text


def _toggle_hold_text(controls: TuningControls) -> None:
    controls.text_layers.toggle_hold()


_HOLD_TEXT = Command(
    id="view.hold_text",
    label="Hold text on screen",
    kind="check",
    enabled=_hold_text_enabled,
    run=_when_enabled(_hold_text_enabled, _toggle_hold_text),
    checked=lambda ctx: ctx.hold_text,
)

_RESET_PANEL_LAYOUT = Command(
    id="view.reset_panel_layout",
    label="Reset panel layout",
    kind="command",
    enabled=_enabled,
    run=_reset_panel_layout,
)

def _can_page_back(ctx: CommandContext) -> bool:
    return ctx.page_back_id is not None


def _can_page_forward(ctx: CommandContext) -> bool:
    return ctx.page_forward_id is not None


def _page_back(controls: TuningControls) -> None:
    controls.navigator.go_back()


def _page_forward(controls: TuningControls) -> None:
    controls.navigator.go_forward()


_PAGE_BACK = Command(
    id="view.page_back",
    label="Back",
    kind="command",
    shortcut="Alt+Left",
    enabled=_can_page_back,
    run=_page_back,
)

_PAGE_FORWARD = Command(
    id="view.page_forward",
    label="Forward",
    kind="command",
    shortcut="Alt+Right",
    enabled=_can_page_forward,
    run=_page_forward,
)

# Shortcut text to ``(key, ctrl, alt)``.
# Key, Ctrl, Alt, and Shift (None: either).
_SHORTCUT_KEYS: dict[str, tuple[int, bool, bool, bool | None]] = {
    "Ctrl+N": (pygame.K_n, True, False, None),
    "Ctrl+O": (pygame.K_o, True, False, None),
    "Ctrl+S": (pygame.K_s, True, False, None),
    "Ctrl+Q": (pygame.K_q, True, False, None),
    "Ctrl+L": (pygame.K_l, True, False, None),
    "Ctrl+R": (pygame.K_r, True, False, None),
    "Ctrl+Y": (pygame.K_y, True, False, None),
    "Ctrl+Z": (pygame.K_z, True, False, None),
    "Ctrl+,": (pygame.K_COMMA, True, False, None),
    "Ctrl+F": (pygame.K_f, True, False, None),
    "Ctrl+T": (pygame.K_t, True, False, None),
    "Ctrl+X": (pygame.K_x, True, False, None),
    "Ctrl+C": (pygame.K_c, True, False, None),
    "Ctrl+V": (pygame.K_v, True, False, False),
    "Ctrl+Shift+V": (pygame.K_v, True, False, True),
    "Ctrl+D": (pygame.K_d, True, False, None),
    "Ctrl+A": (pygame.K_a, True, False, False),
    "H": (pygame.K_h, False, False, None),
    "F11": (pygame.K_F11, False, False, None),
    "1": (pygame.K_1, False, False, None),
    "2": (pygame.K_2, False, False, None),
    "3": (pygame.K_3, False, False, None),
    "4": (pygame.K_4, False, False, None),
    "5": (pygame.K_5, False, False, None),
    "6": (pygame.K_6, False, False, None),
    "7": (pygame.K_7, False, False, None),
    "8": (pygame.K_8, False, False, None),
    "Alt+Left": (pygame.K_LEFT, False, True, None),
    "Alt+Right": (pygame.K_RIGHT, False, True, None),
}


class MenuSet(tuple[Menu, ...]):
    """Menus plus the layer z-order used by number-key shortcuts.

    Layer-focus commands are not items of any menu.
    """

    layer_slots: tuple[tuple[str, str], ...]

    def __new__(
        cls,
        menus: tuple[Menu, ...],
        layer_slots: tuple[tuple[str, str], ...] = (),
    ) -> MenuSet:
        obj = super().__new__(cls, menus)
        obj.layer_slots = layer_slots
        return obj


def layer_focus_commands(
    slots: Sequence[tuple[str, str]],
) -> tuple[Command, ...]:
    """Layer jumps in z-order. Not inserted into a menu.

    ``slots`` is ``(slot, name)``. ``name`` is shown as given.
    Shortcuts are ``1`` through ``8``; later rows keep no shortcut.
    ``run`` selects ``layer:<slot>`` and focuses its inspector.
    """
    commands: list[Command] = []
    for index, (slot, name) in enumerate(slots):
        number = index + 1
        shortcut = str(number) if number <= MAX_LAYER_COUNT else None
        commands.append(
            Command(
                id=f"layers.focus.{slot}",
                label=f"{visualizer_tag(number)}: {name}",
                kind="jump",
                shortcut=shortcut,
                enabled=_enabled,
                run=_run_focus_node(layer_node_id(slot)),
            )
        )
    return tuple(commands)


_PROJECT_PAGES = _page_commands("Project")
_PRESETS_LIBRARY_PAGE, _PRESETS_SCREENING_PAGE = _page_commands("Presets")
# Dev Tools sits at the foot of the Settings menu, after the commands.
_DEV_TOOLS_PAGE_ID = "settings.dev_tools"
_SETTINGS_PAGES = tuple(
    command
    for command in _page_commands("Settings")
    if command.id != page_command_id(_DEV_TOOLS_PAGE_ID)
)
_DEV_TOOLS_PAGE = next(
    command
    for command in _page_commands("Settings")
    if command.id == page_command_id(_DEV_TOOLS_PAGE_ID)
)


def build_menus(
    layer_slots: Sequence[tuple[str, str]] = (),
) -> MenuSet:
    """Full menu bar. Commands, checks, and Settings / Project page opens.

    Navigator rows have no menu jump. ``layer_slots`` is stored for
    number-key shortcuts and is not shown.
    """
    return MenuSet(
        (
            Menu(
                "File",
                (
                    _NEW,
                    _OPEN,
                    _SAVE,
                    SEPARATOR,
                    _DOWNLOAD_PACKAGES,
                    SEPARATOR,
                    _QUIT,
                ),
            ),
            Menu(
                "Edit",
                (
                    _UNDO,
                    _REDO,
                    SEPARATOR,
                    CUT,
                    COPY,
                    PASTE,
                    PASTE_AFTER,
                    DUPLICATE,
                    SEPARATOR,
                    SELECT_ALL,
                ),
            ),
            Menu(
                "View",
                (
                    _PAGE_BACK,
                    _PAGE_FORWARD,
                    SEPARATOR,
                    _PLAY_FULLSCREEN,
                    _FULLSCREEN_EDITOR,
                    _PREVIEW_QUALITY,
                    _HOLD_TEXT,
                    _SHOW_FPS,
                    SEPARATOR,
                    _TIMELINE_STRIP,
                    _NAVIGATOR_SECTIONS,
                    _RESET_PANEL_LAYOUT,
                ),
            ),
            Menu(
                "Project",
                (
                    *_PROJECT_PAGES,
                    SEPARATOR,
                    _RENDER,
                    _SEPARATE,
                    SEPARATOR,
                    _BACKUP,
                    _RESTORE,
                ),
            ),
            Menu(
                "Presets",
                (
                    _PRESETS_LIBRARY_PAGE,
                    _MANAGE_TAGS,
                    SEPARATOR,
                    _CURATION,
                    _IMPORT_FAVOURITES,
                    SEPARATOR,
                    _PRESETS_SCREENING_PAGE,
                    _IMPORT_BLACKLISTS,
                    SEPARATOR,
                    _DOWNLOAD_PRESET_PACKS,
                    _CHECK_NEW_PRESETS,
                    SEPARATOR,
                    _BACK_UP_CURATION,
                    _RESTORE_CURATION,
                ),
                # Project already takes P.
                mnemonic_at=1,
            ),
            Menu(
                "Settings",
                (
                    *_SETTINGS_PAGES,
                    SEPARATOR,
                    _DEV_TOOLS_PAGE,
                ),
            ),
            Menu(
                "Help",
                (_HELP_OVERLAY, _USER_GUIDE, _CHECK_FOR_UPDATES, SEPARATOR, _ABOUT),
            ),
        ),
        tuple(layer_slots),
    )


MENUS: tuple[Menu, ...] = build_menus()

# Reachable from an inspector button only.
_INSPECTOR_COMMANDS: tuple[Command, ...] = (
    _MEASURE_LATENCY,
    _CALIBRATE_TAP_TIMING,
    _ADD,
    _DELETE,
    _DELETE_TEXT_LAYER,
    _ADD_TEXT_CLIP,
    _FILL_TEXT_CLIP,
    _DELETE_TEXT_CLIP,
    _GENERATE,
    _FILL_ALL_ROWS,
    _ROW_FOLLOW,
    _ROW_WHOLE_SONG,
    _ROW_CLEAR,
    _SNAP,
    _SNAP_SONG_MARKERS,
    _SET_VISUALIZER_CUTS,
    _SNAP_TO_MARKERS,
    _BACK_TO_EDITOR,
    _POPULATE_PRESETS,
    _RESUME_SWITCHING,
    _RANDOMIZE_PRESETS,
    _OPEN_MIXER,
    _SCREEN_PRESETS,
    _RESET_SCREENING,
    _OPEN_CRASH_LOG_FOLDER,
    _RESET_FAVOURITES,
    _RESET_BLACKLISTS,
    _RESET_FRESH_INSTALL,
    _OPEN_THEMES_FOLDER,
    _RELOAD_THEMES,
)


def iter_commands(menus: Sequence[Menu]) -> Iterator[Command]:
    """Every command in *menus*, those in submenus included."""
    for menu in menus:
        for item in menu.items:
            if isinstance(item, Command):
                yield item
            elif isinstance(item, MenuSubmenu):
                yield from item.items


def command_by_id(
    command_id: str,
    menus: Sequence[Menu] | None = None,
) -> Command:
    source = MENUS if menus is None else menus
    for command in (*iter_commands(source), *_INSPECTOR_COMMANDS):
        if command.id == command_id:
            return command
    raise KeyError(command_id)


def _shortcut_resolves(
    command: Command, *, timeline_scope: bool, recording: bool
) -> bool:
    if command.id in _RESOLVED_SHORTCUT_IDS:
        return True
    if command.id in _CLIPBOARD_IDS:
        return True
    if command.id.startswith("layers.focus."):
        return not recording
    if command.id in _STRIP_SHORTCUT_IDS:
        return timeline_scope
    return False


def _shortcut_commands(menus: Sequence[Menu]) -> Iterator[Command]:
    """Menu rows, inspector buttons, then shortcut-only layer focus."""
    yield from iter_commands(menus)
    yield from _INSPECTOR_COMMANDS
    slots = getattr(menus, "layer_slots", ())
    yield from layer_focus_commands(slots)


def command_for_shortcut(
    key: int,
    mod: int,
    menus: Sequence[Menu] | None = None,
    *,
    timeline_scope: bool = False,
    recording: bool = False,
) -> Command | None:
    """Resolved shortcut, or None.

    New, open, save, quit, render, the help overlay, Back, Forward, Play full
    screen, Full screen editor,
    undo, redo, the clipboard (cut, copy, paste, paste after, duplicate:
    presets in the inspector, clips on the strip), Select all clips (only
    while *timeline_scope* is set),
    Timeline strip, and Settings > UI (Ctrl+,) resolve from menu
    rows. Add layer resolves from its inspector button. Layer jumps
    (``1``–``8``, number pad included) resolve from commands that are not menu rows, but
    not while *recording*, when they play the take. Other shortcut text stays
    on its row. Bare R does not resolve.
    """
    source = MENUS if menus is None else menus
    key = number_row_key(key)
    ctrl = mod_ctrl(mod)
    alt = mod_alt(mod)
    shift = mod_shift(mod)
    for command in _shortcut_commands(source):
        if not _shortcut_resolves(
            command, timeline_scope=timeline_scope, recording=recording
        ):
            continue
        if command.shortcut is None:
            continue
        mapped = _SHORTCUT_KEYS.get(command.shortcut)
        if mapped is None:
            continue
        want_key, want_ctrl, want_alt, want_shift = mapped
        if key == want_key and ctrl == want_ctrl and alt == want_alt and (
            want_shift is None or shift == want_shift
        ):
            return command
    return None
