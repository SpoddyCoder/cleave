# Releases

How Cleave cuts a versioned GitHub Release, and the rules every release (and every new platform) follows. Freeze mechanics: [windows-freeze.md](windows-freeze.md). Dependency refresh before a cut: [dependency-updates.md](dependency-updates.md). History of how the release pipeline was built: [plans-completed/structured-releases.md](../plans-completed/structured-releases.md).

Each tag attaches a Windows zip and setup exe (CPU stem split plus play and render) and the source archives. Linux and macOS binaries and Windows code signing are in [roadmap.md](../roadmap.md).

---

## Versioning and changelog

- **Versioning.** Semver. While pre-1.0, versions are `0.x`; breaking changes are allowed on minor bumps until 1.0. Single source of truth: `cleave.__version__` in [cleave/__init__.py](../../../cleave/__init__.py). It names the version the branch is heading for: `X.Y.Z.dev0` on a pre-release branch, `X.Y.Z` on the cut commit and `main`. Tags are `vX.Y.Z` and must match a release `__version__`.
- **Dev builds.** Every build on a pre-release branch is a dev build of the target version. [cleave/build_version.py](../../../cleave/build_version.py) shows it as `v0.5.0-dev.404 (9b1f65f6)`: the target, the number of commits since the last release tag, and the commit (`-dirty` when frozen from uncommitted changes). A clean checkout of the release tag shows `v0.5.0`. There are no alpha, beta, or release-candidate builds: a dev build is frozen and checked on Windows, then the release is cut. Freeze artifacts use `0.5.0-dev.404` in their file names, and the installer's numeric file version is `0.5.0.404` (a release is `0.5.0.65535`, so it sorts above every dev build of the same version). [pyproject.toml](../../../pyproject.toml) reads the same attr; this is metadata only, not a pip install.
- **Changelog.** [CHANGELOG.md](../../../CHANGELOG.md) in Keep a Changelog format (`## [Unreleased]`, then `## [X.Y.Z] - YYYY-MM-DD` with Added / Changed / Fixed / Removed). CHANGELOG.md keeps every change. Each dated section opens with a summary sentence and five to eight highlight bullets above its first group, and that summary, plus a link to the full section, is the GitHub Release body (`scripts/changelog_section.py --release-notes`, [scripts/changelog_section.py](../../../scripts/changelog_section.py)). The in-app update dialog shows the summary sentence as its one-line description of the release, so keep it within 140 characters.

## Branches

`main` holds releases only. Every commit on `main` is a tagged release (`vX.Y.Z`, patch cuts included). Work before a release lives on a pre-release branch named after its target (for example `0.5.0`), which merges into `main` when the release is cut. The next cycle starts a new pre-release branch from `main` after the tag, never from the old branch: dev builds count commits from the last release tag `git describe` can reach, and a branch cut before the tag keeps counting from the release before it. Its first commit sets `__version__` to the next target, such as `0.6.0.dev0`. The cut-release skill offers to do this once the release is pushed.

The README version badge follows the same split: the release (`v0.5.0`) on `main` and on the cut commit, and the dev build (`v0.5.0-dev.13`) on a pre-release branch, matching Help > About Cleave without the commit hash. [scripts/version_badge.py](../../../scripts/version_badge.py) rewrites it for every commit; enable the hook once per clone with `git config core.hooksPath scripts/git-hooks`. It also refuses a commit whose version does not fit its branch: a dev version on `main`, an already-tagged version on a pre-release branch (the new branch was never bumped), or a dev target that is not newer than the last release.

## Release procedure

1. On the pre-release branch, move [CHANGELOG.md](../../../CHANGELOG.md) `[Unreleased]` notes into a new `## [X.Y.Z] - YYYY-MM-DD` section, and write its summary sentence and highlights above the first group. Leave `## [Unreleased]` in place (empty until the next cycle). Update the compare links at the bottom.
2. Set `__version__` in [cleave/__init__.py](../../../cleave/__init__.py) to `X.Y.Z` (drop the `.dev0` suffix).
3. Commit those changes on the pre-release branch. The badge script sees a release version and writes the release badge.
4. Merge the pre-release branch into `main`, then `git tag vX.Y.Z` on that `main` commit and push `main` and the tag.
5. CI ([.github/workflows/release.yml](../../../.github/workflows/release.yml)): unit tests via [tests.yml](../../../.github/workflows/tests.yml), then `publish` checks that the tag matches `cleave.__version__`, builds the release notes from the changelog section's summary, and creates the GitHub Release (source zip and tarball attach automatically). Then `freeze` calls [windows-freeze.yml](../../../.github/workflows/windows-freeze.yml) with `release_tag` set to the tag and uploads `cleave-<version>-windows-x64.zip` and `cleave-<version>-windows-x64-setup.exe` onto that Release. If freeze fails, the source Release still exists and the freeze can be retried.
6. Spot-check on a Windows box with a GPU: run the setup exe, launch Cleave from the Start Menu, confirm Help > About Cleave shows `vX.Y.Z`, open a song and let the stem split finish, then play and render a few seconds. Unzip the zip and confirm it launches too. CI green does not prove compositing.

7. Start the next pre-release branch from `main`: `git checkout -b A.B.C main`, set `__version__` to `A.B.C.dev0`, and commit.

Before step 1, freeze a dev build with the Windows freeze workflow (Actions > Windows freeze > Run workflow on the pre-release branch) and check it the same way as step 6. The cut changes only the changelog, version, and docs, so the release build matches what was checked.

Prepare the tree with [.claude/skills/cut-release/SKILL.md](../../../.claude/skills/cut-release/SKILL.md) (changelog, version, docs, then the next branch). Do not commit or tag unless asked.

---

## Rules for every release

- **User data vs install.** Frozen or zip installs must not write projects, presets, or configs into the app folder. Linux data is XDG (`~/.local/share/cleave/`, config in `~/.config/cleave/`). Windows data mirrors that tree under `Documents\Cleave\`; only the global settings file lives in `%APPDATA%\Cleave\`. See [cleave/paths.py](../../../cleave/paths.py).
- **Editor first.** The frozen editor is the product (Start Menu, desktop, drop a file). CLI stays for checkout, scripts, and CI. New user-facing work needs an in-window path ([AGENTS.md](../../../AGENTS.md)).
- **One product per OS.** Play and offline render need pygame, OpenGL, libprojectM, and FFmpeg. Stem split needs Demucs and PyTorch. Every binary ships CPU stem split; Cleave does not ship without it. On Windows, the CUDA build of PyTorch is an optional download in the Welcome to Cleave step (File > Download packages), fetched from download.pytorch.org into local app data ([cleave/cuda_extra.py](../../../cleave/cuda_extra.py)). Play and render GPU use is OpenGL, unrelated to CUDA.
- **Native deps.** libprojectM 4.2+ (core and playlist) and FFmpeg are not Python packages. Every binary OS needs a build or sidecar story. Frozen builds search beside the executable, then `PROJECTM_LIB` / `PROJECTM_PLAYLIST_LIB`. Linux checkout uses env, pkg-config, then system `.so` paths.
- **Build where you ship.** Produce Windows artifacts on Windows, macOS on macOS, Linux on Linux. Do not cross-compile the GUI stack from WSL.
- **Licenses.** Bundling FFmpeg, libprojectM, pygame/SDL, and preset packs means shipping their licenses and attribution, not only Cleave's [LICENSE](../../../LICENSE).
- **GPU in CI.** GitHub-hosted runners cannot validate live compositing. Automate freeze and unit tests; keep the manual spot-check above per OS.
- **CI cost.** Standard GitHub-hosted runners (`windows-latest`, `ubuntu-latest`, `macos-latest`) are free on a public repository. Do not use larger runners (extra CPU, RAM, GPU, or static IPs); those are billed even on public repos.
- **Artifact storage.** Ship binaries as Release assets, not long-lived Actions artifacts; attach with `gh release upload` in the freeze job. If a workflow artifact is needed between jobs, give it a short retention. Do not upload intermediate freeze trees. Cache pip and vcpkg keys only, not FFmpeg zips, CUDA wheels, or onedir output. Do not host CUDA wheels as Release assets.
- **Preset packs.** Milkdrop presets and textures are large and separately licensed. The editor offers starter packs in the Welcome to Cleave step and from Presets > Download preset packs. Do not put preset packs in the installer, the zip, or workflow artifacts.
