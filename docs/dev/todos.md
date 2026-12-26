# Todos

Must-do items for Cleave. Everything else is iterative enhancements or listed in [roadmap.md](roadmap.md).

---

## Bug Fixes

Outstanding bugs and issues.

None.

## Editor

### Preset browser: do not pick a layer when opened from the library

Plan: part 2 of [preset-browser-audition-plan.md](plans/preset-browser-audition-plan.md), which builds on the browser's solo (`TuningSession.audition`). The [preset browser](../../cleave/viz/preset_browser_controls.py) always opens on a layer. From the counts on Presets > Library that is the first layer, and from Manage preset tags it is the layer in view, or else the first (`TuningControls._browser_slot` in [controls.py](../../cleave/viz/controls.py)). The user went to look at favourites and is now trying presets on a layer they did not choose, and keeping one can replace a preset on the wrong layer.

Decided: open with no layer.

- **Title and bar:** the title reads Browse library, and the bar names no layer. The strip should not mark the borrowed layer as the one being browsed.
- **Preview:** borrow a layer and audition it, always alone, so there is no solo toggle. Closing puts the layer back as it was, including preset switching.
- **Look:** plain, as in preset curation (`_apply_curation_layer_modifiers` in [layer_pipeline.py](../../cleave/viz/layer_pipeline.py)): full opacity, no effects, and no split or Post FX. A borrowed layer at low opacity would make every preset look dim.
- **Reacts to the full mix:** the borrowed layer's own stem may be quiet, which would make good presets look dead. `_feed_layer_pcm` in [layer_pipeline.py](../../cleave/viz/layer_pipeline.py) is the one place that picks the stem, for playing and paused layers alike, so override it there while auditioning with no layer and leave `runtime.stem` alone. The layer's audio gain was set for its own stem, so use the full mix's gain meanwhile, as preset curation does. Flush the PCM when the override starts and ends.
- **Main button:** **Use on layer...** asks which layer, puts the preset there, and closes. The borrowed layer is put back first, unless it is the one chosen.
- **Preset curation:** unchanged. It has its own focus layer, so the browser keeps opening on that.

Not doing: clickable layer numbers in the title. The browser would still start on a layer the user did not choose.
