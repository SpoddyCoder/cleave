# Layers and clips proposal

One rule for when anything shows, one list of layers, and a timeline strip that is always there. It replaces the timeline switch, Automatic layer visibility, and the Overlay section.

Status: done, 2026-12-29. All five phases are built and checked in the editor: see the plans for [phase 1](layer-visibility-phase-1.md), [phase 2](layer-visibility-phase-2.md), [phase 3](layer-visibility-phase-3.md), [phase 4](layer-visibility-phase-4.md), and [phase 5](layer-visibility-phase-5.md). Retaking the guide's screenshots and one title's wording are in [todos.md](../todos.md).

This is a clean break. Old project files are not converted, and old keys, switches, and code paths are removed rather than kept alongside.

Related: [text-layers-plan.md](../plans/text-layers-plan.md), [live-tuning-ui](../../../.claude/rules/live-tuning-ui.md), [architecture-principles](../../../.claude/rules/architecture-principles.md). Where this differs from the text layers plan (the Overlay section and its lock, markers leaving text alone), this wins.

---

## The problem

**When a layer shows is decided in too many places.** The controls override each other, often without saying so.

| Control | Where | What it does today |
| --- | --- | --- |
| Timeline on/off | Navigator, Timeline page | On: clips decide, and the strip opens. Off: clips are ignored, and the strip closes. |
| Automatic layer visibility | Layout page | Layers follow their stems, but only while the timeline is off. |
| Layer on/off | Navigator, layer page | Refused while the timeline is on. |
| Mute (M) | Mixer | On/off while the timeline is off, a temporary takeover while it is on. |
| Eye, number keys | Strip | A temporary takeover on a visualizer row. On a text row the same eye is the real on/off. |

**Text is timed on a strip that can vanish.** Turning the timeline off closes the strip, and the text rows go with it, although the text still shows in the video.

**The words are unclear.** "Clip" can mean a layer's clip or a text layer's, which follow different rules. "Layer" means a visual in one section of the navigator and text in another.

## The rule

> A layer shows when it is on and one of its clips is under the playhead.

This holds for every type of layer. There are no modes. What used to be modes are ways to fill a row with clips:

| Today | Becomes |
| --- | --- |
| Timeline off, layers follow their stems | The row **follows its stem**: Cleave places its clips and keeps them up to date |
| Timeline off, every layer on | One clip for the whole song |
| Timeline on | Clips the user placed, recorded, or generated |

### Goals

1. The strip always shows what will happen, whoever placed the clips.
2. On/off means the same thing everywhere, and nothing overrides it. Only a take makes it wait.
3. Every choice can be undone from the spot where it was made.
4. Nothing sits hidden behind something else.
5. A new user can put together a reasonable video in one play through, by arming rows and using the number keys.

## Words

| Word | Means |
| --- | --- |
| Layer | One thing on the picture, with a row on the strip. It has a type. |
| Type | **visualizer** (a Milkdrop preset driven by a stem), **text**, or **card** (text with a title). |
| Clip | A stretch of time when a layer shows. Every type has them. |
| Visualizer clip, text clip | Used only where the difference matters. |
| Follow stem | The row's clips are placed by Cleave from where the stem plays. |

Each part of the navigator answers one question: **Layers** is what, **Layout** is where, **Timeline** is when.

---

## The design

### Rows

A visualizer row either follows its stem or has its own clips. It never has both, so there is no second set of clips waiting out of sight.

- **New projects and new layers follow their stems.** A layer driven by the full mix gets one clip for the whole song, and so does every layer when the song has no analysis. A stem with no sound leaves the row empty, and the row says why: "The guitar stem has no sound in this song". An empty row of the user's own says "No clips. Double-click to add one, or arm the row and record with R".
- **Clips placed by Cleave look different:** a solid, darker shade of the layer's colour with a brighter outline. A see-through fill would take on the colours of the song sections behind it. A layer that is off is grey, so the two do not look alike. The row's header has a **Follow stem** button with the waveform icon, lit while it follows. Hovering a stem's clip says which stem placed it. It takes the place of today's back-to-timeline button.
- **They redraw** when a stem setting, the bar phase, or a song marker changes, so tuning those settings is visual.
- **Any edit makes the row the user's own.** Dragging, trimming, splitting, adding, pasting, deleting, or changing a clip's opacity, blend, cut, or preset first turns the stem's clips into ordinary ones, then makes the edit, all as one undo step. A message says so once the edit is made: "3 Vocals now has its own clips". A drag shows it on release, so a drag ended with Esc shows nothing. Nothing else on screen changes. Deleting still asks first, as every delete does.
- **Pressing Follow stem** on a row with its own clips asks before replacing them, and is one undo step. It does not ask when the clips are the same as the stem's, since nothing would be lost. Pressing it on a row that follows its stem keeps the clips as the user's own.

Text rows always have their own clips.

### Filling rows

- A visualizer row's right-click menu has **Follow stem**, **Fill whole song**, **Clear row**, and **Fill all rows**. The row's page has the first three as buttons, under a count of its clips and where they come from. While the row follows its stem, the Follow stem button there reads **Keep as my own**.
- **Fill all rows** does the same for every visualizer at once, and is on the Timeline page too. It replaces **Reset timeline**, a name nobody would look under to make every layer play throughout. It asks what to fill them with: **stems**, **whole song**, or **nothing**. A layer that is off gets its clips but stays off, and the message says so: "1 layer still off".
- **Generate timeline** writes each row's own clips, as now. A layer that is off gets clips too but stays off, and the message says so.

Each says how many of the user's own clips it replaces before it does so. Clear row and Fill whole song ask about any clips on the row, a stem's included. Follow stem does not ask when there are none of the user's own to lose.

### On and off

- Off means off. The layer is not drawn, and its row and clips stay, dimmed.
- The navigator's icon, the layer page's switch, Mute on the Mixer, and the strip row's button are all the same switch. It has the ordinary power icon on every layer, on the strip too, where it replaces the eye.
- The switch refuses during a take, with a message that points to the number keys.
- Solo still shows one visualizer over everything else, and leaves text alone. The other visualizer rows now dim while it lasts, as for off, with their power buttons still lit. Starting a take ends solo and says so, or the take would play out of sight.
- **On screen now**, a line on the layer's page and on its row's page, gives the answer in words: "yes", "no: layer is off", "no: 1 Drums is solo", "no: next clip at 2:48", "no: no more clips", "no: row has no clips", or "no: stem has no sound".
- The rest of the Mixer stays as it is. M is the on/off switch and no longer overrides the timeline. A card still dims while its layer is not showing, and hovering its name gives the same reason as the on screen now line.
- The temporary takeover goes, with its yellow eye, its menu items, and Shift+Enter. Solo covers looking at one layer, and a take covers trying a combination, since Undo drops it.

### Recording with the number keys

Playing layers in and out as the song runs is the quickest way to a decent video, so it has to be easy to start and hard to get wrong.

1. **Arm** the rows to record, with their arm buttons.
2. Press **R**, or the record button. The song plays.
3. Press an armed layer's number to take it out or bring it in.
4. Press **R** again to stop. Undo removes the whole take.

| Question | Answer |
| --- | --- |
| Must rows be armed first? | Yes, always. Only armed rows record, so a stray key cannot change a row the user did not choose. The others keep their clips and go on playing. R says so when no row is armed. |
| What does an armed row record? | Everything from the start of the take, which replaces its old clips even where no key is pressed. A row armed during a take records from that moment. |
| What does the number of a row that is not armed do? | Nothing, and a message says to arm it. |
| What if the row follows its stem? | It becomes the user's own as its recording starts, inside the take's undo step. Before that and after the stop, its clips are where the stem had them. |
| What if the layer is off? | It cannot be armed. A message says the layer is off, and a take that is running goes on. |
| Where do the keys work? | During a take the number keys belong to the take, whichever panel has the focus. Text fields and dialogs come first. |
| What about the mouse? | During a take, the number at the left of each armed row is a button that does what its key does. It is lit while the layer shows. |
| And outside a take? | They jump to the layer, on the strip as everywhere else, so a press just after stopping changes nothing. |
| Can a row leave early? | Yes, by disarming it. What it recorded is kept, even after rewinding, and its later clips survive. Disarming the last row ends the take. |
| What does rewinding do? | It means "redo from here" for the armed rows: later presses are dropped, and the old clips return there. |
| What does skipping forward do? | It fills. Each armed row holds what it is showing, on or off, over the part skipped, so a whole section can be set without playing through it. |
| Where does a take start? | At the playhead, or at the start of the song when the playhead is at the end. |
| What else works during a take? | Esc stops it, as R does. Undo, clip edits, switches, and filling rows wait until it stops, each with a message. |
| What shows on the strip? | Armed rows light their arm button, and tint from where their recording started to the playhead. They stay armed after the stop. |
| How do I start from an empty song? | Fill all rows with nothing, then arm them. |

Rows outside the take look the same as when it is not running. Rows in it play at their clip's opacity, without fades, until it stops. Snapping, tap latency, Ctrl+number (split the clip at this moment), and the clip's last opacity on return work as they do now. Text rows are not recorded.

### The strip

- On screen by default. **View > Timeline strip** (Ctrl+T) hides or shows it. This is an editor preference, not part of the project, and never changes the video.
- It cannot be hidden during a take, and starting a take shows it.
- Text rows come first, then visualizers, as now.

### One list of layers

- **Layers** in the navigator lists text first, then a rule, then visualizers: the same order as the strip, front to back.
- **+** opens a menu of the types: **visualizer**, **text**, or **card**. A visualizer is added at once; text and cards ask for their words.
- Rows can be dragged within their own group. Text cannot go between visualizers, because it is drawn after Post-FX. Under it, mirror, bloom, and the Washout Guards would change the words, and the split layout has no region for them.
- Visualizers keep their numbers, 1 to 8. Text layers keep their names.
- The **Overlay** section goes. Each text layer gets its own lock, like a visualizer. Holding text on screen while styling it moves to **View > Hold text on screen**, with V on any text layer's page.

### Which tools apply to what

Tools about time work on every clip. Tools about arranging the picture work on visualizers only.

| Every clip | Visualizer clips only |
| --- | --- |
| Grid, snapping, and Snap clips | Cut in, cut out, and the cuts page |
| Song markers, and clips moving with them | Opacity and blend |
| Move, trim, roll, split, copy, paste, delete | Presets on clips |
| | Generate, Fill all rows, Follow stem, and recording |

- Text does not take cuts. Its own animation already brings each clip in and out, and a cut would fade it twice. **Clip Cuts** becomes **Visualizer Cuts**.
- Moving a song marker carries text clip edges that sit on it. Today it leaves them behind. **Snap song markers** carries clips of every type too.
- **Snap clips** gets a tickbox for each layer. Text starts unticked, since lyrics rarely sit on the grid, and so do rows that follow their stem.
- **The bar phase** moves only clip edges that are on the grid. A setting chooses whether that is nothing, visualizers, or all layers, and starts on visualizers.
- None of these ever removes a clip. An edge with no room stays put.
- A selection still holds one kind of clip.

### Fades

Two settings fade a layer today: **Layer in / out** on Layout when it follows its stem, and the cut fades when it is on clips. Turning a row into the user's own would switch from one to the other and change the picture.

- A stem's clips use **hard cuts**, which is what `stem_presence_lanes` already marks them with.
- Hard cut fades start **on** in a new project. They last one beat, rise into the change, and fall away from it. That is what following a stem looks like in stack today, so nothing shifts when a row changes hands.
- Layout's **transition** is then only for the split wipe, and moves to **Layout > Regions**.

### Where the settings go

| Page | Holds |
| --- | --- |
| Timeline | Stem settings (sensitivity, change on, hold), Generate, Fill all rows, preset names, lock. No on/off. |
| Timeline > Grid, Visualizer Cuts, Markers | As now, with the changes above |
| Layout | Stack or split. Automatic layer visibility goes. |
| Layers | The list of every layer, and + |

The stem settings are for the whole project, and dim with a reason while no row follows its stem.

### Locks

- A **layer's** lock covers its settings and its clips, for every type, so a locked layer cannot be armed. It cannot be deleted either. Clips placed by Cleave still move when a stem setting, the bar phase, a marker, or another layer's switch changes.
- The **Timeline** lock covers every clip and marker on the strip, text included, and the stem settings.

---

## How it is built

### Data

- **Each visualizer says how it is timed:** follow its stem, or its own clips. This replaces `timeline.enabled` and `layout.auto_visibility`.
- **A lane stands alone.** Today a lane with no start level takes it from the layer's on/off switch (`layer_inherit`, `_inherit_for_slot`). That goes: the start level is always set, and on/off is checked once, before the lane.
- **One function gives a row's lane**, from the stem or from its own clips. The frame path, strip, Mixer, preset schedule, frame fill, and visual limiter all read it, and none of them asks which kind it is.
- **Lanes keep storing cues.** Clips are still worked out from them. Rewriting them as start and end pairs, as text has, would touch all of `cleave/timeline.py` and Generate, and the user would see no difference.
- **The two types stay separate in code.** `session.layers` is read in about 275 places, which all expect a stem and a preset. What they share (key, name, type, on/off, lock, order, clips) goes behind one small interface, grown from `strip_rows.py`, that the navigator, strip, and menus use.

### Project file

One `layers` list, front to back, each with an `id` and a `type`. A visualizer holds `follow_stem` or its cues, and a text layer holds its clips. `layer_z_order`, `timeline.lanes`, `timeline.enabled`, `render.overlays`, and `render.layout.auto_visibility` go.

Projects from earlier versions are not supported. There is no conversion and no check for them.

### Details that are easy to miss

- **The frame never goes dark.** When every stem is quiet, the stem lanes keep the last layers on, so each lane depends on the others. Work the lanes out over every visualizer that is on, whether it follows its stem or not. Otherwise giving one row its own clips would move the clips on the others.
- **Turning a layer off can move the stem clips on other rows**, for the same reason: something has to fill the dark. This is intended, and the strip shows it happening. Giving a row its own clips never does it.
- **A layer that is off** gets no stem lane today. Its row still needs one to draw dimmed: use its stem alone.
- **Redrawing during a take** must not lose a mouse press on a row's number. Redraw the clips without rebuilding the row headers.
- **Undo** has to restore whether a row follows its stem along with its clips. `EditSnapshot` holds neither that nor Automatic layer visibility today.
- **A drag on a stem's clip** changes the row on the first motion past the drag threshold, not on the press, so a click only selects. Esc puts it back to following.
- **Recording** already lets a row be armed part way through a take (`record_slot_start_sec`), and phase 3 keeps that.

### Where the code is

| Part | Files |
| --- | --- |
| What decides when a layer shows | `cleave/viz/layer_visibility.py`, `cleave/stem_presence.py` |
| The switches that go | `set_timeline_enabled` and `set_auto_visibility` in `cleave/viz/controls.py`, and `timeline.enabled` in 22 files under `cleave/` |
| First clips, start levels | `seed_timeline`, `timeline_is_empty`, `layer_inherit` in `cleave/viz/clip_presets.py` |
| On/off, Mute, takeover | `cleave/viz/layer_mutations.py`, `mixer_controls.py`, `timeline_controls.py` (`override_slots`, `override_visible`) |
| Recording | `cleave/viz/timeline_controls.py`, `input_dispatch.py` |
| Clip edits | `cleave/viz/timeline_clip_edits.py`, `timeline_text_edits.py`, `clip_clipboard.py`, `edit_history.py` |
| Strip | `cleave/viz/strip_rows.py`, `timeline_overlay.py`, the `timeline_strip_*.py` modules |
| Fades | `cleave/viz/clip_fades.py`, `stem_presence_level` in `layer_visibility.py` |
| Marker moves, snapping | `cleave/viz/song_marker_controls.py`, `timeline_snap_controls.py` |
| Navigator and pages | `navigator.py`, `inspector.py`, `row_sections.py`, `row_specs/` |
| Text layers | `text_layer_controls.py`, `overlay_controls.py`, `overlay_items.py` |
| Saving | `cleave/config_schema/layers.py`, `timeline.py`, `render/layout.py`, `render/overlays.py`, `editor.py`, `persist.py`, `assets/project-templates/`, `cleave/default_card.py` |

---

## Phases

Each leaves the editor working. All of them belong in one release, so that users meet the new model once. The project file changes in phases 2 and 4, so test projects have to be made again after each.

### Phase 0: Try it on paper (done)

Two earlier builds passed their tests and failed in use, so this one started as a clickable mock-up of the strip and navigator. What it showed is part of the design above, and the mock-up is not kept. Its five tasks are worth walking through again in the editor after phases 2 and 3:

1. Time a credits card in a new project.
2. Find out why the vocals layer is not on screen: its stem is quiet, it is off, another layer is solo, or it has no clip there.
3. Move one of a stem's clips, then go back to following the stem.
4. Make every layer play throughout.
5. Record a pass with the number keys, stop, and undo it.

Each should take no guessing and no visit to a second page to undo. In the mock-up, none needed a navigator page.

### Phase 1: The strip stands alone (done)

Separate the strip from the timeline switch. Add View > Timeline strip and Ctrl+T. Draw the stems' clips, or a whole-song clip, on the rows while the timeline is off, read-only for now.

Plan: [layer-visibility-phase-1.md](layer-visibility-phase-1.md).

**Done when** text can be timed whatever the timeline switch says, and the strip matches the picture in every state.

### Phase 2: One rule (done)

The largest phase. Remove both switches, the takeover, and start levels taken from on/off. Add Follow stem per row, edits that make a row the user's own, one on/off switch, dimmed rows during solo, the on screen now line, filling rows, and the change to fades. Recording works as now, with armed rows, on rows of either kind, except that the row's number takes the eye's place as the button to press during a take. The number keys jump to the layer outside a take, and a visualizer's lock covers its clips.

Plan: [layer-visibility-phase-2.md](layer-visibility-phase-2.md).

**Done when** nothing in `cleave/` asks whether the timeline is on, and giving a row its own clips leaves every frame the same.

### Phase 3: Recording from any panel (done)

R starts a take of the armed rows from any panel, and during a take the keys work whichever panel has the focus. Rewinding means "redo from here", and skipping forward still fills. The take stops at the end of the song, and whatever has to wait for it says so.

Plan: [layer-visibility-phase-3.md](layer-visibility-phase-3.md).

**Done when** a new project can go from opening to a finished take by arming rows, then using R and the number keys from any panel, and one Undo restores every row.

### Phase 4: One list of layers (done)

The merged navigator list, + with a type, a lock per text layer, Hold text on screen, the new project file, and the new words throughout.

Plan: [layer-visibility-phase-4.md](layer-visibility-phase-4.md).

**Done when** the Overlay section is gone, and a project saves and opens with every type of layer.

### Phase 5: Shared time tools (done)

Markers carry text clips, Snap clips chooses its layers, the bar phase leaves clips that are off the grid alone, and the cuts page is renamed. One shared piece of code moves clip edges for all of them.

Plan: [layer-visibility-phase-5.md](layer-visibility-phase-5.md).

**Done when** all of these tools move clip edges through the same code, none of them can remove a clip, and text moves only where the user asked for it.

Pasting lyrics and tap timing, phases 5 and 6 of the [text layers plan](../plans/text-layers-plan.md), come after this.

## Settled questions

1. **A layer set to change presets on each timeline clip, while it follows its stem,** plays its preset list in order, one entry for each clip. When the list runs out, the last preset holds. Stem clips move as settings change, so they cannot hold a preset each: the presets are worked out as the timer's are and never stored. "A new preset every time the vocals come in" then needs only a list long enough. Turning the row into the user's own writes those presets onto the clips.
2. **Arming stays, and is always needed to record.** An earlier version of this design let any row join a take when its number was pressed. That lost the protection arming gives a finished timeline, and having it both ways, depending on whether a row was armed, would be harder to explain than one rule.
3. **The Timeline lock covers text clips.** The text layers plan kept them apart so that lyrics could be timed with the timeline off or locked. The switch is going, and one lock for the whole strip is easier to explain.
4. **The strip may be tall in a small window.** A new project has five or seven rows, and the strip stops at half the window and scrolls. Ctrl+T hides it.

## What this gives up

- **Switching the whole timeline off to compare.** Fill all rows and Undo do the same in two steps.
- **Holding a layer on or off without changing anything.** Solo and a take that is then undone cover most of it.
- **Clips kept while a row follows its stem.** An earlier version of this design kept them. Recording ruled it out: a take cannot stop to ask whether to overwrite clips the user cannot see.

## Alternatives set aside

| Option | Why not |
| --- | --- |
| One project-wide setting: always, with stems, or on clips | Still a mode, and it cannot mix. The rows show the difference, so a choice for each row needs no explaining. |
| The strip always on, with a **Clips** switch on it (built, then reverted) | Automatic layer visibility stayed on another page, still overridden without a word. |
| A **Layers** row with a **Use clips** button (built, then reverted) | The button disappeared once pressed, leaving no way back. |
| A second timeline for text | It duplicates the grid, snapping, and markers, and splits one song over two strips. |
| Text anywhere among the visualizers | Post-FX, the guards, and the split would act on it. A text layer could later have a setting to be drawn before Post-FX. |

## Lessons from the reverted builds

- **Look at it, not only at the tests.** Drawing the strip to an image with `TimelineOverlay.draw` caught clipped text without opening the editor.
- **Row numbers.** About 100 tests count strip rows. Give `make_timeline_controls` in `tests/support/timeline.py` a layer rather than a row number.
- **`strip_rows.py` must stay light.** Importing `timeline_strip_state.py` from it makes a circular import.
- **Undo and redo** can change which rows exist, so fit the focus, selection, armed rows, and open page to the rows afterwards.
- **Header width** is tight, most of all at 75% UI scale.

## Tests

- Giving a row its own clips, by each kind of edit and by recording, gives the same level for every layer at every other moment, in stack and in split.
- Every control refuses to turn a layer on or off during a take, and starting a take ends solo.
- Follow stem does not ask when the row's clips match the stem's, and a drag ended with Esc shows no message.
- The on screen now line and the Mixer card agree with the picture for each reason a layer is missing.
- Off hides a layer whatever its clips say, live and in a render, and every on/off control agrees.
- Follow stem asks before replacing clips, and Undo restores the row, its presets, and whether it followed.
- Changing one row leaves the others' stem clips where they were.
- A take changes only the armed rows, from the moment their recording started.
- Number keys act on the take from every panel, and change nothing outside one.
- Text can be timed with every visualizer row following, filled, or empty.
- Hiding the strip marks nothing as unsaved.
- Generate, Fill all rows, cuts, and recording leave text alone. Markers, Snap clips, and the bar phase move it when asked.

## Documents

- The user guide's Layers, timeline, Layout, Mixer, Overlay, and shortcut sections, and most full-window screenshots.
- The changelog, including that projects from earlier versions have to be made again.
- Help text, [live-tuning-ui](../../../.claude/rules/live-tuning-ui.md), and the file map in [AGENTS.md](../../../AGENTS.md).

## Done when

- A new user can say why any layer is or is not showing by looking at its row.
- No control is overridden by one somewhere else.
- Text can be timed without touching a visualizer.
- A first video takes one pass with armed rows and the number keys.
