# Todos

Must-do items for Cleave. Everything else is iterative enhancements or listed in [roadmap.md](roadmap.md).

---

## Bug Fixes

Outstanding bugs and issues.

- **Help column squeezes option descriptions.** In the Randomize presets dialog, the help column's option table sizes its key column to the longest option name (such as *directory only (keep presets)*), so the descriptions wrap a few letters per line. Cap the key column (or move long keys onto their own line, with the description under them) in the help column's two-column layout, and check other dialogs and pages with long option names.

---

## Performance review and remediations

Profile the editor at large and maximised window sizes and fix what grows with window area. On Windows, record F3 sections at 1920x1080 and maximised 5120x1440 on the same project, then, if `flip()` dominates, add borderless fullscreen and an explicit vsync setting, and if the ImGui build grows with window height, cache fitted row text and skip rows scrolled out of view (phases 3 and 4 of [plans-completed/large-window-performance-plan.md](plans-completed/large-window-performance-plan.md)). Target: the maximised window within about 1-2 fps of 1920x1080. Include the PyInstaller freeze smoke test of the shell (menus, context menus, Menu key, high DPI, UI scale 200%).

- **Mixer meter performance.** The Layout > Mixer audio and light meters (`cleave/viz/mixer_meters.py`, called from `app.tick_frame_core`) cost about 5-7 fps on buttercup (about 40 fps without them, so 12-15%), only while the Mixer page shows. Read the F3 Mixer meters row first to see whether the time is CPU or a GPU stall. Then try, measuring each: run the light meter at 10-15 Hz instead of every frame, or one layer per frame in turn; draw every layer's grid in one pass into one small texture and read it back with a single `read_into`, instead of one pass, external texture lookup, and readback per layer; check whether `readback.read()` a frame later still waits on the driver (a ring of two or three pixel buffers would hide that); sample a smaller grid, or a mip level; and take the audio RMS from a strided slice of the PCM. Target: the Mixer page within about 1-2 fps of the other pages.

---

## New version available

Tell Windows users when a newer release is out, since the frozen editor has no other way to learn about one. Keep the check in a module outside viz (such as `cleave/update_check.py`): read `https://api.github.com/repos/SpoddyCoder/cleave/releases/latest` with a short timeout on a background thread, compare its `tag_name` with the target version (`target_version()` in [cleave/build_version.py](../../cleave/build_version.py)) as semver, and fail silently when offline or rate-limited. Reuse the urlopen helper style in [cleave/starter_packs.py](../../cleave/starter_packs.py).

- **When.** Once on launch, after the Welcome to Cleave step, at most once a day (store the last check time and the last version offered in the global settings file). Add **Help > Check for updates** to check on demand and say "You're up to date" when nothing is newer.
- **How it shows.** A dismissable notice in the window, not a modal that blocks work: the new version, a short line from the Release, and a button that opens the Release page in the browser. Dismissing it hides that version until the next one.
- **Opt out.** A Settings switch (on by default) to turn off the launch check; Help > Check for updates still works.
- **Dev builds.** Skip the launch check on a dev build ([cleave/build_version.py](../../cleave/build_version.py)); on-demand still works.
- **About.** Help > About Cleave ([cleave/about.py](../../cleave/about.py)) can show the result of the last check.

Needs tests for the version comparison and the once-a-day rule (no network in tests), the changelog, the README, the guide, and help.
