[User guide](README.md)

# Projects

Each song you open becomes a project. This page covers starting, saving, and moving projects, and the settings each one keeps.

## Opening a song

- **Windows:** drop an audio file onto `cleave.exe`, or launch Cleave and pick a file in the window.
- **From the editor:** **File > New project** (Ctrl+N) starts a project from an audio file, and **File > Open project** (Ctrl+O) reopens an existing one.

Supported formats are wav, mp3, flac, m4a, aac, ogg, aiff, and aif.

In the file picker, click the up arrow beside the folder path to go to the folder above, or press Backspace, Left, or Alt+Up. The `..` row at the top of the list does the same: double-click it, or select it and press Enter. The path takes you further up: hover a folder in it and click to go straight there, or click **Drives** to list your drives. When the path is too long to fit, its first folders fold into an ellipsis; click it to go up one more.

When you open a new song, Cleave first asks what your visualizers should react to: the full mix, or separate stems (see [Full mix or stems](#full-mix-or-stems)). It then analyses the song, with progress shown in a **Creating project** dialog:

1. **Stem separation**, if you chose 4 or 6 stems. This is the slow step; on CPU, a few minutes per song is normal.
2. **Audio analysis**, which finds the beats, bars, loudness, and pitch that drive the visuals.

This happens once per song; after that, the project opens immediately.

Each song becomes a **project**: a folder holding the song, its stems if it has them, your settings, and your renders. See [Where your files live](#where-your-files-live).

## Full mix or stems

| Choice | What visualizers can react to | Starts with |
| --- | --- | --- |
| **Full mix** (the default) | The whole song. Quickest to set up, with nothing extra to download. | One visualizer, filling the frame |
| **4 stems** | The full mix, or the drums, bass, vocals, or other on their own. | Four visualizers in a split screen, one per stem |
| **6 stems** | As 4 stems, plus guitar and piano. | Six visualizers in a split screen, one per stem |

Choose the full mix to arrange and layer presets over a song. Choose stems when you want one visualizer to follow the drums and another the singer, or visualizers that come and go by themselves [as their stems play](timeline.md#visualizers-that-follow-their-stems). You are not tied to the full mix: see [Separating stems later](#separating-stems-later).

Six stems gives guitar and piano parts their own visualizers, where four stems folds them into other. Piano separates less cleanly than the rest, so expect some bleed between piano and other.

Cleave cleans each stem as it writes it. It takes out everything below 20 Hz, where nothing is audible, and on the bass stem everything above 16 kHz, where separation leaves hiss that is not in the song. Without that, a stem could read as playing on the Mixer's audio meter, and bring in a visualizer that follows it, while you hear nothing. A project separated with an older Cleave keeps its old stems until you choose **Project > Re-separate stems**.

### Separating stems later

In a full mix project, a visualizer's [driving stem](layers.md#driving-stem) list shows every stem, with **(separate…)** after the ones the project does not have. Pick one and Cleave offers to separate the song: into 4 stems for drums, bass, vocals, or other, and 6 for guitar or piano. If the Demucs model for that is not on your computer yet, the dialog says so and downloads it first. Cleave asks to save unsaved changes, separates the song, and opens the project again with the visualizer on the stem you picked. Your other visualizers stay as they were. Choosing a stem in the **Add visualizer** dialog works the same way.

A 4-stem project offers guitar and piano like this too. The six new stems replace the four it has, so clips that follow a stem may move a little.

To separate without picking a stem for a visualizer, choose **Project > Separate stems**. If separating fails, the project opens again as it was. A project that has stems cannot go back to having only the full mix, but any visualizer can use the full mix.

### Splitting again

To change the split of a project that has stems, choose **Project > Re-separate stems** and pick one; the project's current one is marked. Cleave asks to save unsaved changes, splits the song again, re-extracts its signals, and reopens the project. Your visualizers stay as they are, except that going from 6 stems to 4 moves guitar and piano visualizers to other and clears their Cleave Effects. Picking the current split simply splits the song again.

## Saving

**File > Save** (Ctrl+S) saves the project. A `*` after the project name, in the navigator's title bar and the window title, marks unsaved changes, and Cleave asks before discarding them when you open another project or quit. While the `*` shows, you can also click the project name in the navigator's title bar, then choose **Save**.

## Project settings

**Project > Settings** holds settings saved with the current song:

- **Resolution:** the output frame size, as width and height.
- **Render:** the frame rate (**fps**), **quality**, and **format** of the rendered video, plus **peak brightness** and **SDR white** for an HDR format (see [Rendering a video](preview-and-render.md#rendering-a-video)), then a **Render** button that opens the Render dialog. The dialog starts from these.
- **Default audio gain:** the audio gain a visualizer starts with. **full mix** (default 1.0) is for visualizers driven by the full mix, and **stems** (default 1.5) for visualizers driven by a separated stem, which is quieter. Changing a default also changes every visualizer still on the old one, and a visualizer you move between the full mix and a stem moves to the other default. A gain you set on the visualizer yourself stays.

## Backing up a project

A backup is one file holding the whole project folder: the song, its stems, the song analysis, your layers and timeline, renders, and stills. Use it to keep a copy, or to move a project to another computer, on Windows or Linux.

1. Choose **Project > Back up**. A dialog names the project, its size, and the folder the backup goes to; choose **Back up**. If the project has unsaved changes, choose **Save and back up** to include them, or **Back up saved version** to leave them out. A progress bar shows while Cleave compresses the files; **Cancel** stops it and leaves nothing behind.
2. The backup is saved in the `backups` folder (see [Where your files live](#where-your-files-live)) with the project name and the date and time, such as `my-song-2026-12-06-140512.cleave-tar.gz`, so a new backup never replaces an old one. **Show in folder** opens the folder so you can copy the file.
3. To bring a project back, choose **Project > Restore** and pick the backup. The picker starts in the `backups` folder; use Home, Drives, or Windows files to find a copy saved elsewhere. Choose **Restore and open**.
4. If you already have a project with that name, Cleave asks first. **Keep both** restores the backup beside it under a new name (such as `my-song-2`); **Replace** deletes your project and puts the backup in its place.

Restoring closes the open project, asking to save unsaved changes first, then unpacks the backup with a progress bar and opens it. If you close Cleave while it unpacks, your projects folder is left as it was.

A backup does not hold your preset packs, so install the same packs on the other computer (**Presets > Download preset packs**), and back up your preset curation separately (see [Backing up your curation](preset-library.md#backing-up-your-curation)). Presets in a visualizer's preset list are copied into the project, so those come with it.

You can also back up and restore projects [from the command line](command-line.md#backing-up-projects).

## Where your files live

Cleave keeps everything you make or download in one data folder, and its own settings in a separate file:

| | Windows | Linux |
| --- | --- | --- |
| Data folder | `Documents\Cleave\` | `~/.local/share/cleave/` |
| Settings | `%APPDATA%\Cleave\config.yaml` | `~/.config/cleave/config.yaml` |

The data folder holds:

| Name | What is in it |
| --- | --- |
| `projects` | A folder for each song. |
| `presets`, `textures` | Your preset and texture packs. See [Adding more presets](preset-library.md#adding-more-presets). |
| `themes` | Your [custom themes](custom-themes.md). |
| `backups` | Backups of projects and preset curation. |
| `models` | The AI models that split songs and find the beats. |
| `cleave.db` | Your preset curation: favourites and their tags, blacklist, and screening results. To move it to another computer, [back it up](preset-library.md#backing-up-your-curation). |

To keep the data folder somewhere else, such as a bigger drive, set the `CLEAVE_DATA` environment variable to the folder you want before starting Cleave. It does not move what is already there, so copy that across yourself. The settings file stays where it is.

### Inside a project folder

| Name | What is in it |
| --- | --- |
| The audio file | The song you opened. |
| `stems` | The separated stems, if the project has any. |
| `project.yaml` | The song's details, song markers, and render settings. |
| `cleave-viz.yaml` | Your layers, Mixer, split screen, timeline, and Post-FX, as last saved. |
| `signals.json` | The beats, bars, and other song analysis that drive effects and the timeline. |
| `renders` | Your finished videos. |
| `captures` | Stills saved with Grab still. |
| `presets` | Copies of the presets in the visualizers' preset lists. |

## Projects from earlier versions

Until version 1.0, a new version of Cleave may not open projects made with an older one. Projects made before version 0.6 do not open, and Cleave says what it could not read. To make one again:

1. Rename the old project's folder, or move it out of `projects` (see [Where your files live](#where-your-files-live)). Otherwise Cleave finds it by the song's name and tries to open it again.
2. Use **File > New project** with the same song. If you no longer have the file, there is a copy in the old project's folder.

Cleave changes nothing in a project it cannot open, so the version that made it still can.

---

Previous: [Getting started](getting-started.md) | Next: [Finding your way around](the-editor.md)
