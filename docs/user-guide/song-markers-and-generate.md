[User guide](README.md)

# Song markers and Generate timeline

Mark where the sections of the song start, and Cleave can arrange the whole timeline around them. You can then change any clip by hand on [the timeline](timeline.md).

## Song markers

**Song markers** map the structure of the song: the drop, the chorus, the breakdown. Press **Ctrl+Enter** to drop one at the playhead, or right-click the time ruler or anywhere on a timeline row, clip or gap, and choose **Drop song marker > At playhead** or **Drop song marker > Here** (where you right-clicked). Markers dropped while the song plays allow for your tap latency (see [Markers and recorded clips land late](troubleshooting.md#markers-and-recorded-clips-land-late)). Click a marker, on the time ruler or in a gap on a row, to select it and move the playhead to it. Over a clip, a click selects the clip instead. Its right-click menu also has **Play from marker**.

Markers pay off in three ways: clips snap to them, you can jump between them, and Generate timeline builds its arrangement around them. Every marker inside the song gets a visible change, whatever its type: usually visualizers coming in or out, and where only one visualizer can play, a new preset or, in a layered timeline, a step in opacity. The one exception is a split screen project with a single visualizer whose presets do not change on each clip, which has nothing to change.

On the timeline strip, each section with a type shows its name on the time ruler when there is room, and a tint on its rows that is fainter the calmer it is and stronger the more intense.

![Song Markers page](images/song-markers.png)

Press H on the Song Markers page to read about the types and intensities in the editor.

### Marker types

Each marker starts a section that runs to the next marker, or to the end of the song. The first marker you drop also adds a plain one at 0:00, so the song opens with a section too; you can change its type and intensity or delete it like any other, but not move it. A marker's **type** says what kind of section it is. Set it on **Timeline > Song Markers** or from the marker's right-click menu, or right-click where a section starts and choose **Drop section here**:

| Type | What Generate timeline does |
| --- | --- |
| `-` | A plain section. How busy it is follows how loud the music is there. |
| intro | One visualizer, joined by a second as it goes. |
| verse | Two or three visualizers, changing slowly. |
| build | Rises from one visualizer to the full stack, brightening as it goes. |
| chorus | Three visualizers, with an accent on one in a layered timeline. |
| drop | Three or four visualizers, changing fast, with an accent on one in a layered timeline. |
| breakdown | One or two visualizers. |
| bridge | Two or three visualizers, led by a different visualizer than before. |
| outro | Winds down from two visualizers to one. |

A build works best straight before a drop or a chorus:

```
thin >>>>>>> FULL | FULL ----------
build              drop
```

Back-to-back markers of one type make one longer section. Three build markers in a row give one build that rises across all three, and two outro markers one wind-down; each marker in between is still a point where visualizers and presets change, and keeps its own intensity. Visualizer counts are for normal **density** and intensity, and depend on how many visualizers you have; denser or sparser settings move them up or down by about one. You do not have to give every marker a type: plain ones still cut the arrangement.

### Intensity

A marker also has an **intensity**, so a small first chorus and a huge last one need not look alike. Plain markers have one too:

| Intensity | Visualizers | What it looks like |
| --- | --- | --- |
| very calm | 1 | One visualizer, below full opacity. |
| calm | 1 or 2 | Below full; the second visualizer further back. |
| normal | 1 to 4 | One visualizer leads at full and the rest sit back, at half to most of full. |
| intense | 2 to 4 | Two visualizers at full, the rest close behind. |
| very intense | 3 or 4 | Three visualizers at full. The only time most of the stack is. |

These are for four visualizers; with six or more, very intense can use five, and with [one or two](#with-one-or-two-visualizers) Generate uses what you have. In a build, a calm marker lowers the rise for its stretch and the next marker carries on from where the build has got to. With split screen on every visualizer shows at full opacity, so there intensity sets how many visualizers play and how often they change; see [Split screen timelines](#split-screen-timelines).

Set it with the **intensity** dropdown on a marker's row on **Timeline > Song Markers**, by pressing **I** on the row, or from **Intensity** in the marker's right-click menu. It takes effect the next time you generate.

### Moving a marker

Drag it left or right on the timeline strip, by its line on the time ruler or in a gap on a row. Where a clip covers the line, a drag moves the clip, so use the ruler. The line thickens under the pointer, and a label shows its time and type as you drag. It lands on the nearest beat or bar while the strip snaps to them (hold **Alt** to place it freely; see [Snapping](timeline.md#snapping)), and stays between the markers either side of it. Clip edges sitting on the marker move with it, on every layer (see [Moving clips with markers](#moving-clips-with-markers)). Esc during the drag puts it all back. The playhead stays where it is. Markers do not drag while the timeline is locked or recording.

To set an exact time, use **Timeline > Song Markers**, where each row shows a marker's **time**, **type**, and **intensity**. Click the time to move the playhead there. Double-click it to type a new time, as minutes and seconds (`1:04.25`) or plain seconds (`64.25`), then press Enter; Esc keeps the old one. The marker goes exactly where you typed, whatever snap is set to, and stays between the markers either side of it. The marker at 0:00 cannot move, by typing or dragging.

### Moving clips with markers

Generate timeline starts each section's changes on its marker, so when you correct a marker the cuts on it should usually follow. **Move clips with song markers** does that, for dragging, for typed times, and for **Snap song markers**. It covers every layer: visualizers and text. It is on to start with. Turn it off in the menu of the strip's **grid** button, or with **move clips with markers** on **Timeline > Beat / Bar Grid**, to move markers by themselves.

Only clip edges on the marker move, not ones close to it. An edge stops where its clip would get too short or reach the next clip, and the marker carries on without it. A message says how many edges moved, and Ctrl+Z puts the marker and clips back together. A locked layer's own clips stay put. Dropping a new marker near an old one never moves clips.

[Snap song markers](timeline.md#beats-and-bars) moves many markers at once, so an edge without room stays where it was instead of going part of the way. This happens most when two markers land on the same time with a short clip between them: the clip keeps one of its edges, and is never removed. The dialog says how many edges will move, and how many have no room.

### Deleting a marker

Click the marker and press Delete, or right-click it and choose **Delete marker**. You can also highlight its row on **Timeline > Song Markers** and press Delete. Cleave asks first, and Ctrl+Z brings it back. Clips stay where they are.

## Generate a whole timeline

The fastest way to a full arrangement is to let Cleave build one, for one visualizer or eight. Choose **Generate timeline** on the Timeline page. You will get much better results if you [mark the song's sections](#song-markers) first.

The dialog groups its settings under five headings: [Arrangement](#arrangement), [Switching](#switching-and-cuts), [Presets](#presets-and-opacity), [Visualizer density](#visualizer-density), and [Clip timing](#clip-timing). Press H in the dialog for a full description of each option.

### With one or two visualizers

Generate uses however many visualizers you have, so the numbers in [Marker types](#marker-types) and [Intensity](#intensity) are for a project with at least that many:

- **One visualizer** plays throughout. Its changes are new presets, at each song marker and every few bars, and small steps in opacity, such as a calm intro that sits back a little.
- **Two visualizers** take turns to lead. One often has the quieter parts to itself, and both play in the choruses, builds, and drops.

Two is enough for a full video. Give Generate more when you have [stems](stems.md), so that each visualizer has a part of the music to come in on.

### Arrangement

**Arrangement** decides which visualizers play when, starting with **arrange as**:

- **layered** brings whole visualizers in and out on top of one another.
- **split screen** wipes them in and out of their own regions of the frame, and adds two more settings, **pattern** and **visualizer changes** (see [Split screen timelines](#split-screen-timelines)).

It starts on what the project uses now, and Generate turns [split screen](mixer-and-split-screen.md#split-screen) on or off to match your choice. **split screen** arranges only the visualizers in [the split screen](layers.md#the-split-screen-in-the-list), and **layered** the ones outside it too.

The arrangement follows the song, using its audio analysis. Visualizers on the full mix come and go with the sections and the loudness of the song. One on a stem comes in on the bar its stem does and leaves when the stem drops out, so a vocal visualizer waits for the vocals. A visualizer whose stem is silent stays off, even if the section asks for more visualizers than are playing. Busier stems come in first and quieter ones go out first. If the song has no audio analysis, visualizers take turns instead, and the message after Generate says so.

Generated clips leave **blend** alone, so each visualizer keeps the blend mode it has on the [Mixer](mixer-and-split-screen.md#mixer).

### Switching and cuts

**Switching** sets what happens at each clip edge: how visualizers change preset (**preset switching**) and how visualizers move from one clip to the next (**cut type**; the default is **all soft**):

- **none** keeps the cut each clip edge was made with.
- **all soft** makes every clip edge a soft cut.
- **by song marker** puts hard cuts on song markers and soft cuts everywhere else. It is offered only when the song has song markers.
- **mostly soft** puts hard cuts where the music moves on to a new phrase and soft cuts everywhere else. A phrase is 4 bars in a build or a drop and 8 bars in any other section, counted from each song marker, so song markers get hard cuts too. It works with or without song markers.
- **all hard** makes every clip edge a hard cut.

On a visualizer that changes preset on each clip, a soft cut between touching clips blends one preset into the next, while a hard cut switches at once. Generate turns on the matching cuts on **Timeline > Visualizer Cuts**, so the fades play on every visualizer outside the split screen (in it, the regions wipe instead). When it gives clips soft cuts it also turns on their **shift for crossfade**, so a visualizer is half in as its stem comes in; turn it off afterwards if you want visualizers fully in by then.

Every cut type but **none** also sets how visualizers change preset by themselves, on their Milkdrop Preset page. With **all soft** or **by song marker**, visualizers set to projectM get hard cuts off, and any visualizer that switches presets whose **soft cut length** is 0s gets the Visualizer Cuts soft fade in, so projectM and timer switches and presets on touching clips blend (a soft cut length you have set is kept). **mostly soft** does the same, except that visualizers set to projectM get hard cuts on, so projectM still cuts hard on strong beats. With **all hard**, visualizers set to projectM get hard cuts on, and visualizers set to projectM or timer get a soft cut length of 0s, so every switch is instant.

### Presets and opacity

**Presets** sets which presets the visualizers play (**preset list**) and where new ones come from (**preset folder**).

Opacity, preset switching, preset folder, and preset list change that setting on every unlocked visualizer, so the plan shows as planned. Opacity is not offered for split screen, where a visualizer always shows at full opacity. Opacity starts on set to 100% and preset switching on timeline clip, so a first Generate shows its plan in full; choose keep current to leave the visualizer's own setting in place. Preset folder starts on my favourites once you have 30 favourites Generate can use, and on anywhere in the library until then; preset list starts on new, shuffled from folder:

| Setting | Changes the visualizer's | Choices |
|---|---|---|
| **preset switching** | Milkdrop Preset > preset switching | **timeline clip** plans a new preset at song markers and every few bars. **projectM** lets projectM switch on its own, so no preset changes are planned. **timer** gives each visualizer its own timer, a whole number of bars long and picked at random so the visualizers seldom switch on the same bar (denser timelines get shorter timers); no preset changes are planned. **keep current** leaves each visualizer's switching and timer as they are, and plans preset changes only on visualizers already set to timeline clip. |
| **preset list** | Preset List | The first choices build a new list: shuffled from the folder (the default) or in order from the folder. **use current list** deals the visualizer's own presets onto the clips in order, starting again from the top when there are more clips than presets. **use current list, top up from folder** keeps those presets and gives each clip left over a new one from the folder instead. Both come last, are offered only when a visualizer has presets in its list, and give an empty list a new shuffled one. On a visualizer set to timer or projectM, use current list keeps the list as it is, top up adds as many presets as the song still needs, and the new lists hold as many presets as the song needs. Shown only when some visualizer switches presets. |
| **preset folder** | Milkdrop Preset > preset directory | Where each visualizer's new presets come from: a new list, a top up, or an empty list. **anywhere in the library** picks any folder that holds presets, however deep in a pack. **my favourites** picks All favourites, or one of your tags that holds at least 30 presets Generate can use (offered once you have a favourite it can use). It is the default once you have 30 favourites in your presets folder that are not blacklisted or tagged `utility`; until then the default is anywhere in the library, and the line under the settings points to [Cleave's favourites](preset-library.md#importing-cleaves-favourites) if you have not imported them. Your own choice is kept until you close Cleave. **current directory** picks each visualizer's folder or any folder below it that holds presets, so a visualizer pointed at a pack whose presets sit in subfolders still gets presets; a visualizer browsing your favourites keeps them. Presets tagged `utility` are left out of all three, except that under current directory a visualizer whose folder or tag holds nothing else still gets them. Each visualizer gets its own folder, picked at random, and keeps it afterwards. A small folder is as likely as a big one, so a visualizer may repeat a few presets. A visualizer that keeps its list as it is keeps its folder too, and the line under the settings says when no visualizer takes new presets. Shown only when some visualizer switches presets. |
| **opacity** | Mixer > opacity | set to 100%, or keep current. A visualizer's opacity multiplies its clips', so the planned brightness shows only at 100%. |

### Visualizer density

**Visualizer density** sets how many visualizers play at once (**density**) and, for a layered timeline, how much of the frame they cover (**frame fill**) and whether they show at full **opacity**.

Some presets light up the whole frame and others leave most of it black. Stack two or three full ones and the picture washes out, so Generate picks a fuller preset for the visualizer that leads and mostly black ones for the visualizers around it. **frame fill** sets how far it goes:

| frame fill | What the visualizers cover |
|---|---|
| **airy** | The most black. The leading visualizer fills part of the frame at most, even in a chorus or drop. |
| **balanced** (the default) | The leading visualizer fills part of the frame, and may fill all of it in a chorus or drop. |
| **full** | The leading visualizer may fill the frame anywhere, and sections marked intense or very intense may add a second visualizer that fills part of it. |
| **anything** | Any preset on any visualizer, however full. |

Frame fill chooses among the presets in each visualizer's folder, so a folder of nothing but full presets still gives you full ones. Presets you have added yourself count as filling part of the frame. Visualizers whose blend mode is multiply or difference may get any preset. The setting shows when some visualizer takes shuffled presets from a folder; presets you keep from a visualizer's own list stay as they are.

### Clip timing

**Clip timing** lines the clip edges up with the beat grid (**snap to grid**, beats by default). Generate starts every section's changes on its song marker, then spreads the other visualizers' changes over the next bar or two so the picture never jumps all at once. Changes also start where a stem comes in or drops out, or where the whole song jumps or falls away.

### What Generate changes

The line under the dialog's settings says how many clips Generate replaces. [Placed visualizers](layers.md#placement) are left out altogether. So are those above [the Post-FX line](layers.md#the-post-fx-line) when you arrange as layered, and those outside [the split screen](layers.md#the-split-screen-in-the-list) when you arrange as split screen. The line names them: they keep their clips and settings, and one that [follows its stem](stems.md#visualizers-that-follow-their-stems) goes on following it.

The visualizers Generate arranges get their own clips and stop [following their stems](stems.md#visualizers-that-follow-their-stems). It arranges visualizers that are off too, and leaves them off; the message says how many, such as "1 visualizer still off".

Generate replaces the current timeline and, on visualizers whose presets change on each clip, the whole preset list, including presets you picked by hand and spares. With a new preset list, it replaces the lists of visualizers set to timer or projectM too. The dialog says which visualizers' lists it replaces, and Ctrl+Z undoes it all.

If one of those visualizers is locked, unlock it first; the same goes for Fill all rows. If Generate fails, a message says why and the timeline stays as it was.

### Layered timelines

In a layered timeline one visualizer leads at full opacity and the others sit back, so the picture stays clear rather than washing out. Visualizers come in, leave, brighten, and dim one at a time, a bar or two apart, except at song markers, where several may change together. With preset switching on timeline clip, visualizers that stay on change preset at markers and every few bars, each on its own beat. The section [types](#marker-types) and [intensities](#intensity) set how many visualizers play and how bright they are.

The music moves that number too. Away from typed sections, one or two visualizers usually play, and three or four overlap only where the song is fuller than usual. After about 12 bars of three or more, the visualizers thin out again. A song that stays much the same all the way through stays at about two. Choruses, drops, and builds keep their visualizers stacked.

### Split screen timelines

With split screen on each visualizer gets its own region of the frame, and every time a visualizer comes in or goes out the regions wipe to make room. A split screen timeline is built around those wipes:

- Two or more visualizers are on, so the frame is split. A calm or very calm section can drop to a single visualizer filling the frame, most often in a breakdown, at the start of an intro, or as an outro ends (and with only two visualizers, one is on at a time).
- With four visualizers, a very calm section shows one or two, calm one to three, normal two or three, and intense or very intense three or four. With six or more, the busier intensities show one or two more.
- Every song marker changes the visualizers, and the wipe starts on the marker. Where only one stem is playing, the visualizers that stay on get a new preset instead, or a quiet visualizer wipes in if their presets do not change on each clip. A drop is the exception: its wipe finishes on the marker, so the new picture lands with the drop. With a transition of more than two bars, or too little room before the drop, it starts on the marker like the others.
- The big moments between markers get a wipe too: a stem coming in wipes its visualizer in, a stem dropping out wipes its visualizer out, and a jump in the whole song adds or removes a visualizer. The frame holds still for a bar or more before the biggest ones.
- Between those, visualizers come and go as often as the section's intensity asks. With visualizer changes at normal, the frame holds still after each wipe for two or three bars when very calm, about a bar when normal, and a beat or two when intense or very intense. Holds are longer where the song is quiet and shorter where it is full. Only an intense or very intense section shows every visualizer at once; otherwise one is kept out for the next wipe to bring in.
- Each change waits until the last wipe has finished, so a longer transition on [Split Screen > Animation](mixer-and-split-screen.md#regions) means fewer changes. A transition of one bar always starts on a downbeat. Generate uses the transition that page has; set it there before you generate.

The marker type sets how the visualizers move:

| Type | In a split screen timeline |
| --- | --- |
| intro | Opens out, adding visualizers as it goes. |
| verse | Steady, mostly trading one visualizer for another. |
| build | Starts with fewer changes than a plain section, then adds visualizers faster and faster; its last bar shows every visualizer. |
| chorus | Opens with a big change, bringing in two or more new visualizers when there are enough left out. |
| drop | A big change that lands on the marker, then fast changes at the most visualizers. Straight after a build's full stack, it takes two visualizers out. |
| breakdown | Holds near the fewest visualizers, changing slowly; when calm, often just one. |
| bridge | Brings in visualizers that were out before it. |
| outro | Thins out, one visualizer at a time. |

A plain marker follows the music's loudness. Visualizers that stay on through a marker often change preset there, and a visualizer held for a long time changes preset partway through; these play on visualizers whose presets change on each clip.

Two more settings show under **Arrangement** in this mode:

- **pattern:** keep the Split Screen page's pattern, or choose strips, bars, radial, checker, or plasma.
- **visualizer changes:** how often visualizers come and go between markers. It sets how long the frame holds still between wipes. With a one-bar transition, fewer changes about every three to six bars in most sections, normal about every two, and more about every one or two. Markers, and the song's big moments, always change if the last wipe has finished.

**density** moves the number of visualizers up or down by about one, as in a layered timeline.

---

Previous: [Editing clips](clips.md) | Next: [Working with stems](stems.md)
