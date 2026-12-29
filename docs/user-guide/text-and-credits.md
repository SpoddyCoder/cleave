[User guide](README.md)

# Credits cards and text

**Text layers** put words on the video: a credits card with the track title and artist, a label, a caption, or a few lines of lyrics. A new project starts with one card, **Card 1**, which shows the track title near the start of the song and the credits at the end.

![A credits card held on screen](images/overlay-card.png)

## Text layers

Text layers are listed under **Layers** in the navigator, above a line, with your [visualizers](layers.md) below it. Text always sits in front of the visualizers. One text layer can hold many **clips**, such as one for each line of a verse. Each clip has its own words and times, and all of them share the layer's look, place, and animation:

- For more words in the same look and place, add a **clip**.
- For another look or place, or for words on screen at the same time as others, add another **text layer**.

A text layer that shows a title above its words is a [card](#cards).

Text follows its own clips, whatever the visualizers do on the [timeline](timeline.md).

To add your first text:

1. Move the playhead to where the words should appear.
2. Click the **+** on the **Layers** row, or press Ctrl+L, and choose **Text** for plain words or **Card** for a title with words under it. See [Adding a layer](layers.md#managing-layers) for the other ways.
3. Type the words, and the title on a card, then choose **Confirm**. On a card, Tab moves between the two. Shift+Enter starts a new line in the words. Cancel adds nothing.

New text layers are named **Text 1**, **Text 2**, and so on, and cards **Card 1**, **Card 2**, and so on. They go at the end of the text layers, behind the ones before them. The first clip runs for 5 seconds from the playhead. Text starts in the middle of the frame, and a card in the bottom left. The layer's page opens so you can change it. The page has the layer's switch at the top, then one clip's settings, then the ones every clip shares:

| Heading | What you set |
| --- | --- |
| General | Whether the text layer is on, its lock, **hold all text** (below), and its **type**, text or [card](#cards). Off hides all its clips. |
| Clip | One clip: which one you are editing (**2 of 5**), its words, its title on a card, and when it starts and ends. Step **clip** to go to another, or double-click it to type a number. **Add clip** and **Delete clip**, which asks first, are here too. |
| Shared by every clip on this text layer | A label: everything from here down applies to every clip. |
| Placement, Text wrapping | Where the text sits, how big it is, and where long lines break (see [Placing text](#placing-text)). |
| Animation | How each clip comes on and goes off: fade, slide, wipe, cascade, and more. **duration** is how long that takes (0.8 seconds unless you change it), and **easing** is how it speeds up and slows down: **linear**, **smooth**, **cubic**, **expo** (the default, fast then settling), or **back** (overshoots a little, then settles). When a clip is on screen for less time than the animation takes, it speeds up to fit. |
| Title | On a card, the title's colour, background, font, size, and the gap under it. |
| Text | Font, size, colour, and background, and **align**: which side the lines, and the title, line up on. |
| Background, Border | The panel behind the words. While you set the border, the outline and handles on the preview hide so you can see it; point at the text to bring them back. |

Click a text row to edit it, or a colour swatch to pick a colour with a live preview. The page shows the clip selected on the strip, or else the one at the playhead or nearest it. **Add clip** starts the new one at the playhead, or in the next gap when another clip is there.

Text normally appears only at its set times. Turn on **View > Hold text on screen** to keep every text layer that is on in view while you work, wherever the playhead is. It is also **hold all text** on a text layer's page, and V there or on its navigator row turns it on and off. It is only for the editor: it is never saved or rendered, and it ends by itself when no text layer is on. A clip also stays on screen while its own page is open, until the song plays through it, when you see its animation instead.

To go from one text layer to another, use the rows in the navigator, which say how many clips each one holds, or the [tabs](the-editor.md#page-tabs) on the Layers page. To arrange them, use the navigator rows:

| Do this | To |
| --- | --- |
| Drag a text layer's row up or down, or press M, move it with Up/Down, and press M again | Change which one is in front. The top row is in front of the ones under it. It stops at the line above the visualizers. Esc puts it back. |
| Right-click the row, then **Rename** | Give it a name of its own. The name shows only in the editor. |
| Right-click the row, then **Duplicate** | Make a copy with the same look, place, and clips, right after it in the list. |
| Choose **Delete text** or **Delete card** at the bottom of its page, or right-click the row, then **Delete**, or press Delete on the row | Remove it and all its clips, once you confirm. The numbered ones after it move down by one, so deleting **Text 2** makes **Text 3** the new **Text 2**. Names you typed stay as they are. Ctrl+Z brings it back. |

## Cards

A card is a text layer with its **type** set to **card**. Each clip's title sits above its words, in a style of its own, and the two animate as one: with the **cascade** animation the panel comes in first, then the title's background, the title, and the words. Everything else works as it does for any text layer, so a card can hold several clips too, such as a run of credits that share one look.

You can turn any text into a card, or a card into plain text, with **type**, under **General** on its page. The layer stays where it is. If you have not changed its look, it takes the usual look of its new type; once you have styled it, it keeps yours. A numbered name follows the type, so **Text 1** becomes **Card 1**. Changing to text keeps the titles for when you change back. Leave a clip's title empty to show only its words, or its words empty to show only the title.

A new project has one card, **Card 1**, in the bottom left. It has two clips of 30 seconds each; change their words to suit:

- **Your Track Title**, from 5 seconds in, for the track's title, artist, and album.
- **Credits**, at the end. It finishes on the song's last whole second, so its animation is over before the music stops.

A clip that does not fit is left out: a song under 65 seconds has no Credits clip, and one under 35 seconds starts with an empty card. For credits in another place or look, add another card.

## Placing text

With a text layer's page open, drag the text on the preview. This moves every clip in the layer. It works like a [placed visualizer](layers.md#drag-it-on-the-preview), with these differences:

| Do this | To |
| --- | --- |
| Drag inside the text | Move it. |
| Drag a corner | Scale it all: text, padding, and border. The lines break in the same places. |
| Drag the left or right side | Turn **wrap text** on and set the width. Longer lines wrap to fit. |

Text snaps to the same lines as placed visualizers, and to the edges of placed visualizers and other text, so you can line one up with another. Alt, Esc, and the arrow keys work the same way too.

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

The grid button at the right of the **Placement** heading opens the same [placement grid](layers.md#placement-grid) as a placed visualizer has, without Full frame. Clicking a square moves the text there.

When its words or scale change, text grows away from the edges it is near. A card in the bottom right corner grows up and to the left, so it stays in its corner, and one in the middle grows evenly.

Text covers the same share of the frame in the preview and at any render size. Its font sizes, padding, and border are in pixels on a 1080p frame, so they double at 4K.

## Text on the strip

Each text layer has a row on the [timeline strip](timeline.md#reading-the-strip), above the visualizers and in the same order as in the navigator. The row shows its name and a **power** icon that turns it on or off. Its clips show their words, after the title on a card; point at one to read the whole line. Clips on one row can touch but not overlap.

| To do this | Do this |
| --- | --- |
| Add a clip | Double-click a gap, or right-click it and choose Add clip here, then type the words, and the title on a card. Point at a gap for a reminder. |
| Change a clip's words | Double-click it. To change a card's title, right-click it, then **Edit title**. |
| Move it, or change when it starts or ends | Drag it, or drag either end. |
| Split it at the playhead | Ctrl+K. Both halves keep the words and title. |
| Delete it | Press Delete, then confirm. |

Selecting, rolling a join, copying, pasting, and [snapping](timeline.md#snapping) work as they do for [a visualizer's clips](clips.md#selecting-and-changing-clips), including Alt to ignore snap. A selection holds visualizers' clips or text clips, not both, and text clips paste only onto text rows. Right-click a clip or a gap for the same edits, along with the row's own items such as Rename and Duplicate.

Generate timeline, Fill all rows, Set visualizer cuts, and recording a take all leave text alone. The [bar phase](timeline.md#beats-and-bars) does too, unless **bar phase moves** is on **all layers**. [Snap clips](timeline.md#snapping-clips-in-bulk) moves the text layers you tick, and they start unticked. Moving a song marker takes along the start or end of any text clip sitting on it, as it does for visualizers (see [Moving clips with markers](song-markers-and-generate.md#moving-clips-with-markers)).

Undo brings deleted text back with its look, but does not step back through changes to the look, such as font and colour.

## Locking text

Once a card or a line of lyrics is right, lock it with the lock icon on its navigator row, **lock** at the top of its page, or L. You can then look through its clips but not change them, or its look, place, name, or position in the order, and you cannot turn it on or off or delete it. A message says what to unlock. The other text layers are not affected, and you can still move them past a locked one. A duplicate of a locked text layer starts unlocked.

The timeline's lock holds the clips of every text layer, words included. Their look and place can still be changed, and you can still add, duplicate, and delete whole text layers.

## Letters and symbols

The bundled font covers Latin, Greek, Cyrillic, and Arabic letters and music notes. Emoji and other scripts, such as Chinese, Japanese, Korean, Hebrew, and Thai, show as boxes.

---

Previous: [Layout and Mixer](layout-and-mixer.md) | Next: [Finishing touches (Post-FX)](post-fx.md)
