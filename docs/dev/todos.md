# Todos

Must-do items for Cleave. Everything else is iterative enhancements or listed in [roadmap.md](roadmap.md).

---

## Bug Fixes

Outstanding bugs and issues.

- **Overlay fades apply their opacity twice.** A credits card or text layer with the **fade** animation is drawn at the square of its fade, so halfway through a linear fade it shows at 25%, not 50%. `live_overlay_alpha` returns the fade, and `composite_overlay_with_alpha` in `cleave/viz/overlay_cards.py` multiplies it by `panel_alpha`, which is the same fade. Apply it once. This changes how fades look in existing projects, so it needs a changelog entry.

## Editor

None.
