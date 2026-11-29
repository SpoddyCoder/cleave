"""Preset favourite, tag, blacklist, and cue-role curation for live tuning.

Curation flips flags in the preset library; preset files are never touched.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Sequence
from pathlib import Path
from cleave.cue_roles import CUE_ROLES, CueRole
from cleave.preset_library import FavouriteTag, PresetCollection, PresetLibrary
from cleave.viz.live_layer_bindings import LiveLayerBindings
from cleave.viz.modal import (
    ButtonRole,
    ListRow,
    ListSpec,
    ModalHost,
    ModalLabeledLine,
    ModalOption,
)
from cleave.viz.session import TuningSession

_CANCEL_LABEL = "Cancel"
_NO_ROLE_LABEL = "None"
NEW_TAG_LABEL = "New tag…"
TAG_CONFIRM_LABEL = "Confirm"
NO_TAGS_PICKER_BODY = "No tags yet. Make one with New tag."

NOTIFICATION_FAVOURITED_TEXT = "Favourited"
NOTIFICATION_UNFAVOURITED_TEXT = "Removed from favourites"
NOTIFICATION_UNBLACKLISTED_TEXT = "Removed from blacklist"
NOTIFICATION_UNBLACKLISTED_EXEMPT_TEXT = (
    "Removed from blacklist; checks will skip this preset"
)


def restore_folder_body(count: int, checks: bool) -> str:
    noun = "It comes" if count == 1 else "They come"
    text = f"{noun} off the blacklist and can be picked again."
    if checks:
        text += " Checks will skip them from now on."
    return text


def unfavourited_text(tags_removed: int) -> str:
    """``Removed from favourites``, naming how many tags went with it."""
    if tags_removed == 0:
        return NOTIFICATION_UNFAVOURITED_TEXT
    noun = "tag" if tags_removed == 1 else "tags"
    return f"{NOTIFICATION_UNFAVOURITED_TEXT} and {tags_removed} {noun}"


def tags_changed_text(
    added: Sequence[str], removed: Sequence[str], *, favourited: bool
) -> str | None:
    """One toast for a tag edit: ``Tagged a, b; removed tag c``. None when
    nothing changed."""
    parts: list[str] = []
    if added:
        verb = "Favourited and tagged" if favourited else "Tagged"
        parts.append(f"{verb} {', '.join(added)}")
    if removed:
        noun = "tag" if len(removed) == 1 else "tags"
        parts.append(f"removed {noun} {', '.join(removed)}")
    if not parts:
        return None
    text = "; ".join(parts)
    return text[0].upper() + text[1:]


def preset_count_phrase(count: int) -> str:
    return "1 preset" if count == 1 else f"{count:,} presets"


def delete_tag_body(count: int) -> str:
    if count == 0:
        return "No presets have this tag."
    noun = "It stays a favourite" if count == 1 else "They stay favourites"
    return (
        f"{preset_count_phrase(count)} lose this tag. {noun}. A layer playing "
        "the tag moves to All favourites. Restoring a curation backup brings "
        "the tag back."
    )

class PresetCurationController:
    """Route favourite / tag / blacklist / role actions from the tuning panel.

    Each action undoes itself: F, B, and each tag toggle, and the role choice
    includes None.
    """

    def __init__(
        self,
        session: TuningSession,
        modal_host: ModalHost,
        layer_bindings: LiveLayerBindings | None,
        library: PresetLibrary,
        *,
        on_notification: Callable[[str], None] | None = None,
    ) -> None:
        self.session = session
        self._modal = modal_host
        self._layer_bindings = layer_bindings
        self._library = library
        self._on_notification = on_notification

    def is_favourite(self, src: Path) -> bool:
        return self._library.is_favourite(src)

    def is_blacklisted(self, src: Path) -> bool:
        return self._library.is_blacklisted(src)

    def role_of(self, src: Path) -> CueRole | None:
        return self._library.role_of(src)

    def tags(self) -> tuple[str, ...]:
        return self._library.tags()

    def tags_of(self, src: Path) -> tuple[str, ...]:
        return self._library.tags_of(src)

    def _notify(self, text: str) -> None:
        if self._on_notification is not None:
            self._on_notification(text)

    def toggle_favourite(self, src: Path) -> None:
        """Favourite or unfavourite *src* at once (hotkey **f**).

        Unfavouriting also takes off the preset's tags.
        """
        on = not self._library.is_favourite(src)
        removed = self._library.set_favourite(src, on)
        self._refresh_collections()
        self._notify(NOTIFICATION_FAVOURITED_TEXT if on else unfavourited_text(removed))

    def toggle_tag(self, src: Path, tag: str) -> None:
        """Put *tag* on *src*, favouriting it, or take it off."""
        current = set(self._library.tags_of(src))
        self.set_tags(src, current ^ {tag})

    def set_tags(self, src: Path, tags: Collection[str]) -> None:
        """Give *src* exactly *tags* (any that exist), favouriting it when one
        is added, then show one toast for the change."""
        current = set(self._library.tags_of(src))
        added = [tag for tag in self._library.tags() if tag in tags and tag not in current]
        removed = [tag for tag in self._library.tags() if tag in current and tag not in tags]
        if not added and not removed:
            return
        was_favourite = self._library.is_favourite(src)
        for tag in added:
            self._library.set_tagged(src, tag, True)
        for tag in removed:
            self._library.set_tagged(src, tag, False)
        self._refresh_collections()
        text = tags_changed_text(added, removed, favourited=bool(added) and not was_favourite)
        if text is not None:
            self._notify(text)

    def prompt_new_tag(
        self,
        slot: str | None = None,
        src: Path | None = None,
        *,
        on_done: Callable[[], None] | None = None,
    ) -> None:
        """Name a new tag, then put it on *src* when given.

        *on_done* runs after the dialog closes, confirmed or not.
        """
        self._lock_preset(slot)

        def validate(text: str) -> str | None:
            try:
                self._library.new_tag_name(text)
            except ValueError as exc:
                return str(exc)
            return None

        def confirm(text: str) -> None:
            try:
                tag = self._library.add_tag(text)
                if src is not None:
                    self.toggle_tag(src, tag)
                else:
                    self._refresh_collections()
                    self._notify(f"Added tag {tag}")
            finally:
                self._finish(slot, on_done)

        self._modal.prompt_text(
            "New tag",
            "",
            confirm,
            lambda: self._finish(slot, on_done),
            single_line=True,
            validate=validate,
        )

    def prompt_rename_tag(
        self, tag: str, *, on_done: Callable[[], None] | None = None
    ) -> None:
        """Rename *tag*; its presets, and layers playing it, keep it."""

        def validate(text: str) -> str | None:
            try:
                self._library.new_tag_name(text, renaming=tag)
            except ValueError as exc:
                return str(exc)
            return None

        def confirm(text: str) -> None:
            try:
                name = self._library.rename_tag(tag, text)
                if name != tag:
                    self._move_layers_off(FavouriteTag(tag), FavouriteTag(name))
                    self._notify(f"Renamed tag {tag} to {name}")
            finally:
                self._finish(None, on_done)

        self._modal.prompt_text(
            f"Rename tag {tag}",
            tag,
            confirm,
            lambda: self._finish(None, on_done),
            single_line=True,
            validate=validate,
        )

    def prompt_delete_tag(
        self, tag: str, *, on_done: Callable[[], None] | None = None
    ) -> None:
        """Confirm, then delete *tag*; its presets stay favourites."""

        def confirm() -> None:
            try:
                count = self._library.delete_tag(tag)
                self._move_layers_off(FavouriteTag(tag), "all_favourites")
                self._notify(
                    f"Deleted tag {tag}"
                    + (f" from {preset_count_phrase(count)}" if count else "")
                )
            finally:
                self._finish(None, on_done)

        self._modal.prompt_buttons(
            f"Delete tag {tag}?",
            [
                ModalOption("Delete", confirm, ButtonRole.DANGER),
                ModalOption(_CANCEL_LABEL, lambda: self._finish(None, on_done)),
            ],
            on_dismiss=lambda: self._finish(None, on_done),
            initial_focus_index=1,
            body=delete_tag_body(self._library.tag_count(tag)),
        )

    def _move_layers_off(self, old: FavouriteTag, new: PresetCollection) -> None:
        """Point layers playing *old* at *new*, keeping their preset, then refresh."""
        for layer in self.session.layers.values():
            if layer.playlist.collection == old:
                layer.playlist.collection = new
        self._refresh_collections()

    def _finish(self, slot: str | None, on_done: Callable[[], None] | None) -> None:
        self._unlock_preset(slot)
        if on_done is not None:
            on_done()

    def prompt_tag(
        self, slot: str, src: Path, *, ticked: Collection[str] | None = None
    ) -> None:
        """Tick the tags *src* should have, then Confirm (hotkey **t**).

        The dialog starts on the preset's tags, or on *ticked* when it reopens
        after New tag. Nothing changes until Confirm; Cancel drops the ticks.
        """
        tags = self._library.tags()
        draft = set(self._library.tags_of(src) if ticked is None else ticked)
        self._lock_preset(slot)
        dismiss = lambda: self._unlock_preset(slot)

        def check(row: int, on: bool) -> None:
            if on:
                draft.add(tags[row])
            else:
                draft.discard(tags[row])

        def confirm() -> None:
            try:
                self.set_tags(src, draft)
            finally:
                self._unlock_preset(slot)

        def new_tag() -> None:
            before = set(self._library.tags())

            def reopen() -> None:
                draft.update(set(self._library.tags()) - before)
                self.prompt_tag(slot, src, ticked=draft)

            self._unlock_preset(slot)
            self.prompt_new_tag(slot, on_done=reopen)

        self._modal.prompt_list(
            ListSpec(
                title=f"Tag preset: {src.name}",
                rows=tuple(ListRow(tag, checked=tag in draft) for tag in tags),
                actions=(),
                buttons=(
                    ModalOption(TAG_CONFIRM_LABEL, confirm, ButtonRole.PRIMARY),
                    ModalOption(NEW_TAG_LABEL, new_tag),
                    ModalOption(_CANCEL_LABEL, dismiss),
                ),
                on_cancel=dismiss,
                empty=NO_TAGS_PICKER_BODY,
                on_check=check,
                help=(
                    "Tick each tag this preset should have and untick the ones "
                    "it should lose, then Confirm. Cancel leaves its tags as "
                    "they were.",
                    "Tagging a preset also makes it a favourite. New tag names "
                    "a tag and comes back here with it ticked.",
                ),
            )
        )

    def toggle_blacklist(self, slot: str, src: Path) -> None:
        """Blacklist *src* after a confirm, or unblacklist it at once (hotkey **b**)."""
        if not self._library.is_blacklisted(src):
            self.prompt_blacklist(slot, src)
            return
        why = self._library.blacklist_reason(src)
        self._library.set_blacklisted(src, False)
        self._refresh_collections()
        if why is not None and why[0] != "manual":
            self._notify(NOTIFICATION_UNBLACKLISTED_EXEMPT_TEXT)
        else:
            self._notify(NOTIFICATION_UNBLACKLISTED_TEXT)

    def prompt_restore_blacklist(
        self, folder: PresetCollection, *, on_done: Callable[[], None] | None = None
    ) -> None:
        """Confirm, then take every preset in a curation reason folder off the
        blacklist (restoring a check's marks exempts them from checks)."""
        paths = self._library.collection_paths(folder)
        if not paths:
            self._notify("No presets in this folder")
            self._finish(None, on_done)
            return
        checks = folder != "blacklisted_manual"

        def confirm() -> None:
            try:
                for path in paths:
                    self._library.set_blacklisted(path, False)
                self._refresh_collections()
                self._notify(f"Restored {preset_count_phrase(len(paths))}")
            finally:
                self._finish(None, on_done)

        self._modal.prompt_buttons(
            f"Restore {preset_count_phrase(len(paths))}?",
            [
                ModalOption("Restore", confirm, ButtonRole.PRIMARY),
                ModalOption(_CANCEL_LABEL, lambda: self._finish(None, on_done)),
            ],
            on_dismiss=lambda: self._finish(None, on_done),
            body=restore_folder_body(len(paths), checks),
        )

    def prompt_blacklist(self, slot: str, src: Path) -> None:
        """Confirm, then hide *src* from browsing and picks."""
        if self._library.is_blacklisted(src):
            return
        self._lock_preset(slot)
        self._modal.prompt_confirm(
            f"Blacklist preset: {src.name}?",
            "Blacklist",
            lambda: self._confirm_blacklist(slot, src),
            lambda: self._unlock_preset(slot),
        )

    def prompt_cast(self, slot: str, src: Path) -> None:
        """Choose the cue role for *src*, or None (hotkey **c**).

        One button per role. The current role is filled and starts focused.
        """
        current = self._library.role_of(src)
        self._lock_preset(slot)
        dismiss = lambda: self._unlock_preset(slot)
        options: list[ModalOption] = [
            ModalOption(
                role,
                lambda r=role: self._confirm_cast(slot, src, r),
                ButtonRole.PRIMARY if role == current else ButtonRole.PLAIN,
            )
            for role in CUE_ROLES
        ]
        if current is not None:
            options.append(
                ModalOption(
                    _NO_ROLE_LABEL, lambda: self._confirm_cast(slot, src, None)
                )
            )
        options.append(ModalOption(_CANCEL_LABEL, dismiss))
        self._modal.prompt_buttons(
            f"Cast preset: {src.name}?",
            options,
            on_dismiss=dismiss,
            initial_focus_index=(
                0 if current is None else CUE_ROLES.index(current)
            ),
            labeled_lines=(
                ModalLabeledLine(
                    "role", _NO_ROLE_LABEL if current is None else current
                ),
            ),
        )

    def _confirm_blacklist(self, slot: str, src: Path) -> None:
        try:
            self._library.set_blacklisted(src, True)
            playlist = self.session.layers[slot].playlist
            if playlist.collection is None and playlist.remove_preset(src):
                if self._layer_bindings is not None:
                    self._layer_bindings.on_preset_change(slot, playlist)
            self._refresh_collections()
        finally:
            self._unlock_preset(slot)

    def set_role(self, src: Path, role: CueRole | None) -> None:
        """Cast *src* as *role*, or clear its role with None."""
        if self._library.role_of(src) == role:
            return
        self._library.set_role(src, role)
        self._refresh_collections()
        self._rebuild_timeline_role_rotations()

    def _confirm_cast(self, slot: str, src: Path, role: CueRole | None) -> None:
        try:
            self.set_role(src, role)
        finally:
            self._unlock_preset(slot)

    def _refresh_collections(self) -> None:
        """Re-read membership for layers browsing a collection."""
        for layer_slot, layer in self.session.layers.items():
            if layer.playlist.refresh_collection():
                if self._layer_bindings is not None:
                    self._layer_bindings.on_preset_change(layer_slot, layer.playlist)

    def _rebuild_timeline_role_rotations(self) -> None:
        if self._layer_bindings is None:
            return
        for layer_slot, layer in self.session.layers.items():
            if layer.preset_switching == "on":
                self._layer_bindings.on_preset_switching_change(layer_slot)

    def _lock_preset(self, slot: str | None) -> None:
        if slot is not None and self._layer_bindings is not None:
            self._layer_bindings.lock_preset_for_modal(slot)

    def _unlock_preset(self, slot: str | None) -> None:
        if slot is not None and self._layer_bindings is not None:
            self._layer_bindings.unlock_preset_after_modal(slot)
