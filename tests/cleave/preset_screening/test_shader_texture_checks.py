"""Tests for the shader-error and missing-texture rules, their keys, and opt-in defaults.

Log lines are as libprojectM 4.2 (9e26f5b) writes them for real presets.
"""

from __future__ import annotations

from dataclasses import replace

from pathlib import Path

from cleave.config_schema.preset_screening import (
    ScreeningSettings,
    dump_screening_section,
    parse_screening_section,
)
from cleave.preset_screening.checks import (
    CHECK_IDS,
    CHECK_LABEL,
    DEFAULT_CHECKS,
    NOT_RECOMMENDED_CHECKS,
    SCREENING_ORDER,
    cache_key,
    count_phrase,
    with_load_check,
)
from cleave.preset_screening.missing_textures import missing_texture_outcome
from cleave.preset_screening.protocol import CheckOutcome
from cleave.preset_screening.shader_errors import shader_error_outcome
from cleave.preset_screening.vet import vetted_checks
from cleave.projectm import (
    PROJECTM_LOG_LEVEL_ERROR,
    PROJECTM_LOG_LEVEL_WARN,
    ProjectMLogLine,
)

COMPOSITE = "[FinalComposite] Error compiling composite warp shader code - Using fallback shader."
WARP = "[PerPixelMesh] Error compiling warp shader code."
GLSL = (
    "[Shader] Error compiling fragment shader: 0:120(128): warning: `samples' used "
    "uninitialized\n0:120(35): warning: `samples' used uninitialized\n"
    "0:133(2): error: array index must be < 5\n"
    "0:133(15): error: type error in array constructor: expected: vec4, found float\n"
)


def _warn(text: str) -> ProjectMLogLine:
    return ProjectMLogLine(PROJECTM_LOG_LEVEL_WARN, text)


def _error(text: str) -> ProjectMLogLine:
    return ProjectMLogLine(PROJECTM_LOG_LEVEL_ERROR, text)


def _texture(name: str) -> ProjectMLogLine:
    return _warn(f'[TextureManager] Failed to find requested texture "{name}"')


def test_shader_error_names_the_composite_stage_and_first_compiler_error() -> None:
    outcome = shader_error_outcome((_error(GLSL), _warn(COMPOSITE)))
    assert outcome == CheckOutcome(
        "shader_error", False, "composite: array index must be < 5"
    )


def test_shader_error_names_the_warp_stage_alone() -> None:
    assert shader_error_outcome((_error(WARP),)) == CheckOutcome("shader_error", False, "warp")


def test_shader_error_names_both_stages_in_order() -> None:
    outcome = shader_error_outcome((_warn(COMPOSITE), _error(WARP)))
    assert outcome.detail == "warp, composite"


def test_shader_error_fails_a_translate_failure_without_a_stage_line() -> None:
    outcome = shader_error_outcome(
        (_error("[MilkdropShader] Error translating HLSL warp shader: HLSL parsing failed."),)
    )
    assert outcome == CheckOutcome(
        "shader_error",
        False,
        "shader: Error translating HLSL warp shader: HLSL parsing failed.",
    )


def test_shader_error_passes_other_lines() -> None:
    lines = (
        _texture("rose"),
        _warn("[PerFrameContext] Could not compile per-frame code: syntax error(L3 C1)"),
    )
    assert shader_error_outcome(()) == CheckOutcome("shader_error", True, "")
    assert shader_error_outcome(lines) == CheckOutcome("shader_error", True, "")


def test_missing_texture_names_each_texture_once_in_order() -> None:
    outcome = missing_texture_outcome(
        (_texture("rose"), _warn(COMPOSITE), _texture("pic"), _texture("rose"))
    )
    assert outcome == CheckOutcome("missing_texture", False, "missing: rose, pic")


def test_missing_texture_passes_other_lines_and_decode_failures() -> None:
    lines = (
        _error(WARP),
        _warn(
            '[TextureManager] Failed to create OpenGL texture from callback pixel data for "x"'
        ),
    )
    assert missing_texture_outcome(()) == CheckOutcome("missing_texture", True, "")
    assert missing_texture_outcome(lines) == CheckOutcome("missing_texture", True, "")


def test_new_checks_need_the_load_check() -> None:
    assert with_load_check(("shader_error",)) == ("load_error", "shader_error")
    assert with_load_check(("missing_texture",)) == ("load_error", "missing_texture")
    assert CHECK_LABEL["shader_error"] == "Shader errors"
    assert CHECK_LABEL["missing_texture"] == "Missing textures"
    assert count_phrase("missing_texture", 1) == "1 missing texture"
    assert CHECK_IDS.index("shader_error") < CHECK_IDS.index("too_dark")


def test_recommended_checks_are_the_defaults_and_listed_first() -> None:
    assert NOT_RECOMMENDED_CHECKS == ("missing_texture", "compile_error")
    assert DEFAULT_CHECKS == tuple(
        c for c in CHECK_IDS if c not in ("missing_texture", "compile_error")
    )
    assert sorted(SCREENING_ORDER) == sorted(CHECK_IDS)
    assert SCREENING_ORDER[:4] == (
        "load_error",
        "shader_error",
        "missing_texture",
        "compile_error",
    )


def test_missing_texture_key_follows_the_texture_folders(tmp_path: Path) -> None:
    a, b = tmp_path / "a", tmp_path / "b"
    settings = ScreeningSettings()
    key_ab = cache_key("missing_texture", "4.2", settings, (a, b))
    assert key_ab.startswith("missing_texture:v1:pm4.2:tex")
    assert key_ab == cache_key("missing_texture", "4.2", settings, (str(b), str(a)))
    assert key_ab != cache_key("missing_texture", "4.2", settings, (a,))
    assert cache_key("shader_error", "4.2", settings, (a,)) == cache_key(
        "shader_error", "4.2", settings
    )
    assert cache_key("too_dark", "4.2", settings, (a,)) == cache_key("too_dark", "4.2", settings)


def test_vet_switches_default_to_the_recommended_checks_and_round_trip() -> None:
    assert vetted_checks(ScreeningSettings()) == DEFAULT_CHECKS
    settings = replace(
        ScreeningSettings(), vet_load_errors=False, vet_missing_textures=True, vet_too_dark=False,
        vet_whiteout=False, vet_faded=False,
    )
    assert vetted_checks(settings) == ("shader_error", "missing_texture")
    dumped = dump_screening_section(settings)
    assert dumped["vet_shader_errors"] is True
    assert dumped["vet_missing_textures"] is True
    assert parse_screening_section({"preset_screening": dumped}) == settings
