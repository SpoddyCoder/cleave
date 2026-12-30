# Text clips: each with its own look and place

Both phases are built, for 0.6.0.

The [Pages](#pages) part has since changed. The layer's own page lists its clips, each clip has a page of its own with Style, Placement, and Animation beside it, and the layer's three look pages select and change every clip on it.

A text layer's style, placement, and animation move from the layer to its clips. The layer becomes a row that holds clips, as a title track does in other editors. This replaces the part of [text-layer-pages.md](text-layer-pages.md) that says the Style, Placement, and Animation pages apply to every clip.

---

## Why

- **It is what people expect.** In Premiere, Resolve, Final Cut, and CapCut, a text clip owns its font, colours, position, and animation. The track has little more than a name, an order, an on/off switch, and a lock. Sharing one style across a track is how subtitle tracks work, and even there Resolve lets one subtitle differ.
- **Our own Credits layer needs it.** The opening title cannot sit in the middle and the closing credits in a corner without a second layer.
- **Now is the cheapest time.** Text layers have never been in a release. [Lyrics](../todos.md#lyrics) builds on this, so it comes after.

What sharing did well is keep many lines matching. Two things replace it: a new clip copies the look of its neighbour, and an edit applies to every selected clip.

### Ideas turned down

- **A look on the layer that clips can override.** It suits lyrics slightly better, but every setting then has to show whether it is inherited, and an edit to the layer changes some clips and not others.
- **Moving only placement.** Less work, but it leaves no reason why a clip can move and not change colour.

---

## What belongs where

| Text layer | Text clip |
| --- | --- |
| Name, on/off, lock, order, its clips | Start, end, title, words |
| | Title style, text style, background, border |
| | Placement: position, scale, wrapping |
| | Animation: type, direction, duration, easing |

Clips on one layer still cannot overlap. Words on screen at the same time as others still need another layer. That becomes the only reason to need one.

Visualizers keep their placement on the layer. A visualizer is one continuous picture that its clips show and hide, while each text clip is a thing of its own. [Placement per clip](../roadmap.md#placement-per-clip) for visualizers stays a separate idea.

---

## What the user sees

### Pages

The layer keeps its four pages, so the navigator and tabs do not change. Main has the layer's own settings and the clip's words and times. Style, Placement, and Animation now edit the clip on show.

- Each of those three pages starts with a **General** group holding the **clip** row that Main has (**2 of 5**). It says which clip you are editing and steps to another without leaving the page.
- With several clips selected, **clip** reads **5 selected**.
- On a layer with no clips, the three pages show only **Add clip**.
- The help for each page says it changes the selected clips, or the one on show.

### Which clip is on show

As now: the selected clip, or else the one at the playhead or nearest it. Two rules change, because the wrong clip now matters:

- **Editing a clip selects it.** Otherwise a colour held down while the song plays would carry on into the next clip.
- **A selected clip stays selected as the song plays**, as a visualizer's does. Today `TextLayersControls.tick` lets go of it when the playhead reaches another clip. That was harmless while clips shared a look. Remove it. Clicking a gap on the strip clears the selection, and the page follows the playhead again.

Clicking a text clip on the strip keeps the page you are on if it is one of a text layer's, so you can style one clip after another. From anywhere else it opens Main, as now. A double-click still opens the words.

### Several clips at once

Edits go to every selected clip when the selection includes one on the open layer, as clip edits do for visualizers (`ClipEditor.targets`). One edit is one undo step.

| Kind of setting | With several selected |
| --- | --- |
| Values that differ | Read **mixed** |
| Choices and colours | Step or open from the clip selected last, then all take the result |
| Numbers, stepped | Each clip moves by the same amount, within its range |
| Numbers, typed | All take the number |
| Dragging the text on the preview | Each clip moves by the same distance, or scales by the same factor |
| A square on the placement grid | All go to that spot |
| Title, words, start, end | Hidden, since they belong to one clip |

- Only the setting you change is written. Other differences between the clips stay.
- **Select all clips** is a new button on each of the four pages, beside **Add clip** on Main, and an item in the row's right-click menu. It selects every clip on that layer. Ctrl+A still selects those on every text layer.
- If any selected clip is on a locked layer, nothing changes and the message names the lock.

### The look a new clip starts with

| How it is made | Look |
| --- | --- |
| Add clip, or a double-click in a gap | That of the clip before it on the layer, or else the one after it |
| First clip of a layer | The look **Add layer > Text** gives now, in the middle of the frame |
| Split | The same on both parts |
| Copy, paste, duplicate, duplicate layer | Its own look comes along, onto another layer too |

A layer whose last clip is deleted remembers no look. Undo brings the clip back with its own.

### On the preview

- The box and handles belong to the clip on show. With several selected, the box is on the one selected last.
- While the song plays through a different clip of the same layer, the box hides. It would otherwise sit where that text is not.
- A dragged clip lines up with the clip before and the clip after it on its own layer, as well as with other text and placed visualizers. This is how you match two clips by hand.

### Undo and locks

- **Undo covers the look.** It covers placement but not style or animation now. It has to, since one edit can replace several clips' looks. Drags, held keys, and a colour being picked each fold into one step. Escape out of a colour leaves no step.
- **The timeline's lock holds the look too.** It already holds words and times, and for visualizers it holds every clip setting. This changes today's behaviour, where text can still be styled and moved with the timeline locked. Adding, duplicating, and deleting whole text layers stay allowed.
- The layer's own lock holds everything, as now.

---

## Project file

Each clip carries its whole look, under `look` because `title` and `text` already hold its words:

```yaml
- id: text_1
  type: text
  name: Credits
  enabled: true
  locked: false
  clips:
    - start: 5.0
      end: 35.0
      title: Your Track Title
      text: Artist Name
      look:
        title: {font_size: 40, colour: "#f0f4ff"}
        text: {font_size: 26, align: left}
        background: {padding: 24, opacity: 0.85}
        animation: {type: cascade, duration: 0.8}
        placement: {anchor: bottom-left, x: 0.05, y: 0.95}
```

- The look is written in full (shortened above), using the field descriptors the layer has today. A missing field takes its default. A song of 60 lyric lines writes about 2,000 lines of YAML, which is acceptable for a file few people read. It keeps every clip readable alone.
- A layer with `title`, `text`, `background`, `animation`, or `placement` of its own is an error that names the key. Ignoring them would quietly lose a look.
- **No conversion on load.** No release has written the old form. Projects made with 0.6.0 dev builds need the layer's look copied onto each clip once, with a throwaway script and after a backup. That is not part of Cleave. Ask which projects before running it.

---

## Phase 1: the look moves to the clip

Edits act on one clip.

| Area | Files | Change |
| --- | --- | --- |
| Model | `config.py`, `text_layers.py` | A frozen `TextLook` (title, text, background, animation, placement) on `TextClip`. `TextLayerConfig` keeps id, name, enabled, locked, and clips. Watch for an import cycle: `config.py` imports `text_layers.py` |
| Clip edits | `text_layers.py` | Split, move, trim, and paste use `replace`, so the look follows. Add `look_for_new_clip(clips, start)` |
| Project file | `config_schema/text_layers.py` | The look's descriptors move under the clip. Refuse a look on the layer. `new_text_layer` puts the starting look on the first clip |
| New project | `default_credits.py`, both templates in `assets/project-templates/` | The templates keep an empty Credits layer, and the look and bottom left place move into `default_credits.py` |
| Flat view of a look | `viz/text_items.py` | `TextLayerLook` loses `enabled` and reads from a clip. `with_look` returns a clip |
| Edits | `viz/text_layer_controls.py` | `_set` and `_place` write to the clip, select it, check the timeline's lock, and record for undo with a merge key for each setting. Remove `tick` |
| Placement | `viz/placement_controls.py` | `TextLayerPlacementTarget` reads and writes its clip. It holds a copy of the clip, so it must find the live one by its start. Hide the box during another clip. Add the neighbours to `_other_boxes` |
| Undo | `viz/edit_history.py` | `_text_layer_state` becomes id and clips, and `_restore_text_layers` no longer handles placement |
| Drawing | `viz/text_cards.py` | `text_clip_card_config` reads the clip's look. `frame_finish.py` needs no change |
| Strip | `viz/timeline_text_edits.py`, `viz/clip_clipboard.py`, `viz/timeline_controls.py` | New clips take the neighbour's look. `CopiedText` carries one. A click keeps the open text page |
| Pages | `viz/row_sections.py`, `viz/row_specs/text_layers.py`, `viz/tuning_view_state.py` | The **clip** row on all four pages, and the empty layer's version. The **Title** group shows when the clip on show has a title, so `uses_titles` goes and the structure signature follows that clip |

**Done when** two clips on one layer can differ in font, place, and animation, each draws correctly live and in a render, the look survives save and reload, and every edit to it can be undone.

## Phase 2: several clips at once

| Area | Files | Change |
| --- | --- | --- |
| Targets | `viz/text_layer_controls.py` | One way to change a look: a function from a clip's look to its new one, run over every target in one undo step. Take the targets from `TextClipEditor.targets` |
| Mixed values | `viz/tuning_view_state.py`, `viz/row_specs/text_layers.py` | A group view for text like `ClipGroupView`, sharing `MIXED_VALUE` |
| Dragging | `viz/placement_controls.py` | Keep each target's placement from the start of the drag, and work every update out from those |
| Select all clips | `viz/commands.py`, `viz/text_layer_menu.py`, `viz/row_sections.py` | The button and menu item |
| Titles | `viz/row_sections.py` | The **Title** group shows when any selected clip has a title, and changes only show on those that do |

**Done when** a font change on 60 selected clips is one edit and one undo step, clips keep differences in other settings, and a locked layer in the selection refuses the whole edit.

Ship the two together. After phase 1 alone, restyling a verse means doing it line by line.

---

## Tests

- **Model and file:** `test_text_layers.py`, `test_text_layer_config.py`, `test_default_credits.py`, `test_config_snapshot.py`. A look survives split, paste, move, and a save and reload. A look on a layer is refused.
- **Edits:** `test_text_layer_controls.py`, `test_card_placement_controls.py`, `test_timeline_text_rows.py`, `test_edit_history.py`. Cover an edit while the playhead crosses into the next clip, undo of a style change, each kind of row in the table above with mixed values, and both locks.
- **Drawing:** `test_text_cards.py`, `test_text_layer_drawing.py`, `test_render.py`. Two touching clips with different looks each draw their own.
- **Pages:** `test_page_layout.py`, `test_navigator_layout.py`, `test_view_state_structure.py`, `test_inspector.py`. **General** holds a single row on three pages, which the layout rules allow.
- **Speed:** unsaved changes are found by comparing the whole project (`compute_config_dirty`), and there is now a full look on every clip. Time it with 60 clips and with 300. If it shows, compare unchanged clips by identity first.

Run the full suite for each phase.

## Docs, with each phase

- **Changelog:** the bullets that say clips share a look, place, or animation are all under Unreleased. Rewrite them rather than add ones that contradict them. Also the ones on dragging text, on undo leaving out the look, and on what the timeline's lock holds.
- **User guide:** `text.md` most of all: its opening, the page table, Placing text, Text on the strip, the note on undo, and Locking text. Then grep the other pages and the main README for "text layer".
- **Agent docs:** `AGENTS.md`, `.claude/rules/live-tuning-ui.md`, and the `change-touchpoints` skill.
- **Screenshots:** the retake on the to-do list should wait for this.

## Later, if wanted

- **Match to this clip:** give every selected clip the whole look of the one selected last, to tidy clips that have drifted apart.
- Saved looks to use across layers and projects.
