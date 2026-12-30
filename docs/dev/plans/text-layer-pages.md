# Text layers: one type, four pages

Two changes to text layers, in this order, each its own commit. Both are done.

Later changes replace parts of this. Add layer has no **Credits card**: it offers one kind of text, with an optional title and an optional layer name, in one look. The numbered names are gone, and a text layer is listed as `TXT: <name>`, or by its number of clips. A clip's title and words share the **Edit text** dialog. [text-clip-looks.md](text-clip-looks.md) plans to make Style, Placement, and Animation the clip's own settings, not the layer's.

1. Drop the card type. Any clip can have a title, so a card is just a clip with one.
2. Split the text layer's long page into four: Main, Style, Placement, and Animation.

Both belong in 0.6.0. The card type has never been in a release, and dropping it before the pages are split means no page is built around it. [Lyrics](../todos.md#lyrics) comes after both.

---

## Why drop the card type

A card and plain text are already the same thing in the code: a text layer whose `type` is `card` or `text`. The type only decides whether clip titles show, the look and place a new layer starts with, its numbered name, and whether dialogs ask for a title. A card clip with an empty title already draws as plain words, so the title can decide all of that.

What it costs:

- A layer can no longer hide its titles and keep their words. Titles hidden that way now would show again.
- Clips on a layer still share one look and cannot overlap. Words that need another look, or that show at the same time as others, need another text layer, as now.

---

## Part 1: titles instead of a type (done)

### What the user sees

- **type** goes from the page. The clip's **title** row is always there, above **text**, and may be empty.
- **Add layer** lists **Visualizer**, **Text...**, and **Credits card...**. The last two are starting points for the same kind of layer:
  - **Text...** asks for words. The layer is named Text 1, Text 2, and so on, with the plain look, in the middle of the frame.
  - **Credits card...** asks for a title and words. The layer is named Credits, then Credits 2, with the look and corner a new project's card has now.
- A new project's **Card 1** is called **Credits**.
- Every text layer is called "text" in menus, buttons, and messages: **Delete text layer**, "Unlock Credits to move it".
- The navigator still says how many clips a layer holds. It does not count titled ones apart.

### When a layer uses titles

One helper answers this everywhere, `uses_titles(clips)` in `cleave/text_layers.py`: true when a clip has a title, or when there are no clips yet. With no clips it is true so that the credits layer of a song too short for its clips can still be styled, and asks for a title with its first clip.

| Where | Uses titles | Does not |
| --- | --- | --- |
| Title style rows | Show | Hidden, with their settings kept |
| Dialog for a new clip | Title and text | Text only |
| Sample title on a new clip | Yes | No |

Drawing does not ask: a clip's title draws whenever it has one. The same goes for the words on its strip clip, and for the title in its tooltip.

A clip needs a title or some words. The Edit text dialog already allows empty words under a title. **Edit title**, in its dialog and in the row on the page, must now refuse to empty the title of a clip with no words.

### Project file

- `type` stays in the file, since it tells text from visualizers, but `text` is its only value for a text layer. `TextLayerConfig` and `TextLayerLook` lose the field.
- No conversion on load: `type: card` becomes an error like any other unknown type. No release has written it, and the changelog already says projects from earlier versions do not open.
- Projects made with 0.6.0 dev builds need `type: card` changed to `type: text` once, by hand or with a one-line command, after a backup. This is not part of Cleave. Do it only when the user says which projects.

### Where

| Area | Files | Change |
| --- | --- | --- |
| Config | `config_schema/text_layers.py`, `config_schema/layers.py`, `config.py` | Remove `TextLayerType` and the `card` type. `new_card_layer` and `NEW_CARD_LAYER` become `new_credits_layer` and `NEW_CREDITS_LAYER` |
| New project | `default_card.py`, `separate.py`, both templates in `assets/project-templates/` | Rename the module to `default_credits.py`. Find the layer by being the template's one text layer |
| Edits | `viz/text_layer_controls.py` | Remove `_retyped` and both `set_card` methods. `prompt_add` and `add` take the starting point |
| Names | `viz/text_layer_names.py`, `viz/text_items.py` | Remove `retyped_name`, the Card numbering, and `text_type_name`. Credits is named through `_free_name`, as a duplicate is |
| Adding | `viz/strip_rows.py`, `viz/layer_row_menu.py`, `viz/layer_row_controls.py` | `LayerType` is `visualizer` or `text`. What the menu offers is its own list, since two entries make the same type |
| Page | `viz/row_sections.py`, `viz/row_specs/text_layers.py`, `viz/row_kinds.py`, `viz/tuning_view_state.py` | Remove `TEXT_LAYER_TYPE`. The structure signature carries `uses_titles` in place of `type` |
| Strip | `viz/timeline_text_edits.py`, `viz/timeline_context_menu.py`, `viz/clip_context_menu.py`, `viz/timeline_strip_state.py`, `viz/timeline_strip_static.py`, `viz/layer_visibility.py`, `viz/shell_strip.py` | Remove `titled`. **Edit title** is always in a text clip's menu |
| Drawing | `viz/text_cards.py` | Draw a title whenever the clip has one |

"Card" stays in the drawing code (`text_cards.py`, `text_card_layout.py`, `card_placement.py`), where it means the drawn panel. Renaming that is a separate job with no benefit to the user.

### Done when

- One text layer holds a clip with a title and one without, and both draw properly, live and rendered.
- Adding the first title on the page shows the Title style rows, and emptying the last one hides them. Undo does the same.
- Nothing on screen offers or names a card as a type. **Credits card...** is the one place the word stays, besides the Mixer's cards. `tests/cleave/test_wording.py` checks it.
- A new project looks the same as before apart from the layer's name.

---

## Part 2: four pages (done)

### Pages

| Page | Groups |
| --- | --- |
| The layer's own page, tab **Main** | **General**: enabled, lock, hold all text, on screen now. **Text clip**: clip, title, text, start, end, Add clip, Delete clip. Then Delete text layer |
| **Style** | **Title** (while the layer uses titles), **Text**, **Background**, **Border** |
| **Placement** | **Placement**: x, y, scale. **Text wrapping**: wrap text, wrap width |
| **Animation** | **Enter and exit**: type, slide direction, duration, easing |

- Everything about one clip is on Main, and the other three apply to every clip, so the **Shared by every clip on this text layer** heading goes. The help for each of the three pages says it applies to every clip on the layer.
- The Animation group has another name because a heading must not repeat its page's. Placement keeps its own, as a visualizer's does.
- Style is the longest, at 15 rows and four headings. If that feels long in use, move Background and Border to a fifth page, **Panel**. Decide by looking at it, not now.

### Behaviour

- Text rows in the navigator get a twisty and list the three pages, like a visualizer. They start closed. The clip count shows open or closed, since no page under it stands for it.
- Tabs show on Main and the three pages. The title reads Layers > Credits > Style.
- The text stays on screen, with its box and handles, on all four pages. The current clip does not change when you change page.
- The box still hides while a border row on Style has the focus.
- E, L, and V work on all four pages, as the lock and on/off icons do. Only the layer's own row carries the icons.
- Clicking a clip or row on the strip opens Main, since that is where the clip's words and times are.
- Deleting the layer, or undoing its creation, from any of its pages lands where it does today.

### Where

| Area | Files | Change |
| --- | --- | --- |
| Pages | `viz/navigator.py` | A `TEXT_PAGES` table beside `LAYER_PAGES`. Ids are `layers.text_layer:<id>:<page>`; a text layer's id cannot hold a colon. `text_key_of` returns the layer's key for its pages too, and a new `text_page_of` returns the page. Also `parent_id_of`, `_layer_children`, `_text_node`, `page_tabs` |
| Sections | `viz/row_sections.py`, `viz/inspector.py` | Split `text_layer_section` into one builder for each page |
| Headers and help | `viz/row_hotkeys.py`, `viz/help_content.py`, `viz/row_specs/text_layers.py`, `viz/row_kinds.py` | A header row for each page. Remove `TEXT_LAYER_SHARED_HEADER`. E, L, and V go to the layer from any page |
| Selection | `viz/shell_focus.py`, `viz/navigator_context_menu.py`, `viz/controls.py` | Falling back to the layer's row when its pages are hidden, and Position on frame in the Placement page's menu |

Most readers of `text_key_of` want the layer, whichever page is open, so `placement_controls.py`, `commands.py`, and `help_content.py` should follow with little change. Check each one, and look for any that compare a page id with `row_node_id`.

### Done when

- Every setting on today's page is on exactly one of the four, and `test_page_layout.py` and `test_navigator_layout.py` pass over the new pages.
- Dragging, arrow keys, and the placement grid move the text from every page.
- All three navigator settings (`keep-open`, `one-at-a-time`, `compact`) open, close, and light text rows as they do visualizers.

---

## With both parts

Each commit carries its own share of these:

- **Changelog:** cards and their **type** row are under Unreleased only, so rewrite those bullets rather than add ones that undo them.
- **User guide:** `text.md` most of all, then `layers.md`, `the-editor.md` (page tabs), `clips.md`, `timeline.md`, `getting-started.md`, `keyboard-shortcuts.md`, and the contents in its README. Also the main README, which lists cards as a kind of layer.
- **Agent docs:** `AGENTS.md`, `.claude/rules/live-tuning-ui.md`, `.claude/rules/architecture-principles.md`, and the `change-touchpoints` skill all describe a card as a type, or a text layer as one page.
- **Lyrics in the to-do list:** it calls itself the fourth item "after Card", and puts its buttons on "the text layer's page". Update both.
- **Screenshots:** the retake already on the to-do list should wait for part 2. Add the new pages to the `update-user-guide` scripts.

Run the full test suite for each part, since both reach across the editor. Then look at it in the editor: the length of Style, and the text rows' twisties, are matters of taste that tests will not settle.
