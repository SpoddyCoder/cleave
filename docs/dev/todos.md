# Todos

Must-do items for Cleave. Everything else is iterative enhancements or listed in [roadmap.md](roadmap.md).

---

## Bug Fixes

Outstanding bugs and issues.

- **Help column squeezes option descriptions.** In the Randomize presets dialog, the help column's option table sizes its key column to the longest option name (such as *directory only (keep presets)*), so the descriptions wrap a few letters per line. Cap the key column (or move long keys onto their own line, with the description under them) in the help column's two-column layout, and check other dialogs and pages with long option names.

---

## Windows display scaling (high DPI)

Cleave does not declare itself DPI aware, so at Windows display scaling above 100% (125-150% is the default on most 1080p laptops and 4K monitors) Windows stretches the whole window as a bitmap and the editor looks soft. SDL also reports the scaled-down desktop (1536 x 864 for 1080p at 125%), so the first-launch window size (`cleave/config_schema/window.py`, `first_launch_geometry`) and the minimum window size are worked out for a smaller screen than the user has. Declare per-monitor DPI awareness (SDL hint or the application manifest in `packaging/`), size the window and the GL framebuffer in physical pixels, and set the default UI scale from the display's scale on first launch. Check moving the window between monitors with different scaling, and the frozen build.

---

## Dev tools for testing first launch and screen sizes

Testing the first-launch window size meant hand-editing the user config, and only on the developer's own monitor. Two tools:

- **Reset to a fresh install.** Put the user config (`cleave/user_config.py`, `user_config_path()`: `~/.config/cleave/config.yaml` on Linux, `%APPDATA%\Cleave\config.yaml` on Windows) back to defaults so the next launch behaves like a new install: no saved window size, default editor settings (column widths, UI scale, theme), and the first-run steps (`first_run:` section: welcome downloads, latency setup, preview quality detection) not done. Copy the config into the backups folder first and say where. Leave projects, presets, curation, and downloaded models alone, or offer them as separate ticks. Editor path first: a **Settings > Dev Tools** command (with a confirm, `destructive=True`) that applies after a restart. Writing on quit must not put the old values back: Cleave saves the window size and editor settings when it closes, so the reset has to happen at the next start-up (a marker in the config) or skip that save. A CLI flag for scripts is fine alongside it.
- **Launch as if on another screen.** Open the editor as though the display were another size, such as 1920x1080, 2560x1440, 3440x1440, 5120x1440, or 3840x2160, so the first-launch size, the placement, and the layout can be checked on one monitor. Override the display and usable areas that `cleave/viz/loading.py` reads (`_usable_area`, `_desktop_size`, and `window_minimum_size` in `cleave/config_schema/window.py`) and place the window inside the simulated area. A simulated screen bigger than the real one cannot show whole; scale it down or say so. Pair it with the fresh-install reset so first-launch sizing runs. Offer it as a **Settings > Dev Tools** choice (applies next launch) and a launch flag or `CLEAVE_` environment variable. Simulating Windows display scaling (125%, 150%) belongs with the high DPI item above.

---

## Performance review and remediations

Profile the editor at large and maximised window sizes and fix what grows with window area. On Windows, record F3 sections at 1920x1080 and maximised 5120x1440 on the same project, then, if `flip()` dominates, add borderless fullscreen and an explicit vsync setting, and if the ImGui build grows with window height, cache fitted row text and skip rows scrolled out of view (phases 3 and 4 of [plans-completed/large-window-performance-plan.md](plans-completed/large-window-performance-plan.md)). Target: the maximised window within about 1-2 fps of 1920x1080. Include the PyInstaller freeze smoke test of the shell (menus, context menus, Menu key, high DPI, UI scale 200%).

- **Mixer meter performance.** The Layout > Mixer audio and light meters (`cleave/viz/mixer_meters.py`, called from `app.tick_frame_core`) cost about 5-7 fps on buttercup (about 40 fps without them, so 12-15%), only while the Mixer page shows. Read the F3 Mixer meters row first to see whether the time is CPU or a GPU stall. Then try, measuring each: run the light meter at 10-15 Hz instead of every frame, or one layer per frame in turn; draw every layer's grid in one pass into one small texture and read it back with a single `read_into`, instead of one pass, external texture lookup, and readback per layer; check whether `readback.read()` a frame later still waits on the driver (a ring of two or three pixel buffers would hide that); sample a smaller grid, or a mip level; and take the audio RMS from a strided slice of the PCM. Target: the Mixer page within about 1-2 fps of the other pages.

---

## Consistent page layout in the navigator and inspector

Pages are laid out differently from one another. Write down one set of rules and bring every page into line: a page's on/off (and lock) rows come first, on their own with no heading; related settings are grouped under a subheading (`SectionNode(subsection=...)`), and a setting that stands alone stays ungrouped above the groups; a subheading does not repeat the page name, except where that name is the clearest one for the group: Post-FX > Colour keeps its **colour** subheading (saturation, hue, temperature), since the page grades colour as a whole and those rows are the colour itself; write such exceptions into the rules with their reason; rows that show only in one mode sit inside the group they belong to, and a group that only applies in one mode is hidden whole, heading included (as Mirror's **turn** is); each subheading has help text; and headings, labels, and tab names follow one case and wording style. Do the same for the navigator: which rows carry on/off, solo, lock, and preview icons, which roots and pages are listed, and how child pages are named. Post-FX (Fade, Colour, Bloom, Mirror) already follows the inspector part. Audit Settings, Presets, Project, Layout (Mixer, Washout Guards, Regions), Timeline (Grid, Cuts, Markers, clip pages), each layer's pages, and the Overlay cards; record the rules in `.claude/rules/live-tuning-ui.md`, and add a test over every `SectionDef` that checks the switch-first rule, so new pages keep to it.

---

## HDR output

Plan: [plans/hdr-render-plan.md](plans/hdr-render-plan.md). Part 1: a render output format (SDR H.264, SDR 10-bit HEVC, HDR10, HLG, ProRes 422 HQ) with peak brightness and SDR white settings, an HDR display transform and PQ/HLG encode pass, a 10-bit dither, 16-bit readback, and an FFmpeg encoder check. Part 2, later: an HDR window in Play fullscreen through DXGI interop, after a spike.

---

## Timeline follow-ups

Clip editing ([plans-completed/timeline-clips-plan.md](plans-completed/timeline-clips-plan.md)):

- **Ripple delete.** Delete clips and close the gap. Deferred: in a music editor the clips that slide left drift off their beats, bars, and song markers. Options were heal (stretch the clip before over the gap) or a true ripple on that layer, rounded to whole bars with placement snap on. Insert-paste (Ctrl+Shift+V on the strip, pushing later clips right) goes with it.
- **Selection box on the strip.** Drag a box to select clips. Needs a gesture that does not clash with dragging a gap to pan while zoomed (Ctrl+drag, or move panning to the middle button).

Generate timeline ([plans-completed/section-intensity-and-recall.md](plans-completed/section-intensity-and-recall.md)):

- **Recall repeated sections.** A Generate option, off by default, so a section type that comes back looks like its first time.
  - **Dialog:** field `repeated sections`, after density, with **new each time** (default), **same look**, and **same look, building**. Both modes, session only, hidden when no section type comes back. When no layer will change presets on each clip, the option help says only the layers come back.
  - **What comes back:** which layers play, their timing, roles and blends, and presets on each-clip layers. Intensity is not matched: a recalled part uses its own marker's intensity and `LEVELS` row, so an intensity change still shows. **Building** adds one layer per recall within the intensity bounds, unless that marker's intensity is not normal.
  - **Matching:** a run is one or more back-to-back markers of one type (a `Part` run from `section_parts`). The first run of a type is the source, and later runs recall it part by part, by position in the run. A part with no source part is planned fresh and becomes a source. Plain markers never recall. Timing maps by bar offset from the part start: a shorter target truncates, a longer one loops the source, and with no bars it maps by seconds.
  - **Where:** a small `cleave/timeline_presets/recall.py` holds the `(source Part, target Part)` pairs and the bar-offset time map, used by both modes. In `plan_timeline`, a recalled part copies its source's `Target`s (phrase offsets by bars, active layers, lead, rank order, roles when the conductor is on); levels come from its own intensity; then `weave` runs as usual so spacing and crossfade rules hold. `weave._place_preset_changes` mirrors the source's recasts at markers and mapped bar offsets. Split mode copies section-level counts and swaps the same way.
  - **Presets:** after `PresetListController.repopulate` and `deal_list_onto_clips`, give the k-th switching clip of each recalled part the k-th preset of its source, by order rather than time (snap moves edges), then rebuild `preset_list` as clip order plus spares so `sync_each_clip_layers` leaves it alone. This stays inside the Generate edit, so undo and rollback cover it; `on_repopulate` needs the pairs. With preset list on use current list, this reorders the list but never changes which presets are in it.
  - **Verify:** equal, shorter, and longer parts; runs of different lengths; off-grid markers; no bars; a source past the last bar. Building stops at the bounds and an explicit intensity beats it. Recalled clips get the source's presets, undo restores, locked layers refuse, and other layers are untouched. Rerun the brightness and pacing rules in `tests/cleave/test_timeline_plan.py` with recall on, and every dialog combination on a real project through the controller with the snap passes. Update the changelog, the guide (Generate and Song Markers), and help.

---

## Drop a file onto the window

From [plans-completed/file-picker-plan.md](plans-completed/file-picker-plan.md): accept dropping an audio file or project folder onto the editor window (pygame / SDL2 `DROPFILE`). Worth doing for the Windows build; best effort on WSL.

- Handle `DROPFILE` in the loading-screen picker loop and in the live event loop. `event.file` is a path string; run it through the same accept helper as the picker. On accept, act as if the user confirmed that row: at cold start, leave the picker and run `run_separate`; mid-session, go through the unsaved-changes prompt, then switch the way File > New project / Open project do.
- A rejected or unreadable path shows a message in the window and never raises into the frame loop.
- WSL: when the string looks like `C:\...` and the Linux path does not exist, suggest `/mnt/c/...` or the picker shortcuts. Do not depend on `wslpath`.
- Drop-on-exe stays argv normalisation; dropping is never the only way to open a file.
- Tests: accepted and rejected drop paths; a Windows-style path on POSIX does not raise. Then the changelog, the guide, and help.

---

## Preset screening follow-ups

From [plans-completed/preset-screening-plan.md](plans-completed/preset-screening-plan.md):

- **Screen at 16-bit.** Move the screening render (`cleave/preset_screening/runner.py`, `GL_RGBA8` today) to the precision resolver so screening sees the same 10-bit projectM output as the editor. Feedback decays differently at 10 bits, so mean luma and whiteout over time move: recalibrate the render checks on the 720p calibration set, bump each `CHECK_VERSION`, and update the guide if thresholds or wording change.
- **Low priority. New check: does not evolve.** Some presets load and render but barely change over time (a frozen or near-static image). First screen a large library with Compile errors on and see how many still-looking presets are left; build this only if enough remain. None of the render checks (too dark, whiteout, faded) measure motion. Add a render check that compares sampled frames across the check window (for example mean absolute luma difference between frames spaced about a second apart, on a downscaled frame) and fails a preset whose change stays below a threshold for most of the window. Calibrate on presets that pass Compile errors but look still, plus a sample of known-good slow presets, so gentle drifts and slow zooms still pass. Own `CheckReason`, `CHECK_VERSION`, settings threshold in `cache_key`, blacklist folder, tests, changelog, guide, and help.

---

## Preview and render size

Presets can look very different at different render sizes (see [.claude/rules/projectm-render-size.md](../../.claude/rules/projectm-render-size.md) for the measurements). The editor renders each layer at its on-screen size, at least 256 px wide, and preview quality shrinks lower layers further, down to a quarter. Offline render uses the project resolution. So a small preview (panels, help, and the timeline showing) can show a preset blown out to white that renders dark at 1080p, and a 4K render can look far darker and sparser than a preview that looked right. *martin - starfield sectors* is mostly white at 640x360, mean luma 0.24 at 1280x720, and 0.04 (near black) at 3840x2160. Only **output** preview quality matches the render.

- **Decide how to make preview and render agree.** Options, roughly in order of preference:
  - **One projectM size for everything.** Render projectM layers at one fixed size for the preview, the render, and checks, such as a project setting defaulting to 1920x1080 (or the project resolution, capped), and scale the result to the window or the output frame. Preview and render then match by design, and a 4K render costs far less, at the price of a softer upscaled image. Preview quality would then trade speed for a known mismatch and should say so in its help. The preset check size should follow this size, with a recalibration.
  - **Default preview to output size** where the machine keeps up, and fall back with a notice when it does not.
  - **Warn** in the preview (or the render dialog) when a layer's live size is far from its render size, so the user knows to check at output quality before rendering.
- Measure first: the cost of 1080p and 4K projectM layers on the Windows build, and how many presets in the 720p calibration sample change by more than a set amount between the preview sizes a typical window gives and 1080p / 4K.

---

## Post-FX effects

Post-FX has Fade, Bloom, Mirror, and Colour. Add more finishing effects on the combined frame, each with its own on/off switch, off in a new project, and its own page under Post-FX. Each is one fragment-shader pass after the Washout Guards and before the overlay cards.

- **Vignette.** Amount, size, and softness.
- **Letterbox.** Bars for 2.39:1, 1.85:1, or a custom aspect, with a bar colour.
- **Scanlines.** Line density and strength, with optional CRT curvature.
- **Film Grain.** Amount, grain size, and colour or mono, changing every frame. Unlike the per-layer Grit effect, which drives grain from the audio, this is a steady grain over the whole frame; share Grit's noise code where it fits.

Each needs tests, the changelog, the guide's Finishing touches (Post-FX) section and Post-FX tab list, and help.

---

## New version available

Tell Windows users when a newer release is out, since the frozen editor has no other way to learn about one. Keep the check in a module outside viz (such as `cleave/update_check.py`): read `https://api.github.com/repos/SpoddyCoder/cleave/releases/latest` with a short timeout on a background thread, compare its `tag_name` with the target version (`target_version()` in [cleave/build_version.py](../../cleave/build_version.py)) as semver, and fail silently when offline or rate-limited. Reuse the urlopen helper style in [cleave/starter_packs.py](../../cleave/starter_packs.py).

- **When.** Once on launch, after the Welcome to Cleave step, at most once a day (store the last check time and the last version offered in the global settings file). Add **Help > Check for updates** to check on demand and say "You're up to date" when nothing is newer.
- **How it shows.** A dismissable notice in the window, not a modal that blocks work: the new version, a short line from the Release, and a button that opens the Release page in the browser. Dismissing it hides that version until the next one.
- **Opt out.** A Settings switch (on by default) to turn off the launch check; Help > Check for updates still works.
- **Dev builds.** Skip the launch check on a dev build ([cleave/build_version.py](../../cleave/build_version.py)); on-demand still works.
- **About.** Help > About Cleave ([cleave/about.py](../../cleave/about.py)) can show the result of the last check.

Needs tests for the version comparison and the once-a-day rule (no network in tests), the changelog, the README, the guide, and help.

---

## Theme follow-ups

Settings > UI > Theme picks the live `Palette` in [cleave/viz/theme.py](../../cleave/viz/theme.py). The built-ins are Ultraviolet (the default), Chocolate, Mint, and Daylight (light); user theme files in the data folder's `themes/` add more ([cleave/viz/user_themes.py](../../cleave/viz/user_themes.py)). Draw code reads `palette()` at draw time, and `palette_generation()` rebuilds caches that hold drawn pixels.

- **Colour-blind-safe built-in theme.** Hover (violet) and selection (blue) are hard to tell apart with red-green colour blindness, and the navigator on (green), solo (red), and lock (amber) icons have the same problem. Separate them by lightness too, not only hue.
- **Pointer colours.** `pointer_cursor.py` still draws the mouse pointer in fixed black and white.
