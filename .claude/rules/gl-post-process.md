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

`*_active()` helpers in `post_fx.py` must check the effect's own `enabled`, its strength, and `post_fx_solo`. Panel dimming is not enough. Test `enabled=False` on the frame path. The Stack passes (highlight rolloff, chroma boost, the visual limiter, and HDR) are not Post-FX: they live on `session.layout`, ignore `post_fx_solo`, and run only while `layout.guards_live` holds (`stack` with the Washout Guards switch on; `highlight_rolloff_active`, `chroma_boost_active`, `visual_limiter_active`, `effective_hdr_compositing`). Test split on the frame path too.

## HDR (`compositor.hdr`)

When enabled (project.yaml `compositor.hdr`, default on), compositor FBOs use `GL_RGBA16F`. `GlPostProcess` must match (`f2` half-float, `f1` for 8-bit internal). Never `u1` for 8-bit internal buffers. Skip output clamp when wired for `RGBA16F`. 8-bit black-key stacking washes bright layers before tone curves. Preset curation, the split layout, and Washout Guards off always use 8-bit regardless of the flag; `TuningControls.tick` resyncs the format each frame, so a mode change from its row, Generate, or Undo takes effect at once.

`finish_content_frame` order: HDR display shoulder (not gated on post-FX `enabled`) -> user highlight rolloff -> user chroma boost -> visual-limiter washout sample (the frame the Mixer's washout lamp reads) -> frame fade -> overlay -> present. Per-layer rolloff/chroma_boost keep frozen compositor source textures for paused live tuning.

## Known pitfalls (`GlPostProcess`)

1. Quad VBO: binary float32 (`numpy.float32.tobytes()`), never ASCII strings. Wrong bytes collapse geometry with no GL error.
2. `_dest_fbo_for(texture_id)` attaches the write target, not the sample source. Attaching `src` silently no-ops.
3. In-place writes: copy-then-draw. Never sample a texture bound as the active draw attachment.

## New GPU pass

- Draw via `_draw_quad` (`_ensure_moderngl_draw_state()`; compositor fixed-function state can block shader output).
- Wrap the pass body in `with self._gl_pass():`. Alone, it saves and restores GL state (`cleave/gl_state.py`), then calls `_prepare_fixed_function_gl()`. Inside `GlPostProcess.batch()` it defers to the batch, which saves once and restores at the end. Run only GlPostProcess passes, or GL code that sets all its own state, inside a batch: projectM and the fixed-function compositor stay outside.
- The limiter's tone grid, and each Mixer meter's grid, reads back a frame late through a pixel buffer (`queue_luma_grid`, or `queue_tone_grid` for luma and saturation, which washout needs, `cleave/washout.py`; one queue per `source` key). Do not add a synchronous `read()` on the frame path.
- Confirm pixels change in a GPU probe or `*_gl_integration.py`; mocks miss silent no-ops.
