"""R, the number keys, and Esc act on a take whichever panel has the focus."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pygame
import pytest

from cleave.viz.app import LiveVisualizerRuntime
from cleave.viz.context_menu import ContextMenuItem
from cleave.viz.input_dispatch import dispatch_keydown
from cleave.viz.navigator import layer_node_id
from cleave.viz.shell_focus import ShellRegion
from cleave.viz.wiring import make_timeline_controls
from tests.cleave.viz.test_input_dispatch import _make_runtime
from tests.support.viz import keydown

CTRL = pygame.KMOD_CTRL
PANELS = (
    ShellRegion.NAVIGATOR,
    ShellRegion.INSPECTOR,
    ShellRegion.PREVIEW,
    ShellRegion.TIMELINE,
)
ONE, TWO = "layer_1", "layer_2"


class Editor:
    """The editor's key dispatch over real controls, with layer 1 armed."""

    def __init__(
        self,
        region: ShellRegion = ShellRegion.NAVIGATOR,
        *,
        armed: tuple[str, ...] = (ONE,),
        recording: bool = True,
        panel_open: bool = True,
    ) -> None:
        self.runtime: LiveVisualizerRuntime = _make_runtime(
            submenu_focused=False, panel_open=panel_open
        )
        self.controls = self.runtime.controls
        self.session = self.runtime.seed.session
        self.timeline = self.session.timeline
        self.timeline.placement_snap = "off"
        self.timeline.marker_snap = False
        self.strip = self.runtime.timeline_controls = make_timeline_controls(
            session=self.session,
            playback=self.runtime.playback,
            duration_sec=120.0,
            layers_by_slot={},
            layers=[],
            signals=None,
            effect_runtime=MagicMock(),
            on_notification=self.controls.show_notification,
            tuning_controls=self.controls,
        )
        self.controls.set_shell_region(region)
        self.timeline.armed_slots = set(armed)
        if recording:
            self.at(10.0)
            self.strip.toggle_record()
            assert self.timeline.recording
            self.said()

    def at(self, t_sec: float) -> None:
        self.runtime.playback.player.seek(t_sec)

    def press(self, key: int, mod: int = 0) -> None:
        assert dispatch_keydown(keydown(key, mod=mod), self.runtime) is True

    def said(self) -> str | None:
        message = self.controls.notification_active().message
        self.controls.dismiss_notification()
        return message or None

    def presses(self, slot: str = ONE) -> int:
        return len(self.timeline.record_buffer.get(slot, []))

    def focus(self) -> tuple[object, ...]:
        shell = self.controls.shell_focus
        return shell.region, shell.selected_id, self.controls.focus_cursor

    def browse(self) -> None:
        self.controls.preset_browser.open(ONE)
        assert self.controls.preset_browser.browser is not None


@pytest.mark.parametrize("region", PANELS)
def test_a_whole_take_from_one_panel(region: ShellRegion) -> None:
    editor = Editor(region, recording=False)
    focus = editor.focus()
    editor.at(10.0)
    editor.press(pygame.K_r)
    assert editor.timeline.recording
    editor.at(12.0)
    editor.press(pygame.K_1)
    editor.at(14.0)
    editor.press(pygame.K_1, CTRL)
    assert [cue.anchor for cue in editor.timeline.record_buffer[ONE]] == [False, True]
    editor.at(16.0)
    editor.press(pygame.K_r)
    assert not editor.timeline.recording
    assert editor.focus() == focus


@pytest.mark.parametrize("region", PANELS)
def test_esc_stops_the_take_and_keeps_the_focus(region: ShellRegion) -> None:
    editor = Editor(region)
    focus = editor.focus()
    editor.press(pygame.K_ESCAPE)
    assert not editor.timeline.recording
    assert editor.focus() == focus


@pytest.mark.parametrize("region", PANELS)
@pytest.mark.parametrize("mod", (0, CTRL))
def test_space_stops_the_take_and_pauses(region: ShellRegion, mod: int) -> None:
    editor = Editor(region)
    assert not editor.runtime.playback.paused
    editor.press(pygame.K_SPACE, mod)
    assert not editor.timeline.recording
    assert editor.runtime.playback.paused


@pytest.mark.parametrize("region", PANELS)
def test_r_with_nothing_armed_says_to_arm(region: ShellRegion) -> None:
    editor = Editor(region, armed=(), recording=False)
    editor.press(pygame.K_r)
    assert not editor.timeline.recording
    assert editor.said() == "Arm at least one visualizer to record"


def test_starting_shows_a_hidden_strip_and_leaves_it_open() -> None:
    editor = Editor(recording=False, panel_open=False)
    focus = editor.focus()
    editor.press(pygame.K_r)
    assert editor.timeline.panel_open
    editor.press(pygame.K_r)
    assert editor.timeline.panel_open
    assert editor.focus() == focus


def test_a_refused_start_leaves_the_strip_hidden() -> None:
    editor = Editor(armed=(), recording=False, panel_open=False)
    editor.press(pygame.K_r)
    assert not editor.timeline.panel_open


@pytest.mark.parametrize("mod", (0, CTRL))
@pytest.mark.parametrize(
    ("state", "message"),
    [
        (None, "Arm VIZ 2: {stem} to record it"),
        ("locked", "Unlock visualizer 2 to record it"),
        ("off", "Turn visualizer 2 on to record it"),
    ],
)
def test_a_number_on_a_row_not_armed_says_why(
    state: str | None, message: str, mod: int
) -> None:
    editor = Editor()
    layer = editor.session.layers[TWO]
    layer.locked = state == "locked"
    layer.enabled = state != "off"
    lane = editor.timeline.lanes[TWO]
    before = (lane.baseline, list(lane.cues))
    editor.at(12.0)
    editor.press(pygame.K_2, mod)
    assert editor.said() == message.format(stem=layer.stem.capitalize())
    assert editor.presses(TWO) == 0
    editor.press(pygame.K_r)
    lane = editor.timeline.lanes[TWO]
    assert (lane.baseline, list(lane.cues)) == before


def test_a_number_past_the_last_layer_does_nothing() -> None:
    editor = Editor()
    editor.press(pygame.K_8)
    assert editor.said() is None
    assert editor.timeline.recording


def test_the_number_pad_works_as_the_number_row_does() -> None:
    editor = Editor(recording=False)
    editor.press(pygame.K_KP2)
    assert editor.controls.shell_focus.selected_id == layer_node_id(TWO)
    assert editor.said() is None

    editor = Editor()
    editor.at(12.0)
    editor.press(pygame.K_KP1)
    assert editor.presses() == 1


@pytest.mark.parametrize("armed", ((), (TWO,)))
def test_outside_a_take_a_number_only_jumps(armed: tuple[str, ...]) -> None:
    editor = Editor(armed=armed, recording=False)
    editor.press(pygame.K_2)
    assert editor.controls.shell_focus.selected_id == layer_node_id(TWO)
    assert editor.said() is None


def test_a_dialog_keeps_its_keys() -> None:
    editor = Editor()
    editor.controls.modal_host.prompt_text(
        "Name", initial="", on_confirm=lambda _text: None
    )
    editor.at(12.0)
    for key in (pygame.K_1, pygame.K_r):
        editor.press(key)
    assert editor.timeline.recording and editor.presses() == 0
    # Esc leaves the field, then closes the dialog.
    editor.press(pygame.K_ESCAPE)
    editor.press(pygame.K_ESCAPE)
    assert not editor.controls.modal_host.active
    assert editor.timeline.recording


def test_an_edited_text_field_keeps_its_keys() -> None:
    editor = Editor()
    editor.at(12.0)
    with patch.object(
        editor.controls.inline_edit, "handle_keydown", return_value=True
    ) as typed:
        for key in (pygame.K_1, pygame.K_r, pygame.K_ESCAPE):
            editor.press(key)
    assert typed.call_count == 3
    assert editor.timeline.recording and editor.presses() == 0


def test_an_open_context_menu_comes_first() -> None:
    editor = Editor()
    item = ContextMenuItem(id="x", label="X", run=lambda: None)
    editor.controls.context_menu.open(lambda: (item,), (0.0, 0.0))
    editor.at(12.0)
    for key in (pygame.K_1, pygame.K_r):
        editor.press(key)
    assert editor.timeline.recording and editor.presses() == 0
    editor.press(pygame.K_ESCAPE)
    assert not editor.controls.context_menu.is_open
    assert editor.timeline.recording
    editor.press(pygame.K_ESCAPE)
    assert not editor.timeline.recording


def test_esc_leaves_the_menu_bar_before_it_stops_the_take() -> None:
    editor = Editor()
    editor.press(pygame.K_F10)
    editor.press(pygame.K_ESCAPE)
    assert not editor.runtime.menu_bar.focused
    assert editor.timeline.recording


def test_the_preset_browser_leaves_the_take_its_keys() -> None:
    editor = Editor()
    editor.browse()
    editor.at(12.0)
    editor.press(pygame.K_1)
    editor.at(14.0)
    editor.press(pygame.K_1, CTRL)
    assert editor.presses() == 2
    editor.press(pygame.K_ESCAPE)
    assert editor.controls.preset_browser.browser is None
    assert editor.timeline.recording
    editor.press(pygame.K_ESCAPE)
    assert not editor.timeline.recording


def test_r_records_from_the_preset_browser_and_numbers_do_not_jump() -> None:
    editor = Editor(recording=False)
    editor.browse()
    selected = editor.controls.shell_focus.selected_id
    editor.press(pygame.K_2)
    assert editor.controls.shell_focus.selected_id == selected
    editor.press(pygame.K_r)
    assert editor.timeline.recording
    editor.press(pygame.K_r)
    assert not editor.timeline.recording
    assert editor.controls.preset_browser.browser is not None


def test_typing_in_the_browsers_filter_stays_there() -> None:
    editor = Editor()
    editor.browse()
    editor.controls.preset_browser.browser.begin_edit()
    editor.at(12.0)
    editor.press(pygame.K_r)
    for key in (pygame.K_1, pygame.K_KP1, pygame.K_SPACE):
        editor.press(key)
        editor.press(key, CTRL)
    assert editor.timeline.recording and editor.presses() == 0


def test_esc_puts_a_dragged_clip_back_before_it_stops_the_take() -> None:
    editor = Editor()
    drag = MagicMock(dragging=True)
    with patch.object(editor.strip, "text_clip_editor", drag):
        editor.press(pygame.K_ESCAPE)
    drag.cancel_drag.assert_called_once_with()
    assert editor.timeline.recording


@pytest.mark.parametrize("where", ("curation", "full screen", "calibration"))
def test_no_recording_keys_there(where: str) -> None:
    for recording in (False, True):
        editor = Editor(recording=recording)
        if where == "curation":
            editor.session.settings.editor_mode = "preset_curation"
        elif where == "full screen":
            editor.controls.window.play_fullscreen = True
        else:
            editor.controls.tap_sync._active = True
            assert editor.controls.calibrating
        editor.at(12.0)
        editor.press(pygame.K_r)
        editor.press(pygame.K_1)
        editor.press(pygame.K_1, CTRL)
        assert editor.timeline.recording is recording
        assert editor.presses() == 0
