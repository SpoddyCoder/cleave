"""Project manifest (project.yaml) for Cleave projects."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import yaml

from cleave.config_schema.editor import (
    DEFAULT_FULL_MIX_AUDIO_GAIN,
    DEFAULT_STEM_AUDIO_GAIN,
    clamp_audio_gain,
)
from cleave.config_schema.project_render import (
    DEFAULT_HDR_PEAK_NITS,
    DEFAULT_PROJECT_RENDER_FORMAT,
    DEFAULT_PROJECT_RENDER_QUALITY,
    DEFAULT_RENDER_FPS,
    DEFAULT_SDR_WHITE_NITS,
    ProjectRenderFormat,
    ProjectRenderQuality,
    clamp_hdr_peak_nits,
    clamp_render_fps,
    clamp_sdr_white_nits,
    parse_project_render_format,
    parse_project_render_quality,
)
from cleave.config_schema.project_resolution import (
    DEFAULT_RESOLUTION_HEIGHT,
    DEFAULT_RESOLUTION_WIDTH,
    clamp_resolution_height,
    clamp_resolution_width,
)
from cleave.song_markers import (
    DEFAULT_SONG_INTENSITY,
    DEFAULT_SONG_MARKER_TYPE,
    SongMarker,
    format_marker_time,
    parse_song_intensity,
    parse_song_marker_type,
)

PROJECT_FILENAME = "project.yaml"
DEFAULT_PROJECT_SLUG = "render"


def _parse_song_markers(raw_markers: object) -> tuple[SongMarker, ...]:
    if raw_markers is None:
        return ()
    if not isinstance(raw_markers, list):
        raise ValueError("invalid project manifest: song-markers")
    markers: list[SongMarker] = []
    for item in raw_markers:
        if isinstance(item, (int, float)):
            markers.append(SongMarker(float(item)))
            continue
        if not isinstance(item, dict):
            raise ValueError("invalid project manifest: song-markers entry")
        if "time" not in item:
            raise ValueError("invalid project manifest: song-markers entry time")
        time = float(item["time"])
        marker_type = DEFAULT_SONG_MARKER_TYPE
        intensity = DEFAULT_SONG_INTENSITY
        try:
            if "type" in item:
                marker_type = parse_song_marker_type(item["type"])
            if "intensity" in item:
                intensity = parse_song_intensity(item["intensity"])
        except ValueError as exc:
            raise ValueError(
                f"{PROJECT_FILENAME}: song marker at "
                f"{format_marker_time(time)}: {exc}"
            ) from exc
        markers.append(SongMarker(time, marker_type, intensity))
    return tuple(markers)


def _song_markers_to_yaml(markers: Sequence[SongMarker]) -> list[dict]:
    return [
        {"time": float(m.time), "type": m.marker_type, "intensity": m.intensity}
        for m in markers
    ]


def _parse_gain(raw: object, label: str) -> float:
    if isinstance(raw, bool):
        raise ValueError(f"invalid project manifest: {label}")
    try:
        return clamp_audio_gain(float(raw))  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise ValueError(f"invalid project manifest: {label}") from exc


def _parse_audio_gain(raw: object) -> AudioGainSettings | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError("invalid project manifest: audio_gain")
    return AudioGainSettings(
        full_mix=_parse_gain(
            raw.get("full_mix", DEFAULT_FULL_MIX_AUDIO_GAIN), "audio_gain.full_mix"
        ),
        stems=_parse_gain(
            raw.get("stems", DEFAULT_STEM_AUDIO_GAIN), "audio_gain.stems"
        ),
    )


def _parse_manifest_int(raw: object, label: str) -> int:
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise ValueError(f"invalid project manifest: {label}")
    return raw


def _parse_resolution(raw: object) -> ProjectResolutionSettings | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError("invalid project manifest: resolution")
    width_raw = raw.get("width", DEFAULT_RESOLUTION_WIDTH)
    height_raw = raw.get("height", DEFAULT_RESOLUTION_HEIGHT)
    return ProjectResolutionSettings(
        width=clamp_resolution_width(
            _parse_manifest_int(width_raw, "resolution.width")
        ),
        height=clamp_resolution_height(
            _parse_manifest_int(height_raw, "resolution.height")
        ),
    )


def _parse_render(raw: object) -> ProjectRenderSettings | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError("invalid project manifest: render")
    fps_raw = raw.get("fps", DEFAULT_RENDER_FPS)
    quality_raw = raw.get("quality", DEFAULT_PROJECT_RENDER_QUALITY)
    format_raw = raw.get("format", DEFAULT_PROJECT_RENDER_FORMAT)
    peak_raw = raw.get("hdr_peak_nits", DEFAULT_HDR_PEAK_NITS)
    white_raw = raw.get("sdr_white_nits", DEFAULT_SDR_WHITE_NITS)
    try:
        quality = parse_project_render_quality(quality_raw)
        render_format = parse_project_render_format(format_raw)
    except ValueError as exc:
        raise ValueError(f"invalid project manifest: {exc}") from exc
    return ProjectRenderSettings(
        fps=clamp_render_fps(_parse_manifest_int(fps_raw, "render.fps")),
        quality=quality,
        format=render_format,
        hdr_peak_nits=clamp_hdr_peak_nits(
            _parse_manifest_int(peak_raw, "render.hdr_peak_nits")
        ),
        sdr_white_nits=clamp_sdr_white_nits(
            _parse_manifest_int(white_raw, "render.sdr_white_nits")
        ),
    )


@dataclass(frozen=True)
class AudioGainSettings:
    """Default audio gain for layers on the full mix and on a stem."""

    full_mix: float = DEFAULT_FULL_MIX_AUDIO_GAIN
    stems: float = DEFAULT_STEM_AUDIO_GAIN


@dataclass(frozen=True)
class ProjectResolutionSettings:
    width: int = DEFAULT_RESOLUTION_WIDTH
    height: int = DEFAULT_RESOLUTION_HEIGHT


@dataclass(frozen=True)
class ProjectRenderSettings:
    fps: int = DEFAULT_RENDER_FPS
    quality: ProjectRenderQuality = DEFAULT_PROJECT_RENDER_QUALITY
    format: ProjectRenderFormat = DEFAULT_PROJECT_RENDER_FORMAT
    hdr_peak_nits: int = DEFAULT_HDR_PEAK_NITS
    sdr_white_nits: int = DEFAULT_SDR_WHITE_NITS

    def to_dict(self) -> dict[str, object]:
        """The ``render:`` mapping in ``project.yaml``."""
        return {
            "fps": clamp_render_fps(self.fps),
            "quality": parse_project_render_quality(self.quality),
            "format": parse_project_render_format(self.format),
            "hdr_peak_nits": clamp_hdr_peak_nits(self.hdr_peak_nits),
            "sdr_white_nits": clamp_sdr_white_nits(self.sdr_white_nits),
        }


@dataclass(frozen=True)
class ProjectManifest:
    version: int
    slug: str
    mix_filename: str
    original_path: str
    separated_at: str
    # None while the song has not been separated: a full mix project.
    demucs_model: str | None
    restored_from: str | None = None
    song_markers: tuple[SongMarker, ...] = ()
    audio_gain: AudioGainSettings | None = None
    resolution: ProjectResolutionSettings | None = None
    render: ProjectRenderSettings | None = None

    @classmethod
    def from_dict(cls, data: dict) -> ProjectManifest:
        mix = data.get("mix")
        ingest = data.get("ingest")
        if not isinstance(mix, dict) or not isinstance(ingest, dict):
            raise ValueError("invalid project manifest: missing mix or ingest")
        filename = mix.get("filename")
        if not isinstance(filename, str) or not filename:
            raise ValueError("invalid project manifest: mix.filename")
        restored = data.get("restored-from")
        restored_from = None if restored is None else str(restored)
        return cls(
            version=int(data["version"]),
            slug=str(data["slug"]),
            mix_filename=filename,
            original_path=str(ingest["original_path"]),
            separated_at=str(ingest["separated_at"]),
            demucs_model=(
                None
                if ingest["demucs_model"] is None
                else str(ingest["demucs_model"])
            ),
            restored_from=restored_from,
            song_markers=_parse_song_markers(data.get("song-markers")),
            audio_gain=_parse_audio_gain(data.get("audio_gain")),
            resolution=_parse_resolution(data.get("resolution")),
            render=_parse_render(data.get("render")),
        )

    def to_dict(self) -> dict:
        data = {
            "version": self.version,
            "slug": self.slug,
            "mix": {"filename": self.mix_filename},
            "ingest": {
                "original_path": self.original_path,
                "separated_at": self.separated_at,
                "demucs_model": self.demucs_model,
            },
        }
        if self.restored_from is not None:
            data["restored-from"] = self.restored_from
        if self.song_markers:
            data["song-markers"] = _song_markers_to_yaml(self.song_markers)
        if self.audio_gain is not None:
            data["audio_gain"] = {
                "full_mix": self.audio_gain.full_mix,
                "stems": self.audio_gain.stems,
            }
        if self.resolution is not None:
            data["resolution"] = {
                "width": self.resolution.width,
                "height": self.resolution.height,
            }
        if self.render is not None:
            data["render"] = self.render.to_dict()
        return data


def manifest_path(project_dir: Path) -> Path:
    return project_dir / PROJECT_FILENAME


def _read_manifest_mapping(project_dir: Path) -> dict:
    path = manifest_path(project_dir)
    if not path.is_file():
        raise FileNotFoundError(f"project manifest not found: {path}")
    with path.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"invalid project manifest: {path}")
    return data


def _write_manifest_mapping(project_dir: Path, data: dict) -> Path:
    path = manifest_path(project_dir)
    with path.open("w", encoding="utf-8") as handle:
        yaml.safe_dump(data, handle, sort_keys=False)
    return path


def _patch_manifest(project_dir: Path, patch: Callable[[dict], None]) -> Path:
    data = _read_manifest_mapping(project_dir)
    patch(data)
    return _write_manifest_mapping(project_dir, data)


def _ensure_mapping(data: dict, key: str) -> dict:
    section = data.get(key)
    if not isinstance(section, dict):
        section = {}
        data[key] = section
    return section


def rewrite_manifest_slug(
    project_dir: Path,
    slug: str,
    *,
    restored_from: str | None = None,
) -> Path:
    """Update ``project.yaml`` *slug* and optional ``restored-from`` provenance."""

    def patch(data: dict) -> None:
        data["slug"] = slug
        if restored_from is None:
            data.pop("restored-from", None)
        else:
            data["restored-from"] = restored_from

    return _patch_manifest(project_dir, patch)


def load_manifest(project_dir: Path) -> ProjectManifest:
    path = manifest_path(project_dir)
    if not path.is_file():
        raise FileNotFoundError(f"project manifest not found: {path}")
    with path.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"invalid project manifest: {path}")
    return ProjectManifest.from_dict(data)


def coerce_song_markers(
    markers: Sequence[SongMarker | float] | None,
) -> tuple[SongMarker, ...]:
    if markers is None:
        return ()
    out: list[SongMarker] = []
    for item in markers:
        if isinstance(item, SongMarker):
            out.append(item)
        else:
            out.append(SongMarker(float(item)))
    return tuple(out)


def write_manifest(
    project_dir: Path,
    *,
    slug: str,
    mix_filename: str,
    original_path: Path,
    demucs_model: str | None,
    separated_at: datetime | None = None,
    song_markers: Sequence[SongMarker | float] | None = None,
    audio_gain: AudioGainSettings | None = None,
    resolution: ProjectResolutionSettings | None = None,
    render: ProjectRenderSettings | None = None,
) -> Path:
    """Create or update ``project.yaml`` mix and ingest fields.

    When the file already exists, only ``slug``, ``mix.filename``, and
    ``ingest`` are updated. ``song-markers``, ``audio_gain``,
    ``resolution``, ``render``, ``restored-from``, and other fields are preserved unless
    passed explicitly.
    """
    when = separated_at or datetime.now(timezone.utc)
    path = manifest_path(project_dir)
    original = str(original_path.resolve())
    separated = when.isoformat()
    if path.is_file():

        def patch(data: dict) -> None:
            data["slug"] = slug
            _ensure_mapping(data, "mix")["filename"] = mix_filename
            ingest = _ensure_mapping(data, "ingest")
            ingest["original_path"] = original
            ingest["separated_at"] = separated
            ingest["demucs_model"] = demucs_model
            if song_markers is not None:
                _set_song_markers(data, coerce_song_markers(song_markers))
            if audio_gain is not None:
                section = _ensure_mapping(data, "audio_gain")
                section["full_mix"] = audio_gain.full_mix
                section["stems"] = audio_gain.stems
            if resolution is not None:
                section = _ensure_mapping(data, "resolution")
                section["width"] = resolution.width
                section["height"] = resolution.height
            if render is not None:
                _ensure_mapping(data, "render").update(render.to_dict())

        return _patch_manifest(project_dir, patch)

    manifest = ProjectManifest(
        version=1,
        slug=slug,
        mix_filename=mix_filename,
        original_path=original,
        separated_at=separated,
        demucs_model=demucs_model,
        song_markers=coerce_song_markers(song_markers),
        audio_gain=audio_gain,
        resolution=resolution,
        render=render,
    )
    with path.open("w", encoding="utf-8") as handle:
        yaml.safe_dump(manifest.to_dict(), handle, sort_keys=False)
    return path


def _set_song_markers(data: dict, markers: Sequence[SongMarker]) -> None:
    if markers:
        data["song-markers"] = _song_markers_to_yaml(markers)
    else:
        data.pop("song-markers", None)


def save_song_markers(
    project_dir: Path, markers: Sequence[SongMarker | float]
) -> Path:
    """Replace ``song-markers`` in ``project.yaml``, preserving ingest and provenance."""

    def patch(data: dict) -> None:
        _set_song_markers(data, coerce_song_markers(markers))

    return _patch_manifest(project_dir, patch)


def save_audio_gain_settings(
    project_dir: Path, *, full_mix: float, stems: float
) -> Path:
    """Replace ``audio_gain`` in ``project.yaml``, preserving ingest and provenance."""

    def patch(data: dict) -> None:
        section = _ensure_mapping(data, "audio_gain")
        section["full_mix"] = clamp_audio_gain(full_mix)
        section["stems"] = clamp_audio_gain(stems)

    return _patch_manifest(project_dir, patch)


def save_resolution_settings(project_dir: Path, *, width: int, height: int) -> Path:
    """Replace ``resolution`` in ``project.yaml``, preserving ingest and provenance."""

    def patch(data: dict) -> None:
        section = _ensure_mapping(data, "resolution")
        section["width"] = clamp_resolution_width(width)
        section["height"] = clamp_resolution_height(height)

    return _patch_manifest(project_dir, patch)


def save_render_settings(project_dir: Path, render: ProjectRenderSettings) -> Path:
    """Replace ``render`` in ``project.yaml``, preserving ingest and provenance."""

    def patch(data: dict) -> None:
        _ensure_mapping(data, "render").update(render.to_dict())

    return _patch_manifest(project_dir, patch)


def mix_path(project_dir: Path) -> Path:
    manifest = load_manifest(project_dir)
    return project_dir / manifest.mix_filename


def resolve_mix_path(project_dir: Path) -> Path:
    if not manifest_path(project_dir).is_file():
        raise FileNotFoundError("no project mix; run separate first")

    path = mix_path(project_dir)
    if not path.is_file():
        raise FileNotFoundError(f"audio not found: {path}")
    return path
