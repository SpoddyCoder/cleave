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
