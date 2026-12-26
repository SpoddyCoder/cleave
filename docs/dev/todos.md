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

### Preset browser: solo the layer while trying presets

For consideration, together with the item above. While trying presets on a layer, the user sees each one mixed with the other layers, which shows how it fits. They may also want to see it on its own, without leaving the [preset browser](../../cleave/viz/preset_browser_surface.py), and switch between the two views as they go.

- **Control:** a solo button in the browser, such as on the layer's line in the bar under the list, and a key. The browser swallows plain letters while the list has the keys, so S needs letting through.
- **On closing:** decide whether solo goes back to how it was when the browser opened. It probably should, on keeping a preset as well as on Cancel, so a solo turned on only to look is not left on.
- **Sound:** solo also switches playback to the layer's stem (`solo_audio_source` in [live_layer_binding_factory.py](../../cleave/viz/live_layer_binding_factory.py)). Decide whether solo in the browser should do that too, or isolate only the picture and keep the full mix playing. Hearing the stem shows what the preset reacts to; the full mix shows how it sits with the song.
- **Shared with the item above:** opening with no layer needs the same temporary solo, on a borrowed layer. Design the two together.
