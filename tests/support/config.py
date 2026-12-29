"""Shared config helpers for unit tests."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

from cleave.config import (
    BloomConfig,
    MirrorConfig,
    ColourConfig,
    ChromaBoostConfig,
    FadeConfig,
    FadeSideConfig,
    HighlightRolloffConfig,
    LayerConfig,
    RenderPostFxConfig,
    VIZ_CONFIG_FILENAME,
    dump_yaml,
)
from cleave.user_config import EditorSettings
from cleave.config_schema.editor import dump_editor_section
from cleave.config_schema.layers import (
    DEFAULT_LAYER_SLOTS,
    template_layer_entry,
)
from cleave.config_schema.render import (
    DEFAULT_FADE_CURVE,
    DEFAULT_FADE_ENABLED,
    DEFAULT_FADE_IN_END,
    DEFAULT_FADE_IN_START,
    DEFAULT_FADE_OUT_END,
    DEFAULT_FADE_OUT_START,
    default_bloom_runtime_values,
    default_mirror_runtime_values,
    default_colour_runtime_values,
    default_chroma_boost_runtime_values,
    default_highlight_rolloff_runtime_values,
)
from cleave.stems import FOUR_STEM_NAMES, StemSource
from cleave.preset_playlist import playlist_at_dir
from cleave.viz.session import (
    LayerRuntime,
    PostFxRuntime,
    default_post_fx_runtime as _session_default_post_fx_runtime,
)

TEST_LAYER_STEMS: dict[str, StemSource] = {
    "layer_1": "drums",
    "layer_2": "bass",
    "layer_3": "vocals",
    "layer_4": "other",
}


def default_highlight_rolloff_config() -> HighlightRolloffConfig:
    return HighlightRolloffConfig(**default_highlight_rolloff_runtime_values())


def default_chroma_boost_config() -> ChromaBoostConfig:
    return ChromaBoostConfig(**default_chroma_boost_runtime_values())


def default_fade_config() -> FadeConfig:
    return FadeConfig(
        enabled=DEFAULT_FADE_ENABLED,
        fade_in=FadeSideConfig(
            start=DEFAULT_FADE_IN_START,
            end=DEFAULT_FADE_IN_END,
            type=DEFAULT_FADE_CURVE,
        ),
        fade_out=FadeSideConfig(
            start=DEFAULT_FADE_OUT_START,
            end=DEFAULT_FADE_OUT_END,
            type=DEFAULT_FADE_CURVE,
        ),
    )


def default_post_fx_config(**overrides: object) -> RenderPostFxConfig:
    values: dict[str, object] = {
        "fade": default_fade_config(),
        "bloom": BloomConfig(**default_bloom_runtime_values()),
        "mirror": MirrorConfig(**default_mirror_runtime_values()),
        "colour": ColourConfig(**default_colour_runtime_values()),
    }
    values.update(overrides)
    return RenderPostFxConfig(**values)  # type: ignore[arg-type]


def default_post_fx_runtime(**overrides: object) -> PostFxRuntime:
    runtime = _session_default_post_fx_runtime()
    if not overrides:
        return runtime
    return replace(runtime, **overrides)  # type: ignore[arg-type]


def post_fx_runtime_all_off() -> PostFxRuntime:
    """Post-FX with every effect switched off."""
    runtime = _session_default_post_fx_runtime()
    runtime.fade.enabled = False
    runtime.bloom.enabled = False
    runtime.mirror.enabled = False
    runtime.colour.enabled = False
    return runtime


def slot_for_stem(stem: str) -> str:
    for slot, assigned in TEST_LAYER_STEMS.items():
        if assigned == stem:
            return slot
    raise KeyError(stem)


def make_preset_dirs(preset_root: Path) -> None:
    for stem in FOUR_STEM_NAMES:
        stem_dir = preset_root / stem
        stem_dir.mkdir(parents=True, exist_ok=True)
        (stem_dir / "anchor.milk").write_text("milk", encoding="utf-8")


def layer_configs(preset_root: Path) -> dict[str, LayerConfig]:
    return {
        slot: LayerConfig(
            preset=preset_root / TEST_LAYER_STEMS[slot] / "anchor.milk",
            stem=TEST_LAYER_STEMS[slot],
        )
        for slot in DEFAULT_LAYER_SLOTS
    }


def layer_runtimes(
    preset_root: Path,
    **per_slot: dict,
) -> dict[str, LayerRuntime]:
    runtimes: dict[str, LayerRuntime] = {}
    for slot in DEFAULT_LAYER_SLOTS:
        stem = TEST_LAYER_STEMS[slot]
        stem_dir = preset_root / stem
        kwargs = per_slot.get(slot, {})
        runtimes[slot] = LayerRuntime(
            playlist=playlist_at_dir(stem_dir, index=0),
            browse_floor=stem_dir,
            **kwargs,
        )
    return runtimes


def saved_layer(data: dict[str, Any], layer_id: str) -> dict[str, Any]:
    """The entry for *layer_id* in a project file's ``layers`` list."""
    return next(layer for layer in data["layers"] if layer["id"] == layer_id)


def write_minimal_config(project_dir: Path, preset_root: Path, **overrides) -> Path:
    project_dir.mkdir(parents=True, exist_ok=True)
    preset_root.mkdir(parents=True, exist_ok=True)

    for stem in FOUR_STEM_NAMES:
        milk = preset_root / stem / f"{stem}.milk"
        milk.parent.mkdir(parents=True, exist_ok=True)
        milk.write_text(f"; minimal test preset for {stem}\n", encoding="utf-8")

    texture_root = preset_root / "textures"
    texture_root.mkdir(parents=True, exist_ok=True)

    data: dict = {
        "paths": {
            "preset_root": str(preset_root),
            "texture_paths": [str(texture_root)],
        },
        "layers": [
            {
                **template_layer_entry(slot, stem=TEST_LAYER_STEMS[slot]),
                "preset": (
                    f"{TEST_LAYER_STEMS[slot]}/{TEST_LAYER_STEMS[slot]}.milk"
                ),
            }
            for slot in DEFAULT_LAYER_SLOTS
        ],
    }
    data.update(overrides)

    config_path = project_dir / VIZ_CONFIG_FILENAME
    with config_path.open("w", encoding="utf-8") as handle:
        dump_yaml(data, handle)

    return config_path


def write_user_config_file(
    path: Path,
    *,
    preset_root: Path | None = None,
    texture_paths: tuple[Path, ...] | None = None,
    editor: EditorSettings | None = None,
) -> Path:
    """Write a minimal user config file for merge and path tests."""
    data: dict = {}
    if editor is not None:
        data["editor"] = dump_editor_section(editor)
    if preset_root is not None or texture_paths is not None:
        paths: dict = {}
        if preset_root is not None:
            paths["preset_root"] = str(preset_root)
        if texture_paths is not None:
            paths["texture_paths"] = [str(entry) for entry in texture_paths]
        data["paths"] = paths
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        dump_yaml(data, handle)
    return path
