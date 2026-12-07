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

`*_active()` helpers in `post_fx.py` must check the effect's own `enabled`, its strength, and `post_fx_solo`. Panel dimming is not enough. Test `enabled=False` on the frame path. The Stack passes (highlight rolloff, chroma boost, and the visual limiter) are not Post-FX: they live on `session.layout`, ignore `post_fx_solo`, and run only while `layout.guards_live` holds (`stack` with the Washout Guards switch on; `highlight_rolloff_active`, `chroma_boost_active`, `visual_limiter_active`). Test split on the frame path too.

## Precision (`gl_color_format.render_color_format`)

One resolver picks the format for every layer FBO, the compositor, the masked compositor, and `GlPostProcess`, live and offline, both layouts, and curation: `RGBA16F` unless the editor setting `editor.high_precision_rendering` is `off` or the machine cannot (`high_precision_support`: a software `GL_RENDERER`, or `probe_rgba16f_framebuffer` fails; probed once per process). Layout and editor mode never change it; only the setting does, through `TuningControls._apply_render_color_format`. A hardware fallback toasts once (`high_precision_notice`, first-run flag). projectM draws its feedback at 10 bits into 16-bit layer FBOs. `GlPostProcess` must match (`f2` half-float, `f1` for 8-bit internal). Never `u1` for 8-bit internal buffers. With `RGBA16F`, passes skip their output clamp (`hdr` uniform) and layer reads are never clamped, so values past 1 and below 0 keep their headroom. Preset screening (`preset_screening/runner.py`) stays `GL_RGBA8` until its checks are recalibrated.

`finish_content_frame` order: output display transform (`apply_display_transform`, always on: every layout, both precisions, curation, not gated on post-FX or the guards) -> user highlight rolloff -> user chroma boost -> visual-limiter washout sample (the frame the Mixer's washout lamp reads) -> mirror, bloom, colour -> frame fade -> output dither (`apply_output_dither`, 16-bit buffers only; `bits` sets the step, `output_dither_step`: 8 for the window, stills, and SDR (H.264) renders, 10 for the 10-bit render formats through `finish_content_frame(output_bits=...)`; live play is always 8) -> overlay -> present.

Offline readback: SDR (H.264) reads the window as 8-bit `rgba` (`read_rgba_frame`). The 10-bit formats read the content FBO, overlay cards already composited into it, as `GL_UNSIGNED_SHORT` (`read_content_rgba16`, rows flipped top first, clamped to 0..1 by GL) and pipe `rgba64le`. FFmpeg args come from `render_formats.ffmpeg_render_args`, which converts RGB with the BT.709 matrix and tags BT.709 limited range. On `RGBA8` (`eight_bit_reason`), the 10-bit formats are refused in `render()` and left out of `offered_render_formats`, which reads the setting the process last resolved (`applied_eight_bit_reason`). Per-layer rolloff/chroma_boost keep frozen compositor source textures for paused live tuning.

## Known pitfalls (`GlPostProcess`)

1. Quad VBO: binary float32 (`numpy.float32.tobytes()`), never ASCII strings. Wrong bytes collapse geometry with no GL error.
2. `_dest_fbo_for(texture_id)` attaches the write target, not the sample source. Attaching `src` silently no-ops.
3. In-place writes: copy-then-draw. Never sample a texture bound as the active draw attachment.

## New GPU pass

- Draw via `_draw_quad` (`_ensure_moderngl_draw_state()`; compositor fixed-function state can block shader output).
- Wrap the pass body in `with self._gl_pass():`. Alone, it saves and restores GL state (`cleave/gl_state.py`), then calls `_prepare_fixed_function_gl()`. Inside `GlPostProcess.batch()` it defers to the batch, which saves once and restores at the end. Run only GlPostProcess passes, or GL code that sets all its own state, inside a batch: projectM and the fixed-function compositor stay outside.
- The limiter's tone grid, and each Mixer meter's grid, reads back a frame late through a pixel buffer (`queue_luma_grid`, or `queue_tone_grid` for luma and saturation, which washout needs, `cleave/washout.py`; one queue per `source` key). Do not add a synchronous `read()` on the frame path.
- Confirm pixels change in a GPU probe or `*_gl_integration.py`; mocks miss silent no-ops.
