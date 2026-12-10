"""A seek drops a split wipe in progress instead of holding its old layout."""

from __future__ import annotations

from cleave.gl_masked_compositor import GlMaskedCompositor
from cleave.split_mask import SplitMaskParams
from cleave.split_transition import MaskTransition

_PARAMS = SplitMaskParams(
    mask_type="strips", feather_pct=0, density=1.0, invert=False, seed=0
)
_FROM = (True, True, False)
_TO = (True, False, True)


def _wiping(start_sec: float = 10.0, duration: float = 2.0) -> GlMaskedCompositor:
    compositor = GlMaskedCompositor(64, 36)
    compositor._begin_hard_layout_transition(
        _PARAMS,
        active_slots=_TO,
        from_slots=_FROM,
        song_time_sec=start_sec,
        duration=duration,
    )
    return compositor


def test_wipe_runs_between_its_start_and_end() -> None:
    compositor = _wiping()
    assert compositor._transition_in_progress(11.0)
    assert not compositor._transition_in_progress(12.0)


def test_wipe_is_not_in_progress_before_its_start() -> None:
    assert not _wiping()._transition_in_progress(4.0)


def test_seek_back_past_wipe_start_shows_only_the_target_slots() -> None:
    assert _wiping().live_slots(_TO, 4.0) == _TO


def test_clear_drops_the_departing_slots_mid_wipe() -> None:
    clear = MaskTransition(kind="clear", start_sec=11.0, duration=0.0, from_slots=_FROM)
    compositor = _wiping()
    assert compositor.live_slots(_TO, 11.0)[1]
    assert compositor.live_slots(_TO, 11.0, clear) == _TO
