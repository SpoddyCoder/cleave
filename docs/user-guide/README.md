# Cleave User Guide

Cleave turns a song into a music video. It separates the track into **stems** (drums, bass, vocals, and other, or with guitar and piano as well) and gives each one its own layer of Milkdrop visuals, so the kick can drive one layer while the vocal line shapes another. You stack and blend the layers, sequence them across the song, add effects and credits, then render the result to video.

You don't need to read this guide cover to cover before starting. Open a song, press **H**, and the help column will explain whatever you highlight. Come back here for the bigger picture and the workflows that span several pages.

![The Cleave editor](images/editor-overview.png)

## Contents

- [Help is always one key away](#help-is-always-one-key-away)
- [First launch](#first-launch)
- [Opening a song](#opening-a-song)
  - [Backing up a project](#backing-up-a-project)
- [Finding your way around](#finding-your-way-around)
- [Layers](#layers)
- [Choosing presets](#choosing-presets)
  - [Randomizing presets](#randomizing-presets)
- [Curating your presets](#curating-your-presets)
  - [Cleave's own presets](#cleaves-own-presets)
  - [Importing Cleave's favourites](#importing-cleaves-favourites)
  - [Starting your favourites over](#starting-your-favourites-over)
  - [Screening presets for problems](#screening-presets-for-problems)
  - [Importing Cleave's blacklists](#importing-cleaves-blacklists)
  - [Starting the blacklist over](#starting-the-blacklist-over)
  - [Backing up your curation](#backing-up-your-curation)
- [The timeline](#the-timeline)
- [Layout: stack or split](#layout-stack-or-split)
  - [Mixer](#mixer)
- [Credits cards and text (Overlay)](#credits-cards-and-text-overlay)
- [Finishing touches (Post-FX)](#finishing-touches-post-fx)
- [Watching your show](#watching-your-show)
- [Rendering a video](#rendering-a-video)
- [Presets](#presets)
- [Settings](#settings)
  - [Custom Themes](custom-themes.md)
- [Keyboard shortcuts](#keyboard-shortcuts)
- [Tips and troubleshooting](#tips-and-troubleshooting)

---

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

---

## First launch

Cleave opens on a short splash with its logo, credit, and version, which fades out as the next screen fades in; press any key or click to skip it.

Until the editor opens, a Milkdrop preset plays faintly behind the splash, the Welcome to Cleave step, the file picker, and the progress boxes, with its name small in the bottom right corner. Cleave picks it at random from your preset packs each time it starts, from your favourites when you have any, and never picks a blacklisted preset or one on a list of known-broken presets that comes with Cleave. Presets tagged `utility`, such as equalizers and scopes, never play here either. Each preset runs its opening second out of sight before it fades in, so you never see the bare frames it starts on. Before any presets are installed, it plays a preset that comes with Cleave instead.

| To do this | Change this |
| --- | --- |
| Always play the preset that comes with Cleave | Set **Settings > General > splash preset** to **default**. |
| Show the screens on a plain background | Turn off **Settings > General > animated splash**. |
| Look through presets at the splash | Turn on **Settings > Dev Tools > hold splash**. The next time Cleave starts, the splash stays until you press a key or click, and Space plays another random preset behind it. |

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
| Demucs | The model that separates a song into stems. | Yes |
| BeatThis! | The model that detects beats and downbeats. | Yes |
| Demucs 6-stem | The model for 6-stem projects, which adds guitar and piano stems. | No |

The six preset packs are grouped under **Preset packs**, one line each, so you can pick just the ones you want. Cleave Presets is [Cleave's own](#cleaves-own-presets); the projectM project curates the rest. Cleave Presets, Milkdrop Original, and Milkdrop Textures show **Required** instead of Off and On: Cleave needs them, so they always download, even if you choose Skip. If they fail to download, the step comes back the next time Cleave starts. Each download reports its own progress. You can cancel at any point, and anything that fails is listed with a Retry button. Anything you skip is fetched automatically when it is first needed. Later, **File > Download packages** fetches the AI models and the CUDA Toolkit, and **Presets > Download preset packs** fetches the preset packs.

The first time the editor opens a project, a **Set up audio latency** dialog offers the two latency settings worth setting up for your computer, both switched on:

| Setting | What it is for |
| --- | --- |
| Audio latency | Lines the preview up with the sound you hear, for outputs such as wireless headphones that play late. See [The visuals are out of time with the music](#the-visuals-are-out-of-time-with-the-music). |
| Tap timing | Lines up song markers and recorded clips with the beat, allowing for how late your key presses land. See [Markers and recorded clips land late](#markers-and-recorded-clips-land-late). |

Click **OK** to run the ones you left on, one after the other: **Measure audio latency** first, then **Calibrate tap timing**. **Cancel** skips both. The song stays paused until you are done, then starts playing, and the editor returns to **Layout > Mixer**. The dialog shows only once; either test is always on **Settings > Latency**.

---

## Opening a song

- **Windows:** drop an audio file onto `cleave.exe`, or launch Cleave and pick a file in the window.
- **From the editor:** **File > New project** (Ctrl+N) starts a project from an audio file, and **File > Open project** (Ctrl+O) reopens an existing one.

Supported formats are wav, mp3, flac, m4a, aac, ogg, aiff, and aif.

In the file picker, click the up arrow beside the folder path to go to the folder above, or press Backspace, Left, or Alt+Up. The `..` row at the top of the list does the same: double-click it, or select it and press Enter. The path takes you further up: hover a folder in it and click to go straight there, or click **Drives** to list your drives. When the path is too long to fit, its first folders fold into an ellipsis; click it to go up one more.

When you open a new song, Cleave first asks how to split it (see [4 or 6 stems](#4-or-6-stems)). It then analyses the song, with progress shown in a **Creating project** dialog:

1. **Stem separation** into the stems you chose. This is the slow step; on CPU, a few minutes per song is normal.
2. **Audio analysis**, which finds the beats, bars, loudness, and pitch that drive the visuals.

This happens once per song; after that, the project opens immediately.

Each song becomes a **project**: a folder holding the stems, your settings, and your renders. See [Where your files live](#where-your-files-live).

### 4 or 6 stems

| Choice | Stems |
| --- | --- |
| 4 stems (the default) | drums, bass, vocals, other |
| 6 stems | drums, bass, vocals, guitar, piano, other |

Six stems gives guitar and piano parts their own layers, where four stems folds them into other. Piano separates less cleanly than the rest, so expect some bleed between piano and other.

Cleave cleans each stem as it writes it. It takes out everything below 20 Hz, where nothing is audible, and on the bass stem everything above 16 kHz, where separation leaves hiss that is not in the song. Without that, a stem could read as playing on the Mixer's audio meter, and bring in a layer that follows it, while you hear nothing. A project separated with an older Cleave keeps its old stems until you choose **Project > Re-separate stems**.

A new 6-stem project starts with six layers, one per stem. To change an existing project, choose **Project > Re-separate stems** and pick a split; the project's current one is marked. Cleave asks to save unsaved changes, splits the song again, re-extracts its signals, and reopens the project. Your layers stay as they are, except that going from 6 stems to 4 moves guitar and piano layers to other and clears their Cleave Effects. Picking the current split simply splits the song again.

### Saving

**File > Save** (Ctrl+S) saves the project. A `*` after the project name, in the navigator's title bar and the window title, marks unsaved changes, and Cleave asks before discarding them when you open another project or quit.

### Backing up a project

A backup is one file holding the whole project folder: the song, its stems, the song analysis, your layers and timeline, renders, and stills. Use it to keep a copy, or to move a project to another computer, on Windows or Linux.

1. Choose **Project > Back up**. A dialog names the project, its size, and the folder the backup goes to; choose **Back up**. If the project has unsaved changes, choose **Save and back up** to include them, or **Back up saved version** to leave them out. A progress bar shows while Cleave compresses the files; **Cancel** stops it and leaves nothing behind.
2. The backup is saved in the `backups` folder (see [Where your files live](#where-your-files-live)) with the project name and the date and time, such as `my-song-2026-12-06-140512.cleave-tar.gz`, so a new backup never replaces an old one. **Show in folder** opens the folder so you can copy the file.
3. To bring a project back, choose **Project > Restore** and pick the backup. The picker starts in the `backups` folder; use Home, Drives, or Windows files to find a copy saved elsewhere. Choose **Restore and open**.
4. If you already have a project with that name, Cleave asks first. **Keep both** restores the backup beside it under a new name (such as `my-song-2`); **Replace** deletes your project and puts the backup in its place.

Restoring closes the open project, asking to save unsaved changes first, then unpacks the backup with a progress bar and opens it. If you close Cleave while it unpacks, your projects folder is left as it was.

A backup does not hold your preset packs, so install the same packs on the other computer (**Presets > Download preset packs**), and back up your preset curation separately (see [Backing up your curation](#backing-up-your-curation)). Presets in a layer's preset list are copied into the project, so those come with it.

From the command line, `cleave backup <project> <folder>` saves a backup and `cleave restore <file>.cleave-tar.gz` restores one (add `--as <name>` to restore it under another name).

---

## Finding your way around

The numbers below refer to the screenshot at the top of this guide.

1. **Menu bar:** the Cleave logo (click it for **Help > About Cleave**), then File, Edit, View, Project, Presets, Settings, and Help. When a newer release of Cleave is out, **Update available** shows in yellow after Help, or just a yellow up arrow when the window is too narrow for the words (see [Updating Cleave](#updating-cleave)). Click a menu to open it; while it is open, move the pointer across the other menus to open each in turn. Click the menu again, or anywhere outside it, to close it.
2. **Transport bar:** at the right of the same row, the rewind, play / pause, and forward buttons, current time, and current bar. The play / pause button is lit blue while the song plays; click it to toggle playback. Click the rewind or forward button either side of it to move 10 seconds back or forward; Shift+click moves 2 seconds and Ctrl+click 30 seconds, like Shift+Left/Right and Ctrl+Left/Right. Hold one down to seek quickly; it speeds up the longer you hold. Double-click one to go to the start or end of the song. Hover over play / pause, rewind, or forward to see its keyboard shortcuts. Drag the time or bar sideways to scrub, or double-click either to type a position. Warnings and errors show at the top of the preview; a long one scrolls to show the rest. Click one to dismiss it.
3. **Navigator:** the structure of your show, under a title bar with the project's name (**Preset curation** in [preset curation mode](#curating-your-presets)). The rows are in the order each frame is built: Layout, Layers, Timeline, Post-FX, and Overlay. Click a row to open its page. When a project opens, Layout and Layers are expanded, plus Post-FX and Overlay when something under them is switched on, and the inspector shows Layout > [Mixer](#mixer). To keep the list short and give the inspector more room, see [Navigator sections](#navigator-sections).
4. **Inspector:** the settings for the page selected in the navigator. The navigator and inspector share a column on the right of the window, beside the help column; to move them to the left, set **Settings > UI > navigator side** to **left**.
5. **Preview:** the live output, at your video's aspect ratio.
6. **Help column:** see [Help is always one key away](#help-is-always-one-key-away).
7. **Timeline strip:** shows when each layer and text plays. **View > Timeline strip** (Ctrl+T) hides or shows it. See [The timeline](#the-timeline).

The first time Cleave opens, the window is sized to your screen so that a new project's preview is 16:9 beside the navigator and inspector column and above the timeline, centred in the space the taskbar leaves. On an ultrawide monitor it keeps that shape, with the desktop showing either side. After that, Cleave opens at the size you left it, maximised if you left it maximised.

![The menu bar with the Project menu open](images/menu-bar.png)

### Mouse

The whole editor works with the mouse:

- **Click** a row to select it, and click a setting's options or arrows to change it.
- **Drag** a number sideways for quick, coarse changes. A clip's start and end, and those of [text](#text-layers), move further the faster you drag, so slow down to land on an exact time. Holding their arrows, or Left/Right, also speeds up the longer you hold. Over any setting you can drag, its value lights up and the pointer turns into a left-right arrow. **Double-click** the setting (or select it and press Enter) to type a value instead. You can leave the unit off or type it (`75` or `75%`), and times also take minutes and seconds (`1:30`). A value outside the setting's range turns the field red and says what it accepts; fix it and press Enter, or press Esc to keep the old value.
- **Drag** a [placed layer](#placement)'s box, or the [text](#placing-text) whose page is open, on the preview to move or resize it.
- **Right-click** a navigator row, a preset, the preview, or anything on the timeline strip for a context menu.
  On a sub-row (a text layer, a Post-FX effect, a layer's page, or a Timeline or Layout page), the menu has the switches that act for that page, such as Solo and Locked for its layer, with the owner's name in brackets when it belongs to the row above, then the page's own buttons: the list's Paste, Populate list, and Clear list on Preset List, Snap clips and Snap song markers on Beat / Bar Grid, Set cut type on clips on Clip Cuts, Drop song marker at playhead and Snap clips to markers on Song Markers, and Position on frame, which opens the [placement grid](#placement-grid), on a text layer or a placed layer's Placement page. A text layer's menu also has Rename, Duplicate, Move up, Move down, and Delete.
- **Drag** the borders between panels to resize them, including the divider between the navigator and the inspector. A small rounded handle sits at the middle of each border you can drag, and lights up when the pointer is over it. **Double-click** a border to reset it, or use **View > Reset panel layout** to reset them all. Help resets to the same width as the navigator and inspector column. Above 100% UI scale, both reset to a wider width so the larger text fits. Each border stops before the layout becomes unusable: the navigator and inspector column is at least 390 pixels wide and help at least 240, the navigator and the inspector are each at least 100 pixels tall, the preview is at least 100 pixels wide, and the timeline can take up to half the window. Above 100% UI scale the column and panel minimums grow with the text.
- **Scroll** long lists with the mouse wheel.

### Keyboard

Everything can also be driven from the keyboard:

| Key | What it does |
| --- | --- |
| Tab / Shift+Tab | Cycle focus between the menu bar, navigator, inspector, preview, and timeline strip. The focused area has a blue outline. |
| Up / Down | Move between rows. |
| Left / Right | Expand or collapse a navigator row, or change a setting. |
| PgUp / PgDn | Change a setting in larger steps. |
| Enter | Press a button, or open a list. |
| Esc | Close a menu or dialog, or step back. |
| Alt or F10 | Focus the menu bar. Alt plus an underlined letter opens that menu. |
| Shift+F10 or the Menu key | Open the context menu for the highlighted item. |

### Editing text

Text boxes (a card's title, the words of a text, a typed number or time, a dialog that asks for a name, the preset browser's filter) work like text boxes elsewhere. A box you open from the inspector or the transport bar starts with its text selected, so typing replaces it; press End or click to put the caret where you want it.

| Key or mouse | What it does |
| --- | --- |
| Shift+Left/Right, Shift+Home/End | Select text (Shift+Up/Down too in a box of several lines) |
| Ctrl+Left/Right | Move a word at a time (add Shift to select) |
| Home / End | Go to the start or end of the line |
| Backspace / Delete | Delete the selection, or one character (a word with Ctrl) |
| Ctrl+A | Select all |
| Ctrl+X / Ctrl+C / Ctrl+V | Cut, copy, and paste, to and from other apps too |
| Click / Shift+click | Place the caret / select up to the click |
| Drag | Select |
| Double-click | Select a word |

Pasting into a box that takes one line turns line breaks into spaces.

### Navigator sections

A project with everything open fills a long list, which leaves less room for the settings under it. **View > Navigator sections**, or **navigator sections** on Settings > UI, chooses how much of the navigator stays open:

| Choice | What stays open |
|---|---|
| Keep open | Sections stay as you leave them. This is the default. |
| One at a time | Only the section you are working on, and only the selected layer in Layers. Going to another page, by any route, closes the rest. |
| Compact | The same, and a layer's own pages are never listed: the layer's row stays lit while you switch between them with the [page tabs](#page-tabs). |

With One at a time or Compact, a click on a row opens it. Selecting a timeline clip or a Settings, Project, or Presets page closes every section. To look inside another section without leaving your page, click the arrow beside it; it stays open until you next go to another page. When you move with Up/Down, the list waits for you to pause before it opens and closes anything. If you have dragged the divider under the navigator, that height becomes the most it takes, and any room it does not need goes to the inspector.

In every mode, a closed section still shows what matters inside it. Layers shows a [problem](#when-a-layer-has-a-problem) icon when one of its layers has one, and a red **S** while a layer is soloed, which you can click to end the solo. Post-FX and Overlay show how many of their effects, or text layers, are on, such as **Post-FX: 2 on**. Layout says when its Washout Guards are off (**Layout: STACK, guards off**), and a closed layer shows how many of its [effects](#cleave-effects) are on, such as **1  Drums: 2 effects**; its Colour settings count as one.

### Back and Forward

The two arrow buttons at the right end of the inspector title step through your page history, as in a web browser. Alt+Left / Alt+Right, the mouse's back and forward buttons, and **View > Back** / **View > Forward** do the same.

### Title links

Every part of the inspector title is a link: it lights up when you point at it, and clicking it opens that page. In Layers > 1  Drums > Milkdrop Preset > Preset List, for example, **Layers** opens the top-level page, **1  Drums** the layer's own page, and **Milkdrop Preset** the page above the list. The last part is the page you are on, so clicking it keeps you there.

On a Settings, Project, or Presets page the first part opens the first page in that menu, such as Settings > General. On a timeline clip's page, the layer's name opens the layer's page.

### Page tabs

Layout, Layers, Timeline, Post-FX, Overlay, and each layer have a row of tabs at the left of the line under the inspector title, so you can move between their pages without going back to the navigator. **Main**, the first tab, is the parent's own page, with its main settings; the rest are the pages under it. When the inspector is too narrow for every tab, **Main** is left out; use the [title link](#title-links) above it instead. The tabs show on the parent's own page and on every page under it. The open page's tab is filled in the colour of the Back and Forward buttons; the others are outlined in it. Click one to open its page:

- **Layout**: **Mixer**, then **Guards** (Washout Guards) while the layout is stack, or **Regions** while it is split.
- **Layers**: one tab for each layer in the project, in the order of the Layers list, each showing the layer's number and stem (**1 Drums**, **2 Bass**, and so on). When the inspector is too narrow for them all, the tabs show just the numbers: **1**, **2**, and so on. These show on the Layers page only, which has no **Main** tab; a layer's own page shows its page tabs.
- **Layer**: **Preset** (Milkdrop Preset), **List** (Preset List) while preset switching is on, **Effects**, and **Placement**.
- **Timeline**: **Grid** (Beat / Bar Grid), **Cuts** (Clip Cuts), and **Markers** (Song Markers).
- **Post-FX**: **Mirror**, **Bloom**, **Colour**, and **Fade**.
- **Overlay**: **Main** only. A second set of tabs sits underneath, on the Overlay page and each [text layer](#text-layers)'s own page: one for each text layer by name, in the same order as the navigator, then a green **+** that adds another. They run onto as many lines as they need, and scroll once they would crowd out the settings below. A long name is cut short.

### On, solo, and lock icons

Many navigator rows carry icons on the right. The ones in boxes are controls: a coloured box means on, and a grey box means off, or unlocked for the lock.

- **On/off** (power icon) enables or bypasses that part of the show. Green means on. Turning a layer off hides it, whatever its clips say, and its clips on the timeline strip turn grey. The icon does not follow the playhead, so a layer that is on stays green in a gap between its clips. A layer cannot be turned on or off while it is locked, or while you [record a take](#recording-a-take).
- **Solo** (**S**) isolates a layer so you can judge it on its own.
- **Lock** protects settings from accidental edits. Locked settings turn red and stay fixed until you unlock them. A layer's lock also holds [its clips on the timeline](#editing-clips).
- **Preview** (an eye, Overlay only) holds every [text layer](#text-layers) on screen so you can style them without seeking. It is yellow while they are held.

Icons with no box, left of the controls, tell you something about a layer. They show only when they apply:

- **Placed** (a picture-in-picture icon) marks a [placed layer](#placement). Click it to open the layer's Placement page.
- **Held** (a yellow pause icon) shows while you [preview a preset](#previewing-presets-while-switching-is-on). Click it to resume preset switching.
- **Problem** (a red exclamation mark) shows when the layer cannot do what it is set to do, and an amber one is a notice. Click it to go to the cause. See [When a layer has a problem](#when-a-layer-has-a-problem).

The same icons, in the same order, also sit at the right of the icon line under the inspector title, so you can solo a layer from any of its pages or preview the text from any Overlay page. When the inspector is too narrow for the tabs and the icons, the placed icon is left out there. When a page, or the part it belongs to, is off or locked, its settings dim, and hovering over the icon tells you which switch is responsible. A layer's settings stay lit while its clips or another layer's solo hide it, because they still apply when it next shows.

### Undo

**Edit > Undo** (Ctrl+Z) and **Edit > Redo** (Ctrl+Y) cover timeline edits (adding, moving, trimming, splitting, deleting, and pasting clips, including several selected clips at once, a clip's preset, recorded takes, bar phase, and timeline commands such as Generate timeline), whether a layer [follows its stem](#layers-that-follow-their-stems), song marker edits (dropping, moving, deleting, setting a type or intensity, and Snap song markers), and preset list edits (adding, removing, moving, pasting, replacing, Populate list, and Clear list), and any change to a layer's preset switching setting or its [placement](#placement), and to [text layers](#text-layers): adding, duplicating, deleting, reordering, its words, its times, and where it sits (a quick run of arrow presses is one step). The menu item names the step it would undo, and you can go back up to 100 steps. A step that changes a locked layer's clips, presets, or placement, the clips or song markers of a locked timeline, or text under the Overlay lock, waits until you unlock it; one that changes several waits for them all. Ctrl+Z then tells you which to unlock. Other settings, and turning a layer on or off, are not steps: they apply as you change them, so save when you are happy, or close without saving to discard your changes.

---

## Layers

A **layer** is one Milkdrop visual driven by one stem. New projects start with one layer per stem (four, or six for a 6-stem project), and a project can hold up to eight.

Layers stack from the top of the Layers list down, so the first layer sits in front. Milkdrop renders on black, and the default blend mode, colour, lets the bright parts of each layer show through over the ones below while keeping their colours vivid where layers overlap. Every layer's blend mode and opacity are set together on Layout > [Mixer](#mixer). To place layers side by side instead, set the [Layout](#layout-stack-or-split) to split, or to put one in a box anywhere on the frame, make it a [placed layer](#placement).

Each layer has these pages in the navigator:

| Page | What it holds |
| --- | --- |
| (the layer itself) | On/off, solo, and lock, whether the layer is [on screen now](#is-a-layer-on-screen), then, below a divider line, the stem that drives the layer, its audio gain, and its mix blend. |
| Milkdrop Preset | The preset the layer renders, then whether and how the layer changes presets automatically. |
| Preset List | The presets the layer cycles through. |
| Effects | The audio-reactive effects Cleave adds on top of the preset, under a **mixer** row that shows the layer's blend mode and opacity. |
| Placement | Whether the layer fills the frame or is a placed layer, in a box on it. |

To manage layers:

- **Add** a layer with the **+** on the Layers row, **Add layer** on the Layers page, or Ctrl+L.
- **Delete** a layer with **Delete layer** on its page, or from its context menu.
- **Shake up the presets** with **Randomize presets** on the Layers page; see [Randomizing presets](#randomizing-presets).
- **Reorder** by dragging the dotted handle in front of a layer's name, or by pressing M and moving it with Up/Down.
- **Jump** to a layer with its number key, 1 to 8.
- **Change the stem** with the **driving stem** setting, under **Audio** on the layer's page. It lists the project's stems, and a layer can also follow the full mix.
- **Set the audio gain** with the **audio gain** setting under it. It sets how loud the layer's stem is when it reaches the preset: higher values draw bigger waveforms and spectrum shapes. 1.0 leaves the audio as it is. A layer starts at the project's default for the full mix or for stems (see [Settings](#settings)). Pushing gain above 1.0 can help improve preset reactivity for some audio and preset combinations, such as a quiet stem driving a preset that barely moves. Above 1.0 the preset's waveforms and shapes can grow past what it was designed for, so judge it by eye. The sound you hear is never changed. The gain fader on the Mixer's [audio controls](#audio-controls) line sets the same gain.
- **Blend in the full mix** with the **mix blend** setting under audio gain. Presets are written for a whole song, so a stem on its own can leave them short: a vocal stem has almost no bass, and when a stem drops out the preset idles. Mix blend feeds the preset a share of the full mix on top of the stem, from 0% (the stem alone, the default) to 100% (the stem plus the whole mix). A little, 10 to 30%, fills those gaps while the stem still leads. Like gain, it changes what the preset hears, never the sound you hear. A layer that follows the full mix has nothing to blend. The Mixer's [audio controls](#audio-controls) set it too, while you watch.

### Effects

The page opens with a **mixer** row, under **General**, that shows the layer's blend mode and opacity, such as `add, 60%`. Press Enter or double-click it to open Layout > [Mixer](#mixer) on this layer. When the [Layout](#layout-stack-or-split) is split, the row reads `full strength (split)` instead, unless it is a [placed layer](#placement). Under **Colour** are the layer's own colour settings, and under **Cleave effects** its Cleave Effects.

#### Layer colour

Recolours one layer and leaves the others alone, such as a green equalizer you want in pink. The colour stays as you set it for the whole song.

| Setting | What it does |
| --- | --- |
| hue | Shifts every colour in the layer round the colour wheel, from -180 to +180 degrees, while greys stay grey. A picture with several colours keeps them as far apart as they were. |
| saturation | How strong the colours are: 100% as they are, 0% black and white, up to 200% more vivid. |
| tint | One colour for the whole layer. Click the swatch to pick it, or press Enter to type a hex value. Black stays black. Choose **None** in the picker to take it off. |
| tint amount | How far the colours move toward the tint. At 100% the tint is the only colour left; lower keeps some of the preset's own. It needs a tint. |

Use hue to keep a preset's mix of colours, and tint to get one exact colour, such as an artist's or a label's. The colour belongs to the layer, not to the preset, so a layer that [switches presets](#preset-switching) shows them all in it. To recolour the finished picture, use [Post-FX](#finishing-touches-post-fx) > Colour.

#### Cleave Effects

These effects react to the audio on top of whatever the preset is already doing. Each has a depth from 0% (bypassed) upwards.

| Effect | What it does |
| --- | --- |
| Pulse | Modulates the layer's opacity with the music. |
| Flash | Fires a brief white flash on strong hits. |
| Pitch tint | Tints the layer in a colour that follows the vocal pitch. Vocals layers only. |
| Grit | Adds film grain and chromatic fringing that intensify with loudness. |

Most effects are labelled with the feature of the audio that drives them: `pulse (rms)` follows overall loudness, for example, and `pulse (sub_bass)` follows the lowest frequencies.

![Cleave Effects on a vocals layer](images/cleave-effects.png)

### Placement

Every layer starts out filling the frame. A **placed layer** sits in a box instead, such as an equalizer in a corner over a broader visual. To make one, open the layer's **Placement** page and turn **placed layer** on. The box starts in the middle of the frame at half its size, and these settings appear, **edge softness** under **General** and the rest under **Placement**:

| Setting | What it does |
| --- | --- |
| x, y | Where the middle of the box sits across and down the frame, from 0% (left or top) to 100% (right or bottom). The box can hang off an edge. |
| width, height | How much of the frame the box covers each way, from 5% to 100%. |
| edge softness | How far in from its edges the layer fades out, so it blends into what is behind it. 0% is a hard edge; 100% fades all the way from the middle. |

A placed layer has a small picture-in-picture icon left of its on/off icon in the navigator and under the inspector title, and after its name on its [Mixer](#mixer) card, so you can tell it from the layers that fill the frame or share a split. Hover it to see how the layer is drawn, or click it to open its Placement page.

#### Drag it on the preview

While any page of a placed layer is open, the preview shows an outline around its box, with a handle at each corner and side.

![A placed equalizer with its handles on the preview](images/placement-handles.png)

| Do this | To |
| --- | --- |
| Drag inside the box | Move it. |
| Drag a corner | Resize it, keeping its shape. |
| Drag a side | Stretch it that way only. |
| Hold Alt while dragging | Place it freely, without snapping. |
| Press Esc while dragging | Put it back where it was. |
| Arrow keys, with the preview focused | Nudge the box. Hold Shift to go further. |

The box snaps to the frame's edges and centre lines, to a margin just inside the edges, and to the edges of other placed layers and any [text](#text-layers) that is on. A yellow line shows what it has caught on. One drag is one step for [Undo](#undo).

Only the layer you have selected shows its outline, so pick another layer in the navigator to work on that one. A locked layer shows a plain outline with no handles. The outline and handles never appear in a render, a grabbed still, or Play full screen.

#### Placement grid

To put the box in a common spot, click the grid button (nine squares) at the right of the **Placement** heading on the layer's Placement page. It opens a small picture of the frame split into nine squares, with the box outlined on it. Point at a square to see on the preview where the box would go, and click to move it there: a corner, the middle of an edge, or the centre. The box keeps its size and sits just inside the frame's edges. **Full frame** makes the box fill the frame.

The grid stays open so you can try several spots: click outside it, click the button again, or press Esc to close it. Hold the mouse button and slide across the squares to move the box as you go, as one step for [Undo](#undo). The arrow keys and Enter work too, and Space, Ctrl+Z, and Ctrl+S still play, undo, and save while it is open. Squares are greyed out where the box already fills the frame and has no room to move. You can also open the grid with **Position on frame** in the right-click menu of the layer's Placement row in the navigator.

Turning **placed layer** off fills the frame again and remembers the box for next time.

In a stack [Layout](#layout-stack-or-split), a placed layer keeps its position in the Layers list, so move it to the top if it should sit in front of everything. Its picture is still see-through where it is black: set its blend mode to **solid** on the [Mixer](#mixer) to cover what is behind it, which keeps an equalizer readable over a bright background. Its beat flash stays inside the box.

The preset renders at the size of its box, so a small layer costs little to draw. Many presets draw lines and dots at a fixed pixel size, though, and can look brighter and fuller in a small box than they do full frame, more so in a small preview. Set **View > Preview quality** to **Output** to see what the render will look like. A preset starts its picture again when its box changes size: while you drag, the picture stretches to fit, and it blinks briefly when you let go.

Under a split Layout, a placed layer leaves the split. The other layers divide the whole frame between them, and placed layers always sit over them, the first in the Layers list in front. Each keeps its own blend mode, opacity, and clip fades, as in stack. Turn **placed layer** on or off while the song plays and the regions wipe to close up or make room. If every layer showing is a placed layer, the background is black.

[Generate timeline](#generate-a-whole-timeline) leaves placed layers out, and the [visual limiter](#washout-guards) never dims them, so a bright background cannot fade your equalizer. Post-FX covers the whole frame, placed layers included, so Mirror reflects them too. The preset browser and preset curation mode always show a preset full frame.

---

## Choosing presets

A **preset** is a single Milkdrop visual. Cleave can draw on thousands of them, organised in folders.

On a layer's **Milkdrop Preset** page:

- **preset directory** is the folder the layer browses. Left/Right steps to the neighbouring folder, Enter (or the down arrow) opens the first subfolder, and Backspace (or the up arrow) goes up a level. Click any folder in the path to go straight back to it. In a folder with no subfolders, Enter or a double-click opens the [preset browser](#browsing-presets) instead.
- **preset** is the preset currently rendering. Left/Right steps through the folder, and PgUp/PgDn jumps further. Enter or a double-click opens the [preset browser](#browsing-presets).

Under **Switching**, the same page holds the layer's [preset switching](#preset-switching) settings.

Many preset packs keep their presets in subfolders. When the folder you are in has none of its own, the **preset** row says how many subfolders are below and how many presets they hold: press Enter (or the down arrow) on **preset directory** to open the first one. Hover over either row, or the arrows, for a reminder of what they do.

At the top level of the preset folders, Left/Right also reaches your collections: **Favourites** and **Blacklisted**. Favourites is a folder holding **All favourites** (every favourite) and one folder per favourite tag. Like a pack folder that only holds folders, it plays nothing itself: the down arrow goes from Favourites into All favourites, Left/Right then moves through All favourites and the tags, and the up arrow goes back to Favourites. To go straight to a collection or a tag, right-click the preset directory row and choose **Jump to directory**. The same menu has **Screen presets in this folder**. See [Curating your presets](#curating-your-presets).

### Browsing presets

The preset browser shows every folder and preset at once, so you can see what a pack holds and find a preset by name. Open it with Enter or a double-click on a layer's **preset** row (or on **preset directory** when its folder has no subfolders), or right-click the preset or preset directory row and choose **Browse presets**. It takes over the navigator and inspector column while it is open, so the preview stays in view. The title names the layer you are choosing for, with a square in the layer's timeline colour, and the layer's row lights up on the timeline strip.

![The preset browser showing a folder's subfolders](images/preset-browser.png)

The list starts in the layer's folder, with the current preset selected. It shows `..` (the folder above; double-click it or press Enter to go there), then the subfolders with how many presets each holds, then the presets with their curation markers. At the top level your collections (Favourites and Blacklisted) come first. Favourites holds All favourites, then one folder per tag, each with how many presets it holds; its filter searches every favourite. In preset curation mode, Blacklisted is a folder too, sorted by why each preset was blacklisted (see [Screening presets for problems](#screening-presets-for-problems)). The path along the top shows where you are; click the up arrow beside it to go to the folder above, or click a part of the path to jump back to it. A large folder or a search across the whole library can take a moment to read; a spinner shows over the list until it is ready. When the column is too narrow for the whole path, the folders nearest the top fold into `...`, which takes you up to the nearest of them.

Click a row to select it, or double-click a folder to open it. Moving to a preset plays it on the layer straight away, so you can step through a folder and watch each one. This works while the song is paused too: the preview shows each preset as it would look at the paused position. Nothing changes until you keep a preset. The bar under the list shows where you stand:

- **Current** is what the layer has now. That preset is also marked **current** in the list. While preset switching is running it reads *preset list, switching*.
- **Trying** is the preset you are looking at, marked *not kept yet*. It stays there while you look through other folders.
- The button on the left keeps the preset you are trying, and says what that does: **Use on Layer 3**, **Replace list preset 4** when you are replacing a preset list entry, **Use on this clip** when you opened the browser from a timeline clip, or **Preview on Layer 3** when the layer is switching through its preset list (see [Previewing presets while switching is on](#previewing-presets-while-switching-is-on)).
- **Cancel** puts back the preset and folder you started with, and sets preset switching going again if it was running. It reads **Close** while there is nothing to put back.

To see a preset without the other layers over it, click **Solo** at the right of the layer's line in the bar, or press S; do it again to go back to the mix. The layer keeps its own opacity and effects, and the full mix keeps playing. The browser always opens showing the mix, and closing it ends the solo, however you close it. Your own [solo](#on-solo-and-lock-icons) settings are left as they were. In preset curation mode there is no solo button, since only one layer shows anyway.

Enter or a double-click on a preset keeps it too, and the layer then browses that preset's folder. Esc and the Back button at the right of the browser's title bar do the same as **Cancel**. Choosing a page from the menu bar, or going Back or Forward, also closes the browser, as Esc does, and shows that page.

#### Browsing without a layer

Opened from a count on **Presets > Library**, or from **Presets > Manage preset tags**, the browser is titled **Browse library** and belongs to no layer. Each preset you move to plays on its own over the full mix, at full opacity and without effects, split, or Post-FX, so you judge the preset and not your settings. Nothing in the project changes while you look, and closing the browser brings your mix back.

When you find one you like, click **Use on layer...**, press Enter, or double-click the preset, and pick a layer from the list, which shows the preset each layer has now. Locked layers are left out. The browser closes and the inspector opens on the layer's **preset** row. On a layer that is switching through its preset list, the preset is added to the end of the list instead, and the inspector opens on its entry there; it plays as a [preview](#previewing-presets-while-switching-is-on) until you resume switching. **Cancel** goes back to the browser.

#### Searching and keys

To search, click the **Filter** line under the path, or press Up from the top of the list and then Enter. The list follows as you type. Press Enter or the down arrow (or click the list) to keep the results and go back to the list, or Esc to put back the filter you had before. The filter searches every preset in the folder you are in and all the folders under it, matching the folder names as well as the preset name, so `geiss tunnel` finds Geiss presets with "tunnel" in their name. At the top level it searches the whole library. Blacklisted presets stay hidden. Esc in the list clears the filter.

| Key | In the browser |
| --- | --- |
| Up/Down, PgUp/PgDn, Home/End | Move through the list, playing each preset you land on; Up from the top row reaches the filter |
| Enter | Open a folder, use the selected preset, or edit the filter |
| Right / Left | Open a folder / go to the folder above |
| Backspace, Alt+Up | Go to the folder above |
| S | Show the layer on its own, or in the mix again |
| Esc | Clear the filter, or close and go back to the starting preset |

Right-click a preset in the browser to favourite it, tag it, or blacklist it. Right-click a folder, **Favourites**, or a tag to screen the presets in it ([Screening presets for problems](#screening-presets-for-problems)). While you are not typing in the filter, Space still plays and pauses, H shows or hides help, and shortcuts such as Ctrl+S still work. While you are typing, Ctrl+X, Ctrl+C, Ctrl+V, and Ctrl+A cut, copy, paste, and select text in the filter ([Editing text](#editing-text)) rather than acting on presets.

### Preset switching

A layer can move through presets on its own. Two settings work together here: the [timeline](#the-timeline) decides **when** a layer is on screen, and preset switching decides **which preset** it shows. On the **Milkdrop Preset** page, **preset switching**, under **Switching**, sets when the layer moves on to another preset:

| Preset switching | What happens |
| --- | --- |
| never | The layer keeps its own preset. |
| timer | The next preset in the list starts after a fixed number of seconds (**preset duration**), blending in over **soft cut length**; at 0s it cuts straight to it. |
| projectM | projectM plays the list on its own schedule, including hard cuts on strong beats. It is live: each play and each render can switch at different moments, so the editor will not match a render exactly. Moving the playhead leaves the playing preset as it is. Use timer or timeline clip when the order and timing must be the same every time. |
| timeline clip | Every timeline clip on the layer holds its own preset. A clip that touches the one before it and has a soft cut in blends into its preset over **soft cut length**; any other clip cuts straight to it. On a layer that [follows its stem](#layers-that-follow-their-stems), each clip the stem makes plays the next preset in the list. See [Presets on clips](#presets-on-clips). |

The timeline strip shows each layer's presets on its clips, whichever setting you choose. See [Presets on clips](#presets-on-clips).

The rows under it control how long each preset plays and how it transitions into the next; the help column describes each setting.

Switching always starts at the first preset in the list when the song starts, in the editor and in renders. On the Preset List page, the entry scheduled for the current point in the song is highlighted.

The layer's **preset** row is the layer's own preset while switching is off. Once switching is on, the list decides what plays, and the preset you chose with switching off is kept: browsing only previews (see below) and does not change what the project saves. Turning switching off again brings that preset back, in the favourite tag you were browsing if the preset has that tag, or else in its own folder. While the list is empty there is nothing to switch to, so the layer plays the preset you choose, and the project saves it.

### Previewing presets while switching is on

Picking a preset yourself while switching is on, in the preset browser or by clicking a preset list entry (or pressing Enter on it), starts a **preview**: the layer shows that preset and switching waits. Click other entries to preview them in turn. While you preview:

- the preset row's label reads **previewing**;
- a yellow pause icon shows on the layer's row in the navigator and in the icon line under the title of each of the layer's pages;
- the preset list keeps highlighting the entry scheduled for this point in the song, not the one you are looking at.

Editing the list or the preset switching settings keeps the preview on screen. To end it, click the pause icon, click the highlighted (scheduled) entry in the preset list, or use **Resume switching** on the Milkdrop Preset page. The layer jumps straight to the entry it would be showing had you never previewed, the preset directory row goes back to the folder it showed before you started browsing (unless you used Populate list during the preview, which keeps the folder it picked from), and a notification confirms that switching has resumed. If you had a list entry selected, the selection moves to the scheduled entry, so you can see where switching picked up:

- **timer and timeline clip:** the entry for the current song position, so your clips play their chosen presets.
- **projectM:** the entry that was playing when the preview started, since projectM's own timing can't be worked out ahead of time.

### The preset list

The **Preset List** page holds the presets the layer cycles through, in order. It sits under Milkdrop Preset in the navigator and appears whenever preset switching is not never. On a layer whose presets change on each clip, the list is the clips' presets in clip order, each showing the time its clip starts, then any **spare** presets that no clip holds (see [Presets on clips](#presets-on-clips)). On a timer, each entry shows when it first plays, or **not shown** when its time always falls where the layer is off or after the song ends.

A new project starts with each layer's list already filled: enough presets to last the song at the layer's preset duration, shuffled from the layer's preset folder. It leaves out your blacklisted presets, and also a list of presets that come with Cleave already known to be broken, so a new project avoids them even before you screen your presets. The lists are a starting point, so Screening as you go does not check them: creating a project never stops to screen presets. Every layer of a new project starts on the Milkdrop Original folder, which the Welcome to Cleave step always downloads.

The page opens on the layer's preset directory row, under **General**, the same row as on the Milkdrop Preset page: it shows the folder (or collection) **Populate list** fills the list from, and works the same way: its arrows and clickable folders change folder, and Enter or a double-click (in a folder with no subfolders) or right-click > **Browse presets** opens the preset browser.

Below the directory, **preset switching** shows how the layer changes presets: **timer** or **projectM**, each with its preset duration (for example **timer (43s)**), or **timeline clip**. Press Enter on it, or double-click it, to open the Milkdrop Preset page on the preset switching row. The list itself is under **Presets**.

- The **+** button on the Milkdrop Preset page's preset row, just left of its arrows (or P from any of the layer's rows), appends the preset you are looking at. The page's **List** tab, under its title, opens the Preset List page.
- **Populate list**, the button under the preset switching row, just above the list, rebuilds the whole list. Under **pick from**, choose **shuffled (current directory)** or **in order (current directory)** to fill it from the layer's preset folder. On a layer whose presets change on each clip, Populate list gives every clip a new preset.
- **Click** an entry, or press **Enter** on it, to preview it; click the layer's pause icon, or **Resume switching**, to return to the schedule. A double-click opens the preset browser to replace the entry instead. The highlighted entry is the one scheduled for this point in the song, and, while you preview another preset, the one switching goes back to. Enter on it does not preview it, since it is already playing; during a preview it resumes switching.
- **Drag** an entry's handle, or press M, to reorder it, and press **Delete** to remove it, once you confirm (Ctrl+Z puts it back).
- **Clear list**, in the right-click menu of any entry or of the page itself, empties the whole list after asking you to confirm (Ctrl+Z puts it back).

All of these are also in the entry's context menu.

#### Copying, pasting, and replacing presets

Right-click an entry to rework the list without starting over:

| Item | What it does |
| --- | --- |
| Audition (Enter) | Preview the entry, as a click does. |
| Cut (Ctrl+X) / Copy (Ctrl+C) | Take the preset, to paste into this list or another layer's. Cut also removes the entry. |
| Duplicate (Ctrl+D) | Add a second copy of the entry right after it. |
| Paste > Over this entry (Ctrl+V) | Put the copied preset in place of this entry. |
| Paste > Before this entry / After this entry (Ctrl+Shift+V) | Insert the copied preset next to this entry. |
| Replace with (or double-click the entry) | Open the preset browser in this entry's folder. The layer previews presets as you move through them; Enter (or a double-click) puts the one you pick in the entry's place and keeps it playing as a preview, and Esc leaves the list as it was. |
| Current preset > Replace this entry / Insert after this entry / Add to end of list | Use the preset the layer is showing now. |
| Screen presets in this list | Screen every preset in the list for problems. See [Screening presets for problems](#screening-presets-for-problems). |
| Move up / Move down / Remove from list (Delete) | Reorder or remove the entry. Removing asks first. |

The menu ends with the curation items, Favourite, Tags, and Blacklist, which act on the entry's preset (see [Curating your presets](#curating-your-presets)).

To paste into an empty list, or at the end of any list, right-click the Preset List page away from its entries: that menu has **Paste** (to the end of the list), **Add current preset**, **Populate list**, **Clear list**, and **Screen presets in this list**.

The same commands are in the **Edit** menu, acting on the highlighted entry. You can also copy the preset on the Milkdrop Preset page's preset row, or a preset in the preset browser (right-click it). Paste on the preset row plays the copied preset as a preview without touching the list. Copy and paste work between layers and between projects: a pasted preset is copied into the project, like any other list preset.

Cleave keeps a copy of every preset in the list inside the project, so the project plays the same on another computer or after the original pack changes. The list still shows each preset under its own name, and previewing an entry takes the preset rows to the folder it came from, so the arrows and the preset browser carry on from there. If that file has since been moved, deleted, or edited, the preview shows the project's own copy instead, in the project's presets folder.

![Right-click menu on a preset list entry](images/preset-list-menu.png)

### Randomizing presets

When you want a fresh starting point, or just to see what turns up, **Randomize presets** gives layers a random preset folder, random presets, or both, in one go. Open it with the **Randomize presets** button on the Layers page; every layer starts ticked.

The dialog has two groups: **Layers**, for which layers to change, then **Options**, for what each one gets.

![The Randomize presets dialog](images/randomize-presets.png)

| Setting | What it does |
| --- | --- |
| **Layers** | A tickbox for each layer. Tick the ones to randomize. A locked layer shows **locked** and is left as it is. |
| **randomize** | **directory and presets**, **directory only** (each layer keeps its presets, and its folder changes for browsing and for Populate list), or **presets only** (each layer keeps its folder). |
| **directory from** | **anywhere in the library**, **inside each layer's current directory** (a folder below the one it uses now), or **my favourites** (All favourites or one of your tags, offered once you have a favourite). |
| **same directory for every layer** | Gives every ticked layer the same folder, for a matching look. |

What a layer gets depends on its [preset switching](#preset-switching). A layer set to never gets a new preset. One set to timer or projectM gets a new list, as long as Populate list would make it. One set to timeline clip gets a new preset on every clip, and its clips stay where they are. A layer set to never keeps its folder under directory only, since its preset is what sets the folder. Under the settings, the dialog lists each ticked layer with what it will get, and updates as you change them.

No two layers get the same preset while the folder has others to choose from, and screening as you go checks the new presets as it does for Populate list (see [Screening presets for problems](#screening-presets-for-problems)). A layer you were previewing goes back to switching. Ctrl+Z puts every layer's folder, preset, and list back in one step.

### When a layer has a problem

A red exclamation mark on a layer's navigator row, and in the icon line under the title of each of its pages, means the layer cannot do what you have set it to do. Hover over it to see the problem, and click it to go to the page where you fix it, with the row to fix (such as the first bad preset list entry) selected. It shows when:

| Problem | Fix |
| --- | --- |
| Preset switching is on, but the preset list is empty. | Add presets to the list, or use Populate list. |
| Some or all of the presets in the list can't load. | Replace or remove the entries marked in the list. |
| Presets change on each clip, but the layer has no clips. | Give the layer clips with Generate timeline, or add some to its row. If it follows its stem, raise **sensitivity** on the Timeline page or pick another stem. Or choose another preset switching setting. |
| Presets change on each clip, but some of the layer's own clips have no preset. | Add presets to the list, use Populate list on the Preset List page, or choose a preset for each clip. |
| The layer's preset folder is not found (moved, renamed, or left out of a restored project), whether or not switching is on. | Put the folder back, or choose another preset. |
| Switching is off, and the layer's preset file is not found, or failed to load. | Put the file back, or choose another preset. |
| The layer's stem is silent in this song (for example, vocals on an instrumental). | Pick another stem on the layer's page. |

An amber mark in the same place is a notice: the layer works, but there is something to know.

| Notice | What to do |
| --- | --- |
| Presets change on each clip, and the list has presets that no clip holds. | Add clips for them, or remove them from the list. On a layer that follows its stem, the stem comes in fewer times than there are presets, so you can also leave them for when that changes. |
| The favourite tag the layer browses is not in your library. The layer keeps playing. | Choose another folder, or add a tag with that name. |

#### More than one problem

When a layer has more than one problem, hovering over the mark says Multiple problems instead of naming them. A click still goes to the first one. To see them all, right-click the mark, or the layer's navigator row: **View all problems** at the top of the menu lists every problem. Choose one to go to the page and row where you fix it.

#### Marks on preset rows

A preset that fails to load shows black on its layer, and a message names it and says why, such as *Failed to load x.milk: Could not compile per-frame code*. A preset file that is missing (moved, renamed, or left out of a restored project) or that failed to load shows the same red warning sign as the layer, just left of its position number (such as 4/15), on the preset row and on its preset list entry. Hover over the sign to see why. When the layer's whole preset folder is missing, the sign shows on the preset directory row instead, and the folders in its path that are not found show in red, there and in the preset browser's path. Cleave looks for missing files and folders when a project opens; a file that disappears while you work is marked once a layer tries to load it. A bad entry in the preset list also lights the layer's icon, since switching skips it. Playing a missing entry keeps its name on the preset row with the mark, so you can see which file is gone.

### Preset markers

Markers after a preset's name show its curation status, on the preset rows and in the preset browser. Hover over one for a reminder; on a favourite, the `[F]` reminder also lists its tags, and on a preset screening blacklisted, the `[B]` reminder says why.

| Marker | Meaning |
| --- | --- |
| `[F]` | Favourite. |
| `[B]` | Blacklisted. On a preset screening blacklisted, the reminder says why, such as *load error (parse error)*. |
| `[L]` | In this layer's preset list. |

---

## Curating your presets

Preset packs run to thousands of presets of very mixed quality. **Preset curation mode** is built for working through them quickly and marking the keepers. Choose **Presets > Preset curation mode** to enter it. It switches straight away, unless you have unsaved changes, when Cleave asks whether to save them first.

![Preset curation mode](images/preset-curation.png)

Curation mode reduces the editor to a single layer playing the full song, so each preset is judged on its own. Step through with Left/Right and mark presets as you go:

| Key | What it does |
| --- | --- |
| F | Toggle favourite. |
| B | Toggle blacklist. Blacklisted presets are excluded from browsing preset folders, and from Populate and random picks, even when they are also favourites. A layer set to browse Blacklisted still picks from there. Taking a preset that screening blacklisted off the blacklist also tells screening to leave it alone from now on. |
| T | Choose the preset's tags: tick or untick them, then Confirm. |

The same actions are in the preset's context menu.

Curation never moves, copies, or deletes preset files, and your marks survive renaming or moving a preset. To return to your project, click **Back to editor** under the layer list in the navigator, or choose **Presets > Preset curation mode** again.

### Tagging favourites

Tags sort your favourites into groups of your own, such as `a-tier`, `b-tier`, or `lots-of-black`. A preset can have as many tags as you like, so one tag can say how good a preset is while another says what it looks like.

- **Tag a preset:** right-click it and choose **Tags**, or press T. A dialog lists every tag with a tickbox, ticked for the tags the preset already has. Click a tag, or highlight it and press Space or Enter, to tick or untick it, then choose **Confirm**. Nothing changes until you confirm; **Cancel** or Esc leaves the preset's tags as they were. The list scrolls when you have more tags than fit. **New tag** asks for a name, then brings you back to the list with the new tag ticked and your other ticks kept.
- **Tags are for favourites:** tagging a preset also makes it a favourite. Unfavouriting a preset (F) also takes off its tags, and the message says how many.
- **Browse a tag:** in the preset browser, open **Favourites** to see **All favourites** and one folder per tag. Open a tag to see just its presets. A layer can play All favourites or a tag the same way it plays a folder, and **Populate list** fills the list from it. **Jump to directory** on the preset directory row lists them too. The project saves the tag, so the layer is still in it when you reopen the project, with any presets you have tagged since.
- **Tags and projects:** tags belong to your library, not to a project. If you delete or rename a tag that another saved project uses, or open the project on a computer without that tag, the layer keeps its preset and its preset list, and its preset directory row says the tag was not found. Choose another folder, or add a tag with that name.
- **Names:** a tag name can be up to 40 characters, cannot contain `/` or `\`, and must differ from your other tags by more than capital letters.

**Managing tags.** Inside **Favourites** in the preset browser, right-click a tag folder to **Rename** or **Delete** it, or highlight it and press F2 (rename) or Delete. The **New tag** row at the end of the Favourites list, or a right-click anywhere in Favourites, adds a tag. To see every tag in one place, choose **Presets > Manage preset tags**: it lists your tags, each with how many presets it holds in brackets and three buttons on its right. The pencil renames the tag and the bin deletes it (after you confirm); either way you come back to the list. The arrow closes the list and opens the preset browser in that tag, [with no layer chosen](#browsing-without-a-layer). **New tag** at the bottom adds one, and **Close** shuts the list. From the keyboard, Up and Down move between tags, Left and Right pick a button, and Enter presses it; F2 renames the highlighted tag and Delete deletes it.

- **Rename** keeps the tag on its presets, and a layer playing the tag stays on it. A new name can differ from the old one only in capital letters.
- **Delete** asks first. The tag comes off its presets, which stay favourites, and a layer playing the tag moves to All favourites. Restoring a curation backup brings a deleted tag back.

### Cleave's own presets

The Cleave Presets pack holds 47 equalizers, scopes, and borders, in the **cleave-presets** folder of your preset library. They come in four folders.

**Spectrum and Meters** has clear readouts. They suit a [placed layer](#placement) in a corner, or a layer over something else:

- **Analyzer Curve:** a smooth, filled curve like a studio analyzer, with a thin peak line above it.
- **Analyzer Curve Thick:** Analyzer Curve with a line three times as thick, easier to read when small.
- **Bubble Bands:** 24 glowing bubbles, bass to treble, that swell and rise with their band.
- **Dot Matrix:** 64 columns of round lights, a rainbow from bass to treble, growing up and down from the middle.
- **LED Bars:** a 32-band equalizer, green to red, with peaks that hang and fall.
- **LED Bars 16:** LED Bars with 16 wide bars, for a small box or a chunky look.
- **LED Bars 64:** LED Bars with 64 narrow bars, for more detail.
- **LED Bars Ember:** LED Bars in deep red, orange, and pale gold.
- **LED Bars Ice:** LED Bars in deep blue, cyan, and white.
- **Logo Bars:** the Cleave logo brought to life. Bars in its six colours are mirrored around a white waveform, and the two halves split apart on bass hits.
- **Logo Bars Full:** Logo Bars without the waveform, so solid bars grow from the centre to the top and bottom.
- **Mirror Floor:** 64 thin rainbow bars on a glossy floor that reflects them.
- **Mirror Floor 24:** Mirror Floor with 24 wide bars.
- **Radial Spectrum:** the LED Bars bands around a circle, with the bass at the bottom.
- **Radial Spectrum 64:** Radial Spectrum with twice as many bars.
- **Stereo Bars:** left and right channels growing out from the centre, with the bass at the bottom.
- **Stereo Bars 16:** Stereo Bars with 16 thick bars a side.
- **VU Meters:** two needle meters, left and right, with a lamp that lights in the red. The meter faces stay lit in silence.
- **Waterfall:** a scrolling history of the sound, bass on the left and treble on the right.

**Scopes** has presets drawn from the waveform:

- **Lightning Scope:** a crackling electric arc that branches and flares on kicks.
- **Oscilloscope:** the waveform as a glowing green trace.
- **Oscilloscope Thick:** Oscilloscope with a much thicker trace.
- **Radial Scope:** the waveform around a circle, sending coloured echoes outward.
- **Radial Scope Thick:** Radial Scope with a much thicker trace and echoes.
- **Silk Ribbons:** four coloured strands that drift across the frame and leave soft trails.
- **Three Band Scope:** treble, mid, and bass as three separate traces.
- **Three Band Scope Thick:** Three Band Scope with much thicker traces.
- **Vectorscope:** left against right, so wide stereo spreads out. A mono sound draws loops.

**Borders** has decorative frames for the whole picture or for one layer. The middle stays empty, and they stay lit in silence. See [Adding a border](#adding-a-border).

- **Bar Border** (medium): a rainbow equalizer around the frame, its bars growing inward, with the bass at the bottom and the treble at the top.
- **Border Scope** (thin): a thin white line along all four edges, with the waveform running around just inside it.
- **Border Scope Thick** (medium): Border Scope with bolder lines and a waveform that swings further.
- **Comet Border** (thin): four comets chase around a fine rainbow line, faster on kicks.
- **Flame Border** (thick): fire that licks inward from every edge and climbs with the level.
- **Gilded Border** (medium): gold art deco lines with stepped corners, a light that sweeps across them, and small sparkles.
- **Marquee Border** (medium): theatre bulbs that chase around the frame and all flash on kicks.
- **Neon Border** (medium): a pink and a blue neon tube with rounded corners, glowing brighter on kicks.
- **Silk Border** (thick): six flowing threads of coloured light that sway wider as the music gets louder.
- **Stained Glass Border** (thick): jewel-coloured panes in a gold frame that light up one by one.
- **Stardust Border** (thick, soft): twinkling stars that drift along the edges and thin out toward the middle.

**Scenes** has pictures driven by the spectrum, made to carry the whole frame:

- **Aurora:** curtains of green and violet light that climb with the bands, bass on the left.
- **City Blocks:** a block of lit towers, one for each band, with the bass at the back.
- **Ink Spectrum:** plumes of coloured ink that rise from the bottom and curl.
- **Mandala:** the spectrum folded into turning petals that send echoes outward.
- **Neon Terrain:** a wireframe landscape that rolls toward you under a setting sun. A sound takes about three seconds to travel from the horizon to the front.
- **Pulse Rings:** a glowing ring that spreads from the centre on each kick, each in a new colour. Dark in silence.
- **Ridgeline:** white lines stacked into a mountain range, newest at the front.
- **Spectrum Tunnel:** a flight through the last few seconds of the spectrum.

They adjust to loud and quiet stems, and work on one stem or the full mix. Most have a black background, so a blend mode such as screen lets the layers below show through. To have one in another colour, use the layer's [Colour settings](#layer-colour).

Cleave downloads the pack on first start. [Importing Cleave's favourites](#importing-cleaves-favourites) tags them `utility`, and they come first when you browse that tag. They are there for you to place yourself: **Generate timeline** and the splash leave out every preset tagged `utility`, your own included. Take the tag off a preset to let them pick it.

#### Adding a border

To put a moving border around the whole picture, whatever the [Layout](#layout-stack-or-split):

1. Give a layer a preset from the **Borders** folder, and set [preset switching](#preset-switching) to **never**.
2. On the layer's **Placement** page, turn **placed layer** on. Click the grid button and choose **Full frame**.
3. Move the layer to the top of the Layers list, so nothing covers it. Any blend mode but **solid** keeps the picture showing through the middle.

To frame another placed layer instead, drag the border's box until it snaps to that layer's edges. Keep **edge softness** at 0%, or the border fades out. To change a border's colours, use **hue** or **tint** in the layer's [Colour settings](#layer-colour). Border Scope is white, so only tint colours it.

### Importing Cleave's favourites

You don't have to start from nothing: Cleave comes with a list of its author's favourite presets, and videos made from favourites tend to look much better than ones made from the whole library. Choose **Presets > Import Cleave favourites**, or the same button on the **Presets > Library** page. The dialog says how many favourites it would add. Choose **Import** to go ahead.

- **Your choices come first.** Your own favourites, tags, and blacklist stay as they are, and a preset you have blacklisted is left out. Cleave saves your preset curation to the `backups` folder first.
- **Import tags too** (on to start with) also brings in the author's tags, such as `a-tier`, `lots-of-black`, `novelty` (faces and other one-off scenes), and `utility` (spectrum displays, scopes, and other useful presets, including [Cleave's own](#cleaves-own-presets)). A tag you already have by the same name is shared, so untick this to keep your own tags to yourself.
- **Presets you don't have yet:** the list draws on [Cleave Presets](#cleaves-own-presets), Milkdrop Original, Cream of the Crop, and projectM Classic. Favourites from a pack you have not downloaded show up once you download it.

Later versions of Cleave may come with more. A message in the editor tells you once when there are new ones, and importing again adds only those. Any you have since unfavourited stay off, unless you [reset your favourites](#starting-your-favourites-over).

### Starting your favourites over

To clear your favourites in one go, or only the ones with certain tags, choose **Reset favourites** under your tags on the **Presets > Library** page, beside Import Cleave favourites. The dialog lists each of your tags with how many presets it holds; set each to **Include** to reset it or **Exclude** to leave it alone:

| List | What resetting it does |
|------|------------------------|
| Each tag | Deletes the tag and takes its presets out of your favourites. |
| Cleave's favourites | Takes the presets on the list you imported from Cleave out of your favourites, including any that were already yours before you imported it. Listed only once you have imported. |
| No tags | Takes your own favourites that have no tag out of your favourites. |
| Presets also excluded | What happens to a preset that is in something you include and something you exclude, such as one with two tags. **Keep** (the default) leaves it a favourite with the tags you excluded. **Clear** takes it out of your favourites too. |

Everything starts on Include, so Reset clears the lot unless you exclude something. The yellow lines under the settings say how many favourites and tags would go, and how many presets are kept because you also excluded them. With a lot of tags the list scrolls. The dialog starts on **Cancel** and remembers your choices until you close Cleave. Your blacklist and screening results stay as they are.

To take out only the favourites you imported, include **Cleave's favourites**, exclude the rest, and set **Presets also excluded** to **Clear**.

Layers keep the preset they are playing, and one browsing a tag that is deleted moves to **All favourites**. A layer browsing favourites has no new presets to pick from until you favourite some more. **Import Cleave favourites** offers the ones you cleared again; once you have cleared every favourite it offers its whole list, including any you had unfavourited.

Before anything changes, Cleave saves your whole preset curation to the `backups` folder, and the message afterwards names the file. To get your favourites and tags back, choose it in **Restore preset curation** (see [Backing up your curation](#backing-up-your-curation)).

`cleave reset-favourites` does the same from the command line; close the editor first.

| Command | What it does |
|---------|--------------|
| `cleave reset-favourites` | Resets every tag, Cleave's favourites, and your untagged ones. |
| `cleave reset-favourites --tag dark` | Resets only that tag. Repeat `--tag` for more, and add `--untagged` for your own favourites with no tag. |
| `cleave reset-favourites --cleave --shared` | Clears the favourites you imported from Cleave, tagged or not, and keeps the rest. |
| `cleave reset-favourites --tag dark --shared` | Also clears its presets that are in another tag, or Cleave's favourites, that you are keeping. |
| `cleave reset-favourites --dry-run` | Says how many favourites and tags would go without changing anything. |

### Screening presets for problems

Some presets in big packs are simply broken: they fail to load, crash or hang projectM, load with some of their code broken, show nothing at all, wash out to a white screen, or sit on a pale, featureless picture. Cleave can find them for you and blacklist them, so Populate list, Generate timeline, and a new project's first fill never pick them. Generate timeline and a new project's first fill also skip a list of broken and poor presets that comes with Cleave, even before you screen or import anything, unless you took the preset off a screening blacklist yourself.

Choose **Presets > Screening > Screen presets**. The dialog asks which presets to screen, under **Scope**, and which tests to run, under **Error screening** and **Visual screening**, then estimates how long it will take:

![The Screen presets dialog](images/screen-presets.png)

| Option | What it does |
| --- | --- |
| Presets | **All presets** screens your whole library. The other choices add a field under this one to pick which: **Layers** screens the folder a layer is browsing (and the folders inside it) plus its preset list, for **All layers** or one layer. **Pack** screens one preset pack, a folder at the top of your presets folder. **Favourites** screens **All favourites** or the favourites with one tag. The dialog remembers both choices until you close Cleave. |
| Re-screen presets screened before | Screens presets again even when they already have a result, for example after updating Cleave. Off by default. |
| **Error screening** | Tests that read each preset without playing it, so they are quick. |
| Load errors | Presets that cannot be loaded: a parse error, an unreadable file, or one that crashes projectM or is still loading after 15 seconds. These are rare, and a preset that fails to load shows nothing. Recommended: on. |
| Shader errors | Presets whose warp or composite shader (the part that moves and colours the picture) is broken, so projectM draws that part with a plain shader instead. About half still look fine, but many run away into a white or washed-out picture. Recommended: on. |
| Missing textures | Presets that ask for a texture image that is not in your texture folders. Most still look fine, but not as their author meant: bright spots often show where a texture would be. Adding a texture folder that holds the image fixes the preset; after you change your texture folders, these presets are screened again. Whiteout and Faded still find the ones that stay washed out, so this test mostly blacklists presets worth keeping. Recommended: off. |
| Compile errors | Presets that load, but with part of their code broken, so projectM plays them without it: the code that runs when the preset starts, on every frame, or on every pixel. A preset whose only broken part is one custom wave or shape is kept. Many still look fine, but not as their author meant, so this test blacklists a lot of presets worth keeping. Hover over a blacklisted preset's `[B]` marker to see which part failed. Recommended: off. |
| **Visual screening** | Tests that play each preset off screen with test music and judge the picture, so they are slower. A few of the presets they find still look fine, but the vast majority are not worth using. Recommended: all on. A preset that fails to load here counts as a load error, even when Load errors is off. |
| Too dark | Presets that show nothing: they stay black, or are too dim to read. A thin bright line on black, which is often just what you want on a layer above others, is kept. Each preset plays about 4 to 10 seconds. |
| Whiteout | Presets that wash out to white and stay there for 5 seconds or more. A preset that flashes white on beats and recovers is kept. Each preset plays about 10 to 15 seconds, so this is the slowest test. |
| Faded | Presets that stay pale, dull, or a plain field of colour, with little to see: a near-white field with thin grey lines, or one plain colour. Fine lines do not count as detail, but real shapes do. A preset that turns fully white counts as a whiteout instead. It shares its 15 seconds with Whiteout, so ticking both costs no more than one. |

The recommended tests start ticked (every test but Missing textures and Compile errors), and the dialog remembers your choice until you close Cleave. Too dark, Whiteout, and Faded have their own settings on **Presets > Screening**: how dark, how white, or how plain, and for how long.

| Setting | What it sets | Default |
| --- | --- | --- |
| Too dark: **level** | How dim counts as dark. **near black** catches only presets that stay black, **very dim** also catches presets too faint to make out, **dim** also catches dark but readable ones, and **murky** also catches muddy ones, such as faint glows or trails on black or a dull dark colour field. Murky can also catch vivid deep blue or purple presets, which the test sees as dimmer than they look. | very dim |
| Too dark: **threshold** | The share of the time a preset must be dark, from 50% to 100%. The test watches each preset from 3 to 10 seconds in, after the fade-in. Lower catches presets that show something only some of the time. | 90% |
| Whiteout: **threshold** | How much of the picture must be white, from 70% to 95%. 95% catches only presets that go fully white, 85% also catches ones with a little detail left, and below about 80% presets with bright phases start to count. | 90% |
| Whiteout: **duration** | How long the picture must stay white without a break, from 2 to 10 seconds, within the 10 seconds watched (from 5 to 15 seconds in). Shorter catches presets that go white often but not for long. | 5s |
| Faded: **brightness** | How bright the picture must be on average before it can count as faded, from 20% to 90%. Raise it to catch only pale, near-white presets; dark presets are left to Too dark. | 45% |
| Faded: **contrast** | The most contrast a picture may have and still count as faded, from 2% to 20%, measured against its brightness. 8% catches near-blank pale or plain fields; around 10% adds hazy presets with soft shapes; well above that, detailed presets start to count. | 8% |
| Faded: **threshold** | The share of the time a preset must be faded, from 50% to 100%, within the 10 seconds watched (from 5 to 15 seconds in). Lower catches presets that flicker between faded and detailed. | 70% |

Highlight any of these settings and press H to see typical lenient, normal, and strict values for it, with how many presets each caught in a test of 500. To go back to the recommended values for all of these at once, choose **Reset to default settings** at the top right of **Presets > Screening**. Cleave asks first, and leaves the as-you-go switches as they are.

If a test took presets you wanted, loosen its settings and run Screen presets again with **Re-screen presets screened before** off: presets it no longer counts come off the blacklist, since changing the setting makes Cleave look at them again.

To screen just what you are working on, right-click a layer's preset directory row and choose **Screen presets in this folder**, or right-click its preset list (an entry or the page) and choose **Screen presets in this list**. In the preset browser, right-click a folder or pack, or **Favourites** or one of its tags, and choose **Screen presets in this folder** (folders inside it are screened too). The dialog then names what it will screen in place of the choice.

Under its settings the dialog says how many presets it will screen, then about how long each test and the whole run will take. A test that screened some of them before says how many it has left. Presets screened before are skipped, so a second run is usually quick, and the estimate learns your computer's speed after each run. Choose **Screen** to start. Each preset plays off screen for a moment in a separate process, so a preset that crashes projectM cannot close the editor. On a computer with several cores, a few presets are screened at once. A progress dialog shows how far it has got, the preset it is on, how many presets it has blacklisted so far and why (load errors, timeouts, crashes), and the time left. **Cancel** keeps everything screened so far; the next run carries on from there.

When it finishes, Cleave says how many presets it screened and how many it blacklisted, how many of those are new to the blacklist (the rest were blacklisted by an earlier run, which happens when you re-screen), and why. **Review in curation mode** opens [preset curation mode](#curating-your-presets) (asking to save first if you have unsaved changes) with the preset browser on the Blacklisted folder.

**Reviewing what was found.** In preset curation mode, **Blacklisted** is a folder in the preset browser, holding **All blacklisted**, **Blacklisted by you**, and one folder per test (**Load errors**, **Compile errors**, **Shader errors**, **Missing textures**, **Too dark**, **Whiteout**, and **Faded**), each with how many presets it holds. Outside curation mode it stays one list. Hover over a preset's `[B]` marker to see why screening blacklisted it. A preset in Load errors plays black when you step to it, and the yellow message at the top of the preview says why it failed. A preset in Compile errors plays without its broken code, and the message names the code that failed. A preset in Shader errors, Missing textures, Too dark, Whiteout, or Faded plays as you step to it, so you can judge it by eye; for Shader errors and Missing textures the message names the broken shader and its first error, or the textures not found. Shader errors, Missing textures, and Compile errors are partly matters of taste: step through those folders and unblacklist the presets you like. If screening got one wrong, take it off the blacklist the usual way (B, or its right-click menu): screening will skip it from then on, though you can still blacklist it yourself. To restore a whole folder, right-click it in the browser and choose **Restore all in this folder**, or highlight it and press Delete; Cleave asks first.

**Screening as you go.** Screen presets is a one-off sweep of your library. To keep new problems out as you work, **Presets > Screening** has a switch for each test, grouped the same way: **load errors**, **shader errors**, **missing textures**, and **compile errors** under **Screen errors as you go**, and **too dark**, **whiteout**, and **faded** under **Screen visuals as you go**. The recommended ones are on to start with: every test but missing textures and compile errors. Whenever Cleave chooses presets for you (Populate list, Generate timeline, or Randomize presets), each switched-on test runs on the presets it chose, and any that fail are blacklisted and swapped for another from the same folder. A message says how many it replaced; if a folder runs out of good presets the list comes out shorter, and the message says so. It costs a few seconds to start, plus a fraction of a second for each chosen preset not screened before (more for too dark, whiteout, and faded, which play each preset for several seconds faster than real time). The **Too dark**, **Whiteout**, and **Faded** settings below them apply here too.

**From the command line.** `cleave screen-presets` runs the same screening without the editor (close the editor first). It needs a display, since presets play off screen.

| Command | What it does |
| --- | --- |
| `cleave screen-presets` | Screens every preset in your presets folder with the recommended tests and blacklists the ones that fail. Missing textures and compile errors are left out unless you name them. |
| `cleave screen-presets --too-dark` | Screens only for presets that are too dark, at your too dark settings. `--load-errors`, `--compile-errors`, `--shader-errors`, `--missing-textures`, `--whiteout`, and `--faded` pick the other tests, and can be combined. |
| `cleave screen-presets --estimate` | Says how many presets need screening and how long it would take, then stops. |
| `cleave screen-presets --dry-run` | Lists what it would blacklist without changing anything. |
| `cleave screen-presets --folder PATH` | Screens one folder. |
| `cleave screen-presets --rescreen` | Screens presets again even when they were screened before. |
| `cleave screen-presets --jobs N` | Screens N presets at once (by default half your CPU cores, at most 3). |

### Importing Cleave's blacklists

Screening a big library takes hours. Cleave ships with blacklists made by screening every preset in the four preset packs projectM hosts (Milkdrop Original, Cream of the Crop, projectM Classic, and En D) with every test, so you can take its results instead. Choose **Presets > Import Cleave blacklists**, or **Import Cleave blacklists** on the **Presets > Library** page. The dialog lists one blacklist per test, with how many presets each holds, under the same **Error screening** and **Visual screening** headings as Screen presets, then **Author's blacklist** under **Picked by hand**: presets Cleave's author watched and blacklisted. Tick the ones you want; the recommended ones start ticked, which is every list but Missing textures and Compile errors. Highlight a list and press H to read what puts a preset on it and how its presets tend to look. **How to import**, below the lists, sets what happens to your own blacklists.

| Option | What it does |
| --- | --- |
| Load errors, Shader errors, Missing textures, Compile errors | The presets each error screening test found. No preset in the four packs fails to load, so Load errors blacklists nothing; it only marks the presets as screened for that test. |
| Too dark, Whiteout, Faded | The presets each visual screening test found, at the default settings. |
| Author's blacklist | Presets that pass every test, but that Cleave's author judged not worth using. |
| Your blacklists | What happens to the presets you have blacklisted already. **Keep and merge** keeps your blacklist and adds the lists to it: a preset you blacklisted keeps its reason, a preset you took off a screening blacklist stays off, and your own screening results are kept. **Clear first** takes every preset off the blacklist, yours included, and forgets every screening result, then imports the lists. |

The yellow line under the settings says how many presets the import would blacklist, how many screening results it adds, and with Clear first how many presets it takes off the blacklist first. Choose **Import** to go ahead. Before anything changes, Cleave saves your preset curation to the `backups` folder, and the message afterwards names the file. The dialog remembers your choices until you close Cleave.

Each imported preset sits in its test's folder under **Blacklisted**, as if you had screened it yourself, and the ones from Author's blacklist sit in **Blacklisted by you**, so you can review and unblacklist presets in [preset curation mode](#curating-your-presets). The screening lists also bring each test's results, so **Screen presets** skips the presets they cover, as long as your projectM build and screening settings match the ones Cleave used. Presets from other packs are not covered; screen them yourself.

### Starting the blacklist over

If the blacklist no longer fits, for instance after an update to projectM fixes presets that used to fail, choose **Reset blacklists** under the Blacklisted counts on the **Presets > Library** page. The dialog lists each blacklist with how many presets it holds; set each to **Include** to reset it or **Exclude** to leave it alone:

| List | What resetting it does |
|------|------------------------|
| Blacklisted by you | Takes the presets you blacklisted yourself off the blacklist. |
| Load errors | Takes the presets Screen presets found failing to load off the blacklist, and forgets which presets were screened, so the next screening looks at every preset again. Presets that still fail are blacklisted again. |
| Compile errors | The same for the presets Screen presets found with broken code. |
| Shader errors | The same for the presets Screen presets found with a broken shader. |
| Missing textures | The same for the presets Screen presets found asking for a missing texture. |
| Too dark | Takes the presets Screen presets found too dark off the blacklist, and forgets those results, so the next screening looks at every preset again. |
| Whiteout | The same for the presets Screen presets found washing out to white. |
| Faded | The same for the presets Screen presets found faded. |
| Restored from screening | Forgets which presets you took off a screening blacklist, so screening looks at them again. |

A list with nothing in it shows Exclude. The yellow line under the settings says how many presets your choice frees. The dialog starts on **Cancel** and remembers your choices until you close Cleave. Favourites and tags stay as they are.

Before anything changes, Cleave saves your whole preset curation to the `backups` folder, and the message afterwards names the file. To get the marks back, choose it in **Restore preset curation** (see [Backing up your curation](#backing-up-your-curation)).

`cleave reset-blacklists` does the same from the command line; close the editor first.

| Command | What it does |
|---------|--------------|
| `cleave reset-blacklists` | Resets every list. |
| `cleave reset-blacklists --load-errors` | Resets only Load errors. Combine `--manual`, `--load-errors`, `--compile-errors`, `--shader-errors`, `--missing-textures`, `--too-dark`, `--whiteout`, `--faded`, and `--exemptions` to pick lists. |
| `cleave reset-blacklists --dry-run` | Says how many presets each list holds without changing anything. |

### Backing up your curation

Your favourites, tags, blacklist, and screening results can take a long time to build up. Keep a copy, or carry them to a new computer or a fresh install of Cleave:

1. Choose **Presets > Back up preset curation**. A dialog says how many favourites, blacklist marks (yours and the ones screening made), tags, and screening results it will save, and the folder it saves to; nothing changes until you choose **Back up**. Cleave then saves a small file named like `cleave-curation-2026-11-28-140512.json` (a few MB once you have screened a large library) in the `backups` folder (see [Where your files live](#where-your-files-live)) and tells you what it holds. **Show in folder** opens the folder so you can copy the file.
2. On the other computer, choose **Presets > Restore preset curation** and pick the file. The picker starts in the `backups` folder; use Home, Drives, or Windows files to find a copy saved elsewhere.
3. If the backup's screening results were made with different settings from yours (a different Too dark, Whiteout, or Faded setting, a newer version of a test, or a different projectM build), Cleave first lists each test that differs and how, such as "threshold 90% in the backup, 80% here". Choose **Import anyway** to carry on, or **Cancel**.
4. Cleave shows what the backup holds and how many of its presets are in your presets folder. Choose:
   - **Merge** to add the backup's favourites, tags, blacklist marks, and screening results to yours. A tag in the backup joins your tag of the same name, ignoring capital letters. Where a preset already has a different screening result, the backup's wins.
   - **Replace** to clear your current curation first, so you end up with exactly what the backup holds.

Before either one changes anything, Cleave saves your current curation as another backup in the same folder, so you can always go back by restoring that file.

Marks follow each preset's contents, not its file name or folder, so they still apply after a preset is renamed, moved, or copied to another computer, on Windows or Linux. A backup can be restored before you install the presets it names: their marks apply as soon as you add those packs.

A backup keeps why each preset was blacklisted, which presets screening should skip, and every screening result, passes included. Restored results count as screened, so **Screen presets** skips those presets instead of spending hours on them again. Results imported with **Import anyway** count as made with your settings; to check those presets with your own settings, use **Reset blacklists** for those tests after restoring, then screen again.

Backups from earlier versions of Cleave still restore, without screening results, and the oldest ones with every blacklist mark counted as your own. **Replace** clears your screening results too, so after replacing from an older backup the next **Screen presets** checks every preset again.

Backups hold only your marks, not the presets themselves, so install your preset packs on the new computer as well (**Presets > Download preset packs**, or copy your `presets` folder across).

**From the command line.** On Linux, or from a script, the same backup and restore are available without opening the editor. Close the editor first, since it reads your curation when it starts:

| Command | What it does |
| --- | --- |
| `cleave backup --presets` | Saves a backup to the `backups` folder. Add a file or folder name to save it somewhere else. |
| `cleave restore <file>.json` | Merges a backup into your curation, saving your current curation first. |
| `cleave restore <file>.json --replace` | Clears your current curation, then restores the backup. |

From a source checkout, run these as `./cleave.py backup --presets` and so on.

---

## The timeline

The timeline sequences your layers across the song. Layers come in and drop out on clips: the drums might carry the chorus, then hand back to the vocals for the verse. A layer shows when it is turned on and the playhead is on one of its clips. A layer that is off stays hidden and keeps its clips.

In a new project each layer [follows its stem](#layers-that-follow-their-stems), so Cleave places the clips where the stem plays. Generate a timeline to give the layers clips of their own.

The **timeline strip** along the bottom of the window shows when each layer plays. **View > Timeline strip** (Ctrl+T) hides or shows it, and Cleave remembers your choice.

In the screenshot at the top of this guide, the strip (number 7) has a clip on layer 3, Vocals, selected, with its details in the inspector and the strip's keys in the help column. The red lines are song markers, with each section's type on the time ruler.

### Layers that follow their stems

Every layer in a new project follows its stem: it comes in while its stem is playing and goes out while it is quiet, with no timeline to build. A vocal layer waits for the singer, and a bass layer drops out with the bass. Cleave works out where each stem plays from the song's analysis when the project opens, and places the clips for you. They have a muted fill and an outline on the strip.

To change what a stem does, edit its clips like any others: drag or trim one, split it, delete it, or [record a take](#recording-a-take) over it. The layer then keeps all the clips it had as its own, with your change, and stops following its stem. Nothing else in the picture moves, and a message says so, such as **3 Vocals now has its own clips**. Clicking a clip only selects it, and Esc during a drag leaves the layer following. **Snap clips** and **Set cut type on clips** do the same to each layer they change.

[Generate timeline](#generate-a-whole-timeline) also gives clips to every layer it arranges, and so can the commands under [Filling and clearing rows](#filling-and-clearing-rows). One layer can follow its stem beside others with their own clips.

To switch a layer yourself, click the **Follow stem** button (the waveform) on its row's header. It is lit blue while the layer follows its stem. Click it while lit and the layer keeps its clips, exactly as they are, as your own. Click it again to go back to following. If that would replace clips you have changed, Cleave asks first. Ctrl+Z undoes either.

In split the regions wipe to make room, over the **transition** on the [Regions](#regions) page, so the frame opens up as parts come in and closes down as they drop out. In stack a layer fades, so the stack thins and fills with the music: it arrives fully at the change, and fades out from it. The fades are those of a hard cut, 1 beat to start with, set under **Hard cuts** on **Timeline > Clip Cuts** (see [Cuts and fades](#cuts-and-fades)); turn **enabled** off there and layers switch at once.

These settings, under **Rows that follow their stems** on the Timeline page, tune where the clips fall. They are dimmed when no layer follows its stem, and the timeline's lock holds them:

- **sensitivity:** how little sound counts as playing. Raise it to catch quiet parts, such as a soft vocal; lower it so only the louder parts bring a layer in. Each stem is judged against its own loudest moments, so a quiet stem is not left out for being quieter than the drums.
- **change on:** where a layer may come in or go out.
  - **bar** (the default): on any bar, so changes keep time with the music.
  - **song marker:** only at your [song markers](#song-markers), showing a layer for a whole section when its stem plays for most of it. With no markers, layers change on the bar.
  - **any time:** as soon as the stem starts or stops, without waiting for a bar. Use it for music without a steady beat, or when Cleave did not find the song's bars. Pair it with a length set in time: **transition in** on the Regions page in split, or **fade lengths in** for hard cuts on Clip Cuts in stack.
- **hold:** how long a stem must play, or stay quiet, before its layer changes. Longer holds give fewer, slower changes and ride over short gaps, such as a breath between vocal lines. It counts in bars (1, 2, 4, or 8) when changing on the bar, and in seconds (0.5 to 8) when changing at any time or when the song has no bars. Song markers need no hold, so the row hides.

A layer driven by the full mix has one clip for the whole song, and a layer whose stem is silent in the song has none. The frame never goes fully dark: when every stem is quiet, the layers that were showing stay, or at the start of the song the one closest to playing. Turning a layer off (its on/off icon, or M on the [Mixer](#mixer)) still takes it out, and solo still shows only one. To see why a layer is out, look at its [on screen now](#is-a-layer-on-screen) line.

### Filling and clearing rows

Three commands set all the clips on one layer's row. They are in the row's right-click menu, and on the page that opens in the inspector when you click the row, under whether the layer is [on screen now](#is-a-layer-on-screen) and a count of its clips and where they come from, such as **3, from the vocals stem** or **5, your own**.

- **Follow stem** has Cleave place the clips where the stem plays. On the page the button reads **Keep as my own** while the layer follows its stem, and in the menu Follow stem has a check. The button on the row's header does the same.
- **Fill whole song** gives the row one clip from start to end, so the layer plays throughout.
- **Clear row** removes every clip, to start again by hand or with a take. It always asks first.

Fill whole song asks before it replaces the row's clips, and Follow stem asks when it would replace clips of your own.

**Fill all rows** does the same for every layer in one go. It is on the **Timeline** page, in a layer row's right-click menu, and in the **Timeline** submenu when you right-click the time ruler. Choose what to fill with: **stems**, **whole song**, or **nothing**. The dialog says how many of your own clips go.

None of these turns a layer on or off. When a layer you fill is off, the message says so. Text rows are left alone. The timeline's lock and a layer's lock hold the rows' clips, so unlock them first; Fill all rows needs every layer unlocked. You cannot fill or clear rows while you record. Each command is one step for Ctrl+Z, which brings back the clips, their presets, and whether the layer followed its stem.

### Generate a whole timeline

The fastest way to get started is to let Cleave build an arrangement. Choose **Generate timeline** on the Timeline page. The dialog groups its settings under five headings.

**Arrangement** decides which layers play when:

- **mode:** **stack** brings whole layers in and out on top of one another; **split** wipes them in and out of their own regions of the frame (see [Split mode](#split-mode)), and adds the split **pattern** and **layer changes**. It starts on the project's current [Layout](#layout-stack-or-split), and Generate sets the layout to match your choice.

The arrangement follows the song, using its audio analysis. A layer comes in on the bar its stem does and leaves when the stem drops out, so a vocal layer waits for the vocals. A layer whose stem is silent stays off, even if the section asks for more layers than are playing. Busier stems come in first and quieter ones go out first. If the song has no audio analysis, layers take turns instead, and the message after Generate says so.

Generated clips leave **blend** alone, so each layer keeps the blend mode it has on Layout > [Mixer](#mixer).

**Switching** sets what happens at each clip edge: how layers change preset (**preset switching**) and how layers move from one clip to the next (**cut type**; the default is **all soft**):

- **none** keeps the cut each clip edge was made with.
- **all soft** makes every clip edge a soft cut.
- **by song marker** puts hard cuts on song markers and soft cuts everywhere else. It is offered only when the song has song markers.
- **mostly soft** puts hard cuts where the music moves on to a new phrase and soft cuts everywhere else. A phrase is 4 bars in a build or a drop and 8 bars in any other section, counted from each song marker, so song markers get hard cuts too. It works with or without song markers.
- **all hard** makes every clip edge a hard cut.

On a layer that changes preset on each clip, a soft cut between touching clips blends one preset into the next, while a hard cut switches at once. Generate turns on the matching cuts on **Timeline > Clip Cuts**, so the fades play in stack (in split the regions wipe instead). When it gives clips soft cuts it also turns on their **shift for crossfade**, so a layer is half in as its stem comes in; turn it off afterwards if you want layers fully in by then. Every cut type but **none** also sets how layers change preset by themselves, on their Milkdrop Preset page. With **all soft** or **by song marker**, layers set to projectM get hard cuts off, and any layer that switches presets whose **soft cut length** is 0s gets the Clip Cuts soft fade in, so projectM and timer switches and presets on touching clips blend (a soft cut length you have set is kept). **mostly soft** does the same, except that layers set to projectM get hard cuts on, so projectM still cuts hard on strong beats. With **all hard**, layers set to projectM get hard cuts on, and layers set to projectM or timer get a soft cut length of 0s, so every switch is instant.

**Presets** sets which presets the layers play (**preset list**) and where new ones come from (**preset folder**).

**Layer density** sets how many layers play at once (**density**) and, in stack mode, how much of the frame they cover (**frame fill**) and whether they show at full **opacity**.

Some presets light up the whole frame and others leave most of it black. Stack two or three full ones and the picture washes out, so Generate picks a fuller preset for the layer that leads and mostly black ones for the layers around it. **frame fill** sets how far it goes:

| frame fill | What the layers cover |
|---|---|
| **airy** | The most black. The leading layer fills part of the frame at most, even in a chorus or drop. |
| **balanced** (the default) | The leading layer fills part of the frame, and may fill all of it in a chorus or drop. |
| **full** | The leading layer may fill the frame anywhere, and sections marked intense or very intense may add a second layer that fills part of it. |
| **anything** | Any preset on any layer, however full. |

Frame fill chooses among the presets in each layer's folder, so a folder of nothing but full presets still gives you full ones. Presets you have added yourself count as filling part of the frame. Layers whose blend mode is multiply or difference may get any preset. The setting shows when some layer takes shuffled presets from a folder; presets you keep from a layer's own list stay as they are.

**Clip timing** lines the clip edges up with the beat grid (**snap to grid**, beats by default). Generate starts every section's changes on its song marker, then spreads the other layers' changes over the next bar or two so the picture never jumps all at once. Changes also start where a stem comes in or drops out, or where the whole song jumps or falls away.

Opacity, preset switching, preset folder, and preset list change that setting on every unlocked layer, so the plan shows as planned. In split mode opacity is not offered, because a split layer always shows at full opacity. Opacity starts on set to 100% and preset switching on timeline clip, so a first Generate shows its plan in full; choose keep current to leave the layer's own setting in place. Preset folder starts on my favourites once you have 30 favourites Generate can use, and on anywhere in the library until then; preset list starts on new, shuffled from folder:

| Setting | Changes the layer's | Choices |
|---|---|---|
| **preset switching** | Milkdrop Preset > preset switching | **timeline clip** plans a new preset at song markers and every few bars. **projectM** lets projectM switch on its own, so no preset changes are planned. **timer** gives each layer its own timer, a whole number of bars long and picked at random so the layers seldom switch on the same bar (denser timelines get shorter timers); no preset changes are planned. **keep current** leaves each layer's switching and timer as they are, and plans preset changes only on layers already set to timeline clip. |
| **preset list** | Preset List | The first choices build a new list: shuffled from the folder (the default) or in order from the folder. **use current list** deals the layer's own presets onto the clips in order, starting again from the top when there are more clips than presets. **use current list, top up from folder** keeps those presets and gives each clip left over a new one from the folder instead. Both come last, are offered only when a layer has presets in its list, and give an empty list a new shuffled one. On a layer set to timer or projectM, use current list keeps the list as it is, top up adds as many presets as the song still needs, and the new lists hold as many presets as the song needs. Shown only when some layer switches presets. |
| **preset folder** | Milkdrop Preset > preset directory | Where each layer's new presets come from: a new list, a top up, or an empty list. **anywhere in the library** picks any folder that holds presets, however deep in a pack. **my favourites** picks All favourites, or one of your tags that holds at least 30 presets Generate can use (offered once you have a favourite it can use). It is the default once you have 30 favourites in your presets folder that are not blacklisted or tagged `utility`; until then the default is anywhere in the library, and the line under the settings points to [Cleave's favourites](#importing-cleaves-favourites) if you have not imported them. Your own choice is kept until you close Cleave. **current directory** picks each layer's folder or any folder below it that holds presets, so a layer pointed at a pack whose presets sit in subfolders still gets presets; a layer browsing your favourites keeps them. Presets tagged `utility` are left out of all three, except that under current directory a layer whose folder or tag holds nothing else still gets them. Each layer gets its own folder, picked at random, and keeps it afterwards. A small folder is as likely as a big one, so a layer may repeat a few presets. A layer that keeps its list as it is keeps its folder too, and the line under the settings says when no layer takes new presets. Shown only when some layer switches presets. |
| **opacity** | Layout > Mixer > opacity | set to 100%, or keep current. A layer's opacity multiplies its clips', so the planned brightness shows only at 100%. |

The line under the dialog's settings says how many clips Generate replaces. [Placed layers](#placement) are left out altogether, and the line names them: they keep their clips and settings, and one that [follows its stem](#layers-that-follow-their-stems) goes on following it. Press H in the dialog for a full description of each option. You will get much better results if you [mark the song's sections](#song-markers) first.

In stack mode one layer leads at full opacity and the others sit back, so the picture stays clear rather than washing out. Layers come in, leave, brighten, and dim one at a time, a bar or two apart, except at song markers, where several may change together. With preset switching on timeline clip, layers that stay on change preset at markers and every few bars, each on its own beat. The section types and intensities below set how many layers play and how bright they are.

The music moves that number too. Away from typed sections, one or two layers usually play, and three or four overlap only where the song is fuller than usual. After about 12 bars of three or more, the layers thin out again. A song that stays much the same all the way through stays at about two. Choruses, drops, and builds keep their layers stacked.

The layers Generate arranges get their own clips and stop [following their stems](#layers-that-follow-their-stems). It arranges layers that are off too, and leaves them off; the message says how many, such as "1 layer still off". Generate replaces the current timeline and, on layers whose presets change on each clip, the whole preset list, including presets you picked by hand and spares. With a new preset list, it replaces the lists of layers set to timer or projectM too. The dialog says which layers' lists it replaces, and Ctrl+Z undoes it all. If one of those layers is locked, unlock it first; the same goes for Fill all rows. If Generate fails, a message says why and the timeline stays as it was.

#### Split mode

Under the split layout each layer gets its own region of the frame, and every time a layer comes in or goes out the regions wipe to make room. Split mode is built around those wipes:

- Two or more layers are on, so the frame is split. A calm or very calm section can drop to a single layer filling the frame, most often in a breakdown, at the start of an intro, or as an outro ends (and with only two layers, one is on at a time).
- With four layers, a very calm section shows one or two, calm one to three, normal two or three, and intense or very intense three or four. With six or more, the busier intensities show one or two more.
- Every song marker changes the layers, and the wipe starts on the marker. Where only one stem is playing, the layers that stay on get a new preset instead, or a quiet layer wipes in if their presets do not change on each clip. A drop is the exception: its wipe finishes on the marker, so the new picture lands with the drop. With a transition of more than two bars, or too little room before the drop, it starts on the marker like the others.
- The big moments between markers get a wipe too: a stem coming in wipes its layer in, a stem dropping out wipes its layer out, and a jump in the whole song adds or removes a layer. The frame holds still for a bar or more before the biggest ones.
- Between those, layers come and go as often as the section's intensity asks. With layer changes at normal, the frame holds still after each wipe for two or three bars when very calm, about a bar when normal, and a beat or two when intense or very intense. Holds are longer where the song is quiet and shorter where it is full. Only an intense or very intense section shows every layer at once; otherwise one is kept out for the next wipe to bring in.
- Each change waits until the last wipe has finished, so a longer transition on the [Regions](#regions) page means fewer changes. A transition of one bar always starts on a downbeat. Generate uses the transition the Regions page has; set it there before you generate.

The marker type sets how the layers move:

| Type | In split mode |
| --- | --- |
| intro | Opens out, adding layers as it goes. |
| verse | Steady, mostly trading one layer for another. |
| build | Starts with fewer changes than a plain section, then adds layers faster and faster; its last bar shows every layer. |
| chorus | Opens with a big change, bringing in two or more new layers when there are enough left out. |
| drop | A big change that lands on the marker, then fast changes at the most layers. Straight after a build's full stack, it takes two layers out. |
| breakdown | Holds near the fewest layers, changing slowly; when calm, often just one. |
| bridge | Brings in layers that were out before it. |
| outro | Thins out, one layer at a time. |

A plain marker follows the music's loudness. Layers that stay on through a marker often change preset there, and a layer held for a long time changes preset partway through; these play on layers whose presets change on each clip.

The dialog's **Split** section, shown in this mode, offers:

- **pattern:** keep the Regions page's pattern, or choose strips, bars, radial, checker, or plasma.
- **layer changes:** how often layers come and go between markers. It sets how long the frame holds still between wipes. With a one-bar transition, fewer changes about every three to six bars in most sections, normal about every two, and more about every one or two. Markers, and the song's big moments, always change if the last wipe has finished.

**density** moves the number of layers up or down by about one, as in stack mode.

### Reading the strip

Each row of the strip is a layer. Coloured blocks, called **clips**, show when the layer is in, and gaps show when it is out. Red lines are song markers, and the white line is the playhead. Any [text](#text-layers) you add has rows of its own above the layers; see [Text on the strip](#text-on-the-strip).

Each layer row's header holds:

- the layer **number** and stem; while you [record a take](#recording-a-take), the number of a row in the take becomes a button that shows and hides the layer
- **arm**, for recording takes (see below)
- the **waveform** (Follow stem), lit blue while the layer [follows its stem](#layers-that-follow-their-stems); click it to follow the stem, or to keep the stem's clips as your own
- **S** (solo), to isolate the layer; the other layers' clips turn grey while it lasts
- the **power** icon, which turns the layer on or off. It is the same switch as the layer's on/off icon in the navigator and **M** on the [Mixer](#mixer)

A layer that is off has grey clips. While the strip has the keys, the number keys open a layer's page, as they do elsewhere in the editor, except during a take.

The clips of a layer that [follows its stem](#layers-that-follow-their-stems) have a muted fill and an outline. Hover one to see which stem placed it. They move by themselves when the stem settings, the bar phase, or a song marker near them changes. The first edit to one makes them the layer's own, and so does the waveform button.

Play / pause, record, and grid buttons sit in the top-left corner. Play / pause is lit blue while the song plays, and record flashes red while you record. The grid button opens a menu for showing the beat grid and choosing what clips snap to, and is lit blue while snap is on; see [Snapping](#snapping).

To move around the strip:

- **Click the time ruler** to move the playhead, or drag along it to scrub.
- **Scroll** to zoom. When zoomed in, drag a gap in a row sideways, use Shift+wheel, or drag the scrollbar to pan.
- **Drag the strip's top edge** to make it taller or shorter, down to two rows. Double-click the edge to fit it to its rows again, up to half the window.
- **When some rows are out of view**, scroll with the pointer over the row headers, use Ctrl+wheel anywhere on the strip, or drag the scrollbar at the right. Up/Down on the strip, and choosing a layer or text in the navigator, bring its row into view.
- **Esc** returns focus to the navigator and leaves the strip open. **Ctrl+T** hides the strip, except while you are recording.

A row with no clips says so. If the layer follows its stem, it says that the stem has no sound in the song, or is too quiet for the [stem settings](#layers-that-follow-their-stems); raise **sensitivity** to bring a quiet one in. Otherwise it says how to add a clip.

#### Is a layer on screen?

The **on screen now** line on a layer's page answers for the playhead: **yes**, or **no** and the reason. The page that opens when you click the layer's row on the strip has it too, and so does each [text layer's](#text-layers) page.

| Reason | What to do |
| --- | --- |
| layer is off | Turn it on with its on/off icon. |
| 1 Drums is solo | End solo on that layer. Solo does not hide text. |
| next clip at 2:48 | Nothing plays here. Add a clip if you want the layer in now, or move to that time. |
| no more clips | The layer has played its last clip. |
| row has no clips | [Fill the row](#filling-and-clearing-rows), or add clips by hand or with a take. |
| stem has no sound | Give the layer another stem, or clips of its own. |
| hidden in this take | You took the layer out in the take you are recording. Press its number to bring it back. |

A layer counts as on screen while it fades in or out. The line is about the song: a text layer held on the preview while you edit it can still say no, because it does not play at that moment.

### Editing clips

A layer's lock and the timeline's lock each hold its clips. With either on you can still select them, but not change them. A locked layer that follows its stem still moves with it; to pin its clips, click its waveform button to keep them as your own, then lock it.

Click a clip to select it and edit its details in the inspector. The inspector's title names the layer, such as Timeline > 3  Vocals > Clip, with the clip's start and end under it. Its settings sit under headings: **Preset** (the preset, and what happens to it at the clip's start), **Timing** (start and end), **Cuts** (cut in and cut out), and, while the layout is stack, **Mix** (opacity and blend).

| To do this | Do this |
| --- | --- |
| Add a clip | Double-click a gap, or right-click it and choose Add clip here. The clip is one bar long, or ends at the next clip. |
| Replace the preset playing in a clip | Double-click the clip where the preset plays. This opens the [preset browser](#browsing-presets). |
| Move a clip | Drag it. |
| Trim a clip | Drag either end. |
| Roll the edit point between two touching clips | Drag the centre of the join; one clip grows as the other shrinks. |
| Trim one of two touching clips | Grab just inside that clip, next to the join, and drag. This opens a gap. |
| Split a clip | Ctrl+K splits at the playhead. The context menu's Split submenu splits at the playhead or where you right-clicked. |
| Delete a clip | Press Delete, then confirm. |
| Nudge its opacity | `,` and `.` nudge it down and up. |
| Change its transitions | C cycles the cut in, and Shift+C the cut out. |

The pointer shows what a drag will do: a four-way arrow moves a clip, a bracket with an arrow trims one end, and a left-right arrow rolls a join or moves a song marker.

Each clip also has its own **blend** mode, set in the inspector.

#### Selecting several clips

Select several clips to edit them together, on one layer or across layers. Every selected clip is outlined.

| To do this | Do this |
| --- | --- |
| Add a clip to the selection, or take it out | Ctrl+click it. |
| Select a run of clips | Click the first, then Shift+click the last. Every clip between them in time, on those layers and the layers between, is selected. |
| Select every clip | Ctrl+A on the strip, or **Edit > Select all clips**. On a layer's row this takes every layer clip, and on a text row every text clip. |
| Clear the selection | Click a gap. Clicking a clip on its own selects just that clip. |
| Move them together | Drag any selected clip. They keep their spacing and stop together when one meets another clip or the start or end of the song. |

The clip keys act on every selected clip: `,` and `.` nudge each one's opacity, B, C, and Shift+C set them all to the next blend, cut in, or cut out after the clip you clicked last, Delete deletes them all once you confirm, and Ctrl+K splits each one the playhead crosses. Each is one step for Ctrl+Z. Dragging an end still trims only that clip.

The inspector shows the selection on the page of any layer it includes, titled such as Timeline > 6 clips on 3 layers (or Timeline > 2  Bass > 4 clips on one layer), with the span from the first clip's start to the last one's end under it. It lists cut in, cut out, and, while the layout is stack or it is a [placed layer](#placement), opacity and blend; a setting that differs between the clips reads **mixed**, and changing it sets it on them all. A clip's preset, its start and end, and what happens at its start belong to one clip, so they show only when it is selected on its own. Right-click a selected clip for the items that act on them all: Split at playhead, Cut in, Cut out, and Delete clips.

#### Copying and pasting clips

With the strip focused, the clipboard keys act on clips:

| Key | What it does |
| --- | --- |
| Ctrl+C | Copy the selected clips. |
| Ctrl+X | Cut them: copy, then delete. |
| Ctrl+V | Paste at the playhead, starting on the focused row. |
| Ctrl+D | Duplicate: put a copy straight after the selection. |

Clips copied from several layers paste the same number of layers down and the same distance apart, so a run of clips across the drums and bass lands on the same pair of rows when you paste on the drums. If the copy reaches below the bottom layer, Paste says so and does nothing. A paste goes over whatever is there: clips under it are cut where it starts and ends, and the parts outside it stay. Afterwards the pasted clips are selected and the playhead sits at their end, so pressing Ctrl+V again lays another copy straight after. With placement snap on, the paste snaps like any clip.

A pasted clip keeps its opacity, blend, and cuts. On a layer whose presets change on each clip it also keeps its preset, which joins that layer's preset list; on other layers the layer's own presets play. Right-click a clip for Cut, Copy, and Duplicate, or a clip or a gap for **Paste here**, which pastes at the time you clicked. **Edit > Cut**, **Copy**, **Paste**, and **Duplicate** do the same while the strip is focused. Each is one step for Ctrl+Z.

### Presets on clips

Every row shows what its layer's presets do, depending on the layer's **preset switching** setting:

| Preset switching | What the row shows |
| --- | --- |
| never | The layer's preset on the first clip, and a hooked arrow (the preset continues) on the others. |
| timer | Each preset at the time it plays, with a faint line inside a clip where the preset changes. A clip that opens partway through a preset already shown has the hooked arrow. The names follow the list, the preset duration, and your clips as you change them; your clips are never cut. |
| projectM | "projectM" on the first clip, and the hooked arrow on the others. projectM's own timing can't be worked out ahead of time. |
| timeline clip | The preset each clip holds. On a layer that follows its stem, clips past the end of the preset list have the hooked arrow, since the last preset carries on. |

A timer or projectM layer with an empty preset list plays its own preset, so its row looks as it does for never.

Names are shortened to fit. On a clip below 50% opacity the name gets smaller, down to a minimum size. Drag the timeline taller and the names grow a little with the rows. Click a clip to see its preset in the inspector.

To take the names and hooked arrows (red ones too) off the strip, set **preset names on clips** to hide, under **General** on the **Timeline** page. The lines between presets stay, and clicking a clip still shows its preset in the inspector.

Select a clip and the inspector's **preset** row shows what plays during it, on every layer, with the preset's markers and its place in the preset list. Double-click it, or press Enter, to open the preset browser at that preset's folder and replace it with any preset, from that folder or any other:

| Preset switching | The clip's preset row | Replacing it |
| --- | --- | --- |
| never | The layer's own preset, and its place in its folder. Left/Right steps through the folder. | Changes the layer's preset, so every clip plays the new one. |
| timer | The preset playing as the clip starts. | Replaces that preset list entry, wherever the timer plays it. |
| projectM | projectM. | Nothing to replace: projectM picks from the preset list as it plays. Double-click or Enter opens the layer's Milkdrop Preset page instead, to change its preset switching or preset list. |
| timeline clip | The clip's own preset. See [Choosing a preset for each clip](#choosing-a-preset-for-each-clip). | Gives the clip the new preset. |

Right-click the clip's preset row for the same preset choices as the clip's own right-click menu on the strip (the **Preset** items on a timeline clip layer, **Replace preset** and **Convert to timeline clip** on a timer layer, **Browse presets** when switching is never), plus **Copy** and the curation items: **Favourite**, **Tags**, and **Blacklist**. F, T, and B on the highlighted row do the same as on the Milkdrop Preset page's preset row.

The timer follows the song, including while the layer is off, so a preset whose time falls wholly in a gap is not seen, and a short list starts again from the top. Right-click a timer layer's clip to **Replace preset** (the list entry that plays where you clicked) or **Convert to timeline clip** (below).

#### Choosing a preset for each clip

With **timeline clip**, a clip either starts a new preset or continues the preset of the clip it touches before it. A clip after a gap always starts a new one. Splitting a clip gives the second part the first spare preset. With no spares, the two parts share one preset: the second shows a hooked arrow instead of a name, and the join between them is drawn fainter. Where clips start a new preset, the join is drawn solid.

Select a clip to edit its preset in the inspector:

| Row | What it does |
| --- | --- |
| preset | The preset the clip plays, shortened to fit (hover for the full name). Enter or a double-click opens the preset browser to choose another; Left/Right picks another from the layer's preset folder. |
| at clip start | **new preset** starts a preset of the clip's own, and **keep preset** carries on the preset of the clip before. Only a clip touching the one before can keep its preset. |

The same choices are in the clip's right-click menu, under **Preset**, which also lists the spares: choose one to give it to the clip, and the clip's own preset becomes the last spare.

The clips and the layer's Preset List page stay in step:

- **Editing the list** flows along the clips. Remove or insert an entry and the presets after it move along; a message says how many clips changed. Replacing or reordering entries changes the clips in place. Adding to the end of the list fills the first clip without a preset and leaves the others alone.
- **Editing the timeline** leaves the other clips' presets alone. A deleted clip's preset becomes a spare at the end of the list. A new clip, whether added, recorded, or split off, takes the first spare.
- **Too many presets** is fine: the spares wait at the end of the list, marked **spare**, and the layer shows an amber warning.
- **Too few presets** leaves clips without one. They show a red hooked arrow and carry on with the preset before them, and the layer shows its red warning.

A layer that [follows its stem](#layers-that-follow-their-stems) plays its list in order, a new preset each time the stem comes in. When the stem's clips move, such as when you change **sensitivity**, the presets keep their order on the new clips. If the stem comes in more often than the list has presets, the last one holds to the end of the song, with no warning; add presets, or use Populate list, which picks one for every clip. To change which preset a clip plays, change the list. You can also choose a preset for the clip itself, which makes the clips the layer's own; clips that were holding the last preset then count as having none of their own, though they play on as before.

Populate list and Generate timeline give every clip a preset.

Locks protect both sides. While the timeline is locked, list edits that would change its clips, and switching a layer with its own clips to timeline clip, are refused. While a layer is locked, its preset list and its clips are both held, and it cannot be armed for recording. A message says which lock to open.

When you choose **timeline clip** on a layer set to **timer** (or choose **Convert to timeline clip** from a clip's right-click menu), the row is cut into clips where the timer changes preset, so the same presets play at the same times. Presets the timer never shows stay in the list as spares. From **never** or **projectM**, your clips stay as they are and take the list's presets in order; clips that already hold the start of the list, as when you come back to timeline clip without editing the list, keep what they hold. Changing to or from timeline clip with the arrow keys goes through the settings in between, so to convert a timer layer, use the menu or pick timeline clip from the row's list. On a layer that [follows its stem](#layers-that-follow-their-stems), choosing it changes no clips: the stem's clips take the list's presets in order.

When choosing timeline clip would cut clips, or replace presets your clips already hold, Cleave first tells you exactly what will change. Cancel leaves everything as it was, and Ctrl+Z puts it back afterwards.

A right-click on the time ruler offers Drop song marker, Drop section here, Undo, Redo, and a **Timeline** submenu holding Generate timeline, Snap clips, Snap clips to markers, Set cut type on clips, and Fill all rows.

![Right-click menu on a clip](images/timeline-clip-menu.png)

#### Snapping

Snap keeps clips in time with the music. Click the **grid** button in the strip's top-left corner to choose what they snap to. The menu stays open while you change settings: click outside it, click the button again, or press Esc to close it.

- **Snap to beats** or **Snap to bars** puts clips and song markers on the nearest beat or bar as you place, drag, or record them. **No grid snap** turns that off. These are greyed out in a song with no detected beats.
- **Snap to song markers** catches a clip on a song marker when you drag it, or one of its edges, close by. It works with either of the others or on its own, and a marker wins over a beat, so a clip can land on a marker that sits off the beat.

The button is lit blue while anything snaps, and pointing at it says what. **G** on the strip turns snap off, and back on as you last had it. To place one clip or song marker freely, hold **Alt** while you drag it. On some Linux desktops Alt+drag moves the window, so start the drag first, then hold Alt.

**Show grid**, in the same menu, draws the bars over the rows. **Beat / Bar Grid settings** opens the page covered in [Beats and bars](#beats-and-bars).

### Cuts and fades

Each clip begins and ends with a **cut**:

- **hard:** a short fade, 1 beat to start with. [Layers that follow their stems](#layers-that-follow-their-stems) come in and go out with it too.
- **soft:** a longer, gentler fade, 4 beats to start with, centred on the clip edge.
- **none:** instant, with no fade.

Fade lengths for hard and soft cuts are set on **Timeline > Clip Cuts**, where **Hard cuts** and **Soft cuts** each have an **enabled** switch; with it off, those clips cut in and out with no fade. In a new project it is on for hard cuts and off for soft. **Generate timeline** and **Set cut type on clips** turn on the types they give clips, and the line under each dialog's settings says when they will.

These fades are for the stack layout, and for [placed layers](#placement) in either. In split any other layer comes in or goes out with a wipe that starts on the cut, whatever the cut type, and takes the **transition** on [Layout > Regions](#regions), so the fade settings are dimmed when there are no placed layers.

Each type has these settings:

- **fade lengths in:** what its fades are counted in. beats (the default) and bars follow the song's tempo, so a fade keeps time with the music; time counts in seconds. Switching keeps the lengths as close as it can.
- **fade in duration** and **fade out duration:** 1/4, 1/2, 1, 2, 3, or 4 beats; 1/2, 1, 2, or 4 bars; or 0.0 to 30.0 seconds. 0 is instant. Hard cuts start at 1 beat and soft cuts at 4, which is one bar in most songs.
- **shift for crossfade:** centres each fade on the clip edge, so a layer going out and one coming in overlap. With it off, a fade in ends on the edge and a fade out starts there. It starts on for soft cuts, so a layer begins to show 2 beats before its clip, is half in on the edge, and is full 2 beats after. It starts off for hard cuts.

On a layer whose presets change on each timeline clip, the cut in also sets how the preset changes where two clips touch. A soft cut in blends the old preset into the new one over the layer's **soft cut length** (on its Milkdrop Preset page), so one picture morphs into the next; a hard cut or none switches at once. A clip after a gap always starts its preset at once, since the layer is coming in from nothing. If you move the playhead into a clip past the end of its blend, its preset starts at once.

When two touching clips on one layer have different opacity, the layer glides from one to the other instead of jumping, whatever their cut. Under **Glide** on the same page, **length** sets how long that takes (4 beats to start with; 0 jumps), and **length in** counts it in beats, bars, or time, with the same lengths as the fades. A rise ends on the clip edge, so a drop still lands on its marker, and a fall starts there.

### Recording a take

You can also perform the timeline live, bringing layers in and out by hand as the song plays:

1. **Arm** the rows you want to record, with their arm buttons or A on a row. A layer that is off or locked has to be turned on or unlocked first.
2. Press **R** (or click the red-dot record button) to start recording; playback starts with it.
3. With the strip focused, press a layer's **number key**, or click its number on the strip, to bring it in or drop it out in time with the music. The number is lit green while the layer shows.
4. Press **R** again to stop.

Only armed rows are recorded, and each take is a single undo step. A layer that [follows its stem](#layers-that-follow-their-stems) gets its own clips as the take starts, and goes back to following if the take changes nothing. Starting a take ends solo, so you can see what you record. The other layers look as they do in normal playback. A layer in the take shows at its clip's opacity and steps on and off without fades until you stop, so you see each press as you make it. Those layers, and the others, cannot be turned on or off until the take stops; text layers can. If your presses land late or early, see [Markers and recorded clips land late](#markers-and-recorded-clips-land-late).

### Song markers

**Song markers** map the structure of the song: the drop, the chorus, the breakdown. Press **Ctrl+Enter** to drop one at the playhead, or right-click the time ruler or anywhere on a timeline row, clip or gap, and choose **Drop song marker > At playhead** or **Drop song marker > Here** (where you right-clicked). Markers dropped while the song plays allow for your tap latency (see [Markers and recorded clips land late](#markers-and-recorded-clips-land-late)). Click a marker, on the time ruler or in a gap on a row, to select it and move the playhead to it. Over a clip, a click selects the clip instead.

Markers pay off in three ways: clips snap to them, you can jump between them, and Generate timeline builds its arrangement around them. Every marker inside the song gets a visible change, whatever its type: usually layers coming in or out, and where only one layer can play, a new preset or, in stack mode, a step in opacity. The one exception is a split project with a single layer whose presets do not change on each clip, which has nothing to change.

Each marker starts a section that runs to the next marker, or to the end of the song. The first marker you drop also adds a plain one at 0:00, so the song opens with a section too; you can change its type and intensity or delete it like any other, but not move it. A marker's **type** says what kind of section it is. Set it on **Timeline > Song Markers** or from the marker's right-click menu, or right-click where a section starts and choose **Drop section here**:

| Type | What Generate timeline does |
| --- | --- |
| `-` | A plain section. How busy it is follows how loud the music is there. |
| intro | One layer, joined by a second as it goes. |
| verse | Two or three layers, changing slowly. |
| build | Rises from one layer to the full stack, brightening as it goes. |
| chorus | Three layers, with an accent on one in stack mode. |
| drop | Three or four layers, changing fast, with an accent on one in stack mode. |
| breakdown | One or two layers. |
| bridge | Two or three layers, led by a different layer than before. |
| outro | Winds down from two layers to one. |

A build works best straight before a drop or a chorus:

```
thin >>>>>>> FULL | FULL ----------
build              drop
```

Back-to-back markers of one type make one longer section. Three build markers in a row give one build that rises across all three, and two outro markers one wind-down; each marker in between is still a point where layers and presets change, and keeps its own intensity. Layer counts are for normal **density** and intensity, and depend on how many layers you have; denser or sparser settings move them up or down by about one. You do not have to give every marker a type: plain ones still cut the arrangement.

A marker also has an **intensity**, so a small first chorus and a huge last one need not look alike. Plain markers have one too:

| Intensity | Layers | What it looks like |
| --- | --- | --- |
| very calm | 1 | One layer, below full opacity. |
| calm | 1 or 2 | Below full; the second layer further back. |
| normal | 1 to 4 | One layer leads at full and the rest sit back, at half to most of full. |
| intense | 2 to 4 | Two layers at full, the rest close behind. |
| very intense | 3 or 4 | Three layers at full. The only time most of the stack is. |

These are for four layers; with six or more, very intense can use five. In a build, a calm marker lowers the rise for its stretch and the next marker carries on from where the build has got to. Under the split layout every layer shows at full opacity, so there intensity sets how many layers play and how often they change; see [Split mode](#split-mode).

Set it with the **intensity** dropdown on a marker's row on **Timeline > Song Markers**, by pressing **I** on the row, or from **Intensity** in the marker's right-click menu. It takes effect the next time you generate.

**Moving a marker.** Drag it left or right on the timeline strip, by its line on the time ruler or in a gap on a row. Where a clip covers the line, a drag moves the clip, so use the ruler. The line thickens under the pointer, and a label shows its time and type as you drag. It lands on the nearest beat or bar while the strip snaps to them (hold **Alt** to place it freely; see [Snapping](#snapping)), and stays between the markers either side of it. Clip edges sitting on the marker move with it, on every layer (see [Moving clips with markers](#moving-clips-with-markers)). Esc during the drag puts it all back. The playhead stays where it is. Markers do not drag while the timeline is locked or recording.

To set an exact time, use **Timeline > Song Markers**, where each row shows a marker's **time**, **type**, and **intensity**. Click the time to move the playhead there. Double-click it to type a new time, as minutes and seconds (`1:04.25`) or plain seconds (`64.25`), then press Enter; Esc keeps the old one. The marker goes exactly where you typed, whatever snap is set to, and stays between the markers either side of it. The marker at 0:00 cannot move, by typing or dragging.

#### Moving clips with markers

Generate timeline starts each section's changes on its marker, so when you correct a marker the cuts on it should usually follow. **Move clips with song markers** does that, for dragging and for typed times. It is on to start with. Turn it off in the menu of the strip's **grid** button, or with **move clips with markers** on **Timeline > Beat / Bar Grid**, to move a marker by itself.

Only clip edges on the marker move, not ones close to it. An edge stops where its clip would get too short or reach the next clip, and the marker carries on without it. A message says how many edges moved, and Ctrl+Z puts the marker and clips back together. A locked layer's own clips stay put. Dropping a new marker near an old one, and **Snap song markers**, never move clips.

On the timeline strip, each section with a type shows its name on the time ruler when there is room, and a tint on its rows that is fainter the calmer it is and stronger the more intense.

Projects saved with the marker types of earlier versions (begin, sustain, crescendo, diminuendo) do not open. The message names the marker; change its `type` in the project's `project.yaml` to one of the types above, or to `standard` for a plain marker.

Press H on the Song Markers page for this list in the editor.

![Song Markers page](images/song-markers.png)

### Beats and bars

Cleave detects the beat and bar grid when it first prepares a song. On **Timeline > Beat / Bar Grid**, under the headings **Snapping** and **Bars**:

- **placement snap** puts clips and markers on the nearest beat or bar as you place or drag them. It is off in a new project; leave it off if detection got the song wrong.
- **snap to song markers** catches dragged clips on song markers. It is on in a new project.
- **move clips with markers** takes clip edges along when you move the song marker they sit on (see [Moving clips with markers](#moving-clips-with-markers)). It is on in a new project.
- **bar grid** draws the bars over the strip's rows, and adds a lane of bar numbers under the time ruler, which you can click to seek as you do the ruler. Zoom in to see the beats between bars; zoomed out, only every second, fourth, or eighth bar (and so on) is drawn.
- **bar phase** shifts the grid, and the clips with it, by one beat, for when the downbeat has been detected in the wrong place. Set it before you record, if you can, so new clips land on the right bars. A locked layer's own clips stay put. Ctrl+Z undoes it, clips included.

The first four are also in the menu of the strip's grid button (see [Snapping](#snapping)).

**Snap song markers** on this page moves the markers you have already placed to the nearest beat or bar, which helps when you dropped them with placement snap off. The dialog says how many will move, and how many will merge because they land on the same time. Markers before or after the detected beats stay put.

For bulk clean-up of clips, use **Snap clips** on this page, **Snap clips to markers** at the foot of the Song Markers page, and **Set cut type on clips** on the Clip Cuts page. All three leave out locked layers, and the dialog names them.

---

## Layout: stack or split

The **Layout** page decides how your layers share the frame. Its **mode** is one of two:

- **stack**: layers lie on top of one another, front to back in the Layers list. Each layer's blend mode and opacity, set on the [Mixer](#mixer) page, decide how it combines with the ones below.
- **split** (how a new project starts): the frame is divided into regions, one per visible layer that is not a [placed layer](#placement), using a pattern such as strips, bars, radial slices, or a flowing plasma. As the timeline, or [layers that follow their stems](#layers-that-follow-their-stems), bring layers in and out, the regions resize to make room. Each layer fills its own region at full strength, so blend mode and opacity no longer apply to it: they are left off its Mixer card, and the clip rows on the timeline leave them out. Your settings are kept for when you switch back to stack. This is why a project can look brighter in split than in stack, where you may have lowered opacity to keep the layers from washing out.

Layout sits at the top of the navigator, with its current mode after its name, such as **Layout: SPLIT**. To switch mode, click the icon left of its lock (stacked sheets on blue while stack, side-by-side panels on magenta while split), click the same icon beside the lock at the top right of the Layout or Mixer page, use the Layout row's right-click menu, or choose **Layout** in the preview's right-click menu.

Layout lists **Mixer** in both modes, then the pages for its current mode: **Washout Guards** while it is stack, **Regions** while it is split.

The Layout page itself holds the mode and the lock.

### Mixer

The **Mixer** page shows every layer on one card, in the same order as the navigator, so you can balance them against each other, then an [Output](#output) card for the finished frame, set off from them by a solid band. The **blend mode** and **opacity** columns are named on a narrow row above the cards, ruled off from them by a line, which stays in view as the cards scroll, with an **audio** button at its right end (see [Audio controls](#audio-controls)), and each layer card has two lines:

- A drag handle and the layer's number and stem (with an icon if it is a [placed layer](#placement)), then its **blend mode** list, then its **opacity** fader, marked with a drop: a thin rail filled in the layer's colour (the same as its row on the timeline) with a handle, also in the layer's colour, at the current opacity. Hover or drag it to see the percentage. The handle is what tells the fader apart from the meters below it. The layer's name dims while the layer is not on screen; hover it to see [why](#is-a-layer-on-screen).
- **S**, **M**, and **FX**, then two meters: the stem's **audio** level under the blend mode, marked with a speaker, and the **light** the layer adds under the fader, marked with a light bulb.

![The Mixer with its audio controls showing](images/mixer.png)

To give every layer the same blend mode or opacity at once, click the **blend mode** or **opacity** heading (left or right click; it lights up under the pointer) and point at **Set all to**. Blend mode lists every blend mode, and opacity lists 0%, 25%, 33%, 50%, 66%, 75%, and 100%; the value every layer already shares is ticked. Locked layers are left alone, and a locked Layout leaves them all alone. Setting every layer to 0% and then raising them one at a time is a quick way to bring layers in from nothing.

**Blend mode** controls how a layer combines with everything beneath it. There are seven:

- **colour** (the default) keeps stacked layers vivid. Overlaps still glow, but each pixel takes its colour mostly from the strongest, most colourful layer there, and a layer on its own keeps its exact colour. The other modes work on each colour channel separately, so as layers pile up the colours drain towards a pale grey.
- **screen** is the plain overlay, the classic Milkdrop look: black is see-through and overlaps brighten.
- **add** gives hotter overlaps that burn out to white. Good for drums.
- **lighten** keeps whichever layer is brighter, so overlaps never get brighter than either layer on its own.
- **multiply** darkens the layers beneath it: white leaves them alone and black blacks them out. On the bottom layer it shows nothing, since there is nothing beneath it to darken. Lowering its opacity fades the darkening away.
- **difference** inverts colours where bright layers overlap, for a psychedelic look.
- **solid** covers the layers beneath it, black included. Use it for a [placed layer](#placement), or lower its opacity to let what is behind show through evenly.

Highlight a card to see every mode described in the help column. Colour applies in stack and on placed layers; a layer in a split draws as screen.

**Opacity** sets how strongly the layer shows, down to 0% for hidden. Drag the fader's handle, or click anywhere along the fader, to set it, or select the card and press Left/Right (1%) or PgUp/PgDn (10%). Double-click the card, or press Enter, to type a value.

The two meters show what the controls are working with. The **audio** meter (green) is how loud the layer's stem reaches its preset at the playhead, with any mix blend added and its [audio gain](#layers) applied, so you can see which layers have something to react to; it empties while playback is paused. Gain is set on the [audio controls](#audio-controls) line or the layer's own page, and the meter moves as you change it. When the gain pushes the level past full scale, the meter pins full and its right end lights yellow, staying lit for a second after the level drops back. projectM does not clip, so nothing breaks, but waveforms can grow until they run off the frame; lower the gain if that is not the look you want. The **light** meter is how much brightness the layer adds to the frame right now: its picture's average brightness times the opacity it is shown at, effects and the timeline included. Two layers at the same opacity can add very different amounts of light, and this meter is the quickest way to find the one washing the frame out. A thin tick holds the recent peak for a moment before it falls. A red line marks the highest the meter has read and stays there, so after a playthrough you can see which layer hit hardest; right-click the meter (its bulb or its bar) and choose **Reset this peak** or **Reset all peaks** to clear it. The red line keeps its place when you leave the Mixer page and clears only when you reset it; hover the meter to read it, such as `max 87%`. Hover over either meter to see what it shows; when the visual limiter is dimming a layer, hovering the card also says how much opacity it is taking off, such as `limiter -28% opacity`, updated once per half second.

To change the layer order, drag the handle in front of a card's number (or the number itself) up or down, the same as a layer row in the navigator. Press Esc while dragging to put the layer back. A locked layer's handle cannot be dragged.

**S** (solo) shows only this layer; press it again to bring the others back. **M** (mute) turns the layer off, and lights yellow while it is off. It is the same switch as the layer's power icon in the navigator and on the timeline strip, so a muted layer stays out even when its stem plays or it has a clip at the playhead. **FX** opens the layer's Effects page, where its Cleave Effects are.

Keys on a selected card: Left/Right and PgUp/PgDn for opacity, B and Shift+B for the next and previous blend mode, S for solo, M (or E) for mute, and A to show or hide the audio controls.

#### Audio controls

Click the **audio** button at the right end of the headings row, or press A on a card, to give every card a third line for what its preset hears: a **gain** fader, marked with sliders, under the audio meter, and a **mix** ([mix blend](#layers)) fader, marked with two arrows joining, under the light meter. Hover or drag a fader to see its value, such as `Audio gain: 1.50`; gain runs from 0 at the left end to 5.0 at the right. Drag a fader, or click anywhere along it, while you watch the preset respond; the audio meter rises as you raise the gain or blend in more of the mix. The faders stay put while Layout or the layer is locked. A layer that follows the full mix leaves mix greyed out. Click **audio** again (the button is lit blue while the line shows), or press A, to hide the line. Right-click **audio** for the same switch as a menu item. The project remembers whether the line is showing.

Under split the headings row holds only **audio** unless there is a placed layer, and the cards of layers in the split stay two lines: the gain and mix faders sit on the second line, under the meters.

The clip under the playhead can change a layer. A yellow tick on the fader shows the opacity the layer actually has at the playhead (its opacity times the clip's level). A `*` after the blend mode, as in `add*`, means the clip uses another blend mode. Hover over the card to see both.

The Layout lock and the layer's own lock both stop the card being changed. Solo still works while a card is locked.

While the Layout is split, each layer fills its own region at full strength, so the cards leave out the blend mode and opacity, and their headings go (your settings are kept for stack). A [placed layer](#placement) sits over the regions, so its card keeps both, and **Set all to** changes only placed layers. The audio and light meters move up to the first line in their place. Solo, mute, FX, and the meters still work. The light meter shows how bright the layer's own picture is, at full strength, however small its region, so a layer with a quarter of the frame can still read full. It measures the whole picture, not only the part its region shows, and reads empty while the layer has no region. The Output card's regions bar shows how much of the frame each layer holds.

#### Output

The last card, **Output**, shows what the finished frame looks like after the Washout Guards, before [Post-FX](#finishing-touches-post-fx) (mirror, bloom, colour, and fade) and the overlay cards. Its one switch, **M**, mutes the guards; the guards' settings are on [Washout Guards](#washout-guards).

Each bar starts with an icon so you can tell them apart at a glance: squeezing arrows for the limiter, a light bulb for light, a gauge for drive, and tiles for regions. The limiter figure sits right above its bar.

| Reading | Where | What it tells you |
|---|---|---|
| Limiter figure (stack) | under blend mode, first line | How much opacity the visual limiter is taking off the layers, such as `-28%`, or `limiter off` when it is not running. It is averaged over each half second and updated once per half second so you can read it. A background layer, which gives way first, can lose more than this, and the leading layer less |
| Light | under opacity, first line | How bright the frame is on average. The meter and its peak tick move with every frame, and a red line holds the highest it has read until you right-click the meter and choose **Reset this peak** or **Reset all peaks**; hover it for the percentage, averaged over each half second and updated once per half second so you can read it |
| Limiter bar (stack) | under blend mode, second line | The same cut as a bar that grows from the right with every frame, like a compressor's gain reduction meter, full when the layers have lost all their opacity |
| Drive (stack) | under opacity, second line | How much of the frame is washed out before the limiter dims it, which is what the limiter reacts to, against its threshold in yellow. The part past the line shows in orange |
| Regions (split) | under blend mode, first line | How much of the frame each layer holds, in its timeline colour. Hover over it for a list of every layer that holds part of the frame, with its share |
| Washout lamp (stack) | before Output, first line | Lights red while more of the frame than the visual limiter's threshold is bright but has lost its colour, even after the limiter, the pale wash stacked layers pile up to, and stays lit for a second so you catch it. Hover it for the share of the frame washed out, averaged over each half second and updated once per half second so you can read it |
| Hot lamp (split) | before Output, first line | Lights red while more than a sliver of the frame is near white, and stays lit for a second so you catch it |

Use it to tune the stack. If the drive sits past the threshold and the limiter works hard through most of the song, the layers are too bright together: lower their opacity, or pick a gentler blend mode, rather than leaning on the limiter. If the washout lamp keeps lighting, the layers are piling up to a pale wash even where the limiter lets them through: lower the opacity of the brightest layers (their light meters show which), pick a gentler blend mode, or raise chroma boost to win back colour. The guards keep a stacked frame from reaching white, which is why stack has a washout lamp instead of the hot lamp split uses. **WG** opens the Washout Guards page, as does Enter or a double-click on the card. **M**, in line with the layer cards' mute buttons, mutes all the guards at once, the same switch as the on/off icon on the Washout Guards row in the navigator, and lights while they are off: mute them to watch the meters with the layers stacked raw, then unmute, and each guard comes back as it was. It does nothing while Layout is locked. **FX**, in line with the layer cards' FX buttons, opens Post-FX on its first page, Mirror, where the tabs lead on to the other effects on the finished frame.

While the Layout is split the Washout Guards stand down, so the card leaves out WG, M, and the limiter. Its first line holds the hot lamp before Output, then the regions bar, then the light; the second line keeps FX.

### Washout Guards

While the Layout is stack, its **Washout Guards** page holds what keeps bright layers from piling up to flat white, which only happens when layers lie on top of one another, and a boost to win back the colour that takes:

- **visual limiter:** works like an audio compressor for washout, dimming the layers when too much of the frame turns bright and grey and letting them recover afterwards. It reads the same washout as the Mixer's washout lamp, after the other guards have done their work, so a busy but colourful frame is left alone. Its **threshold** is how much of the frame may wash out before it acts (45% in a new project), and the Mixer's washout lamp lights when the frame passes it. Lower it to guard harder, or raise it to let more of the stack's glow through. In a timeline made by **Generate timeline**, background layers give way first and the leading layer least. The Mixer's [Output](#output) card shows how hard it is working.
- **highlight rolloff:** compresses highlights so stacked layers do not clip to flat white. A highlight comes down in lightness and keeps its hue and colour, so it turns a deeper colour instead of a darker grey; it gives up colour only where the screen cannot show it. A gentle rolloff of its own always fits the finished picture to the screen, in every layout; this one adds to it, and is the one you tune.
- **chroma boost:** increases colour intensity, to win back saturation that stacking layers drains out. It is off in a new project.

The **enabled** row under **General**, at the top of the page, switches all three at once, as does the on/off icon on the Washout Guards row in the navigator (or E on the page). Turn the guards off to see the layers stacked raw; each guard keeps its own setting, so turning them back on restores them as they were.

None of these run while the Layout is split. Each pixel of a split is a mix of the layers that meet there, never brighter than the brightest of them, so there is nothing to pile up, no colour lost to win back, and dimming a layer would only darken its region. Their settings are kept, and come back when you switch to stack.

### Regions

While the Layout is split, its **Regions** page holds the shape of the split and how it changes. Under **Shape**:

- **pattern:** the shape of the regions: strips, bars, radial, checker, or plasma. Radial cuts the frame into slices from the centre, sized so that each covers the same area whatever the shape of the video. Checker gives every layer the same number of tiles.
- **density:** how many times the pattern repeats across the frame. At 1.0x each layer gets a single region. Checker may use more tiles than that, to keep them close to square. Plasma starts at 5.0x and the other patterns at 1.0x: changing the pattern moves density to its starting value, unless you have set your own.
- **invert:** reverses the order in which layers are given regions.
- **seed** (plasma only): pick a different plasma shape.
- **feather:** how soft the edges between regions are, from hard lines at 0% to the most overlap at 100%. A new project starts at 40%.

Under **Transition**, set how long the regions take to wipe when a layer comes in or goes out:

- **transition in:** what the length is counted in. beats (the default) and bars follow the song's tempo, so a wipe keeps time with the music; time counts in seconds. Switching keeps the length as close as it can.
- **transition:** 1/4, 1/2, 1 (the default), 2, 3, or 4 beats; 1/2, 1, 2, or 4 bars; or 0.0 to 5.0 seconds. 0 is instant.

Placed layers, and every layer in stack, fade by their [cuts](#cuts-and-fades) instead. Wipes play only as the song plays: when you seek, move the playhead while paused, or turn a layer on or off while paused, the frame shows the new regions at once.

---

## Credits cards and text (Overlay)

The **Overlay** puts words on the video: a credits card with the track title and artist, a label, a caption, or a few lines of lyrics. A new project starts with one card, **Card 1**, which shows the track title near the start of the song and the credits at the end.

![A credits card held on screen with preview](images/overlay-card.png)

### Text layers

Words live in **text layers**, listed under **Overlay** in the navigator, much as your visuals live under **Layers**. One text layer can hold many **clips**, such as one for each line of a verse. Each clip has its own words and times, and all of them share the layer's look, place, and animation:

- For more words in the same look and place, add a **clip**.
- For another look or place, or for words on screen at the same time as others, add a **text layer**.

A text layer that shows a title above its words is a [card](#cards).

Text follows its own times, whatever clips the other layers have on the [timeline](#the-timeline).

To add your first text:

1. Move the playhead to where the words should appear.
2. Open **Overlay** and choose **Add text layer**. You can also right-click the Overlay row and choose it there, or click the green **+** after the text layers' [tabs](#page-tabs).
3. Choose the **type**: **text** for plain words, or **card** for a title with words under it.
4. Type the words, and the title on a card, then choose **Confirm**. Tab moves between the boxes. Shift+Enter starts a new line in the words. Cancel adds nothing.

The dialog opens on the type you added last.

New text layers are named **Text 1**, **Text 2**, and so on, and cards **Card 1**, **Card 2**, and so on. They go at the end of the list, behind the ones before them. The first clip runs for 5 seconds from the playhead. Text starts in the middle of the frame, and a card in the bottom left. The layer's page opens so you can change it. The page has the layer's switch at the top, then one clip's settings, then the ones every clip shares:

| Heading | What you set |
| --- | --- |
| General | Whether the text layer is on, and its **type**, text or [card](#cards). Off hides all its clips. |
| Clip | One clip: which one you are editing (**2 of 5**), its words, its title on a card, and when it starts and ends. Step **clip** to go to another, or double-click it to type a number. **Add clip** and **Delete clip**, which asks first, are here too. |
| Shared by every clip on this text layer | A label: everything from here down applies to every clip. |
| Placement, Text wrapping | Where the text sits, how big it is, and where long lines break (see [Placing text](#placing-text)). |
| Animation | How each clip comes on and goes off: fade, slide, wipe, cascade, and more. **duration** is how long that takes (0.8 seconds unless you change it), and **easing** is how it speeds up and slows down: **linear**, **smooth**, **cubic**, **expo** (the default, fast then settling), or **back** (overshoots a little, then settles). When a clip is on screen for less time than the animation takes, it speeds up to fit. |
| Title | On a card, the title's colour, background, font, size, and the gap under it. |
| Text | Font, size, colour, and background, and **align**: which side the lines, and the title, line up on. |
| Background, Border | The panel behind the words. While you set the border, the outline and handles on the preview hide so you can see it; point at the text to bring them back. |

Click a text row to edit it, or a colour swatch to pick a colour with a live preview. The page shows the clip selected on the strip, or else the one at the playhead or nearest it. **Add clip** starts the new one at the playhead, or in the next gap when another clip is there.

Text normally appears only at its set times. Turn on **preview** (the icon on the Overlay row or in an Overlay page's title, or V on the Overlay page) to hold every text layer on screen while you work. A clip also stays on screen while its own page is open, until the song plays through it, when you see its animation instead.

To go from one text layer to another, use the tabs under the inspector title, the list on the **Overlay** page, or the rows in the navigator, which say how many clips each one holds. To arrange them, use the navigator rows:

| Do this | To |
| --- | --- |
| Drag a text layer's row up or down, or press M, move it with Up/Down, and press M again | Change which one is in front. The top row is in front of the ones under it. Esc puts it back. |
| Right-click the row, then **Rename** | Give it a name of its own. The name shows only in the editor. |
| Right-click the row, then **Duplicate** | Make a copy with the same look, place, and clips, right after it in the list. |
| Choose **Delete text layer** at the bottom of its page, or right-click the row, then **Delete**, or press Delete on the row | Remove it and all its clips, once you confirm. The numbered ones after it move down by one, so deleting **Text 2** makes **Text 3** the new **Text 2**. Names you typed stay as they are. Ctrl+Z brings it back. |

### Cards

A card is a text layer with its **type** set to **card**. Each clip's title sits above its words, in a style of its own, and the two animate as one: with the **cascade** animation the panel comes in first, then the title's background, the title, and the words. Everything else works as it does for any text layer, so a card can hold several clips too, such as a run of credits that share one look.

You can turn any text into a card, or a card into plain text, with **type** at the top of its page. The layer stays where it is. If you have not changed its look, it takes the usual look of its new type; once you have styled it, it keeps yours. A numbered name follows the type, so **Text 1** becomes **Card 1**. Changing to text keeps the titles for when you change back. Leave a clip's title empty to show only its words, or its words empty to show only the title.

A new project has one card, **Card 1**, in the bottom left. It has two clips of 30 seconds each; change their words to suit:

- **Your Track Title**, from 5 seconds in, for the track's title, artist, and album.
- **Credits**, at the end. It finishes on the song's last whole second, so its animation is over before the music stops.

A clip that does not fit is left out: a song under 65 seconds has no Credits clip, and one under 35 seconds starts with an empty card. For credits in another place or look, add another card.

### Placing text

With a text layer's page open, drag the text on the preview. This moves every clip in the layer. It works like a [placed layer](#drag-it-on-the-preview), with these differences:

| Do this | To |
| --- | --- |
| Drag inside the text | Move it. |
| Drag a corner | Scale it all: text, padding, and border. The lines break in the same places. |
| Drag the left or right side | Turn **wrap text** on and set the width. Longer lines wrap to fit. |

Text snaps to the same lines as placed layers, and to the edges of placed layers and other text, so you can line one up with another. Alt, Esc, and the arrow keys work the same way too.

The same settings are on the page. Under **Placement**:

| Setting | What it does |
| --- | --- |
| x, y | Where the middle of the text sits across and down the frame. It can hang off an edge, up to its middle. |
| scale | The size of the whole thing, from 25% to 400%. |

Under **Text wrapping**:

| Setting | What it does |
| --- | --- |
| wrap text | On holds the text to the wrap width and breaks longer lines to fit; off makes it as wide as its longest line. |
| wrap width | How much of the frame's width the text covers. Dimmed while wrap text is off. |

The first time you turn **wrap text** on, wide text wraps at 40% of the frame, and narrower text keeps its width. After that Cleave remembers the width, so you can turn wrapping off and on again without setting it each time.

The grid button at the right of the **Placement** heading opens the same [placement grid](#placement-grid) as a placed layer has, without Full frame. Clicking a square moves the text there.

When its words or scale change, text grows away from the edges it is near. A card in the bottom right corner grows up and to the left, so it stays in its corner, and one in the middle grows evenly.

Text covers the same share of the frame in the preview and at any render size. Its font sizes, padding, and border are in pixels on a 1080p frame, so they double at 4K. The Overlay lock covers placement as well.

### Text on the strip

Each text layer has a row on the [timeline strip](#reading-the-strip), above the other layers and in the same order as in the navigator. The row shows its name and a **power** icon that turns it on or off. Its clips show their words, after the title on a card; point at one to read the whole line. Clips on one row can touch but not overlap.

| To do this | Do this |
| --- | --- |
| Add a clip | Double-click a gap, or right-click it and choose Add clip here, then type the words, and the title on a card. Point at a gap for a reminder. |
| Change a clip's words | Double-click it. To change a card's title, right-click it, then **Edit title**. |
| Move it, or change when it starts or ends | Drag it, or drag either end. |
| Split it at the playhead | Ctrl+K. Both halves keep the words and title. |
| Delete it | Press Delete, then confirm. |

Selecting, rolling a join, copying, pasting, and [snapping](#snapping) work as they do for [layer clips](#editing-clips), including Alt to ignore snap. A selection holds layer clips or text clips, not both, and text clips paste only onto text rows. Right-click a clip or a gap for the same edits, along with the row's own items such as Rename and Duplicate.

The Overlay lock protects text rows, and the timeline's lock does not. Generate timeline, Fill all rows, Snap clips, Set cut type, recording a take, and moving a song marker all leave text alone.

Undo brings deleted text back with its look, but does not step back through changes to the look, such as font and colour. The Overlay lock covers all of this.

The bundled font covers Latin, Greek, Cyrillic, and Arabic letters and music notes. Emoji and other scripts, such as Chinese, Japanese, Korean, Hebrew, and Thai, show as boxes.

---

## Finishing touches (Post-FX)

**Post-FX** are finishing effects applied to the combined picture, each with its own on/off switch. They are all off in a new project. They are listed in the order they are applied.

| Effect | What it does |
| --- | --- |
| Mirror | Reflects the picture into a symmetric pattern, or turns it into a kaleidoscope. |
| Bloom | A soft glow around the bright parts of the picture. |
| Colour | Grades the picture's brightness, contrast, and colour. |
| Fade | Fades up from black at the start of the song and down to black at the end. |

Mirror folds the picture onto itself for a symmetric, mandala-like look. It works on the finished picture, after the Washout Guards and before bloom, the fade, and the overlay cards, so bloom glows around the mirrored shapes and the cards are never reflected. Turn it on with the icon on its navigator row, **enabled** on its page, or E, then pick a **mode** under **Pattern**:

| Mode | What it does |
| --- | --- |
| horizontal | The left half mirrored onto the right (the default). |
| vertical | The top half mirrored onto the bottom. |
| quad | The top-left quarter mirrored into all four corners. |
| kaleidoscope | A wedge from the centre of the picture repeated around it, like a kaleidoscope. |

In horizontal, vertical, and quad, **flip** under the mode keeps the other side instead: the right half, the bottom half, or the bottom-right quarter. In kaleidoscope, **segments** and **zoom** take its place under **Pattern**, and a **Turn** heading adds **rotation** and **spin**:

| Setting | What it does |
| --- | --- |
| segments | How many wedges repeat around the centre, from 2 to 16 (6 to start). Few keep more of the preset's shapes; many make a busier pattern. |
| zoom | How close the kaleidoscope looks into the centre. Above 100% it repeats the busy middle; below, it takes in more of the picture. |
| rotation | Which slice of the picture the kaleidoscope repeats, like turning its tube: the pattern changes while its shape stays put. |
| spin | Keeps turning the kaleidoscope, in degrees a second; below zero turns the other way. It follows the song's time, so the render matches the preview. |

Many Milkdrop presets swirl out from the centre of the screen, which is where the kaleidoscope folds, so they make strong patterns. A spin of a few degrees a second keeps the pattern moving without fighting the preset's own motion; if the middle of a preset is too busy, raise the zoom.

Bloom makes waveforms, sparks, and bright shapes spill light into the dark around them, for a hazier, more luminous look. It works on the finished picture, after the Washout Guards and before the fade and the overlay cards, so the guards do not fight it and the fade still takes it to black. Turn it on with the icon on its navigator row, **enabled** on its page, or E. Under the **General** heading that holds that switch, its settings sit under two more: **Glow** for what glows and how far (threshold and radius), and **Mix** for how the glow is laid back over the picture (strength and blend).

| Setting | What it does |
| --- | --- |
| threshold | How bright a part of the picture must be to glow. Many presets are bright already, so the default of 60% keeps the glow on the highlights; lower it for a softer, all-over haze. |
| radius | How far the glow spreads, as a share of the picture height, so a small preview and a full-size render glow alike. |
| strength | How bright the glow is; over 100% it outshines the light it comes from. |
| blend | **screen** (the default) lightens without burning bright areas to white; **add** is hotter and can clip. |

If a bright preset turns to a white wash with bloom on, raise the threshold or lower the strength, or keep the blend on screen.

Colour grades the finished picture, to give a whole video one look or to bring presets with clashing colours into one palette. It works after bloom, so the glow is graded too, and before the fade and the overlay cards, so the cards keep their own colours. Every setting starts neutral, so switching it on changes nothing until you move one; switch it off and on again to compare before and after. Turn it on with the icon on its navigator row, **enabled** on its page, or E. Under the **General** heading that holds that switch, its settings sit under three more: **Light** for the whole picture's brightness and contrast, **Colour** for saturation, hue, and temperature, and **Tones** for the shadows, midtones, and highlights on their own.

| Setting | What it does |
| --- | --- |
| brightness | Brighter or darker, from half as bright at -100% to twice as bright at +100%. Black stays black, so a dim preset brightens without turning grey. |
| contrast | Darks darker and lights lighter; below zero, a softer, flatter look. |
| saturation | How strong the colours are: 100% as they are, 0% black and white, up to 200% more vivid. |
| hue | Shifts every colour round the colour wheel, from -180 to +180 degrees, while greys stay grey. |
| temperature | Warmer (toward orange) or cooler (toward blue). |
| shadows | Raises or lowers the darkest parts. Above zero the blacks turn grey, for a faded, filmic look. |
| midtones | Brightens or darkens the middle tones, leaving black and the brightest parts nearly where they are. |
| highlights | Brightens or dims the bright parts, with black left as it is. |

Most Milkdrop presets are bright, saturated shapes on black, so small moves go a long way. To brighten a dim preset, try midtones or brightness before shadows, which greys the black background. A preset that is already vivid can band or clip above 100% saturation. To tame one that burns to white, lower the highlights.

Highlight rolloff, chroma boost, and the visual limiter, which deal with stacked layers piling up, are on the Layout's [Washout Guards](#washout-guards) page.

Every setting on these pages is described in the help column.

---

## Watching your show

### The preview

The preview shows the live output at your video's aspect ratio. Right-click it for quick options:

![Right-click menu on the preview](images/preview-menu.png)

- **Play** or pause.
- **Solo layer** to isolate one layer.
- **Layout** to switch between stack and split.
- **Preview quality** (see below).
- **Grab still** saves the current frame as an image in the project's `captures` folder.
- **Play full screen** and **Full screen editor**.

### Playing and moving through the song

| Key | What it does |
| --- | --- |
| Space | Play or pause. |
| Shift+Left / Shift+Right | Skip 2 seconds. |
| Ctrl+Left / Ctrl+Right | Skip 30 seconds. |

While the preview is focused and shows a [placed layer](#placement)'s box, Shift+Left and Shift+Right move the box instead.

You can also click the transport bar's rewind and forward buttons (click for 10 seconds, Shift+click for 2, Ctrl+click for 30, hold to seek quickly, double-click for the start or end), drag the time in the transport bar, or click the timeline strip's ruler.

### Full screen

- **View > Play full screen** (Ctrl+F) shows only the output, across the whole screen, with no editor chrome. Space still plays and pauses, and Esc returns to the editor.
- **View > Full screen editor** (F11) fills the screen with the editor.

### Preview quality

Running several Milkdrop layers at once is demanding. With a graphics card, the default **Full quality** runs smoothly and you can leave it alone. Without one (Cleave then draws on the CPU), the preview can stutter, so choose a lighter quality from **View > Preview quality**, or from the preview's right-click menu:

| Quality | What it does |
| --- | --- |
| Output | Every layer at the final video size, for judging exactly how the render will look. |
| Full quality | Every layer at its displayed size. The default. |
| Balanced | Top layer at full size, lower layers smaller. |
| Performance | Smaller layers. |
| Ultra performance | Smallest layers, lightest load. |

On first launch, Cleave checks for a graphics card. If it finds none, it asks whether to set the preview quality to **Performance**. Choose **Use Performance** for a smoother preview, or **Keep Full quality** to leave it. It asks only once; you can change your mind in the View menu at any time.

To see how smoothly the preview is running, turn on **View > Show FPS**, also **show FPS** on Settings > General. The number of frames Cleave draws each second shows in the top right corner of the preview, so you can watch it change as you try each quality. It hides when the preview is too small for it and in Play full screen, and is never part of a render or a grabbed still.

For more detail, press F3 for the frame timer, or turn on **frame timer** in **Settings > Dev Tools**. It lists how long each part of a frame takes, on the processor and on the graphics card, then the window, preview, and picture sizes and whether vsync is on. A **GPU n/a** heading means your graphics driver does not report times.

Preview quality never affects the render, which always runs at full quality and full frame rate.

Milkdrop presets can look different at different sizes. Many draw dots, sprites, and blur at a fixed size in pixels, so in a small preview they fill more of the frame and can look much brighter, even washed out to white, while at 1080p or 4K the same preset can look darker and sparser. Before you render, switch to **View > Preview quality > Output** to see presets as they will look in the video.

### Rendering precision

Cleave draws every layer, the mix, the Washout Guards, and Post-FX at 16 bits per colour channel, in the preview and the render alike. Presets draw their trails at 10 bits, so gradients stay smooth and fades reach black cleanly, and bright stacked layers keep their detail past white instead of clipping. A gentle rolloff then fits the finished picture to the screen, and a fine grain, too faint to see as grain, keeps gradients from banding in the 8-bit video.

This needs a graphics card. Without one, or on one that cannot draw 16-bit buffers, Cleave draws at 8 bits and tells you once. **Settings > General > high precision rendering** shows **auto (8-bit)** then. On weak integrated graphics that stutters, set it to **off** to draw at 8 bits, at the cost of some banding and harder clipping. It applies to this computer, takes effect at once, and is not saved with the project.

---

## Rendering a video

When the show is ready, render it to a video file:

1. Set the frame size on **Project > Settings**, under Resolution. The default is 1920 x 1080, and the preview follows its aspect ratio. Under Render on the same page, set the frame rate (**fps**, default 60), **quality**, and **format** the project renders at.
2. Choose **Project > Render** (Ctrl+R), or click **Render** under the Render settings on Project > Settings.
3. The dialog starts on the project's frame rate, quality, and format. Change them here to try something different for this render only; the project's settings stay as they are. Pick the start and end times. The dialog shows the output file name.
4. Press **Render**.

![The Render dialog](images/render-dialog.png)

| Quality | What it does |
| --- | --- |
| normal | Full size, standard quality. |
| high | Full size, best quality, slower. ProRes is the same either way. |

**Format** is the kind of video file the render writes, and lists only the formats this computer can render:

| Format | File | When to choose it |
| --- | --- | --- |
| SDR (H.264) | `.mp4`, 8-bit | The default. Plays everywhere. |
| SDR 10-bit (HEVC) | `.mp4`, 10-bit | Smooth gradients and dark fades without banding. Plays in most modern players and on YouTube. |
| HDR10 (HEVC) | `.mp4`, 10-bit HDR | Real highlights on HDR TVs and monitors, and YouTube HDR. Looks dim and washed out in players that cannot show HDR. |
| HLG (HEVC) | `.mp4`, 10-bit HDR | HDR that still looks right on SDR screens. The safest HDR choice to share. |
| ProRes 422 HQ | `.mov`, 10-bit | A master to edit further in Premiere, DaVinci Resolve, or Final Cut. Large files. |

The 10-bit formats are not listed while Cleave draws at 8 bits, because they would gain nothing (see [Rendering precision](#rendering-precision)). Press H on a format for what each one is for.

Cleave keeps brightness past white as it stacks layers and adds bloom. An SDR render rolls that off to fit the screen; an HDR render lets it through as highlights up to the peak you set. When you pick an HDR format, two more settings appear: **peak brightness**, how bright the brightest highlights get (1000 nits suits most HDR TVs and monitors), and **SDR white**, how bright normal white and the overlay cards look (203 nits is the usual level). Choose HDR10 when the video is going to HDR screens or YouTube HDR, where its brightness metadata helps the screen show it as graded. Choose HLG when you cannot tell who will watch it, or where: an SDR screen shows it as ordinary video instead of a dim, grey picture. The editor always previews in SDR, so an HDR render's highlights are brighter than the preview shows; watch the render on an HDR screen to judge them.

A **Render project** dialog tracks progress and tells you when the render is done. The finished video lands in the project's `renders` folder.

---

## Presets

The **Presets** menu looks after your preset library, which every project shares:

- **Library:** an overview of your library in three groups, each heading showing its total on the right. **Import Cleave favourites** and **Reset favourites** sit under Tagged, and **Import Cleave blacklists** and **Reset blacklists** under Blacklisted. **Presets** gives how many presets your library holds, then how many of them are **favourites**. **Tagged** gives how many presets have a tag, then how many have each of your tags; a preset with several tags counts under each, but once in the total. **Blacklisted** gives how many presets are blacklisted, then how many you blacklisted (**by you**) and how many each screening test found (**load errors**, **compile errors**, **shader errors**, **missing textures**, **too dark**, **whiteout**, **faded**). A preset with copies in several packs counts once. The counts update as you curate and after Check for new presets. Double-click a count under a heading, or highlight it and press Enter, to [open the preset browser](#browsing-without-a-layer) there: **favourites** in All favourites, each tag on the presets with that tag, and each Blacklisted count on the presets blacklisted for that reason. The buttons open dialogs. **Import Cleave favourites** adds the author's favourite presets to yours (see [Importing Cleave's favourites](#importing-cleaves-favourites)). **Reset favourites** beside it clears your favourites by tag (see [Starting your favourites over](#starting-your-favourites-over)). **Import Cleave blacklists** opens the same dialog as Presets > Import Cleave blacklists (see [Importing Cleave's blacklists](#importing-cleaves-blacklists)). **Reset blacklists** beside it takes presets off the blacklist by why they are there (see [Starting the blacklist over](#starting-the-blacklist-over)).
- **Manage preset tags:** lists your favourite tags with how many presets each holds, to show, rename, delete, or add them (see [Tagging favourites](#tagging-favourites)).
- **Preset curation mode:** opens the mode for working through your presets and marking the keepers. It is ticked while you are in it; choose it again to go back to your project (see [Curating your presets](#curating-your-presets)).
- **Import Cleave favourites:** adds the author's favourite presets to yours, or just the new ones after an update (see [Importing Cleave's favourites](#importing-cleaves-favourites)).
- **Screening:** two buttons at the top, then five groups. **Screen errors as you go** (**load errors**, **shader errors**, **missing textures**, **compile errors**) and **Screen visuals as you go** (**too dark**, **whiteout**, **faded**) have a switch for each test, which runs on the presets Cleave chooses for you as you work. **Too dark** sets how dim counts as too dark (**level** and **threshold**), **Whiteout** how white counts as washed out (**threshold** and **duration**), and **Faded** how plain counts as faded (**brightness**, **contrast**, and **threshold**); all apply to all screening. **Screen presets** at the top of the page screens your whole library once, finding presets that fail to load, have broken code, show nothing, wash out to white, or stay faded and blacklisting them, and **Reset to default settings** beside it puts the Too dark, Whiteout, and Faded settings back to their recommended defaults (see [Screening presets for problems](#screening-presets-for-problems)).
- **Import Cleave blacklists:** imports the blacklists Cleave ships for the four preset packs projectM hosts, one per screening test and one picked by hand, merged with your own or in their place (see [Importing Cleave's blacklists](#importing-cleaves-blacklists)).
- **Download preset packs:** fetches any preset packs you do not have yet, the same packs the Welcome to Cleave step offers. Once they are downloaded, Cleave checks for new presets straight away, so they are ready to curate.
- **Check for new presets:** re-reads the presets folder after you add presets to an existing pack, or while Cleave is open, once you confirm (see [Adding more presets](#adding-more-presets)).
- **Back up preset curation** and **Restore preset curation:** save your favourites and their tags, blacklist, and screening results, and bring them back on this or another computer (see [Backing up your curation](#backing-up-your-curation)).

---

## Settings

The **Settings** menu holds preferences that apply to every project:

- **General:** **Rendering** holds **high precision rendering** (see [Rendering precision](#rendering-precision)) and **show FPS** (see [Preview quality](#preview-quality)). **Startup** holds whether a preset plays behind the splash and the screens before the editor opens (**animated splash**), whether it is the one that comes with Cleave or a random one from your packs (**splash preset**), and whether Cleave looks for a newer release when it opens (**check for updates at launch**, see [Updating Cleave](#updating-cleave)).
- **UI:** **Appearance** holds **UI scale** and the editor **theme** (Ultraviolet, Mint, Chocolate, or the light Daylight), with the buttons for [custom themes](custom-themes.md) under it. Changing the scale puts the navigator and inspector column and the help column back at their width for that scale, which is wider above 100%. **Panels** holds which navigator sections stay open (**navigator sections**, see [Navigator sections](#navigator-sections)), what a click on a navigator row with pages under it does while they stay open (**navigator row click**), and which side the navigator and help sit on. **Messages and tips** holds **notification time**, **tooltips**, and **highlight new page**: whether the coloured bar behind the inspector title swipes in when a new page opens and a long title scrolls to its end and back, or the bar is there at once and the title holds still.
- **Latency:** under **Timing**, audio latency, with the **Measure audio latency** button under it (see [The visuals are out of time with the music](#the-visuals-are-out-of-time-with-the-music)), and tap latency, with the **Calibrate tap timing** button under it (see [Markers and recorded clips land late](#markers-and-recorded-clips-land-late)). After a test, Cleave opens this page on the value it set.
- **Dev Tools:** tools for tracking down problems, kept out of the way. **Diagnostics** holds **frame timer**, the same as F3 (see [Preview quality](#preview-quality)), and the crash log switch, with **Open crash log folder** under it (see [Reporting a crash](#reporting-a-crash)). **Testing** holds **hold splash**, which keeps the splash on screen at start-up and plays another random preset behind it each time you press Space (any other key or a click moves on), and **simulated screen**. The **Reset to fresh install** button is at the foot of the page (see [Testing other screens and a fresh install](#testing-other-screens-and-a-fresh-install)).

The **File** menu also holds **Download packages**, which fetches the AI models (and, on Windows with an NVIDIA GPU, the CUDA Toolkit) you skipped on first launch. Preset packs are in **Presets > Download preset packs**.

**Project > Settings** holds settings saved with the current song:

- **Resolution:** the output frame size, as width and height.
- **Render:** the frame rate (**fps**), **quality**, and **format** of the rendered video, plus **peak brightness** and **SDR white** for an HDR format (see [Rendering a video](#rendering-a-video)), then a **Render** button that opens the Render dialog. The dialog starts from these.
- **Default audio gain:** the audio gain a layer starts with. **full mix** (default 1.0) is for layers driven by the full mix, and **stems** (default 1.5) for layers driven by a separated stem, which is quieter. Changing a default also changes every layer still on the old one, and a layer you move between the full mix and a stem moves to the other default. A gain you set on the layer yourself stays.

---

## Keyboard shortcuts

These work anywhere in the editor. Press H to see the keys for whatever you are working on.

| Key | What it does |
| --- | --- |
| H | Show or hide help, also with a dialog open. |
| Space | Play or pause. |
| Shift+Left / Shift+Right | Skip 2 seconds. |
| Ctrl+Left / Ctrl+Right | Skip 30 seconds. |
| Ctrl+N | New project. |
| Ctrl+O | Open project. |
| Ctrl+S | Save. |
| Ctrl+Z / Ctrl+Y | Undo / redo. |
| Ctrl+X / Ctrl+C / Ctrl+V | Cut, copy, or paste a preset on a preset list entry or the preset row. Ctrl+Shift+V pastes after the entry, Ctrl+D duplicates it. On the timeline strip they cut, copy, paste, and duplicate the selected clips instead. |
| Ctrl+Enter | Drop a song marker. |
| I | Open the intensity list of the song marker row you are on. |
| Ctrl+L | Add a layer. |
| 1 to 8 | Jump to a layer. On the timeline strip, while you [record a take](#recording-a-take), show or hide an armed layer instead. |
| Ctrl+R | Render. |
| Ctrl+, | Open Settings > UI. |
| Ctrl+F | Play full screen. Esc returns. |
| F11 | Full screen editor. |
| Ctrl+T | Hide or show the timeline strip. |
| Alt+Left / Alt+Right | Back / forward through pages. |
| Tab / Shift+Tab | Cycle focus between areas. |
| Ctrl+Up / Ctrl+Down | Jump to the previous or next top-level navigator row. |
| Shift+F10 or Menu key | Context menu for the highlighted item. |
| F10 or Alt | Focus the menu bar. |
| F3 | Show or hide the frame timer. |
| Ctrl+Q | Quit. |

---

## Tips and troubleshooting

### A good first project

1. Open a song and let Cleave prepare it.
2. Press H, then browse presets on each layer's **Milkdrop Preset** page until the mix works.
3. Drop song markers (Ctrl+Enter) where each section starts as the song plays, then set their types (verse, chorus, drop) on **Timeline > Song Markers**.
4. Choose **Generate timeline** on the **Timeline** page.
5. Refine clips on the strip, add credits cards, and set a fade in and out.
6. Save, then **Project > Render**.

### No visuals appear

Cleave needs Milkdrop presets to draw anything. Get the starter set from **Presets > Download preset packs**, or add your own preset folders (see below).

### The visuals are out of time with the music

Wireless headphones and some other outputs play sound late, so the preview runs ahead. Open **Settings > Latency** and click **Measure audio latency**, press Left/Right until the flash and the beep land together, then Apply. It only delays the preview, never the render.

### Markers and recorded clips land late

Markers and clips you tap in during playback can land a little off the beat, from sound and keyboard delay. Open **Settings > Latency**, click **Calibrate tap timing**, and press Enter on each long, low tone until your timing settles, then Apply. Later taps move back by that much; anything already placed stays put.

### A render stops because the graphics driver stopped drawing

Cleave checks once a second that the graphics card is still drawing, and stops the render if it is not, so you do not end up with a video frozen on one frame. The unfinished file stays in the project's `renders` folder and is not worth keeping. Close other programs that use the graphics card, including other renders, then render again.

### Stem splitting is very slow

Separation is far faster on an NVIDIA GPU. On Windows, tick the CUDA Toolkit in **File > Download packages**.

### Where your files live

| | Windows | Linux |
| --- | --- | --- |
| Projects, presets, textures, themes, project and curation backups (`backups`) | `Documents\Cleave\` | `~/.local/share/cleave/` |
| Settings | `%APPDATA%\Cleave\config.yaml` | `~/.config/cleave/config.yaml` |

Each song has its own folder under `projects`, containing:

- the original audio and its `stems`
- the song's settings (`project.yaml` and `cleave-viz.yaml`)
- `renders`, your finished videos
- `captures`, stills saved with Grab still
- `presets`, copies of the presets in the layers' preset lists

### Adding more presets

Many thousands of Milkdrop presets are available online. Copy preset folders into `presets` (see above) and texture packs into `textures`, and they appear the next time you browse.

When you add a new pack folder, Cleave picks it up the next time you open a project, showing "New Milkdrop presets found, re-indexing" while it reads the folder. A very large collection can take a while, but only the first time.

Presets added to an existing pack folder, or added while Cleave is open, are not picked up automatically. Choose **Presets > Check for new presets** for those, and your favourites, blacklist, and collections will include them. Cleave asks first; choose **Check** to go ahead (the help column explains it in full). A dialog then shows progress, and Cancel leaves everything as it was. When it finishes, a message says how many presets Cleave found and how many of them are new.

### Testing other screens and a fresh install

Two tools in **Settings > Dev Tools** help check how Cleave first opens, on your own screen or on one you do not have.

**Reset to fresh install** asks first, then copies your settings file to the `backups` folder and names the copy. The next time Cleave starts, its settings are as a new install has them: the window opens at its first-launch size, every setting returns to its default, and the welcome, latency, and preview quality steps run again. Your projects, presets, preset curation, downloads, presets folder, and simulated screen are kept. To cancel before you restart, choose **Reset to fresh install** again and pick **Cancel reset**.

**simulated screen** opens Cleave as though your screen were **1920x1080**, **2560x1440**, **3440x1440**, **3840x2160**, or **5120x1440**. The window takes the size it would there and sits in the middle of that screen, less room for a taskbar. It takes effect the next time Cleave starts. While a screen is simulated, Cleave does not save the window size, and a reminder shows when a project opens. A simulated screen bigger than yours can run off its edge; the reminder says so. Set it back to **off** to finish.

To see a first launch on another screen, choose the screen, then **Reset to fresh install**, then restart Cleave.

From a terminal, `cleave play --simulated-screen 2560x1440 --fresh-install` does both for one run, with any size; the `CLEAVE_SIMULATED_SCREEN` environment variable does the same as `--simulated-screen`.

### Updating Cleave

Once a day when it opens, Cleave asks GitHub whether a newer release is out. It checks in the background, so nothing waits on it, and says nothing when you are offline. When there is a newer release, a message names it and **Update available** shows in yellow in the menu bar, after Help. Click it to see the new version, a line about what it brings, and the version you have:

| Button | What it does |
| --- | --- |
| **Open release page** | Opens the release on GitHub in your web browser, with its notes and the installer to download. If Cleave cannot open your browser, it offers **Copy link** instead. |
| **Later** | Closes the dialog. Update available stays in the menu bar. |
| **Skip this version** | Hides Update available until a newer release than this one is out. |

To check at any time, choose **Help > Check for updates**. It tells you when you are up to date, shows the dialog above when there is a newer release (even one you skipped), and says so if it could not reach GitHub. **Help > About Cleave** shows what the last check found and when it ran.

To stop the check when Cleave opens, turn off **Settings > General > check for updates at launch**; Help > Check for updates still works. Development builds never check when they open.

### Reporting a crash

Turn on **Settings > Dev Tools > crash log**; it takes effect the next time Cleave starts. After a crash, **Open crash log folder** just under it takes you to the file to attach to your report. Include the version from **Help > About Cleave** too.
