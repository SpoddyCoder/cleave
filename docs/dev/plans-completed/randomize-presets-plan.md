# Randomize presets plan

One dialog that gives some or all layers a random preset directory, random presets, or both. Status: built (`cleave/preset_randomize.py`, `cleave/viz/preset_randomize_controls.py`); not yet tried in the editor.

Related: [Populate list](../../user-guide/README.md#the-preset-list) (the per-layer fill this reuses), [Generate timeline](../../user-guide/README.md#generate-a-whole-timeline) (the same info-line pattern).

---

## Entry points

- **Layers page:** a **Randomize presets...** button beside **Add layer**. The dialog opens with every unlocked layer ticked.
- **A layer's navigator context menu, and its Preset List page and entry menus:** **Randomize presets...**, with only that layer ticked. On the Preset List menus it sits under **Populate list**.
- **Presets menu** (not Edit, which holds undo and the clipboard): **Randomize presets...**, with the selected layer ticked, or every layer when no layer page is open.

## Dialog

```
+- Randomize presets ---------------------------------------+
| Changes 3 layers. Layer 4 (other) is locked.              |
|   1 - drums    on a timer         38 presets              |
|   2 - bass     each timeline clip 12 clips                |
|   3 - vocals   never              1 preset                |
|                                                           |
| Layers                                                    |
|   1 - drums    [x]                                        |
|   2 - bass     [x]                                        |
|   3 - vocals   [x]                                        |
|   4 - other    [ ] locked                                 |
|                                                           |
| randomize     (*) directory and presets                   |
|               ( ) presets only (keep each directory)      |
|               ( ) directory only (keep presets)           |
|                                                           |
| directory     (*) anywhere in the library                 |
| from          ( ) inside each layer's current directory   |
|               ( ) my favourites                           |
|                                                           |
| same directory for every layer   [ ]                      |
|                                                           |
|                              [ Cancel ]  [ Randomize ]    |
+-----------------------------------------------------------+
```

- **Info line and table** (`FormSpec.info` / `table`): which layers change, and per layer its switching mode and what is replaced (presets, clips, or its own preset). Names locked layers that are skipped. Updates as fields change. With nothing ticked, the info line says so and **Randomize** is disabled.
- **Layers:** one checkbox per layer, labelled by number and stem as on the Layers page tabs. A locked layer shows as a locked field (unticked, cannot change). `FormField` has no checkbox kind yet: add one (a toggle row, Space/Enter/click flips it) rather than faking it with two-option segments.
- **randomize:** vertical radio. Default **directory and presets**.
- **directory from** and **same directory for every layer** show only when **randomize** includes the directory.
  - **anywhere in the library:** any folder that holds presets itself (not one that only holds folders), never Blacklisted.
  - **inside each layer's current directory:** the same, limited to the layer's folder and those under it. When the layer's folder has nothing below it, the layer keeps its folder.
  - **my favourites:** All favourites or one of the favourite tags, picked at random. Offered only when the library has at least one favourite.
  - Prefer a folder that holds enough presets to fill the layer without repeats; fall back to any folder when none does.
- **same directory for every layer:** one random folder shared by all ticked layers.
- The dialog remembers its last values for the session (like `_last_populate_mode`), except the layer ticks, which follow the entry point.

## What each layer gets

| Preset switching | Presets                                |
| --- | ---                                                 |
| never | A new random preset from the directory, as the layer's own preset.|
| on a timer / projectM decides | A new shuffled list, sized as Populate sizes it (`needed_preset_count`, capped by the pool).|
| each timeline clip | A new preset on every clip, as Populate's shuffled option. Clip timings stay. Spares are dropped, as with Populate.|

- **directory only:** changes the layer's preset directory (what it browses and what Populate fills from). The preset, list, and clips are untouched. A layer set to never is left alone: its folder is its preset's, so it cannot change without the preset.
- **No repeats across layers:** a preset already dealt to an earlier ticked layer in this run is not dealt again, while the pool has others left. Within a list, no repeats until the pool runs out (as Populate).
- **Locked layers:** never changed, even if ticked by a stale default.
- **Preview:** a layer previewing a preset ends its preview and plays its new schedule.
- **Undo:** one edit-history step covers every layer's directory, preset, and list (`EditHistory.recording(restores_browse=True)`).
- **After:** a notification, for example "Randomized 3 layers", naming the folders when they fit.
- **Slow scans:** if building the folder pool takes a moment, show the preset browser's spinner over the dialog.

## Where it lands

- Fill logic: reuse `populate_from_directory` in [preset_list_populate.py](../../../cleave/viz/preset_list_populate.py), with a shared "already dealt" set for the no-repeats rule. Folder pool from [preset_library.py](../../../cleave/preset_library.py) (index, favourites, blacklist). Keep the pick logic outside `viz` so it is testable without the editor.
- Dialog: [preset_list_controls.py](../../../cleave/viz/preset_list_controls.py) next to `prompt_populate`, or its own `preset_randomize_controls.py`. Checkbox field kind in [modal.py](../../../cleave/viz/modal.py) and its draw.
- Entry points: Layers page button (row specs / [shell_navigator.py](../../../cleave/viz/shell_navigator.py) beside Add layer), [commands.py](../../../cleave/viz/commands.py) (Edit menu), [navigator_context_menu.py](../../../cleave/viz/navigator_context_menu.py), Preset List page context menu.
- Undo: [edit_history.py](../../../cleave/viz/edit_history.py), one step.
- Docs: CHANGELOG `### Added`; user guide sections under Layers and The preset list; README feature list if it names Populate.

## Tests

- Pool: leaf folders only, Blacklisted excluded, "inside current" scoping, favourites pool, enough-presets preference.
- Per mode: never / timer / projectM / each clip; directory only leaves presets alone.
- No repeats across layers until the pool runs out; same-directory option.
- Locked layers untouched; single undo restores all ticked layers.
