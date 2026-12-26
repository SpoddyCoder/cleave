# Preset browser audition plan

Two changes to the preset browser, from [todos.md](../todos.md), Editor:

1. **Solo while trying presets:** a button and S show the layer on its own.
2. **Open with no layer from the library:** presets play alone on a borrowed layer, and **Use on layer...** asks where to put the one you like.

Both rest on one new piece of state, so part 1 lands first. Each part is its own commit, with its tests and docs.

**Status:** both parts are built. The check in the editor is still to do.

## Approach

`TuningSession` gains `audition: LayerAudition | None`, never saved:

```python
@dataclass(frozen=True)
class LayerAudition:
    slot: str
    borrowed: bool = False  # part 2: no layer was chosen
```

Two rules keep it contained:

- **Only the picture follows the audition.** The strip, the navigator, recording, and overrides keep describing the mix. Recording and overrides store what they read, so arming a row during an audition must not record the other layers as hidden.
- **A borrowed layer's session state never changes.** The preset on trial is loaded straight onto the live layer, not through `LayerMutations.browse_to_preset`. Ctrl+S, the unsaved marker, and undo then never see it, and there is nothing in the session to put back.

## Part 1: Solo while trying presets

### Visibility

In [layer_visibility.py](../../../cleave/viz/layer_visibility.py):

- Rename today's `effective_layer_enabled` to `layer_enabled_in_mix`. The new `effective_layer_enabled` checks the audition first, then calls it.
- `apply_layer_visibility` handles an audition before the timeline and stem branches: level 1.0, only the auditioned layer on, and the layer's own blend mode (screen under Split, as now). `timeline_levels_apply` and `stem_presence_applies` need no change.

| Caller | Uses |
| --- | --- |
| `on_layer_enabled_change` in [live_layer_binding_factory.py](../../../cleave/viz/live_layer_binding_factory.py) | `effective_layer_enabled` |
| [timeline_controls.py](../../../cleave/viz/timeline_controls.py), all four | `layer_enabled_in_mix` |
| `build_timeline_view_state`, and `_patch_tracks` in [tuning_view_state.py](../../../cleave/viz/tuning_view_state.py) | `layer_enabled_in_mix` |

In [visual_limiter.py](../../../cleave/viz/visual_limiter.py), `LimiterFrameState` gains `auditioning`, and `visual_limiter_active` returns false while it is set.

`solo_audio_source`, `prompt_save_config`, and the Save command stay on `solo_slot`, so the full mix keeps playing and Save keeps working.

### Switching it on and off

- New binding `on_audition_change` in [live_layer_bindings.py](../../../cleave/viz/live_layer_bindings.py): applies visibility, flushes PCM, and applies effect modifiers. It is `on_solo_change` without the audio source.
- `LayerMutations.set_audition(audition)` sets the field and calls the binding. It does nothing when the value is unchanged.
- `remove_layer_from_session` clears an audition on the removed layer, beside `solo_slot`.

### Browser

In [preset_browser_controls.py](../../../cleave/viz/preset_browser_controls.py):

- `toggle_solo()` switches the audition for the browser's layer. It does nothing in preset curation, which already shows one layer.
- S calls it from `handle_keydown`, after the `browser.editing` branch, so S still types a letter in the filter. Ctrl+S already passes through before that.
- `_close` clears the audition. Keep, Cancel, a removed layer, and a page change all go through it.

In [preset_browser.py](../../../cleave/viz/preset_browser.py), `BrowserStatus` gains `solo: bool | None`, where None draws no button.

In [preset_browser_surface.py](../../../cleave/viz/preset_browser_surface.py), a **Solo** button sits at the right end of the layer's line, filled in the solo colour while on. The layer name shortens to leave it room. It sends a new `BrowserPointerKind.SOLO`, which must not commit a filter edit or move the selection. Tooltip: "Solo: show only this layer while you try presets (S)".

## Part 2: Open with no layer

### Opening

- `PresetBrowserControls.open_library(collection)` opens with `_slot` None. `browse_library` and `_show_tag_in_browser` in [controls.py](../../../cleave/viz/controls.py) call it, except in preset curation, where they still open on the focus layer. `_browser_slot` goes.
- Title: **Browse library**. No swatch.
- `slot` returns None, so the strip marks no row.
- **Which layer to borrow:** the first in the stack that has a preset. The first layer gets the highest preview resolution, and a layer with a preset has something to go back to.
- **When:** at the first preset played, not on opening. Until then the mix stays on screen; borrowing at once would show the borrowed layer's own preset for no reason.
- Nothing counts as current, so `_current` and `_shown` start as None and no row is tagged **current**. The first preset selected always plays, even when the borrowed layer already has it.

`_slot` is currently used for everything, so split it: `_slot` is the layer the user chose, and `_borrowed` is the live layer on loan. `tick`, `_show`, `cancel`, `commit`, and `_status` each need the no-layer case.

### Borrowing the live layer

Two more bindings, in the factory:

- **`on_borrow_preset(slot, path)`** loads *path* with a clean start. If the layer's list is switching, it first records `resume_list_index`, sets `switching_paused`, and locks the preset, as `on_preset_change` does, so the existing schedule guards hold. It shows no "browsing paused" message and leaves `layer.playlist` alone.
- **`on_borrow_end(slot, reload)`** puts the layer back. If borrowing paused the switching, it calls `_apply_preset_switching(slot, resume=True)`; otherwise it reloads `layer.playlist.current`, which also covers a layer that was already previewing. It restores the audio gain from the session and flushes PCM. With `reload=False` it clears the pause without loading anything.

Entering preset curation reloads every layer before the browser closes. `on_borrow_end` must therefore read the live layer's state, not a flag kept from the start, and tolerate a slot that has gone.

### Plain look

`render_sections_active` and `stack_layout_active` in [editor_mode_controls.py](../../../cleave/viz/editor_mode_controls.py) take the session instead of the mode, and return false for a borrowed audition as well as in curation. That covers split, Washout Guards, Post FX, fades, and overlay cards in [layer_pipeline.py](../../../cleave/viz/layer_pipeline.py) and [frame_finish.py](../../../cleave/viz/frame_finish.py).

`apply_effect_modifiers` runs `_apply_curation_layer_modifiers` in both cases. Rename it `_apply_plain_layer_modifiers`.

### Full mix

- `_feed_layer_pcm` uses `full_mix` with no mix blend for the borrowed slot. `runtime.stem` is untouched.
- The live layer's gain becomes `session.project.default_audio_gain("full_mix")` while borrowed. `on_audio_gain_change` skips a borrowed layer, since `on_borrow_end` reads the latest value.

### Bar and Use on layer

- With no layer, the bar shows only the **Trying** line and the buttons. `BrowserStatus.layer` and `layer_index` become optional, and `solo` is None.
- The main button, Enter, and a double-click all open **Use on which layer?**, a `prompt_list` dialog with one action per row. Rows name the layer as its tab does, with its current preset, or "adds to its preset list (12)", as the detail. It starts on the layer in view, if there is one.
- Locked layers are left out. With every layer locked, show a message instead.
- Cancel in the dialog goes back to the browser with the preset still playing.
- Choosing a layer ends the borrow (`reload=False` if it is the chosen layer, so its old preset is not compiled for nothing), clears the audition, calls `browse_to_preset`, and closes. On a layer that is switching through its list, this starts a preview and adds the preset to the end of the list. The inspector then opens on that list entry, or on the layer's preset row.

### Loose ends that name a layer

- **Right-click menu:** `_browser_menu_at` in [shell_host.py](../../../cleave/viz/shell_host.py) returns nothing when `slot` is None. `browser_preset_menu` and the curation calls behind it (`prompt_tag`, `toggle_blacklist`, `prompt_blacklist`) must accept no slot: no lock check, no preset lock, and no layer playlist to remove the preset from.
- **Load failures:** the two drains in [projectm_health.py](../../../cleave/projectm_health.py) prefix messages with "Layer N:". Drop the prefix for a borrowed layer.
- **List marker:** `_marker` shows no "in preset list" mark with no layer.

## Tests

Part 1:

- Audition beats solo, timeline, overrides, stems, and a switched-off layer; clearing it brings each back.
- Recording and overrides started during an audition store the mix's visibility.
- The limiter stands down, the playback source does not change, and Save still runs.
- S toggles from the list, types in the filter, and does nothing in curation. Ctrl+S passes through.
- Keep, Cancel, a removed layer, and a page change all clear it. A user's own solo survives.
- The Solo button takes a click and leaves the selection alone.

Part 2:

- Opening from each Library count and from Manage preset tags names no layer; in curation both still use the focus layer. Replaces `test_library_count_rows_open_the_browser_where_they_point`.
- Trying presets leaves the session, unsaved marker, and undo untouched.
- Cancel restores a layer that was playing its own preset, switching (timer, timeline clip, projectM), or previewing.
- The borrowed layer gets full mix audio and gain, playing and paused, then its own again.
- Plain output: no split, guards, Post FX, or cards while borrowed.
- Use on layer: another layer, the borrowed layer (loaded once), a switching layer, Cancel, and every layer locked.
- Blacklist and tag from the right-click menu with no layer.

Run the full suite after each part, since visibility and the frame pipeline are shared.

Then check in the editor, which the tests cannot: how presets look and react while borrowed, the paused preview, and the bar at a narrow width.

## Docs

- [CHANGELOG.md](../../../CHANGELOG.md): one Added bullet for solo, one Changed bullet for the library.
- [User guide](../../user-guide/README.md): Browsing presets (solo, the S key, opening with no layer, Use on layer), Managing tags, and the Library page, which says the browser opens on Layer 1.
- In-app help: `PRESET_BROWSER_SECTIONS` in [help_content.py](../../../cleave/viz/help_content.py), and `_LIBRARY_BROWSE_HELP` in [row_specs/settings.py](../../../cleave/viz/row_specs/settings.py), which also says Layer 1.
- `preset-browser.png` will need retaking for the solo button.
- Remove each item from [todos.md](../todos.md) as it lands.

## Not doing

- Hearing the layer's stem while it is soloed in the browser.
- Clickable layer numbers in the title.
