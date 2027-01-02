[User guide](README.md)

# Getting started

What happens the first time you open Cleave, the shortest route to a finished video, and where to find help while you work.

## The Welcome to Cleave step

On first start, the **Welcome to Cleave** step lists the downloads Cleave needs and what each one is for:

| Download | What it is for | Ticked by default |
| --- | --- | --- |
| Cleave Presets | Cleave's own equalizers, scopes, and borders (under 1 MB). | Required |
| Milkdrop Original | The presets from the last official Milkdrop release (about 2 MB). | Required |
| Milkdrop Textures | The textures many presets draw with (about 4 MB). | Required |
| Cream of the Crop | Jason Fletcher's pick of the best Milkdrop presets (about 31 MB). | No |
| projectM Classic | About 4,200 presets from earlier projectM releases (about 9 MB). | No |
| En D | About 50 presets created or remixed by En D (about 3 MB). | No |
| CUDA Toolkit | Windows with an NVIDIA GPU only. Speeds up stem separation considerably (about 2 GB). | No |
| BeatThis! | The model that detects beats and downbeats. | Yes |
| Demucs | The model that separates a song into stems. You need it only for [projects with stems](projects.md#full-mix-or-stems). | No |
| Demucs 6-stem | The model for 6-stem projects, which adds guitar and piano stems. | No |

The six preset packs are grouped under **Preset packs**, one line each, so you can pick just the ones you want. Cleave Presets is [Cleave's own](preset-library.md#cleaves-own-presets); the projectM project curates the rest. Cleave Presets, Milkdrop Original, and Milkdrop Textures show **Required** instead of Off and On: Cleave needs them, so they always download, even if you choose Skip. If they fail to download, the step comes back the next time Cleave starts. Each download reports its own progress. You can cancel at any point, and anything that fails is listed with a Retry button. Anything you skip is fetched automatically when it is first needed. Later, **File > Download packages** fetches the AI models and the CUDA Toolkit, and **Presets > Download preset packs** fetches the preset packs.

## Setting up latency

The first time the editor opens a project, a **Set up audio latency** dialog offers the two latency settings worth setting up for your computer, both switched on:

| Setting | What it is for |
| --- | --- |
| Audio latency | Lines the preview up with the sound you hear, for outputs such as wireless headphones that play late. See [The visuals are out of time with the music](troubleshooting.md#the-visuals-are-out-of-time-with-the-music). |
| Tap timing | Lines up song markers and recorded clips with the beat, allowing for how late your key presses land. See [Markers and recorded clips land late](troubleshooting.md#markers-and-recorded-clips-land-late). |

Click **OK** to run the ones you left on, one after the other: **Measure audio latency** first, then **Calibrate tap timing**. **Cancel** skips both. The song stays paused until you are done, then starts playing, and the editor returns to the **Mixer**. The dialog shows only once; either test is always on **Settings > Latency**.

## A good first project

This goes from a song to a finished video with one visualizer, then two, both following the whole song. It is all many videos need. Press **H** first, so the help column explains each page as you reach it.

### Open the song

Choose **File > New project** (Ctrl+N), pick your song, and choose **Full mix** when Cleave asks [whether to split it into stems](projects.md#full-mix-or-stems). You start with one visualizer, **VIZ 1: Mix**, playing a shuffled list of Milkdrop presets, and with credits at the start and end.

### Cut between presets

Give each section of the song a preset of its own:

1. Play the song (Space) and press **Ctrl+Enter** where each section starts. Each press drops a [song marker](song-markers-and-generate.md#song-markers), a red line on the timeline strip.
2. On the visualizer's **Milkdrop Preset** page, set **preset switching** to **timeline clip**, so that each clip on its row holds [its own preset](clips.md#choosing-a-preset-for-each-clip).
3. The **V1** row of the timeline strip has one clip for the whole song. Click a marker on the time ruler to move the playhead there, click the clip, and press **Ctrl+K** to split it. Each new clip takes the next preset from the visualizer's list. Do the same at the other markers.
4. Double-click a clip to open the [preset browser](presets.md#browsing-presets), and step through the presets until you find one that suits the section.

To take the visualizer off screen for a while, drag the end of a clip, or delete the clip. An amber mark beside the visualizer only means that its list has more presets than there are clips; the spares wait for the next clip you make.

If you would rather start from a finished arrangement, set each marker's type (verse, chorus, drop) on **Timeline > Song Markers**, then choose [**Generate timeline**](song-markers-and-generate.md#generate-a-whole-timeline) on the **Timeline** page. It makes the clips and picks the presets, and you change what you do not like.

### Add a second visualizer

A second visualizer makes the big moments bigger. Bring it in for the choruses, and the picture changes without losing the first.

1. Click the **+** on the **Layers** row, choose **Visualizer**, and give it a name, such as Rings. Leave its driving stem on the full mix.
2. Its row also starts with one clip for the whole song. Right-click the row and choose **Clear row**, then double-click where you want it and drag the ends of the new clip to fit. They catch on your song markers.
3. Choose its preset on its **Milkdrop Preset** page. One that leaves much of the frame black works best, so that the first shows through.
4. Balance the two on the [Mixer](mixer-and-split-screen.md#mixer) with their opacity and blend mode, or put the second one [in a box](layers.md#placement), such as an equalizer in a corner.

The [screenshot of the editor](the-editor.md) shows a project at this point.

### Finish and render

1. Double-click the credits on the **T1** row to type your own [title and credits](text.md#titles-and-credits).
2. Turn on [**Post-FX > Fade**](post-fx.md#fade) to fade in from black and out again at the end.
3. Save (Ctrl+S), then choose **Project > Render** (Ctrl+R) to [make the video](preview-and-render.md#rendering-a-video).

### Where to go next

When you want a visualizer to follow the drums or the singer, [separate the song into stems](stems.md). You can do it in the project you have just made, and your clips and presets stay as they are.

## Help is always one key away

Press **H**, or tick **Help > Help** in the menu bar, to toggle the help column.

To read this guide while you work, choose **Help > User guide**. The dialog shows the guide's link on GitHub: click **Open in browser** to read it in your web browser, or **Copy link** to paste it anywhere, such as a browser on another computer or a message to a friend. If Cleave cannot open your browser, it says so; copy the link and paste it into your browser's address bar.

H works with a dialog open too, so you can read about each option while you fill it in. If the dialog would cover the help column, it moves over just enough to sit beside it. The only time H does not toggle help is while you are typing in a text box.

The help column tracks your focus: move to another row, page, or panel and it updates to describe what is highlighted, what each of its options does, and which keys and mouse actions apply there, listed under **Mouse** and **Keyboard**. When nothing in the inspector is highlighted, it describes the open page, and when there is nothing more specific to say it lists the keys that work everywhere.

![Help follows the highlighted row](images/help-follows-focus.png)

In this example the **preset directory** row is highlighted, so help explains what the row controls and lists the keys for moving between folders.

Help covers the whole editor: the navigator, inspector, preview, timeline strip, menu bar, and dialogs. With the menu bar focused (Alt or F10), it lists the shortcuts that work anywhere. Inside a dialog it describes the highlighted field and every option it offers, and you can scroll it with the mouse wheel without leaving the dialog.

![Help inside a dialog](images/help-in-dialog.png)

There are a few other sources of help:

- **Tooltips** appear when you hover over an icon, a marker such as `[F]`, or a button on the timeline strip.
- **Greyed-out menu items** tell you why they are unavailable when you hover over them.
- **Right-click menus** are available almost everywhere and show each item's keyboard shortcut, which makes them a good way to pick up the keys. Ctrl+S still saves while one is open, and Ctrl+Q still quits.

When you want the screen space back for the preview, press **H** again. Your place in the editor is unaffected.

## The splash screen

Each time it starts, Cleave opens on a short splash with its logo, credit, and version, which fades out as the next screen fades in; press any key or click to skip it.

Until the editor opens, a Milkdrop preset plays faintly behind the splash, the Welcome to Cleave step, the file picker, and the progress boxes, with its name small in the bottom right corner. Cleave picks it at random from your preset packs each time it starts, from your favourites when you have any, and never picks a blacklisted preset or one on a list of known-broken presets that comes with Cleave. Presets tagged `utility`, such as equalizers and scopes, never play here either. Each preset runs its opening second out of sight before it fades in, so you never see the bare frames it starts on. Before any presets are installed, it plays a preset that comes with Cleave instead.

| To do this | Change this |
| --- | --- |
| Always play the preset that comes with Cleave | Set **Settings > General > splash preset** to **default**. |
| Show the screens on a plain background | Turn off **Settings > General > animated splash**. |
| Look through presets at the splash | Turn on **Settings > Dev Tools > hold splash**. The next time Cleave starts, the splash stays until you press a key or click, and Space plays another random preset behind it. |

---

Next: [Projects](projects.md)
