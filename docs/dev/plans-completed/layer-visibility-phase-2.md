# Layers and clips, phase 2: one rule

The plan for phase 2 of the [layers and clips proposal](layer-visibility-proposal.md). A layer shows when it is on and one of its clips is under the playhead. The timeline switch, Automatic layer visibility, and the takeover all go.

Status: phase 2 is done, 2026-12-29, both checks in the editor included. Next is [phase 3](layer-visibility-phase-3.md).

**Done when** nothing in `cleave/` asks whether the timeline is on, and giving a row its own clips leaves every frame the same.

## Picking this up

- Work through the steps in order. Each one passes the tests and leaves the editor working.
- Stop after step 5 for the first check in the editor. Do not start step 6 until it has been tried.
- As each step finishes, mark it done here and note what the next one can use, as [phase 1](layer-visibility-phase-1.md) does.
- To run the full test suite, use the two parts described at the top of the phase 1 plan.

## What changes for the user

- Turning a layer off hides it, whatever its clips say. The navigator, the layer page, Mute on the Mixer, and the strip all have the same switch.
- Each visualizer row either follows its stem or has its own clips. New layers follow their stems.
- Editing a stem's clip makes the row the user's own. The Follow stem button puts it back.
- Fill all rows replaces Reset timeline.
- The layer's page says in words whether the layer is on screen, and why not.

## Decisions

These were settled on 2026-12-28, on top of what the proposal says.

1. **A take leaves the other rows alone.** Rows outside the take keep their clip opacity, blend, and fades. Rows in the take use their clip opacity, and step on and off without fades until it stops.
2. **Generate writes clips for layers that are off**, as Fill all rows does. It plans as if they were on, and they stay off. The message says how many: "1 layer still off". The plan may give the lead to a layer that is off, so its part shows only once it is turned on.
3. **A stem with more clips than the layer has presets holds the last preset.** The list does not start again. This is for layers whose presets change on each clip.
4. **A layer's lock stops edits, not its stem.** It refuses on/off, clip edits, filling, Follow stem, and recording. Clips placed by Cleave still move when something they depend on changes: a stem setting, the bar phase, a marker, or another layer going off. To pin them, make the row the user's own first. The Timeline lock also holds the stem settings.
5. **Visualizer locks cover clips in this phase.** Text layer locks wait for phase 4.
6. **Number keys on the strip jump to the layer outside a take.** This was in phase 3. Without it the keys would switch layers off for one phase.
7. **No backward compatibility.** Old keys are removed, with no conversion, format number, or check for old projects. Test projects are made again.

Smaller choices:

- On/off is not part of Undo, as now. Pressing the switch again reverses it.
- Arming a layer that is off is refused, and turning an armed layer off disarms it.
- Fill all rows refuses if any layer is locked, and names it.
- Generate leaves placed layers as they are. One that follows its stem goes on following it.
- Hard cut fades start on in a new project. Soft cut fades stay off.
- The on screen now line is on text layers too, with the reasons that apply to them.

## Data

| Today | Becomes |
| --- | --- |
| `timeline.enabled`, `render.layout.auto_visibility` | `follow_stem` on each layer, on by default |
| `render.layout.stem_sensitivity`, `stem_hold_bars`, `stem_hold_sec`, `stem_snap` | The same names under `timeline` |
| `timeline.lanes`, with an optional `baseline` | Only rows with their own clips have a lane, and `baseline` is always set |
| `override_slots`, `override_visible` in the session | Gone |

The rest of the project file waits for phase 4.

## Traps found in the code

- **Most code reads `timeline.lanes` directly.** A row that follows its stem has nothing there, so every reader left behind sees an empty row and raises no error. Beyond the frame path, this includes `clip_switch` in `preset_switching.py`, `on_segment_count` in `preset_list_populate.py`, and `fill_budget_spans.py`.
- **Tools that change every lane must skip rows that follow their stems.** These are the bar phase, song marker moves, Snap clips, and Set cut type. Setting the bar phase already moves the stems' clips by itself, so shifting them as well would move them twice.
- **The preset sync compares clips from before and after an edit.** `sync_each_clip_layers` would see a row that has just become the user's own as having had no clips. It has to compare with the stem's clips instead, or a preset removed by the edit goes back into the list in the wrong place.
- **Held clips become empty clips.** When a stem's clips outnumber the presets, making the row the user's own leaves the later clips with no preset. An empty clip already plays on with the preset before it, so the picture stays the same, but the layer then shows its usual "no preset" notice. While the row follows its stem, it should not.
- **`_stem_lanes` depends on which layers are on, not on which follow.** Keep it that way: a layer with its own clips still counts. Otherwise giving one row its own clips moves the others.
- **`transition` has two uses.** It is the stack fade for stems and the split wipe. Generate also reads it for split. Only the stack fade goes.
- **The strip draws one lane and edits another.** Phase 1 blocks edits on clips placed by Cleave for this reason. The block comes off in step 6, not before.

## First half: the rule

### 1. One on/off switch (done)

- **Start levels.** Always set a lane's `baseline`. Remove `layer_inherit`, `_inherit_for_slot`, and the `inherit` argument throughout `cleave/timeline.py` and its callers.
- **Off means off.** Check `layer.enabled` once, before the lane, live and in a render. Rows of layers that are off are dimmed.
- **The switch.** `LayerMutations.set_enabled` works whatever the timeline does, and refuses on a locked layer and during a take. Its message during a take points to the number keys. Mute, the navigator, the layer page, and the strip all call it.
- **The takeover goes:** `override_slots`, `override_visible`, `set_timeline_mute`, the back-to-timeline button, both menu items, and Shift+Enter.
- **The strip.** The power icon replaces the eye, on text rows too. During a take the number at the left of a visualizer row is a button that does what its key does. It is lit while the layer shows.
- **Number keys** on the strip jump to the layer outside a take.
- **Solo.** Starting a take ends solo and says so. The other visualizer rows already dim.

Tests: off hides a layer whatever its clips say, live and in a render; every control agrees, and each refuses during a take; number keys change nothing outside a take.

What the next steps can use:

- `TimelineRuntime.lane(slot)` is the way to read a row's clips. A slot missing from `timeline.lanes` was never given clips, and reads as one clip for the whole song (`whole_song_lane()`). `empty_lane()` is a row with no clips. Step 4 changes what a missing slot means.
- `timeline_levels_apply` and `layer_enabled_in_mix` check the switch before the lane. The visual limiter gets the layers that are off as `LimiterFrameState.off_slots`.
- A take starts from `timeline_committed_level`, the row's own clip opacity.
- The strip's view state has `enabled_slots` for the power icons and `showing_slots` for the number buttons, filled only during a take.
- `VisibilityOwner`, its navigator icons, and its Go to menu items are already gone: with one switch the icon no longer says who decides.
- `seed_timeline` gives layers that are off a clip too. Generate also plans them as if they were on, but does not yet say how many are off. That message is still for step 4.
- Text layers can be turned on and off during a take, since a take does not record them.

### 2. Keep the picture during a take (done)

- Decide levels, blend, and fades for each row. Only rows in the take leave the normal path.
- Rows in the take show their clip opacity from the take so far, with no fades.
- The visual limiter goes on working on every layer that shows.

Tests: starting a take changes no level, blend, or limiter weight on rows outside it; a row in the take plays at its clip's opacity.

What the next steps can use:

- `TimelineRuntime.playing_lane(slot)` is the lane the picture follows: the take so far on a row in one, else `lane(slot)`. The level, clip blend, limiter role, and Mixer card all read it. `lane(slot)` is still the row's own clips. Step 4 has to keep the two apart when `row_lanes` takes over the frame path.
- `TimelineRuntime.in_take(slot)` says whether a row is in the take. Use it on the frame path instead of `recording`, which is true for every row.
- `timeline_level_multiplier` steps for a row in the take, and fades and glides for the rest.
- A row in the take keeps the blend and role its clip had where the take began, until its first press. Presses carry neither, like the clips the take leaves.
- Preset changes do not follow the take. `clip_switch` reads the row's own clips until the take stops.

### 3. One set of fades (done)

- Clips placed by Cleave use the hard cut fades through `clip_fade_groups`. Remove `stem_presence_fades`.
- Turn hard cut fades on by default.
- Move Layout's **transition** to **Layout > Regions**, for the split wipe only.

Tests: with the default settings, a stem's fades match those from before this step, in stack; the split still steps on the cut and wipes.

What the next steps can use:

- `clip_fade_groups(session, slot)` gives the fades of every row, whoever placed its clips. Both are off for a layer in the split.
- `stem_presence_level` differs from `timeline_level_multiplier` only in the lane it reads, the take, and the glide, which a stem's clips never need. Once `row_lanes` gives the lane, step 4 can remove it.
- `DEFAULT_TIMELINE_HARD_FADES_ENABLED` is on and `DEFAULT_TIMELINE_SOFT_FADES_ENABLED` is off, for new projects and for files that do not say.
- The split's transition is on **Layout > Regions** under its own heading (`LAYOUT_TRANSITION_SECTION`). It is still `render.layout.transition` in the file. The Layout page now has only the mode, the lock, and Automatic layer visibility, which step 4 removes.
- The guide and help say that a layer following its stem uses the hard cut fades. Step 4 only has to change where they mention the timeline being off.

### 4. Follow stem on each layer (done)

The largest step. It removes both switches.

- **Add `follow_stem`** to the layer's config, session, and file. Move the stem settings to `timeline`.
- **One lane function.** `strip_lanes` becomes the only way to ask for a row's lane, so rename it to `row_lanes`. Each lane still says whether Cleave placed it, for the strip's colours and for editing. Move the frame path, Mixer, preset schedule, frame fill, visual limiter, and inspector onto it.
- **A layer with no analysis, or driven by the full mix,** gets one clip for the whole song.
- **Remove** `timeline.enabled`, `auto_visibility`, their setters and notifications, `seed_timeline`, `timeline_is_empty`, `stem_presence_applies`, and the `TIMELINE_OFF_*` messages.
- **Pages.** The Timeline root has no switch. The stem settings join the Timeline page, and dim with a reason while no row follows its stem. Automatic layer visibility leaves the Layout page.
- **Generate** sets the rows it writes to their own clips, including those of layers that are off, and says how many are still off. Until step 7, Reset timeline sets every row to its own clips too.
- **Rows that follow their stems stay read-only** until step 6. The message becomes "This row follows its stem".
- **Undo** holds `follow_stem` for each layer, and a change to it counts as a change.

Tests: a source scan finds none of the removed names in `cleave/`; the strip's level equals the picture's at sampled times for rows of both kinds, side by side, in stack and split; changing one row leaves the others' stem clips where they were; a project saves and opens with both kinds.

What the next steps can use:

- `cleave/viz/row_lanes.py` is the way to read a row. `row_lane(session, slot)` is its clips, `row_lanes(session)` adds whether Cleave placed them (`RowLane.derived`), and `playing_lane(session, slot)` is what the picture follows, the take included. These replace `TimelineRuntime.lane` and `playing_lane`, named under steps 1 and 2.
- `timeline.lanes` has a lane for exactly the slots whose `follow_stem` is off. Reading it for a row that follows its stem raises `KeyError`.
- `give_own_clips(session, slot, lane)` is the one place that ends following. Step 6 can call it with `row_lane(session, slot)` to take a row over with its edges unchanged.
- `follows_stem(session, key)` and `FOLLOWS_STEM_REASON` in `timeline_clip_edits.py` hold back edits. `ClipEditor.row_allowed(slot)` is the check for one row, and `allowed` is still the lock alone. Commands across rows skip the ones that follow. Step 6 removes these checks.
- An undo snapshot has `follow_stem` and the stems' lanes from before the edit, read with `EditSnapshot.row_lane(slot)`. `sync_each_clip_layers` already compares with that.
- `timeline_stem_controls.py` has the stem settings' setters, which do nothing while no row follows. The Timeline page rows dim with "No layer follows its stem".
- Part of step 5 is here already: switching a layer to timeline clip turns nothing on, and on a row that follows its stem it changes no clips and does not ask.
- Until step 5, such a layer holds the preset it is playing (`strip_presets`), and shows a problem: "Preset switching is set to timeline clip, but this layer follows its stem". Remove both there, the problem from `layer_problems.py`.
- With no switch on it, the Timeline root starts closed when a project opens.
- `tests/support/viz.py` gives layers their own whole song clips unless told `follow_stem=True`. `tests/cleave/viz/test_row_lanes.py` scans for the removed names.
- The guide's screenshots of the Layout page, Timeline page, and navigator are out of date, and `setup_capture.sh` still sets `timeline.enabled`. Both are for step 9.

### 5. Presets on a stem's clips (done)

- Work out each clip's preset from the list, in order, whenever the lane is worked out. Never store it.
- When the list runs out, the last preset holds. These clips are marked as continuing on the strip, and raise no notice.
- **Switching a layer to timeline clip** no longer turns anything on. On a row that follows its stem it changes no clips, so it does not ask.
- **Populate** counts the stem's clips when it decides how many presets to pick.

Tests: the presets on the strip match those played; a short list holds its last preset; changing a stem setting moves the clips and keeps the order.

What the next steps can use:

- `row_lane` deals the preset list onto a stem's clips (`deal_lane_presets` in `cleave/timeline.py`) when the layer changes preset on each clip. Every reader gets the presets with the clips, so `give_own_clips(session, slot, row_lane(session, slot))` in step 6 takes them over too.
- Clips past the end of the list hold no preset. On a row that follows its stem they are not short of one: `RowPresets.holds_last` marks them as continuing on the strip, and `layer_problems.py` does not count them. Once the row is the user's own, both do.
- `strip_presets` is gone. The strip uses `row_presets` for rows of both kinds.
- An empty list on a row that follows its stem shows "Preset switching is on, but the preset list is empty". Presets that no stem clip reaches show the usual spare notice.
- `edit_refusal` lets a locked row's clips move when something they depend on changes, as decision 4 says. While the timeline is locked it still refuses a list edit that changes their presets.
- When an edit replaces a row's clips outright, as Reset timeline does, the presets its clips held go behind the spares, for rows of both kinds. The first spare then plays first. Fill all rows in step 7 may want to keep the list's order instead.

### First check in the editor (done)

1. Play a new project in stack and in split. The rows and picture should change together, and look as they did before.
2. Turn layers off from all four places, and solo one.
3. Generate a timeline with one layer off. Undo it, and check that the rows follow their stems again.
4. Record a take with one armed row. Nothing else on screen should change as it starts or stops.
5. Change the stem settings on the Timeline page and watch the clips move.
6. Set a layer to change presets on each clip, with fewer presets than clips.

## Second half: the controls

### 6. Edits make a row the user's own (done)

- **One way in.** A single function turns a row's stem clips into its own, with the same edges, hard cuts, and presets. Every edit calls it first, inside its own undo step: drag, trim, roll, split, add, paste, delete, opacity, blend, cuts, preset, and recording.
- **Commands that change clips across rows** also make the rows they change the user's own. These are Snap clips and Set cut type. Song marker and bar phase moves do not: those clips move by themselves.
- **A drag** changes the row on the first motion past the drag threshold. A click only selects. Esc puts the row back to following.
- **The message** comes after the edit: "3 Vocals now has its own clips". A drag shows it on release.
- **Recording** works on armed rows of either kind. The row changes hands as the take starts, inside the take's undo step.
- **Locks.** A locked layer refuses every clip edit, arming, and on/off, not only those that change presets.
- **Selection and the pointer** work on clips placed by Cleave, with trim handles.

Tests: for each kind of edit and for recording, every layer has the same level and preset at every other moment, in stack and split; one Undo restores the clips, presets, and following; a drag ended with Esc changes nothing and shows no message; each edit refuses on a locked layer.

What the next steps can use:

- `EditHistory` hands rows over, so every way an edit can end is covered. Pass `rows=` to `recording` or `begin`, or call `take_over_rows(slots)` part way through, before writing to `timeline.lanes`. `cancel` and Undo put the rows back to following.
- A row whose clips the edit leaves as they were goes back to following, with no message. **Keep as my own** in step 7 changes no clips, so it cannot use `rows=`: call `give_own_clips` inside a `recording`. `follow_again(session, slot)` in `row_lanes.py` is the way back, for Follow stem.
- `own_clips_message(session, slots)` in `clip_presets.py` gives the message. `EditOutcome.taken` names the rows, for a command that has a message of its own.
- `clips_lock_reason(session, slots)` names the locked layers in an edit, and replaces `locked_each_clip_reason`. `ClipEditor.row_allowed(slot)` includes the layer's lock. `edit_refusal` puts back any edit that got past these checks, and a step that changed a layer's clips has `clips_scope(slot)`, so Undo waits for that lock.
- Generate and Reset refuse when any layer they would write to is locked, whatever its presets do. Snap clips and Set cut type leave locked layers out, and their dialogs say so.
- Moving a marker or the bar phase leaves a locked layer's own clips where they are, so locking pins them.
- `drop_moved_selection` runs each frame, and deselects a stem's clip that has moved away.
- When a layer has fewer presets than clips, an edit can still change a later clip's preset, by the rules rows with their own clips already had: a preset the edit frees goes to the first empty clip, and an empty clip plays on with a preset chosen just before it.
- In the guide, **Editing clips** and **Layers that follow their stems** describe the handover. Step 7 has to add the Follow stem button there.

### 7. Follow stem and filling rows (done)

- **Follow stem** goes on each visualizer row's header, with the waveform icon, lit while it follows. It asks before replacing the user's own clips, unless they match the stem's. Pressed on a row that follows, it keeps the clips as the user's own.
- **Follow stem, Fill whole song, and Clear row** go in the row's menu and on its page, under a count of its clips and where they come from. While the row follows, the page's button reads **Keep as my own**.
- **Fill all rows** takes the place of Reset timeline on the Timeline page and in the menus. Its dialog offers stems, whole song, or nothing, and says how many of the user's own clips it replaces. Its message says how many layers are still off.
- **Clear row and Fill whole song** ask about any clips on the row, a stem's included. Follow stem asks only when there are clips of the user's own to lose.
- Each is one undo step.

Header width is tight, so draw the strip to an image at 75% UI scale before settling the button's place.

Tests: each command from each place; when each one asks; Undo restores the clips, presets, and following; filling keeps every layer's on/off, and leaves text alone.

What the next steps can use:

- `row_fill_controls.py` holds all four commands in `RowFillController` (`controls.row_fill`). `state(slot)` says whether the row follows, has clips, would ask, or is refused and why. `row_clips_text` words the count.
- The header fits four buttons at 75% UI scale: arm, Follow stem, solo, power. It has no room for a fifth.
- The strip row's page now starts with a General group, `TIMELINE_ROW_FILL`, which shows with no clip selected. A line that says why the layer is on or off screen can go there, first.
- `Command.live_label` gives a page button words that follow the state.
- A fill keeps the preset list's order: `recording(..., keeps_list_order=True)`. Other edits still put replaced presets behind the spares.
- The strip has a new theme colour, `follow_bg`.
- Not tried in the editor yet: the button, the page, and the dialog. The guide's strip and Timeline page screenshots are out of date; step 9 can retake them.

### 8. Say why (done)

- **One function gives the reason** a layer is or is not on screen: yes, layer is off, another layer is solo, next clip at a time, no more clips, row has no clips, or stem has no sound.
- **On screen now** shows it on the layer's page and its row's page, and on a text layer's page.
- **The Mixer** card dims from the same function, and hovering the layer's name gives the reason.
- **An empty row** says why on the strip: the stem has no sound, or how to add a clip.
- **Hovering a stem's clip** says which stem placed it.

Tests: for each reason, the line, the Mixer card, and the picture agree.

What the next step can use:

- `cleave/viz/on_screen.py` has `layer_on_screen` and `text_on_screen`. The answer is on `TrackBlock.on_screen` and `TextLayerBlock.on_screen`, which replace `visible` and `stem_out`.
- There is one more reason than planned: "hidden in this take". The others would be untrue of a layer a take has out.
- It goes by the picture's level, so a layer counts as on screen through its fades. Before, the Mixer card dimmed as soon as the clip ended.
- A soloed layer's Mixer card is lit even when the layer is off, since it shows. M stays lit on it.
- A layer at 0% opacity still says "yes". The clips and the switch have it on; only its own opacity hides it.
- The line ignores the preset browser's audition, and a text layer held on the preview while its page is open.
- A stem that has sound but never enough for a clip gives "row has no clips" on the line. The strip says the stem is too quiet for the stem settings.
- The guide has a new section, **Is a layer on screen?**, under Reading the strip.
- Not tried in the editor yet: the lines, the Mixer tooltip, and the clip tooltip. The layer page, text layer page, and timeline row page have a new row, so their screenshots are out of date.

### 9. Documents (done)

- [User guide](../../user-guide/README.md): layers, timeline, Layout, Mixer, recording, and shortcuts. `CHANGELOG.md` and `README.md` get their changes in the step that makes them, and the guide's wrong statements are corrected there too, so this step is a read through.
- The changelog says that projects have to be made again.
- [live-tuning-ui](../../../.claude/rules/live-tuning-ui.md): the strip, row header, context menu, pointer, and keyboard parts, which describe the takeover and the timeline switch in detail.
- [AGENTS.md](../../../AGENTS.md): the file map.
- [The user guide skill](../../../.claude/skills/update-user-guide/SKILL.md): its scripts, wherever they turn the timeline on.
- Screenshots: retake them here, if asked.

What was found:

- The changelog now says what an old project loses: it opens with every layer following its stem, without the clips on its timeline.
- The capture scripts start from layers that follow their stems. `click_clip` reads the strip's own layout, so text rows and a wider row header no longer throw it off. The setup script runs, and the clicks land on a strip drawn without the editor. No capture has been run.
- The screenshots have not been retaken. Every one that shows the strip, the navigator, a layer's page, the Layout page, or the Timeline page is out of date.

### Second check in the editor (done)

Walk through the proposal's five tasks, under "Phase 0". Then:

1. Drag a stem's clip and press Esc. Drag it again and let go. Undo.
2. Try each edit on a row that follows its stem, and watch for any change elsewhere on screen.
3. Lock a layer that follows its stem, then change a stem setting. Its clips should move, and refuse to be edited.
4. Use the strip at 75% UI scale, in a dark and a light theme.

## Left for later phases

- Phase 3: number keys that work on the take from every panel, and rewinding a take to redo part of it.
- Phase 4: the single `layers` list in the project file and navigator, and a lock on each text layer.
- Phase 5: song markers that move text clips.
