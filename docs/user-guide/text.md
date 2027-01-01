[User guide](README.md)

# Text

**Text layers** put words on the video: the credits with the track title and artist, a label, a caption, or a few lines of lyrics. A new project starts with one, **Credits**, which shows the track title near the start of the song and the credits at the end.

![A text layer's page, with its credits held on the preview](images/text-layer.png)

## Text layers

Text layers are listed under **Layers** in the navigator, with your [visualizers](layers.md). New text goes in front of them, just above [the Post-FX line](layers.md#the-post-fx-line), and you can [move it](#text-and-post-fx) behind a visualizer or below the line. One text layer can hold many **clips**, such as one for each line of a verse. Each clip has its own text, which is a [title, a body](#titles-and-credits), or both, and its own timing, look, place, and animation:

- For more words, add a **clip**. It starts in the look and place of the clip before it, or of the one after when it is the first, so a run of lines matches until you change one.
- For words on screen at the same time as others, add another **text layer**. Clips on one layer cannot overlap.

Text follows its own clips, whatever the visualizers do on the [timeline](timeline.md).

To add your first text:

1. Move the playhead to where the words should appear.
2. Click the **+** on the **Layers** row, or press Ctrl+L, and choose **Text**. See [Adding a layer](layers.md#managing-layers) for the other ways.
3. In the **Add text layer** dialog, type a title, a body, or both, then choose **Confirm**. Cancel adds nothing. **Layer details** is about the layer, and **First text clip** is the first of as many clips as you like; you add the rest later. The dialog opens with the cursor in **body**; Tab and Shift+Tab move between its three boxes:
   - **layer name**: what to call the layer in the editor, such as Chorus, in up to 9 characters. It starts as **Text 1**, or the next number that is free, and never shows on the video.
   - **title** (optional): text above the body, in a style of its own. See [Titles and credits](#titles-and-credits).
   - **body** (optional): the main text. Shift+Enter starts a new line.

   The first clip needs a title or a body. Leave the other empty if you do not want it.

New text starts in the middle of the frame, in the look of a new project's credits, whether or not it has a title. It goes at the end of the text layers, behind the ones before it. The first clip runs for 5 seconds from the playhead. The layer's own page then opens.

A text layer has pages of its own, and so does each of its clips.

### The layer's pages

Click a text layer's row in the navigator to open its own page, **Main**:

| Main | What you set |
| --- | --- |
| General | Whether the text layer is on (off hides all its clips), its lock, **hold all text** (below), its [**layer name**](#naming-text), whether it is [on screen now](layers.md#is-a-layer-on-screen), and whether [Post-FX applies](#text-and-post-fx) to it. |
| Clips | Every clip on the layer, with its start time and words. Click one to open [its own pages](#a-clips-pages). **Add clip** starts a new one at the playhead, or in the next gap when another clip is there. |

The layer's **Style**, **Placement**, and **Animation** pages are for the whole layer. Opening one selects every clip on it, so a change goes to [all of them at once](#several-clips-at-once).

The [**Clips** buttons](#the-clips-buttons) above the tabs are all ticked on the layer's pages, its own page included. Untick a clip to leave it out; the pages are then those of the clips still selected. On a layer with no clips, these pages have only an **Add clip** button.

### A clip's pages

Click a clip in the layer's list, or on the [strip](#text-on-the-strip), to open its pages. They change that clip alone, and the layer's other clips stay as they are:

| Page | Heading | What you set |
| --- | --- | --- |
| Main | Text | The clip's **title** and **body**. Fill in either one, or both. |
| Main | Timing | When the clip starts and ends. **Add clip**, [**Fill with lyrics**](#filling-a-clip-with-lyrics), and **Delete clip**, which asks first, are at the bottom of the page. |
| Style | Title | The title's colour, background, font, size, and, with a body too, the gap between them. It shows while the clip has a title. |
| Style | Body | The body's colour, background, font, and size, and **align**: which side the lines, and the title, line up on. It shows while the clip has a body; with only a title, **align** is under Title. |
| Style | Background, Border | The panel behind the words. While you set the border, the outline and handles on the preview hide so you can see it; point at the text to bring them back. |
| Placement | Placement, Text wrapping | Where the text sits, how big it is, and where long lines break (see [Placing text](#placing-text)). |
| Animation | Transition | How the clip comes on and goes off. **type** is fade, slide, wipe, cascade, and more, or **none** for text that appears and disappears at once. All but none and fade have a **slide direction** too. |
| Animation | Speed | **duration** is how long the transition takes (0.8 seconds unless you change it), and **easing** is how it speeds up and slows down: **linear**, **smooth**, **cubic**, **expo** (the default, fast then settling), or **back** (overshoots a little, then settles). When the clip is on screen for less time than the animation takes, it speeds up to fit. It shows unless **type** is none. |

The layer's Style, Placement, and Animation pages have the same settings. Go between the pages of a layer, or of a clip, with the [tabs](the-editor.md#page-tabs) in the inspector title. To go from a clip back to its layer, click the layer's name in the title, as in Layers > **TXT 1: Credits** > Clip 2 > Style, or its row in the navigator.

Click a text row to edit it, or a colour swatch to pick a colour with a live preview. A clip's pages show the clip selected on the strip, or else the one at the playhead or nearest it. Changing a clip selects it, and a selected clip stays on the pages while the song plays through others, so your changes stay on the clip you started with. Click a gap on the strip to clear the selection and follow the playhead again.

Text normally appears only at its set times. Turn on **View > Hold text on screen** to keep every text layer that is on in view while you work, wherever the playhead is. It is also **hold all text** on a text layer's own page, and V on any of its pages or navigator rows turns it on and off. It is only for the editor: it is never saved or rendered, and it ends by itself when no text layer is on. The clip on show also stays on screen while any page of the layer or its clips is open. When the song plays through one of the layer's clips, you see that clip and its animation instead.

To go from one text layer to another, use the rows in the navigator, or the list on [the Layers page](layers.md#the-layers-page). To arrange them, use the rows in either:

| Do this | To |
| --- | --- |
| Drag a text layer's row up or down, in the navigator or by its handle on the timeline strip, or press M, move it with Up/Down, and press M again | Change what it is in front of. The top row is in front of the ones under it, visualizers included. Esc puts it back. |
| Right-click the row, then **Move below Post-FX** or **Move above Post-FX** | Choose whether [Post-FX changes it](#text-and-post-fx). |
| Right-click the row, then **Rename** | [Name it](#naming-text), or change its name. |
| Right-click the row, then **Duplicate** | Make a copy with the same clips, each in its own look and place, right after it in the list. |
| Right-click the row, then **Select all clips** | Select them, to [change them together](#several-clips-at-once). |
| Choose **Delete text layer** at the bottom of its own page, or right-click the row, then **Delete**, or press Delete on the row | Remove it and all its clips, once you confirm. Ctrl+Z brings it back. |

### The Clips buttons

Every page of a text layer and its clips has a **Clips** line in the inspector title, above the tabs. It says which clips the page is for: pick the clips first, then the tab with the settings you want.

- Each clip on the layer has a numbered button with a tick box, in the order they play. The ticked ones are selected.
- Click the number to select that clip alone. Click the tick box to add its clip to the others, or take it out; at least one always stays selected.
- **All** selects every clip on the layer. Click it again to go back to one. A layer with one clip has no **All**.
- Point at a button to see when its clip starts, and its words.
- Many clips take more than one line, and a long list scrolls. The line stays in view while you scroll the settings.

## Several clips at once

To restyle a whole verse, or move every line of a song, select the clips and change them together:

- Open the text layer's own **Style**, **Placement**, or **Animation** page. That selects every clip on the layer.
- Click the numbered [**Clips** buttons](#the-clips-buttons) above the tabs, or **All** for every clip on the layer. Tick the box on each clip you want; its number selects that clip alone.
- **Select all clips**, in the right-click menu of the layer's row, selects them all too.
- On the [strip](#text-on-the-strip), Ctrl+click adds a clip to the selection, Shift+click extends it, and Ctrl+A takes the clips of every text layer. The clips can be on different layers.

With several selected, the pages are for all of them. The buttons of the selected clips are ticked, and a note after them, such as **+2 on other layers**, counts any that are selected on another layer. A change on the Style, Placement, or Animation page goes to them all, on every layer, as one undo step. Only the setting you change is written, so the clips keep their other differences. The clip selected last is the one on the preview.

| Setting | With several clips selected |
| --- | --- |
| One the clips do not share | Reads **mixed**. |
| A choice or a colour | Starts from the clip selected last, and goes to all of them. |
| A number you step or drag | Moves each clip by the same amount, as far as its range allows. |
| A number you type | Goes to all of them. Enter on a **mixed** number gives them all the one in the box. |
| Dragging the text on the preview | Moves each clip by the same distance. A corner scales each by the same factor. |
| A square on the placement grid | Moves all of them to that spot. |

A title, body, start, and end belong to one clip, so with several selected, Main asks you to select one clip instead. With every clip on the layer selected, Main is the layer's own page. **Delete clips** removes every selected clip, once you confirm. The **Title** settings show when any of the clips has a title, the **Body** settings when any has a body, and the **Speed** settings when any has a transition. **wrap width** changes only the clips that wrap.

If any of the clips is on a locked text layer, nothing changes, and a message says what to unlock.

Click a clip on the strip or in the layer's list to go back to one.

## Naming text

A text layer is listed as **TXT**, its number, and its name, such as **TXT 1: Chorus**, in the navigator, the tabs, and the inspector title, and as **T1: Chorus** on the timeline strip. The number is its place among the text layers, counted from the front, so it changes when you reorder them. New text is named **Text 1**, **Text 2**, and so on unless you type another name. You can clear the name later: with none, the layer shows how many clips it holds instead, such as **TXT 1: 3 clips**, and pointing at its row in the navigator, or its name on the strip, shows its first words.

Change the name when you add the layer, in the **layer name** row on its own page, or by right-clicking its row and choosing **Rename**. A name can have up to 9 characters, so that it fits on the strip. It stays with the layer when you reorder it. Clear it to go back to the number of clips. A copy of a named layer gets a number, such as **Chorus 2**.

The name is only for the editor. For a heading on the video, use a clip's title.

## Titles and credits

A clip's text is a title, a body, or both. Type them in the **title** and **body** rows on the clip's own page, or double-click the clip on the strip to edit the two together. The title sits above the body, in a style of its own, and they animate as one: with the **cascade** animation the panel comes in first, then the title's background, the title, and the body. One layer can hold clips with titles and clips without, such as a run of credits.

Both are optional, but a clip needs at least one: leave the title empty to show only the body, or the body empty to show only the title. On the Style page, the **Title** settings show while the clip has a title, and the **Body** settings while it has a body. Empty either one and its settings go, but they are kept for the next time you fill it in. Adding a clip to any text layer asks for the same two.

A new project has one text layer, **Credits**, in the bottom left. It has two clips of 30 seconds each; change their words to suit:

- **Your Track Title**, from 5 seconds in, for the track's title, artist, and album.
- **Credits**, at the end. It finishes on the song's last whole second, so its animation is over before the music stops.

A clip that does not fit is left out: a song under 65 seconds has no Credits clip, and one under 35 seconds starts with an empty layer. Both clips start in the same look and place. To put the opening title in the middle, say, select that clip and drag it there; the closing credits stay where they are.

## Filling a clip with lyrics

To put a verse on screen a line at a time, make one clip as long as the verse, then let Cleave split it:

1. Add a clip where the verse starts, and drag its end to where the verse finishes.
2. Set its [style, place, and animation](#a-clips-pages). Every line will match it.
3. Right-click the clip on the [strip](#text-on-the-strip) and choose **Fill with lyrics**, or use the button at the bottom of the clip's own page.
4. Type or paste the words, one line for each clip, then choose **Confirm**. Shift+Enter starts a new line.

The lines share the clip's time equally, one straight after another. Blank lines and headings in square brackets, such as `[Chorus]`, are skipped. A note under the box says how many lines there are and how long each will be on screen, and whether the clip's font lacks any of their [letters](#letters-and-symbols). Each line needs at least 1 second, so for more lines make the clip longer first, or fill a clip for each half of the verse.

If the clip already has a body, the box starts with it, so you can split a clip that holds several lines without typing them again. A title is removed, since it would repeat on every line.

The new clips are all selected, ready to [restyle or move together](#several-clips-at-once). To fit the lines to the singing, drag the join between two of them on the strip. Ctrl+Z brings back the one clip.

An equal split is a good start when the clip covers whole bars: four lines over eight bars get two bars each. Turn on [snapping](timeline.md#snapping) before you drag the clip's ends to make that easy.

## Placing text

With any page of a text layer or its clips open, drag the text on the preview. This moves the one clip on show, or [every selected clip](#several-clips-at-once). The outline and handles go while the song plays through another clip of the layer; pause, or select the clip that is playing, to get them back. It works like a [placed visualizer](layers.md#drag-it-on-the-preview), with these differences:

| Do this | To |
| --- | --- |
| Drag inside the text | Move it. |
| Drag a corner | Scale it all: text, padding, and border. The lines break in the same places. |
| Drag the left or right side | Turn **wrap text** on and set the width. Longer lines wrap to fit. |

Text snaps to the same lines as placed visualizers, and to the edges of placed visualizers and other text, so you can line one up with another. That includes the clips just before and after it on its own layer, which is how to match two clips by hand. Alt, Esc, and the arrow keys work the same way too.

The same settings are on the clip's **Placement** page. Under **Placement**:

| Setting | What it does |
| --- | --- |
| x, y | Where the middle of the text sits across and down the frame. It can hang off an edge, up to its middle. |
| scale | The size of the whole thing, from 25% to 400%. |

Under **Text wrapping**:

| Setting | What it does |
| --- | --- |
| wrap text | On holds the text to the wrap width and breaks longer lines to fit; off makes it as wide as its longest line. |
| wrap width | How much of the frame's width the text covers. Dimmed while wrap text is off. |

The first time you turn **wrap text** on, wide text wraps at 40% of the frame, and narrower text keeps its width. After that the clip remembers its width, so you can turn wrapping off and on again without setting it each time.

The grid button at the right of the **Placement** heading opens the same [placement grid](layers.md#placement-grid) as a placed visualizer has, without Full frame. Clicking a square moves the text there. **Position on frame**, in the right-click menu of the Placement page's navigator row, opens it too.

When its words or scale change, text grows away from the edges it is near. Text in the bottom right corner grows up and to the left, so it stays in its corner, and text in the middle grows evenly.

Text covers the same share of the frame in the preview and at any render size. Its font sizes, padding, and border are in pixels on a 1080p frame, so they double at 4K.

## Text and Post-FX

Text above [the Post-FX line](layers.md#the-post-fx-line), where new text goes, is drawn over the finished picture. It keeps its exact colours, and shows even while the picture is faded to black. Text below the line is part of the picture:

- [Mirror](post-fx.md#mirror) reflects it, [Bloom](post-fx.md#bloom) makes it glow, [Colour](post-fx.md#colour) grades it, and [Fade](post-fx.md#fade) takes it to black. The preview shows the real picture, so while Fade covers it you cannot see the text you are editing: move the playhead, or turn Fade off while you work.
- White comes out slightly dimmed, at about 85% with the [Washout Guards](mixer-and-split-screen.md#washout-guards) of a new project and 94% with them off, because it is fitted to the screen along with the rest of the picture. Keep text above the line if it has to be pure white.

You can also put text between two visualizers, so the one in front moves over the words. Most blend modes only add light, so white text still shows through; set that visualizer to **cover** on the [Mixer](mixer-and-split-screen.md#blend-modes) so its bright parts hide the words and its black lets them show, or to **solid** to hide them completely. With split screen on, text goes in front of [the split screen](layers.md#the-split-screen-in-the-list) or behind it, but not between its visualizers. Behind it, the text is hidden until you [blend the split screen](mixer-and-split-screen.md#blending-the-split-screen).

## Text on the strip

Each text layer has a row on the [timeline strip](timeline.md#reading-the-strip) in the same order as in the navigator. The row shows its [name](#naming-text) and a **power** icon that turns it on or off. Its clips show their words, after the title if they have one; point at one to read it in full. A clip slopes up at its start and down at its end for as long as its [animation](#a-clips-pages) takes, whatever the **type**; with **none** its ends are square. Clips on one row can touch but not overlap.

| To do this | Do this |
| --- | --- |
| Add a clip | Double-click a gap, or right-click it and choose Add clip here, then type a title, a body, or both. It takes the look and place of the clip before it. Point at a gap for a reminder. |
| Change a clip's title or body | Double-click it, or right-click it, then **Edit text**. |
| Turn it into a clip for each line of a verse | Right-click it, then [**Fill with lyrics**](#filling-a-clip-with-lyrics). |
| Move it, or change when it starts or ends | Drag it, or drag either end. |
| Split it at the playhead | Ctrl+K. Both halves keep the title, body, and look. |
| Delete it | Press Delete, then confirm. |

Selecting, rolling a join, copying, pasting, and [snapping](timeline.md#snapping) work as they do for [a visualizer's clips](clips.md#selecting-and-changing-clips), including Alt to ignore snap. A selection holds visualizers' clips or text clips, not both, and text clips paste only onto text rows, where they keep their own look and place. Right-click a clip or a gap for the same edits, along with the row's own items such as Rename and Duplicate.

Generate timeline, Fill all rows, Set visualizer cuts, and recording a take all leave text alone. The [bar phase](timeline.md#beats-and-bars) does too, unless **bar phase moves** is on **all layers**. [Snap clips](timeline.md#snapping-clips-in-bulk) moves the text layers you tick, and they start unticked. Moving a song marker takes along the start or end of any text clip sitting on it, as it does for visualizers (see [Moving clips with markers](song-markers-and-generate.md#moving-clips-with-markers)).

Clicking a clip opens [its own pages](#a-clips-pages). If you are on Style, Placement, or Animation you stay on that tab, so you can set the style of one clip after another, or of [several at once](#several-clips-at-once). From anywhere else, a click opens Main. Clicking the name at the start of a row clears the selection and opens the layer's own page.

Undo steps back through changes to a clip's look and place as well as its text and timing. Holding a key, dragging, or trying colours in the picker counts as one step. Deleted text comes back with its look.

## Locking text

Once your credits or a line of lyrics is right, lock it with the lock icon on its navigator row, **lock** at the top of its own page, or L on any of its pages. You can then look through its clips but not change them or their looks, or the layer's name or position in the order, and you cannot turn it on or off or delete it. A message says what to unlock. The other text layers are not affected, and you can still move them past a locked one. A duplicate of a locked text layer starts unlocked.

The timeline's lock holds the clips of every text layer: text, timing, look, and place. You can still turn text layers on and off, and add, name, reorder, duplicate, and delete whole ones.

## Letters and symbols

The bundled font covers Latin, Greek, Cyrillic, and Arabic letters and music notes. Emoji and other scripts, such as Chinese, Japanese, Korean, Hebrew, and Thai, show as boxes.

---

Previous: [Mixer and split screen](mixer-and-split-screen.md) | Next: [Finishing touches (Post-FX)](post-fx.md)
