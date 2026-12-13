"""Filesystem layout for Cleave data, install, and bundled resources."""

from __future__ import annotations

import os
import sys
from functools import lru_cache
from pathlib import Path

# Repo root when running from a checkout (`cleave/` package lives here).
_REPO_ROOT = Path(__file__).resolve().parent.parent

# Windows Documents and %APPDATA% folder (matches Program Files\Cleave).
WINDOWS_APP_FOLDER = "Cleave"

# XDG data and config directory name (lowercase by convention).
XDG_APP_FOLDER = "cleave"

# FOLDERID_Documents {FDD39AD0-238F-46AF-ADB4-6C85480369C7}
_FOLDERID_DOCUMENTS = (
    0xFDD39AD0,
    0x238F,
    0x46AF,
    (0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7),
)


def is_frozen() -> bool:
    """Return True when running from a frozen (PyInstaller) executable."""
    return bool(getattr(sys, "frozen", False))


def repo_root() -> Path:
    """Return the repository root directory.

    Always the checkout, including when tests run against a frozen-style
    monkeypatch of :func:`is_frozen`. Use :func:`resource_dir` for bundled files.
    """
    return _REPO_ROOT.resolve()


def install_dir() -> Path:
    """Return the directory that holds the executable and native sidecars.

    Frozen: parent of ``sys.executable`` (onedir folder root). Checkout: repo root.
    FFmpeg and libprojectM DLLs live here, not in :func:`resource_dir`.
    """
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return repo_root()


def resource_dir() -> Path:
    """Return the directory that holds bundled app files.

    Frozen: ``sys._MEIPASS`` (onedir ``_internal``). Checkout: repo root.
    Template YAML (``assets/project-templates/``) and ``assets/fonts`` live here.
    """
    if is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass).resolve()
        return install_dir()
    return repo_root()


def native_lib_sidecar_first() -> bool:
    """True when native libs are searched beside the install dir before env vars."""
    return is_frozen() or sys.platform == "win32"


def install_sidecar_lib_paths(*relative_names: str) -> list[str]:
    """Return install-dir paths for native library filenames."""
    root = install_dir()
    return [str(root / name) for name in relative_names]


def windows_documents_dir() -> Path:
    """Return the Windows Documents known folder, or ``~/Documents``."""
    try:
        from ctypes import POINTER, Structure, byref, c_wchar_p, windll
        from ctypes.wintypes import BYTE, DWORD, HANDLE, LONG, WORD

        class GUID(Structure):
            _fields_ = [
                ("Data1", DWORD),
                ("Data2", WORD),
                ("Data3", WORD),
                ("Data4", BYTE * 8),
            ]

        data1, data2, data3, data4 = _FOLDERID_DOCUMENTS
        folder_id = GUID(data1, data2, data3, (BYTE * 8)(*data4))
        path_ptr = c_wchar_p()
        get_path = windll.shell32.SHGetKnownFolderPath
        get_path.argtypes = [
            POINTER(GUID),
            DWORD,
            HANDLE,
            POINTER(c_wchar_p),
        ]
        get_path.restype = LONG
        result = get_path(byref(folder_id), 0, None, byref(path_ptr))
        if result != 0 or not path_ptr.value:
            raise OSError(f"SHGetKnownFolderPath failed: {result}")
        try:
            return Path(path_ptr.value)
        finally:
            windll.ole32.CoTaskMemFree(path_ptr)
    except (AttributeError, ImportError, OSError, ValueError):
        return Path.home() / "Documents"


def data_dir() -> Path:
    """Return Cleave data root.

    ``CLEAVE_DATA`` overrides on every OS. Otherwise Windows uses
    ``Documents/Cleave``; Linux uses XDG (``XDG_DATA_HOME/cleave`` or
    ``~/.local/share/cleave``).
    """
    override = os.environ.get("CLEAVE_DATA")
    if override:
        return Path(override).expanduser().resolve()
    if sys.platform == "win32":
        return (windows_documents_dir() / WINDOWS_APP_FOLDER).resolve()
    xdg_data_home = os.environ.get("XDG_DATA_HOME")
    if xdg_data_home:
        return (Path(xdg_data_home) / XDG_APP_FOLDER).resolve()
    return (Path.home() / ".local" / "share" / XDG_APP_FOLDER).resolve()


def default_preset_root() -> Path:
    """Return the default Milkdrop preset directory under :func:`data_dir`."""
    return (data_dir() / "presets").resolve()


def library_db_path() -> Path:
    """Return the preset library database (curation state) under :func:`data_dir`."""
    return (data_dir() / "cleave.db").resolve()


def backups_dir() -> Path:
    """Return the project and preset curation backups folder under :func:`data_dir`."""
    return (data_dir() / "backups").resolve()


def model_cache_dir() -> Path:
    """Return the torch-hub weight cache under :func:`data_dir`.

    Creates the directory if it does not exist. Demucs and Beat This download
    checkpoints here on first run.
    """
    path = (data_dir() / "models").resolve()
    path.mkdir(parents=True, exist_ok=True)
    return path


def cuda_extra_root() -> Path:
    """Return the parent of the downloaded CUDA torch overlay.

    ``CLEAVE_DATA`` overrides on every OS (``<data>/cuda``). Otherwise Windows
    uses ``%LOCALAPPDATA%/Cleave/cuda``: several GB of DLLs belong in local app
    data, not in Documents or the roaming profile.
    """
    if not os.environ.get("CLEAVE_DATA") and sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA")
        if local:
            return (Path(local) / WINDOWS_APP_FOLDER / "cuda").resolve()
    return (data_dir() / "cuda").resolve()


def ensure_data_dirs() -> None:
    """Create the user data directory tree if any parts are missing."""
    root = data_dir()
    for name in ("projects", "presets", "textures", "models", "themes"):
        (root / name).mkdir(parents=True, exist_ok=True)


def default_texture_paths() -> tuple[Path, ...]:
    """Return the default texture search paths under :func:`data_dir`."""
    return ((data_dir() / "textures").resolve(),)


def themes_dir() -> Path:
    """Return the folder that holds user theme files under :func:`data_dir`."""
    return (data_dir() / "themes").resolve()


def projects_dir() -> Path:
    """Return the directory that holds per-track project folders."""
    return data_dir() / "projects"


def drive_roots() -> tuple[Path, ...]:
    """Return the mounted volumes the file picker can browse.

    Native Windows lists drive letters (``C:\\``, ``D:\\``). POSIX lists the
    ``/mnt/<letter>`` directories WSL creates for Windows drives, plus ``/`` so
    the Linux filesystem is never a dead end.
    """
    if sys.platform == "win32":
        return _windows_drive_roots()

    roots: list[Path] = [Path("/")]
    mnt = Path("/mnt")
    try:
        entries = sorted(mnt.iterdir())
    except OSError:
        entries = []
    for entry in entries:
        if len(entry.name) == 1 and entry.name.isalpha() and entry.is_dir():
            roots.append(entry)
    return tuple(roots)


def _windows_drive_roots() -> tuple[Path, ...]:
    try:
        from ctypes import windll

        mask = windll.kernel32.GetLogicalDrives()
    except (AttributeError, ImportError, OSError):
        mask = 0

    roots = [
        Path(f"{chr(ord('A') + index)}:\\")
        for index in range(26)
        if mask & (1 << index)
    ]
    if roots:
        return tuple(roots)
    return (Path(f"{Path.home().drive or 'C:'}\\"),)


def project_dir(slug: str) -> Path:
    """Return the project directory for *slug* under :func:`projects_dir`."""
    return projects_dir() / slug


def validate_project_slug(slug: str) -> None:
    """Raise :class:`ValueError` when *slug* is not a safe project identifier."""
    if "/" in slug or "\\" in slug or slug in (".", ".."):
        raise ValueError(f"invalid project slug: {slug!r}")


def resolve_project(path_or_slug: Path | str) -> Path:
    """Resolve a project slug or path to an existing project directory.

    * Slug: ``sights-and-sounds-26`` -> ``projects_dir() / slug``
    * Relative: ``projects/sights-and-sounds-26`` -> under :func:`data_dir`
    * Absolute: path to the project directory as-is
    """
    raw = Path(path_or_slug)

    if raw.is_absolute():
        candidate = raw.resolve()
    elif len(raw.parts) >= 2 and raw.parts[0] == "projects":
        candidate = (data_dir() / raw).resolve()
    else:
        slug = os.fspath(path_or_slug)
        validate_project_slug(slug)
        candidate = project_dir(slug).resolve()

    if not candidate.is_dir():
        raise FileNotFoundError(f"project not found: {candidate}")

    return candidate


def project_slug(audio_path: Path) -> str:
    """Derive a project slug from an audio file path (stem of the filename)."""
    return audio_path.stem


def default_project_config(project: Path) -> Path:
    """Return the default per-project visualizer config path inside *project*."""
    from cleave.config import VIZ_CONFIG_FILENAME

    return project / VIZ_CONFIG_FILENAME


def config_relative_path(path: Path, base: Path) -> str:
    """``path`` relative to ``base`` with forward slashes, for a config file.

    A path outside ``base`` stays absolute so it round-trips through config
    load. Absolute inputs are resolved once per process and remembered: the
    dirty check asks for every preset path on every frame, and resolving
    touches the filesystem. A symlink changed while the editor runs is not
    seen for a path already asked for.
    """
    if path.is_absolute() and base.is_absolute():
        return _cached_relative_path(path, base)
    return _relative_path(path.resolve(), base.resolve())


def config_anchor_path(anchor: Path, preset_root: Path) -> str:
    """``preset:`` text for *anchor*: a ``.milk`` file, or a folder ending in ``/``."""
    rel = config_relative_path(anchor, preset_root)
    if anchor.suffix.lower() == ".milk":
        return rel
    return rel if rel.endswith("/") else f"{rel}/"


def _relative_path(resolved: Path, resolved_base: Path) -> str:
    try:
        return resolved.relative_to(resolved_base).as_posix()
    except ValueError:
        return resolved.as_posix()


@lru_cache(maxsize=256)
def _resolved_base(base: Path) -> Path:
    return base.resolve()


@lru_cache(maxsize=32768)
def _cached_relative_path(path: Path, base: Path) -> str:
    return _relative_path(path.resolve(), _resolved_base(base))
