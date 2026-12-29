# Layers and clips, phase 5: shared time tools

The plan for phase 5 of the [layers and clips proposal](layer-visibility-proposal.md). Tools that change time work on the clips of every type of layer, through one shared piece of code. Tools that change the picture stay with visualizers, and are named for them.

Status: built, 2026-12-29. All six steps are done, and it waits for the second check in the editor. The first check is still to be marked done here. [Phase 4](layer-visibility-phase-4.md) has its second check in the editor first.

**Done when** song markers, Snap clips, and the bar phase all move clip edges through the same code, none of them can remove a clip, and text moves only where the user asked for it.

## Picking this up

- Work through the steps in order. Each one passes the tests and leaves the editor working.
- Stop after step 2 for the first check in the editor. Do not start step 3 until it has been tried.
- As each step finishes, mark it done here and note what the next one can use, as [phase 4](layer-visibility-phase-4.md) does.
- `CHANGELOG.md`, `README.md`, and the guide change in the step that makes them wrong. Step 6 is a read through.
- No backward compatibility: replaced names and code go in the same step. The project file gains two keys, which have defaults, so test projects do not have to be made again.
- To run the full test suite, use the two parts described at the top of the [phase 1 plan](layer-visibility-phase-1.md).

## What changes for the user

- Moving a song marker takes text clip edges that sit on it, as it does a visualizer's.
- **Snap song markers** takes the clip edges on each marker along too. Today it leaves every clip behind.
- **Snap clips** has a tickbox for each layer, whatever it snaps to. Text, and visualizers that follow their stems, start unticked.
- The bar phase moves only clip edges that are on the grid. Today it also pulls every other edge onto a beat. A new setting, **bar phase moves**, chooses which types it applies to.
- None of these removes a clip. Today, Snap clips can make a short one vanish.
- **Clip Cuts** is now **Visualizer Cuts**, and **Set cut type on clips** is **Set visualizer cuts**.

## Decisions

These were settled on 2026-12-29, on top of what the proposal says.

1. **One shared piece of code moves clip edges**, on any type of row. The four tools choose which edges move and where to. Room, joins, locks, and the selection are handled once.
2. **Snap clips has a tickbox for each layer.** Text starts unticked, and so does a visualizer that follows its stem, so that a bulk snap does not quietly make its clips the user's own.
3. **The bar phase moves only edges on a beat or a bar.** The rest stay exactly where they are, unless **move off-grid edges** is on. Then they move by the same beats and keep their place between them. It starts off.
4. **bar phase moves** has three choices: **nothing**, **visualizers**, or **all layers**. It starts on visualizers: their clips are usually arranged to the grid, while words follow the singing, even when one happens to start on a beat.
5. **Snap song markers carries the clip edges on each marker.**
6. **The renames** above.

Smaller choices:

- **"On" a marker or a beat means exactly on it,** within `SONG_MARKER_CUT_MATCH_EPS`, as for markers today. An edge that is only close does not move.
- **move clips with markers** covers Snap song markers as well as dragging and typed times. With it off, only the markers move.
- **An edge on a song marker stays with its marker when the bar phase changes,** since markers do not move with it. Snap song markers to bars then takes both to the new bar. With move clips with markers off, such an edge is treated like any other.
- **Edges without room.** A dragged marker's edge stops as far along as it can, as now. In the other three tools the edge stays where it was, since part of the way would leave it on neither the old place nor the new. The dialog or message says how many stayed.
- **No clip is removed, whatever its type.** This changes Snap clips for visualizers too: a clip shorter than the grid keeps the edge that has no room, rather than vanishing along with its preset. Two clips may still close a gap and touch.
- **Rows that follow their stems** move by themselves when a marker or the bar phase changes, as now, whatever the new setting says.
- **Locks** are as now. A locked layer's own clips stay put, and the Timeline lock refuses all four tools.
- **Generate timeline** is not part of this. It snaps clips it has just made, and keeps its own code for that.

## The shared code

A row has edges. An edge is a time where a clip starts or ends, and a time two touching clips share is one edge. The start of the song and the end of a clip that runs to the end of the song are not edges.

The shared code takes, for each row, the new time of each edge that should move, and gives back the row's clips and which edges stayed. It works in two layers:

- **`cleave/clip_edges.py`**, with no session: the rules for room, over plain times. It serves cues and text clips alike.
- **`cleave/viz/edge_moves.py`**: reads a row's edges by its key, leaves out locked rows, writes the result back to its lane or its text layer, and keeps the same clips selected.

**All the edges move at once.** Moving them one at a time lets a clip be blocked by a neighbour that is about to move as well.

**How an edge is refused.** Give every edge its new time. Where a clip would be shorter than `MIN_CLIP_SEC`, or would cross another, put back the edge of that clip that moved furthest, or the later one if they moved the same. Repeat until nothing is wrong. This always ends, since the clips as they were are allowed. A clip that was already shorter than the minimum may keep its length.

## Data

Two new keys under `timeline`:

```yaml
timeline:
  markers_move_clips: true
  bar_phase_moves: visualizers   # nothing, visualizers, all_layers
  bar_phase_moves_off_grid: false
```

What Snap clips has ticked is kept until the editor closes, and is not saved.

## Traps found in the code

- **Two edges landing together lose one.** `canonicalize` in `cleave/timeline.py` keeps the last cue at a time. When a clip's end and the next one's start land together, the start has to win, or the next clip is lost. Where both edges of one clip land together, the clip goes. The shared code has to settle both cases before it builds a lane.
- **`clip_edges_at` looks for a start before an end**, so a shared boundary counts once. The message counts edges, so text has to count the same way.
- **The end of the undo step does not check text locks.** `edit_refusal` in `clip_presets.py` covers visualizers only. The shared code has to leave out locked text rows itself.
- **The selection names clips by their start.** Moving a start has to move the selection with it, and `session.text.selected_text_clip` for text (`_keep_selection` in `timeline_text_edits.py`).
- **Bars may not sit exactly on beats.** With the bar phase at 0, `phased_bar_times` gives the detected bars untouched. Test an edge against both the beats and the bars before asking which beat it is nearest.
- **The grid carries on past the detected beats.** Snapping uses the same spacing before the first beat and after the last (`snap_time_to_beats`), so the test for being on the grid has to as well. Otherwise a clip snapped in the intro would stay behind.
- **The start of the song.** A clip that starts at 0:00 has no edge there, though 0:00 can be a beat. The bar phase must not open a gap before it.
- **A bar phase of 2 is halfway.** Bars are then two beats from the markers either way, and the nearest bar on a tie is the earlier. Snap song markers may move markers back two beats while other clips went forward two. Watch for this in the second check.
- **Typing a bar phase** nudges once per beat (`_write_bar_phase`), and quick nudges join one undo step. An edge that stayed for one nudge is still on the grid for the next, so it can move then. Work the whole change out in one go when it is typed.
- **Snap clips takes rows over.** `recording(rows=...)` names every unlocked visualizer today. It should name only the ticked ones.
- **Set visualizer cuts shares `unlocked_lanes`** and `locked_rows_info` with Snap clips. It keeps them, for visualizers only.
- **The clip page has a Cuts group too:** `TIMELINE_CLIP_CUTS_SECTION` and `TIMELINE_CLIP_CUTS_HEADER` are for one selected clip, and keep their names. The page being renamed is `TIMELINE_CUTS_SECTION`, with the id `timeline.visualizer_cuts`.

## First half: markers

### 1. The shared code (done)

Nothing changes on screen.

- **Write both modules,** for visualizer and text rows, with both ways to treat an edge without room.
- **Move dragging and typing a marker's time onto them,** for visualizers only. `clip_edges_at` and `move_clip_edges` go.

Tests: the rules, run over a visualizer row and a text row with the same times, give the same answer; touching clips stay touching; a gap can close; a clip that would shrink to nothing keeps an edge; two neighbours moving the same way do not block each other; words, titles, levels, cuts, and presets stay with their clips; the selection follows. `test_marker_clip_edges.py` passes as it is.

What the next steps can use, all in `cleave/viz/edge_moves.py` and taking row keys of any type:

- `edges_at` finds the edges on a time, by row. It leaves out locked rows and rows that follow their stems.
- `move_row_edges` takes the new time of each edge, by its old one, on each row, and returns how many edges moved and stayed. An edge without room stays; with `stop_short` it goes as far as it can, as a dragged marker's does. It skips a row that still follows its stem, so Snap clips has to take its ticked rows over first.
- `plan_row_moves` gives the same answer for one row without changing it, for the counts in a dialog. It works on a row that follows its stem too. `row_edges` lists a row's edges.
- `move_row_edges` moves the selection, and `session.text.selected_text_clip`, with the clips.

### 2. Markers carry every type (done)

- **Dragging and typed times** take text edges. Cancelling puts them back.
- **Snap song markers** takes the edges on each marker along, in the same undo step. When two markers merge, both sets of edges go to the one time, and a clip between them keeps the edge that has no room.
- **Its dialog** says how many clip edges move, and how many stay for want of room. Its help no longer says that clips do not move.
- **Help** for move clips with markers names every layer, and Snap song markers.

Tests: a marker with a visualizer edge and a text edge on it, dragged, typed, cancelled, and undone; a locked card stays; the setting off, for each way of moving a marker; the Timeline lock and a take; two markers merging with a clip between them, for each type; a stem's row is not made the user's own.

What the next steps can use:

- `count_row_moves` in `edge_moves.py` gives the counts `move_row_edges` would, over several rows, without changing them. Like it, it skips a row that still follows its stem, so the Snap clips dialog needs `plan_row_moves` for a ticked row that does.
- `_with_edges` and `_edge_count` in `song_marker_controls.py` word the counts. The dialog says "Moves 3 clip edges with them" and "No room to move 1 clip edge", each on its own line.
- The user guide, the changelog, and the marker part of live-tuning-ui are up to date for this step.

### First check in the editor

1. Put a card and a visualizer clip on a marker. Drag the marker, type a time for it, press Esc part way through a drag, and undo.
2. Place some markers with snapping off, put clips on them, and run Snap song markers. Do the clips go where you expect?
3. Put two markers close together with a short text clip between them, and snap them so that they merge. Are the words still there, and does the dialog say so?
4. Lock the card and try again.

## Second half: the grid

### 3. Snap clips (done)

- **Layers first.** A **Layers** section has a tickbox for each layer, in strip order, whatever the target. A locked layer shows as locked, as in Randomize presets. The section scrolls when there are many.
- **What starts ticked.** Unlocked visualizers with their own clips. After that, the dialog opens as it was last confirmed, except that a row following its stem always starts unticked.
- **Then snap to:** beats, bars, or song markers.
- **For song markers only,** **per marker** and **proximity**. Per marker is **closest on each layer**, or **closest of all**, which was Closest Wins. The choices of one visualizer go, since ticking one does the same.
- **The info line** counts the edges that move and those that stay for want of room, says which ticked rows will stop following their stems, and says "Tick at least one layer" when none is ticked.
- **Snapping to a marker** chooses from edge times, so it no longer needs lanes. `snap_lanes_to_song_markers` goes, and `snap_lane_to_beats` is left to Generate.
- **Snap clips to markers** opens the same dialog, on song markers.

Tests: what starts ticked, and what is ticked the second time; a project with text only; only ticked rows change, and only they stop following; each target on a text row; closest of all across a visualizer and a text row; dense lyrics snapped to bars keep every clip and every word; a short visualizer clip survives; the counts in the dialog match what happens; a locked layer cannot be ticked; one Undo restores every row.

What the next steps can use:

- `edge_count_text` in `edge_moves.py` words a count of edges, for step 4's message. `row_spans` gives a row's clips as times.
- `closest_to_markers` in `clip_edges.py` chooses the edges that go onto song markers. An edge already on a marker stays with it, and that marker takes no other. So the marker at 0:00 does not pull in the end of the clip that opens the song.
- `unlocked_lanes` and `locked_rows_info` are now in `timeline_cut_controls.py`, for visualizers only.
- A form can scroll one section and keep the rest on screen, with `visible_rows` and `scroll_section`. Snap clips shows eight layers at once.
- `move_edges` used to loop for ever on clips that overlap by a rounding error. It now leaves them as they are.
- The user guide, the changelog, and live-tuning-ui are up to date for this step.

### 4. Bar phase (done)

- **Only edges on the grid move,** by as many beats as the phase does. `shift_lane_cues_by_beats` goes.
- **bar phase moves** and **move off-grid edges** sit under bar phase, in a **Bar phase** group of their own on Timeline > Beat / Bar Grid, with bar grid at the top of the page under **General**. They follow the Timeline lock, as their neighbours do.
- **Edges on a song marker stay,** while move clips with markers is on.
- **The message** says what happened: "Bar phase +1, moved 12 clip edges". When some stayed on markers, it adds "4 stayed on song markers".
- **The setting** goes in `config_schema/timeline.py`, both templates, the session, and the view state. Follow the `change-touchpoints` skill.

Tests: an edge off the grid does not move by any amount; edges on a beat and on a bar do, on a song whose bars are not exactly on its beats, and before the first beat; each choice, with text and visualizers both on the grid; an edge on a marker, with move clips with markers on and off; a clip starting at 0:00; forward then back returns every edge that moved; typing 3 gives the same as three presses; a stem's row moves under every choice; the setting saves and opens.

What the next steps can use:

- `shift_times_on_grid` in `timeline.py` says where times on a beat or a bar go. An edge on a bar goes to a bar, even one a little off its beat.
- **A run of changes is worked out from its start.** `TimelinePhaseController.shift` keeps the clips as the first press found them, until something else changes them. So typing 3 is the same as three presses, an edge that passes a song marker does not catch on it, and going back returns every edge. `own_row_clips` and `restore_row_clips` in `edge_moves.py` do the keeping.
- Typing a lower bar phase still goes forward to it, as pressing Right does: from +3, typing 0 moves the clips one more beat on, not three back.
- The message also says how many edges had no room.
- The user guide, the changelog, and live-tuning-ui are up to date for this step, so step 6 has only to read them through.

### 5. Names (done)

- **Visualizer Cuts** for the page, with the tab still **Cuts**, and its id `timeline.visualizer_cuts`. **Set visualizer cuts** for the button, menu item, and dialog.
- **Everything that mentions them:** help, info lines, Generate timeline, and the user guide script's list of pages.
- The rest of [the todo about this page in split](../todos.md) stays there, with the new names.

Tests: nothing on screen says "Clip Cuts" or "Set cut type on clips", checked as `test_wording.py` checks for "overlay".

### 6. Documents (done)

- **The user guide.** `song-markers-and-generate.md` has moving clips with markers, and Snap song markers. `timeline.md` has the bar phase, Snap clips, and bulk clean-up. `text-and-credits.md` has what Snap clips does with text. `clips.md`, `the-editor.md`, `timeline.md`, and `song-markers-and-generate.md` have the renames.
- **The changelog and `README.md`,** read through.
- [live-tuning-ui](../../../.claude/rules/live-tuning-ui.md) is up to date for the bar phase. The new files are already in the file map in [AGENTS.md](../../../AGENTS.md).
- **Screenshots** that no longer match. Retake them if asked. `song-markers.png` still says Clip Cuts in the navigator, and it, `editor-overview.png`, `timeline-clip-menu.png`, and `help-in-dialog.png` are from before phases 2 and 4.

### Second check in the editor

1. Generate a timeline, add a few lyrics by hand, and change the bar phase with each choice of bar phase moves. Then run Snap song markers to bars. Does the arrangement land where you expect at +1, +2, and +3?
2. Is it clear why some edges stay on their markers?
3. In a new project, where every visualizer follows its stem, open Snap clips. Is it clear why nothing is ticked?
4. Snap a row of short lyrics to bars. Read the info line before you confirm, then check every word is still there.
5. Open Snap clips with eight visualizers and four text layers. Does the dialog fit, and can the keys reach everything?

## Left for later

- Pasting lyrics and tap timing: phases 5 and 6 of the [text layers plan](text-layers-plan.md).
- Making Visualizer Cuts clearer in split: in [todos.md](../todos.md).
