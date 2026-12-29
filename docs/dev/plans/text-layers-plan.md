# Text layers plan

Labels and lyrics on the video, timed on the timeline strip. One feature covers two roadmap items: lyrics overlay cards, and the text items left over from placement.

Status: phases 1 to 4 are built, then reworked as [text layers and clips](#after-phase-4-text-layers-and-clips), and again when text joined the [one list of layers](../plans-completed/layer-visibility-phase-4.md). The rest is proposed.

Phases 1 to 4 below are the record of how it was built. Where they mention the Overlay section, its Text Layers page, or the opening and closing cards, see [After phase 4](#after-phase-4-text-layers-and-clips) for what there is now.

Related: [roadmap.md](../roadmap.md), [live-tuning-ui](../../../.claude/rules/live-tuning-ui.md), [architecture-principles](../../../.claude/rules/architecture-principles.md).

---

## The idea

A **text layer** is a named set of text clips that share one look.

- The **text layer** owns the style, placement, and animation. It is a row under **Layers** in the navigator, with one page, and a row on the timeline strip.
- Each **clip** owns its words, start, and end.

A label is a text layer with one clip. Lyrics are a text layer with one clip per line. Restyling or moving the text layer changes every line at once. Text that needs another look, such as backing vocals on the other side of the frame, goes on a second text layer.

A card is a text layer whose clips have a title above their words.

## What the user does

| Task | Steps |
| --- | --- |
| Add a label | **Add layer > Text**, then type the words. A clip appears at the playhead. Drag it on the preview to place it, and drag its edges on the strip to time it. |
| Add lyrics | **Add layer > Lyrics**, then paste the words. Each line becomes a clip. |
| Time lyrics | **Tap timing** on the text layer's page. The song plays, and Enter starts each line as it is sung. |
| Fix a line | Select its clip. Edit the words in the inspector, or drag the clip. |
| Restyle | Change the text layer's page once. |

## Decisions

| Question | Decision | Why |
| --- | --- | --- |
| Timeline row per item or per text layer | Per text layer | Forty lyric lines need one row, not forty. |
| Overlapping clips on one text layer | Not allowed; they can touch | Same rule as layer clips. Text that overlaps in time needs its own text layer. |
| Row order | Text rows above the layer rows, split off by a rule | Text draws in front of the layers, and the top row is the front. |
| On/off and lock | The text layer's own switch and lock. The timeline's lock holds its clips too | Turning off the timeline must not hide the lyrics. |
| Fades between lines | The text layer's animation, not Visualizer Cuts | Cards already animate in and out within their time, and short clips shorten the animation to fit. |
| Placement per line | Not now | A drag on the preview always moves the text layer, so its target is never in doubt. |
| Line or word timing | Line | A word at a time is hard to tap and to edit. |

---

## Phase 1: Vertical scrolling on the strip

Useful without text layers, since eight layers already make a tall strip. It comes first because every text layer adds a row.

Today the strip is never shorter than all its rows at nominal height: `clamp_timeline_band_height` in `shell_layout.py` lets the fit height beat the screen limit, so more rows squeeze the preview and inspector.

**Behaviour**

- The strip opens tall enough for all its rows, up to a share of the window height. Past that, the rows scroll.
- The splitter can make the strip shorter than its rows, down to two rows. Taller than its rows, they grow to fill it, as now.
- The time ruler, bar numbers, corner buttons, and the horizontal scrollbar stay put. Only the rows move.
- A vertical scrollbar shows at the right edge, only when there are rows out of view.
- The wheel over the row headers scrolls the rows. Over the clips it still zooms, and Shift+wheel still pans. Ctrl+wheel anywhere on the strip scrolls the rows.
- Up/Down, and selecting a layer in the navigator, scroll the focused row into view. Playback never scrolls the rows.

**Work**

- `timeline_view.py`: a row offset beside the time window, with clamping and "bring row into view". Session only, like the zoom.
- `timeline_strip_layout.py`: `StripLayout` gains the rows' viewport height, content height, and offset. `row_y` applies the offset. `bar_bottom` and the scrollbar follow the viewport, not the last row.
- `timeline_strip_static.py`, `timeline_strip_live.py`: clip rows, flashes, and glyphs to the viewport. Skip rows out of view.
- `timeline_strip_hit.py`: reject hits outside the viewport, so a hidden row cannot be clicked through the ruler or scrollbar. Add vertical scrollbar targets.
- `timeline_panel_cache.py`: the offset joins the static signature.
- `timeline_pointer.py`, `shell_strip.py`: pass the pointer's y and Ctrl to `wheel`, and add the vertical thumb drag.
- `shell_layout.py`, `shell_splitters.py`: split the fit height into a minimum and a natural height. `_drawn_timeline_height` saves 0 for "natural", so a saved height below natural must now be kept.

**Done when**

- Eight layers in a small window leave the preview usable, and every row can be reached by wheel, scrollbar, and keys.
- With all rows in view the strip looks and behaves as it does now.
- Tests cover offset clamping, hit tests at an offset and at a half-hidden row, focus into view, and saved heights below natural.

## Phase 2: Text layers in the project and the render

No controls yet. A project file with text layers loads, saves, and draws in the preview and the render.

**Data**

- New `cleave/text_layers.py`, outside viz: `TextClip(start, end, text)`, and pure functions to add, move, trim, split, and remove clips, and to find the clip at a time. Clips stay sorted, never overlap, and stay inside the song.
- Do not store text in `TimelineLane`. Its cues carry level, blend, role, and preset, which mean nothing for text.
- Each text layer has a stable id for page and undo keys, a name, an enabled switch, a `CardPlacement`, a style, an animation, and its clips.
- The style is one text block, a background, and a border, using the card's existing parsers and defaults. The animation has a type, direction, duration, and easing, with no times of its own.

**Config**

- `render.overlays.text-layers`, a list, empty in a new project. Extend `config_schema/render/overlays.py`, and persist through `persisted_session_payload`.

**Drawing**

- `frame_finish.py` composites a list of timed items in place of its two fixed calls. Each item is a card config, a start, a display time, a held flag, and a cache. The opening and closing cards become two entries in that list.
- A text clip becomes an item by joining its text layer's style to its own words, then uses the same layout, animation, and placement code as a card. Text goes in one block, with no empty second block adding height.
- Draw order: text layers from the bottom of the list up, then the opening and closing cards in front.
- Skip disabled text layers before any work, and find each text layer's current clip by bisection.
- Key each text layer's cached panel by its content, as `panel_surface_key` does. A line change costs one text draw. Measure this in a 4K render.

**Alignment**

- Text is drawn from the left today, which looks wrong for wrapped, centred lyrics. Add an align setting (left, centre, right) to the shared text drawing. text layers default to centre. Cards keep left, with no new setting on their pages.

**Done when**

- The preview and the render put the same text in the same place at the same time.
- Existing projects draw their opening and closing cards exactly as before.
- Tests cover clip functions, YAML round trip, bad values, touching clips, clips shorter than the animation, and draw order.

**Found while building**

- On an RTX 5080 at 4K, one line costs about 1.4 ms a frame, and a line change adds about 0.1 ms. The cost is the upload of the panel, which happens on every frame, so it grows with the size and number of text layers: six lines take about 6 ms, and text that fills a third of the frame about 8.5 ms.
- The bundled font, DejaVu Sans Mono, has Latin, Greek, Cyrillic, Arabic, and music notes. It lacks Hebrew, Devanagari, Thai, Chinese, Japanese, Korean, and emoji. There is no fallback to another font, so those draw as boxes.
- `font.metrics` does not report a missing character: it returns the size of the box. To find one, compare how it draws with how a character no font has, such as U+10FFFF, draws.
- A null character cannot be drawn at all, and a tab may draw as a box. The paste dialog should strip the first and turn the second into a space.

## Phase 3: Navigator, inspector, and preview

Makes a label possible without the strip.

**Navigator and pages**

- Each text layer is a row under **Overlay**, after Closing Card, with an on/off icon. Follow how layer pages are built per layer, since `NAV_ROOTS` is a fixed list.
- **Add text** is on the Overlay page and the Overlay row's right-click menu. A text layer's own menu has Rename, Duplicate, Delete, and Position on frame. Drag to reorder.
- The text layer page has General (enabled), Placement, Text wrapping, Animation, Text (font, size, colour, align), Background, and Border. Share the card's row specs rather than copying them.
- A clip section shows the selected clip's text, start, and end. With no clip selected, it uses the clip at the playhead, then the nearest one.

**Preview**

- `TextLayerPlacementTarget` implements `PlacementTarget`, so dragging, arrow keys, snapping, and the placement grid work. `CardPlacementTarget` and `overlay_controls.py` are keyed by card name, so move the shared part out first.
- The box is measured from the clip on show. The text layer's anchor is what is stored, so lines of different lengths stay lined up on the anchored edge or centre.
- With a text layer's page open, its current clip is held on screen until playback runs through it, as cards do. Overlay's **preview** holds each text layer's current clip too.

**Undo**

- `EditSnapshot` gains each text layer's clips and placement, and the text layer order. Each text layer has its own scope (`text_layer_scope`), and a change to its clips counts as a timeline change too.
- Style changes stay outside undo, as they do for cards, and must not stop an undo. A deleted text layer comes back with its style.

**Done when**

- A user can add, type, style, place, time, duplicate, and delete a label, save, reopen, and render it.
- The text layer's lock blocks all of it.
- README, the user guide, and the changelog cover it.

**Found while building**

- The clip on show is `overlays.selected_text_clip`, a text layer id and a start time, on the session. The strip should set it when a text clip is selected. `TextLayersControls.tick` drops it once the playhead reaches another clip.
- A text layer id is never used twice in a session, since Undo can bring a deleted text layer back.
- A new text layer goes to the top of the list, which is the front.
- Clip edits are in `text_layer_controls.py`, over the pure helpers in `cleave/text_layers.py`. The strip's text clip editor should use the same helpers and undo labels.

## Phase 4: Text rows on the strip

**Row identity**

- Rows are numbers into `layer_z_order` throughout: `focus_row`, `StripHit.row`, context menus, tooltips, and splitter height. Bring in one ordered row list, where each row is a layer or a text layer, and resolve through it everywhere. Do this as its own change with no visible difference.
- The number keys keep naming layers, whatever rows sit above them.

**Rows**

- A text row has the text layer's name, cut to fit, where a layer has its number and stem. Its eye is the text layer's on/off switch. It has no arm, solo, or back-to-timeline button.
- Clips show their words, cut to fit, in one colour set apart from the layer colours. Hover shows the full line.

**Editing**

- Click, Ctrl+click, Shift+click, drag, edge trim, roll, split at playhead, delete, and copy and paste work as on a layer row, with the same snapping and Alt to ignore it.
- Double-click a clip to edit its words. Double-click a gap to add a clip.
- Splitting copies the words to both halves.
- Reuse the pointer gestures, and send edits to a text clip editor beside `ClipEditor` in `timeline_clip_edits.py`. Keep level, blend, cut, and preset out of it.
- A selection holds layer clips or text clips, never both. Text clips paste only onto text rows.
- The timeline's lock governs text rows and layer rows, and each row has a lock of its own. Text rows stay editable while the timeline is off.

**Left alone by timeline commands**

- Generate timeline, Reset timeline, Snap clips, Set visualizer cuts, takes, and moving a song marker do not touch text clips.

**Done when**

- Every gesture works on a text row, with undo, and layer rows behave as before.
- Six text layers over eight layers scroll and draw at full frame rate.
- Tests cover row mapping with and without text layers, locks, mixed selections, and each command that must leave text alone.

**Found while building**

- Rows are named by key: a layer slot, or `text_layer:<id>`. `cleave/viz/strip_rows.py` holds the one ordered list. `focus_row` stays a number, so anything that adds, removes, or reorders a text layer runs inside `keeping_focus_row`, undo included.
- `TimelineControls.editor_for(key)` picks `ClipEditor` or `TextClipEditor` (`timeline_text_edits.py`), so the pointer has one set of gestures. The selection is the same `ClipSelection`, with text keys in it. Setting it also sets `overlays.selected_text_clip`.
- A clip picked on the strip while another plays has to stay picked, or it could not be edited during playback. `TextLayersControls.tick` drops it only when the playhead enters another clip, and never during a drag.
- Double-click on a layer row seeks, and on a text row edits or adds. While text cannot be edited it seeks, as on a layer row.
- Paste writes over the clips under it, as on layer rows. It is the one edit that can remove part of another text clip.
- With six text layers over eight layers at 1920 wide, composing the strip takes about 0.45 ms a frame while playing or scrolling, and 5.4 ms on a frame that pans (3.3 ms with no text), so the static panel did not need splitting up. This was timed without a display. The upload of six panels at 4K was not measured again (see phase 2), so a texture per text layer is still an open choice.

## After phase 4: text layers and clips

In use it was not clear that one text could hold many clips: the page named one clip's words and times beside settings that every clip shares, and only the strip showed the others. Options to share the look, animation, place, or row between texts were considered and dropped, since one text layer with many clips already does all four.

This replaces what phases 3 and 4 say about the navigator, the pages, and the buttons.

- The thing is called a **text layer** everywhere, and its parts are **clips**. The project file key is `text-layers`.
- **Text Layers** is a row under Overlay that opens to list them, each with its clip count, and has the **+**. Its page lists them too. The Text tab is always there and opens that page.
- The text layers' tabs show on that page and on each text layer's, and end with the **+**. The card pages and Overlay's own page no longer have it.
- A text layer's page starts with its on/off switch, then one clip: which of how many, its words and times, **Add clip**, and **Delete clip**. A label, **Shared by every clip on this text layer**, leads into everything else.
- **Add clip** starts at the playhead, or in the next gap with at least a second free.
- Pointing at a gap on a text row shows a tooltip that says to double-click.

**One list of layers.** [Phase 4 of layers and clips](../plans-completed/layer-visibility-phase-4.md) then removed the Overlay section and its Text Layers page. Where it differs from the points above, it wins:

- Text layers are rows under **Layers**, above the visualizers, in the same order as the strip. The only tabs that list them are on the Layers page.
- **Add layer** opens a menu of types: Visualizer, Text, and Card. It is on the Layers row (**+**), the Layers page, Ctrl+L, and every layer's right-click menu, all from `add_items` in `layer_row_menu.py`.
- The opening and closing cards are one text layer of type `card`, with two clips.
- Each text layer has its own lock, and the timeline's lock holds its clips.
- **View > Hold text on screen** replaces Overlay's preview.
- In the project file, text layers are entries in `layers`, read by `config_schema/layers.py` and `config_schema/text_layers.py`. The session holds them in `session.text`.

Not done: keeping two text layers in the same look. **Duplicate** copies one to start from. If matching them by hand becomes a chore, add a command that copies a look to other text layers.

## Phase 5: Paste lyrics

- **Lyrics...** is a fourth item in the Add layer menu, after Card. It opens a dialog with a large text box, and Confirm makes a text layer named Lyrics, at the back of the text layers like any other. It is a text layer of type `text`, not a type of its own. Like Text and Card, it can be added during a take and while the timeline is locked. The dialog's text box must take a pasted song's worth of lines, scroll, and wrap; check what the Add text dialog's box already does first.
- Each line becomes a clip. Blank lines and section headings such as `[Chorus]` are skipped, and the dialog says how many lines it will add.
- Lines are spread evenly from the playhead to the end of the song. They are real clips from the start, so there is no separate "untimed" state to store or show.
- **Edit lyrics** on the text layer's page, under **Clip** beside Add clip, opens the same dialog with the current lines. If the number of lines is unchanged, each keeps its time. Otherwise, matching lines keep theirs, and new ones share the gap between their neighbours. If there is no gap, the line before gives up half its time. The layer's lock and the timeline's lock both refuse it, as they do any change to its clips.
- The Lyrics text layer starts centred near the bottom, wrapped, with no background, and with a short fade.

**Done when** pasting a full song's words gives an editable text layer in one undo step, with accents and non-Latin text either drawn or reported as missing from the font.

## Phase 6: Tap timing

- **Tap timing** on the text layer's page, under **Clip**, starts playback a few seconds before the selected clip, or at the start of the song with none selected. A panel shows the current line, the next line, and the keys.

| Key | Does |
| --- | --- |
| Enter | Start the next line, and end the one before |
| C | Clear the screen, for an instrumental break |
| Backspace | Undo the last tap and jump back to just before it |
| Space | Pause or play |
| Esc | Finish and keep the taps so far |

- Tap times come from `tap_sec`, so the user's tap latency setting applies. Placement snap does not, since singing rarely lands on the grid.
- The last line ends at C, or after the average length of the tapped lines.
- Stopping early spreads the lines not reached over the time left. Lines before the starting clip never move.
- The whole pass is one undo step. While it runs it owns the keyboard, as tap latency calibration does, and recording a take is off. It changes clips, so the layer's lock and the timeline's lock refuse it, and it waits for a take to stop.

**Done when** a user can time a song in one play through, fix the second half in another pass without touching the first, and undo either.

---

## Later

- Import and export timed lyric files (`.lrc`).
- Highlight each word as it is sung, inside a line's clip.
- Time lines from the vocal stem. Its loud and quiet parts could suggest line starts without speech recognition.
- Placement per clip, together with the same idea for layers in the [roadmap](../roadmap.md).

## Risks

- **Phase 4 row identity** touches the most code. Landing it alone, with no visible change, keeps faults easy to find.
- **Strip drawing cost.** The static panel is redrawn when its signature changes, and scrolling changes it on every notch. If that drops frames, draw all rows once and move the picture.
- **Fonts.** Lyrics bring scripts the bundled font does not cover (see phase 2). The paste dialog has to report them.
- **Text upload.** Each panel is uploaded on every frame, changed or not. If six text layers in phase 4 miss full frame rate, keep a texture per text layer and upload only when its text changes.

## Shipping

Phase 1 can ship alone. Phases 2 to 4 make the first text layers release. Phases 5 and 6 are best shipped together, since pasted lyrics are little use until they are timed.
