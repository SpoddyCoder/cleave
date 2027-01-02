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

1. Open a song, choose **Full mix**, and let Cleave prepare it. You start with one visualizer that follows the whole song, and can [add more](layers.md#managing-layers) or [separate stems](projects.md#separating-stems-later) at any time.
2. Press H, then [browse presets](presets.md#browsing-presets) on each visualizer's **Milkdrop Preset** page until the mix works.
3. Drop [song markers](song-markers-and-generate.md#song-markers) (Ctrl+Enter) where each section starts as the song plays, then set their types (verse, chorus, drop) on **Timeline > Song Markers**.
4. Choose [**Generate timeline**](song-markers-and-generate.md#generate-a-whole-timeline) on the **Timeline** page.
5. Refine [clips on the strip](clips.md#selecting-and-changing-clips), change the words of the [credits](text.md#titles-and-credits), and turn on a [fade](post-fx.md#fade) in and out.
6. Save (Ctrl+S), then [render](preview-and-render.md#rendering-a-video) with **Project > Render** (Ctrl+R).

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
