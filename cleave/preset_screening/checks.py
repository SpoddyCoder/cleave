"""Which checks exist, their labels, versions, and verdict cache keys."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Sequence
from pathlib import Path

from cleave.config_schema.preset_screening import (
    DarkLevel,
    ScreeningSettings,
    dark_level_label,
)
from cleave.preset_library import CHECK_REASONS, CheckReason, CheckVerdict

CheckId = CheckReason
"""A check that blacklists what it finds; the same values as blacklist reasons."""

CHECK_IDS: tuple[CheckId, ...] = CHECK_REASONS

RENDER_CHECKS: tuple[CheckId, ...] = ("too_dark", "whiteout", "faded")
"""Checks that judge rendered frames."""

LOAD_DEPENDENT_CHECKS: tuple[CheckId, ...] = (
    "compile_error",
    "shader_error",
    "missing_texture",
    *RENDER_CHECKS,
)
"""Checks that only judge presets that load, so a run for any of them also
settles the load-error check, and a crash or hang is filed as a load error."""

OPT_IN_CHECKS: tuple[CheckId, ...] = ("shader_error", "missing_texture")
"""Checks that find presets which still play, so whether they look broken is the
user's call: Screen presets and the CLI run them only when asked."""

DEFAULT_CHECKS: tuple[CheckId, ...] = tuple(
    check for check in CHECK_REASONS if check not in OPT_IN_CHECKS
)
"""What Screen presets and ``screen-presets`` run when nothing is chosen."""

CHECK_LABEL: dict[CheckId, str] = {
    "load_error": "Load errors",
    "compile_error": "Compile errors",
    "shader_error": "Shader errors",
    "missing_texture": "Missing textures",
    "too_dark": "Too dark",
    "whiteout": "Whiteout",
    "faded": "Faded",
}

CHECK_VERSION: dict[CheckId, int] = {
    "load_error": 1,
    "compile_error": 1,
    "shader_error": 1,
    "missing_texture": 1,
    "too_dark": 2,
    "whiteout": 2,
    "faded": 1,
}
"""Bump a check's version when its algorithm changes, to re-check presets."""

CHECK_FPS = 30
"""Frames per second of preset time. Feedback builds up per frame, so this
stays fixed; checks stop early instead of skipping frames."""

CHECK_WIDTH = 1280
CHECK_HEIGHT = 720
"""The size presets render at for checks. Many presets draw sprites, dots, and
blur at fixed pixel sizes, so on a small canvas they cover far more of the
frame and their feedback can wash out (Rovastar - Sunflower Passion and
martin - starfield sectors are solid white or yellow at 320x180 and fine at
720p). Checks judge presets at about the size they are watched."""

LOAD_ERROR_FRAMES = 3
"""Frames rendered after a load, so shader compile errors are logged."""

LOAD_TIMEOUT_SEC = 15.0
"""Wall time allowed to load a preset and render its first frames."""

RENDER_TIMEOUT_MARGIN = 2.0
"""Wall seconds allowed per second of preset time a render check asks for."""

RENDER_WINDOW_SEC: dict[CheckId, float] = {
    "too_dark": 10.0,
    "whiteout": 15.0,
    "faded": 15.0,
}
"""The longest stretch of preset time each render check renders."""

VISIBLE_LEVELS: dict[DarkLevel, float] = {
    "near-black": 0.08,
    "very-dim": 0.15,
    "dim": 0.25,
    "murky": 0.35,
}
"""The *visible* luma level for each too dark level: a frame whose brightest
pixels stay below it shows nothing. At 720p they fail about 3 / 7 / 13 / 20
of 500 Cream of the Crop presets (see the preset checks plan). Luma weights
blue lightly, so murky also catches some vivid deep blue presets; a higher
level catches more of those than muddy ones."""

DETAIL_CRASHED = "crashed projectM"
DETAIL_TIMED_OUT = "timed out"

DETAIL_MAX_CHARS = 400


def clip_detail(text: str) -> str:
    """*text* on one line, cut to :data:`DETAIL_MAX_CHARS`."""
    text = " ".join(text.split())
    if len(text) <= DETAIL_MAX_CHARS:
        return text
    return text[: DETAIL_MAX_CHARS - 1] + "…"


def visible_level(settings: ScreeningSettings) -> float:
    return VISIBLE_LEVELS[settings.dark_level]


def dark_share(settings: ScreeningSettings) -> float:
    """The dark threshold setting as a fraction of the samples."""
    return settings.dark_threshold / 100


def white_share(settings: ScreeningSettings) -> float:
    """The whiteout share setting as a fraction of the frame."""
    return settings.whiteout_threshold / 100


def faded_brightness(settings: ScreeningSettings) -> float:
    """The faded brightness setting as a mean luma (0-1)."""
    return settings.faded_brightness / 100


def faded_contrast(settings: ScreeningSettings) -> float:
    """The faded contrast setting as a fraction of the frame's mean luma."""
    return settings.faded_contrast / 100


def faded_share(settings: ScreeningSettings) -> float:
    """The faded threshold setting as a fraction of the samples."""
    return settings.faded_threshold / 100


def with_load_check(checks: Iterable[CheckId]) -> tuple[CheckId, ...]:
    """*checks*, plus ``load_error`` when a load-dependent check is among them."""
    wanted = set(checks)
    if wanted & set(LOAD_DEPENDENT_CHECKS):
        wanted.add("load_error")
    return tuple(check for check in CHECK_IDS if check in wanted)


def timeout_for(checks: Iterable[CheckId]) -> float:
    """Wall time a preset may take: the load, plus the longest render window
    asked for with a margin for slow GPUs."""
    window = max((RENDER_WINDOW_SEC.get(check, 0.0) for check in checks), default=0.0)
    return LOAD_TIMEOUT_SEC + RENDER_TIMEOUT_MARGIN * window


def texture_folders_digest(texture_paths: Sequence[Path | str]) -> str:
    """A short, order-free fingerprint of the configured texture folders."""
    folders = sorted({str(Path(path).expanduser().resolve()) for path in texture_paths})
    return hashlib.sha1("\n".join(folders).encode("utf-8")).hexdigest()[:12]


def cache_key(
    check_id: CheckId,
    projectm_version: str,
    settings: ScreeningSettings,
    texture_paths: Sequence[Path | str] = (),
) -> str:
    """What a stored verdict must match to count: check version, libprojectM,
    the check's threshold setting, and for missing textures the configured
    texture folders (a texture one user lacks may sit in another's folder)."""
    key = f"{check_id}:v{CHECK_VERSION[check_id]}:pm{projectm_version}"
    if check_id == "missing_texture":
        key += f":tex{texture_folders_digest(texture_paths)}"
    elif check_id == "too_dark":
        key += f":vis{visible_level(settings):g}:dark{dark_share(settings):g}"
    elif check_id == "whiteout":
        key += f":white{white_share(settings):g}:run{settings.whiteout_duration}"
    elif check_id == "faded":
        key += (
            f":bright{faded_brightness(settings):g}:contrast{faded_contrast(settings):g}"
            f":faded{faded_share(settings):g}"
        )
    return key


_KEY_TEXTURES = "tex"
# Longest first: a segment is matched by the first prefix it starts with.
_KEY_PREFIXES: tuple[str, ...] = (
    "contrast", "bright", "faded", "white", "dark", "vis", "run", _KEY_TEXTURES, "pm", "v",
)
_KEY_LABEL: dict[str, str] = {
    "v": "test version",
    "pm": "projectM",
    "vis": "level",
    "dark": "threshold",
    "white": "threshold",
    "run": "duration",
    "bright": "brightness",
    "contrast": "contrast",
    "faded": "threshold",
}


def _key_segments(key: str) -> dict[str, str] | None:
    """A cache key's settings by prefix, without the check id; None when unreadable."""
    out: dict[str, str] = {}
    for segment in key.split(":")[1:]:
        prefix = next((p for p in _KEY_PREFIXES if segment.startswith(p)), None)
        if prefix is None or prefix in out:
            return None
        out[prefix] = segment[len(prefix) :]
    return out


def comparable_key(key: str) -> str:
    """*key* without the texture folders fingerprint.

    The fingerprint holds full folder paths, which differ between any two
    machines, so comparing results across machines leaves it out.
    """
    return ":".join(
        segment
        for segment in key.split(":")
        if not segment.startswith(_KEY_TEXTURES)
    )


def _key_value_text(prefix: str, value: str) -> str:
    if prefix == "pm":
        version, _, build = value.partition("+")
        return f"{version} ({build[:7]})" if build else version
    if prefix == "vis":
        for level, visible in VISIBLE_LEVELS.items():
            if f"{visible:g}" == value:
                return dark_level_label(level)
        return value
    if prefix == "run":
        return f"{value}s"
    if prefix in ("dark", "white", "bright", "contrast", "faded"):
        try:
            return f"{round(float(value) * 100)}%"
        except ValueError:
            return value
    return value


def key_differences(backup_key: str, current_key: str) -> tuple[str, ...]:
    """How *backup_key*'s settings differ from *current_key*'s, in editor terms.

    Such as ``("threshold 90% in the backup, 80% here",)``. The texture folders
    are left out (see :func:`comparable_key`).
    """
    old, new = _key_segments(backup_key), _key_segments(current_key)
    if old is None or new is None or set(old) != set(new):
        return ("different settings",)
    return tuple(
        f"{_KEY_LABEL[prefix]} {_key_value_text(prefix, old[prefix])} in the backup, "
        f"{_key_value_text(prefix, new[prefix])} here"
        for prefix in old
        if prefix != _KEY_TEXTURES and old[prefix] != new[prefix]
    )


def failed(digest: str, check_id: CheckId, key: str, detail: str) -> CheckVerdict:
    return CheckVerdict(digest, check_id, key, False, detail)


CHECK_NOUN: dict[CheckId, tuple[str, str]] = {
    "load_error": ("load error", "load errors"),
    "compile_error": ("compile error", "compile errors"),
    "shader_error": ("shader error", "shader errors"),
    "missing_texture": ("missing texture", "missing textures"),
    "too_dark": ("too dark", "too dark"),
    "whiteout": ("whiteout", "whiteouts"),
    "faded": ("faded", "faded"),
}
"""Singular and plural for counts, as in ``120 load errors``."""


def count_phrase(check_id: CheckId, count: int) -> str:
    one, many = CHECK_NOUN[check_id]
    return f"{count:,} {one if count == 1 else many}"
