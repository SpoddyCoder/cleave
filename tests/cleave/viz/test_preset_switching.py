"""Tests for unified list-based preset switching."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, call, patch

from cleave.preset_playlist import PresetPlaylist
from cleave.projectm import ProjectM
from cleave.timeline import SlotCue, TimelineLane
from cleave.viz.layer import StemLayer
from cleave.viz.preset_switching import (
    EMPTY_PRESET_LIST_NOTIFICATION,
    active_auto_preset_path,
    advance_preset_switching,
    apply_preset_switching,
    load_manual_preset_clean,
    playing_switching_preset_path,
    switching_list_index,
)
from cleave.viz.session import LayerRuntime, TuningSession
from tests.support.preset_list import entries

_MILK = (
    Path("/tmp/presets/drums/a.milk"),
    Path("/tmp/presets/drums/b.milk"),
    Path("/tmp/presets/drums/c.milk"),
)
_LIST = entries(*_MILK)


def _stem_layer(*, paths: tuple[Path, ...] = _MILK, index: int = 0) -> StemLayer:
    playlist = PresetPlaylist(
        current_dir=Path("/tmp/presets/drums"), paths=paths, index=index
    )
    pm = ProjectM.__new__(ProjectM)
    pm.lock_preset = MagicMock()
    pm.set_hard_cut_enabled = MagicMock()
    pm.set_soft_cut_duration = MagicMock()
    pm.set_preset_duration = MagicMock()
    pm.set_hard_cut_duration = MagicMock()
    pm.set_hard_cut_sensitivity = MagicMock()
    pm.set_easter_egg = MagicMock()
    pm.set_preset_start_clean = MagicMock()
    pm.load_preset = MagicMock()
    return StemLayer(slot="layer_1", pm=pm, fbo=MagicMock(), playlist=playlist)


def _session(
    *,
    switching: str = "on",
    trigger: str = "timer",
    preset_list: list[str] | None = None,
    timeline_enabled: bool = False,
    duration: float = 30.0,
) -> TuningSession:
    runtime = LayerRuntime(
        playlist=PresetPlaylist(
            current_dir=Path("/tmp/presets/drums"),
            paths=_MILK,
            index=0,
        ),
        browse_floor=Path("/tmp/presets/drums"),
        stem="drums",
        preset_switching=switching,  # type: ignore[arg-type]
        preset_switching_trigger=trigger,  # type: ignore[arg-type]
        preset_list=list(preset_list if preset_list is not None else _LIST),
        preset_duration=duration,
    )
    session = TuningSession(layer_z_order=["layer_1"], layers={"layer_1": runtime})
    session.timeline.enabled = timeline_enabled
    return session


def _mock_projectm_playlist(
    *, paths: tuple[Path, ...] = _MILK, position: int = 0
) -> MagicMock:
    playlist = MagicMock()
    playlist.size.return_value = len(paths)
    playlist.get_position.return_value = position
    playlist.item.side_effect = (
        lambda index: paths[index] if 0 <= index < len(paths) else None
    )
    return playlist


def test_load_manual_preset_clean_forces_black_boot_then_restores() -> None:
    layer = _stem_layer()
    layer.playlist.load_into = MagicMock()
    load_manual_preset_clean(layer, preset_start_clean=False)
    assert layer.pm.set_preset_start_clean.call_args_list == [
        call(True),
        call(False),
    ]
    layer.playlist.load_into.assert_called_once_with(layer.pm, smooth=False)
    assert layer.auto_preset_path == _MILK[0].resolve()


def test_apply_off_locks_and_clears_playlist() -> None:
    layer = _stem_layer()
    mock_pl = MagicMock()
    layer.projectm_playlist = mock_pl
    layer.auto_preset_path = _MILK[2]
    apply_preset_switching(layer, mode="off", preset_list=_LIST)
    mock_pl.destroy.assert_called_once()
    assert layer.projectm_playlist is None
    assert layer.auto_preset_path is None
    assert layer.preset_rotation is None
    layer.pm.lock_preset.assert_called_with(True)


def test_apply_on_empty_list_notifies_and_holds() -> None:
    layer = _stem_layer()
    on_empty = MagicMock()
    apply_preset_switching(
        layer, mode="on", trigger="timer", preset_list=[], on_empty=on_empty
    )
    on_empty.assert_called_once()
    assert layer.preset_rotation is None
    layer.pm.lock_preset.assert_called_with(True)


@patch("cleave.viz.preset_switching.ProjectMPlaylist")
def test_apply_projectm_trigger_feeds_list(mock_playlist_cls: MagicMock) -> None:
    layer = _stem_layer()
    playlist = _mock_projectm_playlist()
    mock_playlist_cls.create.return_value = playlist
    apply_preset_switching(
        layer, mode="on", trigger="projectm", preset_list=_LIST
    )
    playlist.add_presets.assert_called_once_with(list(_MILK), allow_duplicates=True)
    playlist.set_shuffle.assert_called_once_with(False)
    assert layer.projectm_playlist is playlist
    assert layer.auto_preset_path == _MILK[0].resolve()
    layer.pm.lock_preset.assert_called_with(False)


@patch("cleave.viz.preset_switching.ProjectMPlaylist")
def test_apply_projectm_records_first_list_item_when_browse_not_in_list(
    mock_playlist_cls: MagicMock,
) -> None:
    layer = _stem_layer()
    listed = (
        Path("/tmp/user/presets/copy-a.milk"),
        Path("/tmp/user/presets/copy-b.milk"),
        Path("/tmp/user/presets/copy-c.milk"),
    )
    playlist = _mock_projectm_playlist(paths=listed)
    mock_playlist_cls.create.return_value = playlist
    apply_preset_switching(
        layer,
        mode="on",
        trigger="projectm",
        preset_list=entries(*listed),
    )
    assert layer.auto_preset_path == listed[0].resolve()
    layer.pm.load_preset.assert_called_with(listed[0].resolve(), smooth=False)


def test_apply_timer_trigger_builds_rotation() -> None:
    layer = _stem_layer()
    apply_preset_switching(
        layer, mode="on", trigger="timer", preset_list=_LIST
    )
    assert layer.projectm_playlist is None
    assert layer.preset_rotation is not None
    assert layer.preset_rotation.paths == _MILK
    layer.pm.lock_preset.assert_called_with(True)
    layer.pm.load_preset.assert_called()


def test_apply_timeline_trigger_indexes_list() -> None:
    layer = _stem_layer()
    session = _session(trigger="timeline", timeline_enabled=True)
    apply_preset_switching(
        layer,
        mode="on",
        trigger="timeline",
        preset_list=_LIST,
        session=session,
    )
    assert layer.projectm_playlist is None
    assert layer.preset_rotation is not None
    layer.pm.lock_preset.assert_called_with(True)


@patch("cleave.viz.preset_switching.ProjectMPlaylist")
def test_apply_projectm_trigger_works_with_timeline_enabled(
    mock_playlist_cls: MagicMock,
) -> None:
    layer = _stem_layer()
    playlist = _mock_projectm_playlist()
    mock_playlist_cls.create.return_value = playlist
    session = _session(trigger="projectm", timeline_enabled=True)
    apply_preset_switching(
        layer,
        mode="on",
        trigger="projectm",
        preset_list=_LIST,
        session=session,
    )
    assert layer.projectm_playlist is playlist
    layer.pm.lock_preset.assert_called_with(False)


def test_apply_timer_trigger_works_with_timeline_enabled() -> None:
    layer = _stem_layer()
    session = _session(trigger="timer", timeline_enabled=True)
    apply_preset_switching(
        layer,
        mode="on",
        trigger="timer",
        preset_list=_LIST,
        session=session,
    )
    assert layer.projectm_playlist is None
    assert layer.preset_rotation is not None


def test_advance_timer_uses_floor_playhead() -> None:
    layer = _stem_layer()
    session = _session(trigger="timer", duration=10.0)
    apply_preset_switching(
        layer,
        mode="on",
        trigger="timer",
        preset_list=_LIST,
        preset_duration=10.0,
        session=session,
    )
    layer.pm.load_preset.reset_mock()
    advance_preset_switching(session, {"layer_1": layer}, 0.0)
    layer.pm.load_preset.assert_not_called()
    advance_preset_switching(session, {"layer_1": layer}, 10.0)
    layer.pm.load_preset.assert_called_once()
    assert layer.list_switch_index == 1


def test_advance_timeline_plays_each_clips_preset() -> None:
    layer = _stem_layer()
    session = _session(trigger="timeline", timeline_enabled=True)
    session.timeline.lanes["layer_1"] = TimelineLane(
        baseline=0.0,
        cues=(
            SlotCue(t=1.0, level=1.0, preset=_LIST[0]),
            SlotCue(t=2.0, level=0.0),
            SlotCue(t=3.0, level=1.0, preset=_LIST[1]),
            SlotCue(t=4.0, level=0.0),
            SlotCue(t=5.0, level=1.0, preset=_LIST[2]),
        ),
    )
    apply_preset_switching(
        layer,
        mode="on",
        trigger="timeline",
        preset_list=_LIST,
        session=session,
    )
    layer.pm.load_preset.reset_mock()
    # Before first on-section: stay on list[0].
    advance_preset_switching(session, {"layer_1": layer}, 0.5)
    layer.pm.load_preset.assert_not_called()
    assert layer.list_switch_index == 0
    assert layer.auto_preset_path == _MILK[0].resolve()
    # First clip: its own preset, list[0].
    advance_preset_switching(session, {"layer_1": layer}, 1.5)
    layer.pm.load_preset.assert_not_called()
    assert layer.list_switch_index == 0
    assert layer.auto_preset_path == _MILK[0].resolve()
    # Second on-section: list[1].
    advance_preset_switching(session, {"layer_1": layer}, 3.5)
    layer.pm.load_preset.assert_called_once()
    assert layer.list_switch_index == 1
    assert layer.auto_preset_path == _MILK[1].resolve()
    # Third (last) on-section: list[2], not wrapped to list[0].
    layer.pm.load_preset.reset_mock()
    advance_preset_switching(session, {"layer_1": layer}, 5.5)
    layer.pm.load_preset.assert_called_once()
    assert layer.list_switch_index == 2
    assert layer.auto_preset_path == _MILK[2].resolve()


def test_advance_timeline_counts_an_opening_clip_as_the_first() -> None:
    layer = _stem_layer()
    session = _session(trigger="timeline", timeline_enabled=True)
    session.timeline.lanes["layer_1"] = TimelineLane(
        baseline=0.0,
        cues=(
            SlotCue(t=0.0, level=1.0, preset=_LIST[0]),
            SlotCue(t=2.0, level=0.0),
            SlotCue(t=3.0, level=1.0, preset=_LIST[1]),
        ),
    )
    apply_preset_switching(
        layer,
        mode="on",
        trigger="timeline",
        preset_list=_LIST,
        session=session,
    )
    layer.pm.load_preset.reset_mock()
    advance_preset_switching(session, {"layer_1": layer}, 1.0)
    layer.pm.load_preset.assert_not_called()
    assert layer.list_switch_index == 0
    # The clip after the opening one plays list[1], not list[0] again.
    advance_preset_switching(session, {"layer_1": layer}, 3.5)
    layer.pm.load_preset.assert_called_once()
    assert layer.list_switch_index == 1
    assert layer.auto_preset_path == _MILK[1].resolve()


def test_advance_timeline_skips_when_timeline_disabled() -> None:
    layer = _stem_layer()
    session = _session(trigger="timeline", timeline_enabled=False)
    session.timeline.lanes["layer_1"] = TimelineLane(
        baseline=0.0,
        cues=(
            SlotCue(t=1.0, level=1.0),
            SlotCue(t=2.0, level=0.0),
            SlotCue(t=3.0, level=1.0),
        ),
    )
    apply_preset_switching(
        layer,
        mode="on",
        trigger="timeline",
        preset_list=_LIST,
        session=session,
    )
    layer.pm.load_preset.reset_mock()
    advance_preset_switching(session, {"layer_1": layer}, 1.5)
    layer.pm.load_preset.assert_not_called()
    assert layer.list_switch_index == 0


def test_advance_timer_works_with_timeline_enabled() -> None:
    layer = _stem_layer()
    session = _session(trigger="timer", timeline_enabled=True, duration=10.0)
    apply_preset_switching(
        layer,
        mode="on",
        trigger="timer",
        preset_list=_LIST,
        preset_duration=10.0,
        session=session,
    )
    layer.pm.load_preset.reset_mock()
    advance_preset_switching(session, {"layer_1": layer}, 10.0)
    layer.pm.load_preset.assert_called_once()
    assert layer.list_switch_index == 1


def test_advance_skips_when_switching_off() -> None:
    layer = _stem_layer()
    session = _session(switching="off")
    advance_preset_switching(session, {"layer_1": layer}, 100.0)
    layer.pm.load_preset.assert_not_called()


def test_apply_clears_switching_paused() -> None:
    layer = _stem_layer()
    layer.switching_paused = True
    apply_preset_switching(layer, mode="off", preset_list=_LIST)
    assert layer.switching_paused is False

    layer.switching_paused = True
    on_empty = MagicMock()
    apply_preset_switching(
        layer,
        mode="on",
        trigger="timer",
        preset_list=[],
        on_empty=on_empty,
    )
    on_empty.assert_called_once()
    assert layer.switching_paused is False

    layer.switching_paused = True
    apply_preset_switching(
        layer, mode="on", trigger="timer", preset_list=_LIST
    )
    assert layer.switching_paused is True
    apply_preset_switching(
        layer, mode="on", trigger="timer", preset_list=_LIST, resume=True
    )
    assert layer.switching_paused is False


def test_list_edit_while_previewing_rebuilds_without_loading() -> None:
    layer = _stem_layer()
    apply_preset_switching(layer, mode="on", trigger="timer", preset_list=_LIST)
    layer.list_switch_index = 2
    layer.switching_paused = True
    layer.pm.load_preset.reset_mock()
    apply_preset_switching(
        layer, mode="on", trigger="timer", preset_list=_LIST[:2]
    )
    layer.pm.load_preset.assert_not_called()
    assert layer.preset_rotation is not None
    assert layer.preset_rotation.paths == _MILK[:2]
    assert switching_list_index(layer) == 0

    apply_preset_switching(
        layer, mode="on", trigger="timer", preset_list=_LIST[:2], resume=True
    )
    layer.pm.load_preset.assert_called_once_with(_MILK[0], smooth=False)


def test_advance_while_paused_moves_index_without_loading() -> None:
    layer = _stem_layer()
    session = _session(trigger="timer", duration=10.0)
    apply_preset_switching(
        layer,
        mode="on",
        trigger="timer",
        preset_list=_LIST,
        preset_duration=10.0,
        session=session,
    )
    layer.switching_paused = True
    layer.playlist = PresetPlaylist(
        current_dir=Path("/tmp/presets/drums"), paths=_MILK, index=2
    )
    layer.pm.load_preset.reset_mock()
    advance_preset_switching(session, {"layer_1": layer}, 10.0)
    assert layer.list_switch_index == 1
    layer.pm.load_preset.assert_not_called()
    assert layer.switching_paused is True


def test_advance_timeline_while_paused_moves_index_without_loading() -> None:
    layer = _stem_layer()
    session = _session(trigger="timeline", timeline_enabled=True)
    session.timeline.lanes["layer_1"] = TimelineLane(
        baseline=0.0,
        cues=(
            SlotCue(t=1.0, level=1.0, preset=_LIST[0]),
            SlotCue(t=2.0, level=0.0),
            SlotCue(t=3.0, level=1.0, preset=_LIST[1]),
        ),
    )
    apply_preset_switching(
        layer,
        mode="on",
        trigger="timeline",
        preset_list=_LIST,
        session=session,
    )
    layer.switching_paused = True
    layer.pm.load_preset.reset_mock()
    advance_preset_switching(session, {"layer_1": layer}, 3.5)
    assert layer.list_switch_index == 1
    layer.pm.load_preset.assert_not_called()


def test_playing_switching_preset_path_uses_browse_while_paused() -> None:
    layer = _stem_layer(index=1)
    layer.switching_paused = True
    layer.auto_preset_path = _MILK[0].resolve()
    layer.projectm_playlist = _mock_projectm_playlist(position=2)
    assert playing_switching_preset_path(layer) == _MILK[1].resolve()
    assert active_auto_preset_path(layer) == _MILK[1].resolve()


def test_active_auto_preset_path_prefers_auto() -> None:
    layer = _stem_layer()
    layer.auto_preset_path = _MILK[2].resolve()
    assert active_auto_preset_path(layer) == _MILK[2].resolve()


def test_playing_switching_preset_path_prefers_playlist_position() -> None:
    layer = _stem_layer()
    layer.auto_preset_path = _MILK[0].resolve()
    layer.projectm_playlist = _mock_projectm_playlist(position=2)
    assert playing_switching_preset_path(layer) == _MILK[2].resolve()
    assert active_auto_preset_path(layer) == _MILK[2].resolve()


def test_empty_notification_constant() -> None:
    assert "list" in EMPTY_PRESET_LIST_NOTIFICATION.lower()


def test_layer_notification_uses_panel_number() -> None:
    from cleave.viz.preset_switching import layer_notification

    assert (
        layer_notification(
            ["layer_3", "layer_1"],
            "layer_1",
            EMPTY_PRESET_LIST_NOTIFICATION,
        )
        == "Layer 2: No presets in switching list"
    )


@patch("cleave.viz.preset_switching.ProjectMPlaylist")
def test_apply_projectm_starts_at_first_item_not_browse_preset(
    mock_playlist_cls: MagicMock,
) -> None:
    layer = _stem_layer(index=1)
    playlist = _mock_projectm_playlist()
    mock_playlist_cls.create.return_value = playlist
    apply_preset_switching(
        layer, mode="on", trigger="projectm", preset_list=_LIST
    )
    playlist.set_position.assert_called_once_with(0, hard_cut=True)
    assert layer.auto_preset_path == _MILK[0].resolve()


@patch("cleave.viz.preset_switching.ProjectMPlaylist")
def test_apply_projectm_list_edit_keeps_playing_item(
    mock_playlist_cls: MagicMock,
) -> None:
    layer = _stem_layer()
    layer.projectm_playlist = _mock_projectm_playlist(position=2)
    layer.auto_preset_path = _MILK[2].resolve()
    playlist = _mock_projectm_playlist()
    mock_playlist_cls.create.return_value = playlist
    apply_preset_switching(
        layer, mode="on", trigger="projectm", preset_list=_LIST
    )
    playlist.set_position.assert_called_once_with(2, hard_cut=True)


def test_apply_timer_starts_at_first_item_not_browse_preset() -> None:
    layer = _stem_layer(index=2)
    apply_preset_switching(
        layer, mode="on", trigger="timer", preset_list=_LIST
    )
    assert layer.preset_rotation is not None
    assert layer.preset_rotation.path_for(0) == _MILK[0]
    layer.pm.load_preset.assert_called_with(_MILK[0], smooth=False)
    assert switching_list_index(layer) == 0


def test_switching_list_index_follows_timer_while_paused() -> None:
    layer = _stem_layer()
    session = _session(trigger="timer", duration=10.0)
    apply_preset_switching(
        layer,
        mode="on",
        trigger="timer",
        preset_list=_LIST,
        preset_duration=10.0,
    )
    layer.switching_paused = True
    advance_preset_switching(session, {"layer_1": layer}, 25.0)
    assert switching_list_index(layer) == 2


def _timer_layer(soft_cut: float) -> tuple[StemLayer, TuningSession]:
    layer = _stem_layer()
    session = _session(trigger="timer", duration=10.0)
    session.layers["layer_1"].soft_cut_duration = soft_cut
    apply_preset_switching(
        layer,
        mode="on",
        trigger="timer",
        preset_list=_LIST,
        preset_duration=10.0,
        soft_cut_duration=soft_cut,
    )
    layer.pm.load_preset.reset_mock()
    return layer, session


def test_timer_switches_blend_over_the_soft_cut_length() -> None:
    layer, session = _timer_layer(3.0)
    layer.pm.set_soft_cut_duration.assert_called_with(3.0)
    advance_preset_switching(session, {"layer_1": layer}, 10.5)
    layer.pm.load_preset.assert_called_once_with(_MILK[1], smooth=True)


def test_timer_switches_cut_with_no_soft_cut_length() -> None:
    layer, session = _timer_layer(0.0)
    advance_preset_switching(session, {"layer_1": layer}, 10.0)
    layer.pm.load_preset.assert_called_once_with(_MILK[1], smooth=False)


def test_seeking_past_a_timer_blend_loads_at_once() -> None:
    layer, session = _timer_layer(3.0)
    advance_preset_switching(session, {"layer_1": layer}, 24.0)
    layer.pm.load_preset.assert_called_once_with(_MILK[2], smooth=False)


def test_each_clip_blends_use_the_layers_soft_cut_length() -> None:
    layer = _stem_layer()
    apply_preset_switching(
        layer,
        mode="on",
        trigger="timeline",
        preset_list=_LIST,
        soft_cut_duration=4.0,
    )
    layer.pm.set_soft_cut_duration.assert_called_with(4.0)


def _butted_layer(cut: str | None) -> tuple[StemLayer, TuningSession]:
    """Two touching clips, the second cutting in with ``cut``, then a gap."""
    layer = _stem_layer()
    session = _session(trigger="timeline", timeline_enabled=True)
    session.layers["layer_1"].soft_cut_duration = 3.0
    session.timeline.lanes["layer_1"] = TimelineLane(
        baseline=0.0,
        cues=(
            SlotCue(t=1.0, level=1.0, preset=_LIST[0]),
            SlotCue(t=10.0, level=1.0, recast=True, cut=cut, preset=_LIST[1]),
            SlotCue(t=20.0, level=0.0),
            SlotCue(t=25.0, level=1.0, cut=cut, preset=_LIST[2]),
        ),
    )
    apply_preset_switching(
        layer,
        mode="on",
        trigger="timeline",
        preset_list=_LIST,
        session=session,
    )
    layer.pm.load_preset.reset_mock()
    layer.pm.set_preset_start_clean.reset_mock()
    return layer, session


def test_a_soft_cut_between_touching_clips_blends_presets() -> None:
    layer, session = _butted_layer("soft")
    session.layers["layer_1"].preset_start_clean = True
    advance_preset_switching(session, {"layer_1": layer}, 10.0)
    layer.pm.load_preset.assert_called_once_with(_MILK[1], smooth=True)
    layer.pm.set_preset_start_clean.assert_called_with(False)


def test_a_soft_cut_after_a_gap_still_cuts() -> None:
    layer, session = _butted_layer("soft")
    advance_preset_switching(session, {"layer_1": layer}, 25.0)
    layer.pm.load_preset.assert_called_once_with(_MILK[2], smooth=False)


def test_a_hard_cut_between_touching_clips_cuts() -> None:
    layer, session = _butted_layer("hard")
    advance_preset_switching(session, {"layer_1": layer}, 10.0)
    layer.pm.load_preset.assert_called_once_with(_MILK[1], smooth=False)


def test_seeking_past_a_soft_cut_blend_loads_at_once() -> None:
    layer, session = _butted_layer("soft")
    advance_preset_switching(session, {"layer_1": layer}, 15.0)
    layer.pm.load_preset.assert_called_once_with(_MILK[1], smooth=False)
