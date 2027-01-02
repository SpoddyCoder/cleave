[User guide](README.md)

# Finding your way around

![The Cleave editor](images/editor-overview.png)

The numbers refer to the screenshot:

1. **Menu bar:** the Cleave logo (click it for **Help > About Cleave**), then File, Edit, View, Project, Presets, Settings, and Help. When a newer release of Cleave is out, **Update available** shows in yellow after Help, or just a yellow up arrow when the window is too narrow for the words (see [Updating Cleave](settings.md#updating-cleave)). Click a menu to open it; while it is open, move the pointer across the other menus to open each in turn. Click the menu again, or anywhere outside it, to close it.
2. **Transport bar:** at the right of the same row, the rewind, play / pause, and forward buttons, current time, and current bar. The play / pause button is lit blue while the song plays; click it to toggle playback. Click the rewind or forward button either side of it to move 10 seconds back or forward; Shift+click moves 2 seconds and Ctrl+click 30 seconds, like Shift+Left/Right and Ctrl+Left/Right. Hold one down to seek quickly; it speeds up the longer you hold. Double-click one to go to the start or end of the song. Hover over play / pause, rewind, or forward to see its keyboard shortcuts. Drag the time or bar sideways to scrub, or double-click either to type a position. Warnings and errors show at the top of the preview; a long one scrolls to show the rest. Click one to dismiss it.
3. **Navigator:** the structure of your show, under a title bar reading **Project:** and the project's name, which you can click to [save](projects.md#saving) unsaved changes (**Preset curation** in [preset curation mode](preset-library.md#curating-your-presets)). The [Mixer](mixer-and-split-screen.md#mixer) comes first, then the parts of the show in the order each frame is built: [Split Screen](mixer-and-split-screen.md#split-screen), Layers, Timeline, and Post-FX. [Layers](layers.md) lists everything on the picture, front to back, with [a line](layers.md#the-post-fx-line) that shows which layers Post-FX applies to. Click a row to open its page. When a project opens, the Mixer and Layers are expanded, plus Post-FX when one of its effects is switched on, and the inspector shows the Mixer. To keep the list short and give the inspector more room, see [Navigator sections](#navigator-sections).
4. **Inspector:** the settings for the page selected in the navigator. The navigator and inspector share a column on the right of the window, beside the help column; to move them to the left, set **Settings > UI > navigator side** to **left**.
5. **Preview:** the live output, at your video's aspect ratio.
6. **Help column:** see [Help is always one key away](getting-started.md#help-is-always-one-key-away).
7. **Timeline strip:** shows when each layer plays, whether it is a visualizer or text. **View > Timeline strip** (Ctrl+T) hides or shows it. See [The timeline](timeline.md).

The first time Cleave opens, the window is sized to your screen so that a new project's preview is 16:9 beside the navigator and inspector column and above the timeline, centred in the space the taskbar leaves. On an ultrawide monitor it keeps that shape, with the desktop showing either side. After that, Cleave opens at the size you left it, maximised if you left it maximised.

![The menu bar with the Project menu open](images/menu-bar.png)

## Mouse

The whole editor works with the mouse:

- **Click** a row to select it, and click a setting's options or arrows to change it.
- **Drag** a number sideways for quick, coarse changes. A clip's start and end, and those of [text](text.md#text-layers), move further the faster you drag, so slow down to land on an exact time. Holding their arrows, or Left/Right, also speeds up the longer you hold. Over any setting you can drag, its value lights up and the pointer turns into a left-right arrow. **Double-click** the setting (or select it and press Enter) to type a value instead; on a [Mixer](mixer-and-split-screen.md#mixer) card only Enter does, as a double-click opens the visualizer's page. You can leave the unit off or type it (`75` or `75%`), and times also take minutes and seconds (`1:30`). A value outside the setting's range turns the field red and says what it accepts; fix it and press Enter, or press Esc to keep the old value.
- **Drag** a [placed visualizer](layers.md#placement)'s box, or the [text](text.md#placing-text) with one of its pages open, on the preview to move or resize it.
- **Right-click** a navigator row, a preset, the preview, or anything on the timeline strip for a context menu.
  On a sub-row (a Post-FX effect, a page under a layer, a Timeline page, or Washout Guards), the menu has the switches that act for that page, such as Solo and Locked for a visualizer, with the owner's name in brackets when it belongs to the row above, then the page's own buttons: the list's Paste, Populate list, and Clear list on Preset List, Snap clips and Snap song markers on Beat / Bar Grid, Set visualizer cuts on Visualizer Cuts, Drop song marker at playhead and Snap clips to markers on Song Markers, and Position on frame, which opens the [placement grid](layers.md#placement-grid), on the Placement page of a text layer or a placed visualizer. The menu of any layer has Move up, Move down, Move above Post-FX or Move below Post-FX, Add layer, and Delete, and that of text also has Rename and Duplicate.
- **Drag** the borders between panels to resize them, including the divider between the navigator and the inspector. A small rounded handle sits at the middle of each border you can drag, and lights up when the pointer is over it. **Double-click** a border to reset it, or use **View > Reset panel layout** to reset them all. Help resets to the same width as the navigator and inspector column. Above 100% UI scale, both reset to a wider width so the larger text fits. Each border stops before the layout becomes unusable: the navigator and inspector column is at least 390 pixels wide and help at least 240, the navigator and the inspector are each at least 100 pixels tall, the preview is at least 100 pixels wide, and the timeline can take up to half the window. Above 100% UI scale the column and panel minimums grow with the text.
- **Scroll** long lists with the mouse wheel.

## Keyboard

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

## Editing text

Text boxes (a clip's title or words, a typed number or time, a dialog that asks for a name, the preset browser's filter) work like text boxes elsewhere. A box you open from the inspector or the transport bar starts with its text selected, so typing replaces it; press End or click to put the caret where you want it.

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

## Navigator sections

A project with everything open fills a long list, which leaves less room for the settings under it. **View > Navigator sections**, or **navigator sections** on Settings > UI, chooses how much of the navigator stays open:

| Choice | What stays open |
|---|---|
| Keep open | Sections stay as you leave them. This is the default. |
| One at a time | Only the section you are working on, and only the selected layer in Layers. Going to another page, by any route, closes the rest. |
| Compact | Only the sections and your layers are listed, plus the pages of any row you open with its arrow. Use the [page tabs](#page-tabs) to reach the other pages; the row of the section or layer stays lit while you do. |

With One at a time, a click on a row opens it. Selecting a timeline clip or a Settings, Project, or Presets page closes every section. To look inside another section without leaving your page, click the arrow beside it; it stays open until you next go to another page. When you move with Up/Down, the list waits for you to pause before it opens and closes anything.

With Compact, nothing in the list moves as you go from page to page. To list the pages under a section or a layer, click the arrow beside it, or select it and press Right; it stays open until you close it. Clicking the name only selects the row, except on Layers and the split screen, which open and close as **navigator row click** is set. Close Layers for the shortest navigator, and choose layers on [the Layers page](layers.md#the-layers-page) or the timeline strip instead. Each Post-FX effect and the Washout Guards have their on/off switch on their own page.

With either, if you have dragged the divider under the navigator, that height becomes the most it takes, and any room it does not need goes to the inspector.

In every mode, a closed section still shows what matters inside it. Layers shows a [problem](layers.md#when-a-visualizer-has-a-problem) icon when one of its visualizers has one, and a red **S** while one is soloed, which you can click to end the solo. Post-FX shows how many of its effects are on, such as **Post-FX: 2 on**. The Mixer says when its Washout Guards are off (**Mixer: guards off**), and a closed visualizer shows how many of its [effects](layers.md#cleave-effects) are on, such as **VIZ 1: Drums, 2 effects**; its Colour settings count as one.

## Page tabs

The Mixer, Timeline, Post-FX, and each layer have a row of tabs at the left of the line under the inspector title, so you can move between their pages without going back to the navigator. **Main**, the first tab, is the parent's own page, with its main settings; the rest are the pages under it. When the inspector is too narrow for every tab, **Main** is left out; use the [title link](#title-links) above it instead. The tabs show on the parent's own page and on every page under it. The open page's tab is filled in the colour of the Back and Forward buttons; the others are outlined in it. A dot after the name means the page is switched on, as for a Post-FX effect. Click a tab to open its page, or right-click it for the menu that page has in the navigator:

- **Mixer**: **Guards** ([Washout Guards](mixer-and-split-screen.md#washout-guards)).
- **Split Screen**: **Animation** ([how the regions change](mixer-and-split-screen.md#regions)).
- **Visualizer**: **Preset** (Milkdrop Preset), **List** (Preset List) while preset switching is on, **Effects**, and **Placement**.
- **Text**: **Style**, **Placement**, and **Animation**. On a text layer, **Main** has its settings and the list of its clips, and [the other three](text.md#the-layers-pages) change every clip on it. [A clip's own pages](text.md#a-clips-pages) have the same tabs, for that clip.
- **Timeline**: **Grid** (Beat / Bar Grid), **Cuts** (Visualizer Cuts), and **Markers** (Song Markers).
- **Post-FX**: **Mirror**, **Bloom**, **Colour**, and **Fade**.

The Layers page has no tabs. It [lists every layer](layers.md#the-layers-page) instead.

## Title links

Every part of the inspector title is a link: it lights up when you point at it, and clicking it opens that page. In Layers > VIZ 1: Drums > Milkdrop Preset > Preset List, for example, **Layers** opens the top-level page, **VIZ 1: Drums** the visualizer's own page, and **Milkdrop Preset** the page above the list. The last part is the page you are on, so clicking it keeps you there.

On a Settings, Project, or Presets page the first part opens the first page in that menu, such as Settings > General. On a timeline clip's page, the visualizer's name opens its page.

## Back and Forward

The two arrow buttons at the right end of the inspector title step through your page history, as in a web browser. Alt+Left / Alt+Right, the mouse's back and forward buttons, and **View > Back** / **View > Forward** do the same.

## On, solo, and lock icons

Many navigator rows carry icons on the right. The ones in boxes are controls: a coloured box means on, and a grey box means off, or unlocked for the lock.

- **On/off** (power icon) enables or bypasses that part of the show. Green means on. Turning a layer off hides it, whatever its clips say, and its clips on the timeline strip turn grey. The icon does not follow the playhead, so a layer that is on stays green in a gap between its clips. A layer cannot be turned on or off while it is locked, and neither can a visualizer while you [record a take](timeline.md#recording-a-take). Text can.
- **Solo** (**S**) isolates a visualizer so you can judge it on its own. Text has no solo, and stays on screen. It ends when you start recording a take, and waits until you stop.
- **Lock** protects settings from accidental edits. Locked settings turn red and stay fixed until you unlock them. Every layer has a lock of its own, which also holds [its clips on the timeline](clips.md#selecting-and-changing-clips) and its place in the list, and stops it being deleted. See [Locking text](text.md#locking-text) for what it holds on text. The Timeline lock holds the clips of every layer, text included. The Mixer and Split Screen each have a lock too.

Icons with no box, left of the controls, tell you something about a visualizer. They show only when they apply:

- **Placed** (a picture-in-picture icon) marks a [placed visualizer](layers.md#placement). Click it to open its Placement page.
- **Held** (a yellow pause icon) shows while you [preview a preset](presets.md#previewing-presets-while-switching-is-on). Click it to resume preset switching.
- **Problem** (a red exclamation mark) shows when the visualizer cannot do what it is set to do, and an amber one is a notice. Click it to go to the cause. See [When a visualizer has a problem](layers.md#when-a-visualizer-has-a-problem).

The same icons, in the same order, also sit at the right of the icon line under the inspector title, so you can solo a visualizer from any of its pages. When the inspector is too narrow for the tabs and the icons, the placed icon is left out there. When a page, or the part it belongs to, is off or locked, its settings dim, and hovering over the icon tells you which switch is responsible. A visualizer's settings stay lit while its clips or another's solo hide it, because they still apply when it next shows.

## Undo

**Edit > Undo** (Ctrl+Z) and **Edit > Redo** (Ctrl+Y) cover timeline edits (adding, moving, trimming, splitting, deleting, and pasting clips, including several selected clips at once, a clip's preset, bar phase, and timeline commands such as Generate timeline), whether a visualizer [follows its stem](timeline.md#visualizers-that-follow-their-stems), song marker edits (dropping, moving, deleting, setting a type or intensity, and Snap song markers), preset list edits (adding, removing, moving, pasting, replacing, Populate list, and Clear list), Randomize presets, and any change to a visualizer's preset switching setting or its [placement](layers.md#placement), and to [text layers](text.md#text-layers): adding, duplicating, deleting, and the words, times, look, and place of its clips (a quick run of arrow presses is one step). Reordering layers, or moving [the Post-FX line](layers.md#the-post-fx-line), is a step too. A [take](timeline.md#recording-a-take) is one step too, and Undo waits until you stop recording.

The menu item names the step it would undo, and you can go back up to 100 steps.

A step that changes a locked layer's clips, presets, placement, or place in the order, a locked text layer, or the clips or song markers of a locked timeline, waits until you unlock it; one that changes several waits for them all. Ctrl+Z then tells you which to unlock.

Adding and deleting visualizers are not steps, though they are for text, and Undo cannot go back past one. Neither are other settings, or turning a layer on or off: they apply as you change them, so save when you are happy, or close without saving to discard your changes.

---

Previous: [Projects](projects.md) | Next: [Layers](layers.md)
