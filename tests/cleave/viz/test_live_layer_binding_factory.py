"""Tests for live layer binding factory and notification sink."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from cleave.preset_playlist import PresetPlaylist
from cleave.projectm import ProjectM
from cleave.timeline import SlotCue, TimelineLane
from cleave.viz.layer import StemLayer
from cleave.viz.preset_switching import (
    advance_preset_switching,
    apply_preset_switching,
)
from cleave.viz.live_layer_binding_factory import (
    LiveLayerBindingContext,
    LiveLayerBindingsFactory,
    solo_audio_source,
    sync_mix_player_solo,
)
from cleave.viz.live_layer_bindings import LiveLayerBindings
from cleave.viz.stack_bindings import StackBindings
from cleave.viz.session import LayerRuntime, TuningSession
from tests.support.viz import make_test_cfg, stub_playback_state
from tests.support.preset_list import entries

_FACTORY = "cleave.viz.live_layer_binding_factory"
_MILK = (
    Path("/tmp/presets/layer_1/a.milk"),
    Path("/tmp/presets/layer_1/b.milk"),
)


def _session(*, preset_list: list[str] | None = None) -> TuningSession:
    playlist = PresetPlaylist(
        current_dir=Path("/tmp/presets/layer_1"),
        paths=_MILK,
        index=0,
    )
    return TuningSession(
        layer_z_order=["layer_1"],
        layers={
            "layer_1": LayerRuntime(
                playlist=playlist,
                browse_floor=Path("/tmp/presets/layer_1"),
                stem="drums",
                preset_switching="on",
                preset_switching_trigger="projectm",
                preset_list=list(
                    preset_list
                    if preset_list is not None
                    else entries(*_MILK)
                ),
            )
        },
    )


def _layer(session: TuningSession) -> StemLayer:
    pm = ProjectM.__new__(ProjectM)
    pm.lock_preset = MagicMock()
    pm.load_preset = MagicMock()
    pm.set_preset_start_clean = MagicMock()
    pm.set_hard_cut_enabled = MagicMock()
    pm.set_soft_cut_duration = MagicMock()
    pm.flush_pcm = MagicMock()
    pm.set_audio_gain = MagicMock()
    pm._pcm_channels = 2
    return StemLayer(
        slot="layer_1",
        pm=pm,
        fbo=MagicMock(),
        playlist=session.layers["layer_1"].playlist,
    )


def _make_factory(
    *, preset_list: list[str] | None = None
) -> tuple[LiveLayerBindingContext, LiveLayerBindingsFactory, StemLayer]:
    session = _session(preset_list=preset_list)
    layer = _layer(session)
    cfg = make_test_cfg(("layer_1",))
    ctx = LiveLayerBindingContext(
        session=session,
        cfg=cfg,
        project_dir=Path("/tmp/project"),
        layers_by_slot={"layer_1": layer},
        layers=[layer],
        playback=stub_playback_state(),
        duration_sec=120.0,
        signals=None,
        effect_runtime=MagicMock(),
    )
    return ctx, LiveLayerBindingsFactory(ctx), layer


def _invoke_on_empty(*_args, on_empty=None, **_kwargs) -> None:
    if on_empty is not None:
        on_empty()


def test_layer_bindings_and_post_fx_shapes() -> None:
    _ctx, factory, _layer = _make_factory()
    layer_bindings = factory.layer_bindings()
    post_fx = factory.stack_bindings()
    assert isinstance(layer_bindings, LiveLayerBindings)
    assert isinstance(post_fx, StackBindings)
    assert layer_bindings.on_preset_change == factory.on_preset_change
    assert layer_bindings.on_switching_resume == factory.on_switching_resume
    assert layer_bindings.on_seek == factory.on_seek
    assert post_fx.on_highlight_rolloff_per_layer_change == (
        factory.on_highlight_rolloff_per_layer_change
    )
    assert post_fx.is_paused == factory.is_paused


def test_notification_sink_is_settable_and_read_at_call_time() -> None:
    ctx, factory, _layer = _make_factory()
    seen: list[str] = []
    bindings = factory.layer_bindings()
    with patch(f"{_FACTORY}.apply_preset_switching", side_effect=_invoke_on_empty):
        bindings.on_preset_switching_change("layer_1")
        assert seen == []
        ctx.notification_sink = seen.append
        bindings.on_preset_switching_change("layer_1")
    assert seen == ["Visualizer 1: No presets in switching list"]


def test_empty_list_notify_skips_in_curation_mode() -> None:
    ctx, factory, _layer = _make_factory()
    ctx.session.settings.editor_mode = "preset_curation"
    seen: list[str] = []
    ctx.notification_sink = seen.append
    with patch(f"{_FACTORY}.apply_preset_switching", side_effect=_invoke_on_empty):
        factory.layer_bindings().on_preset_switching_change("layer_1")
    assert seen == []


def test_is_paused_reads_playback() -> None:
    ctx, factory, _layer = _make_factory()
    is_paused = factory.stack_bindings().is_paused
    assert is_paused is not None
    assert is_paused() is False
    ctx.playback.paused = True
    assert is_paused() is True


def test_on_save_config_writes_snapshot_and_returns_name() -> None:
    _ctx, factory, _layer = _make_factory()
    path = Path("/tmp/project/active.yaml")
    with patch(f"{_FACTORY}.write_session_snapshot") as mock_write:
        with patch(f"{_FACTORY}.sync_project_textures") as mock_sync:
            result = factory.on_save_config(path)
    assert result == "active.yaml"
    mock_write.assert_called_once()
    mock_sync.assert_called_once()


def test_browse_while_switching_on_pauses_and_toasts_once() -> None:
    ctx, factory, layer = _make_factory()
    seen: list[str] = []
    ctx.notification_sink = seen.append
    playlist = layer.playlist
    with patch(f"{_FACTORY}.apply_preset_switching") as mock_apply:
        factory.on_preset_change("layer_1", playlist)
        assert layer.switching_paused is True
        layer.pm.lock_preset.assert_called_with(True)
        layer.pm.set_hard_cut_enabled.assert_called_with(False)
        mock_apply.assert_not_called()
        assert seen == [
            "Visualizer 1: Previewing presets - preset switching is paused. Use the button to resume it."
        ]
        playlist.next()
        factory.on_preset_change("layer_1", playlist)
    assert layer.switching_paused is True
    assert seen == [
        "Visualizer 1: Previewing presets - preset switching is paused. Use the button to resume it."
    ]


def test_browse_while_timer_on_blocks_later_advance_load() -> None:
    ctx, factory, layer = _make_factory()
    runtime = ctx.session.layers["layer_1"]
    runtime.preset_switching_trigger = "timer"
    runtime.preset_duration = 10.0
    apply_preset_switching(
        layer,
        mode="on",
        trigger="timer",
        preset_list=runtime.preset_list,
        preset_duration=10.0,
        session=ctx.session,
    )
    factory.on_preset_change("layer_1", layer.playlist)
    assert layer.switching_paused is True
    assert layer.auto_preset_path == _MILK[0].resolve()
    layer.pm.load_preset.reset_mock()
    advance_preset_switching(ctx.session, {"layer_1": layer}, 10.0)
    assert layer.list_switch_index == 1
    layer.pm.load_preset.assert_not_called()
    assert layer.auto_preset_path == _MILK[0].resolve()


def test_browse_on_each_clip_blocks_later_advance_load() -> None:
    ctx, factory, layer = _make_factory()
    runtime = ctx.session.layers["layer_1"]
    runtime.preset_switching_trigger = "timeline"
    runtime.follow_stem = False
    ctx.session.timeline.lanes["layer_1"] = TimelineLane(
        baseline=0.0,
        cues=(
            SlotCue(t=1.0, level=1.0, preset=runtime.preset_list[0]),
            SlotCue(t=2.0, level=0.0),
            SlotCue(t=3.0, level=1.0, preset=runtime.preset_list[1]),
        ),
    )
    apply_preset_switching(
        layer,
        mode="on",
        trigger="timeline",
        preset_list=runtime.preset_list,
        session=ctx.session,
    )
    factory.on_preset_change("layer_1", layer.playlist)
    assert layer.switching_paused is True
    layer.pm.load_preset.reset_mock()
    advance_preset_switching(ctx.session, {"layer_1": layer}, 3.5)
    assert layer.list_switch_index == 1
    layer.pm.load_preset.assert_not_called()


def test_on_switching_resume_reapplies_switching() -> None:
    ctx, factory, layer = _make_factory()
    layer.switching_paused = True
    seen: list[str] = []
    ctx.notification_sink = seen.append
    with patch(f"{_FACTORY}.apply_preset_switching") as mock_apply:
        factory.on_switching_resume("layer_1")
    mock_apply.assert_called_once()
    assert mock_apply.call_args.kwargs["resume"] is True
    assert mock_apply.call_args.kwargs["mode"] == "on"
    assert mock_apply.call_args.kwargs["trigger"] == "projectm"
    assert seen == ["Visualizer 1: Preset switching resumed from previous position."]


def test_on_preset_change_clears_auto_when_directory_has_no_presets() -> None:
    empty = PresetPlaylist(
        current_dir=Path("/tmp/presets/empty"),
        paths=(),
        index=0,
    )
    ctx, factory, layer = _make_factory()
    ctx.session.layers["layer_1"].preset_switching = "off"
    layer.auto_preset_path = _MILK[1]
    factory.on_preset_change("layer_1", empty)
    assert layer.auto_preset_path is None
    assert layer.switching_paused is False

    ctx, factory, layer = _make_factory()
    layer.auto_preset_path = _MILK[1]
    factory.on_preset_change("layer_1", empty)
    assert layer.auto_preset_path is None
    assert layer.switching_paused is True


def test_browsing_with_an_empty_list_is_not_a_preview() -> None:
    ctx, factory, layer = _make_factory()
    seen: list[str] = []
    ctx.notification_sink = seen.append
    ctx.session.layers["layer_1"].preset_list = []
    factory.on_preset_change("layer_1", layer.playlist)
    assert layer.switching_paused is False
    assert seen == []


def test_on_preset_change_mode_off_clears_pause() -> None:
    ctx, factory, layer = _make_factory()
    ctx.session.layers["layer_1"].preset_switching = "off"
    layer.switching_paused = True
    factory.on_preset_change("layer_1", layer.playlist)
    assert layer.switching_paused is False
    layer.pm.lock_preset.assert_called_with(True)


def test_unlock_preset_after_modal_stays_locked_while_paused() -> None:
    _ctx, factory, layer = _make_factory()
    layer.switching_paused = True
    layer.pm.lock_preset.reset_mock()
    factory.unlock_preset_after_modal("layer_1")
    layer.pm.lock_preset.assert_called_once_with(True)


def test_solo_audio_source_and_mix_player_sync() -> None:
    session = _session()
    mix = MagicMock()
    assert solo_audio_source(session) is None
    sync_mix_player_solo(session, mix)
    mix.set_solo_source.assert_called_once_with(None)
    session.solo_slot = "layer_1"
    assert solo_audio_source(session) == "drums"
    sync_mix_player_solo(session, mix)
    mix.set_solo_source.assert_called_with("drums")


def _stateful_projectm_playlist(paths: tuple[Path, ...]) -> MagicMock:
    playlist = MagicMock()
    state = {"position": 0}
    playlist.size.return_value = len(paths)
    playlist.get_position.side_effect = lambda: state["position"]
    playlist.set_position.side_effect = (
        lambda index, hard_cut=False: state.update(position=index)
    )
    playlist.item.side_effect = (
        lambda index: paths[index] if 0 <= index < len(paths) else None
    )
    return playlist


def _stub_projectm_timing(layer: StemLayer) -> None:
    for name in (
        "set_preset_duration",
        "set_soft_cut_duration",
        "set_easter_egg",
        "set_hard_cut_duration",
        "set_hard_cut_sensitivity",
    ):
        setattr(layer.pm, name, MagicMock())


_THREE = (
    Path("/tmp/presets/layer_1/a.milk"),
    Path("/tmp/presets/layer_1/b.milk"),
    Path("/tmp/presets/layer_1/c.milk"),
)


@patch("cleave.viz.preset_switching.ProjectMPlaylist")
def test_resume_returns_to_list_item_playing_at_pause(
    mock_playlist_cls: MagicMock,
) -> None:
    from cleave.viz.preset_switching import switching_list_index

    mock_playlist_cls.create.side_effect = (
        lambda: _stateful_projectm_playlist(_THREE)
    )
    _ctx, factory, layer = _make_factory(preset_list=entries(*_THREE))
    _stub_projectm_timing(layer)
    factory.on_preset_switching_change("layer_1")
    layer.projectm_playlist.set_position(2)
    assert switching_list_index(layer) == 2

    browsed = PresetPlaylist(
        current_dir=Path("/tmp/presets/layer_1"), paths=_THREE, index=0
    )
    factory.on_preset_change("layer_1", browsed)
    assert layer.switching_paused is True
    assert switching_list_index(layer) == 2

    factory.on_switching_resume("layer_1")
    assert layer.switching_paused is False
    assert switching_list_index(layer) == 2
    assert layer.auto_preset_path == _THREE[2].resolve()


@patch("cleave.viz.preset_switching.ProjectMPlaylist")
def test_previewing_a_list_entry_then_editing_keeps_the_preview_and_schedule(
    mock_playlist_cls: MagicMock,
) -> None:
    from cleave.viz.preset_switching import switching_list_index

    mock_playlist_cls.create.side_effect = (
        lambda: _stateful_projectm_playlist(_THREE)
    )
    _ctx, factory, layer = _make_factory(preset_list=entries(*_THREE))
    _stub_projectm_timing(layer)
    factory.on_preset_switching_change("layer_1")
    layer.projectm_playlist.set_position(2)
    item = PresetPlaylist(
        current_dir=Path("/tmp/presets/layer_1"), paths=_THREE, index=0
    )
    factory.on_preset_change("layer_1", item)
    layer.pm.load_preset.reset_mock()

    factory.on_preset_switching_change("layer_1")
    assert layer.switching_paused is True
    assert layer.projectm_playlist is None
    layer.pm.load_preset.assert_not_called()
    assert switching_list_index(layer) == 2

    factory.on_switching_resume("layer_1")
    assert layer.switching_paused is False
    assert switching_list_index(layer) == 2


def test_reload_ends_the_preview_and_starts_the_list_afresh() -> None:
    _ctx, factory, layer = _make_factory()
    layer.switching_paused = True
    layer.resume_list_index = 1
    playlist = PresetPlaylist(
        current_dir=Path("/tmp/presets/layer_1"), paths=_MILK, index=1
    )
    with patch(f"{_FACTORY}.apply_preset_switching") as mock_apply:
        factory.on_preset_reload("layer_1", playlist)
    assert layer.switching_paused is False
    assert layer.resume_list_index is None
    assert layer.playlist is playlist
    mock_apply.assert_called_once()
    assert mock_apply.call_args.kwargs["resume"] is False


@patch("cleave.viz.preset_switching.ProjectMPlaylist")
def test_resume_returns_the_browse_folder_to_where_switching_ran(
    mock_playlist_cls: MagicMock,
) -> None:
    mock_playlist_cls.create.side_effect = (
        lambda: _stateful_projectm_playlist(_THREE)
    )
    ctx, factory, layer = _make_factory(preset_list=entries(*_THREE))
    _stub_projectm_timing(layer)
    runtime = ctx.session.layers["layer_1"]
    factory.on_preset_switching_change("layer_1")

    other = Path("/tmp/presets/other")
    runtime.playlist.replace_with(
        PresetPlaylist(current_dir=other, paths=(other / "x.milk",), index=0)
    )
    runtime.browse_floor = other
    factory.on_preset_change("layer_1", runtime.playlist)
    assert layer.switching_paused is True

    factory.on_switching_resume("layer_1")
    assert layer.switching_paused is False
    assert runtime.playlist.current_dir == Path("/tmp/presets/layer_1")
    assert runtime.playlist.paths == _MILK
    assert runtime.playlist.index == 0
    assert runtime.browse_floor == Path("/tmp/presets/layer_1")
    assert layer.playlist is runtime.playlist


def test_audition_change_redraws_and_keeps_the_full_mix_playing() -> None:
    from cleave.viz.session import LayerAudition

    ctx, factory, layer = _make_factory()
    ctx.mix_player = MagicMock()
    ctx.session.layers["layer_1"].enabled = False
    ctx.session.audition = LayerAudition("layer_1")
    with patch(f"{_FACTORY}.apply_effect_modifiers") as modifiers:
        factory.layer_bindings().on_audition_change()
    assert layer.fbo.enabled is True
    layer.pm.flush_pcm.assert_called_once_with()
    modifiers.assert_called_once()
    ctx.mix_player.set_solo_source.assert_not_called()
    assert solo_audio_source(ctx.session) is None


def _borrow(ctx, factory, path: Path) -> None:
    from cleave.viz.session import LayerAudition

    ctx.session.audition = LayerAudition("layer_1", borrowed=True)
    factory.on_borrow_preset("layer_1", path)


def _give_back(ctx, factory, *, reload: bool = True) -> None:
    ctx.session.audition = None
    factory.on_borrow_end("layer_1", reload)


_TRIAL = Path("/tmp/presets/other/x.milk")


def test_borrow_leaves_the_session_alone_and_gives_back_the_layers_preset() -> None:
    ctx, factory, layer = _make_factory()
    runtime = ctx.session.layers["layer_1"]
    runtime.preset_switching = "off"
    runtime.audio_gain = 7.5
    before = runtime.browse_snapshot()

    _borrow(ctx, factory, _TRIAL)
    layer.pm.load_preset.assert_called_with(_TRIAL, smooth=False)
    layer.pm.set_audio_gain.assert_called_with(
        ctx.session.project.default_audio_gain("full_mix")
    )
    assert runtime.browse_snapshot() == before
    assert layer.switching_paused is False
    # A gain edit waits, and a browse change does not play over the trial.
    runtime.audio_gain = 8.5
    layer.pm.set_audio_gain.reset_mock()
    layer.pm.load_preset.reset_mock()
    factory.on_audio_gain_change("layer_1", 8.5)
    factory.on_preset_change("layer_1", runtime.playlist)
    layer.pm.set_audio_gain.assert_not_called()
    layer.pm.load_preset.assert_not_called()

    _give_back(ctx, factory)
    layer.pm.set_audio_gain.assert_called_once_with(8.5)
    layer.pm.load_preset.assert_called_once_with(_MILK[0], smooth=False)


@pytest.mark.parametrize("trigger", ["timer", "timeline"])
def test_borrow_holds_song_time_switching_and_sets_it_going(trigger: str) -> None:
    ctx, factory, layer = _make_factory()
    notify = ctx.notification_sink = MagicMock()
    ctx.session.layers["layer_1"].preset_switching_trigger = trigger
    factory.on_preset_switching_change("layer_1")
    layer.list_switch_index = 1

    _borrow(ctx, factory, _TRIAL)
    assert layer.switching_paused and layer.paused_by_borrow
    layer.pm.load_preset.reset_mock()
    # A list edit meanwhile keeps the trial on screen.
    factory.on_preset_switching_change("layer_1")
    layer.pm.load_preset.assert_not_called()

    _give_back(ctx, factory)
    assert not layer.switching_paused and not layer.paused_by_borrow
    layer.pm.load_preset.assert_called_once_with(_MILK[1], smooth=False)
    notify.assert_not_called()


@patch("cleave.viz.preset_switching.ProjectMPlaylist")
def test_borrow_resumes_projectm_switching_where_it_was(mock_cls: MagicMock) -> None:
    mock_cls.create.side_effect = lambda: _stateful_projectm_playlist(_THREE)
    ctx, factory, layer = _make_factory(preset_list=entries(*_THREE))
    _stub_projectm_timing(layer)
    factory.on_preset_switching_change("layer_1")
    layer.projectm_playlist.set_position(2)
    _borrow(ctx, factory, _TRIAL)
    layer.pm.lock_preset.assert_called_with(True)
    _give_back(ctx, factory)
    layer.pm.lock_preset.assert_called_with(False)
    assert layer.projectm_playlist.get_position() == 2


def test_borrow_goes_back_to_a_preview() -> None:
    ctx, factory, layer = _make_factory()
    ctx.session.layers["layer_1"].preset_switching_trigger = "timer"
    factory.on_preset_switching_change("layer_1")
    factory.on_preset_change("layer_1", layer.playlist)
    assert layer.switching_paused
    _borrow(ctx, factory, _TRIAL)
    assert not layer.paused_by_borrow
    layer.pm.load_preset.reset_mock()
    _give_back(ctx, factory)
    assert layer.switching_paused
    layer.pm.load_preset.assert_called_once_with(_MILK[0], smooth=False)


def test_borrow_end_without_reload_leaves_the_next_preset_to_the_caller() -> None:
    ctx, factory, layer = _make_factory()
    ctx.session.layers["layer_1"].preset_switching_trigger = "timer"
    factory.on_preset_switching_change("layer_1")
    _borrow(ctx, factory, _TRIAL)
    layer.pm.load_preset.reset_mock()
    _give_back(ctx, factory, reload=False)
    layer.pm.load_preset.assert_not_called()
    assert not layer.switching_paused
    # The next browse starts a preview, as it would have before.
    factory.on_preset_change("layer_1", layer.playlist)
    assert layer.switching_paused and not layer.paused_by_borrow


def test_borrow_end_survives_a_reload_and_a_missing_layer() -> None:
    ctx, factory, layer = _make_factory()
    ctx.session.layers["layer_1"].preset_switching_trigger = "timer"
    factory.on_preset_switching_change("layer_1")
    _borrow(ctx, factory, _TRIAL)
    ctx.session.settings.editor_mode = "preset_curation"
    factory.on_preset_reload("layer_1", layer.playlist)
    _give_back(ctx, factory)
    assert not layer.switching_paused
    del ctx.layers_by_slot["layer_1"]
    factory.on_borrow_end("layer_1", True)
