[User guide](README.md)

# Layers

Everything on the picture is a **layer**. There are two types:

| Type | What it is |
| --- | --- |
| **Visualizer** | One Milkdrop visual driven by the full mix, or by one [stem](stems.md). A new full mix project starts with one, and a project with stems with one per stem. A project can hold from one to eight. |
| **Text** | Words on the video, such as credits, a label, a caption, or a line of lyrics. |

A layer of any type shows when it is turned on and the playhead is on one of its clips on [the timeline](timeline.md). Each has its own on/off switch and lock.

The **Layers** list in the navigator holds them all, from the front of the picture to the back, in any order you like. Text starts in front of the visualizers. While [split screen](mixer-and-split-screen.md#split-screen) is on, the visualizers in it are together under [a row of their own](#the-split-screen-in-the-list). A line, **Post-FX applies below**, sits among them and decides [which layers Post-FX changes](#the-post-fx-line). You can have as many text layers as you like. Most of this page is about visualizers; for the rest, see [Text](text.md).

Visualizers stack from the top of their list down, so the first one sits in front of the others. Milkdrop renders on black, and the default blend mode, colour, lets the bright parts of each visualizer show through over the ones below while keeping their colours vivid where they overlap. Every visualizer's blend mode and opacity are set together on the [Mixer](mixer-and-split-screen.md#mixer). To place visualizers side by side instead, turn on [split screen](mixer-and-split-screen.md#split-screen), or to put one in a box anywhere on the frame, make it a [placed visualizer](#placement).

Each visualizer has these pages in the navigator:

| Page | What it holds |
| --- | --- |
| **Main** (its own page) | On/off, solo, and lock, the visualizer's [name](#naming-visualizers), whether it is [on screen now](#is-a-layer-on-screen) and whether [Post-FX applies](#the-post-fx-line) to it, whether it is [in the split screen](#the-split-screen-in-the-list) while that is on, then, below a divider line, the stem that drives the visualizer, its audio gain, and its mix blend. See [What drives a visualizer](#what-drives-a-visualizer). |
| Milkdrop Preset | The preset the visualizer renders, then whether and how the visualizer changes presets automatically. See [Choosing presets](presets.md). |
| Preset List | The presets the visualizer cycles through. It shows once [preset switching](presets.md#preset-switching) is on. |
| Effects | The audio-reactive effects Cleave adds on top of the preset, and the visualizer's own colour. See [Effects](#effects). |
| Placement | Whether the visualizer fills the frame or is a placed visualizer, in a box on it. See [Placement](#placement). |

## Managing layers

- **Add** a layer with the **+** on the Layers row, **Add layer** on the Layers page, or Ctrl+L, then choose **Visualizer** or **Text** from the menu. **Add layer** in the right-click menu of the Layers row, or of any layer, has the same choices. For a visualizer, a dialog asks for its [name](#naming-visualizers) and its [driving stem](#driving-stem), which starts on the full mix. The name is the stem's until you type your own, and Enter twice accepts both as they are. On the full mix the visualizer starts with one clip for the whole song, and on a stem it [shows only while the stem plays](stems.md#visualizers-that-follow-their-stems). It goes at the end of the list, behind the others, or at the front of the split screen while it is on. Text [asks for its words](text.md#text-layers). With eight visualizers, or while you [record a take](timeline.md#recording-a-take), you can still add text.
- **Delete** a layer with **Delete visualizer** or **Delete text layer** on its page, from its context menu, or with the Delete key on its row. Cleave asks first. A locked layer has to be unlocked before you can delete it, and a project keeps at least one visualizer.
- **Shake up the presets** with **Randomize presets** on the Layers page; see [Randomizing presets](presets.md#randomizing-presets).
- **Reorder** by dragging the dotted handle in front of a layer's name, in the navigator, on the Layers page, or on the [timeline strip](timeline.md#reading-the-strip), or by pressing M and moving it with Up/Down. **Move up** and **Move down** in its right-click menu do the same. A layer can go anywhere in the list, past layers of the other type and [the Post-FX line](#the-post-fx-line), which counts as one place. A locked layer stays where it is, though others can move past it. Ctrl+Z undoes a move.
- **Jump** to a visualizer with its number key, 1 to 8. The list on [the Layers page](#the-layers-page) goes to any layer.
- **Switch** a layer from the keyboard with E (on/off) and L (lock), and solo a visualizer with S; see [Keys on a row](keyboard-shortcuts.md#keys-on-a-row).

## The Layers page

Click **Layers** in the navigator to see the whole project at a glance. The page lists every layer, from the front of the picture to the back, with [the Post-FX line](#the-post-fx-line) and [the split screen](#the-split-screen-in-the-list) among them, and follows the playhead:

- A filled dot means the layer is on screen. Beside its name is what it shows: the preset playing on a visualizer, or the first words of a text layer's clip.
- A dimmed layer with an empty dot is not on screen, and says [why](#is-a-layer-on-screen), such as **next clip at 1:58**.

Click a layer, or press Enter on it, to open its page. Right-click it for the menu its navigator row has, and drag its handle to move it. The [keys for a layer's row](keyboard-shortcuts.md#keys-on-a-row) work here too. On/off, solo, and lock icons are in the navigator just above.

**Add layer** is at the top. Under **Visualizers**, **Randomize presets** [picks new presets](presets.md#randomizing-presets) and **Mixer** opens the [Mixer](mixer-and-split-screen.md#mixer); neither changes text.

## The Post-FX line

The line in the Layers list that reads **Post-FX applies below** parts the layers that are the picture from those drawn over it:

- **Below the line**, a layer is part of the picture. [Post-FX](post-fx.md) (mirror, bloom, colour, and fade) and the [Washout Guards](mixer-and-split-screen.md#washout-guards) change it.
- **Above the line**, a layer is drawn afterwards, as it is, so none of them touch it.

In a new project text is above the line and the visualizers are below it. Two reasons to change that:

- Put a border visualizer above the line, and it stays crisp and at full strength while the picture fades up from black inside it.
- Put a line of lyrics below the line, and Mirror reflects it, Bloom makes it glow, and Fade takes it to black with everything else.

To move a layer to the other side, drag it across the line, or right-click it and choose **Move above Post-FX** or **Move below Post-FX**. To move the line past several layers at once, drag it by its handle in the navigator or on the Layers page. The timeline strip shows the line too, without the words, but you cannot drag it there. The lock on the Post-FX row holds the line in place, but not the layers.

Double-click the line to open the Post-FX page. The line is dimmed while every Post-FX effect is off, and still decides what the Washout Guards cover. The **post-fx** row on a layer's own page says which side the layer is on: **applies**, or **skipped (above the line)**.

With [split screen](mixer-and-split-screen.md#split-screen) on, the whole split screen is on one side of the line. Move it across by dragging its row, or with **Move above Post-FX** or **Move below Post-FX** in its right-click menu. Moving one of its visualizers across alone takes that one out.

## The split screen in the list

While [split screen](mixer-and-split-screen.md#split-screen) is on, the Layers list has a **Split screen** row, in the navigator and on the Layers page, with the visualizers in it indented underneath. They share the frame in regions. Every other layer is an ordinary one: above the row it is in front of the split screen, and below the indented visualizers it is behind, so the list shows what is drawn. The [Mixer](mixer-and-split-screen.md#the-mixer-with-split-screen-on) lists it the same way. A full-frame visualizer in front of it, such as sparkles over the regions, keeps its own blend mode, opacity, and clip fades, and still gets Post-FX.

The split screen starts solid, so its regions hide every layer behind it. Those layers have a crossed-out eye icon in the navigator and on the Mixer, are grey on the timeline strip, and say **hidden by the split screen** when you ask [why they are not on screen](#is-a-layer-on-screen). They come into view while none of the visualizers in it is on screen. To let them show through the regions, change the split screen's [blend mode or opacity](mixer-and-split-screen.md#blending-the-split-screen) on the Mixer.

| To | Do this |
| --- | --- |
| Put a visualizer in the split screen | Drag it under the **Split screen** row; it indents as it goes in. Or right-click it and choose **Move into split screen**, or turn on **in split screen** on its page. |
| Take one out | Drag it above the **Split screen** row, or below the last indented visualizer until it stops being indented. Or right-click it and choose **Move out of split screen**, or turn **in split screen** off. It goes just in front unless you drag it elsewhere. |
| Move the whole split screen | Drag the **Split screen** row, or select it and press M, then Up/Down. |
| Fold the split screen to one row, or open it again | Click the arrow at the left of the **Split screen** row. In the navigator, Left and Right do the same, and on the Layers page and the Mixer, F does. |
| Change the regions | Click the **Split screen** row, which opens [Split Screen](mixer-and-split-screen.md#regions). |

Folded, the row says how many visualizers it holds, and you move it past other layers like any one of them. Nothing can be dragged into it while it is folded, so a layer dragged over it goes in front or behind. Each list folds by itself, so you can fold the navigator to arrange layers and keep the Mixer open to balance them. In the navigator, a folded row also shows a solo or a problem on a visualizer inside.

**Move up**, **Move down**, and M take a visualizer into or out of the split screen as they pass its edge. Text and [placed visualizers](#placement) cannot be in it, so they pass it as one place. If a visualizer goes in or out while the song plays, the regions wipe to make room or close up.

A locked visualizer cannot be moved in or out, but it moves with the whole split screen. The lock on **Split Screen** holds the **Split screen** row. While you [record a take](timeline.md#recording-a-take), only text can move.

Turning split screen on brings its visualizers together where the rearmost one is, which can change their numbers. If they are on both sides of the Post-FX line, those above it are left out of the split screen. Turning it off puts the layers back in their old order, if you have not moved, added, or deleted any since. Ctrl+Z undoes either. With no visualizer in the split screen the row is empty, at the end of the list, and everything draws as it does with split screen off.

On the timeline strip there is no extra row: a bar at the left joins the rows that are in the split screen, and dragging rows there works the same way.

## Naming visualizers

A visualizer is listed as **VIZ**, its number, and its name, such as **VIZ 1: Mix**, or **V1: Mix** on the timeline strip. The number is its place in the stack, counting visualizers only, and is the key that opens its page and [plays it in a take](timeline.md#recording-a-take). It changes when you reorder them; the name moves with the visualizer.

The name is the driving stem's until you type your own, so it follows the stem when you change it. On the full mix that is **Mix**, so with two visualizers on it, name them for what they do, such as Rings or EQ. Change it in the **layer name** row on the visualizer's page, or right-click its row, in the navigator or on the strip, and choose **Rename**. A name can have up to 9 characters. Clear it to go back to the stem's. Once a visualizer has a name of its own, pointing at it in either place says which stem drives it.

The name is only for the editor. For a text layer's name, see [Naming text](text.md#naming-text).

## What drives a visualizer

Three settings under **Audio** on the visualizer's page set what its preset hears. None of them changes the sound you hear.

### Driving stem

**driving stem** lists the full mix, which is the whole song, and every stem; pick the one the visualizer reacts to. Stems marked **(separate...)** are not in the project yet: pick one and Cleave offers to [separate the song](stems.md#separating-stems-later). Left and Right step through only what the project has. Changing it resets the visualizer's [Cleave Effects](#cleave-effects), since what drives them depends on the stem.

### Audio gain

**audio gain** sets how loud the visualizer's stem is when it reaches the preset: higher values draw bigger waveforms and spectrum shapes. 1.0 leaves the audio as it is. A visualizer starts at the project's default for the full mix or for stems (see [Project settings](projects.md#project-settings)).

Pushing gain above 1.0 can help improve preset reactivity for some audio and preset combinations, such as a quiet stem driving a preset that barely moves. The preset's waveforms and shapes can then grow past what it was designed for, so judge it by eye.

### Mix blend

Presets are written for a whole song, so a stem on its own can leave them short: a vocal stem has almost no bass, and when a stem drops out the preset idles. **mix blend** feeds the preset a share of the full mix on top of the stem, from 0% (the stem alone, the default) to 100% (the stem plus the whole mix). A little, 10 to 30%, fills those gaps while the stem still leads. A visualizer on the full mix has nothing to blend.

The Mixer's [audio controls](mixer-and-split-screen.md#audio-controls) set gain and mix blend too, while you watch.

## Effects

The page opens with a **mixer** row, under **General**, that shows the visualizer's blend mode and opacity, such as `add, 60%`. Press Enter or double-click it to open the [Mixer](mixer-and-split-screen.md#mixer) on this visualizer. For a visualizer in the [split screen](mixer-and-split-screen.md#split-screen), the row reads `full strength (split screen)` instead. Under **Colour** are the visualizer's own colour settings, and under **Cleave effects** its Cleave Effects.

### Visualizer colour

Recolours one visualizer and leaves the others alone, such as a green equalizer you want in pink. The colour stays as you set it for the whole song.

| Setting | What it does |
| --- | --- |
| hue | Shifts every colour in the visualizer round the colour wheel, from -180 to +180 degrees, while greys stay grey. A picture with several colours keeps them as far apart as they were. |
| saturation | How strong the colours are: 100% as they are, 0% black and white, up to 200% more vivid. |
| tint | One colour for the whole visualizer. Click the swatch to pick it, or press Enter to type a hex value. Black stays black. Choose **None** in the picker to take it off. |
| tint amount | How far the colours move toward the tint. At 100% the tint is the only colour left; lower keeps some of the preset's own. It needs a tint. |

Use hue to keep a preset's mix of colours, and tint to get one exact colour, such as an artist's or a label's. The colour belongs to the visualizer, not to the preset, so a visualizer that [switches presets](presets.md#preset-switching) shows them all in it. To recolour the finished picture, use [Post-FX](post-fx.md) > Colour.

### Cleave Effects

These effects react to the audio on top of whatever the preset is already doing. Each has a depth from 0% (bypassed) upwards.

| Effect | What it does |
| --- | --- |
| Pulse | Modulates the visualizer's opacity with the music. |
| Flash | Fires a brief white flash on strong hits. |
| Pitch tint | Tints the visualizer in a colour that follows the vocal pitch. Vocals visualizers only. |
| Grit | Adds film grain and chromatic fringing that intensify with loudness. |

Most effects are labelled with the feature of the audio that drives them: `pulse (rms)` follows overall loudness, for example, and `pulse (sub_bass)` follows the lowest frequencies.

![Cleave Effects on a vocals visualizer](images/cleave-effects.png)

## Placement

Every visualizer starts out filling the frame. A **placed visualizer** sits in a box instead, such as an equalizer in a corner over a broader visual. To make one, open the visualizer's **Placement** page and turn **placed visualizer** on. The box starts in the middle of the frame at half its size, and these settings appear, **edge softness** under **General** and the rest under **Placement**:

| Setting | What it does |
| --- | --- |
| x, y | Where the middle of the box sits across and down the frame, from 0% (left or top) to 100% (right or bottom). The box can hang off an edge. |
| width, height | How much of the frame the box covers each way, from 5% to 100%. |
| edge softness | How far in from its edges the visualizer fades out, so it blends into what is behind it. 0% is a hard edge; 100% fades all the way from the middle. |

A placed visualizer has a small picture-in-picture icon left of its on/off icon in the navigator and under the inspector title, and after its name on its [Mixer](mixer-and-split-screen.md#mixer) card, so you can tell it from the visualizers that fill the frame or share a split screen. Hover it to see how the visualizer is drawn, or click it to open its Placement page.

### Drag it on the preview

While any page of a placed visualizer is open, the preview shows an outline around its box, with a handle at each corner and side.

![A placed equalizer with its handles on the preview](images/placement-handles.png)

| Do this | To |
| --- | --- |
| Drag inside the box | Move it. |
| Drag a corner | Resize it, keeping its shape. |
| Drag a side | Stretch it that way only. |
| Hold Alt while dragging | Place it freely, without snapping. |
| Press Esc while dragging | Put it back where it was. |
| Arrow keys, with the preview focused | Nudge the box. Hold Shift to go further. |

The box snaps to the frame's edges and centre lines, to a margin just inside the edges, and to the edges of other placed visualizers and any [text](text.md#text-layers) that is on. A yellow line shows what it has caught on. One drag is one step for [Undo](the-editor.md#undo).

Only the visualizer you have selected shows its outline, so pick another visualizer in the navigator to work on that one. A locked visualizer shows a plain outline with no handles. The outline and handles never appear in a render, a grabbed still, or Play full screen.

### Placement grid

To put the box in a common spot, click the grid button (nine squares) at the right of the **Placement** heading on the visualizer's Placement page. It opens a small picture of the frame split into nine squares, with the box outlined on it. Point at a square to see on the preview where the box would go, and click to move it there: a corner, the middle of an edge, or the centre. The box keeps its size and sits just inside the frame's edges. **Full frame** makes the box fill the frame.

The grid stays open so you can try several spots: click outside it, click the button again, or press Esc to close it. Hold the mouse button and slide across the squares to move the box as you go, as one step for [Undo](the-editor.md#undo). The arrow keys and Enter work too, and Space, Ctrl+Z, and Ctrl+S still play, undo, and save while it is open. Squares are greyed out where the box already fills the frame and has no room to move. You can also open the grid with **Position on frame** in the right-click menu of the visualizer's Placement row in the navigator.

### How placed visualizers behave

Turning **placed visualizer** off fills the frame again and remembers the box for next time.

With [split screen](mixer-and-split-screen.md#split-screen) off, a placed visualizer keeps its position in the Layers list, so move it to the top if it should sit in front of everything. Its picture is still see-through where it is black: set its blend mode to **solid** on the [Mixer](mixer-and-split-screen.md#mixer) to cover what is behind it, which keeps an equalizer readable over a bright background, or to **cover** to hide only what is behind its bright parts. Its beat flash stays inside the box.

The preset renders at the size of its box, so a small visualizer costs little to draw. Many presets draw lines and dots at a fixed pixel size, though, and can look brighter and fuller in a small box than they do full frame, more so in a small preview. Set **View > Preview quality** to **Output** to see what the render will look like. A preset starts its picture again when its box changes size: while you drag, the picture stretches to fit, and it blinks briefly when you let go.

With split screen on, turning **placed visualizer** on takes the visualizer out of [the split screen](#the-split-screen-in-the-list), to just in front of it, and the visualizers left there divide the whole frame between them. It keeps its own blend mode, opacity, and clip fades, as with split screen off. Turn **placed visualizer** off and it goes back to its old place in the split screen, or to the front of it if you have moved, added, or deleted a layer since. While the song plays, the regions wipe to close up or make room. If every visualizer showing is a placed visualizer, the background is black.

[Generate timeline](song-markers-and-generate.md#generate-a-whole-timeline) leaves placed visualizers out, and the [visual limiter](mixer-and-split-screen.md#washout-guards) never dims them, so a bright background cannot fade your equalizer. Post-FX covers the whole frame, placed visualizers included, so Mirror reflects them too. The preset browser and preset curation mode always show a preset full frame.

## Is a layer on screen?

The **on screen now** line on a layer's page answers for the playhead: **yes**, or **no** and the reason. It is on every visualizer's page, on every [text layer's](text.md#text-layers) own page, and on the page that opens when you click a visualizer's clip on the strip. Reasons to do with solo, stems, and takes are for visualizers only. [The Layers page](#the-layers-page) gives the same answer for every layer at once.

| Reason | What to do |
| --- | --- |
| layer is off | Turn it on with its on/off icon. |
| VIZ 1: Mix is solo | End solo on that visualizer. Solo does not hide text. |
| next clip at 2:48 | Nothing plays here. Add a clip if you want the layer in now, or move to that time. |
| no more clips | The layer has played its last clip. |
| row has no clips | Add clips by hand. A visualizer's row can also be [filled](timeline.md#filling-and-clearing-rows), or recorded in a take. |
| stem has no sound | Give the visualizer another stem, or clips of its own. |
| hidden by the split screen | The layer is behind [the split screen](#the-split-screen-in-the-list), which covers the frame. Move it in front, or [let it show through](mixer-and-split-screen.md#blending-the-split-screen). |
| hidden in this take | You took the visualizer out in the take you are recording. Press its number to bring it back. |

A layer counts as on screen while it fades in or out. It is about the song: a text layer held on the preview while you edit it can still say no, because it does not play at that moment.

## When a visualizer has a problem

A red exclamation mark on a visualizer's navigator row, and in the icon line under the title of each of its pages, means the visualizer cannot do what you have set it to do. Hover over it to see the problem, and click it to go to the page where you fix it, with the row to fix (such as the first bad preset list entry) selected. It shows when:

| Problem | Fix |
| --- | --- |
| Preset switching is on, but the preset list is empty. | Add presets to the list, or use Populate list. |
| Some or all of the presets in the list can't load. | Replace or remove the entries marked in the list. |
| Presets change on each clip, but the visualizer has no clips. | Give the visualizer clips with Generate timeline, or add some to its row. If it follows its stem, raise **sensitivity** on the Timeline page or pick another stem. Or choose another preset switching setting. |
| Presets change on each clip, but some of the visualizer's own clips have no preset. | Add presets to the list, use Populate list on the Preset List page, or choose a preset for each clip. |
| The visualizer's preset folder is not found (moved, renamed, or left out of a restored project), whether or not switching is on. | Put the folder back, or choose another preset. |
| Switching is off, and the visualizer's preset file is not found, or failed to load. | Put the file back, or choose another preset. |
| The visualizer's stem is silent in this song (for example, vocals on an instrumental). | Pick another stem on the visualizer's page. |

An amber mark in the same place is a notice: the visualizer works, but there is something to know.

| Notice | What to do |
| --- | --- |
| Presets change on each clip, and the list has presets that no clip holds. | Add clips for them, or remove them from the list. On a visualizer that follows its stem, the stem comes in fewer times than there are presets, so you can also leave them for when that changes. |
| The favourite tag the visualizer browses is not in your library. The visualizer keeps playing. | Choose another folder, or add a tag with that name. |

### More than one problem

When a visualizer has more than one problem, hovering over the mark says Multiple problems instead of naming them. A click still goes to the first one. To see them all, right-click the mark, or the visualizer's navigator row: **View all problems** at the top of the menu lists every problem. Choose one to go to the page and row where you fix it.

### Marks on preset rows

A preset that fails to load shows black on its visualizer, and a message names it and says why, such as *Failed to load x.milk: Could not compile per-frame code*. A preset file that is missing (moved, renamed, or left out of a restored project) or that failed to load shows the same red warning sign as the visualizer, just left of its position number (such as 4/15), on the preset row and on its preset list entry. Hover over the sign to see why. When the visualizer's whole preset folder is missing, the sign shows on the preset directory row instead, and the folders in its path that are not found show in red, there and in the preset browser's path. Cleave looks for missing files and folders when a project opens; a file that disappears while you work is marked once a visualizer tries to load it. A bad entry in the preset list also lights the visualizer's icon, since switching skips it. Playing a missing entry keeps its name on the preset row with the mark, so you can see which file is gone.

---

Previous: [Finding your way around](the-editor.md) | Next: [Choosing presets](presets.md)
