"""Run Demucs stem separation and write stem wavs into a Cleave project."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import cast

import numpy as np

from cleave.config import (
    ensure_project_viz_config,
    project_viz_config_path,
    remap_layers_to_stem_count,
)
from cleave.open_target import AUDIO_SUFFIXES, UNSUPPORTED_AUDIO_FORMAT
from cleave.stems import (
    FULL_MIX_ONLY,
    SIX_STEM_NAMES,
    STEM_SOURCES,
    StemCount,
    StemSource,
    project_stem_count,
    split_count_for,
    stem_control_label,
    stem_paths,
    stem_sources,
    stems_dir,
)
from cleave.paths import (
    is_frozen,
    model_cache_dir,
    project_dir,
    project_slug,
    resolve_project,
)
from cleave.model_weights import (
    demucs_bag,
    demucs_checkpoint_name,
    demucs_model_for,
    demucs_weight_spec,
    ensure_weight_files,
    hub_checkpoints_dir,
)
from cleave.project import load_manifest, manifest_path, mix_path, write_manifest
from cleave.signals import SIGNALS_VERSION

# Every stem loses its subsonic band: nothing at the stop edge or below, full
# level from the pass edge up. Demucs leaves DC on the stems that drifts.
SUBSONIC_STOP_HZ = 5.0
SUBSONIC_PASS_HZ = 20.0
# The bass stem keeps everything up to the pass edge and nothing past the stop
# edge; Demucs leaves inaudible noise above it that is not in the mix.
BASS_LOWPASS_PASS_HZ = 14000.0
BASS_LOWPASS_STOP_HZ = 16000.0
# Where a split writes its stems until all of them are done.
_PARTIAL_STEMS_DIR = "stems.partial"


def project_stems_complete(project_dir: Path) -> bool:
    """Return True when every stem wav from :func:`stem_paths` exists."""
    paths = stem_paths(project_dir)
    return all(path.is_file() for path in paths.values())


def target_stem_count(
    project_dir: Path, requested: StemCount | None
) -> StemCount:
    """Explicit *requested* count, else the project's own (4 for a new project).

    Every project has the full mix, so asking for only that keeps the stems of
    one that is already separated.
    """
    if requested == FULL_MIX_ONLY and manifest_path(project_dir).is_file():
        return project_stem_count(project_dir)
    if requested is not None:
        return requested
    return project_stem_count(project_dir)


def stem_count_change(project_dir: Path, requested: StemCount | None) -> bool:
    """True when an explicit count differs from an already separated project's."""
    if requested is None or not manifest_path(project_dir).is_file():
        return False
    return target_stem_count(project_dir, requested) != project_stem_count(project_dir)


def signals_complete(project_dir: Path) -> bool:
    """Return True when ``signals.json`` exists at the current schema version."""
    path = project_dir / "signals.json"
    if not path.is_file():
        return False
    try:
        with path.open(encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return False
    if not isinstance(data, dict):
        return False
    return data.get("version") == SIGNALS_VERSION


def signals_beat_detection_stem(project_dir: Path) -> StemSource | None:
    """Return stored ``beat_detection_stem`` from ``signals.json``, or None."""
    path = project_dir / "signals.json"
    if not path.is_file():
        return None
    try:
        with path.open(encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    raw = data.get("beat_detection_stem")
    if isinstance(raw, str) and raw in STEM_SOURCES:
        return cast(StemSource, raw)
    return None


def beat_detection_stem_mismatch(
    project_dir: Path, requested: StemSource | None
) -> bool:
    """True when an explicit stem differs from stored (missing reads as ``full_mix``)."""
    if requested is None or not signals_complete(project_dir):
        return False
    stored = signals_beat_detection_stem(project_dir)
    effective = stored if stored is not None else "full_mix"
    return requested != effective


def resolve_beat_detection_stem(
    project_dir: Path, requested: StemSource | None
) -> StemSource:
    """Explicit CLI value, else stored, else ``full_mix``.

    A stored stem the project no longer has (after a 6 to 4 re-split) reads
    as ``full_mix``.
    """
    if requested is not None:
        return requested
    stored = signals_beat_detection_stem(project_dir)
    if stored is None or stored not in stem_sources(project_stem_count(project_dir)):
        return "full_mix"
    return stored


def _require_beat_stem_in(stem_count: StemCount, stem: StemSource | None) -> None:
    if stem is not None and stem not in stem_sources(stem_count):
        raise ValueError(
            f"beat detection stem {stem_control_label(stem)!r} needs a "
            f"{split_count_for(stem)}-stem project"
        )


def resolve_separate_target(path_or_slug: Path | str) -> tuple[Path, Path]:
    """Resolve *path_or_slug* to ``(project_dir, audio_path)``.

    * Audio file: slug from filename stem, project under ``projects/<slug>/``.
    * Project slug or path: existing project directory and its mix copy.
    """
    raw = Path(path_or_slug)
    if raw.is_file():
        audio_path = raw.resolve()
        _require_supported_audio(audio_path)
        slug = project_slug(audio_path)
        return project_dir(slug).resolve(), audio_path
    project = resolve_project(path_or_slug)
    return project, mix_path(project)


STEM_SPLIT_MISSING_FROZEN = (
    "Stem split is not in this Windows build. "
    "Copy a project from Linux and play that instead."
)
STEM_SPLIT_MISSING_CHECKOUT = (
    "Stem split requires PyTorch and Demucs, which are not installed."
)
TORCHCODEC_AUDIO_IO_ERROR = (
    "Could not finish stem split: audio I/O tried to load TorchCodec, "
    "which this Windows build does not ship."
)


def stem_split_available() -> bool:
    """Return True when PyTorch can be imported (Demucs/analyse extra)."""
    try:
        import torch  # noqa: F401
    except ImportError:
        return False
    return True


def stem_split_missing_message() -> str:
    """Short error when stem split is required but the extra is missing."""
    if is_frozen():
        return STEM_SPLIT_MISSING_FROZEN
    return STEM_SPLIT_MISSING_CHECKOUT


def require_stem_split() -> None:
    """Raise :class:`RuntimeError` when Demucs/analyse extras are missing."""
    if not stem_split_available():
        raise RuntimeError(stem_split_missing_message())


def _validate_audio_path(audio_path: Path) -> None:
    if not audio_path.exists():
        raise FileNotFoundError(f"audio file not found: {audio_path}")
    if not audio_path.is_file():
        raise ValueError(f"not a file: {audio_path}")


def _require_supported_audio(audio_path: Path) -> None:
    """Reject suffixes outside :data:`cleave.open_target.AUDIO_SUFFIXES`."""
    if audio_path.suffix.lower() not in AUDIO_SUFFIXES:
        raise ValueError(f"{UNSUPPORTED_AUDIO_FORMAT}: {audio_path.name}")


def _same_file(left: Path, right: Path) -> bool:
    try:
        return left.resolve() == right.resolve()
    except OSError:
        return False


def _stored_mix_path(project: Path) -> Path | None:
    if not manifest_path(project).is_file():
        return None
    try:
        return mix_path(project)
    except (OSError, ValueError):
        return None


def _is_stored_project_mix(audio_path: Path, project: Path) -> bool:
    """True when *audio_path* is the mix already recorded for *project*."""
    stored = _stored_mix_path(project)
    return stored is not None and _same_file(audio_path, stored)


def _mix_slug(audio_path: Path, project: Path) -> str:
    if manifest_path(project).is_file():
        return load_manifest(project).slug
    return project_slug(audio_path)


def _normalized_mix_path(project: Path, slug: str) -> Path:
    return project / f"{slug}.wav"


def _needs_audio_prepare(audio_path: Path, project: Path) -> bool:
    """True when *audio_path* must be copied or decoded into the project mix."""
    if _is_stored_project_mix(audio_path, project):
        return False
    dest = _normalized_mix_path(project, _mix_slug(audio_path, project))
    return not _same_file(audio_path, dest)


def _partial_mix_path(dest: Path) -> Path:
    return dest.parent / f".{dest.stem}.ingest.wav"


def _cleanup_partial(tmp: Path) -> None:
    try:
        if tmp.is_file():
            tmp.unlink()
    except OSError:
        pass


def _replace_partial(tmp: Path, dest: Path) -> None:
    try:
        if not tmp.is_file():
            raise RuntimeError(f"audio prepare did not write {dest.name}")
        os.replace(tmp, dest)
    except Exception:
        _cleanup_partial(tmp)
        raise


def _copy_wav_atomic(source: Path, dest: Path) -> None:
    """Copy a WAV into *dest* without re-encoding. Leave *dest* untouched on failure."""
    if _same_file(source, dest):
        return
    tmp = _partial_mix_path(dest)
    try:
        shutil.copy2(source, tmp)
        _replace_partial(tmp, dest)
    except Exception:
        _cleanup_partial(tmp)
        raise


def _ffmpeg_to_wav(source: Path, dest: Path) -> None:
    """Decode *source* to 16-bit PCM WAV at *dest*. Native sample rate, no video."""
    from cleave.ffmpeg import ffmpeg_executable

    ffmpeg = ffmpeg_executable()
    tmp = _partial_mix_path(dest)
    cmd = [
        ffmpeg,
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(source),
        "-vn",
        "-acodec",
        "pcm_s16le",
        str(tmp),
    ]
    try:
        subprocess.run(cmd, capture_output=True, check=True)
    except subprocess.CalledProcessError as exc:
        _cleanup_partial(tmp)
        err = (exc.stderr or b"").decode("utf-8", "replace").strip()
        detail = f": {err}" if err else ""
        raise RuntimeError(
            f"ffmpeg failed to convert {source} with {ffmpeg}{detail}"
        ) from exc
    except Exception:
        _cleanup_partial(tmp)
        raise
    try:
        _replace_partial(tmp, dest)
    except RuntimeError as exc:
        raise RuntimeError(
            f"ffmpeg failed to convert {source} with {ffmpeg}"
        ) from exc


_PREPARE_MESSAGE = "Preparing audio…"


def _prepare_project_mix(
    audio_path: Path,
    project: Path,
    *,
    on_progress: Callable[[str, float | None], None] | None = None,
) -> tuple[Path, Path]:
    """Return ``(mix_for_demucs, original_path)``.

    A mix already stored in the project is used in place, including an older
    non-wav filename. A new WAV is copied to ``<project>/<slug>.wav``. Any
    other accepted format is decoded to that WAV. ``original_path`` stays the
    user's source file, or the path already recorded when the mix is reused.
    """
    if _is_stored_project_mix(audio_path, project):
        return audio_path, Path(load_manifest(project).original_path)

    _require_supported_audio(audio_path)
    dest = _normalized_mix_path(project, _mix_slug(audio_path, project))
    if _same_file(audio_path, dest):
        return dest, audio_path

    if on_progress is not None:
        on_progress(_PREPARE_MESSAGE, None)
    project.mkdir(parents=True, exist_ok=True)
    if audio_path.suffix.lower() == ".wav":
        _copy_wav_atomic(audio_path, dest)
    else:
        _ffmpeg_to_wav(audio_path, dest)
    return dest, audio_path


def _load_demucs_bag(model: str):
    """Build Demucs bag *model* from the safetensors :func:`ensure_weight_files` fetched."""
    from demucs.apply import BagOfModels
    from demucs.hf import load_safetensors_model

    bag = demucs_bag(model)
    root = hub_checkpoints_dir()
    models = [
        load_safetensors_model(root / demucs_checkpoint_name(sig))
        for sig in bag.signatures
    ]
    return BagOfModels(models, bag.weights, bag.segment)


def _decode_mix(audio_path: Path, audio_channels: int, samplerate: int):
    """Decode *audio_path* into a ``(channels, samples)`` float tensor for Demucs.

    Uses :func:`cleave.ffmpeg.ffmpeg_executable`: the sidecar when frozen,
    PATH ffmpeg in a checkout. Demucs has no public track loader.
    """
    import torch

    from cleave.ffmpeg import ffmpeg_executable

    ffmpeg = ffmpeg_executable()
    cmd = [
        ffmpeg,
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(audio_path),
        "-f",
        "f32le",
        "-ac",
        str(audio_channels),
        "-ar",
        str(samplerate),
        "pipe:1",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, check=True)
    except subprocess.CalledProcessError as exc:
        err = (exc.stderr or b"").decode("utf-8", "replace").strip()
        detail = f": {err}" if err else ""
        raise RuntimeError(
            f"demucs failed to load {audio_path} with {ffmpeg}{detail}"
        ) from exc
    pcm = np.frombuffer(proc.stdout, dtype=np.float32).copy()
    if pcm.size == 0 or pcm.size % audio_channels != 0:
        raise RuntimeError(f"demucs failed to load {audio_path} with {ffmpeg}")
    return torch.from_numpy(pcm).view(-1, audio_channels).t().contiguous()


def _looks_like_torchcodec_error(exc: BaseException) -> bool:
    """True when *exc* (or a chained cause) names TorchCodec."""
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        text = f"{type(current).__name__}: {current}".lower()
        if "torchcodec" in text or "libtorchcodec" in text:
            return True
        current = current.__cause__ or current.__context__
    return False


def _reraise_torchcodec(exc: BaseException) -> None:
    """Re-raise TorchCodec failures with :data:`TORCHCODEC_AUDIO_IO_ERROR`."""
    if _looks_like_torchcodec_error(exc):
        raise RuntimeError(TORCHCODEC_AUDIO_IO_ERROR) from exc


_SEP_MESSAGE = "Separating stems…"
_SEP_FRAC_MODEL = 0.05
_SEP_FRAC_TRACK = 0.10
_SEP_FRAC_APPLY_END = 0.90


def _report_separation(
    on_progress: Callable[[str, float | None], None] | None,
    fraction: float,
) -> None:
    if on_progress is not None:
        on_progress(_SEP_MESSAGE, fraction)


@contextmanager
def _intercept_demucs_tqdm(
    on_progress: Callable[[str, float | None], None] | None,
    message: str,
    frac_start: float,
    frac_end: float,
) -> Iterator[None]:
    """Redirect Demucs ``apply_model`` tqdm into the loading bar."""
    if on_progress is None:
        yield
        return

    import tqdm as tqdm_mod

    original = tqdm_mod.tqdm
    frac_range = frac_end - frac_start
    last_frac = [frac_start]

    class _ProgressTqdm:
        """Drop-in for ``tqdm.tqdm`` that forwards progress to the loading bar."""

        def __init__(self, iterable=None, *args: object, **kwargs: object) -> None:
            self._iterable = iterable
            self.total = kwargs.get("total")
            if self.total is None and iterable is not None:
                try:
                    self.total = len(iterable)
                except TypeError:
                    pass
            self.n = 0

        def __iter__(self):  # type: ignore[override]
            if self._iterable is None:
                return
            for item in self._iterable:
                self.n += 1
                if self.total and self.total > 0:
                    frac = frac_start + min(1.0, self.n / self.total) * frac_range
                    if frac - last_frac[0] >= 0.01 or self.n >= self.total:
                        last_frac[0] = frac
                        on_progress(message, min(frac, frac_end))
                yield item

        def update(self, n: int = 1) -> None:
            self.n += n

        def close(self) -> None:
            pass

        def __enter__(self):  # type: ignore[override]
            return self

        def __exit__(self, *exc: object) -> None:
            pass

    tqdm_mod.tqdm = _ProgressTqdm  # type: ignore[assignment]
    try:
        yield
    finally:
        tqdm_mod.tqdm = original  # type: ignore[assignment]


def _fast_fft_len(n: int) -> int:
    """The smallest length of at least *n* with no prime factor above 5."""
    best = 1 << max(0, (n - 1).bit_length())
    p5 = 1
    while p5 < best:
        p35 = p5
        while p35 < best:
            size = p35
            while size < n:
                size *= 2
            best = min(best, size)
            p35 *= 3
        p5 *= 5
    return best


def _raised_cosine(freqs: np.ndarray, zero_hz: float, full_hz: float) -> np.ndarray:
    """Gain 0 at *zero_hz*, 1 at *full_hz*, a raised cosine between (either order)."""
    ramp = np.clip((freqs - zero_hz) / (full_hz - zero_hz), 0.0, 1.0)
    return 0.5 * (1.0 - np.cos(np.pi * ramp))


def band_limit(
    array: np.ndarray,
    samplerate: int,
    *,
    lowpass: tuple[float, float] | None = None,
) -> np.ndarray:
    """*array* (``(samples,)`` or ``(samples, channels)``) with its subsonic band
    removed and, given *lowpass* ``(pass_hz, stop_hz)``, everything past it.

    The high-pass passes nothing at ``SUBSONIC_STOP_HZ`` or below and full level
    from ``SUBSONIC_PASS_HZ`` up, which takes out DC even where it drifts. Each
    edge is a raised cosine so the cut does not ring. Zero-phase, over the
    whole signal in the frequency domain, mirrored at its ends so they join
    without a step.
    """
    n = array.shape[0]
    if n < 2:
        return array
    size = _fast_fft_len(n)
    before = min((size - n) // 2, n - 1)
    after = min(size - n - before, n - 1)
    size = n + before + after
    freqs = np.fft.rfftfreq(size, 1.0 / samplerate)
    gain = _raised_cosine(freqs, SUBSONIC_STOP_HZ, SUBSONIC_PASS_HZ)
    if lowpass is not None:
        gain = gain * _raised_cosine(freqs, lowpass[1], lowpass[0])
    gain = gain.astype(np.float32)
    channels = array.reshape(n, -1)
    out = np.empty(channels.shape, dtype=np.float32)
    for ch in range(channels.shape[1]):
        column = channels[:, ch].astype(np.float32)
        column = column - np.float32(column.mean(dtype=np.float64))
        padded = np.pad(column, (before, after), mode="reflect")
        spectrum = np.fft.rfft(padded)
        out[:, ch] = np.fft.irfft(spectrum * gain, n=size)[before : before + n]
    return out.reshape(array.shape)


def clean_stem(array: np.ndarray, name: str, samplerate: int) -> np.ndarray:
    """*array* without its subsonic band and, on the bass stem, its top band.

    Demucs leaves DC that drifts on every stem, and noise near the top of the
    spectrum on the bass stem that is not in the mix. Nobody hears either, but
    they fill meters, presence detection, and what projectM reacts to.
    """
    if name == "bass":
        return band_limit(
            array,
            samplerate,
            lowpass=(BASS_LOWPASS_PASS_HZ, BASS_LOWPASS_STOP_HZ),
        )
    return band_limit(array, samplerate)


def _save_stem_wav(wav, dest: Path, samplerate: int, *, name: str) -> None:
    """Write Demucs source *name* as 16-bit PCM wav via soundfile.

    Avoids Demucs torchaudio wav export, which loads TorchCodec
    FFmpeg DLLs the freeze does not ship. Demucs layout is
    ``(channels, samples)``; soundfile wants ``(samples, channels)``.
    The stem is cleaned (:func:`clean_stem`) before it is written.
    """
    import soundfile as sf

    array = np.asarray(wav.detach().cpu().numpy(), dtype=np.float32)
    if array.ndim == 2:
        array = array.T
    array = clean_stem(array, name, samplerate)
    peak = float(np.abs(array).max()) if array.size else 0.0
    if peak > 0.0:
        array = array / max(1.01 * peak, 1.0)
    dest.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(dest), array, samplerate, subtype="PCM_16")


def _write_demucs_stems(
    audio_path: Path,
    dest_paths: Mapping[str, Path],
    *,
    model: str,
    on_progress: Callable[[str, float | None], None] | None = None,
) -> None:
    """Load *model* in-process and write stem wavs into *dest_paths*.

    Loads the bag with :func:`_load_demucs_bag` and runs ``demucs.apply.apply_model``.
    Imports stay lazy so play/render never load torch. The mix is decoded
    with ffmpeg (:func:`_decode_mix`) and stem wavs are written with
    soundfile, so Demucs never runs ffmpeg, ffprobe, or TorchCodec.
    A missing ffmpeg fails here, before the weight download.
    """
    from cleave.ffmpeg import ffmpeg_executable

    ffmpeg_executable()
    import torch
    from demucs.apply import apply_model

    torch.hub.set_dir(str(model_cache_dir()))
    ensure_weight_files(demucs_weight_spec(model), on_progress=on_progress)
    _report_separation(on_progress, 0.0)
    device = "cuda" if torch.cuda.is_available() else "cpu"

    try:
        model_obj = _load_demucs_bag(model)
        model_obj.cpu()
        model_obj.eval()
        _report_separation(on_progress, _SEP_FRAC_MODEL)
        wav = _decode_mix(
            audio_path, model_obj.audio_channels, model_obj.samplerate
        )
        _report_separation(on_progress, _SEP_FRAC_TRACK)
        ref = wav.mean(0)
        wav -= ref.mean()
        wav /= ref.std()
        with _intercept_demucs_tqdm(
            on_progress, _SEP_MESSAGE, _SEP_FRAC_TRACK, _SEP_FRAC_APPLY_END
        ):
            sources = apply_model(
                model_obj,
                wav[None],
                device=device,
                shifts=1,
                split=True,
                overlap=0.25,
                progress=True,
            )[0]
        # The mix's mean stays off: added back, it would put the whole song's
        # DC offset into every stem.
        sources *= ref.std()
    except FileNotFoundError:
        raise
    except SystemExit as exc:
        raise RuntimeError(f"demucs failed to load {audio_path}") from exc
    except Exception as exc:
        _reraise_torchcodec(exc)
        raise RuntimeError(f"demucs failed for {audio_path}") from exc

    _report_separation(on_progress, _SEP_FRAC_APPLY_END)
    try:
        for index, name in enumerate(model_obj.sources):
            dest = dest_paths.get(name)
            if dest is None:
                continue
            _save_stem_wav(sources[index], dest, model_obj.samplerate, name=name)
    except Exception as exc:
        _reraise_torchcodec(exc)
        raise RuntimeError(f"demucs failed to write stems for {audio_path}") from exc

    _report_separation(on_progress, 1.0)
    missing_src = [name for name, dst in dest_paths.items() if not dst.is_file()]
    if missing_src:
        raise RuntimeError(
            f"demucs output missing stem files: {', '.join(missing_src)}"
        )


def _run_demucs(
    audio_path: Path,
    project_dir: Path,
    *,
    force: bool,
    stem_count: StemCount,
    on_progress: Callable[[str, float | None], None] | None = None,
) -> None:
    """Write *audio_path*'s mix, its stems, and the manifest into *project_dir*.

    Demucs runs only when *stem_count* has stems. They land in the project
    once all are written, and the manifest names them after that, so a split
    that fails leaves the project as it was.
    """
    audio_path = Path(audio_path)
    _validate_audio_path(audio_path)

    if manifest_path(project_dir).is_file():
        slug = load_manifest(project_dir).slug
    else:
        slug = project_slug(audio_path)

    model = demucs_model_for(stem_count)

    project_dir.mkdir(parents=True, exist_ok=True)
    (project_dir / "renders").mkdir(exist_ok=True)

    mix_for_demucs, original = _prepare_project_mix(
        audio_path,
        project_dir,
        on_progress=on_progress,
    )
    mix_filename = mix_for_demucs.name

    if model is not None:
        _split_into(
            project_dir,
            mix_for_demucs,
            stem_paths(project_dir, stem_count),
            model=model,
            on_progress=on_progress,
        )

    if force and manifest_path(project_dir).is_file():
        old_manifest = load_manifest(project_dir)
        if old_manifest.mix_filename != mix_filename:
            stale = project_dir / old_manifest.mix_filename
            if stale.is_file() and not _same_file(stale, mix_for_demucs):
                stale.unlink()

    write_manifest(
        project_dir,
        slug=slug,
        mix_filename=mix_filename,
        original_path=original,
        demucs_model=model,
    )


def _split_into(
    project_dir: Path,
    mix: Path,
    dest_paths: Mapping[str, Path],
    *,
    model: str,
    on_progress: Callable[[str, float | None], None] | None,
) -> None:
    """Split *mix* to a folder beside the stems, then move them to *dest_paths*."""
    partial = project_dir / _PARTIAL_STEMS_DIR
    shutil.rmtree(partial, ignore_errors=True)
    try:
        partial_paths = {name: partial / path.name for name, path in dest_paths.items()}
        _write_demucs_stems(mix, partial_paths, model=model, on_progress=on_progress)
        stems_dir(project_dir).mkdir(exist_ok=True)
        for name, path in partial_paths.items():
            path.replace(dest_paths[name])
    finally:
        shutil.rmtree(partial, ignore_errors=True)


def _remove_stale_stems(project_dir: Path, kept: Mapping[str, Path]) -> None:
    """Delete stem wavs a previous split wrote that *kept* does not name."""
    for name in SIX_STEM_NAMES:
        if name in kept:
            continue
        stale = stems_dir(project_dir) / f"{name}.wav"
        if stale.is_file():
            stale.unlink()


def run_separate(
    target: Path | str,
    *,
    force: bool = False,
    stem_count: StemCount | None = None,
    beat_detection_stem: StemSource | None = None,
    on_progress: Callable[[str, float | None], None] | None = None,
) -> Path:
    """Separate and/or analyse a Cleave project from an audio file or project slug.

    *stem_count* ``None`` keeps the project's count (4 for a new project); a
    different count re-separates and moves layers off stems the new split
    lacks. 0 makes a full mix project, which is analysed but not separated,
    and leaves a project that has stems alone. *beat_detection_stem* is ``None`` when the CLI flag was omitted.
    *on_progress* receives ``(message, fraction)``; ``fraction`` is ``None`` for
    named waits. When omitted, existing stdout messages are unchanged.
    """
    project_dir, audio_path = resolve_separate_target(target)
    count = target_stem_count(project_dir, stem_count)
    _require_beat_stem_in(count, beat_detection_stem)

    count_changed = stem_count_change(project_dir, stem_count)
    stems_complete = project_stems_complete(project_dir)
    signals_done = signals_complete(project_dir)
    stem_mismatch = beat_detection_stem_mismatch(project_dir, beat_detection_stem)

    if (
        stems_complete
        and signals_done
        and not force
        and not count_changed
        and not stem_mismatch
    ):
        _create_viz_config(project_dir, count, on_progress)
        return project_dir

    run_demucs = force or count_changed or not stems_complete
    need_analyse = run_demucs or not signals_done or stem_mismatch
    if need_analyse:
        require_stem_split()

    # A project that opened before this run has to open after it, even if the
    # analysis of its new stems fails.
    openable = stems_complete and signals_done and manifest_path(project_dir).is_file()
    manifest_before = manifest_path(project_dir).read_bytes() if openable else None

    if run_demucs:
        if on_progress is not None:
            if _needs_audio_prepare(audio_path, project_dir):
                on_progress(_PREPARE_MESSAGE, None)
            elif count != FULL_MIX_ONLY:
                on_progress("Separating stems…", None)
        _run_demucs(
            audio_path,
            project_dir,
            force=force,
            stem_count=count,
            on_progress=on_progress,
        )

    if need_analyse:
        from cleave.analyse import run_analyse

        source = resolve_beat_detection_stem(project_dir, beat_detection_stem)
        if on_progress is not None:
            on_progress("Extracting signals…", None)
        else:
            print(
                "Extracting signals (may take a while on longer tracks)…",
                flush=True,
            )
        try:
            run_analyse(
                project_dir,
                beat_detection_stem=source,
                on_progress=on_progress,
            )
        except BaseException:
            if manifest_before is not None:
                manifest_path(project_dir).write_bytes(manifest_before)
            raise

    if run_demucs:
        remap_layers_to_stem_count(project_dir, count)
        _remove_stale_stems(project_dir, stem_paths(project_dir, count))

    _create_viz_config(project_dir, count, on_progress)
    return project_dir


def _create_viz_config(
    project_dir: Path,
    stem_count: StemCount,
    on_progress: Callable[[str, float | None], None] | None,
) -> None:
    """Give a project with no config the template, its credits' clips, and its
    preset lists. Both need the analysed song, so a split that fails first
    leaves this for the next try."""
    from cleave.default_credits import add_default_credits_clips
    from cleave.preset_list_fill import fill_new_project_preset_lists

    if project_viz_config_path(project_dir).is_file():
        return
    ensure_project_viz_config(project_dir, stem_count)
    add_default_credits_clips(project_dir)
    if on_progress is not None:
        on_progress("Filling preset lists…", None)
    fill_new_project_preset_lists(project_dir)
