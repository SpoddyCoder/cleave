# Placement plan

Let the user put a layer, a card, or a piece of text anywhere on the frame, at any size, by dragging it on the preview. The first use is an equalizer on the full mix sitting in a corner over a broader visual.

**Status:** agreed, not started. Phase 0 comes first, because its result decides how placed layers are sized.

## Decisions

| Question | Decision |
| --- | --- |
| What can be changed | Position and size. No rotation. |
| Default | Every layer is full frame, so existing projects look the same. |
| Split layout | A placed layer leaves the split. The other layers divide the whole frame, and placed layers always sit above them. |
| Stack layout | A placed layer keeps its position in the Layers list. |
| One placement or many | One per layer for the whole song at first, built so that a clip can carry its own later (see [Placement per clip](#placement-per-clip)). |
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
- The module also holds the shared geometry: box to pixels, clamping, moving, resizing from a handle, and snapping. Phases 3 to 5 reuse it.

Everything on the frame path asks one function, `placement_at(session, slot, t_sec) -> Placement | None`, where None means full frame. At first it ignores the time. No other code reads the layer's fields to decide where to draw.

It returns None in preset curation and while the preset browser auditions a layer, so presets are always judged full frame.

## Phase 0: canvas size test

Presets draw at fixed pixel sizes and feed each frame into the next, so the canvas size changes how they look (see [projectm-render-size](../../../.claude/rules/projectm-render-size.md)). Stretching a 16:9 picture into another shape also squashes circles and LED blocks.

**Proposed rule:** the canvas has the box's shape, at the largest size that fits inside the full-frame canvas. The picture is then scaled down into the box. A 25% x 25% box on a 1080p frame renders at 1920 x 1080, and a 100% x 20% strip at 1920 x 216.

Write a throwaway script that renders each preset for 10 seconds into three boxes (25% x 25%, 100% x 20%, 20% x 100%) in three ways: the proposed rule, a canvas the exact size of the box, and a full-frame picture stretched to fit. Use all five Cleave presets and five busy presets from the favourites. On WSL set `GALLIUM_DRIVER=d3d12`.

Settle these before phase 1:

- [ ] Does the proposed rule keep the look closest to full frame, and do the Cleave presets fill odd shapes without distortion? The Cleave presets do correct for aspect, but may need changes in [cleave-presets](https://github.com/SpoddyCoder/cleave-presets).
- [ ] Does plain linear filtering shimmer when scaling down by four or more? If so, use mipmaps or a step-down pass.
- [ ] Does projectM keep its picture when its canvas is resized while playing, or restart it? This decides what happens at the end of a drag, and matters more for placement per clip.
- [ ] What does each placed layer cost per frame? The rule saves no GPU time in a small box.

## Phase 1: placed layers in stack

### Drawing

- `LayerFbo` in [gl_compositor.py](../../../cleave/gl_compositor.py) gains the resolved placement and edge softness, set each frame in `LayerFramePipeline`.
- `draw_layer` draws all three of its parts inside the box: the normal blend, the shader blend, and the beat flash. Today each covers the whole frame.
- `apply_colour_blend` in [gl_post_process.py](../../../cleave/gl_post_process.py) maps the frame to the box and leaves pixels outside it unchanged. Limit its copy and draw to the box so small layers are cheap to composite.
- Edge softness fades the layer out towards the box edge. It scales opacity, so every blend mode respects it.
- New blend mode **solid**: the layer covers what is below it. Without it an equalizer washes out over a bright background. Add it to [blend_modes.py](../../../cleave/blend_modes.py) and [layer_blend.py](../../../cleave/layer_blend.py) for every layer in stack. Take coverage from the layer's opacity, not projectM's own alpha, which is not reliable. Generate never picks it.

### Sizing

- `preview_sizes_for_session` in [layer_preview_resolution.py](../../../cleave/viz/layer_preview_resolution.py) and `layer_size` in `LayerFramePipeline.build` both use the canvas rule from phase 0. The preview quality scale still applies on top.
- `output_px_scale` assumes the layer canvas covers the frame's width. Give it the full-frame canvas width instead, or bloom and aberration change strength with the box's shape.

### Settings and undo

- Defaults and parsing go in [config_schema/layers.py](../../../cleave/config_schema/layers.py), and saving in `persisted_session_payload`.
- Each layer gets a **Placement** page: **placed** under General, then **Box** (x, y, width, height, edge softness). Buttons set the usual spots: four corners, centre, and full frame.
- The rows go through `LayerMutations` and obey the layer's lock.
- `EditSnapshot` in [edit_history.py](../../../cleave/viz/edit_history.py) gains each layer's placement, with its own scope and a merge key, so a run of steps is one undo.

### Tests

Box geometry; every blend mode drawn only inside the box; flash clipped; soft edges; solid over bright and dark; canvas sizes; config round trip; undo. A full-frame layer must give the same pixels as before. Live and render must place a layer in the same spot at different sizes.

## Phase 2: split, Generate, and the guards

### Compositing

`LayerFramePipeline.composite` draws the split first, then the placed layers over it with `GlCompositor`, without clearing.

**Placed layers stay in the split's layer list but count as inactive.** The mask code already gives inactive layers no region and works out density from active ones, so channel numbers and wipes need no change, and switching **placed** during playback wipes the regions to make room. Check two things:

- `_split_live_slots` and `composite` must build the same active list. Share one helper.
- A layer that has just been placed is still drawn in its shrinking region until the wipe ends, as well as in its box. If that looks wrong, clear the wipe instead.

With every visible layer placed, the background is black.

### Per layer, not per project

Many places ask `session.layout.split` when they mean "is this layer in the split". Add `layer_in_split(session, slot)` and use it where the question is about one layer:

| Where | Effect for a placed layer |
| --- | --- |
| [layer_visibility.py](../../../cleave/viz/layer_visibility.py), `apply_layer_visibility` | Keeps its own blend mode |
| `apply_effect_modifiers` in [layer_pipeline.py](../../../cleave/viz/layer_pipeline.py) | Keeps its own opacity |
| [clip_fades.py](../../../cleave/viz/clip_fades.py) | Clips fade by their cuts |
| [mixer_controls.py](../../../cleave/viz/mixer_controls.py), [shell_inspector_mixer.py](../../../cleave/viz/shell_inspector_mixer.py), [row_specs/mixer.py](../../../cleave/viz/row_specs/mixer.py) | Its card shows blend and opacity |
| [mixer_meters.py](../../../cleave/viz/mixer_meters.py) | No region share |
| [row_specs/timeline.py](../../../cleave/viz/row_specs/timeline.py), [row_specs/track.py](../../../cleave/viz/row_specs/track.py) | Its clips offer opacity and blend |

Layout pages, Generate's mode, and the Washout Guards still follow the project's layout. Whether a layer is placed gates rows, so it joins `view_state_structure_signature()`.

### Generate timeline

Generate treats every layer as a full picture, so it could make a corner equalizer the lead over a black frame. Leave placed layers out of the slots it plans, in both modes, and leave their clips alone. A placed layer with no clips stays on for the whole song. Say so in the dialog's info line when any are left out. Leave them out of the frame fill budget in [fill_budget_spans.py](../../../cleave/viz/fill_budget_spans.py) too.

### Other effects on the whole frame

- **Visual limiter:** skip placed layers in `collect_hot_layers`, so a bright background does not dim the equalizer. Their light still counts in the washout reading.
- **Post-FX:** runs over placed layers as over everything else, so Mirror reflects them. Accept this at first. If it annoys, add a per-layer option to draw after Post-FX.
- **Solo:** a soloed layer stays in its box.

### Tests

Regions ignore placed layers in every pattern, with hard and soft edges; wipes on placing and unplacing; all layers placed; Generate leaves placed lanes untouched in both modes; the limiter skips them; a structure signature test.

## Phase 3: drag on the preview

A left click on the preview only gives it focus today, so the gesture is free.

- **What has handles:** only the item selected in the navigator, while one of its pages is open. Full-frame layers cover each other, so clicking the picture to choose a layer would be a guess. A placed layer shows an outline and eight handles.
- **Move:** drag inside the box. **Resize:** a corner keeps the shape, and a side stretches it.
- **Snapping:** frame edges, centre lines, a safe margin, and the edges of other placed items, with guide lines while snapped. Alt places freely, as on the timeline.
- **Keys while the preview has focus:** arrows nudge, with a larger step on Shift. Esc cancels a drag; otherwise it returns to the navigator as now.
- **During a resize** the current picture stretches, and the canvas is resized on release. Reallocating every frame would stutter.
- **Undo:** one drag is one step, through `EditHistory.begin`, `commit`, and `cancel`.

Build it as `placement_controls.py` (state and edits) and `shell_placement.py` (drawing and hit testing) in `cleave/viz/`. Handles are drawn by the shell over the preview, never into the content frame, so they cannot appear in a render or a still. Convert the pointer to frame shares through the same aspect fit that `present_content` uses. Route presses in `ShellHost` after modals, menus, toasts, and splitters, and before the preview takes focus. Request pointer shapes in `_request_gesture_pointer`; diagonal resize needs new shapes. Hide everything in Play full screen.

The gesture code works on a small interface (read box, write box, resize rule, locked), not on layers, so cards and text plug in later.

**Tests:** pointer mapping with bars at the sides and at the top; each handle; clamping; snapping and Alt; cancel; undo; locked layers refuse.

**Release:** changelog, [README](../../../README.md), a new guide section with a screenshot, and help. Fix the guide where it says a split divides the frame between all visible layers and that blend mode and opacity never apply there. Update "Mixed membership" in the [roadmap](../roadmap.md), which this mostly replaces.

## Phase 4: cards

Cards use one of five positions plus a margin, and every size is in output pixels, so a card looks half as big at 4K as at 1080p.

- **Fields:** an anchor (one of nine points), x and y of that anchor as shares of the frame, a scale, and an optional wrap width. The card grows away from its anchor, so editing the text does not shift it.
- **Sizes** (font, padding, border, gaps) are measured on a 1080-line frame and scaled to the output, so a card looks the same at every resolution.
- **Resize:** a corner scales the text, and a side sets the wrap width. Body text needs word wrap, which it does not have.
- **Handles** show on the card's page, which also holds the card on screen while it is open.
- **Slide animations** move by the card's own size, so check they still read well from the middle of the frame.

Remove `position` and the background `margin` everywhere: [config_schema/render/overlays.py](../../../cleave/config_schema/render/overlays.py), session, rows, help, `panel_position`, and both project templates. Write no conversion or fallback. The section parser skips keys it does not know, so an old project should still open with its cards at the default spots; the only project in use will be regenerated.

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
- Changing shape between clips resizes the canvas mid-song. The phase 0 result says whether that is safe. If it is not, keep one canvas per layer and only move and scale the picture.
- Moving smoothly between two clips' boxes can come after that.

## Not planned

Rotation, cropping, masks shaped other than a box, audio-driven position or size, and more than eight layers.
