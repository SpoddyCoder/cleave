# Colour-preserving compositing proposal

Stack Milkdrop layers without draining their colour. Two pieces: a blend mode that keeps each pixel's colour from the layers that lead it, and ducking that reins in only the pixels where layers overlap. Piece 1 has shipped as the `colour` blend mode, the default for new projects (below); piece 2 is a proposal.

Related: [todos.md](../todos.md), [roadmap.md](../roadmap.md), [gl-post-process rules](../../../.claude/rules/gl-post-process.md).

---

## Problem

Milkdrop presets look good because they are vivid. Stacked, they wash out: the frame turns a bright, pale grey long before anything reaches white.

The cause is the blend. Black-key, the default, is `glBlendFunc(GL_ONE, GL_ONE_MINUS_SRC_COLOR)` (`cleave/layer_blend.py`), which is `1 - (1 - a)(1 - b)` on each channel: the same formula as screen. Every layer lifts every channel of what lies beneath it. A strong red `(1, 0.1, 0.1)` under a teal layer at 55% keeps red near 1 while green and blue climb towards it. The darkest channel rises, and saturation, roughly the gap between the brightest and darkest channel, collapses. Each extra layer lifts the floor again. Screen, add, pure-add, and max all work per channel, so they all share this.

### What is already done

- **Washout measure** (`cleave/washout.py`): the share of a frame that is bright (luma 0.7 or more) and grey (HSV saturation 0.25 or less). The Mixer's Output card shows it as the washout lamp, and it matches what we see on screen.
- **Visual limiter** reacts to that washout share, read from the finished frame, instead of brightness and motion. It dims whole layers, weighted by clip role.
- **Highlight rolloff** lowers lightness in Oklab and keeps hue and chroma, cutting chroma only to stay in gamut. The Oklab conversions and the gamut fit exist in GLSL (`cleave/gl_post_process.py`) and NumPy (`cleave/viz/post_fx.py`), and this proposal reuses them.

These treat the result. The limiter can only make whole layers dimmer, which costs vibrancy everywhere to fix the overlaps. Neither changes how layers combine, which is where the colour is lost.

---

## Goals

- Layers still add up and glow where they overlap, as screen does.
- A pixel lit by one layer keeps that layer's full colour.
- Where layers overlap, the stronger, more colourful layer leads instead of everything averaging to pastel.
- Measurably less washout on the same project: a lower washout share and a quieter washout lamp at equal brightness.
- Live at display rate with up to eight layers, and the same result offline (`frame_finish` is shared).

### Non-goals

- Replacing the existing blend modes. The new mode sits beside them, per layer and per clip, like the others.
- Split. Each layer fills its own region there, so layers do not overlap.

---

## 1. Colour-preserving blend mode

### Idea

Combine brightness and colour separately, in Oklab.

- **Lightness:** screen the layers' Oklab L, so brightness adds up and glows as it does now.
- **Colour:** take the Oklab a/b (hue and chroma) from the layers that contribute most at each pixel, weighted by each layer's lightness times its chroma (raised to a power so the leader dominates), instead of letting every layer lift every channel. A lone layer keeps its exact colour. Where a vivid layer meets a pale one, the vivid one leads. Where two vivid layers of different hues meet, the brighter, more saturated one wins most of the pixel rather than both cancelling to grey.
- **Gamut:** the screened lightness with the leader's chroma can leave the display's range. Fit it back by cutting chroma only, as highlight rolloff does (`fit_gamut`).

A cheaper variant, **lighter colour**, takes the whole colour of the layer with the highest lightness at each pixel. It keeps saturation exactly and costs little, but it does not glow where layers overlap and can switch hard between layers.

Opacity, the limiter's gain, the layer's hue tint (`hue_rgb`, `hue_mix`) and its beat flash must act on each layer before the combine, as they do today.

### Why it needs a new compositing path

`GlCompositor.composite` (`cleave/gl_compositor.py`) draws each layer's FBO texture onto the content FBO in turn with fixed-function blending (`apply_layer_blend_mode`). Fixed-function blending sees one source pixel and one destination pixel and can only combine them with a fixed equation. It cannot convert to Oklab or weight by chroma.

Two ways to do it in a shader:

- **Ping-pong per layer:** for each layer, a shader reads the content so far and the layer, and writes the blend to a second target. Simple and works with any mix of blend modes, but costs one full-frame pass and a copy per layer.
- **One pass over all layers (preferred):** every layer already renders to its own texture (`StemLayer.fbo`). One shader samples every layer at each pixel and combines them in one go, the way `GlMaskedCompositor` already reads all layers from a `sampler2DArray` for split. One pass for up to eight layers, and it is the only way to do piece 2, which needs every layer at once.

The one-pass shader has to reproduce today's modes for layers that do not use the new one, in z-order, so a project can mix modes. Doing every mode in the shader (they are all simple per-channel formulas) keeps one path and retires the fixed-function stack draw for stack; split stays on the masked compositor.

### Prototype first

1. Add the blend mode as one more entry in `BLEND_MODES` (`cleave/blend_modes.py`), drawn by a ping-pong shader pass for just that mode. Every other mode keeps the fixed-function path, so the prototype touches little.
2. On Buttercup, set every layer to the new mode, then compare stills (Grab still) and the washout lamp against black-key at the same opacities, across a calm and a busy section.
3. Try both weightings: contribution-weighted colour and lighter colour.
4. If it earns its place, move to the one-pass shader, with every mode in it.

### Prototype status

Built as the `colour` blend mode (contribution-weighted), drawn by a ping-pong shader pass (`GlPostProcess.apply_colour_blend`) inside `GlCompositor.composite`; every other mode stays on fixed-function blending, and split draws it as black-key. On Buttercup it cured the washout and beat `lighter-colour` (whole colour of the lighter layer) clearly, so `lighter-colour` was removed and `colour` became the first mode in the list and the default for new projects, new layers, and every conductor role. Findings:

- **Pairwise, not N-way.** Each shader-blend layer blends onto the content so far, treated as one layer, so the weighting is exact for two layers and approximate beyond. The one-pass shader would weigh every layer at once.
- **Screen luminance, not L.** Screening Oklab L directly overshoots: red over teal lands near L 0.85, where the gamut fit has to bleach the red, and the result is paler than black-key. The prototype screens luminance (L cubed) and takes the cube root, which comes out a little darker than black-key and markedly more saturated (HSV saturation 0.57 against 0.41 for that pair).
- **Hue and chroma blend separately** (LCh, not a/b averaging), so two equally strong complementary layers keep their chroma instead of cancelling to grey.
- Still open: the one-pass shader (exact N-way weighting, and the base for piece 2), F3 cost at eight layers, and retuning the Washout Guards now that less washout comes out of the blend.

### Risks and questions

- **Cost:** Oklab conversion per layer per pixel at 1080p with eight layers. The one-pass shader should be fine; measure with F3 against the black-key path.
- **Hard switches:** colour that follows the leading layer can flicker where two layers trade the lead every frame. The weighting power controls how soft the handover is; it may need to be a setting.
- **HDR:** the stack runs in RGBA16F while the guards are on. The combine should work in float, with the gamut fit only at the end, as the rolloff does.
- **Interaction with the guards:** with less washout coming out of the blend, the limiter and chroma boost may need retuning. Highlight rolloff still handles near-white.
- **Clip blend overrides:** clips can set a layer's blend mode on the timeline, so the new mode has to work per clip too.

---

## 2. Ducking where layers overlap (later)

### Idea

Turn down only the pixels where several layers are bright at once, instead of whole layers. A layer on its own keeps full strength, and overlaps are reined in.

At each pixel, add up how bright each layer is there (its lightness times its opacity). Where that sum passes a threshold, scale each layer's contribution down so the sum lands near the threshold, weighted by clip role as the limiter does, so a bed gives way before a lead. Below the threshold nothing changes.

### Why it pairs with piece 1

It needs every layer at the same pixel, so it belongs in the same one-pass shader. Together, piece 1 decides whose colour a pixel shows and piece 2 decides how bright an overlap may get. The visual limiter could then fall back to a safety net, or measure only what the overlap ducking leaves.

### Risks and questions

- **Halos:** hard per-pixel ducking can outline shapes where one layer's edge crosses another. A soft knee and a little blur on the weight (a low-resolution weight map, as the masked compositor uses for its regions) should hide it.
- **Settings:** the threshold, the knee, and how roles weight the cut. Start with the limiter's role weights.
- **Order:** do piece 1 first. Piece 2 is worth building only on the one-pass shader.

---

## Verify

- GPU integration tests (`*_gl_integration.py`) on real pixels: a lone layer keeps its colour exactly; two overlapping complementary layers keep a saturation well above black-key's; overlap ducking leaves non-overlapping pixels untouched.
- A CPU reference in NumPy for the combine, matched against the GPU within a couple of 8-bit steps, as the rolloff tests do.
- On Buttercup: the washout share at equal mean light, and stills side by side.
- Offline render and live preview match, since both go through `LayerFramePipeline.composite` and `frame_finish`.
- F3 frame time at 1080p with eight layers, within a frame or two of black-key.
