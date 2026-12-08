"""Cut, copy, paste, and duplicate of timeline clips."""

from __future__ import annotations

from cleave.timeline import SlotCue, TimelineLane, lane_clips
from cleave.viz.clip_selection import ClipSelection
from cleave.viz.commands import CommandContext, command_by_id
from tests.support.preset_list import entries
from tests.support.viz import make_controls

A, B, C = entries("/p/a.milk", "/p/b.milk", "/p/c.milk")
_DUR = 100.0


def _controls():
    """layer_1 changes presets on each clip (A at 0-10, B at 20-30); layer_2 never."""
    controls = make_controls(("layer_1", "layer_2", "layer_3"), duration_sec=_DUR)
    session = controls.session
    session.timeline.enabled = True
    layer = session.layers["layer_1"]
    layer.preset_switching = "on"
    layer.preset_switching_trigger = "timeline"
    layer.preset_list = [A, B]
    session.timeline.lanes["layer_1"] = TimelineLane(
        baseline=0.0,
        cues=[
            SlotCue(t=0.0, level=1.0, preset=A),
            SlotCue(t=10.0, level=0.0),
            SlotCue(t=20.0, level=0.6, role="lead", preset=B),
            SlotCue(t=30.0, level=0.0, cut="hard"),
        ],
    )
    session.timeline.lanes["layer_2"] = TimelineLane(
        baseline=0.0,
        cues=[SlotCue(t=40.0, level=1.0), SlotCue(t=80.0, level=0.0)],
    )
    session.timeline.lanes["layer_3"] = TimelineLane(baseline=0.0, cues=[])
    for slot in ("layer_2", "layer_3"):
        session.layers[slot].preset_switching = "off"
    return controls


def _clips(controls, slot: str):
    return lane_clips(
        controls.session.timeline.lanes.get(slot, TimelineLane(0.0, [])),
        inherit=0.0,
        duration_sec=_DUR,
    )


def _spans(controls, slot: str) -> list[tuple[float, float]]:
    return [(clip.start, clip.end) for clip in _clips(controls, slot)]


def _select(controls, *keys) -> None:
    controls.session.timeline.clip_selection = ClipSelection.of(keys, keys[0])


def test_copy_then_paste_on_the_same_layer_carries_look_and_preset() -> None:
    controls = _controls()
    _select(controls, ("layer_1", 20.0))
    assert controls.clip_clipboard.copy("layer_1")
    assert controls.clip_clipboard.paste("layer_1", 50.0)
    pasted = _clips(controls, "layer_1")[-1]
    assert (pasted.start, pasted.end) == (50.0, 60.0)
    assert (pasted.level, pasted.role, pasted.cut_out, pasted.preset) == (
        0.6,
        "lead",
        "hard",
        B,
    )
    # The list follows the clips: the copy holds B again.
    assert controls.session.layers["layer_1"].preset_list == [A, B, B]
    assert controls.session.timeline.clip_selection == ClipSelection.only(
        "layer_1", 50.0
    )
    # The playhead moves to the end, so the next paste follows on.
    assert controls.playhead_sec() == 60.0
    assert controls.edit_history.undo() == "Paste clips"
    assert _spans(controls, "layer_1") == [(0.0, 10.0), (20.0, 30.0)]
    assert controls.session.layers["layer_1"].preset_list == [A, B]


def test_paste_overwrites_the_clips_under_it() -> None:
    controls = _controls()
    _select(controls, ("layer_1", 0.0))
    controls.clip_clipboard.copy("layer_1")
    # 0-10 over layer_2's 40-80 clip cuts it in two around the paste.
    controls.clip_clipboard.paste("layer_2", 55.0)
    assert _spans(controls, "layer_2") == [(40.0, 55.0), (55.0, 65.0), (65.0, 80.0)]


def test_paste_onto_a_layer_without_clip_presets_drops_the_preset() -> None:
    controls = _controls()
    _select(controls, ("layer_1", 0.0))
    controls.clip_clipboard.copy("layer_1")
    controls.clip_clipboard.paste("layer_3", 5.0)
    (pasted,) = _clips(controls, "layer_3")
    assert pasted.preset is None
    assert controls.session.layers["layer_3"].preset_list == []


def test_multi_layer_copy_keeps_rows_and_spacing() -> None:
    controls = _controls()
    _select(controls, ("layer_1", 20.0), ("layer_2", 40.0))
    controls.clip_clipboard.copy("layer_1")
    controls.clip_clipboard.paste("layer_2", 82.0)
    # Top row on layer_2 at 82; the layer_2 clip 20 s later lands on layer_3,
    # past the song end, so it is dropped.
    assert _spans(controls, "layer_2")[-1] == (82.0, 92.0)
    assert _spans(controls, "layer_3") == []


def test_paste_past_the_bottom_layer_is_refused() -> None:
    controls = _controls()
    _select(controls, ("layer_1", 0.0), ("layer_2", 40.0))
    controls.clip_clipboard.copy("layer_1")
    assert controls.clip_clipboard.paste_hint("layer_3") is not None
    assert not controls.clip_clipboard.paste("layer_3", 0.0)
    assert _spans(controls, "layer_3") == []


def test_paste_is_cut_short_at_the_song_end() -> None:
    controls = _controls()
    _select(controls, ("layer_2", 40.0))
    controls.clip_clipboard.copy("layer_2")
    controls.clip_clipboard.paste("layer_3", 90.0)
    assert _spans(controls, "layer_3") == [(90.0, 100.0)]


def test_cut_copies_and_deletes_as_one_step() -> None:
    controls = _controls()
    _select(controls, ("layer_2", 40.0))
    assert controls.clip_clipboard.cut("layer_2")
    assert _spans(controls, "layer_2") == []
    assert controls.clip_clipboard.has_clips
    assert controls.edit_history.undo() == "Cut clips"
    assert _spans(controls, "layer_2") == [(40.0, 80.0)]


def test_duplicate_follows_the_selection_and_selects_the_copy() -> None:
    controls = _controls()
    _select(controls, ("layer_1", 0.0), ("layer_1", 20.0))
    assert controls.clip_clipboard.duplicate("layer_1")
    assert _spans(controls, "layer_1") == [
        (0.0, 10.0),
        (20.0, 30.0),
        (30.0, 40.0),
        (50.0, 60.0),
    ]
    assert not controls.clip_clipboard.has_clips
    assert controls.session.timeline.clip_selection.clips == {
        ("layer_1", 30.0),
        ("layer_1", 50.0),
    }


def test_nothing_happens_on_a_locked_timeline() -> None:
    controls = _controls()
    _select(controls, ("layer_2", 40.0))
    controls.clip_clipboard.copy("layer_2")
    controls.session.timeline.locked = True
    assert not controls.clip_clipboard.paste("layer_3", 0.0)
    assert not controls.clip_clipboard.cut("layer_2")
    assert _spans(controls, "layer_3") == []


def test_edit_commands_follow_the_strip_row() -> None:
    cut, copy, paste, paste_after, duplicate = (
        command_by_id(i)
        for i in (
            "edit.cut",
            "edit.copy",
            "edit.paste",
            "edit.paste_after",
            "edit.duplicate",
        )
    )
    none = CommandContext(clip_slot="layer_1")
    assert not any(c.enabled(none) for c in (cut, copy, paste, paste_after, duplicate))
    selected = CommandContext(clip_slot="layer_1", clip_targets=2, clip_paste_hint=None)
    assert all(c.enabled(selected) for c in (cut, copy, paste, duplicate))
    assert not paste_after.enabled(selected)
    locked = CommandContext(
        clip_slot="layer_1", clip_targets=2, clip_paste_hint=None, timeline_locked=True
    )
    assert copy.enabled(locked)
    assert not any(c.enabled(locked) for c in (cut, paste, duplicate))


def test_menu_offers_cut_copy_duplicate_and_paste_here() -> None:
    from cleave.viz.clip_context_menu import clipboard_entries

    controls = _controls()
    _select(controls, ("layer_2", 40.0))
    on_clip = clipboard_entries(
        controls.clip_clipboard,
        controls.clip_editor,
        "layer_2",
        clip=True,
        paste_t=45.0,
        playhead_sec=lambda: 0.0,
    )
    assert [entry.label for entry in on_clip] == [
        "Cut",
        "Copy",
        "Duplicate",
        "Paste here",
    ]
    assert not on_clip[-1].enabled
    on_clip[1].run()
    in_gap = clipboard_entries(
        controls.clip_clipboard,
        controls.clip_editor,
        "layer_3",
        clip=False,
        paste_t=10.0,
        playhead_sec=lambda: 0.0,
    )
    assert [entry.label for entry in in_gap] == ["Paste here"]
    assert in_gap[0].enabled
    in_gap[0].run()
    assert _spans(controls, "layer_3") == [(10.0, 50.0)]
