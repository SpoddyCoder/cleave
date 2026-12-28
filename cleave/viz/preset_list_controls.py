"""Per-layer preset lists: browse, populate, reorder, and edit.

Every change to a list records one step in :class:`EditHistory`, scoped to
the layer, so Ctrl+Z puts it back. Removing an entry leaves its project copy
on disk so an undo can restore it; copies nothing refers to are removed when
the editor closes.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable
from contextlib import AbstractContextManager
from pathlib import Path

from cleave.preset_screening.vet import Pick, VetResult, vet_notification
from cleave.preset_library import UNFILTERED_CATALOG, PresetCatalog
from cleave.preset_list_entry import PresetListEntry
from cleave.preset_traits import band_lookup, shipped_fill
from cleave.preset_randomize import (
    LayerRequest,
    PresetSource as FolderSource,
    favourite_sources,
    library_preset_folders,
    plan_randomize,
)
from cleave.timeline_presets.repopulate import (
    ENOUGH_FAVOURITES,
    TimelinePresetDirectory,
    TimelinePresetRepopulate,
    default_timeline_preset_directory,
)
from cleave.preset_playlist import scan_preset_playlist
from cleave.viz.edit_history import EditHistory, EditOutcome, preset_list_scope
from cleave.viz.layer import StemLayer
from cleave.viz.live_layer_bindings import LiveLayerBindings
from cleave.viz.modal import FormField, FormSpec, ModalHost
from cleave.viz.pick_vet_controls import PickVetController
from cleave.preset_list_fill import needed_preset_count
from cleave.viz.clip_presets import (
    changed_clip_count,
    clip_preset_list,
    clip_preset_lock_reason,
    deal_list_onto_clips,
    is_each_clip,
)
from cleave.viz.layer_mutations import move_layer_browse
from cleave.viz.preset_list_populate import (
    browse_pool,
    browse_source,
    on_segment_populate_count,
    apply_picks,
    apply_repopulate,
    plan_from_directory,
    plan_repopulate,
    generate_slots,
    repopulate_folder_slots,
    repopulate_picks,
    with_vetted_picks,
)
from cleave.viz.preset_switching import (
    layer_notification,
    playing_switching_preset_path,
    switching_list_index,
)
from cleave.viz.preset_schedule import selected_clip_preset_row
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.session import TuningSession
from cleave.viz.user_presets import (
    USER_PRESETS_DIRNAME,
    copy_with_dedup,
    preview_anchor,
)

PresetSource = PresetListEntry | Path



class PresetListController:
    """Mutations for per-layer user preset lists."""

    def __init__(
        self,
        session: TuningSession,
        preset_root: Path,
        project_dir: Path | None,
        duration_sec: float,
        modal_host: ModalHost,
        layer_bindings: LiveLayerBindings | None,
        *,
        on_notification: Callable[[str], None] | None = None,
        history: EditHistory | None = None,
        on_focus_preset_item: Callable[[str, int], None] | None = None,
        on_move_preset_selection: Callable[[str, int], None] | None = None,
        layers_by_slot: dict[str, StemLayer] | None = None,
        catalog: PresetCatalog = UNFILTERED_CATALOG,
        vetter: PickVetController | None = None,
    ) -> None:
        self.session = session
        self._vetter = vetter
        self.preset_root = preset_root
        self._catalog = catalog
        # Populate's last source, by mode, for this session.
        self._last_populate_mode: str | None = None
        self.project_dir = project_dir
        self.duration_sec = duration_sec
        self._modal = modal_host
        self._layer_bindings = layer_bindings
        self._on_notification = on_notification
        self._history = history if history is not None else EditHistory(session)
        self._on_focus_preset_item = on_focus_preset_item
        self._on_move_preset_selection = on_move_preset_selection
        self._layers_by_slot = layers_by_slot
        self.move_mode_preset: tuple[str, int] | None = None
        self._move_mode_original_preset_list: list[PresetListEntry] | None = None

    def current_preset_path(self, slot: str) -> Path | None:
        """Playing auto-switch preset when set, otherwise the browse selection."""
        if isinstance(self._layers_by_slot, dict):
            stem = self._layers_by_slot.get(slot)
            if stem is not None:
                playing = playing_switching_preset_path(stem)
                if playing is not None:
                    return playing
        layer = self.session.layers[slot]
        if layer.auto_preset_path is not None:
            return layer.auto_preset_path
        return layer.playlist.current

    def resolve_file_path(
        self, slot: str, kind: RowKind, desc: RowDescriptor
    ) -> Path | None:
        layer = self.session.layers[slot]
        if kind == RowKind.TRACK_PRESET:
            return self.current_preset_path(slot)
        if kind == RowKind.TRACK_PRESET_LIST_ITEM:
            index = desc.preset_index
            if index is None or index < 0 or index >= len(layer.preset_list):
                return None
            return layer.preset_list[index].file
        if kind == RowKind.TIMELINE_CLIP_PRESET:
            row = selected_clip_preset_row(self.session, slot, self.duration_sec)
            return None if row is None else row.file
        return None

    def enter_move_mode(self, slot: str, index: int) -> None:
        layer = self.session.layers[slot]
        if index < 0 or index >= len(layer.preset_list):
            return
        self._move_mode_original_preset_list = list(layer.preset_list)
        self.move_mode_preset = (slot, index)
        self._history.begin("Move preset", scope=preset_list_scope(slot))

    def swap_item(self, direction: int) -> None:
        if self.move_mode_preset is None:
            return
        _slot, index = self.move_mode_preset
        self.move_item_to(index + direction)

    def move_item_to(self, target: int) -> None:
        """Move the item in move mode to *target*; out-of-range is ignored."""
        if self.move_mode_preset is None:
            return
        slot, index = self.move_mode_preset
        presets = self.session.layers[slot].preset_list
        if target == index or target < 0 or target >= len(presets):
            return
        presets.insert(target, presets.pop(index))
        self.move_mode_preset = (slot, target)
        if self._on_focus_preset_item is not None:
            self._on_focus_preset_item(slot, target)

    def move_item(self, slot: str, index: int, delta: int) -> None:
        """Move one item by *delta* places, outside move mode; out-of-range is ignored."""
        presets = self.session.layers[slot].preset_list
        target = index + delta
        if not 0 <= index < len(presets) or not 0 <= target < len(presets):
            return
        if target == index:
            return
        with self._record(
            "Move preset", slot, merge_key=("preset_list.move", slot)
        ) as edit:
            presets.insert(target, presets.pop(index))
        if edit.refused is not None:
            return
        self.refresh_switching(slot)
        if self._on_focus_preset_item is not None:
            self._on_focus_preset_item(slot, target)

    def confirm_move_mode(self) -> None:
        if self.move_mode_preset is None:
            return
        slot, _index = self.move_mode_preset
        self.move_mode_preset = None
        self._move_mode_original_preset_list = None
        self._history.commit()
        if self._layer_bindings is not None:
            self._layer_bindings.on_preset_switching_change(slot)

    def cancel_move_mode(self) -> None:
        if (
            self.move_mode_preset is not None
            and self._move_mode_original_preset_list is not None
        ):
            slot, _index = self.move_mode_preset
            self.session.layers[slot].preset_list[:] = (
                self._move_mode_original_preset_list
            )
            self._history.cancel()
        self.move_mode_preset = None
        self._move_mode_original_preset_list = None

    def refresh_switching(self, slot: str) -> None:
        """Tell the live layer its preset list changed."""
        if self._layer_bindings is not None:
            self._layer_bindings.on_preset_switching_change(slot)

    def _vet(self, picks: list[Pick], then: Callable[[VetResult], None]) -> None:
        if self._vetter is None:
            then(VetResult(aligned=[pick.source for pick in picks]))
            return
        self._vetter.vet(picks, then)

    def repopulate(
        self,
        on_done: Callable[[str | None], None] = lambda _note: None,
        on_error: Callable[[Exception], None] | None = None,
    ) -> None:
        """Fill the lists of layers that switch for Generate, vetting new picks first.

        *on_done* gets the vet notification (or None) once the lists are set,
        which may be frames later; an error applying them goes to *on_error*.
        """
        if self.project_dir is None:
            on_done(None)
            return
        project_dir = self.project_dir
        tl = self.session.timeline
        self._move_generate_folders(
            tl.timeline_preset_repopulate,
            tl.timeline_preset_directory
            or default_timeline_preset_directory(self.usable_favourites()),
        )
        plan = plan_repopulate(
            self.session,
            mode=tl.timeline_preset_repopulate,
            duration_sec=self.duration_sec,
            band_of=band_lookup(shipped_fill(), self._catalog.hash_of),
            frame_fill=tl.timeline_preset_frame_fill,
        )
        picks = repopulate_picks(plan)

        def apply(result: VetResult) -> None:
            try:
                vetted = with_vetted_picks(plan, result.aligned) if picks else plan
                apply_repopulate(self.session, vetted, project_dir=project_dir)
                planned = generate_slots(self.session)
                for slot in planned:
                    if is_each_clip(self.session, slot):
                        deal_list_onto_clips(self.session, slot, self.duration_sec)
                if self._layer_bindings is not None:
                    for slot in planned:
                        if self.session.layers[slot].preset_switching == "on":
                            self._layer_bindings.on_preset_switching_change(slot)
            except Exception as exc:
                if on_error is None:
                    raise
                on_error(exc)
                return
            on_done(vet_notification(result))

        self._vet(picks, apply)

    def _generate_favourites(self) -> tuple[FolderSource, ...]:
        """All favourites, then each tag with enough presets for Generate.
        Presets tagged utility do not count."""
        return favourite_sources(
            self._catalog,
            skip_defaults=True,
            skip_utility=True,
            min_tag_presets=ENOUGH_FAVOURITES,
        )

    def usable_favourites(self) -> int:
        """How many installed favourites Generate may pick."""
        return max((len(s.presets) for s in self._generate_favourites()), default=0)

    def _move_generate_folders(
        self, mode: TimelinePresetRepopulate, directory: TimelinePresetDirectory
    ) -> None:
        """Give each layer Generate fills from its folder a new folder from
        *directory*, chosen at random for each layer: for current directory,
        its own folder or any folder below it that holds presets. Small
        folders are as likely as big ones; a layer with nowhere to go, or
        browsing a collection under current directory, keeps its source."""
        slots = repopulate_folder_slots(
            self.session, mode=mode, duration_sec=self.duration_sec
        )
        if not slots:
            return
        plans = plan_randomize(
            [
                LayerRequest(slot, 1, browse_source(self.session.layers[slot].playlist))
                for slot in slots
            ],
            what="directory",
            source="within" if directory == "current" else directory,
            same_directory=False,
            folders=(
                library_preset_folders(
                    self._catalog,
                    self.preset_root,
                    skip_defaults=True,
                    skip_utility=True,
                )
                if directory != "favourites"
                else {}
            ),
            # A layer pointed at a folder of only utility presets keeps to it.
            within_fallback=(
                library_preset_folders(
                    self._catalog, self.preset_root, skip_defaults=True
                )
                if directory == "current"
                else None
            ),
            favourites=(
                self._generate_favourites()
                if directory == "favourites"
                else ()
            ),
            prefer_roomy=False,
        )
        for layer_plan in plans:
            source = layer_plan.source
            if source is None:
                continue
            layer = self.session.layers[layer_plan.slot]
            if self._layer_bindings is not None and layer.switching_paused:
                # A preview's end would put the old folder back.
                self._layer_bindings.on_switching_resume(layer_plan.slot)
            move_layer_browse(
                self.session,
                self.preset_root,
                layer_plan.slot,
                folder=source.folder,
                collection=source.collection,
            )

    def _refuse_whole_list(self, slot: str) -> bool:
        """Name the lock that keeps the layer's clips as they are. True when one does."""
        reason = clip_preset_lock_reason(self.session, slot)
        if reason is None:
            return False
        if self._on_notification is not None:
            self._on_notification(reason)
        return True

    def prompt_populate(self, slot: str) -> None:
        if self.project_dir is None or self._refuse_whole_list(slot):
            return
        if self._layer_bindings is not None:
            self._layer_bindings.lock_preset_for_modal(slot)
        layer = self.session.layers[slot]
        sources: list[tuple[str, str, str]] = []
        if layer.preset_switching_trigger == "timeline":
            populate_count = on_segment_populate_count(self.session, slot)
        else:
            needed = needed_preset_count(
                song_duration_sec=self.duration_sec,
                preset_duration=layer.preset_duration,
                trigger=layer.preset_switching_trigger,
            )
            available = len(browse_pool(layer.playlist))
            populate_count = min(needed, available)
        if is_each_clip(self.session, slot):
            body = (
                "Gives the layer's clip a new preset."
                if populate_count == 1
                else f"Gives each of the layer's {populate_count} clips a new preset."
            )
        else:
            noun = "1 preset" if populate_count == 1 else f"{populate_count} presets"
            body = f"Replaces the whole list with {noun}."
        sources.append(
            (
                "shuffled (current directory)",
                "directory_random",
                "presets from the layer's preset directory, shuffled.",
            )
        )
        sources.append(
            (
                "in order (current directory)",
                "directory_sequential",
                "presets from the layer's preset directory, in directory order.",
            )
        )
        self._modal.prompt_form(
            FormSpec(
                title="Populate preset list",
                body=body,
                fields=(
                    FormField(
                        "source",
                        "pick from",
                        tuple(label for label, _mode, _help in sources),
                        next(
                            (
                                index
                                for index, (_label, mode, _help) in enumerate(sources)
                                if mode == self._last_populate_mode
                            ),
                            0,
                        ),
                        help=("Where the new presets come from, and in what order.",),
                        option_help=tuple(help for _label, _mode, help in sources),
                        vertical=True,
                    ),
                ),
                confirm_label="Populate",
                on_confirm=lambda values: self._confirm_populate_source(
                    slot, sources[values["source"]][1]
                ),
                on_cancel=lambda: self._unlock_preset_after_modal(slot),
                help=(
                    "Replaces the layer's entire preset list; switching then cycles through the new one.",
                ),
            )
        )

    def _confirm_populate_source(self, slot: str, mode: str) -> None:
        self._last_populate_mode = mode
        self.confirm_populate(slot, mode)

    def confirm_populate(self, slot: str, mode: str) -> None:
        if self.project_dir is None or self._refuse_whole_list(slot):
            self._unlock_preset_after_modal(slot)
            return
        try:
            picks = self._plan_populate(slot, mode)
        except BaseException:
            self._unlock_preset_after_modal(slot)
            raise
        self._vet(picks, lambda result: self._finish_populate(slot, result))

    def _finish_populate(self, slot: str, result: VetResult) -> None:
        try:
            project_dir = self.project_dir
            if project_dir is None:
                return
            layer = self.session.layers[slot]
            if self.previewing(slot):
                # The list now comes from the folder browsed during the preview,
                # so resuming stays there.
                layer.resume_browse = layer.browse_snapshot()
            timeline_trigger_disabled = (
                layer.preset_switching_trigger == "timeline"
                and not self.session.timeline.enabled
            )
            with self._record("Populate preset list", slot):
                apply_picks(
                    self.session,
                    slot,
                    project_dir=project_dir,
                    picks=[Pick(path) for path in result.picks],
                )
                if is_each_clip(self.session, slot):
                    deal_list_onto_clips(self.session, slot, self.duration_sec)
            if self._layer_bindings is not None:
                self._layer_bindings.on_preset_switching_change(slot)
            count = len(layer.preset_list)
            note = vet_notification(result)
            if self._on_notification is not None and note is not None:
                self._on_notification(layer_notification(self.session.layer_z_order, slot, note))
            elif self._on_notification is not None:
                if timeline_trigger_disabled:
                    self._on_notification(
                        layer_notification(
                            self.session.layer_z_order,
                            slot,
                            f"Populated {count} presets; "
                            "enable Timeline to switch",
                        )
                    )
                else:
                    self._on_notification(
                        layer_notification(
                            self.session.layer_z_order,
                            slot,
                            f"Populated {count} presets",
                        )
                    )
        finally:
            self._unlock_preset_after_modal(slot)

    def _plan_populate(self, slot: str, mode: str) -> list[Pick]:
        layer = self.session.layers[slot]
        max_count: int | None = None
        if layer.preset_switching_trigger != "timeline":
            max_count = needed_preset_count(
                song_duration_sec=self.duration_sec,
                preset_duration=layer.preset_duration,
                trigger=layer.preset_switching_trigger,
            )
        order = "sequential" if mode == "directory_sequential" else "random"
        return plan_from_directory(
            self.session, slot, max_count=max_count, order=order
        )

    def active_list_index(self, slot: str) -> int | None:
        """List entry scheduled to play now, or None when switching is not running."""
        if isinstance(self._layers_by_slot, dict):
            stem = self._layers_by_slot.get(slot)
            if stem is not None:
                return switching_list_index(stem)
        return self.session.layers[slot].switching_list_index

    def previewing(self, slot: str) -> bool:
        if isinstance(self._layers_by_slot, dict):
            stem = self._layers_by_slot.get(slot)
            if stem is not None:
                return stem.switching_paused
        return self.session.layers[slot].switching_paused

    def resume(self, slot: str) -> None:
        """End the layer's preview. A selection on the layer's list moves to
        the scheduled entry, so the user sees where switching picked up."""
        if self._layer_bindings is None:
            return
        self.end_preview(slot)
        index = self.active_list_index(slot)
        if index is not None and self._on_move_preset_selection is not None:
            self._on_move_preset_selection(slot, index)

    def end_preview(self, slot: str) -> None:
        """Go back to the layer's schedule, leaving the selection alone."""
        if self._layer_bindings is not None:
            self._layer_bindings.on_switching_resume(slot)

    def audition(self, slot: str, index: int) -> None:
        """Preview list entry *index*. The scheduled entry is not a preview:
        it does nothing while switching runs, and resumes while previewing.
        The entry already previewing keeps playing."""
        layer = self.session.layers[slot]
        if index < 0 or index >= len(layer.preset_list):
            return
        if index == self.active_list_index(slot):
            if self.previewing(slot):
                self.resume(slot)
            return
        anchor = preview_anchor(layer.preset_list[index])
        current = layer.playlist.current
        if (
            self.previewing(slot)
            and current is not None
            and current.resolve() == anchor.resolve()
        ):
            return
        playlist = scan_preset_playlist(
            anchor,
            catalog=layer.playlist.catalog,
        )
        layer.playlist = playlist
        if self._layer_bindings is not None:
            self._layer_bindings.on_preset_change(slot, playlist)

    def add_current(self, slot: str) -> None:
        """Append the layer's current preset to the end of its list."""
        src_path = self.current_preset_path(slot)
        if src_path is None:
            return
        self.insert(
            slot,
            len(self.session.layers[slot].preset_list),
            src_path,
            label="Add preset",
            verb="Added",
        )

    def replace_with_current(self, slot: str, index: int) -> None:
        src_path = self.current_preset_path(slot)
        if src_path is not None:
            self.replace(slot, index, src_path)

    def insert_current_after(self, slot: str, index: int) -> None:
        src_path = self.current_preset_path(slot)
        if src_path is not None and self._valid(slot, index):
            self.insert(slot, index + 1, src_path)

    def replace(
        self,
        slot: str,
        index: int,
        source: PresetSource,
        *,
        label: str = "Replace preset",
        verb: str = "Replaced",
    ) -> bool:
        """Put *source* in place of entry *index*. False when nothing changed."""
        if not self._valid(slot, index):
            return False
        entry = self.adopt(source)
        if entry is None:
            return False
        with self._record(label, slot) as edit:
            self.session.layers[slot].preset_list[index] = entry
        if edit.refused is not None:
            return False
        self._after_edit(slot, index, f"{verb} preset: {entry.display_name}")
        return True

    def insert(
        self,
        slot: str,
        index: int,
        source: PresetSource,
        *,
        label: str = "Insert preset",
        verb: str = "Inserted",
    ) -> bool:
        """Insert *source* before entry *index* (the list length appends)."""
        presets = self.session.layers[slot].preset_list
        if not 0 <= index <= len(presets):
            return False
        entry = self.adopt(source)
        if entry is None:
            return False
        with self._record(label, slot) as edit:
            presets.insert(index, entry)
        if edit.refused is not None:
            return False
        self._after_edit(slot, index, self._edit_message(slot, verb, entry, edit))
        return True

    def duplicate(self, slot: str, index: int) -> None:
        """Insert a second copy of entry *index* right after it."""
        if not self._valid(slot, index):
            return
        presets = self.session.layers[slot].preset_list
        entry = presets[index]
        with self._record("Duplicate preset", slot) as edit:
            presets.insert(index + 1, entry)
        if edit.refused is not None:
            return
        self._after_edit(
            slot, index + 1, self._edit_message(slot, "Duplicated", entry, edit)
        )

    def take_out_lock_reason(self, slot: str, index: int) -> str | None:
        """Which lock keeps entry *index*, when a clip holds it."""
        held = len(clip_preset_list(self.session, slot, self.duration_sec))
        return clip_preset_lock_reason(self.session, slot) if index < held else None

    def prompt_remove(self, slot: str, index: int) -> None:
        """Ask, then take entry *index* out of the list."""
        entry = self.entry(slot, index)
        if entry is None:
            return
        reason = self.take_out_lock_reason(slot, index)
        if reason is not None:
            if self._on_notification is not None:
                self._on_notification(reason)
            return
        self._modal.prompt_confirm(
            "Remove preset from list?",
            "Remove",
            lambda: self.remove(slot, index),
            body=entry.display_name,
            destructive=True,
        )

    def remove(
        self,
        slot: str,
        index: int,
        *,
        label: str = "Remove preset",
        verb: str = "Removed",
    ) -> None:
        """Take entry *index* out of the list, without asking. Undo puts it back."""
        if not self._valid(slot, index):
            return
        presets = self.session.layers[slot].preset_list
        with self._record(label, slot) as edit:
            removed = presets.pop(index)
        if edit.refused is not None:
            return
        self.refresh_switching(slot)
        if presets and self._on_focus_preset_item is not None:
            self._on_focus_preset_item(slot, min(index, len(presets) - 1))
        self._notify(slot, self._edit_message(slot, verb, removed, edit))

    def prompt_clear(self, slot: str) -> None:
        """Confirm, then empty the layer's preset list."""
        count = len(self.session.layers[slot].preset_list)
        if count == 0 or self._refuse_whole_list(slot):
            return
        if self._layer_bindings is not None:
            self._layer_bindings.lock_preset_for_modal(slot)
        noun = "1 preset" if count == 1 else f"{count} presets"
        self._modal.prompt_confirm(
            "Clear preset list?",
            "Clear",
            lambda: self._confirm_clear(slot),
            lambda: self._unlock_preset_after_modal(slot),
            body=f"Removes all {noun} from the list. Undo puts them back.",
            destructive=True,
        )

    def _confirm_clear(self, slot: str) -> None:
        try:
            self.clear(slot)
        finally:
            self._unlock_preset_after_modal(slot)

    def clear(self, slot: str) -> None:
        """Empty the layer's preset list. Undo puts it back."""
        presets = self.session.layers[slot].preset_list
        if not presets:
            return
        count = len(presets)
        with self._record("Clear preset list", slot) as edit:
            presets.clear()
        if edit.refused is not None:
            return
        self.refresh_switching(slot)
        noun = "1 preset" if count == 1 else f"{count} presets"
        self._notify(slot, f"Cleared {noun}")

    def entry(self, slot: str, index: int) -> PresetListEntry | None:
        if not self._valid(slot, index):
            return None
        return self.session.layers[slot].preset_list[index]

    def _valid(self, slot: str, index: int) -> bool:
        layer = self.session.layers.get(slot)
        return layer is not None and 0 <= index < len(layer.preset_list)

    def adopt(self, source: PresetSource) -> PresetListEntry | None:
        """The list entry for *source*, copying it into this project when needed.

        An entry already in this project's ``presets/`` is used as is, so a
        pasted entry keeps its origin; anything else is copied in.
        """
        dest_dir = self._user_presets_dir()
        if dest_dir is None:
            return None
        if isinstance(source, Path):
            return copy_with_dedup(dest_dir, source)
        try:
            source.file.resolve().relative_to(dest_dir.resolve())
        except ValueError:
            copied = copy_with_dedup(dest_dir, source.file)
            return PresetListEntry(
                path=copied.path, source=source.source or copied.source
            )
        return source

    def _record(
        self, label: str, slot: str, *, merge_key: Hashable | None = None
    ) -> AbstractContextManager[EditOutcome]:
        return self._history.recording(
            label, merge_key=merge_key, scope=preset_list_scope(slot)
        )

    def _edit_message(
        self, slot: str, verb: str, entry: PresetListEntry, edit: EditOutcome
    ) -> str:
        """Name the preset, or, when the edit moved presets along the clips,
        how many clips it changed."""
        changed = (
            changed_clip_count(self.session, slot, self.duration_sec, edit.before)
            if is_each_clip(self.session, slot)
            else 0
        )
        if changed == 0:
            return f"{verb} preset: {entry.display_name}"
        noun = "1 clip" if changed == 1 else f"{changed} clips"
        return f"{verb} preset: {noun} changed"

    def _after_edit(self, slot: str, index: int, message: str) -> None:
        self.refresh_switching(slot)
        if self._on_focus_preset_item is not None:
            self._on_focus_preset_item(slot, index)
        self._notify(slot, message)

    def _notify(self, slot: str, message: str) -> None:
        if self._on_notification is not None:
            self._on_notification(
                layer_notification(self.session.layer_z_order, slot, message)
            )

    def _user_presets_dir(self) -> Path | None:
        if self.project_dir is None:
            return None
        return self.project_dir / USER_PRESETS_DIRNAME

    def _unlock_preset_after_modal(self, slot: str) -> None:
        if self._layer_bindings is not None:
            self._layer_bindings.unlock_preset_after_modal(slot)
