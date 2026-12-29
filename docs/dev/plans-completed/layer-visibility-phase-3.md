# Layers and clips, phase 3: recording from any panel

The plan for phase 3 of the [layers and clips proposal](layer-visibility-proposal.md). A take records the armed rows and nothing else, rewinding means "redo from here", and during a take the keys work whichever panel has the focus.

Status: phase 3 is done, 2026-12-29: all four steps, and both checks in the editor.

**Done when** a new project can go from opening to a finished take by arming rows, then using R and the number keys from any panel, and one Undo restores every row.

## Picking this up

- Work through the steps in order. Each one passes the tests and leaves the editor working.
- Stop after step 2 for the first check in the editor. Do not start step 3 until it has been tried.
- As each step finishes, mark it done here and note what the next one can use, as [phase 2](layer-visibility-phase-2.md) does.
- `CHANGELOG.md`, `README.md`, and the guide change in the step that makes them wrong. Step 4 is a read through.
- To run the full test suite, use the two parts described at the top of the [phase 1 plan](layer-visibility-phase-1.md).

## What changes for the user

- R starts and stops a take from any panel. As now, at least one row has to be armed.
- The number keys, R, and Esc work on the take from every panel.
- Rewinding during a take means "redo from here". Skipping forward still fills the part skipped over.
- Pressing the number of a row that is not armed says why nothing happened.
- The take stops by itself at the end of the song.

## Decisions

These were settled on 2026-12-29, on top of what the proposal says.

1. **Only armed rows record.** This is one rule with no exceptions, as on a mixing desk or in a DAW, and it keeps a stray number key from changing a row the user did not choose.
   - An armed row is recorded from the start of the take, or from the moment it is armed during one.
   - Disarming a row during a take keeps what it recorded, and its later clips survive. As now, disarming the last one ends the take.
   - A number, or Ctrl+number, on a row that is not armed changes nothing, and says "Arm 5 Bass to record it". For a layer that is locked or off, the message says that instead.
   - Stopping leaves the rows armed, as now, ready for another try.
2. **Rewinding means "redo from here"**, for the armed rows.
   - Presses before the new position stay. Later ones are dropped, and the rows' old clips return there until they are recorded over again.
   - Each row goes on from the level it had in the take at the new position.
   - Rewinding to before a row's recording began moves its start back to the new position. It opens there at the level of its old clips. This is the same whether the row was armed before the take or during it.
   - A row disarmed earlier in the take is left alone, so it keeps all it recorded.
3. **Skipping forward fills**, as now. Each armed row holds what it is showing, on or off, over the part skipped. This is a quick way to bring a layer in or keep it out for a whole section without playing through it.
4. **R starts a take from any panel** and leaves the focus where it is. Text fields, dialogs, and open menus come first. In preset curation, Play full screen, and the latency calibrations it does nothing.
5. **Play full screen has no recording keys.** A take that is running goes on, and Space, seeking, and Esc work there as now. Recording from full screen is on the [roadmap](../roadmap.md).

Smaller choices:

- **Starting** says what will be recorded, so that a row left armed by mistake is noticed: "Recording 3 Vocals", or "Recording 3 layers", then "Press a layer's number to take it out or bring it in". If it also ended solo, one message says both. A hidden strip is shown, as if by Ctrl+T, and stays open afterwards.
- **A take that changes nothing** leaves no undo step, and says "Nothing recorded".
- **Solo** is refused during a take, because it would hide what is being recorded.
- **Text layers** can still be turned on and off, as phase 2 decided.
- **Adding, deleting, and reordering visualizers** wait until the take stops, because the numbers would change. So do preset list edits, which would move presets between clips the take is changing.
- **Song markers and text layer settings** changed during a take are part of its undo step, as dropped markers are now.
- **Save, render, back up, opening a project, quitting, preset curation, and the calibrations** stop the take first and keep it.
- **In the preset browser,** the number keys and R go to the take unless the filter is being typed in. Esc closes the browser, and stops the take the next time.
- **Every refusal has a message,** including R on a locked timeline, which says nothing today.

## Traps found in the code

- **Rewinding paints backwards today.** `_fill_record_at_seek` drops the presses in the stretch and holds the current level over it, in either direction. Only the forward half stays.
- **`record_high_water_mark` is one time for every row,** so a row armed after a rewind is overwritten as far as the playhead once reached. With "redo from here" a take always ends at the playhead, so the mark goes.
- **Rewinding only moves some starts back.** A row armed part way through a take keeps its own start in `record_slot_start_sec` when the playhead goes before it.
- **Some seeks miss the take.** Only `TimelineControls.seek_step` and `seek_to` tell it. `TuningControls.seek_to`, used by the transport's time readout and the Song Markers page, goes straight to the player.
- **Another edit ends the take's undo step.** `EditHistory.begin` commits whatever is pending, so a text setting changed mid-take commits the take half way, and what follows is never recorded. Only song markers avoid this, in `SongMarkerControls._recording`.
- **The tap position is behind the song's end.** `tap_sec` takes off the tap latency, so a take stopped at the end would leave a sliver of the old clips there. `MixPlayer.finished()` exists and nothing calls it.
- **Snapping can move a stop** to before the row's start. Such a recording is dropped.
- **Only R, Ctrl+Space, Esc, Space, the record button, and disarming the last row stop a take.** Saving mid-take would write a row that has changed hands without its presses.
- **Undo during a take is silent.** `_undo_runs` is false, so Ctrl+Z does nothing.

## Steps

### 1. A take that can be rewound (done)

- **Split the seek.** Forward keeps the fill. Backward follows decision 2: for each armed row, drop its presses from the new position on, and if its start is later than that, move the start there and take the opening level from the row's clips.
- **Remove `record_high_water_mark`** and its readers, in the strip as well. The strip shows the old clips again after the playhead.
- **A row that is disarmed** is still written to its lane at once, in `_commit_recording_slot`. Rewinding does not touch it, and arming it again starts a new recording over its clips.
- **Every seek goes through the take.** Route `TuningControls.seek_to` and `do_seek` the same way as the strip's.
- **Edits during a take join its undo step.** Move what `SongMarkerControls._recording` does into `EditHistory`, so that text layer edits get it too. Preset list edits are refused.

Tests: rewinding past presses, and past the start, for a row armed before the take and one armed during it; a row disarmed before the rewind keeps its recording; arming a row after a rewind changes nothing past the stop; skipping forward with a layer on and with it off, and again after a rewind; the same from the time readout and a marker; a text setting changed mid-take, then more presses, then one Undo; clips after the stop are always the old ones. The tests that expect a backward seek to fill change to match.

What the next steps can use:

- `TimelineControls.take_seek(new_t)` hears of every seek before the player moves. `make_timeline_controls` hangs it on `TuningControls.on_before_seek`, so a new way to seek only has to call `seek_to` or `do_seek` on either class.
- Skipping forward writes nothing. With no mark, a take ends at the playhead, so each row's last press simply holds. A press that snapped ahead of the playhead is kept when the skip passes it.
- `_open_row` starts a row's recording, for the start of a take, arming during one, and rewinding past a start.
- A press never lands before its row's start or its last press (`_press_time`), since tap latency can put it just before the position rewound to. A row whose take stops before it starts keeps its clips.
- `EditHistory.begin_take` and `end_take` hold the take's step. `recording` joins it, and a stray `commit` or `cancel` leaves it running. `begin`, which Generate uses, still ends it, so step 3 has to refuse Generate first.
- Preset list edits are put back by `EditHistory` with `TAKE_KEEPS_PRESETS_TEXT`, which also covers Randomize and moving to or from **timeline clip**. Populate, Clear, and moving an entry refuse up front. Step 3 can refuse the others before their dialogs open, with the shared wording.
- Undo has never covered a text layer's look (font, colour, and so on), only its clips and its place. A colour changed during a take therefore stays after Undo, as it does outside one. It does not end the take.
- The tests are in `tests/cleave/viz/test_take_rewind.py`.

### 2. The keys work everywhere (done)

- **R** starts a take from the navigator, inspector, preview, strip, and preset browser. It is handled in `input_dispatch.py`, before the region handlers. Bare R is used nowhere else today; check this again. With no row armed it says "Arm at least one layer to record", as now.
- **During a take,** R, the number keys, Ctrl+number, and Esc go to it from every panel. `layers.focus.*` already stops resolving then.
- **A number on a row that is not armed** gives the message in decision 1.
- **The order for keys** is dialog, open menu or popover, text being typed, preset browser (Esc only), take, then the focused panel.
- **The number pad** works as the number row does.
- **Outside a take** the number keys only jump to the layer, armed or not.

Tests: R and a number from every panel, with the focus unchanged; R with nothing armed; a number on a row that is not armed, and on one that is locked or off, changes no clips and says why; a digit typed in a text field, dialog, or the browser's filter stays there; Esc with a menu, the browser, and a clip drag; nothing in curation, full screen, or calibration.

What the next steps can use:

- `TimelineControls.handle_take_key` has every key that acts on a take. `_handle_take_keydown` in `input_dispatch.py` calls it after the menu bar and before the command shortcuts, and keeps it out of curation and the calibrations. Play full screen returns earlier.
- **Space and Ctrl+Space** also stop the take from every panel. Space outside the strip used to pause and leave the take running. The transport bar's play button still does, so step 3 should have it call `toggle_transport`.
- **A hidden strip is shown** when a take starts, through `on_show_strip`. This was one of the smaller choices, and R from any panel needed it. The starting message is still to do.
- `_takes_press` gives the message for a row that is not in the take. A click on the row's number on the strip uses it too.
- **An open menu in the menu bar** closes on R or a number, and the key then acts on the take, as every other key does there. Esc only closes the menu.
- `layer_number_index` in `key_repeat.py` matches 1 to 8 on the number row and the number pad.
- Bare R is still used nowhere else. R on a locked timeline is still silent, for step 3.
- The help column's text is unchanged, for step 4.
- The tests are in `tests/cleave/viz/test_take_keys.py`.

### First check in the editor (done)

1. Open a new project and arm two rows. With the navigator focused throughout, press R, then numbers, then R. Undo it.
2. Press the number of a row that is not armed during a take.
3. Bring a layer in, skip forward a minute, take it out, and skip again. The strip should show both sections filled.
4. Rewind past a few presses and play them again. Rewind to before the take began.
5. Drag the playhead back and forth during a take, and hold the rewind button. Is what was dropped what you expected?
6. Disarm a row, rewind, arm another, and record that one over the same part of the song.
7. Move a text layer and change its colour during a take, go on recording, then undo. The move is undone and the colour stays, as Undo never covers a text layer's look.

### 3. Starting, stopping, and waiting (done)

- **The end of the song** stops the take and records to the end exactly.
- **Starting with the playhead at the end** starts from the beginning of the song.
- **What stops a take first:** save, render, back up, opening or making a project, quitting, preset curation, and both calibrations. Use one function, called where each begins. For quitting, that is before the unsaved changes check.
- **What waits, with a message:** undo, redo, clip edits, filling rows, Generate, solo, visualizer switches, locks on the timeline and on a layer in the take, preset list edits, and adding, deleting, or reordering visualizers. One helper gives the wording, such as "Stop recording to undo". Go through the keys, the buttons, and the menu items for each.
- **The messages** for starting, for nothing recorded, and for R on a locked timeline.

Tests: a take that reaches the end, with tap latency set; starting at the end; a save during a take opens again with the take in it; each thing that waits, from its key and its button, changes nothing and says why.

What the next steps can use:

- `take_waits.py` has the wording. `waits_for_take` says why and returns True during a take; `take_hint` is for a tooltip or a greyed out menu item. The controllers refuse, so keys and buttons are both covered.
- **Commands** that wait are wrapped in `_waits` in `commands.py`. They are greyed out during a take, and running one says why. Menu bar rows now show a tooltip for it.
- `TuningControls.stop_take` stops a take first. Commands use `_stops_take`; saving, quitting, curation, the calibrations, and the transport bar's play button call it themselves. It does nothing when no take is running.
- **Backing up** compares the live session, not the frame's cached answer, since the take may only just have stopped. So does quitting.
- `_at_song_end` goes by the file position, since the playhead and the taps can trail the end by their latencies. A scrub held at the end does not stop the take until it is let go.
- Generate no longer ends a take, and waits instead.
- Starting a take also finishes a reorder in progress, which would otherwise have been left open.
- Text clip edits on the strip wait with the layers' clips. A text's own page, its position, and its switch do not.
- The guide's "Recording a take" and the changelog are up to date for this step. The help column's text is unchanged, for step 4.
- The tests are in `tests/cleave/viz/test_take_waits.py`.

### 4. Documents (done)

- The user guide's **Recording a take**, the shortcut table, **Is a layer on screen?**, and the parts on the strip's number and arm buttons. Explain skipping forward to fill a section, and rewinding to redo one. Update the row for Left / Right in its table of keys, which says that skipping either way fills.
- The changelog and `README.md`, read through.
- [live-tuning-ui](../../../.claude/rules/live-tuning-ui.md): keys during a take, and what waits.
- The help column's text for recording, and any place that says the strip needs the focus.
- Screenshots that no longer match. Retake them if asked.

What changed along the way:

- The help column now lists the take's keys under **Recording** on the navigator, inspector, and preview during a take (`take_section` in `help_content.py`), and leaves out the panel's own Space, Esc, and R. Only the strip's help had them.
- The guide has no screenshot of a take. `editor-overview.png` is out of date, from phase 2 as well: it shows eye icons on the strip, a power icon on Timeline, the two old cards, and the old help text. It is still to be retaken.

### Second check in the editor (done)

1. Make a first video from a new project in one pass, as a new user would.
2. Fill all rows with nothing, arm them, then build the song from the number keys.
3. Let a take run to the end of the song. Start another from there.
4. During a take, try undo, solo, a layer switch, Fill all rows, and a clip drag. Each should say why it waits.
5. Save during a take, then close and open the project.
6. Try the browser, Play full screen, and Ctrl+T during a take.

## Left for later

- Recording from Play full screen: on the [roadmap](../roadmap.md).
- Phase 4: the single list of layers, and a lock on each text layer.
