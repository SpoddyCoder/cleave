# Todos

Must-do items for Cleave. Everything else is iterative enhancements or listed in [roadmap.md](roadmap.md).

---

## Finish layers and clips

What is left of the [layers and clips proposal](plans-completed/layer-visibility-proposal.md). All five phases are built and checked in the editor.

- **Retake the user guide screenshots.** Most are from before phases 2 and 4. They show the Overlay section, the opening and closing cards, eye icons on the strip, **Override visibility**, Clip Cuts, and stem names in capitals. Use the `update-user-guide` skill. Its scripts have been brought up to date but not run since, so expect to fix some. Rename `overlay-card.png` while there, in the guide and in the skill's scripts.
- **"6 clips on 3 layers" should say visualizers.** It is the inspector's title with clips selected on several visualizers (`timeline_row_title` in `cleave/viz/navigator.py`). Only visualizers reach it, so it is the one title that missed the new words. `docs/user-guide/clips.md` quotes it, and two tests check it.

## Bug Fixes

Outstanding bugs and issues.

- **Text fades apply their opacity twice.** A credits card or text layer with the **fade** animation is drawn at the square of its fade, so halfway through a linear fade it shows at 25%, not 50%. `live_text_alpha` returns the fade, and `composite_card_with_alpha` in `cleave/viz/text_cards.py` multiplies it by `panel_alpha`, which is the same fade. Apply it once. This changes how fades look in existing projects, so it needs a changelog entry.

## Editor

- **Visualizer Cuts misleads in split.** With the Layout in split and no placed visualizers, **Timeline > Visualizer Cuts** still lists **Hard cuts**, **Soft cuts**, and **Glide** with their saved values, such as **enabled: on**, but dims them and refuses every change. Only the help column says why.
  - Show the amber notice icon (the exclamation mark visualizers use) on the page, saying that visualizers in split wipe instead of fading, and that the wipe is set on **Layout > Regions**. The notice is made for visualizers today (`TOGGLE_NOTICE` in `cleave/viz/navigator.py`), so it needs a way to show on this page.
  - Hide the rows that do not apply, including the on/off ones. The check is `_clip_fades_available` in `cleave/viz/row_specs/timeline.py`. Keep them all when there is a placed visualizer, since those still fade in split.
  - Decide whether **Set visualizer cuts** stays on the page: soft cuts still blend presets where two clips touch, in split too.
- **Three help texts are out of date.** The user guide already describes these correctly; only the help column is wrong.
  - Timeline strip: the Esc entry says "close timeline", but Esc returns focus to the navigator and leaves the strip open. In `cleave/viz/help_content.py`.
  - **Presets > Screening**: says **Screen presets** is at the foot of the page; it is at the top. In `cleave/viz/row_specs/settings.py`.
  - **Import Cleave favourites**: lists the packs the favourites come from but leaves out Cleave Presets. In `cleave/viz/row_specs/settings.py` (`PRESETS_IMPORT_FAVOURITES`).

## Backlog

Agreed, but not part of the work in hand. Both follow [phase 4 of layers and clips](plans-completed/layer-visibility-phase-4.md).

- **Split a text layer's page into several.** It is one long page, with the clip, placement, wrapping, animation, title, text, background, and border all on it, while a visualizer has separate Preset, Effects, and Placement pages. Decide which groups go together, and keep one clip's settings clearly apart from those every clip shares.
- **Undo for adding, deleting, and reordering visualizers.** Undo covers all three for text layers but none for visualizers, which stands out once they share a list. `EditSnapshot` in `cleave/viz/edit_history.py` holds neither the order nor which visualizers there are. Reordering is the easy part. Bringing back a deleted one also means rebuilding its live projectM layer (`LayerManager` in `cleave/viz/wiring.py`), its preset list, and its clips.
