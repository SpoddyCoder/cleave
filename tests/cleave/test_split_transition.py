"""Split wipe commands: playback wipes, a seek cuts."""

from __future__ import annotations

from cleave.playhead import SEEK_JUMP_SEC
from cleave.split_transition import SplitTransitionTracker

_BEFORE = (True, True, False)
_AFTER = (True, False, True)


def _tracker(t_sec: float = 10.0) -> SplitTransitionTracker:
    tracker = SplitTransitionTracker()
    tracker.commit(_BEFORE, t_sec)
    return tracker


def _peek(tracker: SplitTransitionTracker, slots, t_sec: float, *, paused=False):
    return tracker.peek(
        slots,
        song_time_sec=t_sec,
        duration=1.0,
        mask_type="strips",
        paused=paused,
    )


def test_first_frame_has_no_command() -> None:
    assert _peek(SplitTransitionTracker(), _AFTER, 3.0) is None


def test_playback_step_still_wipes() -> None:
    command = _peek(_tracker(), _AFTER, 10.0 + 1.0 / 60.0)
    assert command is not None
    assert command.kind == "hard_layout"
    assert command.duration == 1.0
    assert command.from_slots == _BEFORE


def test_playback_step_with_no_change_has_no_command() -> None:
    assert _peek(_tracker(), _BEFORE, 10.0 + 1.0 / 60.0) is None


def test_seek_back_cuts() -> None:
    command = _peek(_tracker(), _AFTER, 4.0)
    assert command is not None
    assert command.kind == "clear"
    assert command.duration == 0.0


def test_forward_jump_cuts_instead_of_wiping() -> None:
    command = _peek(_tracker(), _AFTER, 10.0 + SEEK_JUMP_SEC + 0.01)
    assert command is not None
    assert command.kind == "clear"


def test_seek_with_no_change_still_cuts() -> None:
    command = _peek(_tracker(), _BEFORE, 4.0)
    assert command is not None
    assert command.kind == "clear"


def test_paused_small_move_cuts() -> None:
    command = _peek(_tracker(), _AFTER, 10.01, paused=True)
    assert command is not None
    assert command.kind == "clear"


def test_paused_without_a_move_has_no_command() -> None:
    assert _peek(_tracker(), _BEFORE, 10.0, paused=True) is None


def test_reset_forgets_the_last_time() -> None:
    tracker = _tracker()
    tracker.reset()
    assert not tracker.is_seek(2.0, paused=False)
    assert _peek(tracker, _AFTER, 2.0) is None


def test_paused_change_without_a_move_cuts() -> None:
    command = _peek(_tracker(), _AFTER, 10.0, paused=True)
    assert command is not None
    assert command.kind == "clear"
    assert command.from_slots == _BEFORE
