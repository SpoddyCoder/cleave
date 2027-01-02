"""In-session file picker: File > New, File > Open, Project > Restore, and
Presets > Restore preset curation.

Holds the picker and the accepted target. A picked backup goes to the
callback given with the prompt instead of switching projects; Project > Restore
switches later, through :meth:`ProjectSwitchController.request_restore`, once
the user has chosen how. Leaving the session is a pending
switch on :class:`ConfigSaveController`; this controller does not tear the
live session down.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pygame

from cleave.open_target import OpenTarget, OpenTargetKind
from cleave.stems import StemCount, StemSource
from cleave.viz.config_save import ConfigSaveController
from cleave.viz.file_picker import (
    CANCEL_LABEL,
    FilePicker,
    PickerAction,
    PickerMode,
    PickerViewState,
)
from cleave.viz.file_picker_host import picker_action_for
from cleave.viz.file_picker_surface import PickerPointerIntent, apply_picker_pointer
from cleave.viz.key_repeat import KeyRepeatController
from cleave.viz.modal import ModalHost

_ARROW_KEYS = (pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT)


class ProjectSwitchController:
    """File picker for switching the live project, plus the accepted target."""

    def __init__(
        self,
        config_save: ConfigSaveController,
        modal_host: ModalHost,
    ) -> None:
        self._config_save = config_save
        self._modal = modal_host
        self._picker: FilePicker | None = None
        self._accepted: OpenTarget | None = None
        self._on_pick: Callable[[Path], None] | None = None
        self._repeat = KeyRepeatController()

    @property
    def active(self) -> bool:
        """True while the picker is on screen."""
        return self._picker is not None

    @property
    def key_repeat_armed(self) -> bool:
        return self._repeat.is_armed

    def view_state(self) -> PickerViewState | None:
        if self._picker is None:
            return None
        return self._picker.view_state()

    def prompt_open(self) -> None:
        """Browse for an existing project. Replaces a picker already up."""
        self._prompt(PickerMode.OPEN_PROJECT)

    def prompt_new(self) -> None:
        """Browse for audio to create a project. Replaces a picker already up."""
        self._prompt(PickerMode.NEW_PROJECT)

    def prompt_restore_curation(self, on_accept: Callable[[Path], None]) -> None:
        """Browse for a preset curation backup; *on_accept* gets the file."""
        self._prompt_pick(PickerMode.RESTORE_CURATION, on_accept)

    def prompt_restore_project(self, on_accept: Callable[[Path], None]) -> None:
        """Browse for a project backup; *on_accept* gets the file."""
        self._prompt_pick(PickerMode.RESTORE_PROJECT, on_accept)

    def request_restore(self, archive: Path, restore_slug: str | None) -> None:
        """Leave the session to unpack *archive* as *restore_slug*, then open it.

        Asks to save unsaved changes first, like an accepted Open.
        """
        if self._modal.active:
            return
        self.cancel()
        self._config_save.clear_pending_switch()
        self._finish_accept(
            OpenTarget(
                path=archive,
                kind=OpenTargetKind.PROJECT_ARCHIVE,
                restore_slug=restore_slug,
            )
        )

    def request_reseparate(
        self,
        project_dir: Path,
        stem_count: StemCount,
        *,
        stem_pick: tuple[str, StemSource] | None = None,
    ) -> None:
        """Leave the session to split *project_dir* into *stem_count* stems, then reopen it.

        With *stem_pick*, a visualizer's slot and a stem, it reopens on that
        visualizer, driven by that stem.
        """
        if self._modal.active:
            return
        self.cancel()
        self._config_save.clear_pending_switch()
        self._finish_accept(
            OpenTarget(
                path=project_dir,
                kind=OpenTargetKind.RESEPARATE,
                stem_count=stem_count,
                stem_pick=stem_pick,
            )
        )

    def cancel(self) -> None:
        """Close the picker. The session stays; nothing is destroyed."""
        if self._picker is None:
            return
        self._picker.cancelled = True
        self._picker = None
        self._on_pick = None
        self._repeat.disarm()

    def handle_keydown(self, event: pygame.event.Event) -> bool:
        """Apply one key. True when the picker consumed it."""
        picker = self._picker
        if picker is None or event.type != pygame.KEYDOWN:
            return False
        action = picker_action_for(event.key, event.mod)
        accepted: OpenTarget | None = None
        if action is not None:
            accepted = picker.handle(action)
        if picker.cancelled:
            self.cancel()
            return True
        if accepted is not None:
            self._finish_accept(accepted)
            return True
        if event.key in _ARROW_KEYS:
            self._repeat.on_keydown(
                event.key,
                event.mod,
                on_repeat=self._on_repeat,
            )
        return True

    def handle_keyup(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYUP:
            self._repeat.on_keyup(event.key)

    def tick(self, dt_sec: float) -> None:
        self._repeat.tick(dt_sec)

    def apply_pointer(self, intent: PickerPointerIntent | None) -> None:
        """Apply one recorded pointer intent. Does not return the target."""
        picker = self._picker
        if picker is None:
            return
        accepted = apply_picker_pointer(picker, intent)
        if picker.cancelled:
            self.cancel()
            return
        if accepted is not None:
            self._finish_accept(accepted)

    def take_accepted(self) -> OpenTarget | None:
        """Return the accepted target once. The pending switch is separate."""
        target = self._accepted
        self._accepted = None
        return target

    def _prompt_pick(self, mode: PickerMode, on_accept: Callable[[Path], None]) -> None:
        self._prompt(mode)
        if self._picker is not None:
            self._on_pick = on_accept

    def _prompt(self, mode: PickerMode) -> None:
        if self._modal.active:
            return
        self._config_save.clear_pending_switch()
        self._accepted = None
        self._on_pick = None
        self._repeat.disarm()
        self._picker = FilePicker(mode=mode, cancel_label=CANCEL_LABEL)

    def _finish_accept(self, target: OpenTarget) -> None:
        self._picker = None
        self._repeat.disarm()
        on_pick = self._on_pick
        self._on_pick = None
        if on_pick is not None:
            on_pick(target.path)
            return
        self._accepted = target
        if not self._config_save.commit_switch(on_cancel=self._drop_accepted):
            self._drop_accepted()

    def _drop_accepted(self) -> None:
        self._accepted = None

    def _on_repeat(self, key: int, mod: int) -> None:
        picker = self._picker
        if picker is None:
            return
        action = picker_action_for(key, mod)
        if action is None or action is PickerAction.ACCEPT:
            return
        accepted = picker.handle(action)
        if accepted is not None:
            self._finish_accept(accepted)
