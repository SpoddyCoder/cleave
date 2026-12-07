# Todos

Must-do items for Cleave. Everything else is iterative enhancements or listed in [roadmap.md](roadmap.md).

---

## Bug Fixes

Outstanding bugs and issues.

None open.

---

## Backlog

In priority order.

1. **Performance review and remediations.** Profile the editor at large and maximised window sizes and fix what grows with window area. On Windows, record F3 sections at 1920x1080 and maximised 5120x1440 on the same project, then, if `flip()` dominates, add borderless fullscreen and an explicit vsync setting, and if the ImGui build grows with window height, cache fitted row text and skip rows scrolled out of view (phases 3 and 4 of [plans-completed/large-window-performance-plan.md](plans-completed/large-window-performance-plan.md)). Target: the maximised window within about 1-2 fps of 1920x1080. Include the PyInstaller freeze smoke test of the shell (menus, context menus, Menu key, high DPI, UI scale 200%).
2. **Mixer meter performance.** The Layout > Mixer audio and light meters (`cleave/viz/mixer_meters.py`, called from `app.tick_frame_core`) cost about 5-7 fps on buttercup (about 40 fps without them, so 12-15%), only while the Mixer page shows. Read the F3 Mixer meters row first to see whether the time is CPU or a GPU stall. Then try, measuring each: run the light meter at 10-15 Hz instead of every frame, or one layer per frame in turn; draw every layer's grid in one pass into one small texture and read it back with a single `read_into`, instead of one pass, external texture lookup, and readback per layer; check whether `readback.read()` a frame later still waits on the driver (a ring of two or three pixel buffers would hide that); sample a smaller grid, or a mip level; and take the audio RMS from a strided slice of the PCM. Target: the Mixer page within about 1-2 fps of the other pages.
3. **Consistent page layout in the navigator and inspector.** Pages are laid out differently from one another. Write down one set of rules and bring every page into line: a page's on/off (and lock) rows come first, on their own with no heading; related settings are grouped under a subheading (`SectionNode(subsection=...)`), and a setting that stands alone stays ungrouped above the groups; a subheading does not repeat the page name, except where that name is the clearest one for the group: Post-FX > Colour keeps its **colour** subheading (saturation, hue, temperature), since the page grades colour as a whole and those rows are the colour itself; write such exceptions into the rules with their reason; rows that show only in one mode sit inside the group they belong to, and a group that only applies in one mode is hidden whole, heading included (as Mirror's **turn** is); each subheading has help text; and headings, labels, and tab names follow one case and wording style. Do the same for the navigator: which rows carry on/off, solo, lock, and preview icons, which roots and pages are listed, and how child pages are named. Post-FX (Fade, Colour, Bloom, Mirror) already follows the inspector part. Audit Settings, Presets, Project, Layout (Mixer, Washout Guards, Regions), Timeline (Grid, Cuts, Markers, clip pages), each layer's pages, and the Overlay cards; record the rules in `.claude/rules/live-tuning-ui.md`, and add a test over every `SectionDef` that checks the switch-first rule, so new pages keep to it.

---

## Timeline follow-ups

Clip editing ([plans-completed/timeline-clips-plan.md](plans-completed/timeline-clips-plan.md)):

- **Bulk command names.** Rename Snap cues, Snap cues to markers, and Set cut type on cues to match the clip wording, since they act on clip edges.
- **Multi-select, ripple delete, and copy/paste of clips.**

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

- **Shader and texture errors.** The load-errors check fails only presets that do not load (switch failed, crash, timeout). A shader that fails to compile or translate is logged at error level and recorded in the verdict detail with a `shader error: ` prefix, but passes, since projectM falls back to a default shader. A missing texture is a warning-level log line and passes the same way, with its text kept (`cleave/preset_screening/runner.py`). Decide whether either should fail:
  - **Survey.** Run `cleave screen-presets --load-errors --dry-run` over a large library (Cream of the Crop or similar). Count each kind of error and warning line, and look at about 30 presets with shader errors and about 30 with missing textures in curation mode.
  - **Decide per kind.** If most presets of a kind look broken, fail it under Load errors with its own detail; otherwise keep it recorded only. A texture a preset names may exist in another user's texture folder, so consider whether a missing-texture verdict depends on the configured texture paths (and belongs in the load-error `cache_key`).
  - **If either fails:** bump the load-error `CHECK_VERSION` so stored verdicts are re-checked, add tests, and update the changelog, the guide's *Checking presets for problems*, and help.
- **New check: compile errors.** Since libprojectM master `9e26f5b`, a preset whose per-frame, per-pixel, or init expression code fails to compile still loads: projectM logs `[PerFrameContext] Could not compile per-frame code: syntax error, ...` (or `[PerPixelContext]`, per-frame INIT) as a warning and drops that block. The load-errors check passes it, so all 13 presets that failed under the previous build (for example *martin - liquid gold*, *Zylot - String*, *Rozzor & Neuro - Starover (Semicolon Mix)*) now pass with the message only in the verdict detail. With the block gone they often sit still or look plain, and the editor shows the error in a notification. Add a separate check (own `CheckReason`, blacklist folder, and label such as "Compile errors") that fails a preset when its load logs a `Could not compile` line from an expression context, keeping the message as the detail. Decide whether it runs with Load errors (no render needed) or as its own option. Bump the load-error `CHECK_VERSION` if its pass rule changes, add tests, and update the changelog, the guide's *Checking presets for problems*, and help.
- **New check: does not evolve.** Some presets load and render but barely change over time (a frozen or near-static image), often because the code that drives motion failed to compile (see above). None of the render checks (too dark, whiteout, faded) measure motion. Add a render check that compares sampled frames across the check window (for example mean absolute luma difference between frames spaced about a second apart, on a downscaled frame) and fails a preset whose change stays below a threshold for most of the window. Calibrate on the presets above plus a sample of known-good slow presets, so gentle drifts and slow zooms still pass. Own `CheckReason`, `CHECK_VERSION`, settings threshold in `cache_key`, blacklist folder, tests, changelog, guide, and help.

---

## Preview and render size

Presets can look very different at different render sizes (see [.claude/rules/projectm-render-size.md](../../.claude/rules/projectm-render-size.md) for the measurements). The editor renders each layer at its on-screen size, at least 256 px wide, and preview quality shrinks lower layers further, down to a quarter. Offline render uses the project resolution. So a small preview (panels, help, and the timeline showing) can show a preset blown out to white that renders dark at 1080p, and a 4K render can look far darker and sparser than a preview that looked right. *martin - starfield sectors* is mostly white at 640x360, mean luma 0.24 at 1280x720, and 0.04 (near black) at 3840x2160. Only **output** preview quality matches the render.

- **Decide how to make preview and render agree.** Options, roughly in order of preference:
  - **One projectM size for everything.** Render projectM layers at one fixed size for the preview, the render, and checks, such as a project setting defaulting to 1920x1080 (or the project resolution, capped), and scale the result to the window or the output frame. Preview and render then match by design, and a 4K render costs far less, at the price of a softer upscaled image. Preview quality would then trade speed for a known mismatch and should say so in its help. The preset check size should follow this size, with a recalibration.
  - **Default preview to output size** where the machine keeps up, and fall back with a notice when it does not.
  - **Warn** in the preview (or the render dialog) when a layer's live size is far from its render size, so the user knows to check at output quality before rendering.
- Measure first: the cost of 1080p and 4K projectM layers on the Windows build, and how many presets in the 720p calibration sample change by more than a set amount between the preview sizes a typical window gives and 1080p / 4K.

---

## High bit depth everywhere

libprojectM master (from `9e26f5b`) draws its internal feedback images at 10 bits per channel (`GL_RGB10_A2`) when the framebuffer it renders into has more than 8 bits per channel. Cleave gives projectM `GL_RGBA16F` layer framebuffers only while HDR compositing is in effect (stack, Washout Guards on, `compositor.hdr` on; `effective_hdr_compositing`). Split, Washout Guards off, preset curation, and preset screening stay 8-bit, so they miss the smoother feedback gradients and cleaner fades to black. Today `compositor.hdr` switches two things at once: precision (`RGBA16F` buffers, no output clamp) and a look (the HDR display shoulder in `finish_content_frame`).

- **Measure first,** on the Windows build with a GPU, after the libprojectM update:
  - **Visible gain.** Feedback-heavy presets and smooth gradients with HDR on and off, at the project resolution. Does 10-bit projectM show?
  - **Cost.** fps and GPU memory at 1080p and 4K with 4 and 8 layers. `RGBA16F` doubles each layer buffer (about 530 MB against 265 MB for 8 layers at 4K, before compositor buffers); projectM's 10-bit images cost the same as 8-bit.
  - **Screening drift.** Screen a sample of the 720p calibration set at 8-bit and at 16-bit float and count verdicts that flip. Feedback decays differently at 10 bits, so mean luma and whiteout over time can move.
- **If the gain is worth it:**
  - Render every layer and the compositor at `RGBA16F` in both layouts, live, offline, curation, and screening. Keep `probe_rgba16f_framebuffer` as the only fallback to 8-bit, with a notice, not a setting.
  - Split the HDR display shoulder out of HDR compositing: make it a Washout Guard of its own or fold it into highlight rolloff, so split gains precision without a look change.
  - Remove `compositor.hdr`, its Washout Guards row, and the 8-bit special cases in `.claude/rules/gl-post-process.md`.
  - Move the screening render to `RGBA16F`, recalibrate the render checks, and bump each `CHECK_VERSION`.
  - Tests for the frame path in both layouts, the changelog, the guide (Washout Guards, preset screening), and help.

---

## Post-FX effects

Post-FX has Fade, Bloom, Mirror, and Colour. Add more finishing effects on the combined frame, each with its own on/off switch, off in a new project, and its own page under Post-FX. Each is one fragment-shader pass after the Washout Guards and before the overlay cards.

- **Vignette.** Amount, size, and softness.
- **Letterbox.** Bars for 2.39:1, 1.85:1, or a custom aspect, with a bar colour.
- **Scanlines.** Line density and strength, with optional CRT curvature.
- **Film Grain.** Amount, grain size, and colour or mono, changing every frame. Unlike the per-layer Grit effect, which drives grain from the audio, this is a steady grain over the whole frame; share Grit's noise code where it fits.

Each needs tests, the changelog, the guide's Finishing touches (Post-FX) section and Post-FX tab list, and help.

---

## Theme follow-ups

Settings > UI > Theme picks the live `Palette` in [cleave/viz/theme.py](../../cleave/viz/theme.py). The built-ins are Ultraviolet (the default), Chocolate, Mint, and Daylight (light); user theme files in the data folder's `themes/` add more ([cleave/viz/user_themes.py](../../cleave/viz/user_themes.py)). Draw code reads `palette()` at draw time, and `palette_generation()` rebuilds caches that hold drawn pixels.

- **Colour-blind-safe built-in theme.** Hover (violet) and selection (blue) are hard to tell apart with red-green colour blindness, and the navigator on (green), solo (red), and lock (amber) icons have the same problem. Separate them by lightness too, not only hue.
- **Pointer colours.** `pointer_cursor.py` still draws the mouse pointer in fixed black and white.
