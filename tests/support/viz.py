"""Shared visualizer and tuning-control helpers for unit tests."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path
from unittest.mock import MagicMock

import pygame

from cleave.config import (
    CleaveConfig,
    EditorConfig,
    LayerConfig,
    PathsConfig,
    RenderTextLayerConfig,
)
from cleave.config_schema.layers import DEFAULT_LAYER_SLOTS
from tests.support.config import TEST_LAYER_STEMS
from cleave.preset_playlist import PresetPlaylist
from cleave.timeline import TimelineLane, whole_song_lane
from cleave.viz.commands import command_by_id
from cleave.viz.controls import TuningControls
from cleave.viz.editor_mode_controls import is_preset_curation_mode
from cleave.viz.focus_nav import MainFocus
from cleave.viz.navigator import (
    LAYER_PAGE_EFFECTS,
    LAYER_PAGE_MILKDROP_PRESET,
    LAYER_PAGE_PRESET_LIST,
    layer_node_id,
    layer_page_node_id,
)
from cleave.viz.row_hotkeys import handle_row_hotkey
from cleave.viz.row_kinds import RowDescriptor, RowKind
from cleave.viz.row_spec import apply_field_action, apply_field_horizontal
from cleave.viz.shell_focus import ShellRegion
from cleave.viz.live_layer_bindings import LiveLayerBindings
from cleave.viz.session import (
    LayerRuntime,
    OverlaysRuntime,
    TimelineRuntime,
    TuningSession,
)
from cleave.viz.playback import PlaybackState
from cleave.viz.overlay_primitives import overlay_font as production_overlay_font
from cleave.viz.theme import TuningUiMetrics, tuning_ui_metrics
from cleave.viz.on_screen import LAYER_OFF, ON_SCREEN, OnScreen
from cleave.viz.tuning_view_state import TrackBlock, TuningViewState
from cleave.user_config import user_config_path


def baseline_tuning_ui_metrics() -> TuningUiMetrics:
    """Unscaled tuning metrics for layout tests that assume 14px spacing."""
    return tuning_ui_metrics(scale=1.0)


class StubMixPlayer:
    """Minimal MixPlayer stand-in for control tests (no SDL audio)."""

    def __init__(self, position_sec: float = 0.0) -> None:
        self._position_sec = position_sec
        self._audio_latency_sec = 0.0
        self._tap_latency_sec = 0.0
        self._paused = False
        self._click_only = False

    def start(self) -> None:
        pass

    def stop(self) -> None:
        pass

    def pause(self, on: bool) -> None:
        self._paused = on

    def seek(self, position_sec: float) -> None:
        self._position_sec = position_sec

    def set_audio_latency_sec(self, sec: float) -> None:
        self._audio_latency_sec = max(0.0, min(float(sec), 2.0))

    def set_tap_latency_sec(self, sec: float) -> None:
        self._tap_latency_sec = max(-0.25, min(float(sec), 0.75))

    def set_click_schedule(self, _schedule) -> None:
        pass

    def set_click_only(self, on: bool) -> None:
        self._click_only = on

    def file_position_sec(self) -> float:
        return self._position_sec

    def audible_position_sec(self) -> float:
        return max(0.0, self._position_sec - self._audio_latency_sec)

    def raw_audible_position_sec(self) -> float:
        return self._position_sec

    def tap_position_sec(self) -> float:
        if self._paused:
            return self.audible_position_sec()
        return max(0.0, self._position_sec - self._tap_latency_sec)

    def finished(self) -> bool:
        return False


DEFAULT_ACTIVE_CONFIG = Path("/tmp/projects/my-track/active.yaml")

_preset_root: Path | None = None


def use_preset_root(root: Path) -> None:
    """Set the preset folder the helpers build layers under (conftest gives each test its own)."""
    global _preset_root
    _preset_root = root


def scratch_preset_root() -> Path:
    """This test's own preset folder; nothing under it exists until the test writes it."""
    assert _preset_root is not None, "use_preset_root() runs from tests/conftest.py"
    return _preset_root


def keydown(key: int, *, mod: int = 0) -> pygame.event.Event:
    return pygame.event.Event(pygame.KEYDOWN, key=key, mod=mod)


def overlay_font() -> pygame.font.Font:
    return production_overlay_font(baseline_tuning_ui_metrics().font_size)


def make_playlist(name: str, count: int = 3) -> PresetPlaylist:
    current_dir = scratch_preset_root() / name
    paths = tuple(current_dir / f"preset-{i}.milk" for i in range(count))
    return PresetPlaylist(current_dir=current_dir, paths=paths, index=0)


_TRACK_DERIVED_KEYS = frozenset(
    {
        "preset_dir_label",
        "preset_label",
        "preset_list_labels",
        "preset_empty",
        "visible",
        "active_preset_list_index",
    }
)


def make_track_block(**kwargs) -> TrackBlock:
    """Build a TrackBlock for tests from LayerRuntime fields plus derived labels."""
    derived = {
        key: kwargs.pop(key) for key in list(kwargs) if key in _TRACK_DERIVED_KEYS
    }
    playlist = kwargs.pop("playlist", None)
    browse_floor = kwargs.pop("browse_floor", None)
    stem = kwargs.pop("stem", "drums")
    runtime = LayerRuntime(
        playlist=playlist if playlist is not None else make_playlist("layer"),
        browse_floor=(
            browse_floor if browse_floor is not None else scratch_preset_root() / "layer"
        ),
        stem=stem,
        **kwargs,
    )
    visible = derived.get("visible")
    if visible is None:
        visible = runtime.enabled
    return TrackBlock(
        runtime=runtime,
        preset_dir_label=derived.get("preset_dir_label", "dir"),
        preset_label=derived.get("preset_label", "preset.milk"),
        preset_list_labels=derived.get("preset_list_labels") or [],
        preset_empty=derived.get("preset_empty", False),
        on_screen=ON_SCREEN if visible else OnScreen(LAYER_OFF),
        switched_off=derived.get("switched_off", not runtime.enabled),
        active_preset_list_index=derived.get("active_preset_list_index"),
    )


def stub_playback_state() -> PlaybackState:
    return PlaybackState(player=StubMixPlayer())


def noop_layer_bindings(**overrides: Callable) -> LiveLayerBindings:
    base = LiveLayerBindings(
        on_preset_change=lambda _slot, _playlist: None,
        on_preset_reload=lambda _slot, _playlist: None,
        on_preset_switching_change=lambda _slot: None,
        on_switching_resume=lambda _slot: None,
        lock_preset_for_modal=lambda _slot: None,
        unlock_preset_after_modal=lambda _slot: None,
        on_stem_change=lambda _slot, _stem: None,
        on_opacity_change=lambda _slot, _pct: None,
        on_layer_enabled_change=lambda _slot, _enabled: None,
        on_rows_change=lambda: None,
        on_solo_change=lambda: None,
        on_audition_change=lambda: None,
        on_borrow_preset=lambda _slot, _path: None,
        on_borrow_end=lambda _slot, _reload: None,
        on_audio_gain_change=lambda _slot, _beat: None,
        on_seek=lambda _delta: None,
    )
    if overrides:
        return replace(base, **overrides)
    return base


def make_test_cfg(
    slots: tuple[str, ...] = ("layer_1", "layer_2"),
    *,
    preset_root: Path | None = None,
    config_path: Path | None = None,
) -> CleaveConfig:
    root = preset_root or scratch_preset_root()
    return CleaveConfig(
        paths=PathsConfig(preset_root=root, texture_paths=()),
        layers={
            slot: LayerConfig(
                preset=root / slot / "preset-0.milk",
                stem=TEST_LAYER_STEMS.get(slot, "drums"),
            )
            for slot in DEFAULT_LAYER_SLOTS
        },
        layer_z_order=list(slots),
        editor=EditorConfig(),
        config_path=config_path or Path("/tmp/test/cleave.config.yaml"),
        user_config_path=user_config_path(),
    )


def own_lanes(slots: Sequence[str]) -> dict[str, TimelineLane]:
    """One whole-song clip on each row, for layers that do not follow their stems."""
    return {slot: whole_song_lane() for slot in slots}


def make_controls(
    slots: tuple[str, ...] = ("layer_1", "layer_2"),
    *,
    follow_stem: bool = False,
    launch_config_path: Path | None = DEFAULT_ACTIVE_CONFIG,
    beat_times: tuple[float, ...] = (),
    bar_times: tuple[float, ...] = (),
    project_dir: Path | None = None,
    duration_sec: float = 120.0,
    signals=None,
    preset_root: Path | None = None,
    text_layers: Sequence[RenderTextLayerConfig] = (),
) -> TuningControls:
    preset_root = preset_root if preset_root is not None else scratch_preset_root()
    cfg = make_test_cfg(slots, preset_root=preset_root, config_path=launch_config_path or DEFAULT_ACTIVE_CONFIG)
    session = TuningSession(
        layer_z_order=list(slots),
        layers={
            slot: LayerRuntime(
                playlist=make_playlist(slot),
                browse_floor=preset_root / slot,
                stem=TEST_LAYER_STEMS.get(slot, "drums"),
                opacity_pct=50,
                follow_stem=follow_stem,
            )
            for slot in slots
        },
        timeline=TimelineRuntime(lanes={} if follow_stem else own_lanes(slots)),
        overlays=OverlaysRuntime(text_layers=list(text_layers)),
    )
    return TuningControls(
        session,
        cfg,
        preset_root=preset_root,
        playback=stub_playback_state(),
        duration_sec=duration_sec,
        project_dir=project_dir,
        launch_config_path=launch_config_path,
        beat_times=beat_times,
        bar_times=bar_times,
        signals=signals,
    )


_LAYER_COMMANDS = {
    RowKind.LAYER_MANAGEMENT_ADD: "layers.add",
    RowKind.LAYER_MANAGEMENT_DELETE: "layers.delete",
}

_PRESET_SWITCHING_PAGE_KINDS = frozenset(
    {
        RowKind.TRACK_PRESET_SWITCHING_TRIGGER,
        RowKind.TRACK_PRESET_DURATION,
        RowKind.TRACK_EASTER_EGG,
        RowKind.TRACK_SOFT_CUT_DURATION,
        RowKind.TRACK_HARD_CUT_ENABLED,
        RowKind.TRACK_HARD_CUT_DURATION,
        RowKind.TRACK_HARD_CUT_SENSITIVITY,
        RowKind.TRACK_PRESET_START_CLEAN,
    }
)
_PRESET_LIST_PAGE_KINDS = frozenset(
    {
        RowKind.TRACK_PRESET_LIST,
        RowKind.TRACK_PRESET_LIST_ITEM,
    }
)
_MILKDROP_PRESET_PAGE_KINDS = frozenset(
    {
        RowKind.TRACK_PRESET_DIR,
        RowKind.TRACK_PRESET,
    }
)
_EFFECTS_PAGE_KINDS = frozenset({RowKind.TRACK_MIXER_NOTE, RowKind.TRACK_EFFECT})


def layer_page_id_for_row(slot: str, kind: RowKind) -> str:
    """Navigator id of the page that shows *kind* for *slot*."""
    if kind in _MILKDROP_PRESET_PAGE_KINDS or kind in _PRESET_SWITCHING_PAGE_KINDS:
        return layer_page_node_id(slot, LAYER_PAGE_MILKDROP_PRESET)
    if kind in _PRESET_LIST_PAGE_KINDS:
        return layer_page_node_id(slot, LAYER_PAGE_PRESET_LIST)
    if kind in _EFFECTS_PAGE_KINDS:
        return layer_page_node_id(slot, LAYER_PAGE_EFFECTS)
    if kind is RowKind.MIXER_CHANNEL:
        return "layout.mixer"
    return layer_node_id(slot)


def press_layer_row(
    controls: TuningControls,
    descriptor: RowDescriptor,
    event: pygame.event.Event,
    runtime: object | None = None,
) -> bool:
    """Select the layer, focus this inspector row, and dispatch one key.

    The layer page showing the row is selected (Add Layer selects ``layers``). The shell
    region is the inspector. A runtime goes through ``dispatch_keydown``.
    Otherwise the inspector handles the key, then row hotkeys.
    """
    focus = controls.shell_focus
    command_id = _LAYER_COMMANDS.get(descriptor.kind)
    if descriptor.kind is RowKind.LAYER_MANAGEMENT_ADD:
        focus.selected_id = "layers"
        focus.inspector_cursor = None
        focus.inspector_command_id = command_id
    else:
        if descriptor.slot is not None:
            focus.selected_id = layer_page_id_for_row(descriptor.slot, descriptor.kind)
        if command_id is not None:
            focus.inspector_cursor = None
            focus.inspector_command_id = command_id
        else:
            focus.inspector_cursor = descriptor
            focus.inspector_command_id = None
    focus.region = ShellRegion.INSPECTOR
    if runtime is not None:
        from cleave.viz.input_dispatch import dispatch_keydown

        return dispatch_keydown(event, runtime)
    if controls.modal_active:
        return controls.handle_modal_keydown(event)
    if (
        not is_preset_curation_mode(controls.session.settings.editor_mode)
        and controls.handle_move_mode_keydown(event)
    ):
        return True
    if controls.inspector.handle_keydown(event):
        return True
    return controls.inspector.handle_hotkey(event)


def press_main_row(controls: TuningControls, event: pygame.event.Event) -> bool:
    """Apply the main cursor's row action.

    Field tests name a descriptor and press a key. The tuning tree no longer
    walks that list, so the helper applies the descriptor directly.
    """
    if controls.modal_host.active:
        return controls.handle_keydown(event)
    cursor = controls.focus_cursor
    if isinstance(cursor, MainFocus):
        desc = cursor.descriptor
        key = event.key
        if key in (
            pygame.K_LEFT,
            pygame.K_RIGHT,
            pygame.K_PAGEUP,
            pygame.K_PAGEDOWN,
        ):
            forward = key in (pygame.K_RIGHT, pygame.K_PAGEUP)
            large = key in (pygame.K_PAGEUP, pygame.K_PAGEDOWN)
            if apply_field_horizontal(controls, desc, forward, large):
                return True
        if key in (pygame.K_RETURN, pygame.K_KP_ENTER) and apply_field_action(
            controls, desc
        ):
            return True
        if handle_row_hotkey(controls, desc, event):
            return True
    return controls.handle_keydown(event)


def mutate_dirty(controls: TuningControls) -> None:
    controls.session.layers["layer_1"].opacity_pct = 60


def make_controls_with_manager(
    slots: tuple[str, ...] = ("layer_1",),
    *,
    can_add: bool = True,
    can_remove: bool = True,
    launch_config_path: Path | None = DEFAULT_ACTIVE_CONFIG,
) -> tuple[TuningControls, MagicMock]:
    preset_root = scratch_preset_root()
    cfg = make_test_cfg(slots, preset_root=preset_root, config_path=launch_config_path or DEFAULT_ACTIVE_CONFIG)
    session = TuningSession(
        layer_z_order=list(slots),
        layers={
            slot: LayerRuntime(
                playlist=make_playlist(slot),
                browse_floor=preset_root / slot,
                stem=TEST_LAYER_STEMS.get(slot, "drums"),
                opacity_pct=50,
                follow_stem=False,
            )
            for slot in slots
        },
        timeline=TimelineRuntime(lanes=own_lanes(slots)),
    )
    layer_manager = MagicMock()
    layer_manager.can_add.return_value = can_add
    layer_manager.can_remove.return_value = can_remove
    controls = TuningControls(
        session,
        cfg,
        preset_root=preset_root,
        playback=stub_playback_state(),
        duration_sec=120.0,
        launch_config_path=launch_config_path,
        layer_manager=layer_manager,
    )
    return controls, layer_manager


def save_now(controls: TuningControls) -> None:
    command_by_id("file.save").run(controls)
    assert not controls.modal_host.active


def choose_modal_option(controls: TuningControls, label: str) -> None:
    modal_view = controls.modal_host.view_state()
    assert modal_view is not None
    controls.modal_host.activate_option(modal_view.options.index(label))


def minimal_view_state(**kwargs: object) -> TuningViewState:
    defaults: dict[str, object] = {
        "layer_z_order": ("layer_1",),
        "tracks": {
            "layer_1": make_track_block(
                stem="drums",
                preset_dir_label="dir",
                preset_label="preset.milk",
                blend_mode="screen",
                opacity_pct=50,
                audio_gain=1.0,
                effects={},
            )
        },
        "paused": False,
        "position_sec": 0.0,
        "focus_cursor": MainFocus(RowDescriptor(RowKind.OVERLAYS_HEADER)),
        "move_mode_slot": None,
        "notification_message": None,
        "notification_remaining_sec": 0.0,
    }
    defaults.update(kwargs)
    return TuningViewState(**defaults)  # type: ignore[arg-type]
