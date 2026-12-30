"""GPU post-processing (bloom, Post-FX bloom, mirror and colour, grit, highlight rolloff, chroma boost) via moderngl sharing the active pygame GL context."""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager, nullcontext
from dataclasses import dataclass

import moderngl
import numpy as np
from cleave.blend_modes import BlendMode
from cleave.gl_color_format import RGBA8, RGBA16F, GlColorFormat
from cleave.gl_meter_grids import MeterGridReadback, MeterGridSource
from cleave.layer_colour import LayerColour
from cleave.output_encoding import (
    BT2020_LUMA,
    BT709_TO_BT2020,
    DISPLAY_GAMMA,
    HLG_A,
    HLG_B,
    HLG_C,
    PQ_MAX_NITS,
    OutputEncoding,
)
from cleave.gl_state import (
    SavedGlState,
    forget_moderngl_framebuffer,
    restore_gl_state,
    save_gl_state,
)
from cleave.placement import PixelBox
from OpenGL.GL import (
    GL_BLEND,
    GL_DEPTH_TEST,
    GL_FRAMEBUFFER,
    GL_FUNC_ADD,
    GL_ONE,
    GL_ONE_MINUS_SRC_ALPHA,
    GL_SCISSOR_TEST,
    GL_TEXTURE0,
    GL_TEXTURE_2D,
    glActiveTexture,
    glBindFramebuffer,
    glBlendEquation,
    glBlendFunc,
    glColorMask,
    glDisable,
    glEnable,
    glScissor,
    glUseProgram,
)

try:
    from OpenGL.GL import glBindVertexArray
except ImportError:  # pragma: no cover - PyOpenGL without VAO entry points
    glBindVertexArray = None  # type: ignore[misc, assignment]

BLOOM_BLUR_RADIUS = 8.0
BLOOM_INTENSITY_SCALE = 1.5

_QUAD_VERT = """
#version 330
in vec2 in_vert;
in vec2 in_uv;
out vec2 uv;
void main() {
    gl_Position = vec4(in_vert, 0.0, 1.0);
    uv = in_uv;
}
"""

_BLUR_FRAG = """
#version 330
uniform sampler2D image;
uniform vec2 direction;
uniform vec2 texel_size;
uniform float radius;
in vec2 uv;
out vec4 fragColor;

void main() {
    vec4 color = vec4(0.0);
    float total = 0.0;
    float sigma = max(radius, 1.0);
    int radius_i = int(ceil(sigma * 2.0));
    for (int i = -radius_i; i <= radius_i; i++) {
        float x = float(i);
        float weight = exp(-0.5 * (x * x) / (sigma * sigma));
        color += texture(image, uv + direction * texel_size * x) * weight;
        total += weight;
    }
    fragColor = color / total;
}
"""

_COPY_FRAG = """
#version 330
uniform sampler2D image;
in vec2 uv;
out vec4 fragColor;
void main() {
    fragColor = texture(image, uv);
}
"""

_COMPOSITE_FRAG = """
#version 330
uniform sampler2D original;
uniform sampler2D blurred;
uniform float strength;
uniform bool hdr;
in vec2 uv;
out vec4 fragColor;

void main() {
    vec4 base = texture(original, uv);
    vec4 bloom = texture(blurred, uv);
    vec4 result = base + bloom * strength;
    fragColor = hdr ? result : min(result, vec4(1.0));
}
"""

# Post-FX bloom: bright parts of the finished frame, blurred and laid back on.
# The bright pass also shrinks the frame; each output texel averages four
# bilinear taps, so every source pixel counts and thin Milkdrop waveform
# lines glow steadily instead of flickering in and out of the samples.
_BLOOM_BRIGHT_FRAG = """
#version 330
uniform sampler2D image;
uniform vec2 src_texel;
uniform float tap_offset;
uniform float threshold;
uniform float knee;
in vec2 uv;
out vec4 fragColor;

vec3 bright(vec2 at) {
    vec3 rgb = clamp(texture(image, at).rgb, 0.0, 1.0);
    float luma = dot(rgb, vec3(0.2126, 0.7152, 0.0722));
    // Soft knee: colours just under the threshold glow a little, so the
    // glow fades in rather than switching on at one brightness.
    float soft = clamp(luma - threshold + knee, 0.0, 2.0 * knee);
    soft = soft * soft / (4.0 * knee + 1e-5);
    float contribution = max(soft, luma - threshold) / max(luma, 1e-5);
    return rgb * contribution;
}

void main() {
    vec2 o = src_texel * tap_offset;
    vec3 sum = bright(uv + vec2(-o.x, -o.y))
        + bright(uv + vec2(o.x, -o.y))
        + bright(uv + vec2(-o.x, o.y))
        + bright(uv + vec2(o.x, o.y));
    fragColor = vec4(sum * 0.25, 1.0);
}
"""

_BLOOM_COMPOSITE_FRAG = """
#version 330
uniform sampler2D image;
uniform sampler2D glow;
uniform float strength;
uniform int blend;
uniform bool hdr;
in vec2 uv;
out vec4 fragColor;

void main() {
    vec4 base = texture(image, uv);
    vec3 g = texture(glow, uv).rgb * strength;
    vec3 rgb;
    if (blend == 0) {
        // Screen: lightens toward white but never past it.
        vec3 b = clamp(base.rgb, 0.0, 1.0);
        rgb = 1.0 - (1.0 - b) * (1.0 - clamp(g, 0.0, 1.0));
    } else {
        rgb = base.rgb + g;
        if (!hdr) {
            rgb = min(rgb, vec3(1.0));
        }
    }
    fragColor = vec4(rgb, base.a);
}
"""

# Post-FX mirror: each output pixel samples a reflected spot on the frame.
# mode 0 mirrors left/right, 1 top/bottom, 2 both, 3 is the kaleidoscope.
# The kaleidoscope works in aspect-corrected space around the centre, so its
# wedges are true angles on a wide frame; it folds every wedge onto one
# half-wedge, turned by *angle*, and reflects samples that land past the
# frame edge back in, so the corners of a wide frame never streak.
_MIRROR_FRAG = """
#version 330
uniform sampler2D image;
uniform int mode;
uniform bool flip;
uniform int segments;
uniform float angle;
uniform float zoom;
uniform float aspect;
in vec2 uv;
out vec4 fragColor;

const float TAU = 6.28318530718;

vec2 mirror_wrap(vec2 p) {
    vec2 t = mod(p, 2.0);
    return 1.0 - abs(1.0 - t);
}

float keep_low(float v) { return 0.5 - abs(v - 0.5); }
float keep_high(float v) { return 0.5 + abs(v - 0.5); }

void main() {
    vec2 p = uv;
    if (mode == 3) {
        vec2 d = (uv - 0.5) * vec2(aspect, 1.0);
        float r = length(d) / zoom;
        float wedge = TAU / float(segments);
        float a = mod(atan(d.y, d.x), wedge);
        // Reflect within the wedge, so neighbouring wedges meet seamlessly.
        a = min(a, wedge - a) + angle;
        p = mirror_wrap(vec2(0.5) + vec2(cos(a), sin(a)) * r / vec2(aspect, 1.0));
    } else {
        if (mode == 0 || mode == 2) {
            p.x = flip ? keep_high(p.x) : keep_low(p.x);
        }
        // Textures are bottom-origin: the top half is v above 0.5.
        if (mode == 1 || mode == 2) {
            p.y = flip ? keep_low(p.y) : keep_high(p.y);
        }
    }
    fragColor = texture(image, p);
}
"""

_HUE_SATURATION_GLSL = """
const vec3 LUMA = vec3(0.2126, 0.7152, 0.0722);
const vec3 GREY_AXIS = vec3(0.57735027);

vec3 hue_saturation(vec3 c, float hue, float saturation) {
    // Rotate about the grey axis, so greys keep their colour.
    float ch = cos(hue);
    c = c * ch + cross(GREY_AXIS, c) * sin(hue)
        + GREY_AXIS * dot(GREY_AXIS, c) * (1.0 - ch);
    float y = dot(c, LUMA);
    return max(mix(vec3(y), c, saturation), 0.0);
}
"""

# Post-FX colour: a grade on the finished frame, in display values. White
# balance, then lift / gamma / gain (shadows, midtones, highlights), then
# exposure and contrast about mid grey, then hue and saturation about Rec.
# 709 luma. Black stays black unless shadows lift it. Without an HDR target
# the result clamps to 1, as the other passes do.
_COLOUR_FRAG = """
#version 330
uniform sampler2D image;
uniform vec3 white_balance;
uniform float lift;
uniform float gamma_exp;
uniform float gain;
uniform float exposure;
uniform float contrast;
uniform float hue;
uniform float saturation;
uniform bool hdr;
in vec2 uv;
out vec4 fragColor;

""" + _HUE_SATURATION_GLSL + """
void main() {
    vec4 base = texture(image, uv);
    vec3 c = max(base.rgb, 0.0) * white_balance;
    c = c + lift * max(1.0 - c, 0.0);
    c = pow(max(c, 0.0), vec3(gamma_exp)) * gain;
    c *= exposure;
    c = (c - 0.5) * contrast + 0.5;
    c = hue_saturation(c, hue, saturation);
    if (!hdr) {
        c = min(c, vec3(1.0));
    }
    fragColor = vec4(c, base.a);
}
"""

# One layer's colour: hue and saturation, then a mix toward the tint. The tint
# is scaled by the brightest channel, not by luma, so a pure green or blue at
# full strength takes the tint's exact colour, and black stays black.
_LAYER_COLOUR_FRAG = """
#version 330
uniform sampler2D image;
uniform float hue;
uniform float saturation;
uniform vec3 tint;
uniform float tint_mix;
uniform bool hdr;
in vec2 uv;
out vec4 fragColor;
""" + _HUE_SATURATION_GLSL + """
void main() {
    vec4 base = texture(image, uv);
    vec3 c = hue_saturation(max(base.rgb, 0.0), hue, saturation);
    c = mix(c, tint * max(c.r, max(c.g, c.b)), tint_mix);
    if (!hdr) {
        c = min(c, vec3(1.0));
    }
    fragColor = vec4(c, base.a);
}
"""

_GRIT_FRAG = """
#version 330
uniform sampler2D image;
uniform float grit_strength;
uniform float aberration_px;
uniform vec2 resolution;
uniform bool hdr;
in vec2 uv;
out vec4 fragColor;

float film_grain(vec2 coord) {
    return fract(sin(dot(coord, vec2(12.9898, 78.233))) * 43758.5453);
}

void main() {
    vec2 offset = vec2(aberration_px / resolution.x, 0.0);
    float r = texture(image, uv + offset).r;
    float g = texture(image, uv).g;
    float b = texture(image, uv - offset).b;
    float a = texture(image, uv).a;
    vec4 base = vec4(r, g, b, a);

    float grain = (film_grain(uv * resolution) - 0.5) * grit_strength;
    vec4 result = base + vec4(grain, grain, grain, 0.0);
    fragColor = hdr ? result : clamp(result, 0.0, 1.0);
}
"""

# Oklab helpers shared by the shaders that work on colour. A shader that splices
# this in declares ``uniform bool hdr`` first (``in_gamut`` reads it).
_OKLAB_GLSL = """
// Display values are treated as gamma 2.2: a luma ratio k on them is a
// lightness ratio of k^(2.2/3) in Oklab.
const float DISPLAY_GAMMA = """ + repr(DISPLAY_GAMMA) + """;
const int GAMUT_STEPS = 10;

vec3 signed_pow(vec3 c, float e) {
    return sign(c) * pow(abs(c), vec3(e));
}

vec3 linear_to_oklab(vec3 c) {
    vec3 lms = vec3(
        0.4122214708 * c.r + 0.5363325363 * c.g + 0.0514459929 * c.b,
        0.2119034982 * c.r + 0.6806995451 * c.g + 0.1073969566 * c.b,
        0.0883024619 * c.r + 0.2817188376 * c.g + 0.6299787005 * c.b
    );
    lms = signed_pow(lms, 1.0 / 3.0);
    return vec3(
        0.2104542553 * lms.x + 0.7936177850 * lms.y - 0.0040720468 * lms.z,
        1.9779984951 * lms.x - 2.4285922050 * lms.y + 0.4505937099 * lms.z,
        0.0259040371 * lms.x + 0.7827717662 * lms.y - 0.8086757660 * lms.z
    );
}

vec3 oklab_to_linear(vec3 lab) {
    vec3 lms = vec3(
        lab.x + 0.3963377774 * lab.y + 0.2158037573 * lab.z,
        lab.x - 0.1055613458 * lab.y - 0.0638541728 * lab.z,
        lab.x - 0.0894841775 * lab.y - 1.2914855480 * lab.z
    );
    lms = lms * lms * lms;
    return vec3(
        4.0767416621 * lms.x - 3.3077115913 * lms.y + 0.2309699292 * lms.z,
        -1.2684380046 * lms.x + 2.6097574011 * lms.y - 0.3413193965 * lms.z,
        -0.0041960863 * lms.x - 0.7034186147 * lms.y + 1.7076147010 * lms.z
    );
}

// In 8-bit the display's gamut is 0 to 1. HDR keeps values over 1 for the
// passes after this one, so only negative channels are out of range there.
bool in_gamut(vec3 c) {
    bool low_ok = all(greaterThanEqual(c, vec3(-1e-4)));
    return hdr ? low_ok : low_ok && all(lessThanEqual(c, vec3(1.0 + 1e-4)));
}

// Linear RGB for *lab*, its chroma cut only as far as the display needs.
vec3 fit_gamut(vec3 lab) {
    vec3 full = oklab_to_linear(lab);
    if (in_gamut(full)) {
        return full;
    }
    float lo = 0.0;
    float hi = 1.0;
    for (int i = 0; i < GAMUT_STEPS; ++i) {
        float mid = 0.5 * (lo + hi);
        if (in_gamut(oklab_to_linear(vec3(lab.x, lab.yz * mid)))) {
            lo = mid;
        } else {
            hi = mid;
        }
    }
    return oklab_to_linear(vec3(lab.x, lab.yz * lo));
}
"""

_HIGHLIGHT_ROLLOFF_FRAG = """
#version 330
uniform sampler2D image;
uniform float threshold;
uniform float ceiling;
uniform float strength;
uniform float softness;
uniform int mode;
uniform bool hdr;
// The brightest display value the output shows: 1.0 for SDR, more for an
// HDR render. The curve works on values divided by it.
uniform float white;
in vec2 uv;
out vec4 fragColor;

const float ACES_AT_ONE = 2.54 / 3.16;
""" + _OKLAB_GLSL + """
float ss(float t) {
    t = clamp(t, 0.0, 1.0);
    return t * t * (3.0 - 2.0 * t);
}

float shoulder_filmic_lum(float norm, float eff_threshold, float eff_ceiling) {
    float span = eff_ceiling - eff_threshold;
    if (mode == 0) {
        float reinhard = norm / (1.0 + norm);
        return eff_threshold + span * (reinhard / 0.5);
    }
    if (mode == 1) {
        return eff_threshold + span * ss(norm);
    }
    float aces = (norm * (2.51 * norm + 0.03)) / (norm * (2.43 * norm + 0.59) + 0.14);
    return eff_threshold + span * (aces / ACES_AT_ONE);
}

void main() {
    vec4 rgba = texture(image, uv);
    vec3 rgb = rgba.rgb / white;
    float lum = dot(rgb, vec3(0.2126, 0.7152, 0.0722));

    if (lum <= threshold || strength <= 0.0) {
        fragColor = rgba;
        return;
    }

    float eff_ceiling = min(ceiling, threshold);
    float excess = lum - threshold;
    float headroom = max(1.0 - threshold, 1e-6);
    float norm = min(excess / headroom, 1.0);

    float knee_width = max(softness * headroom, 1e-6);
    float knee_t = ss(min(excess / knee_width, 1.0));
    float linear_lum = threshold + excess * (1.0 - knee_t);

    float filmic_lum = shoulder_filmic_lum(norm, threshold, eff_ceiling);

    float past_knee = max(excess - knee_width, 0.0);
    float shoulder_span = max(headroom - knee_width, 1e-6);
    float shoulder_t = ss(min(past_knee / shoulder_span, 1.0));
    float compressed = linear_lum * (1.0 - shoulder_t) + filmic_lum * shoulder_t;

    float eff_strength = clamp(strength, 0.0, 2.0);
    float new_lum;
    if (eff_strength <= 1.0) {
        new_lum = lum + (compressed - lum) * eff_strength;
    } else {
        float extra = eff_strength - 1.0;
        float aggressive = threshold + (eff_ceiling - threshold) * norm;
        float full_lum = lum + (compressed - lum);
        new_lum = full_lum + (aggressive - full_lum) * extra;
    }

    // Lower the lightness in Oklab and keep hue and chroma, so a highlight
    // comes down as a deeper colour instead of a darker grey; where that colour
    // is past what the display can show, give up only as much chroma as it must.
    float ratio = (lum > 1e-4) ? (new_lum / lum) : 1.0;
    vec3 lab = linear_to_oklab(signed_pow(rgb, DISPLAY_GAMMA));
    lab.x *= pow(max(ratio, 0.0), DISPLAY_GAMMA / 3.0);
    vec3 out_rgb = signed_pow(fit_gamut(lab), 1.0 / DISPLAY_GAMMA) * white;

    fragColor = hdr ? vec4(out_rgb, rgba.a) : vec4(clamp(out_rgb, 0.0, 1.0), rgba.a);
}
"""

_LAYER_IN_BOX_GLSL = """
uniform vec3 rgb_scale;
// The layer's box as shares of the content, from the bottom left: x, y, width,
// height. box_px is its size in pixels.
uniform vec4 box;
uniform vec2 box_px;
uniform float edge_softness_px;

// The layer's colour at uv, with its tint, opacity, and soft edges.
vec3 layer_in_box(sampler2D tex, vec2 uv) {
    vec2 in_box = (uv - box.xy) / box.zw;
    vec3 rgb = texture(tex, in_box).rgb * rgb_scale;
    if (edge_softness_px > 0.0) {
        vec2 inset = min(in_box, 1.0 - in_box) * box_px;
        rgb *= clamp(min(inset.x, inset.y) / edge_softness_px, 0.0, 1.0);
    }
    return rgb;
}
"""

_COLOUR_BLEND_FRAG = """
#version 330
uniform sampler2D image;
uniform sampler2D layer;
uniform bool hdr;
in vec2 uv;
out vec4 fragColor;
""" + _LAYER_IN_BOX_GLSL + _OKLAB_GLSL + """
// How hard the stronger layer leads an overlap: higher hands it more of the
// pixel's colour.
const float LEAD_POWER = 4.0;
const float WEIGHT_FLOOR = 1e-12;
const float CHROMA_FLOOR = 1e-6;

vec2 hue_dir(vec3 lab, float chroma) {
    return lab.yz / max(chroma, CHROMA_FLOOR);
}

// Colour of an overlap: chroma is the weighted mean of the two chromas and hue
// the direction of the weighted unit hues, so two strong layers of opposite
// hue keep their chroma instead of averaging to grey. Each weight is
// lightness times chroma, raised so the leader dominates.
vec2 weighted_ab(vec3 dst, vec3 src) {
    float c_dst = length(dst.yz);
    float c_src = length(src.yz);
    float w_dst = pow(max(dst.x, 0.0) * c_dst, LEAD_POWER);
    float w_src = pow(max(src.x, 0.0) * c_src, LEAD_POWER);
    float total = w_dst + w_src;
    if (total <= WEIGHT_FLOOR) {
        return src.x > dst.x ? src.yz : dst.yz;
    }
    float chroma = (w_dst * c_dst + w_src * c_src) / total;
    vec2 hue = w_dst * hue_dir(dst, c_dst) + w_src * hue_dir(src, c_src);
    float hue_len = length(hue);
    if (hue_len <= CHROMA_FLOOR * total) {
        hue = w_src >= w_dst ? hue_dir(src, c_src) : hue_dir(dst, c_dst);
        hue_len = length(hue);
    }
    return hue / max(hue_len, CHROMA_FLOOR) * chroma;
}

void main() {
    vec4 dst = texture(image, uv);
    vec3 src_rgb = layer_in_box(layer, uv);
    vec3 d = linear_to_oklab(signed_pow(dst.rgb, DISPLAY_GAMMA));
    vec3 s = linear_to_oklab(signed_pow(src_rgb, DISPLAY_GAMMA));
    float l_dst = max(d.x, 0.0);
    float l_src = max(s.x, 0.0);

    // Screen luminance (Oklab L cubed), so overlaps glow about as bright as
    // under screen; screening L itself overshoots and the gamut fit then
    // bleaches the colour. Past 1 (HDR) it adds instead of turning back down.
    float y_dst = l_dst * l_dst * l_dst;
    float y_src = l_src * l_src * l_src;
    float lightness = pow(y_dst + y_src - min(y_dst, 1.0) * min(y_src, 1.0), 1.0 / 3.0);
    vec2 ab = weighted_ab(d, s);

    vec3 out_rgb = signed_pow(fit_gamut(vec3(lightness, ab)), 1.0 / DISPLAY_GAMMA);
    fragColor = hdr ? vec4(out_rgb, dst.a) : vec4(clamp(out_rgb, 0.0, 1.0), dst.a);
}
"""

# The brightness of a layer's strongest channel from which ``cover`` hides
# everything behind it. Below 1 so cover rises faster than brightness: were they
# equal, a grey shape over white would add up to white and hide nothing.
COVER_FULL_AT = 0.5

# Outputs how much each pixel covers as alpha, for the GL blend ``solid`` uses,
# so it reads no copy of what is behind. smoothstep stops at 1, past which HDR
# goes.
_COVER_BLEND_FRAG = f"""
#version 330
uniform sampler2D image;
in vec2 uv;
out vec4 fragColor;
{_LAYER_IN_BOX_GLSL}
void main() {{
    vec3 rgb = layer_in_box(image, uv);
    float brightest = max(max(rgb.r, rgb.g), rgb.b);
    fragColor = vec4(rgb, smoothstep(0.0, {COVER_FULL_AT}, brightest));
}}
"""

_TONE_DOWNSAMPLE_FRAG = """
#version 330
uniform sampler2D image;
uniform bool hdr;
in vec2 uv;
out vec4 fragColor;

void main() {
    vec3 rgb = texture(image, uv).rgb;
    if (hdr) {
        rgb = clamp(rgb, 0.0, 1.0);
    }
    float luma = dot(rgb, vec3(0.2126, 0.7152, 0.0722));
    // HSV saturation.
    float maxc = max(max(rgb.r, rgb.g), rgb.b);
    float minc = min(min(rgb.r, rgb.g), rgb.b);
    float sat = maxc > 1e-4 ? (maxc - minc) / maxc : 0.0;
    fragColor = vec4(luma, sat, 0.0, 1.0);
}
"""

# Output dither: triangular noise one 8-bit step wide, so a 16-bit frame
# quantised to 8 bits (window, render readback, still) breaks gradients into
# grain instead of bands. The pattern is fixed per pixel, so a still frame
# stays still and encoders do not chase shimmer.
_DITHER_FRAG = """
#version 330
uniform sampler2D image;
uniform vec2 resolution;
uniform float step_size;
in vec2 uv;
out vec4 fragColor;

float hash(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

void main() {
    vec4 base = texture(image, uv);
    vec2 px = floor(uv * resolution);
    float tri = hash(px) + hash(px + vec2(17.0, 59.0)) - 1.0;
    fragColor = vec4(base.rgb + vec3(tri * step_size), base.a);
}
"""

def output_dither_step(bits: int) -> float:
    """Peak dither offset for *bits* per channel output: one code step either way."""
    return 1.0 / float((1 << bits) - 1)


def _glsl_mat3(rows: tuple[tuple[float, float, float], ...]) -> str:
    # GLSL fills a mat3 column by column.
    columns = [rows[r][c] for c in range(3) for r in range(3)]
    return "mat3(" + ", ".join(repr(v) for v in columns) + ")"


# HDR encode: display values (gamma 2.2, SDR white at 1.0) to BT.2020 PQ or
# HLG code values in 0..1, for the HDR render formats only.
_HDR_ENCODE_FRAG = (
    """
#version 330
uniform sampler2D image;
uniform float sdr_white;
uniform float peak;
// 0: PQ (HDR10), 1: HLG.
uniform int transfer;
uniform float hlg_gamma;
in vec2 uv;
out vec4 fragColor;

const float DISPLAY_GAMMA = """
    + repr(DISPLAY_GAMMA)
    + """;
const float PQ_MAX_NITS = """
    + repr(PQ_MAX_NITS)
    + """;
const mat3 BT709_TO_BT2020 = """
    + _glsl_mat3(BT709_TO_BT2020)
    + """;
const vec3 BT2020_LUMA = vec3"""
    + repr(BT2020_LUMA)
    + """;
const float HLG_A = """
    + repr(HLG_A)
    + """;
const float HLG_B = """
    + repr(HLG_B)
    + """;
const float HLG_C = """
    + repr(HLG_C)
    + """;

vec3 pq_encode(vec3 nits) {
    vec3 y = pow(clamp(nits / PQ_MAX_NITS, 0.0, 1.0), vec3(2610.0 / 16384.0));
    vec3 num = 3424.0 / 4096.0 + (2413.0 / 128.0) * y;
    vec3 den = 1.0 + (2392.0 / 128.0) * y;
    return pow(num / den, vec3(2523.0 / 32.0));
}

float hlg_oetf(float e) {
    e = clamp(e, 0.0, 1.0);
    return e <= 1.0 / 12.0 ? sqrt(3.0 * e) : HLG_A * log(12.0 * e - HLG_B) + HLG_C;
}

void main() {
    vec4 rgba = texture(image, uv);
    vec3 linear = pow(max(rgba.rgb, vec3(0.0)), vec3(DISPLAY_GAMMA));
    vec3 nits = BT709_TO_BT2020 * min(linear * sdr_white, vec3(peak));
    vec3 code;
    if (transfer == 0) {
        code = pq_encode(nits);
    } else {
        // HLG carries scene light: undo the display's OOTF (system gamma for
        // a display of this peak), so a display of that peak shows these nits.
        vec3 display = nits / peak;
        float yd = dot(display, BT2020_LUMA);
        vec3 scene = yd > 1e-6 ? display * pow(yd, (1.0 - hlg_gamma) / hlg_gamma) : vec3(0.0);
        code = vec3(hlg_oetf(scene.r), hlg_oetf(scene.g), hlg_oetf(scene.b));
    }
    fragColor = vec4(code, rgba.a);
}
"""
)

_CHROMA_BOOST_FRAG = """
#version 330
uniform sampler2D image;
uniform float amount;
uniform int variant;
uniform bool hdr;
in vec2 uv;
out vec4 fragColor;

void main() {
    vec4 rgba = texture(image, uv);
    vec3 rgb = rgba.rgb;
    float lum = dot(rgb, vec3(0.2126, 0.7152, 0.0722));

    float factor;
    if (variant == 0) {
        factor = 1.0 + amount;
    } else {
        float maxc = max(max(rgb.r, rgb.g), rgb.b);
        float minc = min(min(rgb.r, rgb.g), rgb.b);
        float sat = (maxc - minc) / (maxc + 1e-6);
        float weight = 1.0 - sat;
        factor = 1.0 + amount * weight;
    }

    vec3 out_rgb = mix(vec3(lum), rgb, factor);
    fragColor = hdr ? vec4(out_rgb, rgba.a) : vec4(clamp(out_rgb, 0.0, 1.0), rgba.a);
}
"""


def _ensure_moderngl_draw_state() -> None:
    """Leave fixed-function GL state compatible with moderngl fullscreen draws."""
    glColorMask(True, True, True, True)
    glDisable(GL_SCISSOR_TEST)
    glDisable(GL_BLEND)
    glDisable(GL_DEPTH_TEST)


def _prepare_fixed_function_gl() -> None:
    """Leave GL ready for the pygame compositor (fixed-function glBegin/glEnd)."""
    glUseProgram(0)
    glEnable(GL_TEXTURE_2D)
    glActiveTexture(GL_TEXTURE0)
    glBindFramebuffer(GL_FRAMEBUFFER, 0)
    if glBindVertexArray is not None:
        glBindVertexArray(0)


@dataclass
class _ToneGridBuffers:
    tex: moderngl.Texture
    fbo: moderngl.Framebuffer
    readback: moderngl.Buffer
    grid_width: int
    grid_height: int

    def release(self) -> None:
        self.readback.release()
        self.fbo.release()
        self.tex.release()


@dataclass
class _BloomBuffers:
    """Two textures at the bloom's shrunken size, for the bright pass and blur."""

    a_tex: moderngl.Texture
    a_fbo: moderngl.Framebuffer
    b_tex: moderngl.Texture
    b_fbo: moderngl.Framebuffer

    def release(self) -> None:
        self.a_fbo.release()
        self.a_tex.release()
        self.b_fbo.release()
        self.b_tex.release()


# Post-FX bloom blurs at a fraction of the frame size: cheap at any radius,
# and the blur hides the lower resolution. Small glows use the finer step.
BLOOM_DOWNSAMPLE_FINE = 2
BLOOM_DOWNSAMPLE_COARSE = 4
_BLOOM_FINE_BELOW_PX = 8.0
# Width of the threshold's soft knee, in luma.
BLOOM_KNEE = 0.1


def bloom_downsample(radius_px: float) -> int:
    """The shrink factor for a glow *radius_px* full-frame pixels wide."""
    if radius_px < _BLOOM_FINE_BELOW_PX:
        return BLOOM_DOWNSAMPLE_FINE
    return BLOOM_DOWNSAMPLE_COARSE


@dataclass
class _PingPongBuffers:
    copy_tex: moderngl.Texture
    copy_fbo: moderngl.Framebuffer
    ping_tex: moderngl.Texture
    ping_fbo: moderngl.Framebuffer
    pong_tex: moderngl.Texture
    pong_fbo: moderngl.Framebuffer

    def release(self) -> None:
        self.copy_fbo.release()
        self.copy_tex.release()
        self.ping_fbo.release()
        self.ping_tex.release()
        self.pong_fbo.release()
        self.pong_tex.release()


class GlPostProcess:
    """GPU post-processing (bloom, grit, highlight rolloff) on an existing layer FBO texture."""

    def __init__(self, color_format: GlColorFormat = RGBA8) -> None:
        self._color_format = color_format
        self._ctx: moderngl.Context | None = None
        self._quad_buffer: moderngl.Buffer | None = None
        self._quad_vaos: dict[int, moderngl.VertexArray] = {}
        self._blur_prog: moderngl.Program | None = None
        self._copy_prog: moderngl.Program | None = None
        self._composite_prog: moderngl.Program | None = None
        self._grit_prog: moderngl.Program | None = None
        self._bloom_bright_prog: moderngl.Program | None = None
        self._bloom_composite_prog: moderngl.Program | None = None
        self._mirror_prog: moderngl.Program | None = None
        self._colour_prog: moderngl.Program | None = None
        self._layer_colour_prog: moderngl.Program | None = None
        self._bloom_buffers: dict[tuple[int, int], _BloomBuffers] = {}
        self._highlight_rolloff_prog: moderngl.Program | None = None
        self._chroma_boost_prog: moderngl.Program | None = None
        self._colour_blend_prog: moderngl.Program | None = None
        self._cover_blend_prog: moderngl.Program | None = None
        self._tone_downsample_prog: moderngl.Program | None = None
        self._dither_prog: moderngl.Program | None = None
        self._hdr_encode_prog: moderngl.Program | None = None
        self._tone_grid_buffers: dict[tuple[int, int], _ToneGridBuffers] = {}
        self._queued_tone_grid: _ToneGridBuffers | None = None
        self._meter_grids: MeterGridReadback | None = None
        # Wraps each pixel buffer read, so the frame timer can show any wait.
        self.time_readback: Callable[[], AbstractContextManager[None]] = nullcontext
        self._batch_depth = 0
        self._batch_saved: SavedGlState | None = None
        self._buffers: dict[tuple[int, int], _PingPongBuffers] = {}
        self._external_textures: dict[tuple[int, int, int], moderngl.Texture] = {}
        self._dest_fbos: dict[tuple[int, int, int], moderngl.Framebuffer] = {}

    @property
    def color_format(self) -> GlColorFormat:
        return self._color_format

    def set_color_format(self, color_format: GlColorFormat) -> None:
        """Switch ping-pong / external texture dtype; no-op when unchanged."""
        if color_format is self._color_format:
            return
        self._color_format = color_format
        self._release_format_dependent_buffers()

    def release_sized_buffers(self) -> None:
        """Free every buffer sized to a layer or the content.

        Call after the visualiser or preview resolution changes. Buffers for
        the new sizes are rebuilt on the next draw.
        """
        self._release_format_dependent_buffers()
        self._release_tone_grid_buffers()

    def _release_tone_grid_buffers(self) -> None:
        self._queued_tone_grid = None
        for buffers in self._tone_grid_buffers.values():
            buffers.release()
        self._tone_grid_buffers.clear()

    def _release_format_dependent_buffers(self) -> None:
        for bloom in self._bloom_buffers.values():
            bloom.release()
        self._bloom_buffers.clear()
        for fbo in self._dest_fbos.values():
            fbo.release()
        self._dest_fbos.clear()
        for tex in self._external_textures.values():
            tex.release()
        self._external_textures.clear()
        for buffers in self._buffers.values():
            buffers.release()
        self._buffers.clear()

    def init(self) -> None:
        """Attach to the current pygame OpenGL context."""
        self._ctx = moderngl.create_context()
        self._blur_prog = self._ctx.program(
            vertex_shader=_QUAD_VERT,
            fragment_shader=_BLUR_FRAG,
        )
        self._copy_prog = self._ctx.program(
            vertex_shader=_QUAD_VERT,
            fragment_shader=_COPY_FRAG,
        )
        self._composite_prog = self._ctx.program(
            vertex_shader=_QUAD_VERT,
            fragment_shader=_COMPOSITE_FRAG,
        )
        self._grit_prog = self._ctx.program(
            vertex_shader=_QUAD_VERT,
            fragment_shader=_GRIT_FRAG,
        )
        self._bloom_bright_prog = self._ctx.program(
            vertex_shader=_QUAD_VERT,
            fragment_shader=_BLOOM_BRIGHT_FRAG,
        )
        self._bloom_composite_prog = self._ctx.program(
            vertex_shader=_QUAD_VERT,
            fragment_shader=_BLOOM_COMPOSITE_FRAG,
        )
        self._mirror_prog = self._ctx.program(
            vertex_shader=_QUAD_VERT,
            fragment_shader=_MIRROR_FRAG,
        )
        self._colour_prog = self._ctx.program(
            vertex_shader=_QUAD_VERT,
            fragment_shader=_COLOUR_FRAG,
        )
        self._layer_colour_prog = self._ctx.program(
            vertex_shader=_QUAD_VERT,
            fragment_shader=_LAYER_COLOUR_FRAG,
        )
        self._highlight_rolloff_prog = self._ctx.program(
            vertex_shader=_QUAD_VERT,
            fragment_shader=_HIGHLIGHT_ROLLOFF_FRAG,
        )
        self._chroma_boost_prog = self._ctx.program(
            vertex_shader=_QUAD_VERT,
            fragment_shader=_CHROMA_BOOST_FRAG,
        )
        self._colour_blend_prog = self._ctx.program(
            vertex_shader=_QUAD_VERT,
            fragment_shader=_COLOUR_BLEND_FRAG,
        )
        self._cover_blend_prog = self._ctx.program(
            vertex_shader=_QUAD_VERT,
            fragment_shader=_COVER_BLEND_FRAG,
        )
        self._tone_downsample_prog = self._ctx.program(
            vertex_shader=_QUAD_VERT,
            fragment_shader=_TONE_DOWNSAMPLE_FRAG,
        )
        self._dither_prog = self._ctx.program(
            vertex_shader=_QUAD_VERT,
            fragment_shader=_DITHER_FRAG,
        )
        self._hdr_encode_prog = self._ctx.program(
            vertex_shader=_QUAD_VERT,
            fragment_shader=_HDR_ENCODE_FRAG,
        )
        # Binary float32 quad: (x, y, u, v) per vertex covering NDC [-1,1] x [-1,1].
        self._quad_buffer = self._ctx.buffer(
            np.array(
                [
                    -1.0, -1.0, 0.0, 0.0,
                     1.0, -1.0, 1.0, 0.0,
                    -1.0,  1.0, 0.0, 1.0,
                     1.0,  1.0, 1.0, 1.0,
                ],
                dtype=np.float32,
            ).tobytes()
        )

    @contextmanager
    def batch(self) -> Iterator[None]:
        """Save GL state once around a run of consecutive passes.

        Each pass outside a batch saves and restores the shared GL state, about
        16 queries a time. Inside a batch, the first pass saves, later passes
        skip it, and the batch restores once at the end. A batch with no pass
        touches no GL state. Only GlPostProcess passes and GL code that sets
        its own state may run inside one: a pass leaves its framebuffer,
        viewport and blend state behind for the next pass to overwrite.
        """
        if self._batch_depth > 0:
            yield
            return
        self._batch_depth = 1
        try:
            yield
        finally:
            self._batch_depth = 0
            saved = self._batch_saved
            self._batch_saved = None
            if saved is not None:
                restore_gl_state(saved, self._ctx)
                _prepare_fixed_function_gl()

    @contextmanager
    def _gl_pass(self) -> Iterator[None]:
        """Wrap one pass: save and restore GL state, or defer to the batch."""
        if self._batch_depth > 0:
            if self._batch_saved is None:
                self._batch_saved = save_gl_state()
            try:
                yield
            finally:
                if self._ctx is not None:
                    forget_moderngl_framebuffer(self._ctx)
            return
        saved = save_gl_state()
        try:
            yield
        finally:
            restore_gl_state(saved, self._ctx)
            _prepare_fixed_function_gl()

    def _ensure_init(self) -> None:
        if self._ctx is None:
            self.init()

    def _ensure_tone_grid_buffers(
        self, grid_width: int, grid_height: int
    ) -> _ToneGridBuffers:
        self._ensure_init()
        assert self._ctx is not None
        key = (grid_width, grid_height)
        cached = self._tone_grid_buffers.get(key)
        if cached is not None:
            return cached
        tex = self._ctx.texture((grid_width, grid_height), 2, dtype="f4")
        tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        tex.repeat_x = False
        tex.repeat_y = False
        buffers = _ToneGridBuffers(
            tex=tex,
            fbo=self._ctx.framebuffer(color_attachments=[tex]),
            readback=self._ctx.buffer(reserve=grid_width * grid_height * 2 * 4),
            grid_width=grid_width,
            grid_height=grid_height,
        )
        self._tone_grid_buffers[key] = buffers
        return buffers

    def _ensure_buffers(self, width: int, height: int) -> _PingPongBuffers:
        self._ensure_init()
        assert self._ctx is not None
        key = (width, height)
        if key in self._buffers:
            return self._buffers[key]

        def _make_pair() -> tuple[moderngl.Texture, moderngl.Framebuffer]:
            tex = self._ctx.texture(
                key, 4, dtype=self._color_format.moderngl_internal_dtype
            )
            tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
            tex.repeat_x = False
            tex.repeat_y = False
            fbo = self._ctx.framebuffer(color_attachments=[tex])
            return tex, fbo

        copy_tex, copy_fbo = _make_pair()
        ping_tex, ping_fbo = _make_pair()
        pong_tex, pong_fbo = _make_pair()
        buffers = _PingPongBuffers(
            copy_tex=copy_tex,
            copy_fbo=copy_fbo,
            ping_tex=ping_tex,
            ping_fbo=ping_fbo,
            pong_tex=pong_tex,
            pong_fbo=pong_fbo,
        )
        self._buffers[key] = buffers
        return buffers

    def _ensure_bloom_buffers(self, width: int, height: int) -> _BloomBuffers:
        self._ensure_init()
        assert self._ctx is not None
        key = (width, height)
        cached = self._bloom_buffers.get(key)
        if cached is not None:
            return cached

        def _make() -> tuple[moderngl.Texture, moderngl.Framebuffer]:
            tex = self._ctx.texture(
                key, 4, dtype=self._color_format.moderngl_internal_dtype
            )
            tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
            tex.repeat_x = False
            tex.repeat_y = False
            return tex, self._ctx.framebuffer(color_attachments=[tex])

        a_tex, a_fbo = _make()
        b_tex, b_fbo = _make()
        buffers = _BloomBuffers(a_tex=a_tex, a_fbo=a_fbo, b_tex=b_tex, b_fbo=b_fbo)
        self._bloom_buffers[key] = buffers
        return buffers

    def _external_layer_texture(
        self, texture_id: int, width: int, height: int
    ) -> moderngl.Texture:
        self._ensure_init()
        assert self._ctx is not None
        key = (texture_id, width, height)
        cached = self._external_textures.get(key)
        if cached is not None:
            return cached
        tex = self._ctx.external_texture(
            texture_id,
            (width, height),
            4,
            0,
            self._color_format.moderngl_external_dtype,
        )
        tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        tex.repeat_x = False
        tex.repeat_y = False
        self._external_textures[key] = tex
        return tex

    def _dest_fbo_for(self, texture_id: int, width: int, height: int) -> moderngl.Framebuffer:
        self._ensure_init()
        key = (texture_id, width, height)
        cached = self._dest_fbos.get(key)
        if cached is not None:
            return cached
        dest_tex = self._external_layer_texture(texture_id, width, height)
        dest_fbo = self._ctx.framebuffer(color_attachments=[dest_tex])
        self._dest_fbos[key] = dest_fbo
        return dest_fbo

    def _quad_vao_for(self, program: moderngl.Program) -> moderngl.VertexArray:
        assert self._ctx is not None
        assert self._quad_buffer is not None
        key = id(program)
        vao = self._quad_vaos.get(key)
        if vao is None:
            vao = self._ctx.vertex_array(
                program,
                [(self._quad_buffer, "2f 2f", "in_vert", "in_uv")],
            )
            self._quad_vaos[key] = vao
        return vao

    def _draw_quad(
        self,
        program: moderngl.Program,
        fbo: moderngl.Framebuffer,
        *,
        texture: moderngl.Texture,
        extra_uniforms: dict[str, object] | None = None,
        extra_textures: dict[str, moderngl.Texture] | None = None,
        scissor: tuple[int, int, int, int] | None = None,
        over: bool = False,
    ) -> None:
        """Draw *program* over all of *fbo*, or its *scissor*. With *over* its
        alpha hides what is there, and its RGB is added as it is."""
        _ensure_moderngl_draw_state()
        if over:
            glEnable(GL_BLEND)
            glBlendEquation(GL_FUNC_ADD)
            glBlendFunc(GL_ONE, GL_ONE_MINUS_SRC_ALPHA)
        fbo.use()
        if scissor is not None:
            glEnable(GL_SCISSOR_TEST)
            glScissor(*scissor)
        texture.use(0)
        program["image"].value = 0
        if extra_textures:
            for unit, (name, extra) in enumerate(extra_textures.items(), start=1):
                extra.use(unit)
                program[name].value = unit
        if extra_uniforms:
            for name, value in extra_uniforms.items():
                program[name].value = value
        self._quad_vao_for(program).render(moderngl.TRIANGLE_STRIP)
        if scissor is not None:
            glDisable(GL_SCISSOR_TEST)
        if over:
            glDisable(GL_BLEND)

    def queue_tone_grid(
        self,
        texture_id: int,
        width: int,
        height: int,
        *,
        grid_width: int = 32,
        grid_height: int = 18,
    ) -> np.ndarray | None:
        """Queue a tone grid of *texture_id*; return the one queued last call.

        The grid is ``grid_height`` x ``grid_width`` x 2: (luma, HSV
        saturation). One GPU pass downsamples the texture, and the grid is
        copied into a pixel buffer. The next call reads that buffer, always
        exactly one call later, so the visual limiter gives the same result on
        every machine; if the GPU has not finished, the read waits for it.
        Returns None when nothing was queued (the first call, after
        `drop_queued_tone_grid`, or after the buffers were freed).
        """
        if texture_id == 0 or width <= 0 or height <= 0:
            self.drop_queued_tone_grid()
            return None

        self._ensure_init()
        previous = self._take_queued_tone_grid()
        with self._gl_pass():
            buffers = self._ensure_tone_grid_buffers(grid_width, grid_height)
            self._draw_tone_grid(buffers.fbo, texture_id, width, height)
            buffers.fbo.read_into(
                buffers.readback, components=2, alignment=1, dtype="f4"
            )
        self._queued_tone_grid = buffers
        return previous

    def drop_queued_tone_grid(self) -> None:
        """Forget the queued grid, so the next `queue_tone_grid` returns None."""
        self._queued_tone_grid = None

    def _take_queued_tone_grid(self) -> np.ndarray | None:
        queued = self._queued_tone_grid
        self._queued_tone_grid = None
        if queued is None:
            return None
        with self.time_readback():
            raw = queued.readback.read()
        grid = np.frombuffer(raw, dtype=np.float32)
        return grid.reshape(queued.grid_height, queued.grid_width, 2).copy()

    def queue_meter_grids(
        self, sources: Sequence[MeterGridSource]
    ) -> dict[str, np.ndarray] | None:
        """Queue a tone grid of every source; return the newest finished set.

        For display only: the CPU never waits, so how late a set lands, and
        whether a call returns one, depends on the GPU. A set is the grids of
        one earlier call by source key, each as `queue_tone_grid` returns.
        None means nothing new has finished. While the GPU is too far behind,
        calls queue nothing.
        """
        self._ensure_init()
        assert self._ctx is not None
        if self._meter_grids is None:
            self._meter_grids = MeterGridReadback(self._ctx)
        readback = self._meter_grids
        with self.time_readback():
            finished = readback.take_finished()
        placed = readback.place(sources)
        if not placed or not readback.has_room:
            return finished
        with self._gl_pass():
            fbo = readback.target(placed)
            for source, viewport in placed:
                fbo.viewport = viewport
                self._draw_tone_grid(
                    fbo, source.texture_id, source.width, source.height
                )
            readback.submit(placed)
        return finished

    def drop_meter_grids(self) -> None:
        """Forget every meter grid in flight."""
        if self._meter_grids is not None:
            self._meter_grids.drop()

    def _draw_tone_grid(
        self, fbo: moderngl.Framebuffer, texture_id: int, width: int, height: int
    ) -> None:
        """Sample *texture_id* once per cell of *fbo*'s viewport."""
        assert self._tone_downsample_prog is not None
        self._draw_quad(
            self._tone_downsample_prog,
            fbo,
            texture=self._external_layer_texture(texture_id, width, height),
            extra_uniforms={"hdr": self._color_format is RGBA16F},
        )

    def apply_bloom(
        self,
        texture_id: int,
        width: int,
        height: int,
        strength: float,
        *,
        blur_radius: float = BLOOM_BLUR_RADIUS,
        intensity_scale: float = BLOOM_INTENSITY_SCALE,
    ) -> int:
        """Bloom *texture_id* in-place; returns the (unchanged) texture id."""
        if strength <= 0.0 or texture_id == 0:
            return texture_id

        self._ensure_init()
        assert self._ctx is not None
        assert self._blur_prog is not None
        assert self._copy_prog is not None
        assert self._composite_prog is not None

        with self._gl_pass():
            src = self._external_layer_texture(texture_id, width, height)

            buffers = self._ensure_buffers(width, height)
            texel = (1.0 / float(width), 1.0 / float(height))
            radius = blur_radius

            self._draw_quad(
                self._copy_prog,
                buffers.copy_fbo,
                texture=src,
            )
            self._draw_quad(
                self._blur_prog,
                buffers.ping_fbo,
                texture=buffers.copy_tex,
                extra_uniforms={
                    "direction": (1.0, 0.0),
                    "texel_size": texel,
                    "radius": radius,
                },
            )
            self._draw_quad(
                self._blur_prog,
                buffers.pong_fbo,
                texture=buffers.ping_tex,
                extra_uniforms={
                    "direction": (0.0, 1.0),
                    "texel_size": texel,
                    "radius": radius,
                },
            )

            dest_fbo = self._dest_fbo_for(texture_id, width, height)
            dest_fbo.use()
            buffers.copy_tex.use(0)
            buffers.pong_tex.use(1)
            self._composite_prog["original"].value = 0
            self._composite_prog["blurred"].value = 1
            self._composite_prog["strength"].value = strength * intensity_scale
            self._composite_prog["hdr"].value = self._color_format is RGBA16F
            self._quad_vao_for(self._composite_prog).render(moderngl.TRIANGLE_STRIP)

        return texture_id

    def apply_post_fx_bloom(
        self,
        texture_id: int,
        width: int,
        height: int,
        *,
        threshold: float,
        radius_px: float,
        strength: float,
        blend: int,
    ) -> None:
        """Post-FX bloom on the finished frame, in place.

        *threshold* (0-1 luma) picks what glows, *radius_px* is the glow's
        reach in full-frame pixels, *strength* scales the glow, and *blend*
        is 0 for screen, 1 for add.
        """
        if strength <= 0.0 or texture_id == 0 or width <= 0 or height <= 0:
            return

        self._ensure_init()
        assert self._copy_prog is not None
        assert self._blur_prog is not None
        assert self._bloom_bright_prog is not None
        assert self._bloom_composite_prog is not None

        factor = bloom_downsample(radius_px)
        small_w = max(1, width // factor)
        small_h = max(1, height // factor)
        small_texel = (1.0 / small_w, 1.0 / small_h)
        sigma = radius_px / factor

        with self._gl_pass():
            src = self._external_layer_texture(texture_id, width, height)
            full = self._ensure_buffers(width, height)
            bloom = self._ensure_bloom_buffers(small_w, small_h)

            # Keep the frame: the last pass samples it and writes back into it.
            self._draw_quad(self._copy_prog, full.copy_fbo, texture=src)
            self._draw_quad(
                self._bloom_bright_prog,
                bloom.a_fbo,
                texture=full.copy_tex,
                extra_uniforms={
                    "src_texel": (1.0 / width, 1.0 / height),
                    "tap_offset": factor / 4.0,
                    "threshold": threshold,
                    "knee": BLOOM_KNEE,
                },
            )
            self._draw_quad(
                self._blur_prog,
                bloom.b_fbo,
                texture=bloom.a_tex,
                extra_uniforms={
                    "direction": (1.0, 0.0),
                    "texel_size": small_texel,
                    "radius": sigma,
                },
            )
            self._draw_quad(
                self._blur_prog,
                bloom.a_fbo,
                texture=bloom.b_tex,
                extra_uniforms={
                    "direction": (0.0, 1.0),
                    "texel_size": small_texel,
                    "radius": sigma,
                },
            )
            dest_fbo = self._dest_fbo_for(texture_id, width, height)
            self._draw_quad(
                self._bloom_composite_prog,
                dest_fbo,
                texture=full.copy_tex,
                extra_uniforms={
                    "strength": strength,
                    "blend": blend,
                    "hdr": self._color_format is RGBA16F,
                },
                extra_textures={"glow": bloom.a_tex},
            )

    def apply_post_fx_mirror(
        self,
        texture_id: int,
        width: int,
        height: int,
        *,
        mode: int,
        flip: bool,
        segments: int,
        angle_rad: float,
        zoom: float,
    ) -> None:
        """Post-FX mirror on the finished frame, in place.

        *mode* is 0 left/right, 1 top/bottom, 2 both, 3 kaleidoscope.
        *flip* keeps the right / bottom side instead. The kaleidoscope uses
        *segments* wedges, turned by *angle_rad*, looking *zoom* times closer.
        """
        if texture_id == 0 or width <= 0 or height <= 0:
            return

        self._ensure_init()
        assert self._copy_prog is not None
        assert self._mirror_prog is not None

        with self._gl_pass():
            src = self._external_layer_texture(texture_id, width, height)
            full = self._ensure_buffers(width, height)
            # Keep the frame: the mirror samples it and writes back into it.
            self._draw_quad(self._copy_prog, full.copy_fbo, texture=src)
            dest_fbo = self._dest_fbo_for(texture_id, width, height)
            self._draw_quad(
                self._mirror_prog,
                dest_fbo,
                texture=full.copy_tex,
                extra_uniforms={
                    "mode": mode,
                    "flip": flip,
                    "segments": max(1, segments),
                    "angle": angle_rad,
                    "zoom": max(zoom, 1e-3),
                    "aspect": width / height,
                },
            )

    def apply_post_fx_colour(
        self,
        texture_id: int,
        width: int,
        height: int,
        *,
        white_balance: tuple[float, float, float],
        lift: float,
        gamma_exp: float,
        gain: float,
        exposure: float,
        contrast: float,
        hue_rad: float,
        saturation: float,
    ) -> None:
        """Post-FX colour grade on the finished frame, in place.

        *white_balance* scales each channel, *lift* raises the blacks toward
        white, *gamma_exp* is the midtone power, *gain* and *exposure* scale
        the picture, *contrast* scales it about mid grey, *hue_rad* turns it
        about the grey axis, and *saturation* scales it away from its luma.
        """
        if texture_id == 0 or width <= 0 or height <= 0:
            return

        self._ensure_init()
        assert self._copy_prog is not None
        assert self._colour_prog is not None

        with self._gl_pass():
            src = self._external_layer_texture(texture_id, width, height)
            full = self._ensure_buffers(width, height)
            # Keep the frame: the grade samples it and writes back into it.
            self._draw_quad(self._copy_prog, full.copy_fbo, texture=src)
            dest_fbo = self._dest_fbo_for(texture_id, width, height)
            self._draw_quad(
                self._colour_prog,
                dest_fbo,
                texture=full.copy_tex,
                extra_uniforms={
                    "white_balance": white_balance,
                    "lift": lift,
                    "gamma_exp": gamma_exp,
                    "gain": gain,
                    "exposure": exposure,
                    "contrast": contrast,
                    "hue": hue_rad,
                    "saturation": saturation,
                    "hdr": self._color_format is RGBA16F,
                },
            )

    def apply_layer_colour(
        self,
        texture_id: int,
        width: int,
        height: int,
        colour: LayerColour,
        *,
        source_texture_id: int,
    ) -> None:
        """Write *source_texture_id* into *texture_id* in the layer's *colour*.

        The two must differ and share a size.
        """
        if texture_id == 0 or source_texture_id == 0:
            return

        self._ensure_init()
        assert self._layer_colour_prog is not None

        tint = colour.tint
        with self._gl_pass():
            src = self._external_layer_texture(source_texture_id, width, height)
            self._draw_quad(
                self._layer_colour_prog,
                self._dest_fbo_for(texture_id, width, height),
                texture=src,
                extra_uniforms={
                    "hue": math.radians(colour.hue_deg),
                    "saturation": colour.saturation_pct / 100.0,
                    "tint": tuple(c / 255.0 for c in tint or (0, 0, 0)),
                    "tint_mix": 0.0 if tint is None else colour.tint_amount_pct / 100.0,
                    "hdr": self._color_format is RGBA16F,
                },
            )

    def apply_grit(
        self,
        texture_id: int,
        width: int,
        height: int,
        grit_strength: float,
        aberration_px: float,
    ) -> int:
        """Film grain + chromatic aberration in-place; returns texture id."""
        if (grit_strength <= 0.0 and aberration_px <= 0.0) or texture_id == 0:
            return texture_id

        self._ensure_init()
        assert self._ctx is not None
        assert self._grit_prog is not None

        with self._gl_pass():
            src = self._external_layer_texture(texture_id, width, height)
            buffers = self._ensure_buffers(width, height)
            self._draw_quad(
                self._copy_prog,
                buffers.copy_fbo,
                texture=src,
            )
            dest_fbo = self._dest_fbo_for(texture_id, width, height)
            self._draw_quad(
                self._grit_prog,
                dest_fbo,
                texture=buffers.copy_tex,
                extra_uniforms={
                    "grit_strength": grit_strength,
                    "aberration_px": aberration_px,
                    "resolution": (float(width), float(height)),
                    "hdr": self._color_format is RGBA16F,
                },
            )

        return texture_id

    def copy_texture(
        self,
        source_texture_id: int,
        dest_texture_id: int,
        width: int,
        height: int,
    ) -> None:
        """Copy *source_texture_id* into *dest_texture_id* (same dimensions)."""
        if source_texture_id == 0 or dest_texture_id == 0:
            return

        self._ensure_init()
        assert self._ctx is not None
        assert self._copy_prog is not None

        with self._gl_pass():
            src = self._external_layer_texture(source_texture_id, width, height)
            dest_fbo = self._dest_fbo_for(dest_texture_id, width, height)
            self._draw_quad(self._copy_prog, dest_fbo, texture=src)

    def apply_highlight_rolloff(
        self,
        texture_id: int,
        width: int,
        height: int,
        threshold: float,
        ceiling: float,
        strength: float,
        softness: float,
        mode: int,
        *,
        source_texture_id: int | None = None,
        white: float = 1.0,
    ) -> int:
        """Compress highlights in-place via GPU shader; returns texture id.

        Lightness comes down in Oklab with hue and chroma kept, and chroma
        gives way only where the colour would leave the display's gamut.
        *white* scales the curve: threshold and ceiling are fractions of it.
        """
        if strength <= 0.0 or texture_id == 0:
            return texture_id

        self._ensure_init()
        assert self._ctx is not None
        assert self._copy_prog is not None
        assert self._highlight_rolloff_prog is not None

        with self._gl_pass():
            sample_id = texture_id if source_texture_id is None else source_texture_id
            src = self._external_layer_texture(sample_id, width, height)
            buffers = self._ensure_buffers(width, height)

            # Copy source to internal buffer (avoids sampling+writing same texture).
            self._draw_quad(self._copy_prog, buffers.copy_fbo, texture=src)

            # Apply highlight rolloff from buffer back to the dest texture.
            dest_fbo = self._dest_fbo_for(texture_id, width, height)
            self._draw_quad(
                self._highlight_rolloff_prog,
                dest_fbo,
                texture=buffers.copy_tex,
                extra_uniforms={
                    "threshold": threshold,
                    "ceiling": ceiling,
                    "strength": strength,
                    "softness": softness,
                    "mode": mode,
                    "hdr": self._color_format is RGBA16F,
                    "white": white,
                },
            )

        return texture_id

    def apply_chroma_boost(
        self,
        texture_id: int,
        width: int,
        height: int,
        amount_pct: int,
        variant: int,
        *,
        source_texture_id: int | None = None,
    ) -> int:
        """Boost chroma in-place via GPU shader; returns texture id."""
        if amount_pct <= 0 or texture_id == 0:
            return texture_id

        self._ensure_init()
        assert self._ctx is not None
        assert self._copy_prog is not None
        assert self._chroma_boost_prog is not None

        with self._gl_pass():
            sample_id = texture_id if source_texture_id is None else source_texture_id
            src = self._external_layer_texture(sample_id, width, height)
            buffers = self._ensure_buffers(width, height)

            self._draw_quad(self._copy_prog, buffers.copy_fbo, texture=src)

            dest_fbo = self._dest_fbo_for(texture_id, width, height)
            self._draw_quad(
                self._chroma_boost_prog,
                dest_fbo,
                texture=buffers.copy_tex,
                extra_uniforms={
                    "amount": amount_pct / 100.0,
                    "variant": variant,
                    "hdr": self._color_format is RGBA16F,
                },
            )

        return texture_id

    def apply_output_dither(
        self, texture_id: int, width: int, height: int, *, bits: int = 8
    ) -> int:
        """Dither a 16-bit frame in place ahead of its *bits* per channel output.

        8 for the window, stills, and SDR (H.264) renders; 10 for the 10-bit
        render formats. A no-op on 8-bit buffers, which are already quantised.
        """
        if texture_id == 0 or self._color_format is not RGBA16F:
            return texture_id

        self._ensure_init()
        assert self._copy_prog is not None
        assert self._dither_prog is not None

        with self._gl_pass():
            src = self._external_layer_texture(texture_id, width, height)
            buffers = self._ensure_buffers(width, height)
            self._draw_quad(self._copy_prog, buffers.copy_fbo, texture=src)
            dest_fbo = self._dest_fbo_for(texture_id, width, height)
            self._draw_quad(
                self._dither_prog,
                dest_fbo,
                texture=buffers.copy_tex,
                extra_uniforms={
                    "resolution": (float(width), float(height)),
                    "step_size": output_dither_step(bits),
                },
            )

        return texture_id

    def apply_hdr_encode(
        self, texture_id: int, width: int, height: int, output: OutputEncoding
    ) -> int:
        """Encode the finished frame in place as BT.2020 PQ or HLG code values.

        Display values become light (gamma 2.2), SDR white lands at
        ``output.sdr_white_nits``, light is clamped at ``output.peak_nits``,
        and the BT.709 primaries move into BT.2020. The result is 0..1 code
        values for the 16-bit readback. Offline HDR renders only; a no-op for
        an SDR *output*.
        """
        if texture_id == 0 or not output.hdr:
            return texture_id

        self._ensure_init()
        assert self._copy_prog is not None
        assert self._hdr_encode_prog is not None

        with self._gl_pass():
            src = self._external_layer_texture(texture_id, width, height)
            buffers = self._ensure_buffers(width, height)
            self._draw_quad(self._copy_prog, buffers.copy_fbo, texture=src)
            dest_fbo = self._dest_fbo_for(texture_id, width, height)
            self._draw_quad(
                self._hdr_encode_prog,
                dest_fbo,
                texture=buffers.copy_tex,
                extra_uniforms={
                    "sdr_white": float(output.sdr_white_nits),
                    "peak": float(output.peak_nits),
                    "transfer": 0 if output.transfer == "pq" else 1,
                    "hlg_gamma": output.hlg_system_gamma,
                },
            )

        return texture_id

    def apply_shader_blend(
        self,
        mode: BlendMode,
        content_texture_id: int,
        width: int,
        height: int,
        layer_texture_id: int,
        layer_width: int,
        layer_height: int,
        *,
        rgb_scale: tuple[float, float, float],
        box: PixelBox | None = None,
        edge_softness_px: float = 0.0,
    ) -> None:
        """Draw one layer onto the content, in place, in a shader blend *mode*.

        ``colour`` works in Oklab. Luminance screens, so overlaps glow about as
        screen does; hue and chroma come mostly from the stronger, more
        colourful layer. ``cover`` hides what is behind the layer's bright
        parts and lets it show through the dark ones.

        *rgb_scale* is the layer's tint times its opacity. The layer texture
        may be smaller than the content; it is stretched over *box*, or over
        the whole content without one, as the fixed-function stack draw does.
        Pixels outside *box* are left alone. The layer fades out
        over *edge_softness_px* at the edges of its box.
        """
        if content_texture_id == 0 or layer_texture_id == 0:
            return
        if box is None:
            box = PixelBox(0, 0, width, height)
        # GL counts rows from the bottom.
        box_bottom = height - box.y - box.height
        left = max(0, box.x)
        bottom = max(0, box_bottom)
        scissor = (
            left,
            bottom,
            min(width, box.x + box.width) - left,
            min(height, box_bottom + box.height) - bottom,
        )
        if scissor[2] <= 0 or scissor[3] <= 0:
            return

        self._ensure_init()
        assert self._ctx is not None
        assert self._copy_prog is not None
        assert self._colour_blend_prog is not None
        assert self._cover_blend_prog is not None

        layer_uniforms = {
            "rgb_scale": rgb_scale,
            "box": (
                box.x / width,
                box_bottom / height,
                box.width / width,
                box.height / height,
            ),
            "box_px": (box.width, box.height),
            "edge_softness_px": edge_softness_px,
        }
        with self._gl_pass():
            layer = self._external_layer_texture(
                layer_texture_id, layer_width, layer_height
            )
            dest_fbo = self._dest_fbo_for(content_texture_id, width, height)
            if mode == "cover":
                self._draw_quad(
                    self._cover_blend_prog,
                    dest_fbo,
                    texture=layer,
                    extra_uniforms=layer_uniforms,
                    scissor=scissor,
                    over=True,
                )
                return

            content = self._external_layer_texture(content_texture_id, width, height)
            buffers = self._ensure_buffers(width, height)

            # Copy the content out first: the pass writes back into it.
            self._draw_quad(
                self._copy_prog, buffers.copy_fbo, texture=content, scissor=scissor
            )
            self._draw_quad(
                self._colour_blend_prog,
                dest_fbo,
                texture=buffers.copy_tex,
                extra_uniforms={
                    **layer_uniforms,
                    "hdr": self._color_format is RGBA16F,
                },
                extra_textures={"layer": layer},
                scissor=scissor,
            )

    def destroy(self) -> None:
        self._release_tone_grid_buffers()
        if self._meter_grids is not None:
            self._meter_grids.release()
            self._meter_grids = None
        self._release_format_dependent_buffers()
        for vao in self._quad_vaos.values():
            vao.release()
        self._quad_vaos.clear()
        if self._quad_buffer is not None:
            self._quad_buffer.release()
            self._quad_buffer = None
        if self._ctx is not None:
            self._ctx.release()
            self._ctx = None
        self._blur_prog = None
        self._copy_prog = None
        self._composite_prog = None
        self._grit_prog = None
        self._bloom_bright_prog = None
        self._bloom_composite_prog = None
        self._mirror_prog = None
        self._colour_prog = None
        self._layer_colour_prog = None
        self._highlight_rolloff_prog = None
        self._chroma_boost_prog = None
        self._colour_blend_prog = None
        self._cover_blend_prog = None
        self._tone_downsample_prog = None
        self._dither_prog = None
        self._hdr_encode_prog = None
