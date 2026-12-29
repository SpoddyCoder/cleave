<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/branding/cleave-logo-full-dark.png">
    <img src="assets/branding/cleave-logo-full.png" alt="Cleave" width="315">
  </picture>
</p>

# Cleave - stem-driven music visualizer and video editor

[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux-lightgrey)](#download--install) [![License](https://img.shields.io/badge/license-Apache%202.0%20%2B%20Commons%20Clause-blue)](LICENSE) [![Powered by projectM](https://img.shields.io/badge/powered%20by-projectM-purple)](https://github.com/projectM-visualizer/projectm)<br>
[![Version](https://img.shields.io/badge/version-v0.6.0--dev.163-orange)](https://github.com/SpoddyCoder/cleave/compare/v0.5.0...0.6.0) [![Tests](https://github.com/SpoddyCoder/cleave/actions/workflows/tests.yml/badge.svg)](https://github.com/SpoddyCoder/cleave/actions/workflows/tests.yml) [![Release build](https://img.shields.io/github/actions/workflow/status/SpoddyCoder/cleave/release.yml?event=push&label=release%20build)](https://github.com/SpoddyCoder/cleave/actions/workflows/release.yml)

Layer together drums, bass, vocals, guitars - each driving a Milkdrop preset to create your own unique visual masterpieces.

The visual editor lets you browse and tune presets in real time - automate preset switching, layer in effects, post processing and more. Render the final output in high definition using FFmpeg.

Built on [projectM](https://github.com/projectM-visualizer/projectM) amongst [others](#attribution).

Made with the help of AI - [a few words on that](#about-ai-slop).

## Download & Install

**Windows** - Grab the latest release from the [releases page](https://github.com/SpoddyCoder/cleave/releases). See [Windows Install Details](#windows-install-details) below for more info.

**Linux** - no standalone package yet. See [Linux Setup](#linux-setup) for how to install from source.

Cleave is in active development. It is very usable, but may not maintain backward compatibility until v1.0.0.

## Getting Started

1. **Open a song.** Launch Cleave and pick a music file to separate, Cleave will separate the stems and launch the editor.
2. **Grab the downloads.** On first launch, Cleave prompts to download additional components and the Milkdrop presets it needs to operate.
  a. Demucs to split audio into stems
  b. Beath This! for automatic beat and bar detection
  c. [Attribution](#attribution)
5. **Set up latency.** The first time the editor opens, Cleave offers to measure your audio latency and calibrate your tap timing, so the visuals and your taps land in time with the music.
6. **Press `H`.** The help column describes whatever is highlighted, anywhere in the editor, dialogs included.

A layer can fill the frame or be a placed layer, in a box anywhere on it, such as an equalizer in a corner over a broader visual. Drag the box on the preview to move or resize it.

Each layer follows its stem until you give it clips of its own on the timeline. It comes in only while the stem is playing, so a vocal layer waits for the singer, with a wipe in split or a fade in stack, on the bar or whenever the stem starts and stops. Edit one of those clips and they become the layer's own. The **Follow stem** button on the layer's timeline row switches between the two.

The [User Guide](docs/user-guide/README.md) covers the rest: layers, the layout and mixer, presets, preset curation, the timeline, credits cards and text, post-processing, and rendering.

## CLI

The editor is the main way to use Cleave. The command line is for scripts, automation, and a few extras.

```bash
./cleave.py --help
```

Available commands:

* `play` - open a song in the editor. Accepts a source audio file or project slug/path. Omit the target to browse from the editor window. `--stems 4` or `--stems 6` picks the stem count without asking. For testing, `--simulated-screen 2560x1440` opens the editor as though the screen were that size, and `--fresh-install` resets Cleave's settings to a new install's first (backed up to the `backups` folder), the same as Settings > Dev Tools > simulated screen and Reset to fresh install.
* `separate` - run stem separation without opening the editor. Add `--stems 6` for guitar and piano stems (a different count splits an existing project again), or `--force` to split again.
* `render` - render a project to video. Accepts a project slug or path.
* `backup` - archive a project directory to a `.cleave-tar.gz` file, the same as Project > Back up in the editor. With `--presets`, it saves your preset curation (favourites and their tags, blacklist, and screening results) to a `.json` file instead, the same as Presets > Back up preset curation in the editor. It goes in the `backups` folder unless you name a file or folder.
* `screen-presets` - screen presets for ones that fail to load, have broken code, are too dark, wash out to white, or stay faded, and blacklist them, the same as Presets > Screening > Screen presets. With no test named it runs the recommended ones: every test but `--missing-textures` and `--compile-errors`, whose finds mostly still look fine. `--load-errors`, `--shader-errors` (a broken warp or composite shader), `--missing-textures` (a texture not in your texture folders), `--compile-errors`, `--too-dark`, `--whiteout`, or `--faded` runs only those tests. `--folder PATH` screens one folder, `--estimate` only says how long it would take, `--dry-run` reports without blacklisting, `--rescreen` screens presets that were screened before, and `--jobs N` sets how many presets are screened at once. Close the editor first; it needs a display.
* `reset-blacklists` - take presets off the blacklist, the same as Presets > Library > Reset blacklists. `--manual` resets the presets you blacklisted, `--load-errors`, `--compile-errors`, `--shader-errors`, `--missing-textures`, `--too-dark`, `--whiteout`, and `--faded` the ones each screening test found (and forget those results), and `--exemptions` the presets screening was told to skip; with none of these it resets every list. Your preset curation is saved to the `backups` folder first. `--dry-run` reports without changing anything. Close the editor first.
* `reset-favourites` - clear your favourite presets, the same as Presets > Library > Reset favourites. `--tag NAME` (repeat for more) resets only that tag, `--untagged` your own favourites with no tag, `--cleave` the ones you imported from Cleave, and `--shared` also clears presets that are in a tag or list you are keeping; with no `--tag`, `--untagged`, or `--cleave` it resets everything. Your preset curation is saved to the `backups` folder first. `--dry-run` reports without changing anything. Close the editor first.
* `restore` - unpack a `.cleave-tar.gz` archive into `projects/<slug>/`, the same as Project > Restore in the editor. Given a preset curation `.json` backup, it merges that into your curation instead, the same as Presets > Restore preset curation; add `--replace` to clear your current curation first. Screening results made with other settings than yours are imported as current, with a warning for each test that differs. Your current curation is saved to the `backups` folder before anything changes.

Moving your preset curation to a fresh install:

```bash
# On the old install
./cleave.py backup --presets
# Copy the file from the backups folder to the new machine, then:
./cleave.py restore ~/cleave-curation-2026-11-28-140512.json
```

Close the editor before restoring or screening presets from the command line; it reads curation when it starts.

Use `--help` on any command for more options.

---

## Windows Install Details

The installer (`cleave-<version>-windows-x64-setup.exe`) defaults to `Program Files\Cleave`. Uninstall removes only the program folder; it does not delete your data or settings. The zip (`cleave-<version>-windows-x64.zip`) is the same thing without an installer - unpack and run from that folder.

Once a day when it opens, Cleave checks GitHub for a newer release and shows **Update available** in the menu bar when one is out; click it for the release page, where the new installer is. **Help > Check for updates** checks at any time, and **Settings > General > check for updates at launch** turns off the daily check.

The installer's last page has a **Launch Cleave** box, ticked by default, that opens the editor when you click Finish. After that, launch from the Start Menu or double-click `cleave.exe` to open the editor. You can also drop a music file (wav, mp3, flac, m4a, aac, ogg, aiff, or aif) onto `cleave.exe`, or run from the command line:

```
cleave.exe play
cleave.exe play <audio>
cleave.exe play <project>
cleave.exe render <project>
```

The build is unsigned. If SmartScreen warns on the setup exe or the zip, choose "Run anyway".

### Faset Stem Separation Using CUDA (NVIDIA GPU)

If you have an NVIDIA card (with driver 595 or newer), Cleave offers a CUDA Toolkit download from PyTorch (about 2 GB) for much faster stem splitting.

---

## Linux Setup

Developed on WSL2, but should work on any Linux with a display.

### Requirements

* Python 3.14+
* FFmpeg
* libprojectM 4.2+ (needs `_opengl_render_frame_fbo` and `_set_frame_time`)
* Optional: NVIDIA GPU + CUDA for faster Demucs separation
* WSL2: [wsl-builds](https://github.com/spoddycoder/wsl-builds) simplifies deps...

```bash
./wsl-stacker.sh spoddycoder dev-ai
./wsl-builder.sh media ffmpeg,libprojectm
```

### Python Dependencies

Create a virtual environment:

```bash
# using venv
python3 -m venv cleave
source cleave/bin/activate

# or using conda
conda create -n cleave python=3.14
conda activate cleave
```

Install dependencies:

```bash
# CUDA 13.2 (Linux + NVIDIA GPU)
pip install -r requirements-torch-cu132.txt
# or CPU-only
pip install -r requirements-torch-cpu.txt
# rest of deps
pip install -r requirements.txt
# for development and tests
pip install -r requirements-dev.txt
```

### WSL2 Troubleshooting

If you experience audio glitches, try disabling `systemd-timesyncd`.
[microsoft/wslg#1257](https://github.com/microsoft/wslg/issues/1257).

If the editor feels sluggish and CPU-bound, check that Mesa is using the GPU (not software `llvmpipe`):

```bash
glxinfo | grep "OpenGL renderer"
# bad:  llvmpipe
# good: D3D12

# if you see llvmpipe, force Mesa's D3D12 driver:
export GALLIUM_DRIVER=d3d12
```
[microsoft/wslg#1332](https://github.com/microsoft/wslg/issues/1332)

---

## Project & Data Locations

Cleave creates a project directory for each song, storing stems, configs and renders together.

**Windows**: `Documents\Cleave\` (projects, presets, textures, themes, backups). Settings: `%APPDATA%\Cleave\config.yaml`.

**Linux**: `~/.local/share/cleave/` (projects, presets, textures, themes, backups). Settings: `~/.config/cleave/config.yaml`.

Preset curation (favourites and their tags, blacklist) and preset screening results live in `cleave.db` in the same folder. Presets > Back up preset curation, or `backup --presets`, saves both to `backups/` so they can move to another install.

Override the data root with `CLEAVE_DATA` on any OS.

Presets > Download preset packs fetches [Cleave's own presets](https://github.com/SpoddyCoder/cleave-presets) (47 presets: equalizers, scopes, and decorative borders) and the projectM curated preset packs. Presets > Import Cleave blacklists imports Cleave's screening results for the projectM packs, so you can skip screening them yourself, plus the presets its author blacklisted by hand. Presets > Import Cleave favourites adds the author's favourite presets from those packs to yours. To add other packs, copy or clone them into these folders:

Windows:
```
cd %USERPROFILE%\Documents\Cleave\presets
git clone https://github.com/projectM-visualizer/presets-projectm-classic
```

Linux:
```bash
mkdir -p ~/.local/share/cleave/presets
cd ~/.local/share/cleave/presets
git clone https://github.com/projectM-visualizer/presets-projectm-classic
```

texture packs live here:
```bash
# Windows: cd %USERPROFILE%\Documents\Cleave\textures
# Linux:
mkdir -p ~/.local/share/cleave/textures
cd ~/.local/share/cleave/textures
git clone https://github.com/projectM-visualizer/presets-milkdrop-texture-pack
```

Cleave notices a new pack folder the next time you open a project. If you add/remove presets to a pack that was already there, or while the editor is open, choose Presets > Check for new presets.

A project directory contains:
* `project.yaml` - metadata, song markers, render settings
* `cleave-viz.yaml` - layers, timeline, overlays, post-FX (saved from the editor)
* `signals.json` - the beats, bars, and other audio analysis that drive effects and the timeline
* The original audio file, plus `stems/`, `renders/`, `captures/` (Grab still pictures), and `presets/` (copies of the presets in each layer's preset list)

For the Windows build process see [docs/dev/releases/windows-freeze.md](docs/dev/releases/windows-freeze.md).

---

## License

Cleave is source-available under the [Apache License 2.0](LICENSE) with
[Commons Clause](LICENSE). You may use it freely for any purpose, including
work whose output you sell. Commercial distribution of Cleave itself (selling
the software, or a product whose value comes substantially from Cleave) is
not permitted. Output you create with Cleave is yours. See [LICENSE](LICENSE)
for the full text.

## About AI Slop

Cleave is built with the help of AI coding tools, and I know that will put some people off. I understand why. A lot of the concern about AI is fair: low-effort content flooding the internet, creative work used without consent, the energy and water data centres consume, and real worries about jobs. I share a good deal of it.

I've been a professional software developer for over 20 years, and these tools have become part of how the job is done. Not using them isn't really an option for me, but how I use them is a choice. AI writes code quickly; it doesn't decide what Cleave should be, how it should feel to use, or when something is good enough to ship. That part is still the work.

If you're curious what that looks like, the [commit history](https://github.com/SpoddyCoder/cleave/commits) tells the story: a steady stream of design decisions, rewrites, testing, and fixes. A project like Cleave takes a lot of human time and care, whatever tools help along the way.

## Attribution

* [projectM](https://github.com/projectM-visualizer/projectM) - visualizer engine
* [MilkDrop](https://www.geisswerks.com/milkdrop/) by Ryan Geiss - the original visualizer and its preset format
* [Demucs](https://github.com/facebookresearch/demucs) - audio separation
* [Beat This!](https://github.com/CPJKU/beat_this) - beat and downbeat detection
* [FFmpeg](https://ffmpeg.org) - video encoding
* [pygame-ce](https://pyga.me/) - window, input, overlay UI, and SDL2 audio
* [Dear ImGui](https://github.com/ocornut/imgui) / [imgui-bundle](https://github.com/pthom/imgui_bundle) - editor menus, panels, and dialogs
* [OpenGL](https://www.opengl.org/) / [PyOpenGL](https://pyopengl.sourceforge.io/) - layer compositing and rendering
* [ModernGL](https://moderngl.readthedocs.io/) - GPU post-processing
* [librosa](https://librosa.org/) - audio analysis and feature extraction
* [NumPy](https://numpy.org/) - numerical arrays for audio and effects
* [PyYAML](https://pyyaml.org/) - configuration format
* [soundfile](https://python-soundfile.readthedocs.io/) - WAV I/O
* [soxr](https://github.com/dofuuz/python-soxr) - audio resampling
* [SQLite](https://sqlite.org/) - preset library index and curation state
* [DejaVu Sans Mono](https://dejavu-fonts.github.io/) - interface font
* [Material Icons](https://fonts.google.com/icons) - interface icons
* [Pillow](https://python-pillow.org/) - window icon
* "Angel4" by Phat_shifter (Jelly edit) - bundled splash preset
