"""Live render post-FX for the visualizer."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import numpy as np

from cleave.config_schema.render import (
    DEFAULT_HIGHLIGHT_ROLLOFF_CURVE,
    HighlightRolloffCurve,
)
from cleave.easing import fade_ramp_alpha
from cleave.gl_color_format import resolve_live_compositor_format
from cleave.layer_composite import apply_color_format
from cleave.viz.editor_mode_controls import is_preset_curation_mode
from cleave.viz.session import (
    BloomRuntime,
    ColourRuntime,
    FadeRuntime,
    LayoutRuntime,
    MirrorRuntime,
)

if TYPE_CHECKING:
    from cleave.gl_compositor import GlCompositor
    from cleave.gl_masked_compositor import GlMaskedCompositor
    from cleave.gl_post_process import GlPostProcess

ACES_AT_ONE = 2.54 / 3.16

DISPLAY_SHOULDER_THRESHOLD = 0.90
DISPLAY_SHOULDER_CEILING = 0.84
DISPLAY_SHOULDER_STRENGTH = 0.35
DISPLAY_SHOULDER_SOFTNESS = 0.70
DISPLAY_SHOULDER_CURVE: HighlightRolloffCurve = "rolloff"


def _smoothstep(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def _shoulder_filmic_lum(
    curve: HighlightRolloffCurve,
    norm: float,
    threshold: float,
    ceiling: float,
) -> float:
    span = ceiling - threshold
    if curve == "rolloff":
        reinhard = norm / (1.0 + norm)
        return threshold + span * (reinhard / 0.5)
    if curve == "smoothstep":
        return threshold + span * _smoothstep(norm)
    aces = (norm * (2.51 * norm + 0.03)) / (norm * (2.43 * norm + 0.59) + 0.14)
    return threshold + span * (aces / ACES_AT_ONE)


def _shoulder_filmic_lum_np(
    curve: HighlightRolloffCurve,
    norm: np.ndarray,
    threshold: float,
    ceiling: float,
) -> np.ndarray:
    span = ceiling - threshold
    if curve == "rolloff":
        reinhard = norm / (1.0 + norm)
        return threshold + span * (reinhard / 0.5)
    if curve == "smoothstep":
        return threshold + span * _smoothstep_np(norm)
    aces = (norm * (2.51 * norm + 0.03)) / (norm * (2.43 * norm + 0.59) + 0.14)
    return threshold + span * (aces / ACES_AT_ONE)


def highlight_rolloff_curve_index(curve: HighlightRolloffCurve) -> int:
    if curve == "rolloff":
        return 0
    if curve == "smoothstep":
        return 1
    return 2


def compress_highlight_luminance(
    lum: float,
    threshold: float,
    ceiling: float,
    strength: float,
    softness: float,
    curve: HighlightRolloffCurve = DEFAULT_HIGHLIGHT_ROLLOFF_CURVE,
) -> float:
    """Rec.709 luminance filmic highlight compression toward ceiling."""
    if lum <= threshold or strength <= 0.0:
        return lum

    ceiling = min(ceiling, threshold)
    excess = lum - threshold
    headroom = max(1.0 - threshold, 1e-6)
    norm = min(excess / headroom, 1.0)

    knee_width = max(softness * headroom, 1e-6)
    knee_t = _smoothstep(min(excess / knee_width, 1.0))

    linear_lum = threshold + excess * (1.0 - knee_t)

    filmic_lum = _shoulder_filmic_lum(curve, norm, threshold, ceiling)

    past_knee = max(0.0, excess - knee_width)
    shoulder_span = max(headroom - knee_width, 1e-6)
    shoulder_t = _smoothstep(min(past_knee / shoulder_span, 1.0))
    compressed = linear_lum * (1.0 - shoulder_t) + filmic_lum * shoulder_t

    eff_strength = min(max(strength, 0.0), 2.0)
    if eff_strength <= 1.0:
        return lum + (compressed - lum) * eff_strength

    extra = eff_strength - 1.0
    aggressive = threshold + (ceiling - threshold) * norm
    full = lum + (compressed - lum)
    return full + (aggressive - full) * extra


def _smoothstep_np(t: np.ndarray) -> np.ndarray:
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _compress_highlight_luminance_np(
    lum: np.ndarray,
    threshold: float,
    ceiling: float,
    strength: float,
    softness: float,
    curve: HighlightRolloffCurve = DEFAULT_HIGHLIGHT_ROLLOFF_CURVE,
) -> np.ndarray:
    ceiling = min(ceiling, threshold)
    excess = np.maximum(lum - threshold, 0.0)
    headroom = max(1.0 - threshold, 1e-6)
    norm = np.minimum(excess / headroom, 1.0)

    knee_width = max(softness * headroom, 1e-6)
    knee_t = _smoothstep_np(np.minimum(excess / knee_width, 1.0))
    linear_lum = threshold + excess * (1.0 - knee_t)

    filmic_lum = _shoulder_filmic_lum_np(curve, norm, threshold, ceiling)

    past_knee = np.maximum(excess - knee_width, 0.0)
    shoulder_span = max(headroom - knee_width, 1e-6)
    shoulder_t = _smoothstep_np(np.minimum(past_knee / shoulder_span, 1.0))
    compressed = linear_lum * (1.0 - shoulder_t) + filmic_lum * shoulder_t

    eff_strength = float(np.clip(strength, 0.0, 2.0))
    if eff_strength <= 0.0:
        return lum
    if eff_strength <= 1.0:
        return np.where(lum <= threshold, lum, lum + (compressed - lum) * eff_strength)

    extra = eff_strength - 1.0
    aggressive = threshold + (ceiling - threshold) * norm
    full = lum + (compressed - lum)
    boosted = full + (aggressive - full) * extra
    return np.where(lum <= threshold, lum, boosted)


# Display values are treated as gamma 2.2, as the GPU rolloff does.
_DISPLAY_GAMMA = 2.2
_GAMUT_STEPS = 10
_GAMUT_EPS = 1e-4
_LINEAR_TO_LMS = np.array(
    [
        [0.4122214708, 0.5363325363, 0.0514459929],
        [0.2119034982, 0.6806995451, 0.1073969566],
        [0.0883024619, 0.2817188376, 0.6299787005],
    ]
)
_LMS_TO_OKLAB = np.array(
    [
        [0.2104542553, 0.7936177850, -0.0040720468],
        [1.9779984951, -2.4285922050, 0.4505937099],
        [0.0259040371, 0.7827717662, -0.8086757660],
    ]
)
_OKLAB_TO_LMS = np.array(
    [
        [1.0, 0.3963377774, 0.2158037573],
        [1.0, -0.1055613458, -0.0638541728],
        [1.0, -0.0894841775, -1.2914855480],
    ]
)
_LMS_TO_LINEAR = np.array(
    [
        [4.0767416621, -3.3077115913, 0.2309699292],
        [-1.2684380046, 2.6097574011, -0.3413193965],
        [-0.0041960863, -0.7034186147, 1.7076147010],
    ]
)


def _signed_pow(c: np.ndarray, exponent: float) -> np.ndarray:
    return np.sign(c) * np.abs(c) ** exponent


def linear_to_oklab(rgb: np.ndarray) -> np.ndarray:
    """Linear sRGB (..., 3) to Oklab (L, a, b)."""
    lms = _signed_pow(rgb @ _LINEAR_TO_LMS.T, 1.0 / 3.0)
    return lms @ _LMS_TO_OKLAB.T


def oklab_to_linear(lab: np.ndarray) -> np.ndarray:
    """Oklab (..., 3) to linear sRGB."""
    lms = (lab @ _OKLAB_TO_LMS.T) ** 3
    return lms @ _LMS_TO_LINEAR.T


def _in_gamut(rgb: np.ndarray) -> np.ndarray:
    return np.all((rgb >= -_GAMUT_EPS) & (rgb <= 1.0 + _GAMUT_EPS), axis=-1)


def fit_gamut(lab: np.ndarray) -> np.ndarray:
    """Linear RGB for *lab*, each colour's chroma cut only as far as the
    display needs, keeping its lightness and hue."""
    lo = np.zeros(lab.shape[:-1])
    hi = np.ones(lab.shape[:-1])
    fits = _in_gamut(oklab_to_linear(lab))
    lo[fits] = 1.0
    for _ in range(_GAMUT_STEPS):
        mid = 0.5 * (lo + hi)
        trial = lab.copy()
        trial[..., 1:] *= mid[..., np.newaxis]
        ok = _in_gamut(oklab_to_linear(trial)) | fits
        lo = np.where(ok, mid, lo)
        hi = np.where(ok, hi, mid)
        lo[fits] = 1.0
    out = lab.copy()
    out[..., 1:] *= lo[..., np.newaxis]
    return oklab_to_linear(out)


def apply_highlight_rolloff_rgb(
    rgb: np.ndarray,
    threshold: float,
    ceiling: float,
    strength: float,
    softness: float,
    curve: HighlightRolloffCurve = DEFAULT_HIGHLIGHT_ROLLOFF_CURVE,
) -> np.ndarray:
    """Vectorized highlight rolloff on float RGB (H, W, 3) in 0..1.

    The CPU reference for the GPU pass: the luma curve sets how far each
    highlight comes down, and it comes down in Oklab lightness with hue and
    chroma kept, giving up chroma only where the display cannot show it.
    """
    if strength <= 0.0:
        return rgb

    lum = (
        0.2126 * rgb[..., 0]
        + 0.7152 * rgb[..., 1]
        + 0.0722 * rgb[..., 2]
    )
    new_lum = _compress_highlight_luminance_np(
        lum, threshold, ceiling, strength, softness, curve
    )
    touched = (lum > threshold) & (lum > 1e-4)
    if not np.any(touched):
        return rgb

    ratio = new_lum[touched] / lum[touched]
    lab = linear_to_oklab(_signed_pow(rgb[touched].astype(np.float64), _DISPLAY_GAMMA))
    lab[..., 0] *= np.maximum(ratio, 0.0) ** (_DISPLAY_GAMMA / 3.0)
    out = rgb.astype(np.float64, copy=True)
    out[touched] = np.clip(_signed_pow(fit_gamut(lab), 1.0 / _DISPLAY_GAMMA), 0.0, 1.0)
    return out.astype(rgb.dtype, copy=False)


def apply_highlight_rolloff_rgba(
    rgba: np.ndarray,
    threshold: float,
    ceiling: float,
    strength: float,
    softness: float,
    curve: HighlightRolloffCurve = DEFAULT_HIGHLIGHT_ROLLOFF_CURVE,
) -> bytes:
    """Apply highlight rolloff to uint8 RGBA (H, W, 4); returns GL upload bytes."""
    rgb = rgba[..., :3].astype(np.float32) / 255.0
    rgb_out = apply_highlight_rolloff_rgb(
        rgb, threshold, ceiling, strength, softness, curve
    )
    out = rgba.copy()
    out[..., :3] = np.clip(rgb_out * 255.0, 0.0, 255.0).astype(np.uint8)
    return out.tobytes()


def effective_hdr_compositing(hdr: bool, editor_mode: str, layout: LayoutRuntime) -> bool:
    """True when the live/offline path should use RGBA16F compositing.

    Only while the Washout Guards run (stack, switch on), and never in preset
    curation: see ``gl_color_format.resolve_live_compositor_format``.
    """
    if is_preset_curation_mode(editor_mode) or not layout.guards_live:
        return False
    return hdr


def hdr_display_shoulder_active(hdr: bool, editor_mode: str, layout: LayoutRuntime) -> bool:
    return effective_hdr_compositing(hdr, editor_mode, layout)


def sync_live_compositor_format(
    hdr: bool,
    editor_mode: str,
    layout: LayoutRuntime,
    compositor: GlCompositor,
    post_process: GlPostProcess,
    *,
    masked_compositor: GlMaskedCompositor | None = None,
) -> None:
    """Match compositor/post-process attachments to editor mode and layout.

    8-bit in curation, under split, and while the Washout Guards are off; a
    no-op when the format already matches.
    """
    fmt = resolve_live_compositor_format(
        hdr,
        preset_curation=is_preset_curation_mode(editor_mode),
        guards_live=layout.guards_live,
    )
    apply_color_format(fmt, compositor, post_process, masked_compositor)


def apply_hdr_display_shoulder(
    post_process: GlPostProcess,
    texture_id: int,
    width: int,
    height: int,
) -> None:
    post_process.apply_highlight_rolloff(
        texture_id,
        width,
        height,
        DISPLAY_SHOULDER_THRESHOLD,
        DISPLAY_SHOULDER_CEILING,
        DISPLAY_SHOULDER_STRENGTH,
        DISPLAY_SHOULDER_SOFTNESS,
        highlight_rolloff_curve_index(DISPLAY_SHOULDER_CURVE),
    )


def highlight_rolloff_active(layout: LayoutRuntime) -> bool:
    """Stack only, with the Washout Guards on: under split no pixel sums past its brightest layer."""
    return layout.highlight_rolloff.enabled and layout.guards_live


def chroma_boost_variant_index(variant: str) -> int:
    if variant == "saturation":
        return 0
    return 1


def apply_chroma_boost_rgb(
    rgb: np.ndarray,
    amount_pct: int,
    variant: str,
) -> np.ndarray:
    """Vectorized chroma boost on float RGB (H, W, 3) in 0..1."""
    if amount_pct <= 0:
        return rgb

    amount = amount_pct / 100.0
    lum = (
        0.2126 * rgb[..., 0]
        + 0.7152 * rgb[..., 1]
        + 0.0722 * rgb[..., 2]
    )
    if variant == "saturation":
        factor = 1.0 + amount
        return lum[..., np.newaxis] + (rgb - lum[..., np.newaxis]) * factor

    maxc = np.max(rgb, axis=-1)
    minc = np.min(rgb, axis=-1)
    sat = (maxc - minc) / (maxc + 1e-6)
    weight = 1.0 - sat
    factor = 1.0 + amount * weight
    return lum[..., np.newaxis] + (rgb - lum[..., np.newaxis]) * factor[..., np.newaxis]


def apply_chroma_boost_rgba(
    rgba: np.ndarray,
    amount_pct: int,
    variant: str,
) -> bytes:
    """Apply chroma boost to uint8 RGBA (H, W, 4); returns GL upload bytes."""
    rgb = rgba[..., :3].astype(np.float32) / 255.0
    rgb_out = apply_chroma_boost_rgb(rgb, amount_pct, variant)
    out = rgba.copy()
    out[..., :3] = np.clip(rgb_out * 255.0, 0.0, 255.0).astype(np.uint8)
    return out.tobytes()


def chroma_boost_active(layout: LayoutRuntime) -> bool:
    """Stack only, with the Washout Guards on: a split shows each layer as it is."""
    cb = layout.chroma_boost
    return cb.enabled and cb.amount_pct > 0 and layout.guards_live


_MIRROR_MODE_INDEX = {"horizontal": 0, "vertical": 1, "quad": 2, "kaleidoscope": 3}


def post_fx_mirror_active(mirror: MirrorRuntime, *, enabled: bool, solo: bool) -> bool:
    """Mirror runs when switched on, outside curation and solo."""
    return enabled and not solo and mirror.enabled


def mirror_mode_index(mode: str) -> int:
    return _MIRROR_MODE_INDEX[mode]


def mirror_angle_rad(mirror: MirrorRuntime, t_sec: float) -> float:
    """The kaleidoscope's turn at *t_sec*: rotation plus spin over song time,
    so scrubbing and the offline render land on the same pattern."""
    degrees = (mirror.rotation_deg + mirror.spin_deg_per_sec * t_sec) % 360.0
    return math.radians(degrees)


def apply_post_fx_mirror(
    post_process: GlPostProcess,
    texture_id: int,
    width: int,
    height: int,
    mirror: MirrorRuntime,
    t_sec: float,
) -> None:
    post_process.apply_post_fx_mirror(
        texture_id,
        width,
        height,
        mode=mirror_mode_index(mirror.mode),
        flip=mirror.flip,
        segments=mirror.segments,
        angle_rad=mirror_angle_rad(mirror, t_sec),
        zoom=mirror.zoom_pct / 100.0,
    )


def post_fx_bloom_active(bloom: BloomRuntime, *, enabled: bool, solo: bool) -> bool:
    """Bloom runs when switched on with some strength, outside curation and solo."""
    return enabled and not solo and bloom.enabled and bloom.strength_pct > 0


def bloom_blend_index(blend: str) -> int:
    return 0 if blend == "screen" else 1


def bloom_radius_px(radius_pct: float, frame_height: int) -> float:
    """The glow's reach in pixels: a share of the frame height, so a small
    preview and a full-size render glow alike."""
    return radius_pct / 100.0 * frame_height


def apply_post_fx_bloom(
    post_process: GlPostProcess,
    texture_id: int,
    width: int,
    height: int,
    bloom: BloomRuntime,
) -> None:
    post_process.apply_post_fx_bloom(
        texture_id,
        width,
        height,
        threshold=bloom.threshold_pct / 100.0,
        radius_px=bloom_radius_px(bloom.radius_pct, height),
        strength=bloom.strength_pct / 100.0,
        blend=bloom_blend_index(bloom.blend),
    )


# How far each colour setting reaches at its ends (+/-100%). Brightness and
# contrast span one stop either way; the tone settings stay gentle, because a
# Milkdrop frame is mostly black and lifted shadows turn it grey fast.
COLOUR_TEMPERATURE_REACH = 0.2
COLOUR_SHADOWS_REACH = 0.2
COLOUR_HIGHLIGHTS_REACH = 0.5


def colour_is_neutral(colour: ColourRuntime) -> bool:
    return (
        colour.brightness_pct == 0
        and colour.contrast_pct == 0
        and colour.saturation_pct == 100
        and colour.hue_deg == 0
        and colour.temperature_pct == 0
        and colour.shadows_pct == 0
        and colour.midtones_pct == 0
        and colour.highlights_pct == 0
    )


def post_fx_colour_active(colour: ColourRuntime, *, enabled: bool, solo: bool) -> bool:
    """Colour runs when switched on with a setting off neutral, outside
    curation and solo."""
    return enabled and not solo and colour.enabled and not colour_is_neutral(colour)


def colour_shader_values(colour: ColourRuntime) -> dict[str, object]:
    """The colour pass's uniforms for *colour*'s settings."""
    warm = colour.temperature_pct / 100.0 * COLOUR_TEMPERATURE_REACH
    return {
        "white_balance": (1.0 + warm, 1.0, 1.0 - warm),
        "lift": colour.shadows_pct / 100.0 * COLOUR_SHADOWS_REACH,
        # Raising midtones lowers the power, which brightens them.
        "gamma_exp": 2.0 ** (-colour.midtones_pct / 100.0),
        "gain": 1.0 + colour.highlights_pct / 100.0 * COLOUR_HIGHLIGHTS_REACH,
        "exposure": 2.0 ** (colour.brightness_pct / 100.0),
        "contrast": 2.0 ** (colour.contrast_pct / 100.0),
        "hue_rad": math.radians(colour.hue_deg),
        "saturation": colour.saturation_pct / 100.0,
    }


def apply_post_fx_colour(
    post_process: GlPostProcess,
    texture_id: int,
    width: int,
    height: int,
    colour: ColourRuntime,
) -> None:
    post_process.apply_post_fx_colour(
        texture_id, width, height, **colour_shader_values(colour)
    )


def live_frame_fade_alpha(
    t_sec: float,
    duration_sec: float,
    fade: FadeRuntime,
    *,
    enabled: bool,
    solo: bool,
) -> float:
    if not enabled or solo or not fade.enabled:
        return 1.0
    fin = fade.fade_in
    fout = fade.fade_out
    alpha_in = fade_ramp_alpha(t_sec, fin.start, fin.end, fin.type)
    alpha_out = fade_ramp_alpha(
        duration_sec - t_sec, fout.end, fout.start, fout.type
    )
    return alpha_in * alpha_out
