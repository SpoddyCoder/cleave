# Todos

Must-do items for Cleave. Everything else is iterative enhancements or listed in [roadmap.md](roadmap.md).

---

## Bug Fixes

Outstanding bugs and issues.

- **Overlay fades apply their opacity twice.** A credits card or text layer with the **fade** animation is drawn at the square of its fade, so halfway through a linear fade it shows at 25%, not 50%. `live_overlay_alpha` returns the fade, and `composite_overlay_with_alpha` in `cleave/viz/overlay_cards.py` multiplies it by `panel_alpha`, which is the same fade. Apply it once. This changes how fades look in existing projects, so it needs a changelog entry.

## Editor

- **Clip Cuts misleads in split.** With the Layout in split and no placed layers, **Timeline > Clip Cuts** still lists **Hard cuts**, **Soft cuts**, and **Glide** with their saved values, such as **enabled: on**, but dims them and refuses every change. Only the help column says why.
  - Show the amber notice icon (the exclamation mark layers use) on the page, saying that layers in split wipe instead of fading, and that the wipe is set on **Layout > Regions**. The notice is made for layers today (`TOGGLE_NOTICE` in `cleave/viz/navigator.py`), so it needs a way to show on this page.
  - Hide the rows that do not apply, including the on/off ones. The check is `_clip_fades_available` in `cleave/viz/row_specs/timeline.py`. Keep them all when any layer is placed, since placed layers still fade in split.
  - Decide whether **Set cut type on clips** stays on the page: soft cuts still blend presets where two clips touch, in split too.
- **Four help texts are out of date.** The user guide already describes these correctly; only the help column is wrong.
  - Timeline strip: the Esc entry says "close timeline", but Esc returns focus to the navigator and leaves the strip open. In `cleave/viz/help_content.py`.
  - **Presets > Screening**: says **Screen presets** is at the foot of the page; it is at the top. In `cleave/viz/row_specs/settings.py`.
  - **Import Cleave favourites**: lists the packs the favourites come from but leaves out Cleave Presets. In `cleave/viz/row_specs/settings.py` (`PRESETS_IMPORT_FAVOURITES`).
  - **Overlay**: says a new project starts with a card near the start and another near the end; it starts with one card that has two clips. In `cleave/viz/row_specs/overlays.py`.

## Backlog

Agreed, but not part of the work in hand. Both come after [phase 4 of layers and clips](plans/layer-visibility-phase-4.md).

- **Split a text layer's page into several.** It is one long page, with the clip, placement, wrapping, animation, title, text, background, and border all on it, while a visualizer has separate Preset, Effects, and Placement pages. Decide which groups go together, and keep one clip's settings clearly apart from those every clip shares.
- **Undo for adding, deleting, and reordering visualizers.** Undo covers all three for text layers but none for visualizers, which stands out once they share a list. `EditSnapshot` in `cleave/viz/edit_history.py` holds neither the order nor which visualizers there are. Reordering is the easy part. Bringing back a deleted one also means rebuilding its live projectM layer (`LayerManager` in `cleave/viz/wiring.py`), its preset list, and its clips.
