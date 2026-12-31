---
description: moderngl GPU post-process pitfalls and verification
paths:
  - "cleave/gl_*.py"
  - "cleave/viz/post_fx.py"
  - "cleave/viz/frame_finish.py"
  - "cleave/viz/layer_pipeline.py"
  - "cleave/viz/post_fx_controls.py"
  - "tests/cleave/test_gl_*.py"
  - "tests/cleave/test_*rolloff*.py"
  - "tests/cleave/test_hdr_*.py"
  - "tests/cleave/test_chroma_*.py"
  - "tests/cleave/viz/test_post_fx.py"
  - "tests/cleave/viz/test_frame_finish.py"
  - "tests/cleave/viz/test_layer_pipeline.py"
globs:
  - "cleave/gl_*.py"
  - "cleave/viz/post_fx.py"
  - "cleave/viz/frame_finish.py"
  - "cleave/viz/layer_pipeline.py"
  - "cleave/viz/post_fx_controls.py"
  - "tests/cleave/test_gl_*.py"
  - "tests/cleave/test_*rolloff*.py"
  - "tests/cleave/test_hdr_*.py"
  - "tests/cleave/test_chroma_*.py"
  - "tests/cleave/viz/test_post_fx.py"
  - "tests/cleave/viz/test_frame_finish.py"
  - "tests/cleave/viz/test_layer_pipeline.py"
alwaysApply: false
---

# GPU post-processing (moderngl)

Shader passes in `cleave/gl_post_process.py` share the pygame GL context with the compositor.

## Runtime gating

`*_active()` helpers in `post_fx.py` must check the effect's own `enabled`, its strength, and `post_fx_solo`. Panel dimming is not enough. Test `enabled=False` on the frame path. The Stack passes (highlight rolloff, chroma boost, and the visual limiter) are not Post-FX: they live on `session.layout`, ignore `post_fx_solo`, and run only while `session.guards_live` holds (the Washout Guards switch on, and split screen off or a visualizer over the split: `guards_act`. Then the limiter dims only those that `stacks`, and per layer passes run only on those `guarded`; `highlight_rolloff_active`, `chroma_boost_active`, `visual_limiter_active`). Test split on the frame path too.

## Precision (`gl_color_format.render_color_format`)

One resolver picks the format for every layer FBO, the compositor, the masked compositor, and `GlPostProcess`, live and offline, both layouts, and curation: `RGBA16F` unless the editor setting `editor.high_precision_rendering` is `off` or the machine cannot (`high_precision_support`: a software `GL_RENDERER`, or `probe_rgba16f_framebuffer` fails; probed once per process). Layout and editor mode never change it; only the setting does, through `TuningControls._apply_render_color_format`. A hardware fallback toasts once (`high_precision_notice`, first-run flag). projectM draws its feedback at 10 bits into 16-bit layer FBOs. `GlPostProcess` must match (`f2` half-float, `f1` for 8-bit internal). Never `u1` for 8-bit internal buffers. With `RGBA16F`, passes skip their output clamp (`hdr` uniform) and layer reads are never clamped, so values past 1 and below 0 keep their headroom. Preset screening (`preset_screening/runner.py`) stays `GL_RGBA8` until its checks are recalibrated.

`finish_content_frame` order: output display transform (`apply_display_transform`, always on: every layout, both precisions, curation, not gated on post-FX or the guards) -> user highlight rolloff -> user chroma boost -> visual-limiter washout sample (the frame the Mixer's washout lamp reads) -> mirror, bloom, colour -> frame fade -> output dither (`apply_output_dither`, 16-bit buffers only; `bits` sets the step, `output_dither_step`: 8 for the window, stills, and SDR (H.264) renders, 10 for the 10-bit render formats) -> text layers -> present. `finish_content_frame(output=OutputEncoding)` (`cleave/output_encoding.py`, built by `render_output_encoding` from `render.format`; live play and stills always pass `SDR_OUTPUT`) picks the bits and the transfer.

HDR renders (`hdr10`, `hlg`): the display transform takes `white=output.display_white` (the peak as a display value), which scales the rolloff so values up to the peak pass. The finish then ends fade -> text layers -> `apply_hdr_encode` -> 10-bit dither: the cards' 1.0 lands at SDR white, and the dither works on code values. `apply_hdr_encode` turns display values to light (gamma 2.2), SDR white to nits, clamps at the peak, moves BT.709 into BT.2020, then PQ or HLG (inverse OOTF at the BT.2100 system gamma for the peak, so SDR white is 75%), into the same `RGBA16F` texture as 0..1 code values. The window shows those code values during an offline render; nothing reads it.

Offline readback: SDR (H.264) reads the window as 8-bit `rgba` (`read_rgba_frame`). The 10-bit formats read the content FBO, text layers already composited into it, as `GL_UNSIGNED_SHORT` (`read_content_rgba16`, rows flipped top first, clamped to 0..1 by GL) and pipe `rgba64le`. FFmpeg args come from `render_formats.ffmpeg_render_args`, which converts RGB with the BT.709 matrix and tags BT.709 limited range, or for HDR the BT.2020 non-constant-luminance matrix with PQ or HLG tags (FFmpeg's scale filter applies the output matrix to untagged RGB, so the input needs no tag). HDR10 adds `-x265-params` mastering-display and MaxCLL; `render()` measures MaxFALL from the readback (`frame_average_light_nits`) and reports it in `RenderResult`. On `RGBA8` (`eight_bit_reason`), the 10-bit formats are refused in `render()` and left out of `offered_render_formats`, which reads the setting the process last resolved (`applied_eight_bit_reason`). Per-layer rolloff/chroma_boost keep frozen compositor source textures for paused live tuning.

## Known pitfalls (`GlPostProcess`)

1. Quad VBO: binary float32 (`numpy.float32.tobytes()`), never ASCII strings. Wrong bytes collapse geometry with no GL error.
2. `_dest_fbo_for(texture_id)` attaches the write target, not the sample source. Attaching `src` silently no-ops.
3. In-place writes: copy-then-draw. Never sample a texture bound as the active draw attachment.

## New GPU pass

- Draw via `_draw_quad` (`_ensure_moderngl_draw_state()`; compositor fixed-function state can block shader output).
- Wrap the pass body in `with self._gl_pass():`. Alone, it saves and restores GL state (`cleave/gl_state.py`), then calls `_prepare_fixed_function_gl()`. Inside `GlPostProcess.batch()` it defers to the batch, which saves once and restores at the end. Run only GlPostProcess passes, or GL code that sets all its own state, inside a batch: projectM and the fixed-function compositor stay outside.
- The limiter's tone grid (luma and saturation, which washout needs, `cleave/washout.py`) reads back exactly one frame late through a pixel buffer (`queue_tone_grid`), so its result does not depend on the machine. The Mixer's meters are display only: `queue_meter_grids` (`cleave/gl_meter_grids.py`) draws every layer's grid and the finished frame's into one texture, copies it once, and reads it only when its fence has signalled, so it never waits and may land any number of frames late. Never feed the picture from it. Do not add a synchronous `read()` on the frame path.
- Confirm pixels change in a GPU probe or `*_gl_integration.py`; mocks miss silent no-ops.
