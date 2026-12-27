---
description: projectM output depends on render size; keep preview, checks, and render sizes in mind
paths:
  - "cleave/projectm.py"
  - "cleave/preset_screening/**/*.py"
  - "cleave/viz/layer_pipeline.py"
  - "cleave/viz/layer_preview_resolution.py"
  - "cleave/viz/render.py"
  - "cleave/viz/launch_backdrop.py"
  - "tests/cleave/preset_screening/**/*.py"
globs:
  - "cleave/projectm.py"
  - "cleave/preset_screening/**/*.py"
  - "cleave/viz/layer_pipeline.py"
  - "cleave/viz/layer_preview_resolution.py"
  - "cleave/viz/render.py"
  - "cleave/viz/launch_backdrop.py"
  - "tests/cleave/preset_screening/**/*.py"
alwaysApply: false
---

# projectM render size changes how presets look

The same preset, audio, and frame rate can look very different at different `set_window_size` values. Many Milkdrop presets draw sprites, dots, waves, and blur at fixed pixel sizes and feed each frame back into the next, so on a small canvas they cover more of the frame and build up brighter; on a large one they thin out and go darker. Frame rate (30 / 60) and audio level made no difference in tests; size did.

Measured on the GPU over 5-15 s of the preset check clip (median share of pixels above 0.92 luma / median mean luma):

| Preset | 384x216 | 640x360 | 1280x720 | 1920x1080 | 3840x2160 |
| --- | --- | --- | --- | --- | --- |
| Rovastar - Sunflower Passion | 0.99 / 0.93 | 0.95 / 0.92 | 0.76 / 0.87 | 0.54 / 0.80 | 0.01 / 0.47 |
| martin - starfield sectors | 0.97 / 0.99 | 0.83 / 0.94 | 0.00 / 0.24 | 0.00 / 0.09 | 0.00 / 0.04 |
| Hexcollie, Flexi + Adam - Julian Sploosh | 0.33 / 0.84 | 0.04 / 0.70 | 0.00 / 0.43 | 0.00 / 0.24 | 0.00 / 0.08 |
| shifter - brain coral | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |

- **Preset screening** renders at 1280x720 (`CHECK_WIDTH`, `CHECK_HEIGHT`). At 320x180 the whiteout check blacklisted presets that look fine in the editor. Do not lower the check size to save time; any change to it needs a recalibration (see [docs/dev/plans-completed/preset-screening-plan.md](../../docs/dev/plans-completed/preset-screening-plan.md), *Render size*) and a `CHECK_VERSION` bump for every render check. Analysers that need a fixed pixel grid pool the frame (too dark uses 4x4 block maxima) rather than shrinking the render.
- **Editor preview** renders each layer at its on-screen size (`live_content_size`, at least 256 px wide), and preview quality shrinks lower layers further (down to 0.25). **Offline render** uses the project resolution. So the preview matches the render only at **output** preview quality; a small preview window or a 4K project can differ a lot. Any change to layer sizing in the editor or render changes how presets look, not only speed.
- **Placed layers** render at the pixel size of their box (`layer_canvas_size`), with a floor of `PLACED_CANVAS_MIN_PIXELS`, so the same preset looks different in a small box than full frame. `output_px_scale` takes `LayerFbo.full_frame_width`, not the canvas width.
- **A resize restarts the picture.** libprojectM drops its feedback buffers in `set_window_size`: the next frame is close to black for presets that build up over time, and it takes about 20 frames to come back. Wait for a size to settle before resizing (`LayerCanvasSync`); never resize every frame.
- When judging a preset by its pixels (checks, calibration, tests on real renders, comparing editor and render), state the size and use the same size on both sides.
- On WSL, Mesa defaults to llvmpipe (software GL); set `GALLIUM_DRIVER=d3d12` to render on the GPU, or large renders are very slow and timings are wrong.
