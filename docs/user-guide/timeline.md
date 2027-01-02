[User guide](README.md)

# The timeline

The timeline sequences your layers across the song. Visualizers and text come in and drop out on clips: the drums might carry the chorus, then hand back to the vocals for the verse. A layer shows when it is turned on and the playhead is on one of its clips. A layer that is off stays hidden and keeps its clips. This page is mostly about visualizers; for the rows of text, see [Text on the strip](text.md#text-on-the-strip).

In a new project each visualizer [follows its stem](#visualizers-that-follow-their-stems), so Cleave places the clips where the stem plays. One driven by the full mix has a single clip for the whole song. Edit those clips, or [generate a timeline](song-markers-and-generate.md#generate-a-whole-timeline), to give the visualizers clips of their own.

The **timeline strip** along the bottom of the window shows when each layer plays. **View > Timeline strip** (Ctrl+T) hides or shows it, and Cleave remembers your choice. To have Cleave build an arrangement for you, see [Song markers and Generate timeline](song-markers-and-generate.md).

In the [screenshot of the editor](the-editor.md), the strip (number 7) has a clip on visualizer 3, Vocals, selected, with its details in the inspector and the strip's keys in the help column. The red lines are song markers, with each section's type on the time ruler.

## Reading the strip

Each row of the strip is a layer, in the same order as the Layers list in the navigator. The thin line across the rows is [the Post-FX line](layers.md#the-post-fx-line): Post-FX applies to the layers below it. Coloured blocks, called **clips**, show when the layer is in, and gaps show when it is out. Red lines are song markers, and the white line is the playhead.

The strip is short of room, so it shortens **VIZ** to **V** and **TXT** to **T**. Each row starts with a dotted handle for [reordering the layers](#reading-the-strip). A text row's header has its number and [name](text.md#naming-text), such as **T1: Credits**, and a power icon. Each visualizer row's header holds:

- the visualizer's **number** and [name](layers.md#naming-visualizers), such as **V1: Drums**; while you [record a take](#recording-a-take), the number of a row in the take becomes a button that shows and hides the visualizer
- **arm**, which chooses the visualizer for [recording a take](#recording-a-take); it stays lit until you click it again
- the **waveform** (Follow stem), lit blue while the visualizer [follows its stem](#visualizers-that-follow-their-stems); click it to follow the stem, or to keep the stem's clips as your own
- **S** (solo), to isolate the visualizer; the other visualizers' clips turn grey while it lasts
- the **power** icon, which turns the visualizer on or off. It is the same switch as the visualizer's on/off icon in the navigator and **M** on the [Mixer](mixer-and-split-screen.md#mixer)

A visualizer that is off has grey clips. A locked row's clips cannot be changed, and neither can any row's while the timeline is locked, text included. The number keys open a visualizer's page, except during a take.

The clips of a visualizer that [follows its stem](#visualizers-that-follow-their-stems) have a muted fill and an outline. Hover one to see which stem placed it. They move by themselves when the stem settings, the bar phase, or a song marker near them changes. The first edit to one makes them the visualizer's own, and so does the waveform button.

Play / pause, record, and grid buttons sit in the top-left corner. Play / pause is lit blue while the song plays, and record flashes red while you record. The grid button opens a menu for showing the beat grid and choosing what clips snap to, and is lit blue while snap is on; see [Snapping](#snapping).

To move around the strip:

- **Click the time ruler** to move the playhead, or drag along it to scrub.
- **Click a row's name**, at its left, to open the layer's own page in the inspector. It also clears any clip selection. The **arm** and **Follow stem** buttons, and a click in a gap on a visualizer's row, do the same. **S** and the **power** icon do too, unless you already have one of that layer's pages open or a clip selected on its row; then both stay as they are, so you can check a layer while you work on it. A click on a clip opens [the clip's settings](clips.md#selecting-and-changing-clips).
- **Drag the dotted handle** at the left of a row, or the row's name, up or down to reorder the layers, as you can in the navigator. A row can go past any other, and across the Post-FX line. A bar at the left of the rows joins the visualizers in [the split screen](layers.md#the-split-screen-in-the-list); drag a visualizer in or out of it the same way. To move the line or the whole split screen, use the navigator. Press Esc before you let go to put the row back. A locked layer stays where it is, and visualizers cannot be reordered while you record a take.
- **Scroll** to zoom. When zoomed in, drag a gap in a row sideways, use Shift+wheel, or drag the scrollbar to pan.
- **Drag the strip's top edge** to make it taller or shorter, down to two rows. Double-click the edge to fit it to its rows again, up to half the window.
- **When some rows are out of view**, scroll with the pointer over the row headers, use Ctrl+wheel anywhere on the strip, or drag the scrollbar at the right. Up/Down on the strip, and choosing a layer in the navigator, bring its row into view.
- **Esc** returns focus to the navigator and leaves the strip open. **Ctrl+T** hides the strip, except while you are recording.

A row with no clips says so. If the visualizer follows its stem, it says that the stem has no sound in the song, or is too quiet for the [stem settings](#visualizers-that-follow-their-stems); raise **sensitivity** to bring a quiet one in. Otherwise it says how to add a clip.

A right-click on the time ruler offers Drop song marker, Drop section here, Undo, Redo, and a **Timeline** submenu holding Generate timeline, Snap clips, Snap clips to markers, Set visualizer cuts, and Fill all rows.

### Keys on the strip

With the strip focused (click it, or press Tab until it has the blue outline):

| Key | What it does |
| --- | --- |
| Up / Down | Move between rows. |
| Left / Right | Select the previous or next clip on the row. |
| Enter | Move the playhead to the start of the selected clip. |
| `,` / `.` | Nudge the clip's opacity down or up by 1%, or by 10% with Ctrl. |
| B | Next blend mode for the clip. |
| C / Shift+C | Next cut in / cut out. |
| Ctrl+K | Split the clip at the playhead. |
| Delete | Delete the selected clips, once you confirm. |
| Ctrl+A | Select every clip. |
| Ctrl+X, Ctrl+C, Ctrl+V, Ctrl+D | Cut, copy, paste, and duplicate clips. |
| G | Turn [snap](#snapping) off, and back on. |
| A | Arm or disarm the row for [recording](#recording-a-take). |
| R, or Ctrl+Space | Start recording a take. |
| 1 to 8 | Open a visualizer's page. |
| Esc | Go back to the navigator. |

Text rows have no opacity, blend, cuts, or arm button, so those keys do nothing there. While you record, some keys change; see [Recording a take](#recording-a-take).

## Visualizers that follow their stems

Every visualizer in a new project follows its stem: it comes in while its stem is playing and goes out while it is quiet, with no timeline to build. A vocal visualizer waits for the singer, and a bass visualizer drops out with the bass. Cleave works out where each stem plays from the song's analysis when the project opens, and places the clips for you. They have a muted fill and an outline on the strip.

To change what a stem does, edit its clips like any others: drag or trim one, split it, delete it, or [record a take](#recording-a-take) over it. The visualizer then keeps all the clips it had as its own, with your change, and stops following its stem. Nothing else in the picture moves, and a message says so, such as **VIZ 3: Vocals now has its own clips**. Clicking a clip only selects it, and Esc during a drag leaves the visualizer following. **Snap clips** and **Set visualizer cuts** do the same to each visualizer they change, though Snap clips leaves it unticked until you choose it.

[Generate timeline](song-markers-and-generate.md#generate-a-whole-timeline) also gives clips to every visualizer it arranges, and so can the commands under [Filling and clearing rows](#filling-and-clearing-rows). One visualizer can follow its stem beside others with their own clips.

To switch a visualizer yourself, click the **Follow stem** button (the waveform) on its row's header. It is lit blue while the visualizer follows its stem. Click it while lit and the visualizer keeps its clips, exactly as they are, as your own. Click it again to go back to following. If that would replace clips you have changed, Cleave asks first. Ctrl+Z undoes either.

In [the split screen](layers.md#the-split-screen-in-the-list) the regions wipe to make room, over the **transition** on [Split Screen > Animation](mixer-and-split-screen.md#regions), so the frame opens up as parts come in and closes down as they drop out. Outside it, or with split screen off, a visualizer fades, so the picture thins and fills with the music: it arrives fully at the change, and fades out from it. The fades are those of a hard cut, 1 beat to start with, set under **Hard cuts** on **Timeline > Visualizer Cuts** (see [Cuts and fades](clips.md#cuts-and-fades)); turn **enabled** off there and visualizers switch at once.

### Tuning where the clips fall

These settings, under **Rows that follow their stems** on the Timeline page, tune where the clips fall. They are dimmed when no visualizer follows its stem, and the timeline's lock holds them:

- **sensitivity:** how little sound counts as playing. Raise it to catch quiet parts, such as a soft vocal; lower it so only the louder parts bring a visualizer in. Each stem is judged against its own loudest moments, so a quiet stem is not left out for being quieter than the drums.
- **change on:** where a visualizer may come in or go out.
  - **bar** (the default): on any bar, so changes keep time with the music.
  - **song marker:** only at your [song markers](song-markers-and-generate.md#song-markers), showing a visualizer for a whole section when its stem plays for most of it. With no markers, visualizers change on the bar.
  - **any time:** as soon as the stem starts or stops, without waiting for a bar. Use it for music without a steady beat, or when Cleave did not find the song's bars. Pair it with a length set in time: **transition in** on the Split Screen page for visualizers in the split screen, or **fade lengths in** for hard cuts on Visualizer Cuts for the others.
- **hold:** how long a stem must play, or stay quiet, before its visualizer changes. Longer holds give fewer, slower changes and ride over short gaps, such as a breath between vocal lines. It counts in bars (1, 2, 4, or 8) when changing on the bar, and in seconds (0.5 to 8) when changing at any time or when the song has no bars. Song markers need no hold, so the row hides.

A visualizer driven by the full mix has one clip for the whole song, and a visualizer whose stem is silent in the song has none. The frame never goes fully dark: when every stem is quiet, the visualizers that were showing stay, or at the start of the song the one closest to playing. Turning a visualizer off (its on/off icon, or M on the [Mixer](mixer-and-split-screen.md#mixer)) still takes it out, and solo still shows only one. To see why a visualizer is out, look at its [on screen now](layers.md#is-a-layer-on-screen) line.

## Filling and clearing rows

Three commands set all the clips on one visualizer's row. They are in the row's right-click menu, and on the page that opens in the inspector when you click one of its clips, under whether the visualizer is [on screen now](layers.md#is-a-layer-on-screen) and a count of its clips and where they come from, such as **3, from the vocals stem** or **5, your own**.

- **Follow stem** has Cleave place the clips where the stem plays. On the page the button reads **Keep as my own** while the visualizer follows its stem, and in the menu Follow stem has a check. The button on the row's header does the same.
- **Fill whole song** gives the row one clip from start to end, so the visualizer plays throughout.
- **Clear row** removes every clip, to start again by hand or with a take. It always asks first.

Fill whole song asks before it replaces the row's clips, and Follow stem asks when it would replace clips of your own.

**Fill all rows** does the same for every visualizer in one go. It is on the **Timeline** page, in a visualizer row's right-click menu, and in the **Timeline** submenu when you right-click the time ruler. Choose what to fill with: **stems**, **whole song**, or **nothing**. The dialog says how many of your own clips go.

None of these turns a visualizer on or off. When a visualizer you fill is off, the message says so. Text rows are left alone. The timeline's lock and a visualizer's lock hold the rows' clips, so unlock them first; Fill all rows needs every visualizer unlocked. You cannot fill or clear rows while you record. Each command is one step for Ctrl+Z, which brings back the clips, their presets, and whether the visualizer followed its stem.

## Snapping

Snap keeps clips in time with the music. Click the **grid** button in the strip's top-left corner to choose what they snap to. The menu stays open while you change settings: click outside it, click the button again, or press Esc to close it.

- **Snap to beats** or **Snap to bars** puts clips and song markers on the nearest beat or bar as you place, drag, or record them. **No grid snap** turns that off. These are greyed out in a song with no detected beats.
- **Snap to song markers** catches a clip on a song marker when you drag it, or one of its edges, close by. It works with either of the others or on its own, and a marker wins over a beat, so a clip can land on a marker that sits off the beat.

The button is lit blue while anything snaps, and pointing at it says what. **G** on the strip turns snap off, and back on as you last had it. To place one clip or song marker freely, hold **Alt** while you drag it. On some Linux desktops Alt+drag moves the window, so start the drag first, then hold Alt.

**Show grid**, in the same menu, draws the bars over the rows. **Beat / Bar Grid settings** opens the page covered in [Beats and bars](#beats-and-bars).

## Beats and bars

Cleave detects the beat and bar grid when it first prepares a song. On **Timeline > Beat / Bar Grid**, under the headings **General**, **Snapping**, and **Bar phase**:

- **bar grid** draws the bars over the strip's rows, and adds a lane of bar numbers under the time ruler, which you can click to seek as you do the ruler. Zoom in to see the beats between bars; zoomed out, only every second, fourth, or eighth bar (and so on) is drawn.
- **placement snap** puts clips and markers on the nearest beat or bar as you place or drag them. It is off in a new project; leave it off if detection got the song wrong.
- **snap to song markers** catches dragged clips on song markers. It is on in a new project.
- **move clips with markers** takes clip edges along when you move the song marker they sit on (see [Moving clips with markers](song-markers-and-generate.md#moving-clips-with-markers)). It is on in a new project.
- **bar phase** shifts the grid by one beat, for when the downbeat has been detected in the wrong place. Set it before you record, if you can, so new clips land on the right bars. Clip edges that sit on a beat or a bar move with it, and any other edge stays exactly where it is, unless **move off-grid edges** is on. An edge on a song marker stays with its marker while **move clips with markers** is on; run **Snap song markers** to bars afterwards to take both to the new bars. A locked layer's own clips stay put, and so does an edge with no room to move. The message says how many edges moved and how many stayed. Ctrl+Z undoes it, clips included.
- **bar phase moves** chooses whose clips move with the bar phase: **nothing**, **visualizers**, or **all layers**. It starts on visualizers, since [text](text.md) usually follows the singing rather than the beat. Visualizers that [follow their stems](#visualizers-that-follow-their-stems) keep up with the bars whatever you choose.
- **move off-grid edges** moves the clip edges between beats as well, on the same layers. They move by the same number of beats and keep their place between them, so an edge halfway between two beats stays halfway. It is off in a new project; turn it on to move a whole arrangement together.

The first four are also in the menu of the strip's grid button (see [Snapping](#snapping)).

**Snap song markers** on this page moves the markers you have already placed to the nearest beat or bar, which helps when you dropped them with placement snap off. The dialog says how many will move, and how many will merge because they land on the same time. Clip edges sitting on a marker go with it, unless **move clips with markers** is off, and the dialog counts those too. Markers before or after the detected beats stay put.

### Snapping clips in bulk

**Snap clips** on this page moves clip edges you have already placed to the nearest beat or bar, or onto song markers. **Snap clips to markers** on the Song Markers page opens the same dialog with song markers chosen.

- **Layers** has a tickbox for each layer, front to back, and only the ticked ones change. Visualizers with their own clips start ticked. [Text layers](text.md) start unticked, since words usually follow the singing. So does a visualizer that [follows its stem](#visualizers-that-follow-their-stems), because snapping its clips makes them its own. A locked layer cannot be ticked. After that, the dialog opens as you last confirmed it, until you close Cleave.
- **snap to** chooses beats, bars, or song markers.
- **per marker**, for song markers, chooses which edges move onto each one: the **closest on each layer**, or only the **closest of all**. An edge already on a marker stays there, and that marker takes no other.
- **proximity**, for song markers, is how far away an edge can be and still move.

No clip is ever removed. When a clip is shorter than the gap between beats or bars, both its edges can want the same place, so one of them stays where it was. The dialog says how many edges will move, how many have no room, and which visualizers will stop following their stems. One Undo puts every layer back.

To change how clips start and end in bulk, use **Set visualizer cuts** on the Visualizer Cuts page. It leaves out locked visualizers, and the dialog names them.

## Recording a take

You can also perform the timeline live, bringing visualizers in and out by hand as the song plays. To build a song this way from nothing, choose **Fill all rows** with **nothing** first, then arm every row.

1. **Arm** the rows you want to record, with their arm buttons or A on a row. A visualizer that is off or locked has to be turned on or unlocked first.
2. Press **R** (or click the red-dot record button) to start recording; playback starts with it. A message names the visualizer you are recording, or says how many there are. With the playhead at the end of the song, the take starts from the beginning.
3. Press a visualizer's **number key**, or click its number on the strip, to bring it in or drop it out in time with the music. The number is lit green while the visualizer shows.
4. Press **R** again to stop, or let the song play out: the take stops at the end and records right up to it.

The rows stay armed, so R starts another take. If you do not like one, Ctrl+Z puts every row back.

R, the number keys, and Esc work whichever panel you are in, so you can stay on the page you are working on, and the help column lists them there. If the timeline strip is hidden, it opens when the take starts and stays open. In the preset browser, the filter keeps the keys while you type in it, and Esc closes the browser first. There are no recording keys in Play full screen or preset curation.

Only armed rows are recorded. Press the number of a row that is not armed and nothing changes; a message says to arm it, or to turn on or unlock the visualizer first. The timeline has to be unlocked. Each take is a single undo step. One that changes nothing leaves no step, and says **Nothing recorded**. A visualizer that [follows its stem](#visualizers-that-follow-their-stems) gets its own clips as the take starts, and goes back to following if the take changes nothing.

Starting a take ends solo, so you can see what you record. The other visualizers look as they do in normal playback. A visualizer in the take shows at its clip's opacity and steps on and off without fades until you stop, so you see each press as you make it. Those visualizers, and the others, cannot be turned on or off until the take stops; text layers can. If your presses land late or early, see [Markers and recorded clips land late](troubleshooting.md#markers-and-recorded-clips-land-late).

Move the playhead during a take in any way you like: the keys, the time ruler, the transport bar, or a song marker.

- **Going back** means "redo from here". Everything you recorded after the new position is dropped, and the clips that were there before return until you record over them again. So if you miss a chorus, go back to just before it and play it again. Go back to before the take began and it starts from there instead. A visualizer you disarmed during the take keeps what it recorded.
- **Skipping forward** fills. Each armed visualizer stays as it is, on or off, over the part you skip, so you can set a whole section without playing it through: bring a visualizer in at the start of a verse, skip to the end, and drop it out.

When you stop, the clips after the playhead are as they were before the take. Text layers you move during a take are undone with it.

Some things wait until you stop, and a message says so, such as "Stop recording to undo":

- Undo and Redo
- editing, filling, or snapping clips, and Generate timeline
- changing preset lists
- solo, and turning visualizers on or off
- adding, deleting, or reordering visualizers, and moving the Post-FX line (text can still be reordered)
- dropping song markers, and changing the bar phase
- locking the timeline, or a visualizer in the take

Others stop the take first and keep it: saving, rendering, backing up or restoring, opening or making a project, quitting, preset curation, and the two calibrations. The play button in the transport bar stops it and pauses, as Space does.

These keys change while you record. All but Left and Right work from any panel; those two need the strip focused.

| Key | What it does |
| --- | --- |
| 1 to 8 | Bring an armed visualizer in, or drop it out. The number pad works too. |
| Ctrl+1 to Ctrl+8 | Start a new clip on an armed visualizer without a change on screen, to mark a place for a new preset or cut. |
| Left | Go back 10 seconds and redo from there. |
| Right | Skip 10 seconds. The part you skip over is recorded as the armed visualizers are now. |
| R or Esc | Stop recording. |
| Space, or Ctrl+Space | Stop recording and pause. |

---

Previous: [Screening and the blacklist](screening.md) | Next: [Editing clips](clips.md)
