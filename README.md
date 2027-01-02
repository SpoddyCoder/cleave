<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/branding/cleave-logo-full-dark.png">
    <img src="assets/branding/cleave-logo-full.png" alt="Cleave" width="315">
  </picture>
</p>

# Cleave - stem-driven music visualizer and video editor

[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux-lightgrey)](#download--install) [![License](https://img.shields.io/badge/license-Apache%202.0%20%2B%20Commons%20Clause-blue)](LICENSE) [![Powered by projectM](https://img.shields.io/badge/powered%20by-projectM-purple)](https://github.com/projectM-visualizer/projectm)<br>
[![Version](https://img.shields.io/badge/version-v0.6.0--dev.255-orange)](https://github.com/SpoddyCoder/cleave/compare/v0.5.0...0.6.0) [![Tests](https://github.com/SpoddyCoder/cleave/actions/workflows/tests.yml/badge.svg)](https://github.com/SpoddyCoder/cleave/actions/workflows/tests.yml) [![Release build](https://img.shields.io/github/actions/workflow/status/SpoddyCoder/cleave/release.yml?event=push&label=release%20build)](https://github.com/SpoddyCoder/cleave/actions/workflows/release.yml)

Layer together drums, bass, vocals, guitars - each driving a Milkdrop preset to create your own unique visual masterpieces.

The visual editor lets you browse and tune presets in real time - automate preset switching, layer in effects, post processing and more. Render the final output in high definition using FFmpeg.

Built on [projectM](https://github.com/projectM-visualizer/projectM) amongst [others](#attribution).

Made with the help of AI - [a few words on that](#about-ai-slop).

## Download & Install

**Windows** - Grab the latest release from the [releases page](https://github.com/SpoddyCoder/cleave/releases). See [Windows Install Details](#windows-install-details) below for more info.

**Linux** - no standalone package yet. See [Linux Setup](#linux-setup) for how to install from source.

Cleave is in active development. It is very usable, but may not maintain backward compatibility until v1.0.0. Projects made before version 0.6 have to be [made again](docs/user-guide/projects.md#projects-from-earlier-versions) from the song.

## Getting Started

1. **Open a song.** Launch Cleave, pick a music file, and choose **Full mix**. You start with one visualizer that follows the whole song, and can split the song into stems whenever you want them.
2. **Grab the downloads.** On first launch, Cleave prompts to download additional components and the Milkdrop presets it needs to operate.
   - Beat This!, for automatic beat and bar detection
   - Demucs, to split audio into stems (optional; Cleave offers it when you first want stems)
   - Milkdrop preset packs, for the visuals
3. **Set up latency.** The first time the editor opens, Cleave offers to measure your audio latency and calibrate your tap timing, so the visuals and your taps land in time with the music.
4. **Press `H`.** The help column describes whatever is highlighted, anywhere in the editor, dialogs included.

Then make the video:

1. **Cut it to the music.** On the timeline, split the visualizer's clip where the song changes and give each clip its own preset. Or mark the verses, choruses, and drops, and have **Generate timeline** arrange it all for you.
2. **Add a second visualizer** for the big moments. Blend the two on the Mixer, put them side by side in a split screen, or drag one into a box on the preview, such as an equalizer in a corner.
3. **Finish it** with titles, credits, or lyrics, and fades, bloom, mirror, and colour over the whole picture.
4. **Render** (Ctrl+R).

[A good first project](docs/user-guide/getting-started.md#a-good-first-project) goes through each step.

When you want more, split the song into 4 or 6 **stems** and give the drums, bass, or vocals a visualizer of their own. Each one comes in only while its stem is playing, so a vocal visualizer waits for the singer, with a wipe in split screen or a fade otherwise. Edit its clips and they become your own. You can also record visualizers in and out by hand as the song plays: arm their rows, press R, and use the number keys. See [Working with stems](docs/user-guide/stems.md).

The [User Guide](docs/user-guide/README.md) covers the rest: layers, presets, preset curation, the timeline, stems, the Mixer and split screen, text, post-processing, and rendering. It also describes [where your projects and data live](docs/user-guide/projects.md#where-your-files-live) and the [command line](docs/user-guide/command-line.md), for scripts and automation.

---

## Windows Install Details

The installer (`cleave-<version>-windows-x64-setup.exe`) defaults to `Program Files\Cleave`. Uninstall removes only the program folder; it does not delete your data or settings. The zip (`cleave-<version>-windows-x64.zip`) is the same thing without an installer - unpack and run from that folder.

Once a day when it opens, Cleave checks GitHub for a newer release and shows **Update available** in the menu bar when one is out; click it for the release page, where the new installer is. **Help > Check for updates** checks at any time, and **Settings > General > check for updates at launch** turns off the daily check.

The installer's last page has a **Launch Cleave** box, ticked by default, that opens the editor when you click Finish. After that, launch from the Start Menu or double-click `cleave.exe` to open the editor. You can also drop a music file (wav, mp3, flac, m4a, aac, ogg, aiff, or aif) onto `cleave.exe`, or use the [command line](docs/user-guide/command-line.md).

The build is unsigned. If SmartScreen warns on the setup exe or the zip, choose "Run anyway". To build it yourself, see [the Windows build process](docs/dev/releases/windows-freeze.md).

### Faster Stem Separation Using CUDA (NVIDIA GPU)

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
