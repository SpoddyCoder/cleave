# Todos

Must-do items for Cleave. Everything else is iterative enhancements or listed in [roadmap.md](roadmap.md).

---

## Bug Fixes

Outstanding bugs and issues.

None.

## Editor

### Preset browser: do not pick a layer when opened from the library

The [preset browser](../../cleave/viz/preset_browser_controls.py) always opens on a layer. From the counts on Presets > Library that is the first layer, and from Manage preset tags it is the layer in view, or else the first (`TuningControls._browser_slot` in [controls.py](../../cleave/viz/controls.py)). The user went to look at favourites and is now trying presets on a layer they did not choose. The title and the bar under the list name the layer, but keeping a preset can still replace one on the wrong layer.

Two options, not decided:

- **Open with no layer.** The title reads Browse library, presets play on their own in the preview, and closing puts everything back. The main button becomes **Use on layer...** and asks which one. The preview has to borrow a layer and solo it for the time being, so this is the larger job.
- **Clickable layer numbers in the title.** They show the layer and let the user change it. Smaller, but the browser still starts on a layer the user did not choose.
