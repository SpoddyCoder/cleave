# Split screen as a group of layers

Make the split screen one group in the Layers list. Visualizers in the group share the frame in regions. Every other layer is an ordinary one that goes in front of the group or behind it, and the list matches what is drawn.

Status: the [names](#names) are changed and step 1 is built. [Step 2](#step-2-blend-mode-and-opacity-for-the-split) is built. Left to do: check the [Washout Guards](#washout-guards) by eye on real songs, over the split screen and behind it, and look at the Mixer card in the editor.

---

## Problem

Layers of any type can now go in any order, but split does not follow that order.

- **The order is ignored.** The regions are always drawn first, with everything else on top. Text listed behind a split visualizer still shows in front of it. `LayerFramePipeline.composite` in [cleave/viz/layer_pipeline.py](../../../cleave/viz/layer_pipeline.py) draws the regions, then the remaining layers over them.
- **Who is in the split is a side effect.** A visualizer leaves it only by being placed or by being above the Post-FX line (`TuningSession.stands_apart` in [cleave/viz/session.py](../../../cleave/viz/session.py)). A full-frame visualizer over the split that still gets Post-FX is impossible.

## Names

The Layout's two modes, stack and split, are now one setting, **split screen**, on or off.

- **Stack** goes. Every project is a stack of layers, and the group is one place in it, so a mode of that name says nothing.
- **Split** alone also means splitting a song into stems and splitting a clip. **Split screen** is the usual film and video term, and works as the name of a row.
- The switch stays, so the two looks can be compared without losing who is in the group.

| Before | Now |
| --- | --- |
| Layout **mode**: stack / split | **split screen**: on / off |
| **Layout: SPLIT** / **Layout: STACK** in the navigator | **Split Screen**, a row of its own with an on/off icon |
| **Switch to split** / **Switch to stack** | **Turn split screen on** / **Turn split screen off** |
| Generate timeline **mode**: stack / split | **arrange as**: layered / split screen |
| "in stack", "in split" in help, messages, and the guide | "with split screen off", "in the split screen" |

The **Split Screen** page holds how it divides the frame, under its switch. The Mixer is a row of its own, over the Washout Guards. Project files still save `mode: stack` or `mode: split`, custom themes keep `nav_split_bg`, and the code keeps `LayoutMode` and `layout.split`, so nothing needs migrating. In the rest of this plan, "the split" is short for the split screen group.

## What it looks like

```
TXT 1: Chorus
VIZ 1: Logo ring
-- Post-FX applies below --
VIZ 2: Sparkles             full frame, over the split
SPLIT SCREEN
    VIZ 3: Drums
    VIZ 4: Bass
    VIZ 5: Vocals
TXT 2: Backdrop words       behind the split
```

With split screen off there is no group, and the list looks as it does today.

## Not included

- More than one split, or a group inside a group. Each would need its own regions, wipes, and settings.
- Text or placed visualizers inside a region.
- Moving a visualizer in or out of the split, or fading the whole split, from the timeline.

---

## Step 1: the group

### Membership

- Each visualizer has an `in_split` setting, on by default and saved with the layer. It is kept while split screen is off, where it has no effect, so switching back and forth loses nothing.
- A visualizer holds a region when split screen is on, `in_split` is on, it is not placed, and it is below the Post-FX line.
- Turning **placed visualizer** on takes the visualizer out of the group, to just in front of it. Turning it off puts it back if `in_split` is on. The setting itself does not change.
- A visualizer added while split screen is on joins the front of the group.
- A visualizer that leaves or joins while the song plays wipes the regions closed or open, as placing one does now.

### Order

- With split screen on, the group's visualizers are next to each other in `session.layer_order`. That run is the group's place, so the order needs no extra entry and the project file's list keeps its shape.
- `set_layer_order` stays the one writer, and refuses an order that breaks up the group. The rules for gathering, moving the group, and joining or leaving it go in [cleave/layer_order.py](../../../cleave/layer_order.py), with no viz imports.
- Turning split screen on gathers the group at the place of its rearmost visualizer, so text between two visualizers ends up in front and does not vanish.
- The session remembers the order from before that. Turning split screen off restores it if no layer has been moved, added, or deleted since. Each switch, with its change of order, is one undo step.
- Loading a project with split screen on whose visualizers are scattered gathers them the same way.
- Gathering can renumber visualizers (**VIZ 2** may become **VIZ 3**). Numbers play a take, so the switch must wait for a take to stop, as reordering does.
- With nobody in the split, the list shows an empty **Split screen** row at the back, with a hint to drag a visualizer in. It draws nothing, so its place does not matter and is not saved.

### The Post-FX line

- In step 1 the group stays below the line. Neither can be moved past the other, and the refusal says why.
- Dragging one visualizer out of the group and over the line takes it out of the split.

### Drawing

- Draw the split, then the layers in front of it. Layers behind it are not drawn, because the split is opaque, including where no visualizer holds a region.
- The list, the on screen now lines, and the timeline strip mark a layer behind the split as hidden by it. `on_screen.py` gives the reason.
- With no visualizers in the split, the path used when split screen is off draws everything.
- Preset curation and the preset browser's plain view keep ignoring the split.

### Moving things

| Action | Result |
| --- | --- |
| Drag the **Split screen** row, or move it with M | The whole group moves as one |
| Drop a visualizer between the **Split screen** row and the group's last visualizer | It joins, at that place |
| Drop it anywhere else | It leaves, or stays out |
| Move up or Move down at the group's edge | One step joins or leaves the group |
| Move up or Move down on a text layer beside the group | It passes the whole group as one place |
| **Move into split screen** / **Move out of split screen** in the right-click menu | Into the front of the group, or to just in front of it |

- The gap after the last visualizer in the group is ambiguous. The lower half of that row means in the group, and the upper half of the next row means behind it. The dragged row is indented while it is in the group.
- Text and placed visualizers cannot join. They pass the group as one place.
- The visualizer's lock holds it in or out. The Split Screen lock holds the **Split screen** row. A locked visualizer still moves with the whole group, as others can move past it today.
- Order and `in_split` change together, so they share one undo step. Extend `layer_order_scope` to cover both.
- A take refuses all of these except moving text.

### Showing the group

- **Navigator, Layers page, and Mixer:** a **Split screen** row with the group's visualizers indented under it. The group folds to its row in each list separately, and nothing can be dragged into it while it is folded. Selecting the row opens **Split Screen**, but on the Mixer, where the row is the card with the blend mode and opacity.
- **Timeline strip:** no extra row, to save height. A bar down the row headers joins the group. Dragging there follows the same rules.
- **Visualizer page:** an **in split screen** row, dimmed with the reason while the visualizer is placed or above the line.
- **Mixer cards:** already leave blend mode and opacity off in the split, and follow the new rule by themselves.
- **Visualizer Cuts:** fades matter once any visualizer is outside the split. While every visualizer is in the split, the page holds only a notice that says so.

### Washout Guards

All the guards are off with split screen on today, since regions never add up to more light than their brightest visualizer. A full-frame visualizer blended over the split breaks that. This is the least certain part of the step.

- The guards can act with split screen on once a visualizer is outside the group, in front of it, not placed, and below the Post-FX line. This depends on the setup and not on the playhead, so the look does not jump as clips come and go.
- **Limiter:** reads the whole frame, as now, but dims only those visualizers. Dimming a region would leave a dark patch.
- **Highlight rolloff and chroma boost:** in per-layer mode, only those visualizers. In composite mode, the whole picture.
- The **Washout Guards** page appears under the Mixer when the guards can act.
- Check by eye: a bright split must not hold a quiet visualizer over it down, and composite mode must not dull the regions. If either looks wrong, limit the guards to per-layer mode while split screen is on.

### Generate timeline

- With **arrange as** on split screen, Generate arranges only the group. Other visualizers keep their clips and presets, as placed ones do, and the dialog names the ones it leaves out.
- With **arrange as** on layered, it arranges every visualizer that is not placed or above the line, whatever its `in_split`.
- The rule must follow what is chosen in the dialog, not whether split screen is on now. `generate_slots` and `repopulate_slots` in [cleave/viz/preset_list_populate.py](../../../cleave/viz/preset_list_populate.py) read only the session today.
- The fill budget stays off for split screen.

### Existing projects

Every visualizer starts in the split, so a released project looks the same. Free layer order and placed visualizers are both unreleased, so only a project made on this branch can have a layer listed behind the split. That layer becomes hidden, and moving it in front brings it back. No migration.

### Build order

1. Rules for membership and order in `layer_order.py`, `session.py`, and [cleave/config_schema/layers.py](../../../cleave/config_schema/layers.py), with tests. Replace the test inside `layer_in_split`, then go through every use of `stands_apart` and `layout.split`: some mean "outside the split" and some mean "placed or above the line".
2. Drawing, in the preview and in a render.
3. Moves, menu items, locks, takes, and undo in [cleave/viz/layer_row_controls.py](../../../cleave/viz/layer_row_controls.py) and [layer_row_menu.py](../../../cleave/viz/layer_row_menu.py).
4. The navigator, Layers page, strip, and visualizer page.
5. Washout Guards, then Generate timeline.
6. Changelog, README, user guide ([layers](../../user-guide/layers.md), [mixer and split screen](../../user-guide/mixer-and-split-screen.md), [timeline](../../user-guide/timeline.md)), and help column.

Parts 2 to 5 ship together. Drawing without the moves, or either without the guards, is worse than today.

**Done when:**

- The list, the preview, and a render agree on what is in front, for text, placed, and full-frame visualizers on either side of the split.
- A full-frame visualizer can sit over the split and still get Post-FX.
- Turning split screen on and off again with no other change gives the same order.
- One Ctrl+Z undoes any move, including one that joins or leaves the split.
- A split screen project with nothing moved draws the same frames as before.

---

## Step 2: blend mode and opacity for the split

Gives layers behind the split a use: with **cover** or **screen**, the dark parts of the presets let them show through.

### Trial

Done, and worth building. The blend was hard-coded and tried on splits of favourites picked at random: four that leave most of the frame black, four that fill about half of it, and four that fill nearly all. Behind each were large words, then a slow full-frame visualizer. From one frame of each:

| Look | Words behind | Slow visualizer behind |
| --- | --- | --- |
| Cover | Look behind the split; readable in parts, mostly lost behind presets that fill the frame | Good behind presets that fill half; barely visible behind full ones; a bright one takes over a dark split |
| Screen | Readable except over white, but look in front | Strong, and washes out if it is bright |
| Solid at 70% | Faint but even | Muted, and the whole split is dimmer |

- Half the favourites fill less than 55% of the frame, so there is often room for something to show through.
- Drawing the split into a buffer and putting that on the frame as a layer works, with hard and feathered regions. With nothing behind, cover and screen gave the same frames as step 1.
- Not tried: frame rate, HDR, and wipes to or from an empty split.

The trial code is removed. Commit `700fbeb3` has it, as a starting point for the buffer: `split_buffer` in `cleave/viz/split_trial.py`, and the changes to `LayerFramePipeline.composite`, which drew the layers behind, then the split into the buffer, then the buffer onto the frame, then the layers in front. It left two gaps that the design below closes: with solid, parts of the frame no visualizer holds darkened what was behind, and the guards took no account of a visualizer behind the split.

### Design

- Two Layout settings, **split screen blend** and **split screen opacity**, starting at solid and 100%, which looks the same as step 1. They go on a **Split screen** card on the Mixer, placed where the group is in the order.
- The split draws into a buffer of its own, in the content frame's colour format, and that buffer goes onto the frame like a layer. `GlMaskedCompositor` clears and fills the content frame today, in both its hard and feathered paths.
- The buffer's alpha records where a visualizer holds a region. Empty parts, and a wipe to or from nothing, then show what is behind, even with solid.
- Skip the buffer when the split is solid at 100% and nothing is behind it, so an ordinary split costs no more than now.
- Layers behind the split are drawn. They are marked hidden only while it is solid at 100% and every part of the frame is held.
- The group can now cross the Post-FX line, since drawing it no longer clears the frame. Above the line it is drawn in `finish_content_frame`, after the display transform.
- The guards can also act when the split itself is blended over a visualizer behind it. The limiter still never dims a single region.

### Build order

1. The two settings, saved with the Layout.
2. The buffer and its alpha, for hard and feathered regions and for wipes, and when to skip it. Then what is marked hidden.
3. Crossing the Post-FX line: the order rules and refusals from step 1, and drawing above the line.
4. Washout Guards with a visualizer behind the split.
5. The **Split screen** card on the Mixer.
6. Measure 4K preview and render. Then changelog, README, user guide, and help column.

### As built

- `render.layout` has `split_blend_mode` and `split_opacity_pct`. The Mixer card has them as **blend mode** and **opacity**, under the same headings as the other cards.
- The split goes straight onto the frame when it is solid at 100%, below the Post-FX line, and either nothing is behind it or its regions fill the frame. Otherwise it goes through the buffer.
- A visualizer is in the split screen whichever side of the line the group is on. Where the ones that would be in it are on both sides, turning split screen on leaves out those above.
- `GlMaskedCompositor` cuts, not wipes, on a seek or while paused, so an empty split shows what is behind at once then.
- Measured at 4K on an RTX 5080 through WSL, compositing three flat layers, not a real project. An ordinary split took 0.3 to 0.6 ms a frame before and after. With a visualizer behind, cover took 0.6 to 0.9 ms and solid at 70% took 0.5 to 0.7 ms.

**Done when** each blend mode works on the split in the preview, a render, and an HDR render, with hard and feathered regions, and an ordinary split runs at the same frame rate as before.

---

## Risks

| Risk | What to do |
| --- | --- |
| Guards that suit overlapping visualizers look wrong over a split | Build them last in step 1, check on real songs, and fall back to per-layer mode |
| Joining or leaving the group by accident while dragging | Indented drop line, one undo step, and menu items as the exact way |
| A layer behind the split seems to have disappeared | Hidden mark in the list and strip, with the reason |
| `stands_apart` is used for two meanings that now differ | Check each use by hand; do not only change the function |
| The extra buffer slows 4K preview and render | Skip it in the ordinary case, and measure before shipping step 2 |
