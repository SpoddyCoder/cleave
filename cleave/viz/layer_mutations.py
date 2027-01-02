"""Public layer and preset mutation API for live tuning."""

from __future__ import annotations

from collections.abc import Callable, Hashable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import replace
from pathlib import Path

from cleave.blend_modes import BLEND_MODES, BlendMode
from cleave.config import clamp_audio_gain, clamp_effect_pct
from cleave.config_schema.editor import clamp_mix_blend_pct
from cleave.config_schema.layers import (
    HARD_CUT_DURATION_MAX,
    HARD_CUT_DURATION_MIN,
    HARD_CUT_SENSITIVITY_MAX,
    HARD_CUT_SENSITIVITY_MIN,
    PRESET_DURATION_MAX,
    PRESET_DURATION_MIN,
    PRESET_SWITCHING_TRIGGERS,
    SOFT_CUT_DURATION_MAX,
    SOFT_CUT_DURATION_MIN,
    PresetSwitchingTrigger,
    clamp_easter_egg,
    preset_switching_mode_for_trigger,
    preset_switching_trigger_display,
)
from cleave.config_schema.render.post_fx import (
    clamp_colour_hue_deg,
    clamp_colour_saturation_pct,
)
from cleave.layer_colour import clamp_tint_amount_pct
from cleave.placement import (
    clamp_edge_softness_pct,
    clamp_placement,
)
from cleave.preset_library import PresetCollection
from cleave.preset_playlist import (
    is_top_level_browse_dir,
    move_playlist_to,
    playlist_at_collection,
    playlist_at_dir,
    preset_browse_floor,
    scan_preset_playlist,
)
from cleave.choice import step_choice
from cleave.stems import StemSource
from cleave.viz.clip_presets import layers_label
from cleave.viz.edit_history import EditHistory, placement_scope, preset_list_scope
from cleave.viz.live_layer_bindings import LiveLayerBindings
from cleave.preset_list_fill import needed_preset_count
from cleave.viz.preset_switching import layer_notification
from cleave.viz.session import (
    BrowseSnapshot,
    LayerAudition,
    TuningSession,
    set_layer_stem,
)
from cleave.viz.split_group import placing_renumbers, set_placed
from cleave.viz.take_waits import (
    CHANGE_PRESETS,
    PLACE_VISUALIZER,
    SOLO_LAYER,
    wait_text,
    waits_for_take,
)


def move_layer_browse(
    session: TuningSession,
    preset_root: Path,
    slot: str,
    *,
    folder: Path | None = None,
    collection: PresetCollection | None = None,
) -> None:
    """Have the layer browse *folder* or *collection* from now on, without
    playing it, so a switching layer keeps playing its list."""
    layer = session.layers[slot]
    playlist = layer.playlist
    if collection is not None:
        target = playlist_at_collection(
            collection, current_dir=playlist.current_dir, catalog=playlist.catalog
        )
    elif folder is not None:
        resolved = folder.resolve()
        target = playlist_at_dir(resolved, catalog=playlist.catalog)
        layer.browse_floor = preset_browse_floor(resolved, preset_root)
    else:
        return
    playlist.replace_with(target)


SWITCH_DURING_TAKE_REASON = (
    f"{wait_text('turn visualizers on or off')}. "
    "The number keys show and hide armed visualizers"
)


class LayerMutations:
    """Layer, preset, and solo mutations used by the panel field manifest."""

    def __init__(
        self,
        session: TuningSession,
        *,
        preset_root: Path,
        duration_sec: float,
        get_layer_bindings: Callable[[], LiveLayerBindings | None],
        on_notification: Callable[[str], None],
        history: EditHistory | None = None,
        on_enter_each_clip: Callable[[str, str], None] | None = None,
        confirm_each_clip: Callable[[str, Callable[[], None]], None] | None = None,
    ) -> None:
        """``on_enter_each_clip`` gives a layer's clips presets when its
        presets start changing on each clip; it runs inside the undo step
        ``history`` records for the trigger change. ``confirm_each_clip`` runs
        the change it is given, after asking when that would lose something.
        """
        self.session = session
        self.preset_root = preset_root
        self.duration_sec = duration_sec
        self._get_layer_bindings = get_layer_bindings
        self._on_notification = on_notification
        self._history = history
        self._on_enter_each_clip = on_enter_each_clip
        self._confirm_each_clip = confirm_each_clip

    def _bindings(self) -> LiveLayerBindings | None:
        return self._get_layer_bindings()

    def _notify(self, message: str) -> None:
        self._on_notification(message)

    def _publish_browse_preset(self, slot: str) -> None:
        """Point the file row at the browse playlist's current preset."""
        layer = self.session.layers[slot]
        playlist = layer.playlist
        current = playlist.current
        if layer.preset_switching == "on" and not layer.plays_list:
            # No list to preview over: this is the layer's own preset.
            layer.layer_preset = playlist.anchor
        if current is None:
            layer.auto_preset_path = None
        elif current.exists():
            layer.auto_preset_path = current.resolve()
        bindings = self._bindings()
        if bindings is not None:
            bindings.on_preset_change(slot, playlist)

    def step_directory(self, slot: str, *, forward: bool) -> None:
        layer = self.session.layers[slot]
        playlist = layer.playlist
        delta = 1 if forward else -1
        if playlist.step_sibling(delta, preset_root=self.preset_root):
            # Pack hop at preset_root: move the ascent floor with the playlist
            # so Backspace still works after diving into the new pack.
            if is_top_level_browse_dir(playlist.current_dir, self.preset_root):
                layer.browse_floor = playlist.current_dir.resolve()
            self._publish_browse_preset(slot)

    def jump_to_collection(self, slot: str, collection: PresetCollection) -> None:
        if self.session.layers[slot].playlist.enter_collection(collection):
            self._publish_browse_preset(slot)

    def can_enter_directory(self, slot: str) -> bool:
        """True when the layer's folder has a subfolder holding presets."""
        layer = self.session.layers[slot]
        return layer.playlist.directory_display(
            self.preset_root, browse_floor=layer.browse_floor
        ).can_go_down

    def browse_directory(self, slot: str, folder: Path) -> None:
        """Browse *folder* (a path crumb), playing its first preset."""
        layer = self.session.layers[slot]
        playlist = layer.playlist
        resolved = folder.resolve()
        if playlist.collection is None and resolved == playlist.current_dir.resolve():
            return
        playlist.replace_with(playlist_at_dir(resolved, catalog=playlist.catalog))
        layer.browse_floor = preset_browse_floor(resolved, self.preset_root)
        self._publish_browse_preset(slot)

    def enter_directory(self, slot: str) -> None:
        layer = self.session.layers[slot]
        playlist = layer.playlist
        if playlist.enter_child(self.preset_root):
            self._publish_browse_preset(slot)

    def parent_directory(self, slot: str) -> None:
        layer = self.session.layers[slot]
        playlist = layer.playlist
        if playlist.go_parent(
            self.preset_root, browse_floor=layer.browse_floor
        ):
            self._publish_browse_preset(slot)

    def browse_snapshot(self, slot: str) -> BrowseSnapshot:
        return self.session.layers[slot].browse_snapshot()

    def browse_to_preset(
        self,
        slot: str,
        path: Path,
        *,
        collection: PresetCollection | None = None,
    ) -> None:
        """Play *path*, browsing its folder (or *collection*) from now on."""
        layer = self.session.layers[slot]
        playlist = layer.playlist
        resolved = path.resolve()
        if collection is not None:
            target = playlist_at_collection(
                collection, current_dir=playlist.current_dir, catalog=playlist.catalog
            )
            if resolved not in target.paths:
                return
            target.index = target.paths.index(resolved)
        else:
            try:
                target = scan_preset_playlist(resolved, catalog=playlist.catalog)
            except (OSError, ValueError):
                return
            layer.browse_floor = preset_browse_floor(resolved, self.preset_root)
        playlist.replace_with(target)
        self._publish_browse_preset(slot)

    def restore_browse(self, slot: str, snapshot: BrowseSnapshot) -> None:
        """Put back the browse position and preset from *snapshot*."""
        self.session.layers[slot].restore_browse(snapshot)
        self._publish_browse_preset(slot)

    def show_restored_browse(self, slot: str) -> None:
        """After undo puts a layer's browse position back, play it when the
        layer shows its own preset; a list that plays decides instead."""
        if not self.session.layers[slot].plays_list:
            self._publish_browse_preset(slot)

    def move_browse(
        self,
        slot: str,
        *,
        folder: Path | None = None,
        collection: PresetCollection | None = None,
    ) -> None:
        """Browse *folder* or *collection* from now on, without playing it, so
        a switching layer keeps playing its list."""
        move_layer_browse(
            self.session, self.preset_root, slot, folder=folder, collection=collection
        )

    def step_preset(self, slot: str, *, forward: bool, large: bool) -> None:
        layer = self.session.layers[slot]
        playlist = layer.playlist
        if not playlist.paths:
            return
        if large:
            playlist.step_by(10 if forward else -10)
        elif forward:
            playlist.next()
        else:
            playlist.prev()
        self._publish_browse_preset(slot)

    def step_preset_switching_trigger(self, slot: str, *, delta: int) -> None:
        layer = self.session.layers[slot]
        self.set_preset_switching_trigger(
            slot,
            step_choice(
                PRESET_SWITCHING_TRIGGERS, layer.preset_switching_trigger, delta
            ),
        )

    def set_preset_switching_trigger(
        self, slot: str, trigger: PresetSwitchingTrigger
    ) -> None:
        layer = self.session.layers[slot]
        previous = layer.preset_switching_trigger
        if trigger == previous:
            return
        if "timeline" in (trigger, previous) and waits_for_take(
            self.session, CHANGE_PRESETS, self._notify
        ):
            return
        if trigger == "timeline" and self._confirm_each_clip is not None:
            self._confirm_each_clip(
                slot, lambda: self._apply_preset_switching_trigger(slot, trigger)
            )
            return
        self._apply_preset_switching_trigger(slot, trigger)

    def _apply_preset_switching_trigger(
        self, slot: str, trigger: PresetSwitchingTrigger
    ) -> None:
        layer = self.session.layers[slot]
        previous = layer.preset_switching_trigger
        # Entering or leaving "timeline clip" moves presets between the list and
        # the clips, so it is one undo step with them. Otherwise a run of
        # steps folds into one, and one made during a take joins the take's.
        follows_clips = "timeline" in (trigger, previous)
        history = self._history
        recording = (
            nullcontext()
            if history is None or (history.pending and not follows_clips)
            else history.recording(
                f"Preset switching: {preset_switching_trigger_display(trigger)}",
                merge_key=None if follows_clips else ("change_presets", slot),
                scope=preset_list_scope(slot),
            )
        )
        with recording:
            layer.preset_switching_trigger = trigger
            layer.preset_switching = preset_switching_mode_for_trigger(
                layer.preset_switching_trigger
            )
            if previous == "off" or not layer.preset_list:
                # The preset chosen while no list plays stays the layer's
                # preset; once one does, browsing only previews.
                layer.layer_preset = layer.playlist.anchor
            if trigger == "timeline" and self._on_enter_each_clip is not None:
                self._on_enter_each_clip(slot, previous)
            if trigger == "off" and layer.layer_preset is not None:
                # Switching off: the layer plays its own preset again, from the
                # collection it browses when that holds it, else its own folder.
                home = layer.home_folder()
                layer.playlist = scan_preset_playlist(
                    layer.layer_preset, catalog=layer.playlist.catalog
                )
                if not isinstance(home, Path) and layer.playlist.is_in(home):
                    move_playlist_to(layer.playlist, home)
        self.refresh_preset_switching(slot)

    def refresh_preset_switching(self, slot: str) -> None:
        """Make the live layer follow its switching trigger, changed here or by undo."""
        layer = self.session.layers[slot]
        bindings = self._bindings()
        if bindings is not None:
            bindings.on_preset_switching_change(slot)
        if layer.preset_switching_trigger == "off" and layer.layer_preset is not None:
            self._publish_browse_preset(slot)

    def step_preset_duration(
        self, slot: str, *, forward: bool, large: bool = False
    ) -> None:
        step = 10.0 if large else 1.0
        delta = step if forward else -step
        self.set_preset_duration(
            slot, self.session.layers[slot].preset_duration + delta
        )

    def set_preset_duration(self, slot: str, seconds: float) -> None:
        layer = self.session.layers[slot]
        layer.preset_duration = max(
            PRESET_DURATION_MIN, min(PRESET_DURATION_MAX, float(seconds))
        )
        if (
            layer.preset_switching_trigger != "timeline"
            and layer.preset_list
            and len(layer.preset_list)
            < needed_preset_count(
                song_duration_sec=self.duration_sec,
                preset_duration=layer.preset_duration,
                trigger=layer.preset_switching_trigger,
            )
        ):
            self._notify(
                layer_notification(
                    self.session.layer_z_order,
                    slot,
                    "Preset list may need more presets",
                )
            )
        bindings = self._bindings()
        if bindings is not None:
            bindings.on_preset_switching_change(slot)

    def step_soft_cut_duration(
        self, slot: str, *, forward: bool, large: bool = False
    ) -> None:
        step = 10.0 if large else 1.0
        delta = step if forward else -step
        self.set_soft_cut_duration(
            slot, self.session.layers[slot].soft_cut_duration + delta
        )

    def set_soft_cut_duration(self, slot: str, seconds: float) -> None:
        layer = self.session.layers[slot]
        layer.soft_cut_duration = max(
            SOFT_CUT_DURATION_MIN, min(SOFT_CUT_DURATION_MAX, float(seconds))
        )
        bindings = self._bindings()
        if bindings is not None:
            bindings.on_preset_switching_change(slot)

    def step_easter_egg(self, slot: str, *, forward: bool, large: bool = False) -> None:
        step = 0.1 if large else 0.01
        delta = step if forward else -step
        self.set_easter_egg(slot, self.session.layers[slot].easter_egg + delta)

    def set_easter_egg(self, slot: str, value: float) -> None:
        layer = self.session.layers[slot]
        layer.easter_egg = clamp_easter_egg(value)
        bindings = self._bindings()
        if bindings is not None:
            bindings.on_preset_switching_change(slot)

    def step_preset_start_clean(self, slot: str, *, forward: bool) -> None:
        layer = self.session.layers[slot]
        if layer.preset_start_clean == forward:
            return
        layer.preset_start_clean = forward
        bindings = self._bindings()
        if bindings is not None:
            bindings.on_preset_switching_change(slot)

    def step_hard_cut_enabled(self, slot: str, *, forward: bool) -> None:
        layer = self.session.layers[slot]
        if layer.hard_cut_enabled == forward:
            return
        layer.hard_cut_enabled = forward
        bindings = self._bindings()
        if bindings is not None:
            bindings.on_preset_switching_change(slot)

    def step_hard_cut_duration(
        self, slot: str, *, forward: bool, large: bool = False
    ) -> None:
        step = 10.0 if large else 1.0
        delta = step if forward else -step
        self.set_hard_cut_duration(
            slot, self.session.layers[slot].hard_cut_duration + delta
        )

    def set_hard_cut_duration(self, slot: str, seconds: float) -> None:
        layer = self.session.layers[slot]
        layer.hard_cut_duration = max(
            HARD_CUT_DURATION_MIN, min(HARD_CUT_DURATION_MAX, float(seconds))
        )
        bindings = self._bindings()
        if bindings is not None:
            bindings.on_preset_switching_change(slot)

    def set_hard_cut_sensitivity(self, slot: str, value: float) -> None:
        layer = self.session.layers[slot]
        layer.hard_cut_sensitivity = max(
            HARD_CUT_SENSITIVITY_MIN, min(HARD_CUT_SENSITIVITY_MAX, float(value))
        )
        bindings = self._bindings()
        if bindings is not None:
            bindings.on_preset_switching_change(slot)

    def step_blend(self, slot: str, *, delta: int) -> None:
        layer = self.session.layers[slot]
        layer.blend_mode = step_choice(
            BLEND_MODES, layer.blend_mode, delta
        )

    def set_blend(self, slot: str, mode: BlendMode) -> None:
        self.session.layers[slot].blend_mode = mode

    def _recording_placement(
        self, slot: str, label: str, part: Hashable | None = None
    ) -> AbstractContextManager[object]:
        """One undo step for *slot*'s placement; a run on one *part* folds into
        one, and an edit made during a take joins the take's."""
        history = self._history
        if history is None or history.pending:
            return nullcontext()
        return history.recording(
            label,
            merge_key=None if part is None else ("placement", slot, part),
            scope=placement_scope(slot),
        )

    def set_placed(self, slot: str, placed: bool) -> None:
        """Draw *slot* in its box, or over the full frame. The box is kept. With
        split screen on this takes it out of the group, or puts it back."""
        if placing_renumbers(self.session, slot, placed) and waits_for_take(
            self.session, PLACE_VISUALIZER, self._notify
        ):
            return
        with self._recording_placement(
            slot, "Place visualizer" if placed else "Unplace visualizer"
        ):
            set_placed(self.session, slot, placed)

    def _set_box(self, slot: str, label: str, part: str, **changes: float) -> None:
        layer = self.session.layers[slot]
        with self._recording_placement(slot, label, part):
            layer.placement = clamp_placement(replace(layer.placement, **changes))

    def set_placement_x(self, slot: str, value: float) -> None:
        self._set_box(slot, "Move visualizer", "position", x=value)

    def set_placement_y(self, slot: str, value: float) -> None:
        self._set_box(slot, "Move visualizer", "position", y=value)

    def set_placement_width(self, slot: str, value: float) -> None:
        self._set_box(slot, "Resize visualizer", "size", width=value)

    def set_placement_height(self, slot: str, value: float) -> None:
        self._set_box(slot, "Resize visualizer", "size", height=value)

    def set_edge_softness(self, slot: str, pct: float) -> None:
        with self._recording_placement(slot, "Edge softness", "edge_softness"):
            self.session.layers[slot].edge_softness_pct = clamp_edge_softness_pct(pct)

    def step_stem(self, slot: str, *, delta: int) -> None:
        """Move to the next of the project's stems. Ones it would have to be
        separated to get are chosen from the list instead."""
        layer = self.session.layers[slot]
        self.set_stem(slot, step_choice(self.session.stem_sources, layer.stem, delta))

    def set_stem(self, slot: str, stem: StemSource) -> None:
        layer = self.session.layers[slot]
        if stem == layer.stem:
            return
        gain_changed = set_layer_stem(self.session.project, layer, stem)
        layer.effects = {}
        bindings = self._bindings()
        if bindings is not None:
            bindings.on_stem_change(slot, layer.stem)
            if gain_changed:
                bindings.on_audio_gain_change(slot, layer.audio_gain)

    def enter_solo(self, slot: str) -> None:
        """Show *slot* alone. Refused during a take, which it would hide."""
        if self.session.solo_slot == slot:
            return
        if waits_for_take(self.session, SOLO_LAYER, self._notify):
            return
        self.session.solo_slot = slot
        bindings = self._bindings()
        if bindings is not None:
            bindings.on_solo_change()

    def exit_solo(self, slot: str) -> None:
        if self.session.solo_slot != slot:
            return
        self.session.solo_slot = None
        bindings = self._bindings()
        if bindings is not None:
            bindings.on_solo_change()

    def set_audition(self, audition: LayerAudition | None) -> None:
        """Show one layer on its own, or the mix again with None."""
        if self.session.audition == audition:
            return
        self.session.audition = audition
        bindings = self._bindings()
        if bindings is not None:
            bindings.on_audition_change()

    def borrow_preset(self, slot: str, path: Path) -> None:
        """Play *path* alone on *slot*, lent to the preset browser while it has
        no layer of its own. The layer's session state does not change."""
        self.set_audition(LayerAudition(slot, borrowed=True))
        bindings = self._bindings()
        if bindings is not None:
            bindings.on_borrow_preset(slot, path)

    def end_borrow(self, slot: str, *, reload: bool = True) -> None:
        """Put *slot* back as it was before ``borrow_preset``. Without *reload*
        its preset is not loaded again, for a caller about to load another."""
        self.set_audition(None)
        bindings = self._bindings()
        if bindings is not None:
            bindings.on_borrow_end(slot, reload)

    def set_enabled(self, slot: str, enabled: bool) -> None:
        """Turn *slot* on or off: the one switch behind every control.

        Refused on a locked layer, and during a take, which the number keys
        play. Turning an armed layer off disarms it.
        """
        layer = self.session.layers[slot]
        if layer.enabled == enabled:
            return
        if layer.locked:
            label = layers_label(self.session, (slot,))
            self._notify(f"Unlock {label} to turn it on or off")
            return
        timeline = self.session.timeline
        if timeline.recording:
            self._notify(SWITCH_DURING_TAKE_REASON)
            return
        layer.enabled = enabled
        if not enabled:
            timeline.armed_slots.discard(slot)
        bindings = self._bindings()
        if bindings is not None:
            bindings.on_layer_enabled_change(slot, layer.enabled)

    def set_opacity(self, slot: str, pct: int) -> None:
        layer = self.session.layers[slot]
        layer.opacity_pct = max(0, min(100, pct))
        bindings = self._bindings()
        if bindings is not None:
            bindings.on_opacity_change(slot, layer.opacity_pct)

    def set_effect(
        self, slot: str, effect_id: str, driver_slug: str, pct: int
    ) -> None:
        layer = self.session.layers[slot]
        clamped = clamp_effect_pct(pct)
        if clamped == 0:
            drivers = layer.effects.get(effect_id)
            if drivers is not None:
                drivers.pop(driver_slug, None)
                if not drivers:
                    layer.effects.pop(effect_id, None)
        else:
            layer.effects.setdefault(effect_id, {})[driver_slug] = clamped
        bindings = self._bindings()
        if bindings is not None:
            bindings.on_opacity_change(slot, layer.opacity_pct)

    def _set_colour(self, slot: str, **changes: object) -> None:
        layer = self.session.layers[slot]
        layer.colour = replace(layer.colour, **changes)

    def set_colour_hue(self, slot: str, degrees: int) -> None:
        self._set_colour(slot, hue_deg=clamp_colour_hue_deg(degrees))

    def set_colour_saturation(self, slot: str, pct: int) -> None:
        self._set_colour(slot, saturation_pct=clamp_colour_saturation_pct(pct))

    def set_colour_tint(self, slot: str, rgb: tuple[int, int, int] | None) -> None:
        """Pull the layer's colours toward *rgb*, or drop the tint with None."""
        self._set_colour(slot, tint=rgb)

    def set_colour_tint_amount(self, slot: str, pct: int) -> None:
        if self.session.layers[slot].colour.tint is None:
            return
        self._set_colour(slot, tint_amount_pct=clamp_tint_amount_pct(pct))

    def set_audio_gain(self, slot: str, value: float) -> None:
        layer = self.session.layers[slot]
        layer.audio_gain = clamp_audio_gain(value)
        bindings = self._bindings()
        if bindings is not None:
            bindings.on_audio_gain_change(slot, layer.audio_gain)

    def set_mix_blend(self, slot: str, pct: float) -> None:
        """Feed the layer's preset *pct* percent of the full mix on top of its stem."""
        self.session.layers[slot].mix_blend_pct = clamp_mix_blend_pct(pct)
