[User guide](README.md)

# Settings and updates

## The Settings menu

The **Settings** menu holds preferences that apply to every project. The settings saved with one song are on [Project settings](projects.md#project-settings).

### General

| Setting | What it does |
| --- | --- |
| high precision rendering | Draws at 16 bits per colour channel on a graphics card that can. See [Rendering precision](preview-and-render.md#rendering-precision). |
| show FPS | Shows how smoothly the preview is running. See [Preview quality](preview-and-render.md#preview-quality). |
| animated splash | Plays a preset behind the [splash](getting-started.md#the-splash-screen) and the screens before the editor opens. |
| splash preset | Whether that preset is a random one from your packs or the one that comes with Cleave. |
| check for updates at launch | Whether Cleave looks for a newer release when it opens. See [Updating Cleave](#updating-cleave). |

### UI

| Setting | What it does |
| --- | --- |
| UI scale | The size of the text and controls, from 80% to 200%. Changing it puts the navigator and inspector column and the help column back at their width for that scale, which is wider above 100%. |
| theme | Ultraviolet, Mint, Chocolate, or the light Daylight, and any [custom themes](custom-themes.md) you add. The buttons under it open the themes folder and load your themes again. |
| navigator sections | How much of the navigator stays open. See [Navigator sections](the-editor.md#navigator-sections). |
| navigator row click | What a click on a navigator row with pages under it does: **dbl-click** (the default) selects it, and a double-click opens or closes it; **click / dbl-click** opens it, and a double-click closes it; **click** opens or closes it each time; **arrow only** leaves that to the arrow beside it. It does not apply while navigator sections is one at a time, and in compact a click opens only Layers and the split screen, so use the arrow for the rest. |
| navigator side, help side | Which side of the window each column sits on. |
| notification time | How long messages stay up (10 seconds unless you change it), or until you dismiss them. |
| highlight new page | Whether the coloured bar behind the inspector title swipes in when a new page opens and a long title scrolls to its end and back. Off shows the bar at once and holds the title still. |
| tooltips | Shows short tips when you point at icons, and says why a greyed-out menu item is unavailable. |

### Latency

| Setting | What it does |
| --- | --- |
| audio latency | Delays the preview to match sound that plays late. **Measure audio latency** finds the value for you. See [The visuals are out of time with the music](troubleshooting.md#the-visuals-are-out-of-time-with-the-music). |
| tap latency | Moves the markers and clips you tap in back onto the beat. **Calibrate tap timing** finds the value for you. See [Markers and recorded clips land late](troubleshooting.md#markers-and-recorded-clips-land-late). |

After a test, Cleave opens this page on the value it set.

### Dev Tools

Tools for tracking down problems, kept out of the way at the foot of the menu.

| Setting | What it does |
| --- | --- |
| frame timer | Lists how long each part of a frame takes, the same as F3. See [Preview quality](preview-and-render.md#preview-quality). |
| crash log | Records crashes to a file. **Open crash log folder** under it takes you there. See [Reporting a crash](troubleshooting.md#reporting-a-crash). |
| hold splash | Keeps the splash on screen when Cleave starts. Space plays another random preset behind it, and any other key or a click moves on. |
| simulated screen, Reset to fresh install | See [Testing other screens and a fresh install](#testing-other-screens-and-a-fresh-install). |

## Downloading what you skipped

**File > Download packages** fetches the AI models (and, on Windows with an NVIDIA GPU, the CUDA Toolkit) you skipped on first launch. Preset packs are in **Presets > Download preset packs**.

## Updating Cleave

Once a day when it opens, Cleave asks GitHub whether a newer release is out. It checks in the background, so nothing waits on it, and says nothing when you are offline. When there is a newer release, a message names it and **Update available** shows in yellow in the menu bar, after Help. Click it to see the new version, a line about what it brings, and the version you have:

| Button | What it does |
| --- | --- |
| **Open release page** | Opens the release on GitHub in your web browser, with its notes and the installer to download. If Cleave cannot open your browser, it offers **Copy link** instead. |
| **Later** | Closes the dialog. Update available stays in the menu bar. |
| **Skip this version** | Hides Update available until a newer release than this one is out. |

To check at any time, choose **Help > Check for updates**. It tells you when you are up to date, shows the dialog above when there is a newer release (even one you skipped), and says so if it could not reach GitHub. **Help > About Cleave** shows what the last check found and when it ran.

To stop the check when Cleave opens, turn off **Settings > General > check for updates at launch**; Help > Check for updates still works. Development builds never check when they open.

## Testing other screens and a fresh install

Two tools in **Settings > Dev Tools** help check how Cleave first opens, on your own screen or on one you do not have.

**Reset to fresh install** asks first, then copies your settings file to the `backups` folder and names the copy. The next time Cleave starts, its settings are as a new install has them: the window opens at its first-launch size, every setting returns to its default, and the welcome, latency, and preview quality steps run again. Your projects, presets, preset curation, downloads, presets folder, and simulated screen are kept. To cancel before you restart, choose **Reset to fresh install** again and pick **Cancel reset**.

**simulated screen** opens Cleave as though your screen were **1920x1080**, **2560x1440**, **3440x1440**, **3840x2160**, or **5120x1440**. The window takes the size it would there and sits in the middle of that screen, less room for a taskbar. It takes effect the next time Cleave starts. While a screen is simulated, Cleave does not save the window size, and a reminder shows when a project opens. A simulated screen bigger than yours can run off its edge; the reminder says so. Set it back to **off** to finish.

To see a first launch on another screen, choose the screen, then **Reset to fresh install**, then restart Cleave.

From a terminal, `cleave play --simulated-screen 2560x1440 --fresh-install` does both for one run, with any size; the `CLEAVE_SIMULATED_SCREEN` environment variable does the same as `--simulated-screen`.

---

Previous: [Previewing and rendering](preview-and-render.md) | Next: [Keyboard shortcuts](keyboard-shortcuts.md)
