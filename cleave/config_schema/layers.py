"""The ``layers`` list: YAML parse and serialize, and the visualizer's defaults.

The list is front to back, with the Post-FX line in it. The text layers' own part
is in ``config_schema/text_layers.py``."""

from __future__ import annotations

import os
import re
import warnings
from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from cleave.blend_modes import BlendMode
from cleave.config_schema.descriptors import ParseCtx, PersistCtx, as_mapping
from cleave.config_schema.descriptors import (
    parse_hex_colour,
    require_non_negative_number,
    rgb_to_hex,
)
from cleave.config_schema.editor import (
    DEFAULT_MIX_BLEND_PCT,
    clamp_audio_gain,
    clamp_mix_blend_pct,
)
from cleave.config_schema.render.post_fx import (
    clamp_colour_hue_deg,
    clamp_colour_saturation_pct,
)
from cleave.config_schema.text_layers import (
    TEXT_TYPE,
    parse_text_layer,
    persist_text_layers,
)
from cleave.config_schema.validators import (
    parse_blend_mode,
    validate_blend_mode,
    validate_cue_role,
    validate_cut_type,
)
from cleave.effects.constants import clamp_effect_pct
from cleave.effects.registry import validate_effect_entry
from cleave.layer_colour import (
    NEUTRAL_LAYER_COLOUR,
    LayerColour,
    clamp_tint_amount_pct,
)
from cleave.layer_order import (
    POST_FX_LINE,
    complete_layer_order,
    text_layer_key,
)
from cleave.paths import config_anchor_path, config_relative_path
from cleave.placement import (
    Placement,
    clamp_edge_softness_pct,
    clamp_placement,
)
from cleave.preset_library import (
    PresetCollection,
    collection_config,
    collection_from_config,
)
from cleave.preset_list_entry import PresetListEntry
from cleave.stems import STEM_SOURCES, StemSource
from cleave.timeline import SlotCue, TimelineLane, canonicalize, clamp_level

PresetSwitchingMode = Literal["off", "on"]
PresetSwitchingTrigger = Literal["off", "timer", "projectm", "timeline"]
PRESET_SWITCHING_MODES: tuple[PresetSwitchingMode, ...] = ("off", "on")
PRESET_SWITCHING_TRIGGERS: tuple[PresetSwitchingTrigger, ...] = (
    "off",
    "timer",
    "projectm",
    "timeline",
)
PRESET_SWITCHING_TRIGGER_HELP_ENTRIES: tuple[
    tuple[PresetSwitchingTrigger, str], ...
] = (
    (
        "off",
        "the visualizer keeps its own preset.",
    ),
    (
        "timer",
        "the next preset in the list starts after each preset duration.",
    ),
    (
        "projectm",
        "projectM plays the list with its own timing and hard cuts on strong beats. It is live: each play, and each render, can switch at different moments, so the preview will not match a render exactly.",
    ),
    (
        "timeline",
        "every timeline clip holds its own preset. On a visualizer that follows its stem, the stem's clips play the list in order, and the last preset holds once the list runs out. Otherwise, from timer, the row is cut into clips where the presets change.",
    ),
)
DEFAULT_PRESET_SWITCHING: PresetSwitchingMode = "off"
DEFAULT_PRESET_SWITCHING_TRIGGER: PresetSwitchingTrigger = "off"
PRESET_SWITCHING_TRIGGER_WHEN_ON: PresetSwitchingTrigger = "timer"
DEFAULT_PRESET_DURATION = 30.0
DEFAULT_SOFT_CUT_DURATION = 0.0
DEFAULT_HARD_CUT_DURATION = 20.0
DEFAULT_HARD_CUT_SENSITIVITY = 2.0
PRESET_DURATION_MIN = 5.0
PRESET_DURATION_MAX = 300.0
SOFT_CUT_DURATION_MIN = 0.0
SOFT_CUT_DURATION_MAX = 60.0
HARD_CUT_DURATION_MIN = 5.0
HARD_CUT_DURATION_MAX = 300.0
HARD_CUT_SENSITIVITY_MIN = 0.1
HARD_CUT_SENSITIVITY_MAX = 2.0
DEFAULT_HARD_CUT_ENABLED = True
DEFAULT_EASTER_EGG = 1.0
EASTER_EGG_MIN = 0.1
EASTER_EGG_MAX = 5.0
DEFAULT_PRESET_START_CLEAN = False
DEFAULT_PRESET_SWITCHING_LIST: list[str] = []

VISUALIZER_TYPE = "visualizer"
LAYER_TYPES: tuple[str, ...] = (VISUALIZER_TYPE, TEXT_TYPE, POST_FX_LINE)

MAX_LAYER_COUNT = 8
MIN_LAYER_COUNT = 1
DEFAULT_LAYER_SLOTS = ("layer_1", "layer_2", "layer_3", "layer_4")
DEFAULT_NEW_LAYER_STEM: StemSource = "full_mix"
# A visualizer with no name of its own goes by its stem.
DEFAULT_VISUALIZER_NAME = ""
DEFAULT_LAYER_ENABLED = True
DEFAULT_LAYER_OPACITY = 1.0
DEFAULT_LAYER_LOCKED = False
# Cleave places the layer's clips where its stem plays; off, they are its own.
DEFAULT_LAYER_FOLLOW_STEM = True
DEFAULT_LAYER_PLACED = False
# Holds a region while split screen is on. Kept, with no effect, while it is off.
DEFAULT_LAYER_IN_SPLIT = True
# The box a layer gets the first time it is placed.
DEFAULT_LAYER_PLACEMENT = Placement(x=0.5, y=0.5, width=0.5, height=0.5)
DEFAULT_EDGE_SOFTNESS_PCT = 0
DEFAULT_LAYER_COLOUR = NEUTRAL_LAYER_COLOUR

_SLOT_RE = re.compile(r"^layer_(\d+)$")
_TEXT_ID_RE = re.compile(r"^text_\d+$")


def _valid_slot(key: str) -> int | None:
    m = _SLOT_RE.match(key)
    if m:
        n = int(m.group(1))
        if 1 <= n <= MAX_LAYER_COUNT:
            return n
    return None


def next_layer_slot(existing_slots: list[str]) -> str:
    used = set(existing_slots)
    for i in range(1, MAX_LAYER_COUNT + 1):
        candidate = f"layer_{i}"
        if candidate not in used:
            return candidate
    raise ValueError(f"Maximum {MAX_LAYER_COUNT} visualizers already present")


DEFAULT_BLEND_MODE: dict[StemSource, BlendMode] = {
    "drums": "colour",
    "other": "colour",
    "bass": "colour",
    "vocals": "colour",
    "guitar": "colour",
    "piano": "colour",
    "full_mix": "colour",
}


def _parse_preset_switching(raw: Any, label: str) -> PresetSwitchingMode:
    # YAML 1.1 loads unquoted on/off/yes/no as booleans.
    if isinstance(raw, bool):
        raw = "on" if raw else "off"
    mode = str(raw)
    if mode not in PRESET_SWITCHING_MODES:
        allowed = ", ".join(PRESET_SWITCHING_MODES)
        raise ValueError(f"{label} must be one of: {allowed}")
    return mode  # type: ignore[return-value]


def _parse_preset_switching_trigger(
    raw: Any, label: str
) -> PresetSwitchingTrigger:
    # YAML 1.1 loads unquoted on/off/yes/no as booleans.
    if isinstance(raw, bool):
        raw = "on" if raw else "off"
    trigger = str(raw)
    if trigger not in PRESET_SWITCHING_TRIGGERS:
        allowed = ", ".join(PRESET_SWITCHING_TRIGGERS)
        raise ValueError(f"{label} must be one of: {allowed}")
    return trigger  # type: ignore[return-value]


def preset_switching_mode_for_trigger(
    trigger: PresetSwitchingTrigger,
) -> PresetSwitchingMode:
    return "off" if trigger == "off" else "on"


def resolve_layer_preset_switching(
    layer_raw: dict[str, Any], slot: str
) -> tuple[PresetSwitchingMode, PresetSwitchingTrigger]:
    switching = _parse_preset_switching(
        layer_raw.get("preset_switching", DEFAULT_PRESET_SWITCHING),
        f"layers.{slot}.preset_switching",
    )
    if "preset_switching_trigger" in layer_raw:
        trigger = _parse_preset_switching_trigger(
            layer_raw["preset_switching_trigger"],
            f"layers.{slot}.preset_switching_trigger",
        )
    else:
        trigger = (
            DEFAULT_PRESET_SWITCHING_TRIGGER
            if switching == "off"
            else PRESET_SWITCHING_TRIGGER_WHEN_ON
        )
    if switching == "off" or trigger == "off":
        return "off", "off"
    return "on", trigger


def hard_cut_enabled_display(enabled: bool) -> str:
    return "enabled" if enabled else "disabled"


def preset_start_clean_display(enabled: bool) -> str:
    return "yes" if enabled else "no"


def clamp_easter_egg(value: float) -> float:
    return max(EASTER_EGG_MIN, min(EASTER_EGG_MAX, float(value)))


def preset_switching_trigger_display(trigger: PresetSwitchingTrigger) -> str:
    if trigger == "off":
        return "never"
    if trigger == "projectm":
        return "projectM"
    if trigger == "timeline":
        return "timeline clip"
    return "timer"


def _resolve_preset(preset: str | Path, preset_root: Path) -> Path:
    path = Path(os.path.expanduser(str(preset)))
    if path.is_absolute():
        return path.resolve()
    return (preset_root / path).resolve()


def _parse_preset_folder(
    slot: str, layer_raw: dict[str, Any], preset_root: Path
) -> Path | PresetCollection | None:
    raw = layer_raw.get("preset_folder")
    if raw is None:
        return None
    if isinstance(raw, str) and raw.strip():
        return _resolve_preset(raw, preset_root)
    return collection_from_config(raw, f"layers.{slot}.preset_folder")


def _persist_preset_folder(
    folder: Path | PresetCollection, anchor: Path, preset_root: Path
) -> str | dict[str, str] | None:
    """``preset_folder:`` for a layer whose saved preset is *anchor*; None when
    *folder* is the preset's own folder, which loading finds by itself."""
    if not isinstance(folder, Path):
        return collection_config(folder)
    own = anchor.parent if anchor.suffix.lower() == ".milk" else anchor
    text = config_anchor_path(folder, preset_root)
    return None if text == config_anchor_path(own, preset_root) else text


def resolve_user_preset(preset: str | Path, cfg_dir: Path) -> Path:
    """Resolve a preset path from a viz config relative to ``cfg_dir``."""
    path = Path(os.path.expanduser(str(preset)))
    if path.is_absolute():
        return path.resolve()
    return (cfg_dir / path).resolve()


def _parse_preset_switching_list(
    slot: str,
    layer_raw: dict[str, Any],
    ctx: ParseCtx,
) -> list[PresetListEntry]:
    raw = layer_raw.get("preset_switching_list")
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError(f"layers.{slot}.preset_switching_list must be a list")
    if ctx.cfg_dir is None:
        warnings.warn(
            f"layers.{slot}.preset_switching_list skipped: cfg_dir not set",
            stacklevel=2,
        )
        return []
    return [
        parse_preset_list_entry(
            item, f"layers.{slot}.preset_switching_list[{index}]", ctx.cfg_dir
        )
        for index, item in enumerate(raw)
    ]


def parse_preset_list_entry(
    item: Any, where: str, cfg_dir: Path
) -> PresetListEntry:
    """One ``{path, source}`` preset mapping, with ``path`` resolved from ``cfg_dir``."""
    if not isinstance(item, dict):
        raise ValueError(f"{where} must be a mapping with a path")
    path = item.get("path")
    if not isinstance(path, str):
        raise ValueError(f"{where}.path must be a string")
    source = item.get("source")
    if source is not None and not isinstance(source, str):
        raise ValueError(f"{where}.source must be a string")
    return PresetListEntry(
        path=resolve_user_preset(path, cfg_dir).as_posix(),
        source=(
            Path(os.path.expanduser(source)).as_posix()
            if source is not None
            else None
        ),
    )


def _parse_stem(slot: str, layer_raw: dict[str, Any]) -> StemSource:
    raw = layer_raw.get("stem")
    if raw is None:
        return DEFAULT_NEW_LAYER_STEM
    if raw not in STEM_SOURCES:
        allowed = ", ".join(STEM_SOURCES)
        raise ValueError(f"layers.{slot}.stem must be one of: {allowed}")
    return raw


def _parse_effects(
    slot: str,
    stem: StemSource,
    layer_raw: dict[str, Any],
) -> dict[str, dict[str, int]]:
    raw = layer_raw.get("effects")
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValueError(f"layers.{slot}.effects must be a mapping")

    effects: dict[str, dict[str, int]] = {}
    for effect_id, drivers_raw in raw.items():
        if not isinstance(effect_id, str):
            raise ValueError(f"layers.{slot}.effects keys must be strings")
        if not isinstance(drivers_raw, dict):
            raise ValueError(f"layers.{slot}.effects.{effect_id} must be a mapping")
        for driver_slug, value in drivers_raw.items():
            if not isinstance(driver_slug, str):
                raise ValueError(
                    f"layers.{slot}.effects.{effect_id} driver keys must be strings"
                )
            validate_effect_entry(slot, stem, effect_id, driver_slug)
            pct = clamp_effect_pct(value)
            if pct == 0:
                continue
            effects.setdefault(effect_id, {})[driver_slug] = pct
    return effects


def sparse_effects(
    effects: dict[str, dict[str, int]],
) -> dict[str, dict[str, int]] | None:
    out: dict[str, dict[str, int]] = {}
    for effect_id, drivers in effects.items():
        sparse_drivers: dict[str, int] = {}
        for driver_slug, pct in drivers.items():
            clamped = clamp_effect_pct(pct)
            if clamped != 0:
                sparse_drivers[driver_slug] = clamped
        if sparse_drivers:
            out[effect_id] = sparse_drivers
    return out or None


def _parse_visualizer_name(slot: str, layer_raw: dict[str, Any]) -> str:
    raw = layer_raw.get("name", DEFAULT_VISUALIZER_NAME)
    if not isinstance(raw, str):
        raise ValueError(f"layers.{slot}.name must be text")
    return raw


def _parse_placement(
    slot: str, layer_raw: dict[str, Any]
) -> tuple[bool, Placement, int]:
    """Whether the layer is placed, its box, and its edge softness."""
    where = f"layers.{slot}.placement"
    raw = as_mapping(layer_raw.get("placement"), where)

    def number(key: str, default: float) -> float:
        return require_non_negative_number(raw.get(key, default), f"{where}.{key}")

    default = DEFAULT_LAYER_PLACEMENT
    return (
        bool(raw.get("placed", DEFAULT_LAYER_PLACED)),
        clamp_placement(
            Placement(
                x=number("x", default.x),
                y=number("y", default.y),
                width=number("width", default.width),
                height=number("height", default.height),
            )
        ),
        clamp_edge_softness_pct(number("edge_softness", DEFAULT_EDGE_SOFTNESS_PCT)),
    )


def _persist_placement(
    placed: bool, box: Placement, edge_softness_pct: int
) -> dict[str, Any] | None:
    """``placement:`` for a layer, or None while it is all defaults. The box is
    saved with *placed* off too, so it is there next time."""
    if (placed, box, edge_softness_pct) == (
        DEFAULT_LAYER_PLACED,
        DEFAULT_LAYER_PLACEMENT,
        DEFAULT_EDGE_SOFTNESS_PCT,
    ):
        return None
    return {
        "placed": placed,
        "x": box.x,
        "y": box.y,
        "width": box.width,
        "height": box.height,
        "edge_softness": edge_softness_pct,
    }


def _parse_colour(slot: str, layer_raw: dict[str, Any]) -> LayerColour:
    where = f"layers.{slot}.colour"
    raw = as_mapping(layer_raw.get("colour"), where)

    def whole(key: str, default: int) -> int:
        try:
            return int(raw.get(key, default))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{where}.{key} must be a number") from exc

    default = DEFAULT_LAYER_COLOUR
    tint = raw.get("tint")
    return LayerColour(
        hue_deg=clamp_colour_hue_deg(whole("hue", default.hue_deg)),
        saturation_pct=clamp_colour_saturation_pct(
            whole("saturation", default.saturation_pct)
        ),
        tint=None if tint is None else parse_hex_colour(tint, f"{where}.tint"),
        tint_amount_pct=clamp_tint_amount_pct(
            whole("tint_amount", default.tint_amount_pct)
        ),
    )


def _persist_colour(colour: LayerColour) -> dict[str, Any] | None:
    """``colour:`` for a layer, or None while it is all defaults."""
    if colour == DEFAULT_LAYER_COLOUR:
        return None
    return {
        "hue": colour.hue_deg,
        "saturation": colour.saturation_pct,
        "tint": None if colour.tint is None else rgb_to_hex(colour.tint),
        "tint_amount": colour.tint_amount_pct,
    }


def _parse_lane(slot: str, layer_raw: dict[str, Any], ctx: ParseCtx) -> TimelineLane:
    """The clips of a layer that does not follow its stem."""
    baseline = clamp_level(float(layer_raw.get("baseline", 0.0)))
    cues_raw = layer_raw.get("cues")
    if cues_raw is None:
        cues_raw = []
    if not isinstance(cues_raw, list):
        raise ValueError(f"layers.{slot}.cues must be a list")
    cues = [
        _parse_cue(item, f"layers.{slot}.cues[{index}]", ctx)
        for index, item in enumerate(cues_raw)
    ]
    return TimelineLane(baseline=baseline, cues=canonicalize(baseline, cues))


def _parse_cue(item: Any, where: str, ctx: ParseCtx) -> SlotCue:
    cue = as_mapping(item, where)
    if "level" not in cue:
        raise ValueError(f"{where} missing level")
    t = float(require_non_negative_number(cue.get("t"), f"{where}.t"))
    blend, role, cut = cue.get("blend"), cue.get("role"), cue.get("cut")
    preset = cue.get("preset")
    return SlotCue(
        t=t,
        level=clamp_level(float(cue["level"])),
        blend=None
        if blend is None
        else validate_blend_mode(blend, path=f"{where}.blend"),
        role=None if role is None else validate_cue_role(role, path=f"{where}.role"),
        cut=None if cut is None else validate_cut_type(cut, path=f"{where}.cut"),
        anchor=bool(cue.get("anchor", False)),
        recast=bool(cue.get("recast", False)),
        preset=None
        if preset is None or ctx.cfg_dir is None
        else parse_preset_list_entry(preset, f"{where}.preset", ctx.cfg_dir),
    )


def _persist_lane(lane: TimelineLane, cfg_dir: Path | None) -> dict[str, Any]:
    """``baseline:`` and ``cues:`` for a layer with its own clips."""
    out: dict[str, Any] = {"baseline": lane.baseline}
    if lane.cues:
        out["cues"] = [_persist_cue(cue, cfg_dir) for cue in lane.cues]
    return out


def _persist_cue(cue: SlotCue, cfg_dir: Path | None) -> dict[str, Any]:
    out: dict[str, Any] = {"t": cue.t, "level": cue.level}
    if cue.blend is not None:
        out["blend"] = cue.blend
    if cue.role is not None:
        out["role"] = cue.role
    if cue.cut is not None:
        out["cut"] = cue.cut
    if cue.anchor:
        out["anchor"] = True
    if cue.recast:
        out["recast"] = True
    if cue.preset is not None:
        out["preset"] = persist_preset_list_entry(cue.preset, cfg_dir)
    return out


def parse_layers_section(
    data: dict[str, Any], ctx: ParseCtx
) -> tuple[dict[str, Any], tuple[Any, ...], list[str]]:
    """The visualizers by slot, the text layers, and the order of them all with
    the Post-FX line, each front to back. A list with no line has it in front of
    the first visualizer."""
    raw = data.get("layers", [])
    if not isinstance(raw, list):
        raise ValueError("layers must be a list")

    visualizers: dict[str, Any] = {}
    text_layers: list[Any] = []
    order: list[str] = []
    seen: set[str] = set()
    for index, item in enumerate(raw):
        layer_raw = as_mapping(item, f"layers[{index}]")
        layer_id = layer_raw.get("id")
        if not isinstance(layer_id, str) or not layer_id:
            raise ValueError(f"layers[{index}].id is required")
        layer_type = layer_raw.get("type")
        if layer_type not in LAYER_TYPES:
            allowed = ", ".join(LAYER_TYPES)
            raise ValueError(f"layers.{layer_id}.type must be one of: {allowed}")
        if layer_type == POST_FX_LINE:
            if layer_id != POST_FX_LINE:
                raise ValueError(
                    f"layers[{index}].id must be '{POST_FX_LINE}' for the Post-FX line"
                )
            if POST_FX_LINE in order:
                raise ValueError("layers can have only one Post-FX line")
            order.append(POST_FX_LINE)
            continue
        if layer_id in seen:
            raise ValueError(f"layers[{index}].id '{layer_id}' is already in use")
        seen.add(layer_id)
        if layer_type == VISUALIZER_TYPE:
            if _valid_slot(layer_id) is None:
                raise ValueError(
                    f"invalid visualizer id '{layer_id}': must be "
                    f"layer_1 .. layer_{MAX_LAYER_COUNT}"
                )
            visualizers[layer_id] = _parse_visualizer(layer_id, layer_raw, ctx)
            order.append(layer_id)
            continue
        if _TEXT_ID_RE.match(layer_id) is None:
            raise ValueError(
                f"invalid text layer id '{layer_id}': must be text_1, text_2, ..."
            )
        text_layers.append(parse_text_layer(layer_raw, ctx, f"layers.{layer_id}"))
        order.append(text_layer_key(layer_id))
    if len(visualizers) < MIN_LAYER_COUNT:
        raise ValueError("layers must contain at least one visualizer")
    return visualizers, tuple(text_layers), complete_layer_order(order, ())


def _parse_visualizer(slot: str, layer_raw: dict[str, Any], ctx: ParseCtx) -> Any:
    from cleave.config import LayerConfig

    if ctx.preset_root is None:
        raise ValueError("preset_root required to parse layers")
    preset_root = ctx.preset_root
    preset_raw = layer_raw.get("preset")
    if not preset_raw:
        raise ValueError(f"layers.{slot}.preset is required")

    stem = _parse_stem(slot, layer_raw)
    gain_raw = layer_raw.get("audio_gain")
    preset_switching, preset_switching_trigger = resolve_layer_preset_switching(
        layer_raw, slot
    )
    preset_duration = float(
        layer_raw.get("preset_duration", DEFAULT_PRESET_DURATION)
    )
    soft_cut_duration = float(
        layer_raw.get("soft_cut_duration", DEFAULT_SOFT_CUT_DURATION)
    )
    hard_cut_duration = float(
        layer_raw.get("hard_cut_duration", DEFAULT_HARD_CUT_DURATION)
    )
    hard_cut_sensitivity = float(
        layer_raw.get("hard_cut_sensitivity", DEFAULT_HARD_CUT_SENSITIVITY)
    )
    hard_cut_enabled = bool(
        layer_raw.get("hard_cut_enabled", DEFAULT_HARD_CUT_ENABLED)
    )
    easter_egg = clamp_easter_egg(
        float(layer_raw.get("easter_egg", DEFAULT_EASTER_EGG))
    )
    preset_start_clean = bool(
        layer_raw.get("preset_start_clean", DEFAULT_PRESET_START_CLEAN)
    )
    preset_switching_list = _parse_preset_switching_list(slot, layer_raw, ctx)
    follow_stem = bool(layer_raw.get("follow_stem", DEFAULT_LAYER_FOLLOW_STEM))
    placed, placement, edge_softness_pct = _parse_placement(slot, layer_raw)
    return LayerConfig(
        preset=_resolve_preset(preset_raw, preset_root),
        preset_folder=_parse_preset_folder(slot, layer_raw, preset_root),
        stem=stem,
        name=_parse_visualizer_name(slot, layer_raw),
        enabled=bool(layer_raw.get("enabled", DEFAULT_LAYER_ENABLED)),
        opacity=float(layer_raw.get("opacity", DEFAULT_LAYER_OPACITY)),
        audio_gain=clamp_audio_gain(gain_raw)
        if gain_raw is not None
        else None,
        mix_blend_pct=clamp_mix_blend_pct(
            require_non_negative_number(
                layer_raw.get("mix_blend", DEFAULT_MIX_BLEND_PCT),
                f"layers.{slot}.mix_blend",
            )
        ),
        effects=_parse_effects(slot, stem, layer_raw),
        colour=_parse_colour(slot, layer_raw),
        blend_mode=parse_blend_mode(slot, stem, layer_raw),
        locked=bool(layer_raw.get("locked", DEFAULT_LAYER_LOCKED)),
        follow_stem=follow_stem,
        lane=None if follow_stem else _parse_lane(slot, layer_raw, ctx),
        preset_switching=preset_switching,
        preset_switching_trigger=preset_switching_trigger,
        preset_duration=preset_duration,
        soft_cut_duration=soft_cut_duration,
        hard_cut_duration=hard_cut_duration,
        hard_cut_sensitivity=hard_cut_sensitivity,
        hard_cut_enabled=hard_cut_enabled,
        easter_egg=easter_egg,
        preset_start_clean=preset_start_clean,
        preset_switching_list=preset_switching_list,
        placed=placed,
        placement=placement,
        edge_softness_pct=edge_softness_pct,
        in_split=bool(layer_raw.get("in_split", DEFAULT_LAYER_IN_SPLIT)),
    )


def persist_preset_list_entry(
    entry: PresetListEntry, cfg_dir: Path | None
) -> dict[str, str]:
    path = (
        entry.file.as_posix()
        if cfg_dir is None
        else config_relative_path(entry.file, cfg_dir)
    )
    out = {"path": path}
    if entry.source is not None:
        out["source"] = entry.source
    return out


@lru_cache(maxsize=64)
def _persisted_preset_list(
    entries: tuple[PresetListEntry, ...], cfg_dir: Path | None
) -> tuple[dict[str, str], ...]:
    return tuple(persist_preset_list_entry(entry, cfg_dir) for entry in entries)


def persist_preset_list(
    entries: Sequence[PresetListEntry], cfg_dir: Path | None
) -> list[dict[str, str]]:
    """A preset list as saved, kept per list content for the dirty check, which
    asks on every frame. Each call gets its own dicts, so YAML writes no aliases
    where two layers hold the same list."""
    return [dict(entry) for entry in _persisted_preset_list(tuple(entries), cfg_dir)]


def persist_layers(
    ctx: PersistCtx, layer_order: Sequence[str]
) -> list[dict[str, Any]]:
    """Every layer and the Post-FX line, in *layer_order*, front to back."""
    texts = {
        text_layer_key(entry["id"]): entry for entry in persist_text_layers(ctx)
    }
    visualizers = {
        entry["id"]: entry
        for entry in _persist_visualizers(
            ctx, [key for key in layer_order if key in ctx.session.layers]
        )
    }
    line = {"id": POST_FX_LINE, "type": POST_FX_LINE}
    entries = {**visualizers, **texts, POST_FX_LINE: line}
    return [entries[key] for key in layer_order]


def _persist_visualizers(
    ctx: PersistCtx, slots: Sequence[str]
) -> list[dict[str, Any]]:
    preset_root = ctx.cfg.paths.preset_root
    layers_out: list[dict[str, Any]] = []
    project = ctx.session.project

    for slot in slots:
        runtime = ctx.session.layers[slot]
        stem = runtime.stem
        if runtime.preset_switching == "on" and runtime.layer_preset is not None:
            # Browsing with switching on is a preview; the layer's preset stays.
            anchor = runtime.layer_preset
        else:
            anchor = runtime.playlist.anchor
        preset = config_anchor_path(anchor, preset_root)
        preset_folder = _persist_preset_folder(
            runtime.home_folder(), anchor, preset_root
        )
        opacity = runtime.opacity_pct / 100.0
        enabled = runtime.enabled
        blend_mode = runtime.blend_mode
        gain = runtime.audio_gain
        effects = runtime.effects
        locked = runtime.locked
        preset_switching = runtime.preset_switching
        preset_switching_trigger = runtime.preset_switching_trigger
        preset_duration = runtime.preset_duration
        soft_cut_duration = runtime.soft_cut_duration
        hard_cut_duration = runtime.hard_cut_duration
        hard_cut_sensitivity = runtime.hard_cut_sensitivity
        hard_cut_enabled = runtime.hard_cut_enabled
        easter_egg = runtime.easter_egg
        preset_start_clean = runtime.preset_start_clean
        preset_switching_list = list(runtime.preset_list)

        layer_out: dict[str, Any] = {
            "id": slot,
            "type": VISUALIZER_TYPE,
            "stem": stem,
            "preset": preset,
            "enabled": enabled,
            "opacity": opacity,
            "blend_mode": blend_mode,
            "locked": locked,
            "follow_stem": runtime.follow_stem,
        }
        if runtime.name != DEFAULT_VISUALIZER_NAME:
            layer_out["name"] = runtime.name
        if preset_folder is not None:
            layer_out["preset_folder"] = preset_folder
        gain = clamp_audio_gain(gain)
        if gain != project.default_audio_gain(stem):
            layer_out["audio_gain"] = gain
        if runtime.mix_blend_pct != DEFAULT_MIX_BLEND_PCT:
            layer_out["mix_blend"] = runtime.mix_blend_pct
        placement = _persist_placement(
            runtime.placed, runtime.placement, runtime.edge_softness_pct
        )
        if placement is not None:
            layer_out["placement"] = placement
        in_split = ctx.in_split.get(slot, runtime.in_split)
        if in_split != DEFAULT_LAYER_IN_SPLIT:
            layer_out["in_split"] = in_split
        colour = _persist_colour(runtime.colour)
        if colour is not None:
            layer_out["colour"] = colour
        sparse = sparse_effects(effects)
        if sparse is not None:
            layer_out["effects"] = sparse
        if preset_switching != DEFAULT_PRESET_SWITCHING:
            layer_out["preset_switching"] = preset_switching
        if preset_switching_trigger != DEFAULT_PRESET_SWITCHING_TRIGGER:
            layer_out["preset_switching_trigger"] = preset_switching_trigger
        if preset_duration != DEFAULT_PRESET_DURATION:
            layer_out["preset_duration"] = preset_duration
        if soft_cut_duration != DEFAULT_SOFT_CUT_DURATION:
            layer_out["soft_cut_duration"] = soft_cut_duration
        if hard_cut_duration != DEFAULT_HARD_CUT_DURATION:
            layer_out["hard_cut_duration"] = hard_cut_duration
        if hard_cut_sensitivity != DEFAULT_HARD_CUT_SENSITIVITY:
            layer_out["hard_cut_sensitivity"] = hard_cut_sensitivity
        if hard_cut_enabled != DEFAULT_HARD_CUT_ENABLED:
            layer_out["hard_cut_enabled"] = hard_cut_enabled
        if easter_egg != DEFAULT_EASTER_EGG:
            layer_out["easter_egg"] = easter_egg
        if preset_start_clean != DEFAULT_PRESET_START_CLEAN:
            layer_out["preset_start_clean"] = preset_start_clean
        if preset_switching_list:
            layer_out["preset_switching_list"] = persist_preset_list(
                preset_switching_list, ctx.cfg_dir
            )
        if not runtime.follow_stem:
            layer_out.update(
                _persist_lane(ctx.session.timeline.lanes[slot], ctx.cfg_dir)
            )
        layers_out.append(layer_out)

    return layers_out


def template_layer_entry(
    slot: str, stem: StemSource = DEFAULT_NEW_LAYER_STEM
) -> dict[str, Any]:
    return {
        "id": slot,
        "type": VISUALIZER_TYPE,
        "stem": stem,
        "preset": f"presets/{stem}/",
        "enabled": DEFAULT_LAYER_ENABLED,
        "opacity": DEFAULT_LAYER_OPACITY,
        "blend_mode": DEFAULT_BLEND_MODE[stem],
    }
