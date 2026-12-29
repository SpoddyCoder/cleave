# Layers and clips, phase 4: one list of layers

The plan for phase 4 of the [layers and clips proposal](layer-visibility-proposal.md). Text layers and cards join the visualizers in the Layers list, each with its own lock, and the Overlay section goes.

Status: agreed, 2026-12-29. All six steps and the first check in the editor are done. Next is the second check in the editor. [Phase 3](layer-visibility-phase-3.md) has its second check in the editor first.

**Done when** the Overlay section is gone, and a project saves and opens with every type of layer.

## Picking this up

- Work through the steps in order. Each one passes the tests and leaves the editor working.
- Stop after step 4 for the first check in the editor. Do not start step 5 until it has been tried.
- As each step finishes, mark it done here and note what the next one can use, as [phase 3](layer-visibility-phase-3.md) does.
- `CHANGELOG.md`, `README.md`, and the guide change in the step that makes them wrong. Step 6 is a read through.
- **No backward compatibility, and no migration.** Do not write any code or script that converts, detects, or accepts the old project file. See decision 6. Test projects are made again after step 1.
- To run the full test suite, use the two parts described at the top of the [phase 1 plan](layer-visibility-phase-1.md).

## What changes for the user

- **Layers** lists everything on the picture: text and cards first, then a rule, then visualizers. This is the same order as the strip, front to back.
- **+** adds a visualizer, text, or a card.
- Each text layer has its own lock. The Timeline lock now holds text clips too.
- A locked layer of any type cannot be deleted.
- **View > Hold text on screen** replaces Overlay's preview.
- The Overlay section, its page, and its lock are gone.
- "Visualizer" is used wherever something is true of visualizers only.
- Projects from earlier versions have to be made again.

## Decisions

These were settled on 2026-12-29, on top of what the proposal says.

1. **+ opens a small menu of the three types.** Visualizer adds one at once. Text and card open the dialog for their words, which no longer asks for a type. Ctrl+L opens the same menu. With eight visualizers, only that item is greyed out.
2. **A text layer keeps its one long page.** Splitting it into pages, as a visualizer's are, is in [todos.md](../todos.md).
3. **One set of tabs, on the Layers page.** It lists every layer, text first, and wraps onto more lines when it has to. The second set that text pages show today goes, so the navigator is the way from one text layer to another. This may be revised after use.
4. **A locked layer cannot be deleted,** whatever its type. The button, the menu item, and the Delete key all say which layer to unlock, before any dialog opens. Today a locked visualizer can be deleted.
5. **Undo still does not cover adding, deleting, or reordering visualizers.** It covers all three for text, as now. Bringing the two into line is in [todos.md](../todos.md).
6. **No backward compatibility.** The old keys and the code that reads them are removed in the same step that replaces them. There is no migration script, no conversion on opening, no format number, no fallback to the old keys, and no check or special message for an old project. The templates and test helpers are rewritten by hand in the new format. This holds for every step.

Smaller choices:

- **Type** stays on a text layer's page, so text can become a card and back.
- **A new layer** goes at the back of its own group, as now.
- **During a take,** text and cards can be added, and turned on or off. Adding a visualizer waits. The + therefore stays live, with that one item greyed out.
- **What the Timeline lock holds.** It refuses edits to the clips of a text layer that is already there. Adding, duplicating, or deleting a whole text layer is still allowed, as it is for a visualizer.
- **What a text layer's lock holds.** Its switch, type, name, look, place, clips, and place in the order, and deleting it. Duplicating a locked layer is allowed, and the copy is unlocked. Other layers can still be moved past a locked one, and deleting one can still renumber its name.
- **Hold text on screen** starts off, is not saved, and marks nothing as unsaved. It has a check in the View menu, and a **hold all text** row under General on every text layer's page, so it can be turned off where its effect is seen. V works on any text layer's page and navigator row. Locks do not stop it.
- **The Layers page** has the tabs and the Add button. It does not repeat the layers as rows, as the Overlay page did.
- **Preset curation** hides text layers, as it hides Overlay now.
- **Solo, number keys, and the Mixer** stay with visualizers.

## Data

`layer_z_order`, `render.overlays`, and `timeline.lanes` go. `layers` becomes a list, front to back:

```yaml
layers:
  - id: text_1
    type: card
    name: Card 1
    enabled: true
    locked: false
    title: {...}
    text: {...}
    animation: {...}
    placement: {...}
    background: {...}
    clips:
      - {start: 5.0, end: 35.0, title: Your Track Title, text: ...}
  - id: layer_1
    type: visualizer
    stem: drums
    preset: ...
    follow_stem: true
  - id: layer_2
    type: visualizer
    stem: bass
    preset: ...
    follow_stem: false
    baseline: 0.0
    cues: [...]
```

- **`type`** is `visualizer`, `text`, or `card`. It replaces `title.enabled`, in the file and in the config class. Titles on the clips of a `text` layer are kept, for changing back.
- **`cues` and `baseline`** are there only when `follow_stem` is false.
- **Ids** stay as they are: `layer_1` to `layer_8` for visualizers, and `text_1` and so on for text. No two layers may share one.
- **Text comes first.** A text layer listed after a visualizer is an error that names it, since it cannot be drawn there.
- **At least one visualizer** is needed, and eight at most. Text layers have no limit.
- **Key names use underscores** throughout, as visualizers do. Text layers use hyphens today (`font-size`), and one list should not mix the two.
- In the session, visualizers and text stay in separate collections, as the proposal says. Only the file joins them.

## Traps found in the code

- **A missed reader can delete the user's presets.** `cleanup_unreferenced_user_presets` in `user_presets.py` removes preset files that no project file mentions. It reads the YAML directly and returns nothing when `layers` is not a mapping, so with a list it would see every preset as unused. It has to read presets from each layer's list and from its cues. Do this first, with a test.
- **Four more places read or write the YAML directly:** `remap_layers_to_stem_count` in `config.py`, which gives up without a word when `layers` is not a mapping; `preset_list_fill.py`; `default_card.py`, which expects exactly one card; and `write_session_snapshot`, which names each top-level key.
- **Moving a layer pretends the order has not changed.** While a visualizer is being moved, `signature_payload` puts the old `layer_z_order` into the unsaved changes check. With no such key, it has to put the old order into the list instead.
- **Saved order becomes meaningful.** `parse_layers_section` sorts visualizers by number and takes the order from `layer_z_order`. Check that nothing relies on `cfg.layers` being in number order.
- **"Under Layers" is taken to mean "a visualizer".** Code tests `parent_id == "layers"` and then uses the slot, in `navigator.py`, `navigator_context_menu.py`, and `preview_context_menu.py`. `_is_sub_row` also gives text its menu because it is not under Layers. Test for the type of layer instead.
- **Two kinds of drag in one list.** `DRAG_LAYER` and `DRAG_TEXT` each count positions in their own group. A drag has to stop at the rule rather than wrap or jump across it.
- **One undo scope covers all text.** `OVERLAY_SCOPE` waits on the Overlay lock. Each text layer needs its own scope, worked out from what the step changed, or locking one layer would block undo for the others. A change to text clips also has to count as a Timeline change.
- **A paste or drag can touch several text rows.** Check the lock of every row it would change, not only the focused one, as `clips_lock_reason` does for visualizers.
- **`end_empty_preview`** turns the preview off once no text layer is on. Hold text on screen needs the same, or the check in the View menu stays on with nothing to hold.
- **"Overlay" also names the editor's own panels:** `TimelineOverlay`, `overlay_primitives.py`, `stem_overlay_header`, and others. Those stay. Only names for text layers change, so this cannot be a search and replace.

## First half: one list

### 1. The project file (done)

Nothing changes on screen.

- **Read and write the new list.** `config_schema/layers.py` reads it and passes each entry to the visualizer or text parser. Cues are read with their layer, and `timeline` keeps only its settings. `persisted_session_payload` writes the list in order.
- **`type` replaces `title.enabled`** in the text layer's config class and everything that reads it.
- **Everything that reads the YAML directly,** listed under Traps, starting with the preset clean-up.
- **Run the preset clean-up only after the project has loaded.** In `cleave/viz/__init__.py` it runs before `load_config`, so a project that fails to open, because its file is old or has an error in it, would lose its preset copies first. Move the call to after `load_config`. This is a change of order, not support for old projects.
- **Both templates** in `assets/project-templates/`, the test helpers in `tests/support/`, and any script that writes a project.
- **Remove** `parse_layer_z_order_section`, `persist_layer_z_order`, the `lanes` parser, and `render.overlays`.

Tests: a project with every type of layer saves, opens, and saves again the same; order is kept; the errors for a repeated id, text behind a visualizer, no visualizers, and nine; a preset used only on a clip, and one used only in a list, both survive the clean-up; a project that fails to load keeps every preset file; re-separating to four stems still moves guitar and piano; a new project's card gets its clips; moving a layer and pressing Esc leaves nothing unsaved.

What the next steps can use:

- `parse_layers_section` in `config_schema/layers.py` returns the visualizers by slot and the text layers, both front to back. Errors name the layer by id, such as `layers.text_1`. Text ids must be `text_` and a number.
- `CleaveConfig.text_layers` holds the text layers, and `LayerConfig.lane` a visualizer's own clips, or None while it follows its stem.
- `RenderTextLayerConfig` has `type` and `locked`.
- `persisted_session_payload` takes a `layer_z_order`, which the unsaved changes check uses while a layer is being moved (`LayerLifecycleController.order_before_move`).
- In tests, `saved_layer(data, id)` in `tests/support/config.py` finds a layer in a saved file.

### 2. Locks (done)

- **Each text layer has `locked`.** The Overlay lock goes, with its row and its place in `OverlaysRuntime`. Until step 3, a text layer's lock shows on its row under Overlay.
- **What it refuses:** everything under "What a text layer's lock holds", from the page, the strip, the navigator, the preview, and the menus. Each says "Unlock Card 1 to ...".
- **The Timeline lock** refuses text clip edits too. `text_edits_allowed` and `clip_edits_allowed` become one check of the timeline, a take, and the row's own lock. The strip then needs only one locked state for the whole timeline, plus one for each row.
- **Undo scopes** for each text layer, as under Traps. The message names what to unlock.
- **Deleting a locked visualizer** is refused in `LayerLifecycleController.prompt_delete`, so that every way in is covered. The menu item is greyed out with the reason.

Tests: each edit to a locked text layer, from each place it can be made, changes nothing and says why; another text layer stays editable, and its edits can be undone; a paste over a locked row; text clips under the Timeline lock, while the look and place can still be changed; undo of a text clip edit waits for the Timeline lock; deleting a locked layer of each type from the button, menu, and key opens no dialog; the lock itself is not undone.

What the next steps can use:

- `row_locked(session, key)` in `strip_rows.py` answers for a visualizer's slot or a text layer's key. It is the first piece of the shared interface in step 3.
- The wording is in `clip_presets.py`. `rows_label` names any mix of layers ("Card 1 and layer 2"), and `row_lock_reason(session, key, what)` gives "Unlock Card 1 to delete it", or None when it is unlocked. `clips_lock_reason` takes any row keys.
- `TextLayersControls` and `TextLayerControls` refuse edits to a locked layer themselves and say why, so a new way in, such as Move up in step 3, needs no check of its own. Adding a text layer is never refused by a lock.
- `text_layer_scope(id)` in `edit_history.py` is the undo scope of one text layer. An edit's scopes are worked out from what changed, so a new edit only has to pass the scope of the layer it is for.
- A menu bar command can set `Command.lock_reason`. `Command.refusal(ctx)` is then both its hint in the menu and what its button says when pressed.
- The navigator's Overlay row has only its preview icon. Each text row has a power icon and a lock, and takes E and L, so step 3 can move those rows as they are.
- `RowKind.TEXT_LAYER_LOCKED` is the lock row on a text layer's page.
- In tests, `lock_text(session, locked, ids=...)` in `tests/support/overlay_cards.py` locks some or all of the text layers.

### 3. The Layers list (done)

- **Navigator.** Text layers become rows under Layers, above the visualizers, with a rule between the groups and none when there is no text. Each has its clip count, power, and lock. Remove Overlay from `NAV_ROOTS`.
- **One small interface** for what the types share: key, name, type, on/off, lock, order, and clips. Grow it from `strip_rows.py`, and use it in the navigator, strip, tabs, and menus in place of separate branches. Keep that module light, since importing `timeline_strip_state.py` from it makes a circular import.
- **Page ids.** A text layer's page is under Layers, so its breadcrumb reads Layers > Card 1.
- **Tabs** as in decision 3. Remove `page_subtabs` and its drawing, and wrap the Layers page's own set.
- **Reordering** within a group, by dragging, M, and Move up and Move down.
- **Hold text on screen:** the View command, the row on the page, and V. The Overlay page, its row kinds, and the navigator's preview icon go.
- **A closed Layers row** still shows problems and solo, as now.

Tests: the navigator and the strip list the same layers in the same order; a drag cannot cross the rule in either direction; every row's keys and menu act on the right type; the page rules in `test_navigator_layout.py` and `test_page_layout.py`; curation shows no text; undoing an added text layer while its page is open leaves a page that exists; hold on and off from each place, and off by itself when no text is on.

What the next steps can use:

- `layer_rows(session)` in `strip_rows.py` is the one list, front to back, and `layer_row(session, key)` one layer in it: key, type, name, on/off, and lock. Order is `row_place`. Clips are still read through `row_lanes` or the text layer.
- `controls.layer_rows` (`layer_row_controls.py`) moves and deletes a layer of any type by its key. Adding is not there yet, so step 4 can put it beside them.
- `layer_row_menu.move_items` builds Move up and Move down for every type, for the navigator and the strip.
- In the navigator, `NavNode.row_key` names the layer a row is, and `is_text_row` and `is_visualizer_row` its type. `row_node_id` and `row_key_of` turn a key into a page id and back.
- **Add text layer** (`overlay.add_text_layer`) is, until step 4, a button on the Layers page beside **Add layer**, and an item in the Layers row's menu. The + on the row still adds a visualizer.
- `session.hold_text` replaces `overlay_preview`. The command is `view.hold_text`.
- Left for step 5: `overlay_controls.py` now only holds `controls.overlays.text_layers`, and `OVERLAY_SECTION_KINDS`, the `overlay.` command ids, and the `overlay` parent group keep their names.

### 4. Adding a layer (done)

- **The menu** opens from the + on the Layers row, the button on the Layers page, and Ctrl+L. It uses `ContextMenuState.open_from_button`. Its items are Visualizer, Text, and Card, and the last two end in an ellipsis because they open a dialog.
- **Ctrl+L with the navigator scrolled** has no + to open from, so bring the Layers row into view first.
- **Right-click** on any row in the list, or on Layers, has an **Add layer** submenu with the same three.
- **The dialog** loses its type choice. It is titled Add text or Add card.
- **After adding,** the new layer's page opens, as now.
- **Remove** the separate Add text layer command and the + at the end of the old tabs.

Tests: each type from each place; eight visualizers, and a take, grey out Visualizer only, with the reason; Cancel adds nothing; Ctrl+L does nothing in curation; Esc closes the menu and leaves the focus where it was.

What the next steps can use:

- `controls.layer_rows.add(type)` adds a layer of any type, and `add_refusal(type)` says why it cannot be added now, or gives None.
- `layer_row_menu.add_items` is the one list of types, with their labels. `add_submenu` wraps it for a right-click menu, with the item id `navigator.add`.
- `controls.add_layer_menu` (`add_layer_menu.py`) opens it as a menu: `open_from_row` for the + and Ctrl+L, and `open_from_page` for the button. While the preset browser covers the navigator, Ctrl+L says to close it first.
- The dialogs are titled Add text and Add card. The choice of type over a text dialog's fields (`TextChoice`) is gone from `modal.py`.
- `take_waits.ADD_VISUALIZER` replaces `ADD_LAYERS`. The messages for deleting and reordering during a take still say "layers".
- Left for step 5: the undo label is still Add text layer for both types, and adding a visualizer still says "Added layer 3".

### First check in the editor (done)

1. Make a new project. Find the credits card, change its words, and move it.
2. Add one of each type from +, and again with Ctrl+L.
3. Reorder text and visualizers by dragging. Try to drag each across the rule.
4. Lock a card, then try to edit, move, turn off, and delete it from the navigator, the strip, and the preview. Do the same with a visualizer.
5. Lock the timeline, then try to change a text clip.
6. Hold text on screen from the View menu, then turn it off from a card's page.
7. Work with four text layers and eight visualizers. Are the wrapped tabs usable, and do you miss the tabs on text pages?
8. Save, close, and open the project.

## Second half: words

### 5. Names (done)

- **On screen.** "Layer" where something is true of every type, and "visualizer" where it is not. Go through menus, buttons, messages, help, tooltips, and errors. For example, "Must have at least 1 layer" becomes "Must have at least 1 visualizer", and the message for arming with nothing armed becomes "Arm at least one visualizer to record".
- **Type names.** "Text" and "card" in anything about one layer, such as Delete card. "Text layer" covers both.
- **In the code,** no visible change, and in a commit of its own:
  - `session.overlays` becomes `session.text`, and `OverlaysRuntime` becomes `TextLayersRuntime`.
  - `config_schema/render/overlays.py` becomes `config_schema/text_layers.py`, and the `Render...` prefix comes off its classes and constants.
  - `overlay_items.py`, `overlay_cards.py`, and `overlay_card_layout.py` become `text_items.py`, `text_cards.py`, and `text_card_layout.py`. `overlay_controls.py` goes.
  - `session.layers`, `layer_z_order` in the session, and the slot names stay. They are read in hundreds of places, and the user never sees them.

Tests: no text on screen mentions the Overlay, checked over every label, help entry, and message that can be listed.

Settled on the way:

- A visualizer's own pages still say "this layer" and "the layer" where that plainly means the one that is open. Text about several of them, and headings, buttons, and messages, say "visualizer".
- Messages give a visualizer's number as "visualizer 2", as in "Unlock Card 1 and visualizer 2".
- A layer in a box is a "placed visualizer".
- The choice **per_layer** in the Washout Guards and the clip blend mode **layer** keep their names, which are values in the project file.

What the next step can use:

- `text_type_name(layer)` in `text_items.py` gives "text" or "card", for labels, messages, and undo.
- `controls.text_layers` holds the text layer controls. `session.text` and the view state's `text` hold the layers.
- Classes and constants for text now start with `Text`, `TEXT_`, or `Card`, such as `TextLayerConfig` and `TextCardConfig`. The command ids are `text_layer.delete`, `text_layer.add_clip`, and `text_layer.delete_clip`.
- `tests/cleave/test_wording.py` reads every string in the code for the word "overlay".
- The guide has the new labels, and `AGENTS.md`, the rules, and [todos.md](../todos.md) have the new file names. The rest of the guide's wording is still to do: it says "layer" for a visualizer in most places, and `layers.md` still opens with "A layer is one Milkdrop visual".

### 6. Documents (done)

- **The user guide.** `text-and-credits.md` loses "(Overlay)" from its title, and its parts on the list, tabs, preview, and lock change. `layers.md` introduces the three types and says that most of the page is about visualizers. `the-editor.md` has the navigator, tabs, icons, and locks. Also the strip in `timeline.md`, `clips.md`, `keyboard-shortcuts.md`, `projects.md`, and the contents page.
- **The changelog and `README.md`,** read through, including that projects have to be made again.
- [live-tuning-ui](../../../.claude/rules/live-tuning-ui.md), [architecture-principles](../../../.claude/rules/architecture-principles.md), the file map in [AGENTS.md](../../../AGENTS.md), and the `change-touchpoints` skill.
- **The [text layers plan](text-layers-plan.md):** its phases 5 and 6 still say where Add lyrics goes in terms of the Text Layers page.
- **[todos.md](../todos.md):** two entries there are about the Overlay. The out of date help text goes with its page, and the fade bug's file names change.
- **Screenshots** that no longer match: every full window one, and `overlay-card.png`. Retake them if asked.

Settled on the way:

- The guide says "visualizer" wherever something is true of visualizers only, and "layer" for all three types. Its headings changed to match, such as "Visualizers that follow their stems", and so did the links to them. The page is still called Layers.
- The changelog follows the same rule under Unreleased. Its notes on what happens to older projects are gone, since those do not open.
- In the text layers plan, lyrics are added from the Add layer menu, as a fourth item.

Left over:

- The screenshots have not been retaken. Every full window one, `overlay-card.png`, `preview-menu.png`, and `randomize-presets.png` show the old names or the Overlay section.
- With clips selected on several visualizers, the inspector's title still says "6 clips on 3 layers" (`timeline_row_title` in `navigator.py`). The guide quotes it as it is.

### Second check in the editor

1. Repeat the proposal's first two tasks: time a credits card in a new project, and find out why a layer is not on screen.
2. Read every menu and page with a card selected, then with a visualizer selected. Does each word fit?
3. Record a take, adding text and turning it off while it runs.
4. Render a short project with text, a card, and a placed visualizer.

## Left for later

- Splitting a text layer's page, and Undo for adding, deleting, and reordering visualizers: both in [todos.md](../todos.md).
- Phase 5: markers that carry text clips, the choice of layers in Snap clips, and Visualizer Cuts.
