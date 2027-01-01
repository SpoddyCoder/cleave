"""Split mask generators and GL upload helpers (hard and feathered weights)."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from functools import lru_cache

import numpy as np
from OpenGL.GL import (
    GL_CLAMP_TO_EDGE,
    GL_NEAREST,
    GL_R8,
    GL_RED,
    GL_TEXTURE_2D,
    GL_TEXTURE_2D_ARRAY,
    GL_TEXTURE_MAG_FILTER,
    GL_TEXTURE_MIN_FILTER,
    GL_TEXTURE_WRAP_R,
    GL_TEXTURE_WRAP_S,
    GL_TEXTURE_WRAP_T,
    GL_UNSIGNED_BYTE,
    glBindTexture,
    glDeleteTextures,
    glGenTextures,
    glPixelStorei,
    glTexImage2D,
    glTexImage3D,
    glTexParameteri,
    glTexSubImage2D,
    glTexSubImage3D,
    GL_UNPACK_ALIGNMENT,
)

# Value-noise plasma (shared by CPU generators and GPU shader port).
PLASMA_HASH_X_MULT = 374_761_393
PLASMA_HASH_Y_MULT = 668_265_263
PLASMA_HASH_SEED_MULT = 1_274_126_177
PLASMA_HASH_MIX_MULT = 1_274_126_177
PLASMA_LAYER_SEED_STEP = 97_331
PLASMA_LAYER_BLEND_SEED_OFFSET = 224_682
PLASMA_LAYER_FREQ_SCALE = 0.17
PLASMA_LAYER_BLEND_PRIMARY = 0.65
PLASMA_LAYER_BLEND_SECONDARY = 0.35
PLASMA_FREQ_BASE = 2.0
PLASMA_FREQ_MIN = 0.25
PLASMA_HASH_DIVISOR = 4_294_967_295.0
SPLIT_DENSITY_MIN = 1.0
SPLIT_DENSITY_MAX = 10.0
DEFAULT_SPLIT_DENSITY = 1.0


@dataclass(frozen=True)
class SplitMaskParams:
    """Split mask settings passed into the masked compositor."""

    mask_type: str
    feather_pct: int
    density: float
    invert: bool
    seed: int


def split_invert_display(invert: bool) -> str:
    return "on" if invert else "off"


def split_feather_half_width(feather_pct: int) -> float:
    """Tent half-width: 0.5 at 0% (no overlap) to 1.0 at 100% (current soft)."""
    pct = max(0, min(100, int(feather_pct)))
    return 0.5 + 0.5 * (pct / 100.0)


def split_plasma_power(feather_pct: int) -> float:
    """Plasma field exponent: 1.0 at 100%; higher as feather approaches 0."""
    pct = max(0, min(100, int(feather_pct)))
    if pct <= 0:
        return 1.0
    return 100.0 / float(pct)


def _gl_name(gen_fn, count: int = 1) -> int:
    names = gen_fn(count)
    try:
        return int(names[0])
    except (TypeError, IndexError):
        return int(names)


def _validate_mask_dims(width: int, height: int, layer_count: int) -> None:
    if int(width) <= 0:
        raise ValueError("width must be positive")
    if int(height) <= 0:
        raise ValueError("height must be positive")
    if int(layer_count) <= 0:
        raise ValueError("layer_count must be positive")


def _resolve_active_flags(
    layer_count: int,
    active_flags: tuple[bool, ...] | None,
) -> tuple[bool, ...]:
    if active_flags is None:
        return tuple(True for _ in range(layer_count))
    if len(active_flags) != layer_count:
        raise ValueError(
            f"active_flags length {len(active_flags)} != layer_count {layer_count}"
        )
    return tuple(bool(flag) for flag in active_flags)


def _region_flags(
    layer_count: int, active_flags: tuple[bool, ...] | None, invert: bool
) -> tuple[bool, ...]:
    """Which regions to lay out, counted before invert hands them to layers.

    Invert gives region i to layer ``layer_count - 1 - i``, so a region is
    wanted when that layer is active, not when layer i is.
    """
    flags = _resolve_active_flags(layer_count, active_flags)
    return flags[::-1] if invert else flags


def _active_layer_indices(active_flags: tuple[bool, ...]) -> list[int]:
    return [index for index, flag in enumerate(active_flags) if flag]


def _clamp_density(density: float) -> float:
    return max(SPLIT_DENSITY_MIN, min(SPLIT_DENSITY_MAX, float(density)))


def _subdivision_count(layer_count: int, density: float) -> int:
    """Segment count = round(layer_count * density); minimum equals *layer_count*.

    Density is a multiplier: 1.0x = one segment per layer, 10.0x = ten per layer.
    """
    density = _clamp_density(density)
    return max(layer_count, int(round(layer_count * density)))


# Weighs a checker grid's drift from the density's tile count against how far
# its tiles are from square: 1.0 weighs both alike, lower favours square tiles.
_CHECKER_COUNT_WEIGHT = 0.8
# Largest tile count tried, as a multiple of the density's target.
_CHECKER_MAX_TILE_FACTOR = 4


def checker_grid_dims(
    width: int, height: int, layer_count: int, density: float
) -> tuple[int, int]:
    """Column and row tile counts for checker patterns at *width* x *height*.

    The tile count is always a multiple of *layer_count*, so every layer gets
    the same number of tiles. Among those grids, picks the best balance of
    square tiles and a count near ``layer_count * density``. Three or more
    layers always get at least two rows and columns, so they never form
    plain strips or bars.
    """
    # Rounded so a preview a pixel off the project's shape picks the same grid.
    log_aspect = round(math.log(float(width) / float(height)), 2)
    return _checker_grid(
        log_aspect, int(layer_count), _subdivision_count(layer_count, density)
    )


@lru_cache(maxsize=256)
def _checker_grid(
    log_aspect: float, layer_count: int, target: int
) -> tuple[int, int]:
    best: tuple[float, int, int] | None = None
    grid = (layer_count, 1)
    for tiles in range(
        layer_count, target * _CHECKER_MAX_TILE_FACTOR + 1, layer_count
    ):
        drift = math.log(tiles / target)
        for cols in range(1, tiles + 1):
            if tiles % cols:
                continue
            rows = tiles // cols
            if layer_count > 2 and min(cols, rows) < 2:
                continue
            stretch = log_aspect + math.log(rows / cols)
            # Squared, so a little stretch is cheap and density keeps its effect.
            cost = stretch**2 + _CHECKER_COUNT_WEIGHT * drift**2
            # Ties go to fewer tiles, then to more columns.
            rank = (round(cost, 9), tiles, -cols)
            if best is None or rank < best:
                best = rank
                grid = (cols, rows)
    return grid


def checker_row_step(cols: int, layer_count: int) -> int:
    """Layers the checker cycle advances from one row to the next.

    Tiles are dealt to layers in reading order, which shares them out evenly.
    When a row holds whole cycles that would stack each layer in a column, so
    each row shifts by one instead.
    """
    return int(cols) % int(layer_count) or 1


def _checker_tile_layer(
    row: np.ndarray, col: np.ndarray, cols: int, layer_count: int
) -> np.ndarray:
    """Layer index for checker tiles; neighbours across and down differ."""
    return (col + row * checker_row_step(cols, layer_count)) % layer_count


def _apply_invert(region: np.ndarray, layer_count: int, invert: bool) -> np.ndarray:
    if not invert:
        return region.astype(np.uint8, copy=False)
    return (layer_count - 1 - region.astype(np.int64)).astype(np.uint8)


def _cover_zero_mass(fields: np.ndarray, winner: np.ndarray) -> np.ndarray:
    """Assign weight 1 to *winner* where every channel is 0 (exact boundaries)."""
    total = np.sum(fields, axis=0)
    uncovered = total <= 0.0
    if not np.any(uncovered):
        return fields
    out = fields.copy()
    ys, xs = np.nonzero(uncovered)
    out[:, ys, xs] = 0.0
    out[winner[ys, xs].astype(np.int64), ys, xs] = 1.0
    return out


def _zero_inactive_fields(
    fields: np.ndarray, active_flags: tuple[bool, ...]
) -> np.ndarray:
    """Zero weight fields for inactive slots (caller renormalizes)."""
    out = fields
    for index, flag in enumerate(active_flags):
        if not flag:
            if out is fields:
                out = fields.copy()
            out[index] = 0.0
    return out


def generate_strips_mask(
    width: int,
    height: int,
    layer_count: int,
    density: float = DEFAULT_SPLIT_DENSITY,
    invert: bool = False,
    active_flags: tuple[bool, ...] | None = None,
) -> np.ndarray:
    """Return a (H, W) uint8 region-index mask of vertical strips.

    Each element is a layer index in ``0 .. layer_count-1``. Density is a
    multiplier of segments per active layer (1.0x = one strip per active
    layer); inactive slots are omitted and neighbors widen. Invert reverses
    assignment order. Every row is identical.
    """
    _validate_mask_dims(width, height, layer_count)
    width = int(width)
    height = int(height)
    layer_count = int(layer_count)
    flags = _region_flags(layer_count, active_flags, invert)
    active = _active_layer_indices(flags)
    if not active:
        return np.zeros((height, width), dtype=np.uint8)
    n_active = len(active)
    strip_count = _subdivision_count(n_active, density)
    xs = np.arange(width, dtype=np.int64)
    strip_index = np.minimum(
        (xs * strip_count) // width,
        strip_count - 1,
    )
    active_arr = np.asarray(active, dtype=np.uint8)
    row = active_arr[strip_index % n_active]
    row = _apply_invert(row, layer_count, invert)
    return np.broadcast_to(row, (height, width)).copy()


def generate_bars_mask(
    width: int,
    height: int,
    layer_count: int,
    density: float = DEFAULT_SPLIT_DENSITY,
    invert: bool = False,
    active_flags: tuple[bool, ...] | None = None,
) -> np.ndarray:
    """Return a (H, W) uint8 region-index mask of horizontal bars.

    Each element is a layer index in ``0 .. layer_count-1``. Density is a
    multiplier of segments per active layer (1.0x = one bar per active
    layer); inactive slots are omitted and neighbors widen. Invert reverses
    assignment order. Every column is identical.
    """
    _validate_mask_dims(width, height, layer_count)
    width = int(width)
    height = int(height)
    layer_count = int(layer_count)
    flags = _region_flags(layer_count, active_flags, invert)
    active = _active_layer_indices(flags)
    if not active:
        return np.zeros((height, width), dtype=np.uint8)
    n_active = len(active)
    bar_count = _subdivision_count(n_active, density)
    ys = np.arange(height, dtype=np.int64)
    bar_index = np.minimum(
        (ys * bar_count) // height,
        bar_count - 1,
    )
    active_arr = np.asarray(active, dtype=np.uint8)
    col = active_arr[bar_index % n_active]
    col = _apply_invert(col, layer_count, invert)
    return np.broadcast_to(col[:, None], (height, width)).copy()


def _radial_default_rotation(wedge_count: int) -> float:
    """Default rotation, in turns, so wedges avoid flat axis-aligned splits.

    Without an offset, 2 wedges are a horizontal split and 4 form a plus.
    An eighth of a turn for n <= 4 puts the cuts of 2 and 4 wedges on the
    frame's corners; half a wedge thereafter centres one wedge on the left.
    """
    return 0.5 / max(int(wedge_count), 4)


def _radial_position(width: int, height: int, rotation: float) -> np.ndarray:
    """Return (H, W) position around the frame in [0, 1), plus *rotation* turns.

    A pixel's position is how far round the frame's edge the ray from the
    centre through it lands, with each side counting as a quarter. Equal
    intervals of position cover equal areas at any aspect ratio, where equal
    angles would favour the frame's longer axis. Starts mid-left and runs
    through the bottom edge. Row 0 is the GL bottom edge.
    """
    xs = (np.arange(width, dtype=np.float64) + 0.5) / width * 2.0 - 1.0
    ys = (np.arange(height, dtype=np.float64) + 0.5) / height * 2.0 - 1.0
    xx, yy = np.meshgrid(xs, ys)
    # Project onto the edge of the [-1, 1] square; the exact centre stays 0.
    reach = np.maximum(np.maximum(np.abs(xx), np.abs(yy)), 1e-12)
    u = xx / reach
    v = yy / reach
    eighths = np.where(
        np.abs(xx) >= np.abs(yy),
        np.where(xx < 0.0, -v, 4.0 + v),
        np.where(yy < 0.0, 2.0 + u, 6.0 - u),
    )
    return np.mod(eighths / 8.0 + float(rotation), 1.0)


def _radial_default_position(
    width: int,
    height: int,
    wedge_count: int,
) -> np.ndarray:
    """Return (H, W) position around the frame with the default rotation."""
    return _radial_position(width, height, _radial_default_rotation(wedge_count))


def generate_radial_mask(
    width: int,
    height: int,
    layer_count: int,
    density: float = DEFAULT_SPLIT_DENSITY,
    invert: bool = False,
    active_flags: tuple[bool, ...] | None = None,
) -> np.ndarray:
    """Return a (H, W) uint8 mask of equal-area wedges from the frame center.

    Density is a multiplier of wedges per active layer (1.0x = one wedge per
    active layer). Inactive slots are omitted and neighbors widen. Every
    wedge covers the same area at any aspect ratio, with a default rotation
    so low segment counts are diagonal rather than flat splits.
    Row 0 is the GL bottom edge (uv.y = 0).
    """
    _validate_mask_dims(width, height, layer_count)
    width = int(width)
    height = int(height)
    layer_count = int(layer_count)
    flags = _region_flags(layer_count, active_flags, invert)
    active = _active_layer_indices(flags)
    if not active:
        return np.zeros((height, width), dtype=np.uint8)
    n_active = len(active)
    wedge_count = _subdivision_count(n_active, density)
    position = _radial_default_position(width, height, wedge_count)
    wedge_index = np.minimum(
        (position * wedge_count).astype(np.int64),
        wedge_count - 1,
    )
    active_arr = np.asarray(active, dtype=np.uint8)
    region = active_arr[wedge_index % n_active]
    return _apply_invert(region, layer_count, invert)


_HARD_LAYOUT_1D_TYPES = frozenset({"strips", "bars", "radial"})

# Owner of an interval that no layer fills; it draws as black. Past any layer
# index, and the largest value a uint8 mask can hold.
EMPTY_LAYER = 255


@dataclass(frozen=True)
class HardLayout1D:
    """1D territories for a hard strips, bars, or radial frame.

    *cuts* is monotonic and includes 0 and 1. *layers[i]* owns
    ``[cuts[i], cuts[i + 1])``. Zero-width intervals are kept (arriving or
    departing) and receive no pixels when rasterized. ``EMPTY_LAYER`` owns
    space that no layer fills, so it draws as black. *rotation* is the
    radial offset in turns around the frame; strips and bars store 0.0.
    """

    cuts: tuple[float, ...]
    layers: tuple[int, ...]
    rotation: float
    mask_type: str

    def occupied_slots(self) -> frozenset[int]:
        """Slot indices that own a positive-width interval."""
        return frozenset(
            int(layer)
            for index, layer in enumerate(self.layers)
            if layer != EMPTY_LAYER and self.cuts[index + 1] > self.cuts[index]
        )


def _hard_1d_layer_sequence(
    active_flags: tuple[bool, ...],
    density: float,
    invert: bool,
) -> list[int]:
    flags = _region_flags(len(active_flags), active_flags, invert)
    active = _active_layer_indices(flags)
    if not active:
        return [EMPTY_LAYER]
    n_active = len(active)
    count = _subdivision_count(n_active, density)
    sequence = np.asarray(
        [active[index % n_active] for index in range(count)],
        dtype=np.uint8,
    )
    sequence = _apply_invert(sequence, len(flags), invert)
    return [int(layer) for layer in sequence]


def _equal_width_cuts(count: int) -> tuple[float, ...]:
    return tuple(index / count for index in range(count + 1))


def _interval_widths(layout: HardLayout1D) -> tuple[float, ...]:
    return tuple(
        layout.cuts[index + 1] - layout.cuts[index]
        for index in range(len(layout.layers))
    )


def _align_interval_sequences(
    old_layers: tuple[int, ...],
    old_widths: tuple[float, ...],
    new_layers: tuple[int, ...],
    new_widths: tuple[float, ...],
) -> list[tuple[int, float, float]]:
    """Align intervals by layer identity in cycle order.

    Shared occurrences keep a slot (widths lerp). Unmatched new layers
    arrive at width 0; unmatched old layers depart to width 0.
    """
    aligned: list[tuple[int, float, float]] = []
    old_index = 0
    new_index = 0
    old_count = len(old_layers)
    new_count = len(new_layers)
    while old_index < old_count or new_index < new_count:
        if old_index < old_count and new_index < new_count:
            old_layer = old_layers[old_index]
            new_layer = new_layers[new_index]
            if old_layer == new_layer:
                aligned.append(
                    (old_layer, old_widths[old_index], new_widths[new_index])
                )
                old_index += 1
                new_index += 1
                continue
            # Depart when the old head is absent from the remaining new
            # sequence; otherwise spawn the new head at this cut.
            if old_layer not in new_layers[new_index:]:
                aligned.append((old_layer, old_widths[old_index], 0.0))
                old_index += 1
                continue
            if new_layer not in old_layers[old_index:]:
                aligned.append((new_layer, 0.0, new_widths[new_index]))
                new_index += 1
                continue
            aligned.append((old_layer, old_widths[old_index], 0.0))
            old_index += 1
            continue
        if old_index < old_count:
            aligned.append((old_layers[old_index], old_widths[old_index], 0.0))
            old_index += 1
            continue
        aligned.append((new_layers[new_index], 0.0, new_widths[new_index]))
        new_index += 1
    return aligned


def _cuts_from_widths(widths: list[float]) -> tuple[float, ...]:
    total = float(sum(widths))
    if total <= 0.0:
        return (0.0, 1.0)
    cuts = [0.0]
    acc = 0.0
    for width in widths:
        acc += width
        cuts.append(acc / total)
    cuts[-1] = 1.0
    return tuple(cuts)


def hard_layout_1d(
    mask_type: str,
    active_flags: tuple[bool, ...],
    density: float,
    invert: bool,
) -> HardLayout1D:
    """Return equal-width 1D intervals for a static hard strips, bars, or radial frame.

    Layer indices match ``generate_strips_mask`` / ``generate_bars_mask`` /
    ``generate_radial_mask`` (invert is applied here). All-inactive flags
    yield one full-width interval of ``EMPTY_LAYER``. Radial rotation matches those
    generators for the same segment count; strips and bars store 0.0.
    """
    if mask_type not in _HARD_LAYOUT_1D_TYPES:
        raise ValueError(
            f"hard 1D layout requires strips, bars, or radial, got {mask_type!r}"
        )
    flags = tuple(bool(flag) for flag in active_flags)
    if not flags:
        raise ValueError("active_flags must be non-empty")
    layers = tuple(_hard_1d_layer_sequence(flags, density, invert))
    cuts = _equal_width_cuts(len(layers))
    rotation = 0.0
    if mask_type == "radial" and any(flags):
        rotation = _radial_default_rotation(len(layers))
    return HardLayout1D(
        cuts=cuts,
        layers=layers,
        rotation=rotation,
        mask_type=mask_type,
    )


def lerp_hard_layout_1d(
    old: HardLayout1D,
    new: HardLayout1D,
    t: float,
) -> HardLayout1D:
    """Lerp interval widths (and radial rotation) from *old* toward *new*.

    Alignment is by layer identity in cycle order, not by mixing weight
    fields. Arriving intervals start at width 0 beside the adjacent cut;
    departing intervals shrink to 0. Zero-width slots are retained.
    """
    if old.mask_type != new.mask_type:
        raise ValueError(
            f"cannot lerp {old.mask_type!r} layout with {new.mask_type!r}"
        )
    if old.mask_type not in _HARD_LAYOUT_1D_TYPES:
        raise ValueError(
            f"hard 1D layout requires strips, bars, or radial, got {old.mask_type!r}"
        )
    amount = min(1.0, max(0.0, float(t)))
    aligned = _align_interval_sequences(
        old.layers,
        _interval_widths(old),
        new.layers,
        _interval_widths(new),
    )
    if not aligned:
        return HardLayout1D(
            cuts=(0.0, 1.0),
            layers=(EMPTY_LAYER,),
            rotation=(1.0 - amount) * old.rotation + amount * new.rotation,
            mask_type=old.mask_type,
        )
    layers = tuple(layer for layer, _old_w, _new_w in aligned)
    widths = [
        (1.0 - amount) * old_w + amount * new_w
        for _layer, old_w, new_w in aligned
    ]
    return HardLayout1D(
        cuts=_cuts_from_widths(widths),
        layers=layers,
        rotation=(1.0 - amount) * old.rotation + amount * new.rotation,
        mask_type=old.mask_type,
    )


def rasterize_hard_layout_1d(
    layout: HardLayout1D,
    width: int,
    height: int,
    mask_type: str,
) -> np.ndarray:
    """Rasterize *layout* to a (H, W) uint8 layer-index mask.

    Strips are a 1-row broadcast (pixel *x* uses the left edge *x / width*).
    Bars are a 1-column broadcast (pixel *y* uses the bottom edge *y / height*).
    Radial compares the position around the frame, offset by
    *layout.rotation*, against *layout.cuts*. Zero-width intervals receive no pixels.
    """
    if mask_type not in _HARD_LAYOUT_1D_TYPES:
        raise ValueError(
            f"hard 1D layout requires strips, bars, or radial, got {mask_type!r}"
        )
    if mask_type != layout.mask_type:
        raise ValueError(
            f"mask_type {mask_type!r} does not match layout {layout.mask_type!r}"
        )
    width = int(width)
    height = int(height)
    if width <= 0:
        raise ValueError("width must be positive")
    if height <= 0:
        raise ValueError("height must be positive")
    if not layout.layers:
        return np.zeros((height, width), dtype=np.uint8)
    if not np.any(np.diff(layout.cuts) > 0.0):
        return np.zeros((height, width), dtype=np.uint8)

    if mask_type == "strips":
        xs = np.arange(width, dtype=np.float64)
        row = _assign_hard_layout_layers(layout, xs / float(width))
        return np.broadcast_to(row, (height, width)).copy()
    elif mask_type == "bars":
        ys = np.arange(height, dtype=np.float64)
        col = _assign_hard_layout_layers(layout, ys / float(height))
        return np.broadcast_to(col[:, None], (height, width)).copy()
    else:
        position = _radial_position(width, height, layout.rotation)
        return _assign_hard_layout_layers(layout, position)


def _assign_hard_layout_layers(
    layout: HardLayout1D, positions: np.ndarray
) -> np.ndarray:
    cuts = np.asarray(layout.cuts, dtype=np.float64)
    layers = np.asarray(layout.layers, dtype=np.uint8)
    index = np.searchsorted(cuts, positions, side="right") - 1
    return layers[np.clip(index, 0, len(layers) - 1)]


def _soft_layout_interval_fields(
    layout: HardLayout1D,
    positions: np.ndarray,
    layer_count: int,
    feather_pct: int,
    *,
    wrap: bool,
) -> np.ndarray:
    """Accumulate 1D tents at *positions*; shape ``(layer_count, *positions)``."""
    half_scale = split_feather_half_width(feather_pct)
    fields = np.zeros((layer_count,) + positions.shape, dtype=np.float64)
    for index, layer in enumerate(layout.layers):
        width = layout.cuts[index + 1] - layout.cuts[index]
        if width <= 0.0:
            continue
        center = 0.5 * (layout.cuts[index] + layout.cuts[index + 1])
        half = width * half_scale
        delta = np.abs(positions - center)
        if wrap:
            delta = np.minimum(delta, 1.0 - delta)
        fields[int(layer)] += np.maximum(0.0, 1.0 - delta / half)
    return fields


def rasterize_soft_layout_1d(
    layout: HardLayout1D,
    width: int,
    height: int,
    layer_count: int,
    feather_pct: int,
) -> np.ndarray:
    """Rasterize *layout* to (N, H, W) float tent weights.

    Interval ``i`` owns ``[cuts[i], cuts[i + 1])`` with tent half-width
    ``w * split_feather_half_width(feather_pct)``. Zero-width
    arriving or departing intervals contribute no mass. Pixels with zero
    total mass take the hard winner from *cuts*. Strips are a 1-row
    broadcast. Bars are a 1-column broadcast. Radial uses the
    position around the frame and wraps in [0, 1). Equal-width layouts match
    ``generate_soft_weight_fields`` for the same feather. ``EMPTY_LAYER``
    intervals have no channel, so their share is missing from the total.
    """
    if EMPTY_LAYER in layout.layers:
        spare = int(layer_count)
        layers = tuple(
            spare if layer == EMPTY_LAYER else layer for layer in layout.layers
        )
        return rasterize_soft_layout_1d(
            replace(layout, layers=layers), width, height, spare + 1, feather_pct
        )[:spare]
    if layout.mask_type not in _HARD_LAYOUT_1D_TYPES:
        raise ValueError(
            f"soft 1D layout requires strips, bars, or radial, got {layout.mask_type!r}"
        )
    width = int(width)
    height = int(height)
    layer_count = int(layer_count)
    if width <= 0:
        raise ValueError("width must be positive")
    if height <= 0:
        raise ValueError("height must be positive")
    if layer_count <= 0:
        raise ValueError("layer_count must be positive")
    if not layout.layers or not np.any(np.diff(layout.cuts) > 0.0):
        return np.zeros((layer_count, height, width), dtype=np.float64)

    if layout.mask_type == "strips":
        xs = (np.arange(width, dtype=np.float64) + 0.5) / float(width)
        row = _soft_layout_interval_fields(
            layout, xs, layer_count, feather_pct, wrap=False
        )
        fields = np.broadcast_to(row[:, None, :], (layer_count, height, width)).copy()
        winner = np.broadcast_to(
            _assign_hard_layout_layers(layout, xs), (height, width)
        )
        return _cover_zero_mass(fields, winner)
    elif layout.mask_type == "bars":
        ys = (np.arange(height, dtype=np.float64) + 0.5) / float(height)
        col_fields = _soft_layout_interval_fields(
            layout, ys, layer_count, feather_pct, wrap=False
        )
        fields = np.broadcast_to(
            col_fields[:, :, None], (layer_count, height, width)
        ).copy()
        winner = np.broadcast_to(
            _assign_hard_layout_layers(layout, ys)[:, None], (height, width)
        )
        return _cover_zero_mass(fields, winner)
    else:
        position = _radial_position(width, height, layout.rotation)
        fields = _soft_layout_interval_fields(
            layout, position, layer_count, feather_pct, wrap=True
        )
        winner = _assign_hard_layout_layers(layout, position)
        return _cover_zero_mass(fields, winner)


def generate_checker_mask(
    width: int,
    height: int,
    layer_count: int,
    density: float = DEFAULT_SPLIT_DENSITY,
    invert: bool = False,
    active_flags: tuple[bool, ...] | None = None,
) -> np.ndarray:
    """Return a (H, W) uint8 mask of grid tiles shared evenly by layers.

    Density is a multiplier of tiles per layer; the count is approximate, so
    tiles stay close to square, but every layer gets the same number.
    Inactive slots keep a channel index of 0 weight after soft renormalize;
    hard mode maps tiles onto active slots only. Row 0 is the GL bottom edge.
    """
    _validate_mask_dims(width, height, layer_count)
    width = int(width)
    height = int(height)
    layer_count = int(layer_count)
    flags = _region_flags(layer_count, active_flags, invert)
    active = _active_layer_indices(flags)
    if not active:
        return np.zeros((height, width), dtype=np.uint8)
    n_active = len(active)
    cols, rows = checker_grid_dims(width, height, n_active, density)
    xs = np.arange(width, dtype=np.int64)
    ys = np.arange(height, dtype=np.int64)
    # Sampled at pixel centres, like the weight fields and the shader.
    col = ((2 * xs + 1) * cols) // (2 * width)
    row = ((2 * ys + 1) * rows) // (2 * height)
    active_arr = np.asarray(active, dtype=np.uint8)
    tiles = active_arr[
        _checker_tile_layer(
            np.arange(rows)[:, None], np.arange(cols), cols, n_active
        )
    ]
    region = tiles[:, col][row]
    return _apply_invert(region, layer_count, invert)


def _hash_u32(x: np.ndarray, y: np.ndarray, seed: int) -> np.ndarray:
    """Deterministic 32-bit hash of integer lattice points."""
    n = (
        x.astype(np.int64) * PLASMA_HASH_X_MULT
        + y.astype(np.int64) * PLASMA_HASH_Y_MULT
        + int(seed) * PLASMA_HASH_SEED_MULT
    ) & np.int64(0xFFFFFFFF)
    n = (n ^ (n >> 13)) * np.int64(PLASMA_HASH_MIX_MULT)
    return (n & np.int64(0xFFFFFFFF)).astype(np.uint32)


def _value_noise_2d(
    width: int,
    height: int,
    *,
    frequency: float,
    seed: int,
) -> np.ndarray:
    """Bilinear value noise in [0, 1), shape (H, W). Row 0 = GL bottom."""
    frequency = max(PLASMA_FREQ_MIN, float(frequency))
    xs = (np.arange(width, dtype=np.float64) + 0.5) / width * frequency
    ys = (np.arange(height, dtype=np.float64) + 0.5) / height * frequency
    xx, yy = np.meshgrid(xs, ys)
    x0 = np.floor(xx).astype(np.int64)
    y0 = np.floor(yy).astype(np.int64)
    fx = xx - x0
    fy = yy - y0
    # Smoothstep fade.
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)

    def lattice(ix: np.ndarray, iy: np.ndarray) -> np.ndarray:
        return _hash_u32(ix, iy, seed).astype(np.float64) / PLASMA_HASH_DIVISOR

    v00 = lattice(x0, y0)
    v10 = lattice(x0 + 1, y0)
    v01 = lattice(x0, y0 + 1)
    v11 = lattice(x0 + 1, y0 + 1)
    v0 = v00 * (1.0 - ux) + v10 * ux
    v1 = v01 * (1.0 - ux) + v11 * ux
    return v0 * (1.0 - uy) + v1 * uy


def _plasma_fields(
    width: int,
    height: int,
    layer_count: int,
    *,
    density: float,
    seed: int,
) -> np.ndarray:
    """Return (N, H, W) float plasma fields in [0, 1). Row 0 = GL bottom."""
    density = _clamp_density(density)
    # 1.0x -> coarse (~2 features across), 10.0x -> finer (~20).
    frequency = PLASMA_FREQ_BASE * density
    fields = np.empty((layer_count, height, width), dtype=np.float64)
    for index in range(layer_count):
        fields[index] = _value_noise_2d(
            width,
            height,
            frequency=frequency,
            seed=int(seed) + index * PLASMA_LAYER_SEED_STEP,
        )
        # Slight frequency offset per layer so regions stay distinct.
        if index > 0:
            fields[index] = (
                PLASMA_LAYER_BLEND_PRIMARY * fields[index]
                + PLASMA_LAYER_BLEND_SECONDARY
                * _value_noise_2d(
                    width,
                    height,
                    frequency=frequency * (1.0 + PLASMA_LAYER_FREQ_SCALE * index),
                    seed=int(seed) + index * PLASMA_LAYER_BLEND_SEED_OFFSET + 17,
                )
            )
    return fields


def _fields_to_u8_weights(fields: np.ndarray) -> np.ndarray:
    """Normalize (N, H, W) non-negative floats to (H, W, N) uint8 summing to ~255."""
    if fields.ndim != 3:
        raise ValueError("fields must be (N, H, W)")
    n = int(fields.shape[0])
    if n <= 0:
        raise ValueError("layer_count must be positive")
    total = np.sum(fields, axis=0, keepdims=True)
    safe = np.maximum(total, 1e-12)
    norm = fields / safe
    # Pixels with no mass: equal-split among channels that have any mass elsewhere.
    # All-zero channels (inactive slots) stay zero.
    channel_active = np.any(fields > 0.0, axis=(1, 2))
    n_active = int(np.count_nonzero(channel_active))
    if n_active <= 0:
        height, width = int(fields.shape[1]), int(fields.shape[2])
        return np.zeros((height, width, n), dtype=np.uint8)
    equal = np.zeros_like(fields)
    equal[channel_active] = 1.0 / float(n_active)
    norm = np.where(total > 0.0, norm, equal)
    scaled = np.rint(norm * 255.0).astype(np.int64)
    residual = 255 - scaled.sum(axis=0)
    max_i = np.argmax(fields, axis=0)
    # Prefer an active channel when all fields are zero at a pixel.
    if n_active < n:
        fallback = int(np.flatnonzero(channel_active)[0])
        max_i = np.where(np.max(fields, axis=0) > 0.0, max_i, fallback)
    height, width = residual.shape
    ys, xs = np.indices((height, width))
    scaled[max_i, ys, xs] = np.clip(scaled[max_i, ys, xs] + residual, 0, 255)
    return np.transpose(scaled.astype(np.uint8), (1, 2, 0))


def _invert_weight_layers(weights: np.ndarray, invert: bool) -> np.ndarray:
    """Reverse layer axis of (H, W, N) weights when *invert* is set."""
    if not invert:
        return weights
    return weights[:, :, ::-1].copy()


def generate_plasma_mask(
    width: int,
    height: int,
    layer_count: int,
    density: float = DEFAULT_SPLIT_DENSITY,
    seed: int = 0,
    invert: bool = False,
    active_flags: tuple[bool, ...] | None = None,
) -> np.ndarray:
    """Return a (H, W) uint8 hard-mode plasma mask (argmax of seeded noise).

    Density scales noise frequency (1.0x coarse, 10.0x finer). Same *seed*
    yields the same mask. Inactive slots are zeroed before argmax.
    Row 0 is the GL bottom edge (uv.y = 0).
    """
    _validate_mask_dims(width, height, layer_count)
    width = int(width)
    height = int(height)
    layer_count = int(layer_count)
    flags = _region_flags(layer_count, active_flags, invert)
    fields = _plasma_fields(
        width, height, layer_count, density=density, seed=seed
    )
    fields = _zero_inactive_fields(fields, flags)
    if not any(flags):
        return np.zeros((height, width), dtype=np.uint8)
    region = np.argmax(fields, axis=0).astype(np.uint8)
    return _apply_invert(region, layer_count, invert)


def _strips_weight_fields(
    width: int,
    height: int,
    layer_count: int,
    density: float,
    active_flags: tuple[bool, ...],
    feather_pct: int = 100,
) -> np.ndarray:
    """Return (N, H, W) float strip weight fields; inactive slots stay 0."""
    active = _active_layer_indices(active_flags)
    fields = np.zeros((layer_count, height, width), dtype=np.float64)
    if not active:
        return fields
    n_active = len(active)
    strip_count = _subdivision_count(n_active, density)
    half_width = split_feather_half_width(feather_pct)
    xs = (np.arange(width, dtype=np.float64) + 0.5) / width * strip_count
    for strip in range(strip_count):
        layer = active[strip % n_active]
        center = strip + 0.5
        row = np.maximum(0.0, 1.0 - np.abs(xs - center) / half_width)
        fields[layer] += row
    strip_index = np.minimum(xs.astype(np.int64), strip_count - 1)
    active_arr = np.asarray(active, dtype=np.int64)
    winner = np.broadcast_to(active_arr[strip_index % n_active], (height, width))
    return _cover_zero_mass(fields, winner)


def _bars_weight_fields(
    width: int,
    height: int,
    layer_count: int,
    density: float,
    active_flags: tuple[bool, ...],
    feather_pct: int = 100,
) -> np.ndarray:
    """Return (N, H, W) float bar weight fields; inactive slots stay 0."""
    active = _active_layer_indices(active_flags)
    fields = np.zeros((layer_count, height, width), dtype=np.float64)
    if not active:
        return fields
    n_active = len(active)
    bar_count = _subdivision_count(n_active, density)
    half_width = split_feather_half_width(feather_pct)
    ys = (np.arange(height, dtype=np.float64) + 0.5) / height * bar_count
    for bar in range(bar_count):
        layer = active[bar % n_active]
        center = bar + 0.5
        col = np.maximum(0.0, 1.0 - np.abs(ys - center) / half_width)
        fields[layer] += col[:, None]
    bar_index = np.minimum(ys.astype(np.int64), bar_count - 1)
    active_arr = np.asarray(active, dtype=np.int64)
    winner = np.broadcast_to(
        active_arr[bar_index % n_active][:, None], (height, width)
    )
    return _cover_zero_mass(fields, winner)


def _radial_weight_fields(
    width: int,
    height: int,
    layer_count: int,
    density: float,
    active_flags: tuple[bool, ...],
    feather_pct: int = 100,
) -> np.ndarray:
    """Return (N, H, W) float wedge weight fields; inactive slots stay 0."""
    active = _active_layer_indices(active_flags)
    fields = np.zeros((layer_count, height, width), dtype=np.float64)
    if not active:
        return fields
    n_active = len(active)
    wedge_count = _subdivision_count(n_active, density)
    half_width = split_feather_half_width(feather_pct)
    position = _radial_default_position(width, height, wedge_count) * wedge_count
    for wedge in range(wedge_count):
        layer = active[wedge % n_active]
        center = wedge + 0.5
        delta = np.abs(position - center)
        delta = np.minimum(delta, float(wedge_count) - delta)
        fields[layer] += np.maximum(0.0, 1.0 - delta / half_width)
    wedge_index = np.minimum(position.astype(np.int64), wedge_count - 1)
    active_arr = np.asarray(active, dtype=np.int64)
    winner = active_arr[wedge_index % n_active]
    return _cover_zero_mass(fields, winner)


def _checker_weight_fields(
    width: int,
    height: int,
    layer_count: int,
    density: float,
    active_flags: tuple[bool, ...],
    feather_pct: int = 100,
) -> np.ndarray:
    """Return (N, H, W) float checker fields; inactive omitted like hard checker."""
    active = _active_layer_indices(active_flags)
    fields = np.zeros((layer_count, height, width), dtype=np.float64)
    if not active:
        return fields
    n_active = len(active)
    cols, rows = checker_grid_dims(width, height, n_active, density)
    half_width = split_feather_half_width(feather_pct)
    xs = (np.arange(width, dtype=np.float64) + 0.5) / width * cols
    ys = (np.arange(height, dtype=np.float64) + 0.5) / height * rows
    xx, yy = np.meshgrid(xs, ys)
    for row in range(rows):
        for col in range(cols):
            layer = active[_checker_tile_layer(row, col, cols, n_active)]
            dx = np.abs(xx - (col + 0.5))
            dy = np.abs(yy - (row + 0.5))
            fields[layer] += np.maximum(
                0.0, 1.0 - np.maximum(dx, dy) / half_width
            )
    col_i = np.minimum(xx.astype(np.int64), cols - 1)
    row_i = np.minimum(yy.astype(np.int64), rows - 1)
    active_arr = np.asarray(active, dtype=np.int64)
    winner = active_arr[_checker_tile_layer(row_i, col_i, cols, n_active)]
    return _cover_zero_mass(fields, winner)


def generate_strips_weights(
    width: int,
    height: int,
    layer_count: int,
    density: float = DEFAULT_SPLIT_DENSITY,
    invert: bool = False,
    active_flags: tuple[bool, ...] | None = None,
    feather_pct: int = 100,
) -> np.ndarray:
    """Return (H, W, N) uint8 soft strip weights (sum ~255 per pixel)."""
    _validate_mask_dims(width, height, layer_count)
    width = int(width)
    height = int(height)
    layer_count = int(layer_count)
    flags = _region_flags(layer_count, active_flags, invert)
    fields = _strips_weight_fields(
        width, height, layer_count, density, flags, feather_pct=feather_pct
    )
    weights = _fields_to_u8_weights(fields)
    return _invert_weight_layers(weights, invert)


def generate_bars_weights(
    width: int,
    height: int,
    layer_count: int,
    density: float = DEFAULT_SPLIT_DENSITY,
    invert: bool = False,
    active_flags: tuple[bool, ...] | None = None,
    feather_pct: int = 100,
) -> np.ndarray:
    """Return (H, W, N) uint8 soft bar weights (sum ~255 per pixel)."""
    _validate_mask_dims(width, height, layer_count)
    width = int(width)
    height = int(height)
    layer_count = int(layer_count)
    flags = _region_flags(layer_count, active_flags, invert)
    fields = _bars_weight_fields(
        width, height, layer_count, density, flags, feather_pct=feather_pct
    )
    weights = _fields_to_u8_weights(fields)
    return _invert_weight_layers(weights, invert)


def generate_radial_weights(
    width: int,
    height: int,
    layer_count: int,
    density: float = DEFAULT_SPLIT_DENSITY,
    invert: bool = False,
    active_flags: tuple[bool, ...] | None = None,
    feather_pct: int = 100,
) -> np.ndarray:
    """Return (H, W, N) uint8 soft wedge weights (sum ~255 per pixel)."""
    _validate_mask_dims(width, height, layer_count)
    width = int(width)
    height = int(height)
    layer_count = int(layer_count)
    flags = _region_flags(layer_count, active_flags, invert)
    fields = _radial_weight_fields(
        width, height, layer_count, density, flags, feather_pct=feather_pct
    )
    weights = _fields_to_u8_weights(fields)
    return _invert_weight_layers(weights, invert)


def generate_checker_weights(
    width: int,
    height: int,
    layer_count: int,
    density: float = DEFAULT_SPLIT_DENSITY,
    invert: bool = False,
    active_flags: tuple[bool, ...] | None = None,
    feather_pct: int = 100,
) -> np.ndarray:
    """Return (H, W, N) uint8 soft checker weights (sum ~255 per pixel)."""
    _validate_mask_dims(width, height, layer_count)
    width = int(width)
    height = int(height)
    layer_count = int(layer_count)
    flags = _region_flags(layer_count, active_flags, invert)
    fields = _checker_weight_fields(
        width, height, layer_count, density, flags, feather_pct=feather_pct
    )
    weights = _fields_to_u8_weights(fields)
    return _invert_weight_layers(weights, invert)


def _apply_plasma_feather(fields: np.ndarray, feather_pct: int) -> np.ndarray:
    """Raise plasma fields to 100/feather_pct; 100% is identity."""
    power = split_plasma_power(feather_pct)
    if power == 1.0:
        return fields
    return np.power(np.maximum(fields, 0.0), power)


def generate_plasma_weights(
    width: int,
    height: int,
    layer_count: int,
    density: float = DEFAULT_SPLIT_DENSITY,
    seed: int = 0,
    invert: bool = False,
    active_flags: tuple[bool, ...] | None = None,
    feather_pct: int = 100,
) -> np.ndarray:
    """Return (H, W, N) uint8 soft plasma weights (sum ~255 per pixel)."""
    _validate_mask_dims(width, height, layer_count)
    width = int(width)
    height = int(height)
    layer_count = int(layer_count)
    flags = _region_flags(layer_count, active_flags, invert)
    fields = _plasma_fields(
        width, height, layer_count, density=density, seed=seed
    )
    fields = _zero_inactive_fields(fields, flags)
    fields = _apply_plasma_feather(fields, feather_pct)
    weights = _fields_to_u8_weights(fields)
    return _invert_weight_layers(weights, invert)


def generate_soft_weight_fields(
    mask_type: str,
    width: int,
    height: int,
    layer_count: int,
    *,
    density: float = DEFAULT_SPLIT_DENSITY,
    invert: bool = False,
    seed: int = 0,
    active_flags: tuple[bool, ...] | None = None,
    feather_pct: int = 100,
) -> np.ndarray:
    """Return (N, H, W) float64 soft weight fields for *mask_type*.

    Inactive slots are weight 0. Fields are non-negative and suitable for
    linear blending during mask transitions; callers convert to uint8 or
    derive hard masks via argmax. *feather_pct* 100 matches full overlap;
    0 uses tent half-width 0.5 (geometric) or unpowered plasma fields.
    """
    _validate_mask_dims(width, height, layer_count)
    width = int(width)
    height = int(height)
    layer_count = int(layer_count)
    flags = _region_flags(layer_count, active_flags, invert)
    if mask_type == "strips":
        fields = _strips_weight_fields(
            width, height, layer_count, density, flags, feather_pct=feather_pct
        )
    elif mask_type == "bars":
        fields = _bars_weight_fields(
            width, height, layer_count, density, flags, feather_pct=feather_pct
        )
    elif mask_type == "radial":
        fields = _radial_weight_fields(
            width, height, layer_count, density, flags, feather_pct=feather_pct
        )
    elif mask_type == "checker":
        fields = _checker_weight_fields(
            width, height, layer_count, density, flags, feather_pct=feather_pct
        )
    elif mask_type == "plasma":
        fields = _plasma_fields(
            width, height, layer_count, density=density, seed=seed
        )
        fields = _zero_inactive_fields(fields, flags)
        fields = _apply_plasma_feather(fields, feather_pct)
    else:
        raise ValueError(f"unknown split pattern: {mask_type!r}")
    if invert:
        fields = fields[::-1].copy()
    return fields


def one_hot_weight_fields(fields: np.ndarray) -> np.ndarray:
    """Return (N, H, W) fields with weight 1 on the argmax channel per pixel."""
    if fields.ndim != 3:
        raise ValueError("fields must be (N, H, W)")
    if fields.shape[0] <= 0:
        raise ValueError("layer_count must be positive")
    winner = np.argmax(fields, axis=0)
    out = np.zeros_like(fields)
    height, width = int(fields.shape[1]), int(fields.shape[2])
    ys, xs = np.indices((height, width))
    out[winner, ys, xs] = 1.0
    return out


def generate_hard_mask(
    mask_type: str,
    width: int,
    height: int,
    layer_count: int,
    *,
    density: float = DEFAULT_SPLIT_DENSITY,
    invert: bool = False,
    seed: int = 0,
    active_flags: tuple[bool, ...] | None = None,
) -> np.ndarray:
    """Dispatch hard-mode mask generation by pattern *mask_type*."""
    if mask_type == "strips":
        return generate_strips_mask(
            width,
            height,
            layer_count,
            density=density,
            invert=invert,
            active_flags=active_flags,
        )
    if mask_type == "bars":
        return generate_bars_mask(
            width,
            height,
            layer_count,
            density=density,
            invert=invert,
            active_flags=active_flags,
        )
    if mask_type == "radial":
        return generate_radial_mask(
            width,
            height,
            layer_count,
            density=density,
            invert=invert,
            active_flags=active_flags,
        )
    if mask_type == "checker":
        return generate_checker_mask(
            width,
            height,
            layer_count,
            density=density,
            invert=invert,
            active_flags=active_flags,
        )
    if mask_type == "plasma":
        return generate_plasma_mask(
            width,
            height,
            layer_count,
            density=density,
            seed=seed,
            invert=invert,
            active_flags=active_flags,
        )
    raise ValueError(f"unknown split pattern: {mask_type!r}")


def generate_soft_weights(
    mask_type: str,
    width: int,
    height: int,
    layer_count: int,
    *,
    density: float = DEFAULT_SPLIT_DENSITY,
    invert: bool = False,
    seed: int = 0,
    active_flags: tuple[bool, ...] | None = None,
    feather_pct: int = 100,
) -> np.ndarray:
    """Dispatch feathered weight generation by pattern *mask_type*.

    Returns an (H, W, N) uint8 array whose per-pixel layer weights sum to
    approximately 255. *feather_pct* 100 is maximum overlap.
    """
    if mask_type == "strips":
        return generate_strips_weights(
            width,
            height,
            layer_count,
            density=density,
            invert=invert,
            active_flags=active_flags,
            feather_pct=feather_pct,
        )
    if mask_type == "bars":
        return generate_bars_weights(
            width,
            height,
            layer_count,
            density=density,
            invert=invert,
            active_flags=active_flags,
            feather_pct=feather_pct,
        )
    if mask_type == "radial":
        return generate_radial_weights(
            width,
            height,
            layer_count,
            density=density,
            invert=invert,
            active_flags=active_flags,
            feather_pct=feather_pct,
        )
    if mask_type == "checker":
        return generate_checker_weights(
            width,
            height,
            layer_count,
            density=density,
            invert=invert,
            active_flags=active_flags,
            feather_pct=feather_pct,
        )
    if mask_type == "plasma":
        return generate_plasma_weights(
            width,
            height,
            layer_count,
            density=density,
            seed=seed,
            invert=invert,
            active_flags=active_flags,
            feather_pct=feather_pct,
        )
    raise ValueError(f"unknown split pattern: {mask_type!r}")


def upload_mask_r8_texture(
    mask: np.ndarray,
    *,
    texture_id: int | None = None,
) -> int:
    """Upload a 2D uint8 mask as an R8 width x height texture with NEAREST filtering.

    When *texture_id* is provided, replaces its contents (size must match).
    Returns the GL texture id. *mask* row 0 is the GL bottom edge (uv.y = 0).
    """
    if mask.ndim != 2 or mask.dtype != np.uint8:
        raise ValueError("mask must be a 2D uint8 array")
    height, width = int(mask.shape[0]), int(mask.shape[1])
    if width <= 0 or height <= 0:
        raise ValueError("mask dimensions must be positive")

    created = False
    if texture_id is None or texture_id == 0:
        texture_id = _gl_name(glGenTextures)
        created = True

    data = np.ascontiguousarray(mask)
    glBindTexture(GL_TEXTURE_2D, texture_id)
    try:
        glPixelStorei(GL_UNPACK_ALIGNMENT, 1)
        if created:
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST)
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST)
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE)
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)
            glTexImage2D(
                GL_TEXTURE_2D,
                0,
                GL_R8,
                width,
                height,
                0,
                GL_RED,
                GL_UNSIGNED_BYTE,
                data,
            )
        else:
            glTexSubImage2D(
                GL_TEXTURE_2D,
                0,
                0,
                0,
                width,
                height,
                GL_RED,
                GL_UNSIGNED_BYTE,
                data,
            )
    except Exception:
        if created:
            glDeleteTextures(1, [texture_id])
        raise
    finally:
        glBindTexture(GL_TEXTURE_2D, 0)
    return int(texture_id)


def upload_mask_weight_textures(
    weights: np.ndarray,
    *,
    texture_ids: list[int] | None = None,
) -> list[int]:
    """Upload (H, W, N) uint8 soft weights as N R8 2D textures.

    When *texture_ids* is provided it must have length N; each id is updated
    in place (sizes must match). Returns the list of GL texture ids.
    """
    if weights.ndim != 3 or weights.dtype != np.uint8:
        raise ValueError("weights must be a 3D uint8 array (H, W, N)")
    height, width, layer_count = (
        int(weights.shape[0]),
        int(weights.shape[1]),
        int(weights.shape[2]),
    )
    if width <= 0 or height <= 0 or layer_count <= 0:
        raise ValueError("weights dimensions must be positive")
    if texture_ids is not None and len(texture_ids) != layer_count:
        raise ValueError(
            f"texture_ids length {len(texture_ids)} != layer_count {layer_count}"
        )

    out: list[int] = []
    for index in range(layer_count):
        existing = None if texture_ids is None else texture_ids[index]
        out.append(
            upload_mask_r8_texture(weights[:, :, index], texture_id=existing)
        )
    return out


def upload_mask_weight_array(
    weights: np.ndarray,
    *,
    texture_id: int | None = None,
) -> int:
    """Upload (H, W, N) uint8 soft weights as an R8 texture array (N slices).

    When *texture_id* is provided, replaces its contents (size must match).
    Returns the GL texture id. Row 0 of each slice is the GL bottom edge.
    """
    if weights.ndim != 3 or weights.dtype != np.uint8:
        raise ValueError("weights must be a 3D uint8 array (H, W, N)")
    height, width, layers = (
        int(weights.shape[0]),
        int(weights.shape[1]),
        int(weights.shape[2]),
    )
    if width <= 0 or height <= 0 or layers <= 0:
        raise ValueError("weights dimensions must be positive")

    created = False
    if texture_id is None or texture_id == 0:
        texture_id = _gl_name(glGenTextures)
        created = True

    # GL expects consecutive depth slices; rearrange to (N, H, W).
    data = np.ascontiguousarray(np.transpose(weights, (2, 0, 1)))
    glBindTexture(GL_TEXTURE_2D_ARRAY, texture_id)
    try:
        glPixelStorei(GL_UNPACK_ALIGNMENT, 1)
        if created:
            glTexParameteri(GL_TEXTURE_2D_ARRAY, GL_TEXTURE_MIN_FILTER, GL_NEAREST)
            glTexParameteri(GL_TEXTURE_2D_ARRAY, GL_TEXTURE_MAG_FILTER, GL_NEAREST)
            glTexParameteri(GL_TEXTURE_2D_ARRAY, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE)
            glTexParameteri(GL_TEXTURE_2D_ARRAY, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)
            glTexParameteri(GL_TEXTURE_2D_ARRAY, GL_TEXTURE_WRAP_R, GL_CLAMP_TO_EDGE)
            glTexImage3D(
                GL_TEXTURE_2D_ARRAY,
                0,
                GL_R8,
                width,
                height,
                layers,
                0,
                GL_RED,
                GL_UNSIGNED_BYTE,
                data,
            )
        else:
            glTexSubImage3D(
                GL_TEXTURE_2D_ARRAY,
                0,
                0,
                0,
                0,
                width,
                height,
                layers,
                GL_RED,
                GL_UNSIGNED_BYTE,
                data,
            )
    except Exception:
        if created:
            glDeleteTextures(1, [texture_id])
        raise
    finally:
        glBindTexture(GL_TEXTURE_2D_ARRAY, 0)
    return int(texture_id)
