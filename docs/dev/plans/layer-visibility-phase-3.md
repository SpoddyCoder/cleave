# Layers and clips, phase 3: recording without arming

The plan for phase 3 of the [layers and clips proposal](layer-visibility-proposal.md). A row joins a take the first time its number is pressed, and during a take the keys work whichever panel has the focus.

Status: agreed, 2026-12-29. Not started.

**Done when** a new project can go from opening to a finished take with R and the number keys alone, and one Undo restores every row.

## Picking this up

- Work through the steps in order. Each one passes the tests and leaves the editor working.
- Stop after step 3 for the first check in the editor. Do not start step 4 until it has been tried.
- As each step finishes, mark it done here and note what the next one can use, as [phase 2](layer-visibility-phase-2.md) does.
- `CHANGELOG.md`, `README.md`, and the guide change in the step that makes them wrong. Step 5 is a read through.
- To run the full test suite, use the two parts described at the top of the [phase 1 plan](layer-visibility-phase-1.md).

## What changes for the user

- R starts a take from any panel, with no row armed.
- Pressing a layer's number brings its row into the take. Rows that are never touched keep their clips.
- The number keys, R, and Esc work on the take from every panel.
- Rewinding during a take means "redo from here".
- The take stops by itself at the end of the song.

## Decisions

These were settled on 2026-12-29, on top of what the proposal says.

1. **R starts a take from any panel** and leaves the focus where it is. Text fields, dialogs, and open menus come first. In preset curation, Play full screen, and the latency calibrations it does nothing.
2. **Rewinding means "redo from here".**
   - Presses before the new position stay. Later ones are dropped, and the rows' old clips return there.
   - A row that joined after the new position leaves the take. If it followed its stem, it follows it again.
   - Rewinding to before the take began moves its start back. Rows armed from the start are in it from the new position.
   - Skipping forward holds each row's level across the gap.
3. **A row can leave a take early**, with its lit arm button or A. What it recorded is kept, and its later clips survive. Its number brings it back in. The take goes on even with no rows in it.
4. **Ctrl+number joins too.** The row joins at that moment, with a split there.
5. **Play full screen has no recording keys.** A take that is running goes on, and Space, seeking, and Esc work there as now. Recording from full screen is on the [roadmap](../roadmap.md).

Smaller choices:

- **The first press** flips what the layer is showing at that moment.
- **Arming a row during a take** joins it without a press.
- **A layer that is locked or off** cannot join. A message says which, and the take goes on.
- **Starting** says "Recording. Press a layer's number to take it out or bring it in". If it also ended solo, one message says both. A hidden strip is shown, as if by Ctrl+T, and stays open afterwards.
- **A take that changes nothing** leaves no undo step, and says "Nothing recorded".
- **Solo** is refused during a take, because it would hide what is being recorded.
- **Text layers** can still be turned on and off, as phase 2 decided.
- **Adding, deleting, and reordering visualizers** wait until the take stops, because the numbers would change. So do preset list edits, which would move presets between clips the take is changing.
- **Song markers and text layer settings** changed during a take are part of its undo step, as dropped markers are now.
- **Save, render, back up, opening a project, quitting, preset curation, and the calibrations** stop the take first and keep it.
- **In the preset browser,** the number keys and R go to the take unless the filter is being typed in. Esc closes the browser, and stops the take the next time.
- **Every refusal has a message,** including R on a locked timeline, which says nothing today.

## Traps found in the code

- **Rewinding damages rows.** `_fill_record_at_seek` drops the presses in the stretch and holds one level over it. `record_high_water_mark` is one time for every row, so a row that joins after a rewind would be overwritten as far as the playhead once reached.
- **Some seeks miss the take.** Only `TimelineControls.seek_step` and `seek_to` tell it. `TuningControls.seek_to`, used by the transport's time readout and the Song Markers page, goes straight to the player.
- **Another edit ends the take's undo step.** `EditHistory.begin` commits whatever is pending, so a text setting changed mid-take commits the take half way, and what follows is never recorded. Only song markers avoid this, in `SongMarkerControls._recording`.
- **A row that leaves is written to its lane at once,** in `_commit_recording_slot`. A later rewind could not take that back.
- **The last row to leave ends the take,** in the same function.
- **The tap position is behind the song's end.** `tap_sec` takes off the tap latency, so a take stopped at the end would leave a sliver of the old clips there. `MixPlayer.finished()` exists and nothing calls it.
- **Snapping can move a join or a stop.** A row that rejoins can snap to before it left, and a stop can snap to before the join.
- **Only R, Ctrl+Space, Esc, Space, and the record button stop a take.** Saving mid-take would write a row that has changed hands without its presses.
- **Undo during a take is silent.** `_undo_runs` is false, so Ctrl+Z does nothing.
- **Mouse presses can be lost** if the row headers are rebuilt while the clips redraw. Rows now change state mid-take, so this matters more.

## Steps

### 1. A take that can be rewound

Rows still have to be armed after this step.

- **One object for the take.** A new light module, `cleave/viz/take.py`, holds the start and each row's passes. A pass has its start, its stop once the row has left, its opening level, and its presses. This replaces `record_buffer`, `record_baseline`, `record_start_sec`, `record_slot_start_sec`, and `record_high_water_mark`, and all their readers move to it.
- **Nothing is written to a lane until the take stops.** A row that leaves only closes its pass. The picture and the strip read the passes, through `playing_lane` and the strip's view state.
- **Passes never overlap.** One that rejoins starts no earlier than the last one stopped. One that ends no later than it starts is dropped.
- **Rewinding** follows decision 2. It cuts every pass at the new position, reopens one that was still running there, and drops those that began later.
- **`EditHistory` can hand a row back** part way through an edit, for a row that a rewind takes out of the take. `follow_again` does the work.
- **Every seek goes through the take.** Route `TuningControls.seek_to` and `do_seek` the same way as the strip's.
- **Edits during a take join its undo step.** Move what `SongMarkerControls._recording` does into `EditHistory`, so that text layer edits get it too. Preset list edits are refused.

Tests: rewinding into, before, and across a pass, for a row armed from the start, one that joined, and one that left; skipping forward; the same from the time readout and a marker; a text setting changed mid-take, then more presses, then one Undo; clips after the stop are always the old ones.

### 2. Rows join on the first press

- **Number and Ctrl+number** join the row if it is not in the take, then act. Joining hands the row over with `take_over_rows`, inside the take's undo step.
- **R needs no armed row.** Remove "Arm at least one layer to record", and the same condition on the record button.
- **Leaving** follows decision 3. The last row to leave no longer ends the take.
- **Stopping disarms every row.**
- **The strip.** Every visualizer row's number is a button during a take, lit while the layer shows. A press on one that is locked or off gives the message. Rows in the take light their arm button, and tint from where they joined to the playhead.
- **Words.** The empty row's hint becomes "No clips. Double-click to add one, or record with R". `SWITCH_DURING_TAKE_REASON` no longer says "armed layers".

Tests: a take changes only the rows that joined, from the moment they joined, in stack and split; a first press on a layer that shows and on one in a gap; joining a row that follows its stem moves no other row's clips; leave and rejoin; a mouse press on a number held across a redraw; one Undo restores clips, presets, and following.

### 3. The keys work everywhere

- **R** starts a take from the navigator, inspector, preview, strip, and preset browser. It is handled in `input_dispatch.py`, before the region handlers. Bare R is used nowhere else today; check this again.
- **During a take,** R, the number keys, Ctrl+number, and Esc go to it from every panel. `layers.focus.*` already stops resolving then.
- **The order for keys** is dialog, open menu or popover, text being typed, preset browser (Esc only), take, then the focused panel.
- **The number pad** works as the number row does.
- **Outside a take** the number keys only jump to the layer.

Tests: R and a number from every panel, with the focus unchanged; a digit typed in a text field, dialog, or the browser's filter stays there; Esc with a menu, the browser, and a clip drag; nothing in curation, full screen, or calibration.

### First check in the editor

1. Open a new project. Press R, then numbers, then R, with the navigator focused throughout. Undo it.
2. Join a row whose stem is playing and one whose stem is quiet.
3. Rewind past a few presses and play them again. Rewind past a row's join.
4. Take a row out with its arm button, let its old clips play, and bring it back.
5. Use the mouse on the row numbers, at speed.
6. Change a text layer's colour during a take, go on recording, then undo.

### 4. Starting, stopping, and waiting

- **The end of the song** stops the take and records to the end exactly.
- **Starting with the playhead at the end** starts from the beginning of the song.
- **What stops a take first:** save, render, back up, opening or making a project, quitting, preset curation, and both calibrations. Use one function, called where each begins. For quitting, that is before the unsaved changes check.
- **What waits, with a message:** undo, redo, clip edits, filling rows, Generate, solo, visualizer switches, locks on the timeline and on a layer in the take, preset list edits, and adding, deleting, or reordering visualizers. One helper gives the wording, such as "Stop recording to undo". Go through the keys, the buttons, and the menu items for each.
- **The messages** for starting, for nothing recorded, and for R on a locked timeline.

Tests: a take that reaches the end, with tap latency set; starting at the end; a save during a take opens again with the take in it; each thing that waits, from its key and its button, changes nothing and says why.

### 5. Documents

- The user guide's **Recording a take**, the shortcut table, **Is a layer on screen?**, and the parts on the strip's number and arm buttons. Lead with R and the numbers. Arming is the extra for replacing a row from the start.
- The changelog and `README.md`, read through.
- [live-tuning-ui](../../../.claude/rules/live-tuning-ui.md): keys during a take, row headers, and what waits.
- [AGENTS.md](../../../AGENTS.md): `take.py` in the file map.
- The help column's text for recording, and any place that says a row must be armed.
- Screenshots of a take are out of date. Retake them if asked.

### Second check in the editor

1. Make a first video from a new project in one pass, as a new user would.
2. Fill all rows with nothing, then build the song from the number keys.
3. Let a take run to the end of the song. Start another from there.
4. During a take, try undo, solo, a layer switch, Fill all rows, and a clip drag. Each should say why it waits.
5. Save during a take, then close and open the project.
6. Try the browser, Play full screen, and Ctrl+T during a take.

## Left for later

- Whether to remove arming: the proposal keeps it through this phase. Decide after the second check.
- Recording from Play full screen: on the [roadmap](../roadmap.md).
- Phase 4: the single list of layers, and a lock on each text layer.
