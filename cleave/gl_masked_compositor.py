"""Shader-based masked layer composite via moderngl (hard and feathered).

Implements ``LayerCompositor``. ``composite`` takes layers in z-order
(first = topmost) and uses those indices as mask channels (no reverse).

Compose/compositor contract: ``LayerFramePipeline`` issues an explicit
``MaskTransition`` when the active slot set changes. This compositor applies
that command; it does not infer wipes from slot diffs. Recast
(``SlotCue.recast``) is a preset switch on a continuing slot, not a wipe.
Overlap duration is a compose concern (transition_duration plus one beat).
Departing morph slots stay live (PCM/render) until interval width or
weight-field mass is 0.

Hard path (feather 0%): one winner per pixel against a cleared black
background. Per-layer blend modes, hue, and flash are not applied; the
winning colour is scaled by opacity only.

Soft path (feather above 0%): one pass per layer. Spatial weights modulate
opacity, then the layer's GL blend mode, hue tint, and flash (same contract
as ``GlCompositor.draw_layer``).

Under the split layout, layer blend mode and layer opacity do not apply.
The frame path forces identity blend (``screen``) and treats each layer's
base opacity as 100% before effect pulse, timeline level, and limiter gain.
"""

from __future__ import annotations

from dataclasses import dataclass

import moderngl
import numpy as np
from cleave.config_schema.layers import MAX_LAYER_COUNT
from cleave.config_schema.render import SPLIT_DENSITY_MAX
from cleave.gl_color_format import RGBA8, GlColorFormat, require_supported_color_format
from cleave.gl_compositor import LayerFbo
from cleave.gl_state import restore_gl_state, save_gl_state
from cleave.layer_blend import (
    LAYER_FLASH_MIN_ALPHA,
    LAYER_FLASH_RGB,
    apply_flash_blend,
    apply_layer_blend_mode,
)
from cleave.layer_composite import LayerCompositeRequest
from cleave.split_transition import (
    MaskTransition,
    SplitTransitionTracker,
    uses_hard_layout_morph,
)
from cleave.split_mask import (
    HardLayout1D,
    SplitMaskParams,
    checker_grid_dims,
    generate_hard_mask,
    generate_soft_weight_fields,
    hard_layout_1d,
    lerp_hard_layout_1d,
    one_hot_weight_fields,
    split_feather_half_width,
    split_plasma_power,
    rasterize_hard_layout_1d,
    u8_weights_from_fields,
    upload_mask_r8_texture,
)
from OpenGL.GL import (
    GL_BLEND,
    GL_COLOR_ATTACHMENT0,
    GL_COLOR_BUFFER_BIT,
    GL_DEPTH_TEST,
    GL_DRAW_FRAMEBUFFER,
    GL_FRAMEBUFFER,
    GL_LINEAR,
    GL_READ_FRAMEBUFFER,
    GL_SCISSOR_TEST,
    GL_TEXTURE0,
    GL_TEXTURE_2D,
    glActiveTexture,
    glBindFramebuffer,
    glBlitFramebuffer,
    glClear,
    glClearColor,
    glColorMask,
    glDeleteFramebuffers,
    glDeleteTextures,
    glDisable,
    glEnable,
    glFramebufferTextureLayer,
    glGenFramebuffers,
    glReadBuffer,
    glUseProgram,
    glViewport,
)

try:
    from OpenGL.GL import glBindVertexArray
except ImportError:  # pragma: no cover - PyOpenGL without VAO entry points
    glBindVertexArray = None  # type: ignore[misc, assignment]

# Transition weight fields are generated at 1/N of content resolution to avoid
# a stutter on the first frame.  GPU LINEAR filtering upscales transparently.
_TRANSITION_GEN_DIVISOR: int = 4

# Region shares only need each layer's mean weight, so the fields behind them
# are generated at 1/N of content resolution.
_SHARE_GEN_DIVISOR: int = 8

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

# Mask generators sample gl_FragCoord only. A dedicated VS keeps in_uv out of the
# linked program so NVIDIA cannot strip it and Mesa cannot keep an unused UV
# slot. Shared quad buffer is still (x, y, u, v); VAO skips UV with 2x4.
_POSITION_VERT = """
#version 330
in vec2 in_vert;
void main() {
    gl_Position = vec4(in_vert, 0.0, 1.0);
}
"""

# Shared interleaved quad: two float32 positions, then two skipped UV floats.
# ModernGL 5.12: ``2x4`` is two 4-byte pads (8 bytes), not ``2x2``.
_QUAD_UV_VAO = "2f 2f"
_QUAD_POS_VAO = "2f 2x4"

_MASKED_FRAG = """
#version 330
uniform sampler2DArray layers;
uniform sampler2D mask;
uniform int layer_count;
uniform float opacities[8];
in vec2 uv;
out vec4 fragColor;

void main() {
    float r = texture(mask, uv).r;
    int idx = int(r * 255.0 + 0.5);
    idx = clamp(idx, 0, max(layer_count - 1, 0));
    vec4 color = texture(layers, vec3(uv, float(idx)));
    float opacity = opacities[idx];
    // Feather 0% vs cleared black: blend modes are identity; scale by opacity.
    fragColor = vec4(color.rgb * opacity, 1.0);
}
"""

_SOFT_FRAG = """
#version 330
uniform sampler2D layer_tex;
uniform sampler2DArray weight_array;
uniform int layer_index;
uniform float layer_opacity;
uniform vec3 hue_rgb;
uniform float hue_mix;
uniform int flash_only;
uniform vec3 flash_rgb;
uniform float flash_alpha;
in vec2 uv;
out vec4 fragColor;

void main() {
    vec4 color = texture(layer_tex, uv);
    float w = texture(weight_array, vec3(uv, float(layer_index))).r;
    if (flash_only != 0) {
        fragColor = vec4(flash_rgb, flash_alpha * w);
        return;
    }
    vec3 tint = mix(vec3(1.0), hue_rgb, hue_mix);
    vec3 tinted = color.rgb * tint;
    float op = layer_opacity * w;
    fragColor = vec4(tinted * op, op);
}
"""

_PLASMA_GEN_COMMON = """
#version 330

uniform vec2 resolution;
uniform float density;
uniform int seed;
uniform int layer_count;

uint hash_u32(ivec2 p, int hash_seed) {
    uint n = uint(p.x) * 374761393u + uint(p.y) * 668265263u
        + uint(hash_seed) * 1274126177u;
    n = (n ^ (n >> 13u)) * 1274126177u;
    return n;
}

float lattice_value(ivec2 p, int hash_seed) {
    return float(hash_u32(p, hash_seed)) / 4294967295.0;
}

float value_noise(vec2 coords, int hash_seed) {
    ivec2 i0 = ivec2(floor(coords));
    ivec2 i1 = i0 + ivec2(1, 0);
    ivec2 i2 = i0 + ivec2(0, 1);
    ivec2 i3 = i0 + ivec2(1, 1);
    vec2 f = coords - vec2(i0);
    vec2 u = f * f * (vec2(3.0) - vec2(2.0) * f);
    float v00 = lattice_value(i0, hash_seed);
    float v10 = lattice_value(i1, hash_seed);
    float v01 = lattice_value(i2, hash_seed);
    float v11 = lattice_value(i3, hash_seed);
    float v0 = mix(v00, v10, u.x);
    float v1 = mix(v01, v11, u.x);
    return mix(v0, v1, u.y);
}

float plasma_frequency() {
    return max(0.25, 2.0 * density);
}

vec2 plasma_coords() {
    return (gl_FragCoord.xy + vec2(0.5)) / resolution * plasma_frequency();
}

float plasma_field(int layer_index) {
    float frequency = plasma_frequency();
    vec2 coords = (gl_FragCoord.xy + vec2(0.5)) / resolution * frequency;
    int layer_seed = seed + layer_index * 97331;
    float field = value_noise(coords, layer_seed);
    if (layer_index > 0) {
        int blend_seed = seed + layer_index * 224682 + 17;
        vec2 blend_coords = (gl_FragCoord.xy + vec2(0.5)) / resolution
            * frequency * (1.0 + 0.17 * float(layer_index));
        field = 0.65 * field + 0.35 * value_noise(blend_coords, blend_seed);
    }
    return field;
}
"""

_PLASMA_HARD_FRAG = (
    _PLASMA_GEN_COMMON
    + """
uniform int invert;
uniform int active_flags[8];
out vec4 fragColor;

void main() {
    float best = -1.0;
    int best_i = 0;
    bool any_active = false;
    for (int i = 0; i < 8; i++) {
        if (i >= layer_count) {
            break;
        }
        if (active_flags[i] == 0) {
            continue;
        }
        float f = plasma_field(i);
        if (f > best || !any_active) {
            best = f;
            best_i = i;
            any_active = true;
        }
    }
    if (!any_active) {
        fragColor = vec4(0.0, 0.0, 0.0, 1.0);
        return;
    }
    if (invert != 0) {
        best_i = layer_count - 1 - best_i;
    }
    fragColor = vec4(float(best_i) / 255.0, 0.0, 0.0, 1.0);
}
"""
)

_PLASMA_SOFT_FRAG = (
    _PLASMA_GEN_COMMON
    + """
uniform int invert;
uniform int output_layer;
uniform int active_flags[8];
uniform float feather_power;
out vec4 fragColor;

void main() {
    int src_layer = output_layer;
    if (invert != 0) {
        src_layer = layer_count - 1 - output_layer;
    }
    if (active_flags[src_layer] == 0) {
        fragColor = vec4(0.0, 0.0, 0.0, 1.0);
        return;
    }
    float fields[8];
    float total = 0.0;
    int active_count = 0;
    for (int i = 0; i < 8; i++) {
        if (i >= layer_count || active_flags[i] == 0) {
            fields[i] = 0.0;
            continue;
        }
        float f = plasma_field(i);
        if (feather_power != 1.0) {
            f = pow(max(f, 0.0), feather_power);
        }
        fields[i] = f;
        total += fields[i];
        active_count++;
    }
    float inv_n = 1.0 / max(float(active_count), 1.0);
    float w = total > 0.0 ? fields[src_layer] / total : inv_n;
    float scaled = w * 255.0;
    int u8 = int(floor(scaled + 0.5));
    u8 = clamp(u8, 0, 255);
    fragColor = vec4(float(u8) / 255.0, 0.0, 0.0, 1.0);
}
"""
)


_MAX_LAYOUT_INTERVALS = MAX_LAYER_COUNT * int(SPLIT_DENSITY_MAX)

_SOFT_TRANSITION_FRAG = """
#version 330
uniform sampler2D layer_tex;
uniform sampler2DArray old_weight_array;
uniform sampler2DArray new_weight_array;
uniform int layer_index;
uniform float layer_opacity;
uniform float transition_t;
uniform vec3 hue_rgb;
uniform float hue_mix;
uniform int flash_only;
uniform vec3 flash_rgb;
uniform float flash_alpha;
in vec2 uv;
out vec4 fragColor;

void main() {
    vec4 color = texture(layer_tex, uv);
    float w_old = texture(old_weight_array, vec3(uv, float(layer_index))).r;
    float w_new = texture(new_weight_array, vec3(uv, float(layer_index))).r;
    float w = mix(w_old, w_new, transition_t);
    if (flash_only != 0) {
        fragColor = vec4(flash_rgb, flash_alpha * w);
        return;
    }
    vec3 tint = mix(vec3(1.0), hue_rgb, hue_mix);
    vec3 tinted = color.rgb * tint;
    float op = layer_opacity * w;
    fragColor = vec4(tinted * op, op);
}
"""


_LAYOUT_COMMON = """
#version 330
const int MAX_INTERVALS = %(max_intervals)d;
uniform vec2 resolution;
uniform float cuts[%(cuts)d];
uniform int layers[%(max_intervals)d];
uniform int interval_count;
uniform float feather_half;
uniform float rotation;
uniform int is_radial;
uniform int is_bars;

float layout_coord() {
    if (is_radial != 0) {
        vec2 p = gl_FragCoord.xy - 0.5 * resolution;
        float angle = atan(p.y, p.x);
        return mod((angle + 3.141592653589793 + rotation) * 0.15915494309189535, 1.0);
    }
    if (is_bars != 0) {
        return gl_FragCoord.y / resolution.y;
    }
    return gl_FragCoord.x / resolution.x;
}

int layout_winner(float coord) {
    int winner = 0;
    for (int i = 0; i < interval_count; i++) {
        if (cuts[i] <= coord) {
            winner = layers[i];
        }
    }
    return winner;
}

float layout_weight(int index) {
    float coord = layout_coord();
    float mine = 0.0;
    float total = 0.0;
    for (int i = 0; i < interval_count; i++) {
        float left = cuts[i];
        float w = cuts[i + 1] - left;
        if (w <= 0.0) {
            continue;
        }
        float center = left + 0.5 * w;
        float delta = abs(coord - center);
        if (is_radial != 0) {
            delta = min(delta, 1.0 - delta);
        }
        float tent = max(0.0, 1.0 - delta / (w * feather_half));
        total += tent;
        if (layers[i] == index) {
            mine += tent;
        }
    }
    if (total > 0.0) {
        return mine / total;
    }
    return layout_winner(coord) == index ? 1.0 : 0.0;
}
""" % {
    "max_intervals": _MAX_LAYOUT_INTERVALS,
    "cuts": _MAX_LAYOUT_INTERVALS + 1,
}

_LAYOUT_SOFT_FRAG = (
    _LAYOUT_COMMON
    + """
uniform sampler2D layer_tex;
uniform int layer_index;
uniform float layer_opacity;
uniform vec3 hue_rgb;
uniform float hue_mix;
uniform int flash_only;
uniform vec3 flash_rgb;
uniform float flash_alpha;
in vec2 uv;
out vec4 fragColor;

void main() {
    vec4 color = texture(layer_tex, uv);
    float weight = layout_weight(layer_index);
    if (flash_only != 0) {
        fragColor = vec4(flash_rgb, flash_alpha * weight);
        return;
    }
    vec3 tint = mix(vec3(1.0), hue_rgb, hue_mix);
    vec3 tinted = color.rgb * tint;
    float op = layer_opacity * weight;
    fragColor = vec4(tinted * op, op);
}
"""
)

# Strips, bars, and radial mask: one layer's weight, or the winning layer index.
_LAYOUT_MASK_FRAG = (
    _LAYOUT_COMMON
    + """
uniform int hard;
uniform int output_layer;
out vec4 fragColor;

void main() {
    float value = hard != 0
        ? float(layout_winner(layout_coord())) / 255.0
        : layout_weight(output_layer);
    fragColor = vec4(value, 0.0, 0.0, 1.0);
}
"""
)

# Tents reach at most one tile from their centre, so only the 3x3 tiles around
# a pixel can weigh on it.
_CHECKER_WEIGHT_FRAG = """
#version 330
uniform vec2 resolution;
uniform ivec2 grid;
uniform int active_count;
uniform int active_layers[8];
uniform int output_layer;
uniform float feather_half;
out vec4 fragColor;

int tile_layer(ivec2 tile) {
    return active_layers[(tile.x + tile.y) % active_count];
}

void main() {
    vec2 p = gl_FragCoord.xy / resolution * vec2(grid);
    ivec2 cell = min(ivec2(p), grid - 1);
    float mine = 0.0;
    float total = 0.0;
    for (int dy = -1; dy <= 1; dy++) {
        for (int dx = -1; dx <= 1; dx++) {
            ivec2 tile = cell + ivec2(dx, dy);
            if (any(lessThan(tile, ivec2(0)))
                || any(greaterThanEqual(tile, grid))) {
                continue;
            }
            vec2 delta = abs(p - (vec2(tile) + 0.5));
            float tent = max(0.0, 1.0 - max(delta.x, delta.y) / feather_half);
            total += tent;
            if (tile_layer(tile) == output_layer) {
                mine += tent;
            }
        }
    }
    float weight = total > 0.0 ? mine / total
        : (tile_layer(cell) == output_layer ? 1.0 : 0.0);
    fragColor = vec4(weight, 0.0, 0.0, 1.0);
}
"""


def _ensure_moderngl_draw_state() -> None:
    """Leave fixed-function GL state compatible with moderngl fullscreen draws."""
    glColorMask(True, True, True, True)
    glDisable(GL_SCISSOR_TEST)
    glDisable(GL_BLEND)
    glDisable(GL_DEPTH_TEST)


def _ensure_soft_draw_state() -> None:
    """Soft multi-pass draws need blend enabled; blend func is set per layer."""
    glColorMask(True, True, True, True)
    glDisable(GL_SCISSOR_TEST)
    glEnable(GL_BLEND)
    glDisable(GL_DEPTH_TEST)


def _gl_name(gen_fn, count: int = 1) -> int:
    # PyOpenGL may return int, a 1-element sequence, or a 0-d numpy scalar.
    names = gen_fn(count)
    try:
        return int(names[0])
    except (TypeError, IndexError):
        return int(names)


@dataclass(frozen=True)
class _MaskCacheKey:
    mask_type: str
    feather_pct: int
    width: int
    height: int
    layer_count: int
    active_slots: tuple[bool, ...]
    density: float
    invert: bool
    seed: int


def _prepare_fixed_function_gl() -> None:
    """Leave GL ready for the pygame compositor (fixed-function glBegin/glEnd)."""
    glUseProgram(0)
    glEnable(GL_TEXTURE_2D)
    glActiveTexture(GL_TEXTURE0)
    glBindFramebuffer(GL_FRAMEBUFFER, 0)
    if glBindVertexArray is not None:
        glBindVertexArray(0)


def _mask_cache_key(
    params: SplitMaskParams,
    *,
    gen_width: int,
    gen_height: int,
    layer_count: int,
    active_slots: tuple[bool, ...],
) -> _MaskCacheKey:
    return _MaskCacheKey(
        mask_type=params.mask_type,
        feather_pct=int(params.feather_pct),
        width=int(gen_width),
        height=int(gen_height),
        layer_count=int(layer_count),
        active_slots=tuple(bool(flag) for flag in active_slots),
        density=float(params.density),
        invert=bool(params.invert),
        seed=int(params.seed),
    )


def normalised_shares(weights: np.ndarray) -> tuple[float, ...]:
    """*weights* scaled to sum to 1; all zero stays all zero."""
    clipped = np.clip(np.asarray(weights, dtype=np.float64), 0.0, None)
    total = float(clipped.sum())
    if total <= 0.0:
        return tuple(0.0 for _ in clipped)
    return tuple(float(value) / total for value in clipped)


def hard_layout_shares(layout: HardLayout1D) -> tuple[float, ...]:
    """Each layer's share of a hard 1D layout: the width of its intervals."""
    count = max(layout.layers, default=-1) + 1
    widths = np.zeros(count, dtype=np.float64)
    for index, layer in enumerate(layout.layers):
        widths[int(layer)] += max(0.0, layout.cuts[index + 1] - layout.cuts[index])
    return normalised_shares(widths)


class GlMaskedCompositor:
    """Split-mask composite into an existing content FBO (hard and feathered)."""

    def __init__(
        self,
        content_width: int,
        content_height: int,
        color_format: GlColorFormat = RGBA8,
    ) -> None:
        self.content_width = int(content_width)
        self.content_height = int(content_height)
        self._color_format = color_format
        self._ctx: moderngl.Context | None = None
        self._quad_buffer: moderngl.Buffer | None = None
        self._quad_vao: moderngl.VertexArray | None = None
        self._soft_quad_vao: moderngl.VertexArray | None = None
        self._plasma_hard_vao: moderngl.VertexArray | None = None
        self._plasma_soft_vao: moderngl.VertexArray | None = None
        self._masked_prog: moderngl.Program | None = None
        self._soft_prog: moderngl.Program | None = None
        self._plasma_hard_prog: moderngl.Program | None = None
        self._plasma_soft_prog: moderngl.Program | None = None
        self._layer_array_id: int = 0
        self._layer_array_mgl: moderngl.TextureArray | None = None
        self._layer_array_fbo_id: int = 0
        self._mask_texture_id: int = 0
        self._mask_width: int = 0
        self._mask_height: int = 0
        self._mask_owned: bool = False
        self._mask_mgl: moderngl.Texture | None = None
        self._weight_array_mgl: moderngl.TextureArray | None = None
        self._weight_width: int = 0
        self._weight_height: int = 0
        self._weight_layer_count: int = 0
        self._mask_fbo: moderngl.Framebuffer | None = None
        self._plasma_soft_slice_tex: moderngl.Texture | None = None
        self._plasma_soft_slice_fbo: moderngl.Framebuffer | None = None
        self._plasma_soft_slice_width: int = 0
        self._plasma_soft_slice_height: int = 0
        self._layer_tex_mgl: dict[int, moderngl.Texture] = {}
        self._dest_fbos: dict[int, moderngl.Framebuffer] = {}
        self._bg: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 1.0)
        self._mask_cache_key: _MaskCacheKey | None = None
        self._transition_old_weights: np.ndarray | None = None
        self._transition_target_weights: np.ndarray | None = None
        self._transition_old_layout: HardLayout1D | None = None
        self._transition_target_layout: HardLayout1D | None = None
        self._transition_params: SplitMaskParams | None = None
        self._transition_start: float = 0.0
        self._transition_duration: float = 0.0
        self._transition_active_slots: tuple[bool, ...] | None = None
        self._current_weight_fields: np.ndarray | None = None
        self._field_means_cache: tuple[np.ndarray, np.ndarray] | None = None
        self.transitions = SplitTransitionTracker()
        self._soft_transition_prog: moderngl.Program | None = None
        self._soft_transition_vao: moderngl.VertexArray | None = None
        self._layout_soft_prog: moderngl.Program | None = None
        self._layout_soft_vao: moderngl.VertexArray | None = None
        self._layout_mask_prog: moderngl.Program | None = None
        self._layout_mask_vao: moderngl.VertexArray | None = None
        self._checker_weight_prog: moderngl.Program | None = None
        self._checker_weight_vao: moderngl.VertexArray | None = None
        self._weight_slice_fbo_id: int = 0
        self._transition_old_tex: moderngl.TextureArray | None = None
        self._transition_target_tex: moderngl.TextureArray | None = None
        self._transition_gpu_ready: bool = False

    @property
    def color_format(self) -> GlColorFormat:
        return self._color_format

    def set_color_format(self, color_format: GlColorFormat) -> None:
        if color_format is self._color_format:
            return
        require_supported_color_format(
            color_format, self.content_width, self.content_height
        )
        self._color_format = color_format
        self._release_layer_array()
        self._release_layer_tex_cache()

    def set_content_size(self, width: int, height: int) -> None:
        width = int(width)
        height = int(height)
        if width == self.content_width and height == self.content_height:
            return
        self.content_width = width
        self.content_height = height
        self._release_layer_array()
        self._release_layer_tex_cache()
        self._release_mask_texture()
        self._release_weight_array()
        self._release_mask_gen_targets()
        self._mask_cache_key = None
        self._clear_transition_state()
        self._current_weight_fields = None
        self.transitions.reset()

    def _clear_transition_state(self) -> None:
        self._transition_old_weights = None
        self._transition_target_weights = None
        self._transition_old_layout = None
        self._transition_target_layout = None
        self._transition_params = None
        self._transition_start = 0.0
        self._transition_duration = 0.0
        self._transition_active_slots = None
        self._release_transition_textures()

    def _release_transition_textures(self) -> None:
        if self._transition_old_tex is not None:
            self._transition_old_tex.release()
            self._transition_old_tex = None
        if self._transition_target_tex is not None:
            self._transition_target_tex.release()
            self._transition_target_tex = None
        self._transition_gpu_ready = False

    def _upload_transition_textures(
        self, old_fields: np.ndarray, target_fields: np.ndarray
    ) -> None:
        """Convert weight fields to uint8 and upload as GPU texture arrays (once)."""
        self._ensure_init()
        assert self._ctx is not None
        old_u8 = u8_weights_from_fields(old_fields)
        target_u8 = u8_weights_from_fields(target_fields)
        height, width, layer_count = (
            int(old_u8.shape[0]),
            int(old_u8.shape[1]),
            int(old_u8.shape[2]),
        )
        old_data = np.ascontiguousarray(np.transpose(old_u8, (2, 0, 1)))
        target_data = np.ascontiguousarray(np.transpose(target_u8, (2, 0, 1)))
        self._release_transition_textures()
        for data, attr in (
            (old_data, "_transition_old_tex"),
            (target_data, "_transition_target_tex"),
        ):
            tex = self._ctx.texture_array(
                (width, height, layer_count), 1, dtype="f1",
            )
            tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
            tex.repeat_x = False
            tex.repeat_y = False
            tex.write(data.tobytes())
            setattr(self, attr, tex)
        self._transition_gpu_ready = True

    def _has_hard_layout_transition(self) -> bool:
        return (
            self._transition_old_layout is not None
            and self._transition_target_layout is not None
        )

    def _has_weight_field_transition(self) -> bool:
        return (
            self._transition_old_weights is not None
            and self._transition_target_weights is not None
        )

    def _transition_in_progress(self, song_time_sec: float) -> bool:
        if not self._has_hard_layout_transition() and not self._has_weight_field_transition():
            return False
        if self._transition_duration <= 0.0:
            return False
        t = float(song_time_sec)
        if t < self._transition_start:
            return False
        return t < self._transition_start + self._transition_duration

    def _transition_amount(self, song_time_sec: float) -> float:
        duration = max(self._transition_duration, 1e-9)
        t = (float(song_time_sec) - self._transition_start) / duration
        return max(0.0, min(1.0, t))

    def _transition_matches_params(self, params: SplitMaskParams) -> bool:
        stored = self._transition_params
        if stored is None:
            return False
        if (
            stored.mask_type != params.mask_type
            or int(stored.feather_pct) != int(params.feather_pct)
            or float(stored.density) != float(params.density)
            or bool(stored.invert) != bool(params.invert)
            or int(stored.seed) != int(params.seed)
        ):
            return False
        if uses_hard_layout_morph(params.mask_type):
            return self._has_hard_layout_transition()
        return self._has_weight_field_transition()

    def _blended_transition_weights(self, song_time_sec: float) -> np.ndarray:
        assert self._transition_old_weights is not None
        assert self._transition_target_weights is not None
        duration = max(self._transition_duration, 1e-9)
        t = (float(song_time_sec) - self._transition_start) / duration
        t = max(0.0, min(1.0, t))
        return (
            self._transition_old_weights * (1.0 - t)
            + self._transition_target_weights * t
        )

    def init(self) -> None:
        """Attach to the current pygame OpenGL context."""
        require_supported_color_format(
            self._color_format, self.content_width, self.content_height
        )
        self._ctx = moderngl.create_context(require=330)
        self._masked_prog = self._ctx.program(
            vertex_shader=_QUAD_VERT,
            fragment_shader=_MASKED_FRAG,
        )
        self._soft_prog = self._ctx.program(
            vertex_shader=_QUAD_VERT,
            fragment_shader=_SOFT_FRAG,
        )
        self._plasma_hard_prog = self._ctx.program(
            vertex_shader=_POSITION_VERT,
            fragment_shader=_PLASMA_HARD_FRAG,
        )
        self._plasma_soft_prog = self._ctx.program(
            vertex_shader=_POSITION_VERT,
            fragment_shader=_PLASMA_SOFT_FRAG,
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
        self._quad_vao = self._ctx.vertex_array(
            self._masked_prog,
            [(self._quad_buffer, _QUAD_UV_VAO, "in_vert", "in_uv")],
        )
        self._soft_quad_vao = self._ctx.vertex_array(
            self._soft_prog,
            [(self._quad_buffer, _QUAD_UV_VAO, "in_vert", "in_uv")],
        )
        self._plasma_hard_vao = self._ctx.vertex_array(
            self._plasma_hard_prog,
            [(self._quad_buffer, _QUAD_POS_VAO, "in_vert")],
        )
        self._plasma_soft_vao = self._ctx.vertex_array(
            self._plasma_soft_prog,
            [(self._quad_buffer, _QUAD_POS_VAO, "in_vert")],
        )
        self._soft_transition_prog = self._ctx.program(
            vertex_shader=_QUAD_VERT,
            fragment_shader=_SOFT_TRANSITION_FRAG,
        )
        self._soft_transition_vao = self._ctx.vertex_array(
            self._soft_transition_prog,
            [(self._quad_buffer, _QUAD_UV_VAO, "in_vert", "in_uv")],
        )
        self._layout_soft_prog = self._ctx.program(
            vertex_shader=_QUAD_VERT,
            fragment_shader=_LAYOUT_SOFT_FRAG,
        )
        self._layout_soft_vao = self._ctx.vertex_array(
            self._layout_soft_prog,
            [(self._quad_buffer, _QUAD_UV_VAO, "in_vert", "in_uv")],
        )
        self._layout_mask_prog = self._ctx.program(
            vertex_shader=_POSITION_VERT,
            fragment_shader=_LAYOUT_MASK_FRAG,
        )
        self._layout_mask_vao = self._ctx.vertex_array(
            self._layout_mask_prog,
            [(self._quad_buffer, _QUAD_POS_VAO, "in_vert")],
        )
        self._checker_weight_prog = self._ctx.program(
            vertex_shader=_POSITION_VERT,
            fragment_shader=_CHECKER_WEIGHT_FRAG,
        )
        self._checker_weight_vao = self._ctx.vertex_array(
            self._checker_weight_prog,
            [(self._quad_buffer, _QUAD_POS_VAO, "in_vert")],
        )
        self._ensure_layer_array()

    def _ensure_init(self) -> None:
        if self._ctx is None:
            self.init()

    def _release_layer_array(self) -> None:
        if self._layer_array_fbo_id:
            glDeleteFramebuffers(1, [self._layer_array_fbo_id])
            self._layer_array_fbo_id = 0
        if self._layer_array_mgl is not None:
            self._layer_array_mgl.release()
            self._layer_array_mgl = None
        if self._layer_array_id:
            self._layer_array_id = 0

    def _release_layer_tex_cache(self) -> None:
        for tex in self._layer_tex_mgl.values():
            tex.release()
        self._layer_tex_mgl.clear()

    def _ensure_layer_array(self) -> None:
        self._ensure_init()
        assert self._ctx is not None
        if self._layer_array_mgl is not None:
            return
        dtype = self._color_format.moderngl_internal_dtype
        arr = self._ctx.texture_array(
            (self.content_width, self.content_height, MAX_LAYER_COUNT),
            4,
            dtype=dtype,
        )
        arr.filter = (moderngl.LINEAR, moderngl.LINEAR)
        arr.repeat_x = False
        arr.repeat_y = False
        self._layer_array_mgl = arr
        self._layer_array_id = int(arr.glo)

    def _dest_fbo_for(self, content_fbo_id: int) -> moderngl.Framebuffer:
        self._ensure_init()
        assert self._ctx is not None
        cached = self._dest_fbos.get(content_fbo_id)
        if cached is not None:
            return cached
        fbo = self._ctx.detect_framebuffer(content_fbo_id)
        self._dest_fbos[content_fbo_id] = fbo
        return fbo

    def _release_mask_texture(self) -> None:
        if self._mask_mgl is not None:
            self._mask_mgl.release()
            self._mask_mgl = None
        if self._mask_owned and self._mask_texture_id:
            glDeleteTextures(1, [self._mask_texture_id])
        self._mask_texture_id = 0
        self._mask_width = 0
        self._mask_height = 0
        self._mask_owned = False

    def _release_weight_array(self) -> None:
        if self._weight_slice_fbo_id:
            glDeleteFramebuffers(1, [self._weight_slice_fbo_id])
            self._weight_slice_fbo_id = 0
        if self._weight_array_mgl is not None:
            self._weight_array_mgl.release()
            self._weight_array_mgl = None
        self._weight_width = 0
        self._weight_height = 0
        self._weight_layer_count = 0

    def _release_mask_gen_targets(self) -> None:
        if self._mask_fbo is not None:
            self._mask_fbo.release()
            self._mask_fbo = None
        if self._plasma_soft_slice_fbo is not None:
            self._plasma_soft_slice_fbo.release()
            self._plasma_soft_slice_fbo = None
        if self._plasma_soft_slice_tex is not None:
            self._plasma_soft_slice_tex.release()
            self._plasma_soft_slice_tex = None
        self._plasma_soft_slice_width = 0
        self._plasma_soft_slice_height = 0

    def _ensure_mask_texture(self, width: int, height: int) -> None:
        if (
            self._mask_owned
            and self._mask_texture_id
            and self._mask_width == width
            and self._mask_height == height
        ):
            return
        self._release_mask_texture()
        self._mask_texture_id = upload_mask_r8_texture(
            np.zeros((height, width), dtype=np.uint8)
        )
        self._mask_width = width
        self._mask_height = height
        self._mask_owned = True
        if self._mask_mgl is not None:
            self._mask_mgl.release()
            self._mask_mgl = None

    def _ensure_weight_array(self, width: int, height: int, layer_count: int) -> None:
        if (
            self._weight_array_mgl is not None
            and self._weight_width == width
            and self._weight_height == height
            and self._weight_layer_count == layer_count
        ):
            return
        self._release_weight_array()
        self._ensure_init()
        assert self._ctx is not None
        arr = self._ctx.texture_array(
            (width, height, layer_count),
            1,
            dtype="f1",
        )
        arr.filter = (moderngl.LINEAR, moderngl.LINEAR)
        arr.repeat_x = False
        arr.repeat_y = False
        self._weight_array_mgl = arr
        self._weight_width = width
        self._weight_height = height
        self._weight_layer_count = layer_count

    def _render_weight_slices(
        self,
        program: moderngl.Program,
        vao: moderngl.VertexArray,
        width: int,
        height: int,
        layer_count: int,
    ) -> None:
        """Draw each layer's weights straight into its weight-array slice.

        *program* takes the slice as ``output_layer``; its other uniforms are
        already set.
        """
        self._ensure_weight_array(width, height, layer_count)
        assert self._weight_array_mgl is not None
        saved = save_gl_state()
        try:
            _ensure_moderngl_draw_state()
            # moderngl 5.x has no framebuffer(layer=), so attach slices by hand.
            if not self._weight_slice_fbo_id:
                self._weight_slice_fbo_id = _gl_name(glGenFramebuffers)
            glBindFramebuffer(GL_FRAMEBUFFER, self._weight_slice_fbo_id)
            glViewport(0, 0, width, height)
            for index in range(layer_count):
                glFramebufferTextureLayer(
                    GL_FRAMEBUFFER,
                    GL_COLOR_ATTACHMENT0,
                    int(self._weight_array_mgl.glo),
                    0,
                    index,
                )
                program["output_layer"].value = index
                vao.render(moderngl.TRIANGLE_STRIP)
        finally:
            restore_gl_state(saved, self._ctx)

    def _bind_mask_mgl(self, *, linear_filter: bool = False) -> moderngl.Texture:
        self._ensure_init()
        assert self._ctx is not None
        if self._mask_mgl is not None and self._mask_mgl.glo == self._mask_texture_id:
            filt = (
                moderngl.LINEAR if linear_filter else moderngl.NEAREST,
                moderngl.LINEAR if linear_filter else moderngl.NEAREST,
            )
            if self._mask_mgl.filter != filt:
                self._mask_mgl.filter = filt
            return self._mask_mgl
        if self._mask_mgl is not None:
            self._mask_mgl.release()
        filt = (
            moderngl.LINEAR if linear_filter else moderngl.NEAREST,
            moderngl.LINEAR if linear_filter else moderngl.NEAREST,
        )
        tex = self._ctx.external_texture(
            self._mask_texture_id,
            (self._mask_width, self._mask_height),
            1,
            0,
            "f1",
        )
        tex.filter = filt
        tex.repeat_x = False
        tex.repeat_y = False
        self._mask_mgl = tex
        return tex

    def _bind_weight_array_mgl(self) -> moderngl.TextureArray:
        assert self._weight_array_mgl is not None
        return self._weight_array_mgl

    def _bind_layer_tex_mgl(self, layer: LayerFbo) -> moderngl.Texture:
        self._ensure_init()
        assert self._ctx is not None
        cached = self._layer_tex_mgl.get(layer.texture_id)
        if cached is not None:
            if cached.size == (layer.width, layer.height):
                return cached
            # A resized layer FBO may reuse the same GL texture name.
            cached.release()
            del self._layer_tex_mgl[layer.texture_id]
        dtype = self._color_format.moderngl_external_dtype
        tex = self._ctx.external_texture(
            layer.texture_id,
            (layer.width, layer.height),
            4,
            0,
            dtype,
        )
        tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        tex.repeat_x = False
        tex.repeat_y = False
        self._layer_tex_mgl[layer.texture_id] = tex
        return tex

    def _ensure_mask_target(self, width: int, height: int) -> moderngl.Framebuffer:
        self._ensure_init()
        assert self._ctx is not None
        self._ensure_mask_texture(width, height)
        if (
            self._mask_fbo is not None
            and self._mask_width == width
            and self._mask_height == height
        ):
            return self._mask_fbo
        self._release_mask_gen_targets()
        mask_tex = self._bind_mask_mgl()
        self._mask_fbo = self._ctx.framebuffer(color_attachments=[mask_tex])
        return self._mask_fbo

    def _ensure_plasma_soft_slice_target(
        self, width: int, height: int
    ) -> tuple[moderngl.Framebuffer, moderngl.Texture]:
        """Reusable 2D R8 target for weights read back to the CPU."""
        self._ensure_init()
        assert self._ctx is not None
        if (
            self._plasma_soft_slice_fbo is not None
            and self._plasma_soft_slice_tex is not None
            and self._plasma_soft_slice_width == width
            and self._plasma_soft_slice_height == height
        ):
            return self._plasma_soft_slice_fbo, self._plasma_soft_slice_tex
        if self._plasma_soft_slice_fbo is not None:
            self._plasma_soft_slice_fbo.release()
            self._plasma_soft_slice_fbo = None
        if self._plasma_soft_slice_tex is not None:
            self._plasma_soft_slice_tex.release()
            self._plasma_soft_slice_tex = None
        tex = self._ctx.texture((width, height), 1, dtype="f1")
        tex.filter = (moderngl.NEAREST, moderngl.NEAREST)
        tex.repeat_x = False
        tex.repeat_y = False
        fbo = self._ctx.framebuffer(color_attachments=[tex])
        self._plasma_soft_slice_tex = tex
        self._plasma_soft_slice_fbo = fbo
        self._plasma_soft_slice_width = width
        self._plasma_soft_slice_height = height
        return fbo, tex

    def _set_plasma_uniforms(
        self,
        program: moderngl.Program,
        *,
        gen_width: int,
        gen_height: int,
        layer_count: int,
        params: SplitMaskParams,
        active_flags: tuple[bool, ...] | None = None,
    ) -> None:
        program["resolution"].value = (float(gen_width), float(gen_height))
        program["density"].value = float(params.density)
        program["seed"].value = int(params.seed)
        program["layer_count"].value = int(layer_count)
        program["invert"].value = 1 if params.invert else 0
        flags = [0] * MAX_LAYER_COUNT
        for i in range(layer_count):
            if active_flags is None or (i < len(active_flags) and active_flags[i]):
                flags[i] = 1
        program["active_flags"].value = flags

    def _generate_plasma_hard_gpu(
        self,
        *,
        gen_width: int,
        gen_height: int,
        layer_count: int,
        params: SplitMaskParams,
        active_flags: tuple[bool, ...] | None = None,
    ) -> None:
        self._ensure_init()
        assert self._ctx is not None
        assert self._plasma_hard_prog is not None
        assert self._plasma_hard_vao is not None
        fbo = self._ensure_mask_target(gen_width, gen_height)
        saved = save_gl_state()
        try:
            _ensure_moderngl_draw_state()
            fbo.use()
            self._ctx.viewport = (0, 0, gen_width, gen_height)
            self._set_plasma_uniforms(
                self._plasma_hard_prog,
                gen_width=gen_width,
                gen_height=gen_height,
                layer_count=layer_count,
                params=params,
                active_flags=active_flags,
            )
            self._plasma_hard_vao.render(moderngl.TRIANGLE_STRIP)
        finally:
            restore_gl_state(saved, self._ctx)

    def _generate_plasma_soft_gpu(
        self,
        *,
        gen_width: int,
        gen_height: int,
        layer_count: int,
        params: SplitMaskParams,
        active_flags: tuple[bool, ...] | None = None,
    ) -> None:
        self._ensure_init()
        assert self._ctx is not None
        assert self._plasma_soft_prog is not None
        assert self._plasma_soft_vao is not None
        self._set_plasma_uniforms(
            self._plasma_soft_prog,
            gen_width=gen_width,
            gen_height=gen_height,
            layer_count=layer_count,
            params=params,
            active_flags=active_flags,
        )
        self._plasma_soft_prog["feather_power"].value = split_plasma_power(
            params.feather_pct
        )
        self._render_weight_slices(
            self._plasma_soft_prog,
            self._plasma_soft_vao,
            gen_width,
            gen_height,
            layer_count,
        )

    def _generate_plasma_fields_gpu(
        self,
        *,
        gen_width: int,
        gen_height: int,
        layer_count: int,
        params: SplitMaskParams,
        active_flags: tuple[bool, ...] | None = None,
    ) -> np.ndarray:
        """Render plasma weights on GPU and read back as (N, H, W) float64 fields."""
        self._ensure_init()
        assert self._ctx is not None
        assert self._plasma_soft_prog is not None
        assert self._plasma_soft_vao is not None
        slice_fbo, slice_tex = self._ensure_plasma_soft_slice_target(
            gen_width, gen_height
        )
        saved = save_gl_state()
        try:
            _ensure_moderngl_draw_state()
            self._ctx.viewport = (0, 0, gen_width, gen_height)
            self._set_plasma_uniforms(
                self._plasma_soft_prog,
                gen_width=gen_width,
                gen_height=gen_height,
                layer_count=layer_count,
                params=params,
                active_flags=active_flags,
            )
            self._plasma_soft_prog["feather_power"].value = (
                split_plasma_power(params.feather_pct)
            )
            fields = np.empty((layer_count, gen_height, gen_width), dtype=np.float64)
            for index in range(layer_count):
                slice_fbo.use()
                self._plasma_soft_prog["output_layer"].value = index
                self._plasma_soft_vao.render(moderngl.TRIANGLE_STRIP)
                raw = slice_tex.read(alignment=1)
                layer_u8 = np.frombuffer(raw, dtype=np.uint8).reshape(
                    gen_height, gen_width
                )
                fields[index] = layer_u8.astype(np.float64) / 255.0
        finally:
            restore_gl_state(saved, self._ctx)
        return fields

    def _generate_layout_soft_gpu(
        self, layout: HardLayout1D, layer_count: int, feather_pct: int
    ) -> None:
        """Render feathered strips, bars, or radial weights at content size."""
        self._ensure_init()
        assert self._layout_mask_prog is not None
        assert self._layout_mask_vao is not None
        self._set_layout_uniforms(self._layout_mask_prog, layout, feather_pct)
        self._layout_mask_prog["hard"].value = 0
        self._render_weight_slices(
            self._layout_mask_prog,
            self._layout_mask_vao,
            self.content_width,
            self.content_height,
            layer_count,
        )

    def _generate_checker_soft_gpu(
        self,
        layer_count: int,
        params: SplitMaskParams,
        active_slots: tuple[bool, ...],
    ) -> None:
        """Render feathered checker weights at content size."""
        self._ensure_init()
        prog = self._checker_weight_prog
        assert prog is not None
        assert self._checker_weight_vao is not None
        active = [
            layer_count - 1 - index if params.invert else index
            for index, flag in enumerate(active_slots)
            if flag
        ]
        # With no active slot nothing is drawn; keep the shader's modulo valid.
        active = active or [0]
        width, height = self.content_width, self.content_height
        prog["resolution"].value = (float(width), float(height))
        prog["grid"].value = checker_grid_dims(
            width, height, len(active), params.density
        )
        prog["active_count"].value = len(active)
        prog["active_layers"].value = active + [0] * (MAX_LAYER_COUNT - len(active))
        prog["feather_half"].value = split_feather_half_width(params.feather_pct)
        self._render_weight_slices(
            prog, self._checker_weight_vao, width, height, layer_count
        )

    def _upload_hard_mask(self, mask: np.ndarray) -> None:
        self._ensure_mask_texture(int(mask.shape[1]), int(mask.shape[0]))
        upload_mask_r8_texture(mask, texture_id=self._mask_texture_id)
        if self._mask_mgl is not None:
            self._mask_mgl.release()
            self._mask_mgl = None

    def _generate_layout_hard(self, layout: HardLayout1D) -> None:
        """Fill the content-sized hard mask from *layout*.

        Strips and bars repeat one row or column, which is cheap on the CPU.
        Radial needs an angle per pixel, so the GPU draws it.
        """
        width, height = self.content_width, self.content_height
        if layout.mask_type != "radial":
            self._upload_hard_mask(
                rasterize_hard_layout_1d(layout, width, height, layout.mask_type)
            )
            return
        self._ensure_init()
        assert self._ctx is not None
        assert self._layout_mask_prog is not None
        assert self._layout_mask_vao is not None
        saved = save_gl_state()
        try:
            fbo = self._ensure_mask_target(width, height)
            _ensure_moderngl_draw_state()
            fbo.use()
            self._ctx.viewport = (0, 0, width, height)
            self._set_layout_uniforms(self._layout_mask_prog, layout, 0)
            self._layout_mask_prog["hard"].value = 1
            self._layout_mask_vao.render(moderngl.TRIANGLE_STRIP)
        finally:
            restore_gl_state(saved, self._ctx)

    def _generate_static_masks(
        self,
        layer_count: int,
        params: SplitMaskParams,
        active_slots: tuple[bool, ...],
    ) -> None:
        """Build the full-size masks for a settled layout.

        This runs on the frame a wipe ends, so it must stay well inside one
        frame: no full-size weight fields on the CPU and no readback.
        """
        soft = int(params.feather_pct) > 0
        if uses_hard_layout_morph(params.mask_type):
            layout = hard_layout_1d(
                params.mask_type, active_slots, params.density, params.invert
            )
            if soft:
                self._generate_layout_soft_gpu(
                    layout, layer_count, params.feather_pct
                )
            else:
                self._generate_layout_hard(layout)
        elif params.mask_type == "plasma":
            generate = (
                self._generate_plasma_soft_gpu
                if soft
                else self._generate_plasma_hard_gpu
            )
            generate(
                gen_width=self.content_width,
                gen_height=self.content_height,
                layer_count=layer_count,
                params=params,
                active_flags=active_slots,
            )
        elif soft:
            self._generate_checker_soft_gpu(layer_count, params, active_slots)
        else:
            self._upload_hard_mask(
                generate_hard_mask(
                    params.mask_type,
                    self.content_width,
                    self.content_height,
                    layer_count,
                    density=params.density,
                    invert=params.invert,
                    seed=params.seed,
                    active_flags=active_slots,
                )
            )

    def _weight_fields_for_slots(
        self,
        *,
        gen_width: int,
        gen_height: int,
        layer_count: int,
        params: SplitMaskParams,
        active_flags: tuple[bool, ...],
    ) -> np.ndarray:
        if params.mask_type == "plasma":
            fields = self._generate_plasma_fields_gpu(
                gen_width=gen_width,
                gen_height=gen_height,
                layer_count=layer_count,
                params=params,
                active_flags=active_flags,
            )
        else:
            fields = generate_soft_weight_fields(
                params.mask_type,
                gen_width,
                gen_height,
                layer_count,
                density=params.density,
                invert=params.invert,
                seed=params.seed,
                active_flags=active_flags,
                feather_pct=params.feather_pct,
            )
        if int(params.feather_pct) == 0:
            return one_hot_weight_fields(fields)
        return fields

    def _begin_hard_layout_transition(
        self,
        params: SplitMaskParams,
        *,
        active_slots: tuple[bool, ...],
        from_slots: tuple[bool, ...],
        song_time_sec: float,
        duration: float,
    ) -> None:
        if self._has_hard_layout_transition() and self._transition_in_progress(
            song_time_sec
        ):
            assert self._transition_old_layout is not None
            assert self._transition_target_layout is not None
            old = lerp_hard_layout_1d(
                self._transition_old_layout,
                self._transition_target_layout,
                self._transition_amount(song_time_sec),
            )
        else:
            old = hard_layout_1d(
                params.mask_type, from_slots, params.density, params.invert
            )
        target = hard_layout_1d(
            params.mask_type, active_slots, params.density, params.invert
        )
        self._transition_old_weights = None
        self._transition_target_weights = None
        self._release_transition_textures()
        self._transition_old_layout = old
        self._transition_target_layout = target
        self._transition_params = params
        self._transition_start = float(song_time_sec)
        self._transition_duration = duration
        self._transition_active_slots = active_slots
        self._mask_cache_key = None

    def _begin_weight_field_transition(
        self,
        layer_count: int,
        params: SplitMaskParams,
        *,
        active_slots: tuple[bool, ...],
        from_slots: tuple[bool, ...],
        song_time_sec: float,
        duration: float,
    ) -> None:
        trans_w = max(1, self.content_width // _TRANSITION_GEN_DIVISOR)
        trans_h = max(1, self.content_height // _TRANSITION_GEN_DIVISOR)
        if self._has_weight_field_transition() and self._transition_in_progress(
            song_time_sec
        ):
            old_fields = self._blended_transition_weights(song_time_sec)
        else:
            old_fields = self._weight_fields_for_slots(
                gen_width=trans_w,
                gen_height=trans_h,
                layer_count=layer_count,
                params=params,
                active_flags=from_slots,
            )
        target_fields = self._weight_fields_for_slots(
            gen_width=trans_w,
            gen_height=trans_h,
            layer_count=layer_count,
            params=params,
            active_flags=active_slots,
        )
        if old_fields.shape[0] != target_fields.shape[0]:
            n = target_fields.shape[0]
            padded = np.zeros_like(target_fields)
            copy_n = min(old_fields.shape[0], n)
            padded[:copy_n] = old_fields[:copy_n]
            old_fields = padded
        self._transition_old_layout = None
        self._transition_target_layout = None
        self._transition_old_weights = old_fields.astype(np.float64, copy=False)
        self._transition_target_weights = target_fields
        self._transition_params = params
        self._transition_start = float(song_time_sec)
        self._transition_duration = duration
        self._transition_active_slots = active_slots
        self._mask_cache_key = None
        self._upload_transition_textures(old_fields, target_fields)

    def _generate_lerped_hard_mask(self, song_time_sec: float) -> None:
        assert self._transition_old_layout is not None
        assert self._transition_target_layout is not None
        self._generate_layout_hard(
            lerp_hard_layout_1d(
                self._transition_old_layout,
                self._transition_target_layout,
                self._transition_amount(song_time_sec),
            )
        )

    def _ensure_mask_textures(
        self,
        layer_count: int,
        params: SplitMaskParams,
        *,
        active_slots: tuple[bool, ...],
        song_time_sec: float,
        transition: MaskTransition | None,
    ) -> None:
        if layer_count <= 0:
            return
        gen_width, gen_height = self.content_width, self.content_height
        active_slots = tuple(bool(flag) for flag in active_slots)
        if len(active_slots) != layer_count:
            raise ValueError(
                f"active_slots length {len(active_slots)} != layer_count {layer_count}"
            )

        if self._transition_in_progress(song_time_sec) and not self._transition_matches_params(
            params
        ):
            self._clear_transition_state()

        if transition is not None:
            if transition.kind == "clear" or transition.duration <= 0.0:
                self._clear_transition_state()
            elif transition.kind == "hard_layout":
                self._begin_hard_layout_transition(
                    params,
                    active_slots=active_slots,
                    from_slots=transition.from_slots,
                    song_time_sec=transition.start_sec,
                    duration=transition.duration,
                )
            else:
                self._begin_weight_field_transition(
                    layer_count,
                    params,
                    active_slots=active_slots,
                    from_slots=transition.from_slots,
                    song_time_sec=transition.start_sec,
                    duration=transition.duration,
                )

        if self._transition_in_progress(song_time_sec):
            if self._has_hard_layout_transition() and int(params.feather_pct) == 0:
                self._generate_lerped_hard_mask(song_time_sec)
            self._mask_cache_key = None
            return

        fields: np.ndarray | None = None
        if self._has_weight_field_transition() or self._has_hard_layout_transition():
            if (
                self._has_weight_field_transition()
                and self._transition_matches_params(params)
                and self._transition_active_slots == active_slots
            ):
                fields = self._transition_target_weights
            self._clear_transition_state()
            self._mask_cache_key = None

        cache_key = _mask_cache_key(
            params,
            gen_width=gen_width,
            gen_height=gen_height,
            layer_count=layer_count,
            active_slots=active_slots,
        )
        if self._mask_cache_key == cache_key and self._current_weight_fields is not None:
            return

        self._generate_static_masks(layer_count, params, active_slots)
        if fields is None:
            fields = self._weight_fields_for_slots(
                gen_width=max(1, gen_width // _SHARE_GEN_DIVISOR),
                gen_height=max(1, gen_height // _SHARE_GEN_DIVISOR),
                layer_count=layer_count,
                params=params,
                active_flags=active_slots,
            )
        self._current_weight_fields = fields
        self._mask_cache_key = cache_key

    def _copy_layers_into_array(
        self,
        layers: list[LayerFbo],
        *,
        keep_disabled_visible: bool = False,
    ) -> list[float]:
        """Blit each layer colour attachment into a texture-array slice.

        Layer FBOs are sized by live preview quality and are usually smaller
        than the content target, so the copy must scale the layer's own
        ``width`` x ``height`` onto the full content-sized slice. Copying a
        content-sized region out of a smaller layer FBO reads outside the read
        framebuffer, which drivers resolve differently (corner-anchored content
        on NVIDIA, a dropped copy on Mesa).

        Returns the opacity uniform list (length MAX_LAYER_COUNT, unused slots 0).
        Disabled slots keep a black slice and opacity 0, unless
        *keep_disabled_visible* (mid-transition) copies their last frame at full
        opacity so weight morphs can shrink territory without popping to black.
        """
        self._ensure_layer_array()
        assert self._layer_array_id
        opacities = [0.0] * MAX_LAYER_COUNT
        width = self.content_width
        height = self.content_height
        if not self._layer_array_fbo_id:
            self._layer_array_fbo_id = _gl_name(glGenFramebuffers)
        # glBlitFramebuffer honours the scissor test; the compositor may leave
        # it enabled from the previous pass.
        glDisable(GL_SCISSOR_TEST)
        glColorMask(True, True, True, True)
        for index, layer in enumerate(layers):
            if index >= MAX_LAYER_COUNT:
                break
            active = bool(layer.enabled and layer.opacity > 0.0 and layer.fbo_id != 0)
            if not active:
                if not keep_disabled_visible or layer.fbo_id == 0:
                    opacities[index] = 0.0
                    continue
                opacities[index] = (
                    float(layer.opacity) if layer.opacity > 0.0 else 1.0
                )
            else:
                opacities[index] = float(layer.opacity)
            glBindFramebuffer(GL_READ_FRAMEBUFFER, layer.fbo_id)
            glReadBuffer(GL_COLOR_ATTACHMENT0)
            glBindFramebuffer(GL_DRAW_FRAMEBUFFER, self._layer_array_fbo_id)
            glFramebufferTextureLayer(
                GL_DRAW_FRAMEBUFFER,
                GL_COLOR_ATTACHMENT0,
                self._layer_array_id,
                0,
                index,
            )
            glBlitFramebuffer(
                0,
                0,
                int(layer.width),
                int(layer.height),
                0,
                0,
                width,
                height,
                GL_COLOR_BUFFER_BIT,
                GL_LINEAR,
            )
        glBindFramebuffer(GL_DRAW_FRAMEBUFFER, 0)
        glBindFramebuffer(GL_READ_FRAMEBUFFER, 0)
        return opacities

    def region_shares(self, song_time_sec: float) -> tuple[float, ...] | None:
        """Each layer's share of the frame, in layer order, summing to 1.

        Read from the weight fields the last composite used, or from the
        morph in progress. None before the first split composite.
        """
        if self._transition_in_progress(song_time_sec):
            amount = self._transition_amount(song_time_sec)
            if self._has_hard_layout_transition():
                assert self._transition_old_layout is not None
                assert self._transition_target_layout is not None
                layout = lerp_hard_layout_1d(
                    self._transition_old_layout,
                    self._transition_target_layout,
                    amount,
                )
                return hard_layout_shares(layout)
            assert self._transition_old_weights is not None
            assert self._transition_target_weights is not None
            old = self._field_means(self._transition_old_weights)
            target = self._field_means(self._transition_target_weights)
            return normalised_shares(old * (1.0 - amount) + target * amount)
        fields = self._current_weight_fields
        if fields is None:
            return None
        return normalised_shares(self._field_means(fields))

    def _field_means(self, fields: np.ndarray) -> np.ndarray:
        """Per-layer means of *fields*, kept while the same array stays current."""
        cached = self._field_means_cache
        if cached is not None and cached[0] is fields:
            return cached[1]
        means = np.asarray(
            fields.reshape(fields.shape[0], -1).mean(axis=1), dtype=np.float64
        )
        self._field_means_cache = (fields, means)
        return means

    def live_slots(
        self,
        active_slots: tuple[bool, ...] | list[bool],
        song_time_sec: float,
        transition: MaskTransition | None = None,
    ) -> tuple[bool, ...]:
        """Slots that are active or still have territory in the current morph.

        Call before the layer render loop. A departing slot stays True while
        its hard-layout interval has width or its weight field has mass, and
        turns False when the morph ends (width/mass 0). When *transition* is a
        pending wipe (issued before this frame's composite), ``from_slots``
        are included so departing layers still receive PCM/render.
        """
        flags = tuple(bool(flag) for flag in active_slots)
        live = [bool(flag) for flag in flags]
        n = len(live)
        if transition is not None and transition.duration > 0.0:
            for index, flag in enumerate(transition.from_slots):
                if index < n and flag:
                    live[index] = True
        # A clear (a seek, or a cut) drops the wipe this frame's composite
        # would otherwise still draw, so its departing slots are not live.
        clearing = transition is not None and transition.kind == "clear"
        if not clearing and self._transition_in_progress(song_time_sec):
            if self._has_hard_layout_transition():
                assert self._transition_old_layout is not None
                assert self._transition_target_layout is not None
                layout = lerp_hard_layout_1d(
                    self._transition_old_layout,
                    self._transition_target_layout,
                    self._transition_amount(song_time_sec),
                )
                for slot in layout.occupied_slots():
                    if 0 <= slot < n:
                        live[slot] = True
            elif self._has_weight_field_transition():
                assert self._transition_old_weights is not None
                assert self._transition_target_weights is not None
                for fields in (
                    self._transition_old_weights,
                    self._transition_target_weights,
                ):
                    count = min(n, int(fields.shape[0]))
                    for index in range(count):
                        if float(np.max(fields[index])) > 0.0:
                            live[index] = True
        return tuple(live)

    def composite(self, request: LayerCompositeRequest) -> None:
        """Clear the target FBO and composite ``request.layers`` through a mask.

        Layers are in z-order (first = topmost); channel indices follow that
        order. When ``request.active_slots`` is omitted, activity is derived
        from each layer's enabled flag and opacity.
        """
        if request.mask is None:
            raise ValueError("GlMaskedCompositor.composite requires request.mask")
        if request.color_format is not self._color_format:
            self.set_color_format(request.color_format)
        params = request.mask
        layers = list(request.layers)
        if request.active_slots is None:
            resolved_active = tuple(
                bool(layer.enabled and layer.opacity > 0.0) for layer in layers
            )
        else:
            resolved_active = tuple(bool(flag) for flag in request.active_slots)
        if params.feather_pct > 0:
            self._composite_soft(
                request.target_fbo_id,
                layers,
                params,
                active_slots=resolved_active,
                song_time_sec=request.song_time_sec,
                transition=request.transition,
            )
        else:
            self._composite_hard(
                request.target_fbo_id,
                layers,
                params,
                active_slots=resolved_active,
                song_time_sec=request.song_time_sec,
                transition=request.transition,
            )

    def _composite_hard(
        self,
        content_fbo_id: int,
        layers: list[LayerFbo],
        params: SplitMaskParams,
        *,
        active_slots: tuple[bool, ...],
        song_time_sec: float,
        transition: MaskTransition | None,
    ) -> None:
        self._ensure_init()
        assert self._ctx is not None
        assert self._masked_prog is not None
        assert self._quad_vao is not None

        layer_count = len(layers)
        saved = save_gl_state()
        try:
            glBindFramebuffer(GL_FRAMEBUFFER, content_fbo_id)
            glViewport(0, 0, self.content_width, self.content_height)
            glClearColor(*self._bg)
            glClear(GL_COLOR_BUFFER_BIT)

            if layer_count <= 0:
                return
            if (
                not any(active_slots)
                and transition is None
                and not self._transition_in_progress(song_time_sec)
            ):
                return

            self._ensure_mask_textures(
                layer_count,
                params,
                active_slots=active_slots,
                song_time_sec=song_time_sec,
                transition=transition,
            )
            transitioning = self._transition_in_progress(song_time_sec)
            dest = self._dest_fbo_for(content_fbo_id)
            dest.use()
            self._ctx.viewport = (0, 0, self.content_width, self.content_height)

            if transitioning and self._has_weight_field_transition():
                if not self._transition_gpu_ready:
                    assert self._transition_old_weights is not None
                    assert self._transition_target_weights is not None
                    self._upload_transition_textures(
                        self._transition_old_weights,
                        self._transition_target_weights,
                    )
                _ensure_soft_draw_state()
                self._draw_soft_layer_passes(
                    layers,
                    transitioning=True,
                    song_time_sec=song_time_sec,
                )
                return

            opacities = self._copy_layers_into_array(
                layers,
                keep_disabled_visible=transitioning,
            )
            layer_array = self._layer_array_mgl
            assert layer_array is not None

            _ensure_moderngl_draw_state()
            dest.use()
            self._ctx.viewport = (0, 0, self.content_width, self.content_height)
            layer_array.use(0)
            mask_tex = self._bind_mask_mgl(linear_filter=False)
            mask_tex.use(1)
            self._masked_prog["layers"].value = 0
            self._masked_prog["mask"].value = 1
            self._masked_prog["layer_count"].value = layer_count
            self._masked_prog["opacities"].value = tuple(opacities)
            self._quad_vao.render(moderngl.TRIANGLE_STRIP)
        finally:
            restore_gl_state(saved, self._ctx)
            _prepare_fixed_function_gl()

    def _composite_soft(
        self,
        content_fbo_id: int,
        layers: list[LayerFbo],
        params: SplitMaskParams,
        *,
        active_slots: tuple[bool, ...],
        song_time_sec: float,
        transition: MaskTransition | None,
    ) -> None:
        self._ensure_init()
        assert self._ctx is not None
        assert self._soft_prog is not None
        assert self._soft_quad_vao is not None

        layer_count = len(layers)
        saved = save_gl_state()
        try:
            glBindFramebuffer(GL_FRAMEBUFFER, content_fbo_id)
            glViewport(0, 0, self.content_width, self.content_height)
            glClearColor(*self._bg)
            glClear(GL_COLOR_BUFFER_BIT)

            if layer_count <= 0:
                return
            if (
                not any(active_slots)
                and transition is None
                and not self._transition_in_progress(song_time_sec)
            ):
                return

            self._ensure_mask_textures(
                layer_count,
                params,
                active_slots=active_slots,
                song_time_sec=song_time_sec,
                transition=transition,
            )
            transitioning = (
                self._transition_gpu_ready
                and self._transition_in_progress(song_time_sec)
            )
            layout_morphing = (
                self._has_hard_layout_transition()
                and self._transition_in_progress(song_time_sec)
            )
            dest = self._dest_fbo_for(content_fbo_id)
            _ensure_soft_draw_state()
            dest.use()
            self._ctx.viewport = (0, 0, self.content_width, self.content_height)
            self._draw_soft_layer_passes(
                layers,
                transitioning=transitioning or layout_morphing,
                song_time_sec=song_time_sec,
                layout_morph=layout_morphing,
                params=params,
            )
        finally:
            restore_gl_state(saved, self._ctx)
            _prepare_fixed_function_gl()

    def _set_layout_uniforms(
        self,
        program: moderngl.Program,
        layout: HardLayout1D,
        feather_pct: int,
    ) -> None:
        cuts = [0.0] * (_MAX_LAYOUT_INTERVALS + 1)
        layer_ids = [0] * _MAX_LAYOUT_INTERVALS
        interval_count = min(len(layout.layers), _MAX_LAYOUT_INTERVALS)
        for index in range(interval_count):
            layer_ids[index] = int(layout.layers[index])
            cuts[index] = float(layout.cuts[index])
        cuts[interval_count] = float(layout.cuts[interval_count])
        program["cuts"].value = tuple(cuts)
        program["layers"].value = tuple(layer_ids)
        program["interval_count"].value = interval_count
        program["feather_half"].value = split_feather_half_width(feather_pct)
        program["rotation"].value = float(layout.rotation)
        program["is_radial"].value = 1 if layout.mask_type == "radial" else 0
        program["is_bars"].value = 1 if layout.mask_type == "bars" else 0
        program["resolution"].value = (
            float(self.content_width),
            float(self.content_height),
        )

    def _draw_soft_layer_passes(
        self,
        layers: list[LayerFbo],
        *,
        transitioning: bool,
        song_time_sec: float,
        layout_morph: bool = False,
        params: SplitMaskParams | None = None,
    ) -> None:
        weight_array = None
        if layout_morph:
            prog = self._layout_soft_prog
            vao = self._layout_soft_vao
            assert prog is not None and vao is not None
            assert params is not None
            assert self._transition_old_layout is not None
            assert self._transition_target_layout is not None
            layout = lerp_hard_layout_1d(
                self._transition_old_layout,
                self._transition_target_layout,
                self._transition_amount(song_time_sec),
            )
            self._set_layout_uniforms(prog, layout, params.feather_pct)
            prog["layer_tex"].value = 0
        elif transitioning:
            prog = self._soft_transition_prog
            vao = self._soft_transition_vao
            assert prog is not None and vao is not None
            assert self._transition_old_tex is not None
            assert self._transition_target_tex is not None
            prog["layer_tex"].value = 0
            prog["old_weight_array"].value = 1
            prog["new_weight_array"].value = 2
            prog["transition_t"].value = self._transition_amount(song_time_sec)
        else:
            prog = self._soft_prog
            vao = self._soft_quad_vao
            assert prog is not None and vao is not None
            weight_array = self._bind_weight_array_mgl()
            prog["layer_tex"].value = 0
            prog["weight_array"].value = 1

        for index, layer in enumerate(layers):
            if index >= MAX_LAYER_COUNT:
                break
            active = bool(layer.enabled and layer.opacity > 0.0)
            if not active and not transitioning:
                continue
            apply_layer_blend_mode(layer.blend_mode)
            layer_tex = self._bind_layer_tex_mgl(layer)
            layer_tex.use(0)
            if transitioning and not layout_morph:
                self._transition_old_tex.use(1)
                self._transition_target_tex.use(2)
            elif not transitioning:
                assert weight_array is not None
                weight_array.use(1)
            prog["layer_index"].value = index
            if active:
                opacity = float(layer.opacity)
            elif transitioning:
                opacity = float(layer.opacity) if layer.opacity > 0.0 else 1.0
            else:
                opacity = 0.0
            prog["layer_opacity"].value = opacity
            prog["hue_rgb"].value = layer.hue_rgb
            prog["hue_mix"].value = float(layer.hue_mix)
            prog["flash_only"].value = 0
            prog["flash_rgb"].value = LAYER_FLASH_RGB
            prog["flash_alpha"].value = 0.0
            vao.render(moderngl.TRIANGLE_STRIP)
            if layer.flash_alpha >= LAYER_FLASH_MIN_ALPHA:
                apply_flash_blend()
                prog["flash_only"].value = 1
                prog["flash_alpha"].value = float(layer.flash_alpha)
                vao.render(moderngl.TRIANGLE_STRIP)

    def release(self) -> None:
        # detect_framebuffer wraps are references; do not GL-delete them.
        self._dest_fbos.clear()
        self._release_mask_texture()
        self._release_weight_array()
        self._release_mask_gen_targets()
        self._release_transition_textures()
        self._release_layer_tex_cache()
        self._release_layer_array()
        for attr in (
            "_checker_weight_vao",
            "_layout_mask_vao",
            "_layout_soft_vao",
            "_soft_transition_vao",
            "_plasma_soft_vao",
            "_plasma_hard_vao",
            "_soft_quad_vao",
            "_quad_vao",
        ):
            obj = getattr(self, attr, None)
            if obj is not None:
                obj.release()
                setattr(self, attr, None)
        if self._quad_buffer is not None:
            self._quad_buffer.release()
            self._quad_buffer = None
        for attr in (
            "_checker_weight_prog",
            "_layout_mask_prog",
            "_layout_soft_prog",
            "_soft_transition_prog",
            "_plasma_soft_prog",
            "_plasma_hard_prog",
            "_soft_prog",
            "_masked_prog",
        ):
            obj = getattr(self, attr, None)
            if obj is not None:
                obj.release()
                setattr(self, attr, None)
        self._ctx = None
        self._mask_cache_key = None
        self._clear_transition_state()
        self._current_weight_fields = None
        self.transitions.reset()
