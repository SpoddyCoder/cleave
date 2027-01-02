[User guide](README.md)

# Choosing presets

A **preset** is a single Milkdrop visual. Cleave can draw on thousands of them, organised in folders. To mark favourites and keep bad presets out of the way, see [Your preset library](preset-library.md) and [Screening and the blacklist](screening.md).

## A visualizer's preset

On a visualizer's **Milkdrop Preset** page:

- **preset directory** is the folder the visualizer browses. Left/Right steps to the neighbouring folder, Enter (or the down arrow) opens the first subfolder, and Backspace (or the up arrow) goes up a level. Click any folder in the path to go straight back to it. In a folder with no subfolders, Enter or a double-click opens the [preset browser](#browsing-presets) instead.
- **preset** is the preset currently rendering. Left/Right steps through the folder, and PgUp/PgDn jumps further. Enter or a double-click opens the [preset browser](#browsing-presets).

Under **Switching**, the same page holds the visualizer's [preset switching](#preset-switching) settings.

Many preset packs keep their presets in subfolders. When the folder you are in has none of its own, the **preset** row says how many subfolders are below and how many presets they hold: press Enter (or the down arrow) on **preset directory** to open the first one. Hover over either row, or the arrows, for a reminder of what they do.

At the top level of the preset folders, Left/Right also reaches your collections: **Favourites** and **Blacklisted**. Favourites is a folder holding **All favourites** (every favourite) and one folder per favourite tag. Like a pack folder that only holds folders, it plays nothing itself: the down arrow goes from Favourites into All favourites, Left/Right then moves through All favourites and the tags, and the up arrow goes back to Favourites. To go straight to a collection or a tag, right-click the preset directory row and choose **Jump to directory**. The same menu has **Screen presets in this folder**. See [Tagging favourites](preset-library.md#tagging-favourites).

### Preset markers

Markers after a preset's name show its curation status, on the preset rows and in the preset browser. Hover over one for a reminder; on a favourite, the `[F]` reminder also lists its tags, and on a preset screening blacklisted, the `[B]` reminder says why.

| Marker | Meaning |
| --- | --- |
| `[F]` | Favourite. |
| `[B]` | Blacklisted. On a preset screening blacklisted, the reminder says why, such as *load error (parse error)*. |
| `[L]` | In this visualizer's preset list. |

## Browsing presets

The preset browser shows every folder and preset at once, so you can see what a pack holds and find a preset by name. Open it with Enter or a double-click on a visualizer's **preset** row (or on **preset directory** when its folder has no subfolders), or right-click the preset or preset directory row and choose **Browse presets**. It takes over the navigator and inspector column while it is open, so the preview stays in view. The title names the visualizer you are choosing for, with a square in the visualizer's timeline colour, and the visualizer's row lights up on the timeline strip.

![The preset browser showing a folder's subfolders](images/preset-browser.png)

The list starts in the visualizer's folder, with the current preset selected. It shows `..` (the folder above; double-click it or press Enter to go there), then the subfolders with how many presets each holds, then the presets with their curation markers. At the top level your collections (Favourites and Blacklisted) come first. Favourites holds All favourites, then one folder per tag, each with how many presets it holds; its filter searches every favourite. In preset curation mode, Blacklisted is a folder too, sorted by why each preset was blacklisted (see [Screening presets for problems](screening.md#screening-presets-for-problems)). The path along the top shows where you are; click the up arrow beside it to go to the folder above, or click a part of the path to jump back to it. A large folder or a search across the whole library can take a moment to read; a spinner shows over the list until it is ready. When the column is too narrow for the whole path, the folders nearest the top fold into `...`, which takes you up to the nearest of them.

Click a row to select it, or double-click a folder to open it. Moving to a preset plays it on the visualizer straight away, so you can step through a folder and watch each one. This works while the song is paused too: the preview shows each preset as it would look at the paused position. Nothing changes until you keep a preset. The bar under the list shows where you stand:

- **Current** is what the visualizer has now. That preset is also marked **current** in the list. While preset switching is running it reads *preset list, switching*.
- **Trying** is the preset you are looking at, marked *not kept yet*. It stays there while you look through other folders.
- The button on the left keeps the preset you are trying, and says what that does: **Use on VIZ 3**, **Replace list preset 4** when you are replacing a preset list entry, **Use on this clip** when you opened the browser from a timeline clip, or **Preview on VIZ 3** when the visualizer is switching through its preset list (see [Previewing presets while switching is on](#previewing-presets-while-switching-is-on)).
- **Cancel** puts back the preset and folder you started with, and sets preset switching going again if it was running. It reads **Close** while there is nothing to put back.

To see a preset without the other visualizers over it, click **Solo** at the right of the visualizer's line in the bar, or press S; do it again to go back to the mix. The visualizer keeps its own opacity and effects, and the full mix keeps playing. The browser always opens showing the mix, and closing it ends the solo, however you close it. Your own [solo](the-editor.md#on-solo-and-lock-icons) settings are left as they were. In preset curation mode there is no solo button, since only one visualizer shows anyway.

Enter or a double-click on a preset keeps it too, and the visualizer then browses that preset's folder. Esc and the Back button at the right of the browser's title bar do the same as **Cancel**. Choosing a page from the menu bar, or going Back or Forward, also closes the browser, as Esc does, and shows that page.

### Browsing without a visualizer

Opened from a count on **Presets > Library**, or from **Presets > Manage preset tags**, the browser is titled **Browse library** and belongs to no visualizer. Each preset you move to plays on its own over the full mix, at full opacity and without effects, split screen, or Post-FX, so you judge the preset and not your settings. Nothing in the project changes while you look, and closing the browser brings your mix back.

When you find one you like, click **Use on visualizer...**, press Enter, or double-click the preset, and pick a visualizer from the list, which shows the preset each visualizer has now. Locked visualizers are left out. The browser closes and the inspector opens on the visualizer's **preset** row. On a visualizer that is switching through its preset list, the preset is added to the end of the list instead, and the inspector opens on its entry there; it plays as a [preview](#previewing-presets-while-switching-is-on) until you resume switching. **Cancel** goes back to the browser.

### Searching and keys

To search, click the **Filter** line under the path, or press Up from the top of the list and then Enter. The list follows as you type. Press Enter or the down arrow (or click the list) to keep the results and go back to the list, or Esc to put back the filter you had before. The filter searches every preset in the folder you are in and all the folders under it, matching the folder names as well as the preset name, so `geiss tunnel` finds Geiss presets with "tunnel" in their name. At the top level it searches the whole library. Blacklisted presets stay hidden. Esc in the list clears the filter.

| Key | In the browser |
| --- | --- |
| Up/Down, PgUp/PgDn, Home/End | Move through the list, playing each preset you land on; Up from the top row reaches the filter |
| Enter | Open a folder, use the selected preset, or edit the filter |
| Right / Left | Open a folder / go to the folder above |
| Backspace, Alt+Up | Go to the folder above |
| S | Show the visualizer on its own, or in the mix again |
| Esc | Clear the filter, or close and go back to the starting preset |

Right-click a preset in the browser to favourite it, tag it, or blacklist it. Right-click a folder, **Favourites**, or a tag to screen the presets in it ([Screening presets for problems](screening.md#screening-presets-for-problems)). While you are not typing in the filter, Space still plays and pauses, H shows or hides help, shortcuts such as Ctrl+S still work, and R and the number keys [record a take](timeline.md#recording-a-take). While you are typing, Ctrl+X, Ctrl+C, Ctrl+V, and Ctrl+A cut, copy, paste, and select text in the filter ([Editing text](the-editor.md#editing-text)) rather than acting on presets.

## Preset switching

A visualizer can move through presets on its own. Two settings work together here: the [timeline](timeline.md) decides **when** a visualizer is on screen, and preset switching decides **which preset** it shows. On the **Milkdrop Preset** page, **preset switching**, under **Switching**, sets when the visualizer moves on to another preset:

| Preset switching | What happens |
| --- | --- |
| never | The visualizer keeps its own preset. |
| timer | The next preset in the list starts after a fixed number of seconds (**duration**), blending in over **soft cut length**; at 0s it cuts straight to it. |
| projectM | projectM plays the list on its own schedule, with hard cuts on strong beats too when **hard cut** is on. It is live: each play and each render can switch at different moments, so the editor will not match a render exactly. Moving the playhead leaves the playing preset as it is. Use timer or timeline clip when the order and timing must be the same every time. |
| timeline clip | Every timeline clip on the visualizer holds its own preset. A clip that touches the one before it and has a soft cut in blends into its preset over **soft cut length**; any other clip cuts straight to it. On a visualizer that [follows its stem](stems.md#visualizers-that-follow-their-stems), each clip the stem makes plays the next preset in the list. See [Presets on clips](clips.md#presets-on-clips). |

The timeline strip shows each visualizer's presets on its clips, whichever setting you choose.

The visualizers of a new project start on **projectM**, and one you add starts on **never**. To cut from preset to preset yourself, choose **timeline clip** and [split the clips](clips.md#choosing-a-preset-for-each-clip) where you want each change. [Generate timeline](song-markers-and-generate.md#generate-a-whole-timeline) changes them to **timeline clip** unless you choose otherwise in its dialog.

More settings show under **preset switching**, depending on your choice:

| Setting | Shown for | What it does |
| --- | --- | --- |
| start clean | All but never | Starts each new preset from a black frame, instead of letting it build on the last picture of the preset before. |
| duration | timer, projectM | How long each preset plays. |
| soft cut length | All but never | How long one preset takes to blend into the next. Longer gives slower, smoother morphs. |
| easter egg | projectM | How far each preset's play time may drift from the duration. Higher gives looser, less predictable changes. |
| hard cut | projectM | Lets projectM jump straight to the next preset on a strong beat, which suits punchy, rhythmic music. It is off in a new project. |
| hard cut min gap | projectM, with hard cut on | The shortest time between hard cuts, so a busy passage does not cut on every hit. |
| hard cut sensitivity | projectM, with hard cut on | How strong a beat must be to cut. Raise it if cuts come too often. |

Switching always starts at the first preset in the list when the song starts, in the editor and in renders. On the Preset List page, the entry scheduled for the current point in the song is highlighted.

The visualizer's **preset** row is the visualizer's own preset while switching is off. Once switching is on, the list decides what plays, and the preset you chose with switching off is kept: browsing only [previews](#previewing-presets-while-switching-is-on) and does not change what the project saves. Turning switching off again brings that preset back, in the favourite tag you were browsing if the preset has that tag, or else in its own folder. While the list is empty there is nothing to switch to, so the visualizer plays the preset you choose, and the project saves it.

### Previewing presets while switching is on

Picking a preset yourself while switching is on, in the preset browser or by clicking a preset list entry (or pressing Enter on it), starts a **preview**: the visualizer shows that preset and switching waits. Click other entries to preview them in turn. While you preview:

- the preset row's label reads **previewing**;
- a yellow pause icon shows on the visualizer's row in the navigator and in the icon line under the title of each of the visualizer's pages;
- the preset list keeps highlighting the entry scheduled for this point in the song, not the one you are looking at.

Editing the list or the preset switching settings keeps the preview on screen. To end it, click the pause icon, click the highlighted (scheduled) entry in the preset list, or use **Resume switching** on the Milkdrop Preset page. The visualizer jumps straight to the entry it would be showing had you never previewed, the preset directory row goes back to the folder it showed before you started browsing (unless you used Populate list during the preview, which keeps the folder it picked from), and a notification confirms that switching has resumed. If you had a list entry selected, the selection moves to the scheduled entry, so you can see where switching picked up:

- **timer and timeline clip:** the entry for the current song position, so your clips play their chosen presets.
- **projectM:** the entry that was playing when the preview started, since projectM's own timing can't be worked out ahead of time.

## The preset list

The **Preset List** page holds the presets the visualizer cycles through, in order. It sits under Milkdrop Preset in the navigator and appears whenever preset switching is not never. On a visualizer whose presets change on each clip, the list is the clips' presets in clip order, each showing the time its clip starts, then any **spare** presets that no clip holds (see [Presets on clips](clips.md#presets-on-clips)). On a timer, each entry shows when it first plays, or **not shown** when its time always falls where the visualizer is off or after the song ends.

A new project starts with each visualizer's list already filled: enough presets to last the song at the visualizer's preset duration, shuffled from the visualizer's preset folder. It leaves out your blacklisted presets, and also a list of presets that come with Cleave already known to be broken, so a new project avoids them even before you screen your presets. The lists are a starting point, so Screening as you go does not check them: creating a project never stops to screen presets. Every visualizer of a new project starts on the Milkdrop Original folder, which the Welcome to Cleave step always downloads.

The page opens on the visualizer's preset directory row, under **General**, the same row as on the Milkdrop Preset page: it shows the folder (or collection) **Populate list** fills the list from, and works the same way: its arrows and clickable folders change folder, and Enter or a double-click (in a folder with no subfolders) or right-click > **Browse presets** opens the preset browser.

Below the directory, **preset switching** shows how the visualizer changes presets: **timer** or **projectM**, each with its preset duration (for example **timer (43s)**), or **timeline clip**. Press Enter on it, or double-click it, to open the Milkdrop Preset page on the preset switching row. The list itself is under **Presets**.

- The **+** button on the Milkdrop Preset page's preset row, just left of its arrows (or P from any of the visualizer's rows), appends the preset you are looking at. The page's **List** tab, under its title, opens the Preset List page.
- **Populate list**, the button under the preset switching row, just above the list, rebuilds the whole list. Under **pick from**, choose **shuffled (current directory)** or **in order (current directory)** to fill it from the visualizer's preset folder. On a visualizer whose presets change on each clip, Populate list gives every clip a new preset.
- **Click** an entry, or press **Enter** on it, to preview it; click the visualizer's pause icon, or **Resume switching**, to return to the schedule. A double-click opens the preset browser to replace the entry instead. The highlighted entry is the one scheduled for this point in the song, and, while you preview another preset, the one switching goes back to. Enter on it does not preview it, since it is already playing; during a preview it resumes switching.
- **Drag** an entry's handle, or press M, to reorder it, and press **Delete** to remove it, once you confirm (Ctrl+Z puts it back).
- **Clear list**, in the right-click menu of any entry or of the page itself, empties the whole list after asking you to confirm (Ctrl+Z puts it back).

All of these are also in the entry's context menu.

### Copying, pasting, and replacing presets

Right-click an entry to rework the list without starting over:

| Item | What it does |
| --- | --- |
| Audition (Enter) | Preview the entry, as a click does. |
| Cut (Ctrl+X) / Copy (Ctrl+C) | Take the preset, to paste into this list or another visualizer's. Cut also removes the entry. |
| Duplicate (Ctrl+D) | Add a second copy of the entry right after it. |
| Paste > Over this entry (Ctrl+V) | Put the copied preset in place of this entry. |
| Paste > Before this entry / After this entry (Ctrl+Shift+V) | Insert the copied preset next to this entry. |
| Replace with (or double-click the entry) | Open the preset browser in this entry's folder. The visualizer previews presets as you move through them; Enter (or a double-click) puts the one you pick in the entry's place and keeps it playing as a preview, and Esc leaves the list as it was. |
| Current preset > Replace this entry / Insert after this entry / Add to end of list | Use the preset the visualizer is showing now. |
| Screen presets in this list | Screen every preset in the list for problems. See [Screening presets for problems](screening.md#screening-presets-for-problems). |
| Move up / Move down / Remove from list (Delete) | Reorder or remove the entry. Removing asks first. |

The menu ends with the curation items, Favourite, Tags, and Blacklist, which act on the entry's preset (see [Curating your presets](preset-library.md#curating-your-presets)).

To paste into an empty list, or at the end of any list, right-click the Preset List page away from its entries: that menu has **Paste** (to the end of the list), **Add current preset**, **Populate list**, **Clear list**, and **Screen presets in this list**.

The same commands are in the **Edit** menu, acting on the highlighted entry. You can also copy the preset on the Milkdrop Preset page's preset row, or a preset in the preset browser (right-click it). Paste on the preset row plays the copied preset as a preview without touching the list. Copy and paste work between visualizers and between projects: a pasted preset is copied into the project, like any other list preset.

Cleave keeps a copy of every preset in the list inside the project, so the project plays the same on another computer or after the original pack changes. The list still shows each preset under its own name, and previewing an entry takes the preset rows to the folder it came from, so the arrows and the preset browser carry on from there. If that file has since been moved, deleted, or edited, the preview shows the project's own copy instead, in the project's presets folder.

![Right-click menu on a preset list entry](images/preset-list-menu.png)

## Randomizing presets

When you want a fresh starting point, or just to see what turns up, **Randomize presets** gives visualizers a random preset folder, random presets, or both, in one go. Open it with the **Randomize presets** button on the Layers page; every visualizer starts ticked.

The dialog has two groups: **Visualizers**, for which ones to change, then **Options**, for what each one gets.

![The Randomize presets dialog](images/randomize-presets.png)

| Setting | What it does |
| --- | --- |
| **Visualizers** | A tickbox for each one. Tick the ones to randomize. A locked visualizer shows **locked** and is left as it is. |
| **randomize** | **directory and presets**, **directory only** (each visualizer keeps its presets, and its folder changes for browsing and for Populate list), or **presets only** (each visualizer keeps its folder). |
| **directory from** | **anywhere in the library**, **inside each visualizer's current directory** (a folder below the one it uses now), or **my favourites** (All favourites or one of your tags, offered once you have a favourite). |
| **same directory for every visualizer** | Gives every ticked visualizer the same folder, for a matching look. |

What a visualizer gets depends on its [preset switching](#preset-switching). A visualizer set to never gets a new preset. One set to timer or projectM gets a new list, as long as Populate list would make it. One set to timeline clip gets a new preset on every clip, and its clips stay where they are. A visualizer set to never keeps its folder under directory only, since its preset is what sets the folder. Under the settings, the dialog lists each ticked visualizer with what it will get, and updates as you change them.

No two visualizers get the same preset while the folder has others to choose from, and screening as you go checks the new presets as it does for Populate list (see [Screening presets for problems](screening.md#screening-presets-for-problems)). A visualizer you were previewing goes back to switching. Ctrl+Z puts every visualizer's folder, preset, and list back in one step.

---

Previous: [Layers](layers.md) | Next: [Your preset library](preset-library.md)
