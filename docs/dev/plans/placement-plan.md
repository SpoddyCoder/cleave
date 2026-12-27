# Placement plan

Let the user put a layer, a card, or a piece of text anywhere on the frame, at any size, by dragging it on the preview. The first use is an equalizer on the full mix sitting in a corner over a broader visual.

**Status:** phases 1 to 4 done, apart from checks by eye in the editor (see [Sizing](#sizing), [Compositing](#compositing), and [Phase 4](#phase-4-cards)). Phase 5 is next.

## Decisions

| Question | Decision |
| --- | --- |
| What can be changed | Position and size. No rotation. |
| Default | Every layer is full frame, so existing projects look the same. |
| Split layout | A placed layer leaves the split. The other layers divide the whole frame, and placed layers always sit above them. |
| Stack layout | A placed layer keeps its position in the Layers list. |
| One placement or many | One per layer for the whole song at first, built so that a clip can carry its own later (see [Placement per clip](#placement-per-clip)). |
| Render size | A placed layer renders at the pixel size of its box. Speed comes first: presets may look different in a small box, and the user decides whether to accept that. |
| Existing cards | Clean break. The new card fields replace position and margin, with no conversion code. |

Phases 1 to 3 ship together as the headline feature. Phases 4 and 5 can follow in the same release or a later one.

## Model

A new `cleave/placement.py`, with no OpenGL or viz imports:

```python
@dataclass(frozen=True)
class Placement:
    x: float       # centre, 0 to 1 across the frame
    y: float       # centre, 0 to 1 down the frame
    width: float   # share of the frame width
    height: float  # share of the frame height
```

- Shares of the frame, not pixels, so a preview, a 1080p render, and a 4K render agree.
- `LayerRuntime` gains `placed: bool` (default off), `placement: Placement`, and `edge_softness_pct: int`. Switching `placed` off keeps the box for next time.
- The centre stays on the frame, so a layer can hang off an edge but never be lost. Width and height run from 5% to 100%.
- The module also holds the shared geometry: box to pixels, clamping, and the usual spots, then moving, resizing from a handle, and snapping in phase 3. Phases 4 and 5 reuse it.

Everything on the frame path asks one function, `placement_at(session, slot, t_sec) -> Placement | None`, where None means full frame. It is in `cleave/viz/layer_placement.py`. At first it ignores the time. No other code reads the layer's fields to decide where to draw.

It returns None in preset curation and while the preset browser auditions a layer, so presets are always judged full frame. `layer_in_split(slot)`, on the session and on the panel's view state, says whether a layer fills a region: the Layout is split and the layer is not placed.

## Phase 1: placed layers in stack

### Drawing

- `LayerFbo` in [gl_compositor.py](../../../cleave/gl_compositor.py) gains the resolved placement and edge softness, set each frame in `LayerFramePipeline`.
- `draw_layer` draws all three of its parts inside the box: the normal blend, the shader blend, and the beat flash. Today each covers the whole frame.
- `apply_colour_blend` in [gl_post_process.py](../../../cleave/gl_post_process.py) maps the frame to the box and leaves pixels outside it unchanged. Limit its copy and draw to the box so small layers are cheap to composite.
- Edge softness fades the layer out towards the box edge. It scales opacity, so every blend mode respects it.
- New blend mode **solid**: the layer covers what is below it. Without it an equalizer washes out over a bright background. Add it to [blend_modes.py](../../../cleave/blend_modes.py) and [layer_blend.py](../../../cleave/layer_blend.py) for every layer in stack. Take coverage from the layer's opacity, not projectM's own alpha, which is not reliable. Generate never picks it.

### Sizing

A placed layer's canvas is its box in pixels, so a 25% x 25% box draws 1/16 of the pixels of a full frame. The picture maps 1:1 to the output, with no scaling pass and no squashing.

Presets draw at fixed pixel sizes, so many look brighter and fuller in a small box (see [projectm-render-size](../../../.claude/rules/projectm-render-size.md)). Say so in the guide, and that **output** preview quality shows what the render will look like.

- `canvas_sizes_for_session` in [layer_preview_resolution.py](../../../cleave/viz/layer_preview_resolution.py) and `layer_size` in `LayerFramePipeline.build` share one function for the box's canvas size.
- Set a minimum canvas size. A smaller box renders at the minimum, keeping its shape, and is scaled down with linear filtering. Pick the number by eye.
- Placed layers skip the preview quality scale for lower layers, except in the two performance modes. The minimum still applies.
- `output_px_scale` assumes the layer canvas covers the frame's width. Give it the full-frame canvas width instead, or bloom and aberration change strength with the size of the box.

Checked:

- [x] The Cleave presets keep their shape in wide (8:1), tall (2:9), and square boxes, in offscreen renders: circles stay round and the bars and traces fill the box. No change needed in [cleave-presets](https://github.com/SpoddyCoder/cleave-presets).
- [x] projectM restarts its picture when its canvas is resized: presets that build up over time go near black for a frame and take about 20 frames to come back. The end of a drag will blink.

The minimum canvas is 256 x 144 pixels' worth, whatever the shape of the box (`PLACED_CANVAS_MIN_PIXELS`).

Canvases resize once the box has been steady for a quarter of a second (`LayerCanvasSync`). Until then the current picture stretches. While a drag is held it waits, then resizes on release.

Still to check by eye in the editor:

- [ ] Very small boxes look right at the minimum canvas size.
- [ ] The blink after a resize is acceptable.

### Settings and undo

- Defaults and parsing go in [config_schema/layers.py](../../../cleave/config_schema/layers.py), and saving in `persisted_session_payload`.
- Each layer gets a **Placement** page: **placed layer** and edge softness under General, then **Placement** (x, y, width, height). The placement grid sets the usual spots (see [Placement grid](#placement-grid)).
- The rows go through `LayerMutations` and obey the layer's lock.
- `EditSnapshot` in [edit_history.py](../../../cleave/viz/edit_history.py) gains each layer's placement, with its own scope and a merge key, so a run of steps is one undo.

### Tests

Box geometry; every blend mode drawn only inside the box; flash clipped; soft edges; solid over bright and dark; canvas sizes, including the minimum; config round trip; undo. A full-frame layer must give the same pixels as before. Live and render must place a layer in the same spot at different sizes.

## Phase 2: split, Generate, and the guards

### Compositing

`LayerFramePipeline.composite` draws the split first, then the placed layers over it with `GlCompositor`, without clearing.

**Placed layers stay in the split's layer list but count as inactive.** The mask code already gives inactive layers no region and works out density from active ones, so channel numbers and wipes need no change, and switching **placed layer** during playback wipes the regions to make room. `_split_live_slots` and `composite` share `_split_active_slots`.

Still to check by eye in the editor:

- [ ] A layer placed during playback is still drawn in its shrinking region until the wipe ends, as well as in its box, and that copy stretches when the canvas takes the shape of the box. If it looks wrong, clear the wipe instead.

With every visible layer placed, the background is black.

### Per layer, not per project

Many places ask `session.layout.split` when they mean "is this layer in the split". `layer_in_split` answers where the question is about one layer:

| Where | Effect for a placed layer |
| --- | --- |
| [layer_visibility.py](../../../cleave/viz/layer_visibility.py), `apply_layer_visibility` | Keeps its own blend mode |
| `apply_effect_modifiers` in [layer_pipeline.py](../../../cleave/viz/layer_pipeline.py) | Keeps its own opacity |
| [clip_fades.py](../../../cleave/viz/clip_fades.py) | Clips fade by their cuts |
| [mixer_controls.py](../../../cleave/viz/mixer_controls.py), [shell_inspector_mixer.py](../../../cleave/viz/shell_inspector_mixer.py), [row_specs/mixer.py](../../../cleave/viz/row_specs/mixer.py) | Its card shows blend and opacity |
| [mixer_meters.py](../../../cleave/viz/mixer_meters.py) | No region share |
| [row_specs/timeline.py](../../../cleave/viz/row_specs/timeline.py), [row_specs/track.py](../../../cleave/viz/row_specs/track.py) | Its clips offer opacity and blend |

Layout pages, Generate's mode, and the Washout Guards still follow the project's layout.

### Generate timeline

Generate treats every layer as a full picture, so it could make a corner equalizer the lead over a black frame. Leave placed layers out of the slots it plans, in both modes, and leave their clips alone. A placed layer with no clips stays on for the whole song. Its presets, switching, and opacity stay as they are too, and Generate refuses when every layer is placed. Say so in the dialog's info line when any are left out. Leave them out of the frame fill budget in [fill_budget_spans.py](../../../cleave/viz/fill_budget_spans.py) too.

### Other effects on the whole frame

- **Visual limiter:** skip placed layers in `collect_hot_layers`, so a bright background does not dim the equalizer. Their light still counts in the washout reading.
- **Post-FX:** runs over placed layers as over everything else, so Mirror reflects them. Accept this at first. If it annoys, add a per-layer option to draw after Post-FX.
- **Solo:** a soloed layer stays in its box.

### Tests

Regions ignore placed layers in every pattern, with hard and soft edges; wipes on placing and unplacing; all layers placed; Generate leaves placed lanes untouched in both modes; the limiter skips them.

## Phase 3: drag on the preview

- **What has handles:** only the layer selected in the navigator, while one of its pages is open. Full-frame layers cover each other, so clicking the picture to choose a layer would be a guess. A box shows only while `placement_at` gives one, so none shows in preset curation or while the preset browser auditions a layer. A locked layer shows a plain outline.
- **Move:** drag inside the box. **Resize:** a corner keeps the shape, and a side stretches it. An edge can be grabbed along its whole length, not only at its handle. Handles of a box that fills the frame or hangs off it sit just inside the preview, so all eight stay in reach.
- **Snapping:** frame edges, centre lines, the safe margin, and the edges of other placed layers, with guide lines while snapped. Alt places freely.
- **Keys while the preview has focus:** arrows nudge by 0.1% of the frame, or 1% with Shift, ahead of the Shift+Left / Right seek. Esc cancels a drag; otherwise it returns to the navigator.
- **Undo:** one drag is one step. The step begins when the box first changes, so a click records nothing. A drag during a recorded take joins the take's step.

Where it lives: geometry in [placement.py](../../../cleave/placement.py) (`move_box`, `resize_box`, `snap_lines`), state and edits in [placement_controls.py](../../../cleave/viz/placement_controls.py), and drawing and hit testing in [shell_placement.py](../../../cleave/viz/shell_placement.py). The pointer maps to shares of the frame through `present_dest_rect` in [gl_fit.py](../../../cleave/gl_fit.py), which `present_content` uses too.

Cards and, in phase 5, text items plug in through `PlacementTarget`: its box, the state a drag changes and Esc restores, its handles, its own move and resize rules, and where the nine spots put it.

## Phase 4: cards

- **Fields:** `CardPlacement` in [placement.py](../../../cleave/placement.py) holds an anchor (one of nine points), x and y of that anchor as shares of the frame, a scale, wrap on or off, and a wrap width as a share of the frame's width, which is kept while wrap is off. The card grows away from its anchor, so editing the text does not shift it. The anchor is not a setting: moving the card picks the one nearest the frame edges it sits by (`nearest_anchor`), and a grid square sets its own. The page shows x and y as the middle of the card, as for a layer. It replaces `position` and the background `margin`, with no conversion: an old project opens with its cards at the default spot.
- **Sizes** (font, padding, border, gaps) are measured on a frame whose shorter side is 1080 and scaled to the output. For a wide frame that is a 1080-line one; an upright frame goes by its width, so its cards still fit. [overlay_card_layout.py](../../../cleave/viz/overlay_card_layout.py) measures text at one large size, so the box and the line breaks are the same at every resolution. Fonts are drawn at whole pixel sizes, so the text itself can be up to about 3% wider or narrower than its measure, and the difference is shared between its two sides.
- **Limits:** a card's centre stays on the frame, as a layer's does, and the drawing enforces it too, since the text can grow. Its size has no limits of its own, only its scale (25% to 400%) and wrap width (5% to 100%).
- **Resize:** a corner changes the scale and the wrap width together, so lines break in the same places. A side sets the wrap width and turns wrap on. The top and bottom have no handles, since the text sets the height.
- **Hold:** a card stays on screen at rest while its page is open. While the song plays through the card's own time it animates instead, unless it is being dragged, or its animation could not be tuned from its page. The handles follow the card at rest throughout. Play full screen holds nothing.
- **Slide:** a card travelled its own size, so in the middle of the frame it popped up at full opacity. **slide** now starts from off the frame. **slide-fade** still travels its own size, since the fade hides the start, and cascades and wipes stay inside the card.
- **Undo** has one scope for both cards, `OVERLAY_SCOPE`, under the Overlay lock.

Still to check by eye in the editor:

- [ ] Dragging feels steady. Text steps between whole font sizes inside a box that resizes smoothly.
- [ ] Letting a card go when the song reaches its time, and holding it again after, does not look like a fault.

### Placement grid

One popover, for layers and cards alike, in place of a page of buttons per item. A button on the page's Placement heading opens it while the item has a box on the preview. It has nine squares in the frame's shape, and **Full frame** for an item whose size is free. State and keys are in [placement_grid.py](../../../cleave/viz/placement_grid.py), and drawing and the pointer in [shell_placement_grid.py](../../../cleave/viz/shell_placement_grid.py). It works on a `PlacementTarget`, so phase 5's text items get it for free.

## Phase 5: text items

Any number of short text labels, placed and resized like cards, each with its own start, end, and animation.

- A list under **Overlay**, with add, duplicate, reorder, and delete. Opening and closing cards stay as they are.
- Share the card's text drawing, animation, and placement code. Do not copy it.
- Make the frame path take a list of timed items, since the roadmap's lyrics cards need the same thing.
- Open: whether items get a row on the timeline strip or only times on their page. Decide at the start of this phase.

## Placement per clip

Later, but phases 1 to 3 must not block it.

The layer's placement stays as the default, and a clip can carry its own. An equalizer could sit in a corner for the verse and fill the frame for the drop.

- `SlotCue` gains `placement: Placement | None`, where None means "use the layer's". It works as `blend` does today, and `placement_at` is the only reader that changes.
- A clip also needs a way to say "full frame", so placed or not has to be part of what it stores.
- Dragging on the preview needs a clear target: the layer, or the selected clip.
- Changing shape between clips resizes the canvas mid-song. The check in phase 1 says that is not safe, since the picture restarts: keep one canvas per layer and only move and scale the picture.
- Moving smoothly between two clips' boxes can come after that.

## Not planned

Rotation, cropping, masks shaped other than a box, a full-detail render option for small boxes, audio-driven position or size, and more than eight layers.
