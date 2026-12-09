"""Launch backdrop: projectM behind the pre-editor screens."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pygame
import pytest

from cleave.projectm import ProjectMLibraryError
from cleave.splash_preset import default_splash_preset
from cleave.viz import launch_backdrop as backdrop_mod
from cleave.viz.launch_backdrop import LAYER_NAME, LaunchBackdrop
from cleave.viz.loading import LoadingWindow, present_frame
from cleave.viz.theme import LaunchBackdrop as BackdropStyle


class _ReadyPick:
    ready = True
    preset: Path | None = None


@pytest.fixture(autouse=True)
def _no_random_pick():
    with patch.object(backdrop_mod, "SplashPick", _ReadyPick):
        yield


@pytest.fixture(autouse=True)
def _no_gl():
    with (
        patch.object(backdrop_mod, "glViewport"),
        patch.object(backdrop_mod, "glClearColor"),
        patch.object(backdrop_mod, "glClear"),
        patch.object(backdrop_mod, "reset_gl_for_projectm"),
    ):
        yield


def _compositor(width: int = 640, height: int = 360) -> MagicMock:
    compositor = MagicMock()
    fbo = MagicMock(width=width, height=height, fbo_id=7)
    compositor.create_layer_fbo.return_value = fbo
    return compositor


def _draw(backdrop: LaunchBackdrop, compositor: MagicMock, width: int, height: int) -> None:
    backdrop.render(compositor, width, height)
    backdrop.blend(compositor)


def _style(**kwargs) -> BackdropStyle:
    return BackdropStyle(**kwargs)


def test_default_style_plays_a_random_preset_at_thirty_percent() -> None:
    style = backdrop_mod.launch_backdrop()
    assert style.preset is None
    assert style.opacity == pytest.approx(0.3)


@patch.object(backdrop_mod, "ProjectM")
def test_first_draw_starts_projectm_and_blends_its_frame(pm_cls: MagicMock) -> None:
    pm = pm_cls.return_value
    pm.load_failed = False
    compositor = _compositor()
    backdrop = LaunchBackdrop(random_preset=True)

    _draw(backdrop, compositor, 640, 360)

    assert backdrop.running
    pm.set_window_size.assert_called_once_with(640, 360)
    pm.load_preset.assert_called_once_with(default_splash_preset())
    compositor.create_layer_fbo.assert_called_once_with(LAYER_NAME, 640, 360)
    pm.render_to_fbo.assert_called_with(7)
    compositor.draw_layer_to_display.assert_called_once()


@patch.object(backdrop_mod, "ProjectM")
def test_opacity_fades_up_to_the_style_opacity(pm_cls: MagicMock) -> None:
    pm_cls.return_value.load_failed = False
    compositor = _compositor()
    backdrop = LaunchBackdrop(random_preset=True)
    clock = iter([0.0] + [0.1 * n for n in range(1, 40)])
    with patch.object(backdrop_mod.time, "perf_counter", side_effect=lambda: next(clock)):
        for _ in range(40):
            _draw(backdrop, compositor, 640, 360)
    opacities = [c.args[1] for c in compositor.draw_layer_to_display.call_args_list]
    assert opacities[0] == 0.0
    assert opacities == sorted(opacities)
    assert opacities[-1] == pytest.approx(0.3)


@patch.object(backdrop_mod, "ProjectM")
def test_each_preset_warms_up_hidden_before_it_fades_in(pm_cls: MagicMock) -> None:
    pm = pm_cls.return_value
    pm.load_failed = False
    compositor = _compositor()
    backdrop = LaunchBackdrop(random_preset=True)
    warmup_frames = round(backdrop_mod.WARMUP_SEC * backdrop_mod._FPS)
    draws = -(-warmup_frames // backdrop_mod._WARMUP_FRAMES_PER_DRAW)
    clock = iter([0.01 * n for n in range(draws + 2)])
    with patch.object(backdrop_mod.time, "perf_counter", side_effect=lambda: next(clock)):
        for _ in range(draws):
            _draw(backdrop, compositor, 640, 360)
        opacities = [c.args[1] for c in compositor.draw_layer_to_display.call_args_list]
        assert opacities == [0.0] * draws
        assert pm.render_to_fbo.call_count == warmup_frames
        times = [c.args[0] for c in pm.set_frame_time.call_args_list]
        assert times == sorted(times)
        assert times[1] - times[0] == pytest.approx(1.0 / backdrop_mod._FPS)

        _draw(backdrop, compositor, 640, 360)
    assert pm.render_to_fbo.call_count == warmup_frames + 1
    assert compositor.draw_layer_to_display.call_args.args[1] > 0.0


@patch.object(backdrop_mod, "ProjectM")
def test_named_preset_loads(pm_cls: MagicMock) -> None:
    pm_cls.return_value.load_failed = False
    preset = Path("/presets/a.milk")
    with patch.object(backdrop_mod, "launch_backdrop", return_value=_style(preset=preset)):
        _draw(LaunchBackdrop(random_preset=True), _compositor(), 640, 360)
    pm_cls.return_value.load_preset.assert_called_once_with(preset)


@patch.object(backdrop_mod, "ProjectM")
def test_random_pick_loads_once_ready(pm_cls: MagicMock) -> None:
    pm_cls.return_value.load_failed = False
    preset = Path("/presets/picked.milk")
    pick = MagicMock(ready=False, preset=None)
    with patch.object(backdrop_mod, "SplashPick", return_value=pick):
        backdrop = LaunchBackdrop(random_preset=True)
    compositor = _compositor()

    _draw(backdrop, compositor, 640, 360)
    pm_cls.assert_not_called()
    compositor.draw_layer_to_display.assert_not_called()

    pick.ready = True
    pick.preset = preset
    _draw(backdrop, compositor, 640, 360)
    _draw(backdrop, compositor, 640, 360)
    pm_cls.return_value.load_preset.assert_called_once_with(preset)
    assert pm_cls.call_count == 1


@patch.object(backdrop_mod, "ProjectM")
def test_next_preset_keeps_playing_until_the_new_pick_is_ready(
    pm_cls: MagicMock,
) -> None:
    pm_cls.return_value.load_failed = False
    first, second = Path("/presets/a.milk"), Path("/presets/b.milk")
    picks = [
        MagicMock(ready=True, preset=first),
        MagicMock(ready=False, preset=None),
    ]
    compositor = _compositor()
    with patch.object(backdrop_mod, "SplashPick", side_effect=picks):
        backdrop = LaunchBackdrop(random_preset=True)
        _draw(backdrop, compositor, 640, 360)
        backdrop.next_preset()
    _draw(backdrop, compositor, 640, 360)
    assert backdrop.playing == first
    assert pm_cls.call_count == 1

    picks[1].ready = True
    picks[1].preset = second
    _draw(backdrop, compositor, 640, 360)
    assert backdrop.playing == second
    assert pm_cls.call_count == 2


@patch.object(backdrop_mod, "ProjectM")
def test_playing_names_the_loaded_preset_only(pm_cls: MagicMock) -> None:
    pm = pm_cls.return_value
    pm.load_failed = False
    preset = Path("/presets/a.milk")
    backdrop = LaunchBackdrop(random_preset=True)
    assert backdrop.playing is None
    with patch.object(backdrop_mod, "launch_backdrop", return_value=_style(preset=preset)):
        _draw(backdrop, _compositor(), 640, 360)
    assert backdrop.playing == preset
    pm.load_failed = True
    assert backdrop.playing is None


@patch.object(backdrop_mod, "ProjectM")
def test_random_with_no_packs_plays_the_bundled_preset(pm_cls: MagicMock) -> None:
    pm_cls.return_value.load_failed = False
    backdrop = LaunchBackdrop(random_preset=True)
    _draw(backdrop, _compositor(), 640, 360)
    assert backdrop.running
    assert backdrop.playing == default_splash_preset()


@patch.object(backdrop_mod, "ProjectM")
def test_zero_opacity_starts_nothing(pm_cls: MagicMock) -> None:
    compositor = _compositor()
    with patch.object(backdrop_mod, "launch_backdrop", return_value=_style(opacity=0.0)):
        _draw(LaunchBackdrop(random_preset=True), compositor, 640, 360)
    pm_cls.assert_not_called()
    compositor.draw_layer_to_display.assert_not_called()


@patch.object(backdrop_mod, "ProjectM", side_effect=ProjectMLibraryError("missing"))
def test_projectm_failure_leaves_plain_background_without_retrying(
    pm_cls: MagicMock,
) -> None:
    compositor = _compositor()
    backdrop = LaunchBackdrop(random_preset=True)
    _draw(backdrop, compositor, 640, 360)
    _draw(backdrop, compositor, 640, 360)
    assert pm_cls.call_count == 1
    compositor.draw_layer_to_display.assert_not_called()


@patch.object(backdrop_mod, "ProjectM")
def test_resize_follows_the_window(pm_cls: MagicMock) -> None:
    pm = pm_cls.return_value
    pm.load_failed = False
    compositor = _compositor()
    backdrop = LaunchBackdrop(random_preset=True)
    _draw(backdrop, compositor, 640, 360)
    _draw(backdrop, compositor, 800, 600)
    compositor.resize_layer_fbo.assert_called_once_with(LAYER_NAME, 800, 600)
    pm.set_window_size.assert_called_with(800, 600)


@patch.object(backdrop_mod, "ProjectM")
def test_release_frees_projectm_and_framebuffer_then_restarts(
    pm_cls: MagicMock,
) -> None:
    pm_cls.return_value.load_failed = False
    compositor = _compositor()
    backdrop = LaunchBackdrop(random_preset=True)
    _draw(backdrop, compositor, 640, 360)

    backdrop.release()

    assert not backdrop.running
    pm_cls.return_value.destroy.assert_called_once_with()
    compositor.remove_layer_fbo.assert_called_once_with(LAYER_NAME)
    _draw(backdrop, compositor, 640, 360)
    assert pm_cls.call_count == 2


@patch("cleave.viz.loading.pygame.display.flip")
@patch("cleave.viz.loading.glClear")
@patch("cleave.viz.loading.glClearColor")
@patch("cleave.viz.loading.glViewport")
@patch("cleave.viz.loading.glBindFramebuffer")
def test_present_frame_draws_backdrop_after_clear_before_imgui(
    _bind: MagicMock,
    _viewport: MagicMock,
    mock_clear_color: MagicMock,
    mock_clear: MagicMock,
    _flip: MagicMock,
) -> None:
    pygame.init()
    order: list[str] = []
    host = MagicMock()
    host.begin_frame.side_effect = lambda _dt: order.append("begin")
    backdrop = MagicMock(playing=None)
    backdrop.render.side_effect = lambda *_args: order.append("render")
    backdrop.blend.side_effect = lambda *_args: order.append("blend")
    mock_clear.side_effect = lambda *_args: order.append("clear")
    compositor = MagicMock()
    window = LoadingWindow(
        compositor=compositor,
        display_width=640,
        display_height=360,
        overlay_surface=pygame.Surface((640, 360), pygame.SRCALPHA),
        imgui=host,
        backdrop=backdrop,
    )

    present_frame(window, lambda: None)

    backdrop.render.assert_called_once_with(compositor, 640, 360)
    backdrop.blend.assert_called_once_with(compositor)
    assert order == ["render", "clear", "blend", "begin"]
    window.release_backdrop()
    backdrop.release.assert_called_once_with()


def test_animated_splash_setting_adds_and_removes_the_backdrop() -> None:
    pygame.init()
    window = LoadingWindow(
        compositor=MagicMock(),
        display_width=640,
        display_height=360,
        overlay_surface=pygame.Surface((640, 360), pygame.SRCALPHA),
    )
    window.set_animated_splash(True, "random")
    backdrop = window.backdrop
    assert isinstance(backdrop, LaunchBackdrop)
    window.set_animated_splash(True, "random")
    assert window.backdrop is backdrop
    with patch.object(backdrop, "release") as release:
        window.set_animated_splash(False, "random")
    release.assert_called_once_with()
    assert window.backdrop is None


def test_splash_preset_setting_swaps_the_backdrop() -> None:
    pygame.init()
    window = LoadingWindow(
        compositor=MagicMock(),
        display_width=640,
        display_height=360,
        overlay_surface=pygame.Surface((640, 360), pygame.SRCALPHA),
    )
    window.set_animated_splash(True, "random")
    random_backdrop = window.backdrop
    assert random_backdrop is not None and random_backdrop.random_preset
    window.set_animated_splash(True, "default")
    assert window.backdrop is not random_backdrop
    assert window.backdrop is not None and not window.backdrop.random_preset


@patch.object(backdrop_mod, "ProjectM")
def test_default_setting_plays_the_bundled_preset_without_picking(
    pm_cls: MagicMock,
) -> None:
    pm_cls.return_value.load_failed = False
    with patch.object(backdrop_mod, "SplashPick") as pick_cls:
        backdrop = LaunchBackdrop(random_preset=False)
        _draw(backdrop, _compositor(), 640, 360)
    pick_cls.assert_not_called()
    assert backdrop.playing == default_splash_preset()


def test_bundled_default_preset_ships_with_cleave() -> None:
    assert default_splash_preset().is_file()


def _background_vertices(playing: Path | None) -> int:
    import os

    from imgui_bundle import imgui

    from cleave.viz import loading as loading_mod

    context = imgui.create_context()
    try:
        io = imgui.get_io()
        io.set_ini_filename(os.devnull)
        io.display_size = imgui.ImVec2(640.0, 360.0)
        io.backend_flags = int(io.backend_flags) | int(
            imgui.BackendFlags_.renderer_has_textures
        )
        imgui.new_frame()
        loading_mod.draw_now_playing(MagicMock(playing=playing, fade=1.0))
        count = imgui.get_background_draw_list().vtx_buffer.size()
        imgui.render()
        return count
    finally:
        imgui.destroy_context(context)


def test_now_playing_label_draws_only_while_a_preset_plays() -> None:
    from cleave.viz.loading import now_playing_label

    assert now_playing_label(Path("/presets/pack/Geiss - Spiral.milk")) == "Geiss - Spiral"
    assert _background_vertices(None) == 0
    assert _background_vertices(Path("/presets/a.milk")) > 0
