# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller onedir spec for the Windows freeze (CPU torch).

This is the only Windows freeze: CPU torch, CUDA binaries filtered,
matplotlib excluded. Same entry (cleave.py), EXE name cleave, COLLECT
name cleave (writes dist/cleave/cleave.exe).

Build on Windows (do not cross-compile from WSL). Venv install order is in
docs/dev/releases/windows-freeze.md (freeze requirements, then CPU torch, then analyse
extras). Then::

    pyinstaller packaging/cleave.spec
    python scripts/windows_stage_freeze.py --dist dist/cleave

Weights are not bundled; runtime uses model_cache_dir(). CUDA binaries are
filtered out. matplotlib is excluded (librosa display extra; analyse does
not import it).
"""

from pathlib import Path

from PyInstaller.utils.hooks import collect_all

SPECDIR = Path(SPECPATH).resolve()
REPO = SPECDIR.parent

# Inspected from Demucs 4.1.0, beat_this 1.1.0, librosa 1.0.1, and their
# installed runtime deps (CPU torch extra). Native or data-bearing packages
# plus the lazy-imported analyse stack that Analysis will not see from
# cleave.py (those imports live in function bodies).
COLLECT_PACKAGES = (
    "pygame",
    "imgui_bundle",
    "soxr",
    "torch",
    "torchaudio",
    "torchcodec",
    "demucs",
    "beat_this",
    "librosa",
    "soundfile",
    "numba",
    "scipy",
    "sklearn",
    "julius",
    "lameenc",
    "safetensors",
    "einops",
    "rotary_embedding_torch",
    "joblib",
    "pooch",
)

# pickle/dynamic imports that collect_all can still miss.
EXTRA_HIDDENIMPORTS = (
    "demucs.hf",
    "demucs.hdemucs",
    "demucs.htdemucs",
    "demucs.demucs",
    "demucs.apply",
    "demucs.audio",
    "beat_this.inference",
    "beat_this.model.beat_tracker",
    "beat_this.preprocessing",
    "librosa",
    "librosa.feature",
    "librosa.onset",
    "soundfile",
    "numpy._core._multiarray_umath",
    "numpy._core.multiarray",
    "numpy._core.umath",
    "numpy._core._dtype_ctypes",
)

# Filename / path fragments for NVIDIA CUDA toolkit libs and torch CUDA
# binaries. CPU wheels omit these; filter anyway so stubs do not ship.
# Do not put "torch" here (that would drop the CPU package).
CUDA_BINARY_MARKERS = (
    "cudart",
    "cublas",
    "cudnn",
    "nccl",
    "nvrtc",
    "cusparse",
    "cufft",
    "curand",
    "cusolver",
    "nvjitlink",
    "cupti",
    "cufile",
    "nvtoolsext",
    "torch_cuda",
    "c10_cuda",
    "libtorch_cuda",
)

# Training / display extras. Analyse uses librosa; matplotlib is the
# librosa display extra and is not imported on the extract path.
ANALYSIS_EXCLUDES = (
    "matplotlib",
    "pytorch_lightning",
    "lightning",
    "mir_eval",
    "madmom",
)


# imgui_bundle ships demo packages that need optional deps (PyGLM, cv2) and
# call exit() on import when those are missing, which aborts collect_all.
# Cleave uses imgui, its OpenGL backend, and the bundled assets only.
IMGUI_BUNDLE_SKIP = ("demos_python", "demos_cpp", "demos_assets", "doc")


def _collect_kwargs(name: str) -> dict:
    if name != "imgui_bundle":
        return {}
    skipped = tuple(f"imgui_bundle.{part}" for part in IMGUI_BUNDLE_SKIP)
    return {
        "filter_submodules": lambda mod: not mod.startswith(skipped),
        "exclude_datas": [f"{part}/**" for part in IMGUI_BUNDLE_SKIP],
    }


def _collect_packages(names: tuple[str, ...]):
    datas: list = []
    binaries: list = []
    hidden: list = []
    for name in names:
        pkg_datas, pkg_binaries, pkg_hidden = collect_all(name, **_collect_kwargs(name))
        datas += pkg_datas
        binaries += pkg_binaries
        hidden += list(pkg_hidden)
    return datas, binaries, hidden


def _is_cuda_binary(entry: tuple) -> bool:
    src = str(entry[0]).replace("\\", "/").lower()
    dest = str(entry[1]).replace("\\", "/").lower() if len(entry) > 1 else ""
    name = Path(src).name
    haystack = f"{name} {src} {dest}"
    return any(marker in haystack for marker in CUDA_BINARY_MARKERS)


pkg_datas, pkg_binaries, pkg_hidden = _collect_packages(COLLECT_PACKAGES)
pkg_binaries = [entry for entry in pkg_binaries if not _is_cuda_binary(entry)]

datas = [
    (str(REPO / "assets" / "project-templates"), "assets/project-templates"),
    (str(REPO / "assets" / "fonts"), "assets/fonts"),
    (str(REPO / "assets" / "branding" / "cleave-logo-full.png"), "assets/branding"),
    (str(REPO / "assets" / "branding" / "cleave-logo-square.png"), "assets/branding"),
    (str(REPO / "assets" / "preset-screening" / "preset-screening-audio.flac"), "assets/preset-screening"),
    (str(REPO / "assets" / "preset-screening" / "default-blacklist.txt"), "assets/preset-screening"),
    (str(REPO / "assets" / "preset-screening" / "preset-traits.json"), "assets/preset-screening"),
    (str(REPO / "assets" / "preset-screening" / "cleave-favourites.json"), "assets/preset-screening"),
    *(
        (str(path), "assets/preset-screening")
        for path in sorted((REPO / "assets" / "preset-screening").glob("default-*.json"))
    ),
    (str(REPO / "assets" / "splash"), "assets/splash"),
]
datas += pkg_datas

a = Analysis(
    [str(REPO / "cleave.py")],
    pathex=[str(REPO)],
    binaries=pkg_binaries,
    datas=datas,
    hiddenimports=list(dict.fromkeys([*pkg_hidden, *EXTRA_HIDDENIMPORTS])),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=list(ANALYSIS_EXCLUDES),
    noarchive=False,
    optimize=0,
)

a.binaries = [entry for entry in a.binaries if not _is_cuda_binary(entry)]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="cleave",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    icon=str(SPECDIR / "windows" / "cleave.ico"),
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="cleave",
)
