[User guide](README.md)

# Command line

The editor is the main way to use Cleave. The command line is for scripts, automation, and a few extras.

## Running a command

Run Cleave with the name of a command. What you type first depends on how you installed it:

| | Run it as |
| --- | --- |
| Windows | `cleave.exe`, from the folder Cleave is installed in |
| Linux, or a source checkout | `./cleave.py`, from the checkout |

This page writes `cleave` for either, so `cleave render my-song` is `cleave.exe render my-song` on Windows and `./cleave.py render my-song` on Linux.

`cleave --help` lists the commands, and `cleave <command> --help` lists every option of one. Where a command takes a project, give its folder name under `projects` or the path to its folder.

| Command | What it does |
| --- | --- |
| `play` | Opens the editor. See [Opening and splitting songs](#opening-and-splitting-songs). |
| `separate` | Splits a song into stems without opening the editor. |
| `render` | Renders a project to video. See [Rendering](#rendering). |
| `backup`, `restore` | Back up and restore [projects](#backing-up-projects) and [preset curation](#backing-up-preset-curation). |
| `screen-presets` | Finds problem presets and blacklists them. See [Screening presets](#screening-presets). |
| `reset-blacklists`, `reset-favourites` | Start your [blacklist or favourites](#resetting-blacklists-and-favourites) over. |

Close the editor before you restore or reset preset curation, or screen presets. The editor reads your curation when it starts.

## Opening and splitting songs

| Command | What it does |
| --- | --- |
| `cleave play` | Opens the editor, where you can browse for a song. |
| `cleave play <song or project>` | Opens a project, or starts one from an audio file. |
| `cleave play <song> --stems 0` | Sets the song up with [the full mix or stems](projects.md#full-mix-or-stems) without asking: 0 for the full mix, or 4 or 6 stems. |
| `cleave separate <song or project>` | Splits the song and analyses it, then stops. It makes 4 stems unless you add `--stems 6`; giving an existing project a different number splits it again. `--stems 0` analyses the song without splitting it, and leaves the stems of a project that has them alone. |
| `cleave separate <project> --force` | Splits the song again with the same number of stems. |

Two options of `play` are for [testing](settings.md#testing-other-screens-and-a-fresh-install). `--simulated-screen 2560x1440` opens the editor as though the screen were that size, and `--fresh-install` first resets Cleave's settings to a new install's, saving the old ones to the `backups` folder.

## Rendering

`cleave render <project>` renders the whole song with the project's [render settings](projects.md#project-settings), to a video in its `renders` folder. These options change one render without changing the project:

| Option | What it does |
| --- | --- |
| `--output PATH` | Saves the video somewhere else. End the name in `.mp4`, or `.mov` for ProRes. |
| `--start SEC`, `--end SEC` | Renders only part of the song, in whole seconds. |
| `--width PX`, `--height PX`, `--fps N` | Sets the frame size and frame rate. |
| `--hq` | Spends longer encoding, for the best quality. |
| `--format NAME` | Sets the format: `sdr`, `sdr10`, `hdr10`, `hlg`, or `prores`. See [Rendering a video](preview-and-render.md#rendering-a-video). |

## Backing up projects

These do the same as [**Project > Back up** and **Project > Restore**](projects.md#backing-up-a-project).

| Command | What it does |
| --- | --- |
| `cleave backup <project> <folder>` | Saves the whole project to one `.cleave-tar.gz` file in that folder. |
| `cleave restore <file>.cleave-tar.gz` | Unpacks a backup into your `projects` folder. |
| `cleave restore <file>.cleave-tar.gz --as <name>` | Restores it under another name. |

## Backing up preset curation

These do the same as [**Presets > Back up preset curation** and **Restore preset curation**](preset-library.md#backing-up-your-curation).

| Command | What it does |
| --- | --- |
| `cleave backup --presets` | Saves your favourites and their tags, blacklist, and screening results to a `.json` file in the `backups` folder. Add a file or folder name to save it somewhere else. |
| `cleave restore <file>.json` | Merges a backup into your curation, saving your current curation to the `backups` folder first. |
| `cleave restore <file>.json --replace` | Clears your current curation, after saving it, then restores the backup. |

Screening results made with settings different from yours are imported without asking, with a warning for each test that differs.

To move your curation to another computer, run `cleave backup --presets` on the old one, copy the file across, then run `cleave restore` with it on the new one.

## Screening presets

`cleave screen-presets` runs the same tests as [**Screen presets**](screening.md#screening-presets-for-problems) in the editor. It needs a display, since presets play off screen.

| Command | What it does |
| --- | --- |
| `cleave screen-presets` | Screens every preset in your presets folder with the recommended tests and blacklists the ones that fail. Missing textures and compile errors are left out unless you name them. |
| `cleave screen-presets --too-dark` | Screens only for presets that are too dark, at your too dark settings. `--load-errors`, `--compile-errors`, `--shader-errors`, `--missing-textures`, `--whiteout`, and `--faded` pick the other tests, and can be combined. |
| `cleave screen-presets --estimate` | Says how many presets need screening and how long it would take, then stops. |
| `cleave screen-presets --dry-run` | Lists what it would blacklist without changing anything. |
| `cleave screen-presets --folder PATH` | Screens one folder. |
| `cleave screen-presets --rescreen` | Screens presets again even when they were screened before. |
| `cleave screen-presets --jobs N` | Screens N presets at once (by default half your CPU cores, at most 3). |

## Resetting blacklists and favourites

`cleave reset-blacklists` does the same as [**Reset blacklists**](screening.md#starting-the-blacklist-over), and `cleave reset-favourites` the same as [**Reset favourites**](preset-library.md#starting-your-favourites-over). On its own, each one resets everything; name what to reset to keep the rest. Both save your curation to the `backups` folder first, and `--dry-run` says what would change without changing it.

| Option of `reset-blacklists` | What it resets |
| --- | --- |
| `--manual` | The presets you blacklisted yourself. |
| `--load-errors`, `--compile-errors`, `--shader-errors`, `--missing-textures`, `--too-dark`, `--whiteout`, `--faded` | The presets that screening test found, along with its results for them. |
| `--exemptions` | The presets screening was told to skip, so it looks at them again. |

These combine, so `cleave reset-blacklists --too-dark --faded` resets those two lists.

| Option of `reset-favourites` | What it resets |
| --- | --- |
| `--tag NAME` | The favourites with that tag, and the tag itself. Repeat it for more tags. |
| `--untagged` | Your own favourites that have no tag. |
| `--cleave` | The favourites you imported from Cleave. |
| `--shared` | Added to any of the others, also clears presets that are in a tag or list you are keeping. |

For example, `cleave reset-favourites --tag dark` resets the tag `dark` but leaves its presets that also have another tag, and adding `--shared` clears those too. `cleave reset-favourites --cleave --shared` clears everything you imported from Cleave, tagged or not, and keeps the rest.

---

Previous: [Keyboard shortcuts](keyboard-shortcuts.md) | Next: [Troubleshooting](troubleshooting.md)
