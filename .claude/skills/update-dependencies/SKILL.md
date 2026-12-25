---
name: update-dependencies
description: >-
  Walk the user through updating Cleave's dependencies to latest: the Python
  version, Python pins, PyTorch and the CUDA extra wheels, the Windows FFmpeg sidecar,
  GitHub Actions versions, the local Linux/WSL env and native libs, the
  Windows libprojectM DLL rebuild, and CI verification. Explains the whole
  process first, then goes one step at a time, doing the in-repo edits and
  handing the user exact commands for the local and Windows steps. Use when
  asked to update, upgrade, or refresh dependencies, pins, projectM,
  FFmpeg, or torch.
---

# Update dependencies

Guided, interactive run of [docs/dev/releases/dependency-updates.md](../../../docs/dev/releases/dependency-updates.md). That doc is the procedure and the list of files; this skill is how to walk the user through it. Read the doc in full before starting. Do not copy its file lists into replies from memory; re-read the relevant section at each step.

## Hard stops

- One step at a time. After each step, report what changed and wait for the user before starting the next.
- Show proposed versions and get approval before editing any pin.
- Do not `git commit`, `git push`, run the freeze workflow, or create a release unless the user asks. Offer a commit at the end.
- Do not launch the editor. Steps that need the editor, a GPU, Windows, or the user's own machine are the user's: give exact commands and wait for their result.
- Do not `pip install` into the agent env except the env refresh in step 5, and only after the user approves it.
- Never put the user's name, email, or project details in requests to PyPI, PyTorch, GitHub, or any other service.
- Work on the pre-release branch. If HEAD is `main`, stop and ask which branch to create.

## 0. Explain, then agree the plan

Before touching anything, give the user a short overview of the whole process in plain language:

1. What gets updated: the Python version, Python packages, PyTorch (CPU and CUDA), the CUDA download wheels, FFmpeg for Windows, GitHub Actions, libprojectM on Linux and Windows.
2. Who does what: the agent edits files in the repo and looks up versions and hashes. The user refreshes their Linux/WSL env, rebuilds native libraries, builds the Windows DLLs on a Windows machine, runs the CI freeze, and checks the result on a GPU.
3. The goal: latest everything, Python included. Only an upstream gap justifies holding something back, never something we control. The constraints from the doc (one Python version everywhere, matched torch set, numpy/numba, major jumps with API breaks).
4. Roughly how long: the repo edits are quick; the Windows DLL build and the CI freeze (up to about three hours) are the slow parts.

Then copy this checklist into the reply, ask whether any step should be skipped, and wait:

```
Dependency update:
- [ ] 1. Python version and pins (every copy)
- [ ] 2. CUDA extra wheels
- [ ] 3. FFmpeg Windows sidecar
- [ ] 4. GitHub Actions versions
- [ ] 5. Local Linux / WSL env + native libs   (user)
- [ ] 6. Windows libprojectM DLLs              (user, then agent docs edits)
- [ ] 7. projectM minimum version (only if raised)
- [ ] 7a. Measure preset traits again (only if projectM changed)
- [ ] 8. Tests, freeze dispatch, GPU check     (agent tests, user CI + GPU)
- [ ] 9. Changelog bullet
```

Re-post the checklist with ticks at the start of each step, so the user always sees where they are.

## 1. Python version and pins (agent)

1. Read every file in the doc's section 1 tables plus the three hand-typed analyse lines.
2. Look up the latest release of each pinned package (PyPI JSON API, `https://pypi.org/pypi/<name>/json`; torch family from the PyTorch CPU and CUDA indexes). For each, record which CPython versions its latest release ships `win_amd64` and `manylinux` `x86_64` wheels for (a pure `py3-none-any` wheel covers all versions within `requires_python`). For numpy, check what the latest numba supports.
3. Pick the target Python by the doc's "Python version" rule: the newest CPython every latest release covers. If none covers all, propose the one that holds back the fewest and name each blocker with the newest Python it supports. Never keep the current Python just because it is current.
4. Pick the CUDA build: the newest PyTorch CUDA index with the matched torch set for the target Python on `win_amd64`. Moving it raises the NVIDIA driver minimum for users, so state the old and new driver minimum and get explicit approval (doc section 1, last paragraph).
5. Show one table: package, current pin, latest, proposed pin, and a reason when proposed is not latest. The only acceptable reasons are upstream gaps (no wheel for the target Python, numba's numpy cap, torch set not published together). Show the Python and CUDA choices above the table. Call out any major-version jump; for one with API breaks, read the upstream changelog, grep Cleave's use of the package, and say what code will need to change.
6. After approval, edit every copy in one pass: the Python version files (if it moved), the pin files, and the analyse lines. Then grep only the files the doc names to confirm no old version string of a changed package or Python remains.
7. Code changes forced by the upgrades (API breaks) happen in step 5 against the refreshed env, not here.

## 2. CUDA extra wheels (agent)

Skip if torch, torchaudio, torchcodec, the CUDA build, and the Python version did not change.

1. From the PyTorch CUDA index page, read the `win_amd64` wheel filenames for the freeze CPython. If a wheel is `py3-none` rather than `cpXY-cpXY`, change the filename logic in `cuda_extra.py` to match. The SHA-256 is in each link's `#sha256=` fragment. Get each size from the `Content-Length` of a HEAD request. Do not download the wheels.
2. Edit `CUDA_WHEELS` and `CUDA_EXTRA_KEY` in [cleave/cuda_extra.py](../../../cleave/cuda_extra.py), then the wheel list and totals (bytes and MiB) in [docs/dev/releases/windows-freeze.md](../../../docs/dev/releases/windows-freeze.md).
3. If the agent cannot reach the index or the fragment has no hash, give the user the commands to fetch them and wait.
4. Tell the user step 2 of section 2 means existing CUDA installs will re-download.

## 3. FFmpeg Windows sidecar (agent)

1. Find the latest GyanD/codexffmpeg GitHub release and its essentials zip asset. Show current and new versions.
2. Get the SHA-256: use the published checksum if the release has one; otherwise download the zip into its own new, empty directory in the scratchpad and hash it there. Do not extract or run anything from it.
3. Edit `FFMPEG_URL` and `FFMPEG_SHA256` in [scripts/windows_stage_freeze.py](../../../scripts/windows_stage_freeze.py) and the pinned-build line in [docs/dev/releases/windows-freeze.md](../../../docs/dev/releases/windows-freeze.md).
4. Remind the user to delete `.cache/ffmpeg-windows.zip` on any machine that freezes locally.

## 4. GitHub Actions versions (agent)

List every `uses:` in [.github/workflows/](../../../.github/workflows/) with its current and latest major version, get approval, then edit. Flag any action whose new major changes inputs the workflows use.

## 5. Local Linux / WSL (user)

Hand the user the commands from the doc's section 5, one fenced `bash` block per command. If the Python version moved, the env rebuild comes first and is theirs (the agent never creates or removes envs). Ask whether this box has CUDA to choose the torch file. Offer to run the pip refresh in the agent env (`/home/fernpa/anaconda3/envs/cleave/bin/pip`) if they approve; the wsl-builds rebuild is theirs.

Wait for them to report back, then:

1. Ask for the output of `pkg-config --modversion projectM-4` (from a new shell) and confirm it is the new version. If not, walk through the `PROJECTM_LIB` / pkg-config / system path order to find the stale copy.
2. Check that libprojectM carries its own C++ runtime: `ldd ~/.local/lib/libprojectM-4.so ~/.local/lib/libprojectM-4-playlist.so | grep libstdc++` must print nothing. The conda env ships its own, usually newer, `libstdc++`, and Python loads it first; a libprojectM linked to the system copy then runs on the wrong runtime and crashes with `munmap_chunk(): invalid pointer` inside `projectm_load_preset_file` (the texture scan, `TextureManager::ScanTextures`) whenever a preset asks for a texture that is not loaded yet. The wsl-builds `libprojectm` recipe bundles the runtime by default (`LIBPROJECTM_STATIC_RUNTIME=1`); if `ldd` lists `libstdc++`, the user built with `LIBPROJECTM_STATIC_RUNTIME=0` or by hand, and should rebuild with `-DCMAKE_SHARED_LINKER_FLAGS="-static-libstdc++ -static-libgcc -Wl,--exclude-libs,ALL"`. Linux / WSL only; the Windows DLLs are unaffected.
3. Run the full test suite yourself and report failures with output. Fix failures caused by the upgrades (API changes, deprecations) as part of this step, one at a time, explaining each.
4. Ask the user to do the manual editor check from section 5 (play with layers, short render, split a new file) and report anything odd. After an imgui-bundle jump, also ask them to open every menu, the inspector, and a modal, since unit tests do not draw the UI.

## 6. Windows libprojectM DLLs (user, then agent)

1. Ask whether their Windows machine has built the DLLs before. If not, or they are unsure, walk them through the doc's "Windows host setup (one time)" section first (build tools, vcpkg), one block at a time, and wait for each to finish. Skip the "Local freeze" part unless they want to freeze locally.
2. Tell the user which libprojectM source to build (doc: "libprojectM source"): the newest release if it meets Cleave's minimum, otherwise `master` at the same commit as the WSL build. Update the committed overlay port in `packaging/windows/vcpkg-overlay/projectm/` to it (`REF`, `SHA512` of the GitHub archive, `version`; compare with upstream `ports/projectm` and drop patches that no longer apply). Check upstream `ports/projectm` for how the playlist library is built (doc: "Playlist library") and give the exact install command with `--overlay-ports`. Compare with the recipe recorded in `NOTICE.txt`.
3. Give the Windows steps from the doc's section 6 as a numbered list, with commands for a Developer PowerShell for VS 2022, including the version check and the copy over `\\wsl.localhost\` (the distro name is `$WSL_DISTRO_NAME` in the agent shell). Ask them to paste the version the DLL reports and any build errors, then wait. `dumpbin` is optional: `objdump -p` from WSL on the copied DLLs gives the same import list.
4. When they have copied the DLLs into `packaging/windows/`, confirm with `git status` that both changed, and list their imports with `objdump -p <dll> | grep "DLL Name"`.
5. Edit `NOTICE.txt` (version, source commit, and the exact install command in Build recipe) and the version table and dependents list in [packaging/windows/README.md](../../../packaging/windows/README.md). If the import list has a new non-system DLL, make sure it is in `packaging/windows/` and named in the README.

## 7. projectM minimum version (agent, only if needed)

Compare the upstream changelog between the old and new projectM versions against [docs/dev/projectm-api-coverage.md](../../../docs/dev/projectm-api-coverage.md) and `_REQUIRED_SYMBOLS` in [cleave/projectm.py](../../../cleave/projectm.py). Report removed or changed functions Cleave uses, and any new ones worth knowing about. Only raise the minimum if the user wants to use a new API; then follow the doc's section 7 list.

## 7a. Measure preset traits again (agent, only if projectM changed)

Generate's **frame fill** reads [assets/preset-screening/preset-traits.json](../../../assets/preset-screening/preset-traits.json): how each preset in the four packs looks, measured with the projectM version of the day. A new projectM can render presets differently.

1. Tell the user this takes hours with the machine otherwise idle, and that nothing else heavy should run meanwhile. First check whether it is needed: measure the favourites (minutes) and compare their `fill` with the shipped file.

   ```bash
   cd /home/fernpa/cleave && GALLIUM_DRIVER=d3d12 /home/fernpa/anaconda3/envs/cleave/bin/python scripts/measure_preset_traits.py --favourites --out tmp/preset-traits/check.jsonl
   ```

   Some presets are random, so two runs never match exactly. Two runs on the same projectM had a correlation of 0.97, with 92% of the favourites in the same band and 28% more than 0.05 apart. If the check does about as well, skip the full run.
2. For the full run, use a results file that does not exist yet, or everything already in it is skipped. If the run stops, the same command carries on from there.

   ```bash
   cd /home/fernpa/cleave && GALLIUM_DRIVER=d3d12 /home/fernpa/anaconda3/envs/cleave/bin/python scripts/measure_preset_traits.py --out tmp/preset-traits/traits-<projectM version>.jsonl --jobs 5 --ship
   ```

   `--ship` writes the shipped file at the end. Do not raise `--jobs` past 5: more saves little time and can change the numbers.
3. Report how many presets failed and how many moved between the bands in [cleave/preset_traits.py](../../../cleave/preset_traits.py).

## 8. Verify in CI (user)

1. Run the full test suite once more and report the result.
2. Ask the user whether to commit now (suggest a message). The freeze workflow needs the changes pushed.
3. Give the user the command to dispatch the freeze on their branch:

   ```bash
   gh workflow run windows-freeze.yml --ref <branch>
   ```

   Offer to watch it with `gh run watch` if they want; otherwise wait for them to report.
4. Ask them to check play and render from the dispatch zip or installer on a Windows GPU machine, and the CUDA download on an NVIDIA machine if the wheels changed (doc section 8).

## 9. Changelog and wrap-up (agent)

1. Add one `### Changed` bullet under `## [Unreleased]` in [CHANGELOG.md](../../../CHANGELOG.md) naming the user-visible upgrades (libprojectM, FFmpeg, PyTorch, CUDA build). Skip it if only invisible Python pins moved.
2. If anything in the procedure turned out wrong or missing, update [docs/dev/releases/dependency-updates.md](../../../docs/dev/releases/dependency-updates.md) so next time is accurate.
3. Final reply: the ticked checklist, a table of old and new versions, files changed, anything skipped or still pending on the user's side, and a suggested commit message. Run `scripts/version_badge.py` before any commit the user asks for.
