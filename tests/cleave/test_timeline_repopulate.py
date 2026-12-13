"""Unit tests for timeline preset repopulate staging helpers."""

from cleave.timeline_presets.repopulate import (
    DEFAULT_TIMELINE_PRESET_REPOPULATE,
    TIMELINE_PRESET_REPOPULATE_OPTIONS,
    timeline_preset_repopulate_display,
)


def test_default_is_a_new_shuffled_list() -> None:
    assert DEFAULT_TIMELINE_PRESET_REPOPULATE == "directory random"
    assert TIMELINE_PRESET_REPOPULATE_OPTIONS[0] == DEFAULT_TIMELINE_PRESET_REPOPULATE
    assert timeline_preset_repopulate_display("keep") == "use current list"
