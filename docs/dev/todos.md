# Todos

Must-do items for Cleave. Everything else is iterative enhancements or listed in [roadmap.md](roadmap.md).

---

## Bug Fixes

Outstanding bugs and issues.

- **Help column squeezes option descriptions.** In the Randomize presets dialog, the help column's option table sizes its key column to the longest option name (such as *directory only (keep presets)*), so the descriptions wrap a few letters per line. Cap the key column (or move long keys onto their own line, with the description under them) in the help column's two-column layout, and check other dialogs and pages with long option names.
- **Dialogs cover the help column.** Since help opens as wide as the navigator column, a dialog centred on the window overlaps the help column's left edge: at 1800 x 1080 Generate timeline and Screen presets hide the first few letters of its text, and Randomize presets hides most of it. Centre dialogs in the space left of the help column while help is open (`ModalPlacement` and `ModalSurface.draw` in `cleave/viz/modal_surface.py`), then retake the guide's dialog screenshots.

---

## Performance review and remediations

Profile the editor at large and maximised window sizes and fix what grows with window area. On Windows, record F3 sections at 1920x1080 and maximised 5120x1440 on the same project, then, if `flip()` dominates, add borderless fullscreen and an explicit vsync setting, and if the ImGui build grows with window height, cache fitted row text and skip rows scrolled out of view (phases 3 and 4 of [plans-completed/large-window-performance-plan.md](plans-completed/large-window-performance-plan.md)). Target: the maximised window within about 1-2 fps of 1920x1080. Include the PyInstaller freeze smoke test of the shell (menus, context menus, Menu key, high DPI, UI scale 200%).

- **Mixer meter performance.** The Layout > Mixer audio and light meters (`cleave/viz/mixer_meters.py`, called from `app.tick_frame_core`) cost about 5-7 fps on buttercup (about 40 fps without them, so 12-15%), only while the Mixer page shows. Read the F3 Mixer meters row first to see whether the time is CPU or a GPU stall. Then try, measuring each: run the light meter at 10-15 Hz instead of every frame, or one layer per frame in turn; draw every layer's grid in one pass into one small texture and read it back with a single `read_into`, instead of one pass, external texture lookup, and readback per layer; check whether `readback.read()` a frame later still waits on the driver (a ring of two or three pixel buffers would hide that); sample a smaller grid, or a mip level; and take the audio RMS from a strided slice of the PCM. Target: the Mixer page within about 1-2 fps of the other pages.
