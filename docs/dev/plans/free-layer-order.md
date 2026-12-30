# Free layer order, and a movable Post-FX line

Parts 1 and 2 are done; parts 3 and 4 are not started. Any layer can go anywhere in the stack, whatever its type, and the user decides which layers Post-FX applies to by putting them above or below a line in the list.

Today text always sits in front of the visualizers, and Post-FX always covers every visualizer and no text. Two examples of what this plan allows:

- A chorus line that sits between two visualizers, so the front one moves over the words.
- A Milkdrop border above the line. The fade brings the picture up from black underneath it, while the border stays crisp and at full strength from the first frame.

Four parts, in this order, each its own commit or more:

1. One order for all layers, and drawing in that order.
2. The line and free dragging in the editor.
3. The **cover** blend mode.
4. The new Layers page.

Parts 1 and 2 must ship in the same release. Image layers come later, with their own plan; [Image layers](#image-layers-later) says what this plan leaves ready for them.

---

## The rules

### Order

- One list, front to back, holds every layer and one Post-FX line.
- Layers keep their type tags and numbers: **VIZ 1**, **TXT 1**. A number counts layers of its own type only, from the front. So a text layer between two visualizers changes no visualizer's number, and keys 1 to 8 and takes work as they do now.
- A locked layer stays where it is, though others can move past it, as now.

### The Post-FX line

- **Above the line:** drawn after Mirror, Bloom, Colour, and Fade, so none of them touch it.
- **Below the line:** part of the picture, so all of them apply, to text too. Mirror reflects words, Bloom makes them glow, and Fade takes them to black.
- Any layer of any type can go on either side. The line can be at the very top (Post-FX applies to everything) or the very bottom (to nothing).
- The line is one setting for all four effects. Choosing sides for each effect is out of scope.
- The line stays in the list when every Post-FX effect is off, dimmed, since it still decides what the Washout Guards cover.

### Washout Guards

They work on the picture, so they cover what is below the line and leave out what is above it. Otherwise the visual limiter would dim a border the user has asked to keep crisp. For a visualizer above the line:

- The visual limiter does not dim it, and its light does not count as washout.
- Highlight rolloff and chroma boost skip it, in both their composite and per layer modes.
- The Mixer's Output card does not measure it, since the card reads the picture before Post-FX. Its own light meter still works.

Text below the line does count as washout. Captions cover too little of the frame to matter, but check it with a large, pale text background.

The display transform, the gentle rolloff that always runs, also stays below the line. Running it again over the finished frame would dim text and highlights it has already fitted. So with the **add** blend mode, bright visualizers above the line can burn out to white. That is what add is for, and the other modes do not do it.

### Split layout

The split fills the whole frame, so anything behind it would be hidden. The rule extends the one placed visualizers follow now:

- Visualizers that are below the line and not placed divide the frame between them, and are drawn first.
- Everything else below the line is drawn over the split in list order: text and placed visualizers.
- A visualizer above the line leaves the split, whether placed or not, and is drawn over the whole frame or in its box. Moving one across the line while the song plays wipes the regions closed or open, as turning **placed visualizer** on or off does.

So under a split, a text layer behind a split visualizer in the list still shows in front of it. The help for the line and the user guide must say so.

### Generate timeline

It leaves visualizers above the line alone, along with their clips and presets, as it does placed ones. A border is not a full picture to lead with. Populate all lists skips them for the same reason. If every visualizer is above the line or placed, Generate refuses and says why, as it does now when all are placed.

### Previewing one preset

Preset curation, and a layer borrowed by the preset browser, ignore the line and hide text, as they skip Post-FX now.

### Defaults

| Case | Where it goes |
| --- | --- |
| New project | Credits, the line, then the visualizers |
| New text | Just above the line, behind any other layers there |
| New visualizer | At the back |
| Duplicated text | Just behind its original, as now |

### Performance

No more layers are drawn than now, and no more Post-FX passes run. The same draws happen in a different order, some of them after Post-FX. Nothing here has been measured, so compare frame times before and after part 1 with eight visualizers and three text layers, some of each above the line. A large slowdown means a mistake in the GL state handling, not a cost to accept.

---

## Part 1: one order, and drawing in it

### Live state

`TuningSession` has two lists now: `layer_z_order` (visualizer slots) and `text.text_layers`. They cannot say where text sits among the visualizers.

- Add `layer_order: list[str]`: row keys, front to back (a slot, or `text_layer:<id>`), and one `POST_FX_LINE` key.
- `layer_z_order` becomes a read-only property: the visualizer slots of `layer_order`. About 70 places read it, and they keep working. The few that write it change: `add_layer_to_session` and its remove counterpart in `session.py`, `layer_lifecycle_controls.py`, and `editor_mode_controls.py`. `CleaveConfig` gets the same field and property.
- `text.text_layers` stays a list, since it holds the layers themselves, and stays in `layer_order` order. One function, `set_layer_order(session, order)`, is the only writer of the order. It sorts `text.text_layers` to match and checks that every layer and the line appear exactly once.
- `above_post_fx(session, key)` answers which side a layer is on, false for all while `render_sections_active` is false. Nothing else compares positions with the line.
- `strip_rows.strip_row_keys` returns `layer_order` without the line, and no text in curation.

`layer_in_split` adds "and below the line", in both `session.py` and `tuning_view_state.py`. That alone corrects the fades (`clip_fades.py`), the Mixer, the meters, and the layer pipeline. These read `placed` directly to leave a visualizer out, and need "placed, or above the line" from one shared helper instead:

- `visual_limiter.py` (`placed_slots`)
- `preset_list_populate.py` (`generate_slots`, `repopulate_slots`)
- `fill_budget_spans.py`
- `timeline_preset_controls.py`, only for its wording: the dialog's "Leaves out placed ...", its help, and the refusal when every visualizer is placed must cover visualizers above the line too

Leave the other readers of `placed` alone. They ask about the box, not about which pictures count.

### Drawing

`LayerFramePipeline.composite` draws the visualizers, then `finish_content_frame` runs Post-FX and draws text. The new sequence:

1. Clear, or draw the split.
2. Draw the layers below the line, back to front, visualizers and text together.
3. Run the display transform, the guards, the limiter's sample, the Mixer's probe, then Mirror, Bloom, Colour, and Fade, as now.
4. Draw the layers above the line, back to front.
5. Dither, encode, and present.

Points to get right:

- One function draws a run of mixed layers, used by steps 2 and 4: `GlCompositor.draw_layer` for a visualizer, `composite_card_with_alpha` for text. `_text_cards` in `frame_finish.py` becomes a lookup of one text layer's clip.
- Step 2 needs the held text, the panel cache, and the song's length, which only `finish_content_frame` receives now. Live play (`app.py`) and the render (`render.py`) must pass the same things to both steps, or the preview and the render will differ.
- Step 4 runs outside `post_process.batch()`, since the **colour** blend mode is a post-process pass that saves GL state itself. Visualizer textures still hold this frame at that point.
- Step 4 must draw no visualizers while `blank_visualizers` is set. `finish_content_frame` does not know about that flag yet.
- The SDR dither runs before text now, so text stays crisp. Keep it there when only text is above the line. With a visualizer above the line, run it after step 4, or that visualizer's gradients will band.
- HDR renders: text above the line stays at SDR white, as now. Visualizers above the line use the same scale, with 1.0 as SDR white. Text below the line goes through the display transform, which must leave it at SDR white; check this with a render.
- All text shares one overlay texture. That is safe because each upload is drawn before the next, but the texture is recreated whenever the size changes. If the measurements show a cost, give each text layer its own texture and upload only when it changes.

With the line in its default place, every frame must be identical to today's. That is the main test for this part.

### Project file

`layers` is already one list, front to back. The line is one more entry:

```yaml
layers:
  - id: layer_1
    type: visualizer
  - id: post_fx
    type: post_fx
  - id: text_1
    type: text
  - id: layer_2
    type: visualizer
```

- Drop the "a text layer must come before the visualizers" error in `config_schema/layers.py`.
- More than one line is an error.
- With no line, it goes in front of the first visualizer. Projects made before this change open and look the same, since all their text comes first. This is the default for a missing entry, not a conversion.
- Both templates in `assets/project-templates/` get the line. `default_credits.py` finds the credits layer by type, so check that it skips the line.
- `persist_layers` writes in `layer_order`. `ConfigSaveController` compares against the order from before a move began; that becomes the whole order.

### Undo

Text reorders can be undone now, and visualizer reorders cannot. With one list, a mixture would be confusing, so every reorder becomes one undo step, including moving the line.

- `EditSnapshot` holds `layer_order`. It counts as a change, so every reorder must go through the history: undo stops when it finds a change made outside it.
- Adding or deleting a visualizer is not undoable, and already stops undo of the steps before it. That stays as it is, so a restored order always has the same visualizers.
- `_moved_text_layers` and `_text_scopes` work out which text layer moved. Extend them to any key, so that undo opens the page of the layer it moved.

---

## Part 2: the line and dragging in the editor

### Moving layers

- Drag a layer's handle to any place in the navigator or on the strip, across other types and across the line.
- M then Up/Down, and **Move up** and **Move down** in the right-click menu, move one place at a time. Crossing the line is one place.
- Right-click also offers **Move above Post-FX** or **Move below Post-FX**, whichever applies. It puts the layer next to the line on the other side.
- Layers are moved by one controller. Move mode, drag, cancel, and confirm for visualizers and text merge into `LayerRowControls`, and come out of `LayerLifecycleController` and `TextLayersControls`. Moving a visualizer still calls `apply_preview_resolutions`.

### The line

- It reads **Post-FX applies below** in the navigator. It replaces the plain rule between text and visualizers there. On the strip, where rows are short, it is a rule with a tooltip.
- Drag it by its handle in the navigator to move it past layers. The strip shows it but does not drag it.
- It is not a stop for the arrow keys. From the keyboard, move a layer across it instead.
- Double-click it to open the Post-FX page.
- The Post-FX lock holds the line in place, but not the layers: moving a layer across it is an edit to the layer, so the layer's own lock decides.

### During a take

Visualizers cannot be reordered during a take, since their numbers play it. The line cannot move either, since that can change the split. Text can still move, across visualizers and the line.

### What assumes text comes first

| Area | Files | Change |
| --- | --- | --- |
| Places | `strip_rows.py` | `row_place` counts places in the whole order. `rows_like` stays, for selection and paste only: the rows of one type, which may now have other rows between them |
| Navigator | `navigator.py`, `shell_navigator.py` | Build rows in order. `rule_above` between types goes, and the line is a node of its own. Drag spans cover every row and the line |
| Strip rows | `timeline_strip_state.py`, `timeline_strip_layout.py`, `timeline_strip_static.py`, `timeline_strip_live.py`, `timeline_overlay.py`, `timeline_panel_cache.py` | Replace the `text_rows` count, and tests such as `row < text_rows`, with each row's own type |
| Strip height | `app.py`, `shell_splitters.py` | The extra space is for the line, not for the change from text to visualizers |
| Strip drag | `timeline_pointer.py` | Drop anywhere in the order. The current code finds a row by adding to the first row of its type |
| Clip selection and paste | `clip_clipboard.py`, `timeline_clip_edits.py` | Still one type at a time. Shift+click and paste over several rows skip rows of the other type |
| Menus | `layer_row_menu.py` | "Already the first visualizer" becomes "Already at the front". Add the two Post-FX moves |
| Mixer | `shell_inspector_mixer.py` | Cards stay visualizers only. The line shows between cards. Dropping a card puts it next to the card it passed, on the far side, and leaves other layers where they are |

Check that a drag is steady when rows have different heights and the line is thinner than a row: `drop_index` handles this by row centres, but the line needs a span of its own.

### Showing which side a layer is on

The line already shows it in every list. On a layer's own page, add a read-only **post-fx** row, `applies` or `skipped (above the line)`, that opens the Post-FX page. Post-FX pages need a sentence in their help on the line.

---

## Part 3: the cover blend mode

Without it, putting text behind a visualizer disappoints. **colour**, **screen**, **add**, and **lighten** only add light, so white text stays white behind them. **solid** covers the text, but its black areas do too.

**cover** hides what is behind the visualizer's bright parts and lets it show through the dark ones:

- For each pixel, take the visualizer's brightest channel at its opacity. How much it covers rises smoothly from 0 at black to 1 at a middling brightness.
- The result is the visualizer's colour plus what is behind it, times one minus the cover.

Cover has to rise faster than brightness. If it matched brightness, a half-grey shape over white text would add up to white and hide nothing. Start with full cover at 50% brightness and settle the curve by eye on real presets, watching for dark outlines where cover runs ahead of the colour.

- Add `cover` to `BLEND_MODES`, next to **solid**, with help such as "bright parts cover what is behind; black is see-through".
- It needs a shader to work out the cover, but not a copy of the picture behind: output the cover as alpha and use the same GL blend as **solid**. It must respect the box, edge softness, opacity, and tint, as the other modes do.
- Clips can set it, since they take any blend mode. In a split it draws as **screen**, as **colour** does.
- Clamp the cover at 1 for HDR.
- Do not change the default blend mode, or what Generate timeline picks.

---

## Part 4: the Layers page

One list in place of the tabs:

```text
[Add layer]

* TXT 1: Credits    "Directed by..."
-------- Post-FX applies below --------
* VIZ 1: Drums      amandio c - feel the beat
* TXT 2: Chorus     "Hold on to the light"
o VIZ 2: Bass       next clip at 1:58

Visualizers
[Randomize presets...]  [Mixer]
```

- **Add layer** comes first and opens the same menu as now.
- Each row has a dot, filled while the layer is on screen, its name, and what it shows: the preset's name for a visualizer, the clip's first words for text. While it is not on screen, the row is dimmed and gives the reason instead, from `on_screen.py`.
- Click or Enter opens the layer's page. Right-click opens the menu its navigator row has. Up/Down move between rows.
- Rows can be dragged by a handle, and so can the line, with the same controller as the navigator.
- On/off, solo, and lock stay out: the navigator has them just above.
- **Randomize presets** and **Mixer** sit under a **Visualizers** heading, since that is all they change.
- In preset curation the page has no list or buttons, as now.
- The dot and reason follow the playhead, so they must not count as a change to the page's structure, or the page is rebuilt every frame.

Remove the Layers page's tabs, and with them `page_tabs_wrap` and the wrapped tabs it turns on, which no other page uses.

---

## Image layers, later

An image layer will be a third type in the same list. It needs no rules of its own for order, the line, the split, or undo. A logo goes above the line, a background photo at the back. Two things to settle in its plan:

- A large pale image below the line counts as washout, so the visual limiter would dim the visualizers for it. It probably has to be left out of the reading.
- Upload an image to the graphics card once, not on every frame.

---

## Tests

- **Drawing, default order:** frames identical to before, for stack, split, placed visualizers, and an HDR render.
- **Drawing, new orders:** text between visualizers; text below the line under each Post-FX effect; a visualizer above the line at full strength while Fade is at black; the line at the top and at the bottom.
- **Guards:** a visualizer above the line is never dimmed and never raises the washout reading; per layer rolloff and chroma boost skip it.
- **Split:** a visualizer crossing the line leaves or joins the regions with a wipe; text below the line draws over the split.
- **Project file:** saving and loading keeps the order and the line; no line; two lines; text between visualizers.
- **Undo:** reorder of each type and of the line; undo still refused after a visualizer has been added or deleted since.
- **Editor:** drag and move mode across types and the line, on the navigator and the strip; locks; a take; Shift+click selection and paste with other rows between.
- **Preview and render match** for the same moment of a project with layers on both sides of the line.
- **cover:** black shows what is behind, mid-grey and above hide white text, opacity 0 changes nothing.

Look at in the editor: the border example, a caption behind a **cover** visualizer, Mirror with text on each side of the line, and dragging across the line while the song plays.

## Docs to update

- [CHANGELOG.md](../../../CHANGELOG.md): a bullet for each part.
- User guide, with the line in part 2: white text below the line comes out slightly dimmed, since the display transform and Highlight rolloff treat it as part of the picture (about 85% white with the default guards, 94% with them off; text above the line stays pure white). Text below the line is also covered by Fade while you edit it, since the preview shows the real picture.
- User guide: [layers.md](../../user-guide/layers.md) and [text.md](../../user-guide/text.md) both say that text always sits in front. [post-fx.md](../../user-guide/post-fx.md) says that text is never reflected, faded, or graded. [layout-and-mixer.md](../../user-guide/layout-and-mixer.md) covers blend modes, the guards, and the split. [the-editor.md](../../user-guide/the-editor.md) describes the Layers page's tabs, and [timeline.md](../../user-guide/timeline.md) the strip.
- Help column: Add layer, the blend modes, and every Post-FX page.
- [AGENTS.md](../../../AGENTS.md): the Layers bullet ("text layers in front of them") and the file map.
- Module docstrings that state the old rule: `strip_rows.py`, `layer_row_controls.py`, `frame_finish.py`, `layer_composite.py`.

## Decisions to confirm

Each has a default above, so work can start without an answer.

1. **Guards stop at the line.** The Washout Guards skip what is above it, as Post-FX does.
2. **Above the line means out of the split.** A visualizer there fills the frame, or its box, over the regions.
3. **Generate timeline skips visualizers above the line.**
4. **Every reorder can be undone,** visualizers included.
