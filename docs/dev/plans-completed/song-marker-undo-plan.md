# Song marker undo and redo plan

Ctrl+Z and Ctrl+Y cover every song marker change: drop, move (dragged or typed), delete, type, intensity, and Snap song markers. From [todos.md](../todos.md), Song Markers.

**Status:** done.

## Approach

Add the markers to the snapshots `EditHistory` already takes, and record every marker edit through it. Markers and clips then share one undo order, and an edit that changes both is one step.

A separate marker history is not worth it: Ctrl+Z would have to choose between two stacks, and the clip-edge follow-up needs both in one step.

All the edits must land in one change. Undo refuses to run when the live state differs from the last recorded step, so a single unrecorded marker edit would block undo for clips too.

## 1. History

In [cleave/viz/edit_history.py](../../../cleave/viz/edit_history.py):

- `EditSnapshot` gains `song_markers: list[SongMarker]` (a copy of the list; markers are frozen) and `selected_marker: int | None`.
- `same_content`, `_matches`, and `_changed_scopes` compare the markers. A marker change counts as `TIMELINE_SCOPE`. The selection never counts as a change.
- `_restore` puts back the markers and the selected marker only when the markers differ, so undoing a clip edit leaves the marker selection alone. It clears the selection flash, then calls a new `on_song_markers_restored` callback.
- New `holds(before)`: true while the pending edit is the one that `begin` returned *before* for. Drags use it (steps 2 and 3).
- Raise `_MAX_ENTRIES` from 20 to 100. Tapping markers through a song makes one step per marker, which would push every earlier clip edit out of a 20-step history.
- Update the module docstring.

## 2. Marker edits

In [cleave/viz/song_marker_controls.py](../../../cleave/viz/song_marker_controls.py), `SongMarkerController` takes `history`, defaulting to its own `EditHistory(session)` as the other controllers do.

| Method | Step name | Merging |
| --- | --- | --- |
| `drop_at` | Drop song marker | None: each tap is a step. The plain 0:00 marker added with the first drop is part of it. |
| `set_time` | Move song marker | None |
| `begin_drag` to `end_drag` | Move song marker | The whole drag is one step |
| `confirm_delete` | Delete song marker | None |
| `set_type` | Song marker type | Quick presses on one marker fold together |
| `set_intensity` | Song marker intensity | Quick presses on one marker fold together |
| `_snap` | Snap song markers | None |

- Selection changes go inside the recorded block, so redo restores the right one. Toasts and focus changes stay outside it.
- **Drag:** `begin_drag` calls `history.begin` and keeps the snapshot in `_MarkerDrag`; `end_drag` commits; `cancel_drag` puts the marker back, then calls `history.cancel`. `_live_drag` also ends the drag when `history.holds` is false. Without that, releasing the mouse could commit someone else's edit, such as a take started mid-drag.
- **During a take:** the Song Markers page still accepts type, intensity, time, and delete while recording, and `history.begin` would close the take's step early. When `timeline.recording` and the history is pending, make the change without starting a step, so it joins the take's. `LayerMutations.set_preset_switching_trigger` already does this.

## 3. Clip drags

In [cleave/viz/timeline_clip_edits.py](../../../cleave/viz/timeline_clip_edits.py), give `ClipEditor`'s drag the same `history.holds` check. Ctrl+Enter during a clip drag is harmless today. Once drops are recorded, it would commit the drag early and leave the rest of it unrecorded, which blocks undo. With the check, the drag ends where it was when the marker dropped.

## 4. Wiring

In [cleave/viz/controls.py](../../../cleave/viz/controls.py):

- Create `SongMarkerController` after `edit_history`, and pass the history in.
- Handle `on_song_markers_restored`: if the Song Markers page is open with its cursor on a marker row, move the cursor to the restored selection, or to the nearest row left when nothing was selected. Do not change the active region, so Ctrl+Z on the strip keeps the keys there. Without this, undoing a drop can leave the cursor on a row that is gone, and Delete would then offer the first marker instead.

No change is needed to the Edit menu, the time ruler menu, or saving: they read the history and session already.

## 5. Text and docs

- `_SNAP_HELP`: remove "Ctrl+Z does not undo this."
- [User guide](../../user-guide/README.md): add song markers to the list under Undo; remove the "Ctrl+Z does not undo" sentences from Song markers (exact time) and from Snap song markers. The guide has no screenshot of the Snap dialog, so none needs retaking.
- [CHANGELOG.md](../../../CHANGELOG.md), Unreleased, Changed: undo and redo cover song marker changes, and go back 100 steps instead of 20.
- [live-tuning-ui.md](../../../.claude/rules/live-tuning-ui.md): say that song marker edits record through `EditHistory` too.
- [todos.md](../todos.md): remove the undo item, and drop "Needs marker undo first" from the clip-edge item.

## Tests

- `test_edit_history.py`: add markers to the `_session` stub. Markers undo and redo; an unrecorded marker change blocks undo; the selection alone is not a step; undoing a clip edit keeps the marker selection; `holds` is false after another `begin`. Update `test_history_is_bounded`, which makes 30 steps and expects 20 back.
- `test_song_marker_controls.py`: undo and redo for each row of the table, including the first drop (removes both markers), a replacing drop, and a snap that merges markers. Quick type changes are one step. A type change during a take joins the take's step.
- `test_timeline_pointer.py`: a marker drag is one step; Esc records nothing and leaves earlier steps undoable; another edit mid-drag ends the drag without losing either step; the same for a clip drag with a drop in the middle.
- `test_controls.py`: marker and clip edits undo in order; undoing a drop fixes the page cursor and keeps the active region; a locked timeline makes Ctrl+Z name the lock.
- Stubs in other tests that build an `EditHistory` need `song_markers`. Run the full suite, since the history is shared.

Manual check in the editor: drop, drag, retype, delete, and snap markers with clip edits in between, then Ctrl+Z back to the start and Ctrl+Y forward again. The unsaved-changes state should clear at the start.

## Locked timeline

Today a locked timeline blocks marker edits on the Song Markers page, dragging, and Snap, but Ctrl+Enter and the strip's right-click menu still drop and edit markers. Decided: leave that alone and make marker undo wait for the timeline lock, as clip undo does. The odd result: you can drop a marker while locked, but must unlock to undo it.

## Not included

Carrying clip edges along with a dragged marker stays a separate item. After this, a marker drag's step already covers the clips, so that work needs no more history changes.
