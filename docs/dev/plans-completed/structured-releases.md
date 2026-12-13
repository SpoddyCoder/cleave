# Structured releases

Retired plan: versioned GitHub Releases for Cleave. Current process: [releases.md](../releases.md). Freeze mechanics: [windows-freeze.md](../windows-freeze.md). Finished phase write-ups: [plans-completed/structured-releases-phases-1-3.3.2.md](structured-releases-phases-1-3.3.2.md).

Related: [README.md](../../../README.md), [plans-completed/user-data-and-config-plan.md](user-data-and-config-plan.md), [cleave/paths.py](../../../cleave/paths.py), [cleave/projectm.py](../../../cleave/projectm.py).

---

## Outcome (closed 2026-12-13)

All phases up to 3.3.3 shipped. [`v0.4.0`](https://github.com/SpoddyCoder/cleave/releases/tag/v0.4.0) attaches the Windows zip and setup exe (CPU `separate` plus play/render), plus source. [`v0.2.0`](https://github.com/SpoddyCoder/cleave/releases/tag/v0.2.0) was the first tag with those binaries; [`v0.1.0`](https://github.com/SpoddyCoder/cleave/releases/tag/v0.1.0) is source-only.

Phase 3.3.3 (CUDA extra) is Done: the editor's Welcome to Cleave step offers pinned PyTorch cu132 wheels from download.pytorch.org (driver 595 or newer, off by default, into local app data, no admin rights), and the download was proven on an NVIDIA machine. The installer has no CUDA page.

Parked, not abandoned:

- Phase 4 Linux and macOS binaries: [roadmap.md](../roadmap.md) (Linux AppImage, macOS app).
- Windows code signing and Nuitka: [roadmap.md](../roadmap.md).
- New version available check: [todos.md](../todos.md).
- Dropped: crash/log upload, delta updates, and app stores. The in-app version string shipped as Help > About Cleave; starter preset packs shipped as Presets > Download preset packs.

The release procedure and the rules below now live in [releases.md](../releases.md).

---

## Across all phases

Decide these once, then reuse.

- **Versioning.** Semver. While pre-1.0, versions are `0.x` (`0.1.0`, `0.2.0`, ...); breaking changes are allowed on minor bumps until 1.0. Single source of truth: `cleave.__version__` in [cleave/__init__.py](../../../cleave/__init__.py). Tags are `vX.Y.Z` and must match that string. [pyproject.toml](../../../pyproject.toml) reads the same attr (`[tool.setuptools.dynamic]`); this is metadata only, not a pip install.
- **Changelog.** [CHANGELOG.md](../../../CHANGELOG.md) in Keep a Changelog format (`## [Unreleased]`, then `## [X.Y.Z] - YYYY-MM-DD` with Added / Changed / Fixed / Removed as appropriate). Each GitHub Release body is that version's section, extracted by [scripts/changelog_section.py](../../../scripts/changelog_section.py).
- **User data vs install.** Frozen or zip installs must not write projects, presets, or configs into the app folder. Linux data stays XDG (`~/.local/share/cleave/`, config in `~/.config/cleave/`). Windows data mirrors that tree under `Documents\Cleave\`; only the global settings file lives in `%APPDATA%\Cleave\`. macOS Application Support is Phase 4. See the user-data plan.
- **Editor first.** The frozen Windows editor is the majority product (Start Menu, desktop, drop a file). CLI stays for Linux checkout, scripts, and CI. New user-facing work needs an in-window path; stderr is optional. Stance: [editor-first](../../../AGENTS.md).
- **Editor vs `separate`.** Play and offline render need pygame, OpenGL, libprojectM, and FFmpeg. Stem split needs Demucs and PyTorch (CPU or CUDA; CUDA is optional, for faster Demucs). Play/render GPU is OpenGL, unrelated to CUDA torch. CPU `separate` is in the zip and setup exe; Cleave does not ship without stem split. 3.3.3 added an optional CUDA download in the editor's Welcome to Cleave step when an NVIDIA GPU is detected. Opening a music file (wav, mp3, flac, m4a, aac, ogg, aiff, or aif) in the editor is the ship path; `cleave.exe separate` is the headless/CI path. New projects store a PCM WAV mix.
- **Native deps.** libprojectM 4.2+ (core + playlist) and FFmpeg are not Python packages. Every binary OS needs a build or sidecar story. Frozen/Windows ctypes search is beside the exe, then `PROJECTM_LIB` / `PROJECTM_PLAYLIST_LIB`. Linux checkout still uses env, pkg-config, then system `.so` paths.
- **Build where you ship.** Produce Windows artifacts on Windows, macOS on macOS, Linux on Linux. Do not cross-compile the GUI stack from WSL.
- **Licenses.** Bundling FFmpeg, libprojectM, pygame/SDL, and preset packs means shipping their licenses and attribution, not only Cleave's [LICENSE](../../../LICENSE).
- **GPU in CI.** GitHub-hosted runners cannot validate live compositing. Automate freeze and unit tests; keep a short manual GPU checklist per OS.
- **CI cost (public repo).** Standard GitHub-hosted runners are free and unlimited on a public repository, including `windows-latest`, `ubuntu-latest`, and `macos-latest`. Do not use larger runners (extra CPU, RAM, GPU, or static IPs); those are billed even on public repos. Windows and macOS minute multipliers apply only when minutes are billed (private repos). Keep freeze jobs on the standard labels.
- **Artifact storage.** Actions minutes for a freeze job are free; workflow artifact and cache storage are not unlimited. Ship the binary as a GitHub Release asset, not as a long-lived Actions artifact. Prefer attaching with `gh release upload` in the freeze job. If a workflow artifact is needed for a later job, give it a short retention and delete it once the Release upload succeeds. Do not upload intermediate freeze trees. Actions cache is a separate 10 GB per-repository allowance: cache pip/vcpkg keys, not FFmpeg zips, CUDA torch wheels, or onedir output. Do not host CUDA torch wheels as Release assets; the installer fetches pinned wheels from download.pytorch.org.
- **Preset packs.** Milkdrop presets and textures are large and separately licensed. The editor's Welcome to Cleave step offers to download starter packs on launch when the presets directory is empty. Do not put preset packs in the installer, the zip, or workflow artifacts.

---

## Branches

`main` holds releases only. Every commit on `main` is a tagged release (`vX.Y.Z`, patch cuts included). Work before a release lives on a pre-release branch (for example `ui-refactor`), which merges into `main` when the release is cut. The next cycle starts a new pre-release branch from `main`.

The README version badge follows the same split: the release (`v0.3.0`) on `main` and on the cut commit, and the dev build (`v0.3.0-13 (dev build)`) on a pre-release branch, matching Help > About Cleave without the commit hash. [scripts/version_badge.py](../../../scripts/version_badge.py) rewrites it for every commit; enable the hook once per clone with `git config core.hooksPath scripts/git-hooks`.

## Release procedure

1. On the pre-release branch, move [CHANGELOG.md](../../../CHANGELOG.md) `[Unreleased]` notes into a new `## [X.Y.Z] - YYYY-MM-DD` section. Leave `## [Unreleased]` in place (empty until the next cycle). Update the compare links at the bottom.
2. Set `__version__` in [cleave/__init__.py](../../../cleave/__init__.py) to `X.Y.Z`.
3. Commit those changes on the pre-release branch. The badge script sees that `vX.Y.Z` is not tagged yet and writes the release badge.
4. Merge the pre-release branch into `main`, then `git tag vX.Y.Z` on that `main` commit and push `main` and the tag.
5. CI ([.github/workflows/release.yml](../../../.github/workflows/release.yml)): unit tests via [tests.yml](../../../.github/workflows/tests.yml), then `publish` checks that the tag matches `cleave.__version__`, extracts the changelog section, and creates the GitHub Release (source zip/tarball attach automatically). Then `freeze` calls [windows-freeze.yml](../../../.github/workflows/windows-freeze.yml) with `release_tag` set to the tag and uploads `cleave-<version>-windows-x64.zip` and `cleave-<version>-windows-x64-setup.exe` onto that Release. If freeze fails, the source Release still exists and can be retried.
6. Spot-check the archive: unpack, install requirements, run `cleave --version`, confirm presets still come from the README steps.

Prepare the tree with [.claude/skills/cut-release/SKILL.md](../../../.claude/skills/cut-release/SKILL.md) (changelog, version, docs). Do not commit or tag unless asked.
