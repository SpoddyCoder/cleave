[User guide](README.md)

# Editing clips

A clip is a stretch of time when a layer plays. This page covers moving, trimming, and copying a visualizer's clips on [the timeline](timeline.md), the presets they play, and how visualizers fade in and out at their edges. Text layers have clips too, which hold their words; see [Text on the strip](text.md#text-on-the-strip).

## Selecting and changing clips

A layer's lock and the timeline's lock each hold its clips, whether it is a visualizer or text. For text that includes how each clip looks and where it sits. With either on you can still select them, but not change them. A locked visualizer that follows its stem still moves with it; to pin its clips, click its waveform button to keep them as your own, then lock it.

Click a clip to select it and edit its details in the inspector. The inspector's title names the visualizer, such as Timeline > VIZ 1: Mix > Clip, with the clip's start and end under it. Its settings sit under headings: **Preset** (the preset, and what happens to it at the clip's start), **Timing** (start and end), **Cuts** (cut in and cut out), and, on a visualizer outside the split screen, **Mix** (opacity and blend).

| To do this | Do this |
| --- | --- |
| Add a clip | Double-click a gap, or right-click it and choose Add clip here. The clip is one bar long, or ends at the next clip. |
| Replace the preset playing in a clip | Double-click the clip where the preset plays. This opens the [preset browser](presets.md#browsing-presets). |
| Move a clip | Drag it. |
| Trim a clip | Drag either end. |
| Roll the edit point between two touching clips | Drag the centre of the join; one clip grows as the other shrinks. |
| Trim one of two touching clips | Grab just inside that clip, next to the join, and drag. This opens a gap. |
| Split a clip | Ctrl+K splits at the playhead. The context menu's Split submenu splits at the playhead or where you right-clicked. |
| Delete a clip | Press Delete, then confirm. |
| Nudge its opacity | `,` and `.` nudge it down and up by 1%, or by 10% with Ctrl. |
| Change its transitions | C cycles the cut in, and Shift+C the cut out. |

The pointer shows what a drag will do: a four-way arrow moves a clip, a bracket with an arrow trims one end, and a left-right arrow rolls a join or moves a song marker.

Each clip also has its own **blend** mode, set in the inspector or with B. **layer**, the usual choice, keeps the visualizer's own.

![Right-click menu on a clip](images/timeline-clip-menu.png)

### Selecting several clips

Select several clips to edit them together, on one visualizer or across visualizers. Every selected clip is outlined.

| To do this | Do this |
| --- | --- |
| Add a clip to the selection, or take it out | Ctrl+click it. |
| Select a run of clips | Click the first, then Shift+click the last. Every clip between them in time, on those visualizers and the visualizers between, is selected. |
| Select every clip | Ctrl+A on the strip, or **Edit > Select all clips**. On a visualizer's row this takes every visualizer clip, and on a text row every text clip. For those of one text layer, use [**All**](text.md#the-clips-buttons) above the tabs on any of its pages, or **Select all clips** in the right-click menu of its row. |
| Clear the selection | Click a gap. Clicking a clip on its own selects just that clip. |
| Move them together | Drag any selected clip. They keep their spacing and stop together when one meets another clip or the start or end of the song. |

The clip keys act on every selected clip: `,` and `.` nudge each one's opacity, B, C, and Shift+C set them all to the next blend, cut in, or cut out after the clip you clicked last, Delete deletes them all once you confirm, and Ctrl+K splits each one the playhead crosses. Each is one step for Ctrl+Z. Dragging an end still trims only that clip.

The inspector shows the selection on the page of any visualizer it includes, titled such as Timeline > 6 clips on 3 visualizers (or Timeline > VIZ 1: Mix > 4 clips on one visualizer), with the span from the first clip's start to the last one's end under it. It lists cut in, cut out, and, when one of the visualizers is outside [the split screen](layers.md#the-split-screen-in-the-list), opacity and blend; a setting that differs between the clips reads **mixed**, and changing it sets it on them all. A clip's preset, its start and end, and what happens at its start belong to one clip, so they show only when it is selected on its own. Right-click a selected clip for the items that act on them all: Split at playhead, Cut in, Cut out, and Delete clips.

### Copying and pasting clips

With the strip focused, the clipboard keys act on clips:

| Key | What it does |
| --- | --- |
| Ctrl+C | Copy the selected clips. |
| Ctrl+X | Cut them: copy, then delete. |
| Ctrl+V | Paste at the playhead, starting on the focused row. |
| Ctrl+D | Duplicate: put a copy straight after the selection. |

Clips copied from several visualizers paste the same number of visualizers down and the same distance apart, so a run of clips across the first two visualizers lands on the same pair of rows when you paste on the first. If the copy reaches below the bottom visualizer, Paste says so and does nothing. A paste goes over whatever is there: clips under it are cut where it starts and ends, and the parts outside it stay. Afterwards the pasted clips are selected and the playhead sits at their end, so pressing Ctrl+V again lays another copy straight after. With placement snap on, the paste snaps like any clip.

A pasted clip keeps its opacity, blend, and cuts. On a visualizer whose presets change on each clip it also keeps its preset, which joins that visualizer's preset list; on other visualizers the visualizer's own presets play. Right-click a clip for Cut, Copy, and Duplicate, or a clip or a gap for **Paste here**, which pastes at the time you clicked. **Edit > Cut**, **Copy**, **Paste**, and **Duplicate** do the same while the strip is focused. Each is one step for Ctrl+Z.

## Presets on clips

To cut from one preset to another, set the visualizer's **preset switching** to **timeline clip**, and [each clip holds its own preset](#choosing-a-preset-for-each-clip). Visualizers can change presets in other ways too, and every row shows what its visualizer's presets do:

| Preset switching | What the row shows |
| --- | --- |
| never | The visualizer's preset on the first clip, and a hooked arrow (the preset continues) on the others. |
| timer | Each preset at the time it plays, with a faint line inside a clip where the preset changes. A clip that opens partway through a preset already shown has the hooked arrow. The names follow the list, the preset duration, and your clips as you change them; your clips are never cut. |
| projectM | "projectM" on the first clip, and the hooked arrow on the others. projectM's own timing can't be worked out ahead of time. |
| timeline clip | The preset each clip holds. On a visualizer that follows its stem, clips past the end of the preset list have the hooked arrow, since the last preset carries on. |

A timer or projectM visualizer with an empty preset list plays its own preset, so its row looks as it does for never.

Names are shortened to fit. On a clip below 50% opacity the name gets smaller, down to a minimum size. Drag the timeline taller and the names grow a little with the rows. Click a clip to see its preset in the inspector.

To take the names and hooked arrows (red ones too) off the strip, set **preset names on clips** to hide, under **General** on the **Timeline** page. The lines between presets stay, and clicking a clip still shows its preset in the inspector.

Select a clip and the inspector's **preset** row shows what plays during it, on every visualizer, with the preset's markers and its place in the preset list. Double-click it, or press Enter, to open the preset browser at that preset's folder and replace it with any preset, from that folder or any other:

| Preset switching | The clip's preset row | Replacing it |
| --- | --- | --- |
| never | The visualizer's own preset, and its place in its folder. Left/Right steps through the folder. | Changes the visualizer's preset, so every clip plays the new one. |
| timer | The preset playing as the clip starts. | Replaces that preset list entry, wherever the timer plays it. |
| projectM | projectM. | Nothing to replace: projectM picks from the preset list as it plays. Double-click or Enter opens the visualizer's Milkdrop Preset page instead, to change its preset switching or preset list. |
| timeline clip | The clip's own preset. See [Choosing a preset for each clip](#choosing-a-preset-for-each-clip). | Gives the clip the new preset. |

Right-click the clip's preset row for the same preset choices as the clip's own right-click menu on the strip (the **Preset** items on a timeline clip visualizer, **Replace preset** and **Convert to timeline clip** on a timer visualizer, **Browse presets** when switching is never), plus **Copy** and the curation items: **Favourite**, **Tags**, and **Blacklist**. F, T, and B on the highlighted row do the same as on the Milkdrop Preset page's preset row.

The timer follows the song, including while the visualizer is off, so a preset whose time falls wholly in a gap is not seen, and a short list starts again from the top. Right-click a timer visualizer's clip to **Replace preset** (the list entry that plays where you clicked) or **Convert to timeline clip** (below).

### Choosing a preset for each clip

Set **preset switching** to **timeline clip** on the visualizer's **Milkdrop Preset** page. Each clip then either starts a new preset or continues the preset of the clip it touches before it. A clip after a gap always starts a new one. Splitting a clip gives the second part the first spare preset. With no spares, the two parts share one preset: the second shows a hooked arrow instead of a name, and the join between them is drawn fainter. Where clips start a new preset, the join is drawn solid.

Select a clip to edit its preset in the inspector:

| Row | What it does |
| --- | --- |
| preset | The preset the clip plays, shortened to fit (hover for the full name). Enter or a double-click opens the preset browser to choose another; Left/Right picks another from the visualizer's preset folder. |
| at clip start | **new preset** starts a preset of the clip's own, and **keep preset** carries on the preset of the clip before. Only a clip touching the one before can keep its preset. |

The same choices are in the clip's right-click menu, under **Preset**, which also lists the spares: choose one to give it to the clip, and the clip's own preset becomes the last spare.

The clips and the visualizer's Preset List page stay in step:

- **Editing the list** flows along the clips. Remove or insert an entry and the presets after it move along; a message says how many clips changed. Replacing or reordering entries changes the clips in place. Adding to the end of the list fills the first clip without a preset and leaves the others alone.
- **Editing the timeline** leaves the other clips' presets alone. A deleted clip's preset becomes a spare at the end of the list. A new clip, whether added, recorded, or split off, takes the first spare.
- **Too many presets** is fine: the spares wait at the end of the list, marked **spare**, and the visualizer shows an amber warning.
- **Too few presets** leaves clips without one. They show a red hooked arrow and carry on with the preset before them, and the visualizer shows its red warning.

A visualizer that [follows its stem](stems.md#visualizers-that-follow-their-stems) plays its list in order, a new preset each time the stem comes in. When the stem's clips move, such as when you change **sensitivity**, the presets keep their order on the new clips. If the stem comes in more often than the list has presets, the last one holds to the end of the song, with no warning; add presets, or use Populate list, which picks one for every clip. To change which preset a clip plays, change the list. You can also choose a preset for the clip itself, which makes the clips the visualizer's own; clips that were holding the last preset then count as having none of their own, though they play on as before.

Populate list and Generate timeline give every clip a preset.

Locks protect both sides. While the timeline is locked, list edits that would change its clips, and switching a visualizer with its own clips to timeline clip, are refused. While a visualizer is locked, its preset list and its clips are both held, and it cannot be armed for recording. A message says which lock to open.

When you choose **timeline clip** on a visualizer set to **timer** (or choose **Convert to timeline clip** from a clip's right-click menu), the row is cut into clips where the timer changes preset, so the same presets play at the same times. Presets the timer never shows stay in the list as spares. From **never** or **projectM**, your clips stay as they are and take the list's presets in order; clips that already hold the start of the list, as when you come back to timeline clip without editing the list, keep what they hold. Changing to or from timeline clip with the arrow keys goes through the settings in between, so to convert a timer visualizer, use the menu or pick timeline clip from the row's list. On a visualizer that [follows its stem](stems.md#visualizers-that-follow-their-stems), choosing it changes no clips: the stem's clips take the list's presets in order.

When choosing timeline clip would cut clips, or replace presets your clips already hold, Cleave first tells you exactly what will change. Cancel leaves everything as it was, and Ctrl+Z puts it back afterwards.

## Cuts and fades

Each clip begins and ends with a **cut**:

- **hard:** a short fade, 1 beat to start with. [Visualizers that follow their stems](stems.md#visualizers-that-follow-their-stems) come in and go out with it too.
- **soft:** a longer, gentler fade, 4 beats to start with, centred on the clip edge.
- **none:** instant, with no fade.

Fade lengths for hard and soft cuts are set on **Timeline > Visualizer Cuts**, where **Hard cuts** and **Soft cuts** each have an **enabled** switch; with it off, those clips cut in and out with no fade. In a new project it is on for hard cuts and off for soft. **Generate timeline** and **Set visualizer cuts** turn on the types they give clips, and the line under each dialog's settings says when they will.

These fades play on every visualizer outside [the split screen](layers.md#the-split-screen-in-the-list), and on all of them while split screen is off. A visualizer in the split screen comes in or goes out with a wipe that starts on the cut, whatever the cut type, and takes the **transition** on [Split Screen > Animation](mixer-and-split-screen.md#regions). While every visualizer is in the split screen, **Timeline > Visualizer Cuts** holds only a note that says so.

Each type has these settings:

- **fade lengths in:** what its fades are counted in. beats (the default) and bars follow the song's tempo, so a fade keeps time with the music; time counts in seconds. Switching keeps the lengths as close as it can.
- **fade in duration** and **fade out duration:** 1/4, 1/2, 1, 2, 3, or 4 beats; 1/2, 1, 2, or 4 bars; or 0.0 to 30.0 seconds. 0 is instant. Hard cuts start at 1 beat and soft cuts at 4, which is one bar in most songs.
- **shift for crossfade:** centres each fade on the clip edge, so a visualizer going out and one coming in overlap. With it off, a fade in ends on the edge and a fade out starts there. It starts on for soft cuts, so a visualizer begins to show 2 beats before its clip, is half in on the edge, and is full 2 beats after. It starts off for hard cuts.

On a visualizer whose presets change on each timeline clip, the cut in also sets how the preset changes where two clips touch. A soft cut in blends the old preset into the new one over the visualizer's **soft cut length** (on its Milkdrop Preset page), so one picture morphs into the next; a hard cut or none switches at once. A clip after a gap always starts its preset at once, since the visualizer is coming in from nothing. If you move the playhead into a clip past the end of its blend, its preset starts at once.

When two touching clips on one visualizer have different opacity, the visualizer glides from one to the other instead of jumping, whatever their cut. Under **Glide** on the same page, **length** sets how long that takes (4 beats to start with; 0 jumps), and **length in** counts it in beats, bars, or time, with the same lengths as the fades. A rise ends on the clip edge, so a drop still lands on its marker, and a fall starts there.

---

Previous: [The timeline](timeline.md) | Next: [Song markers and Generate timeline](song-markers-and-generate.md)
