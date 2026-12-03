# Todos

Must-do items for Cleave. Everything else is iterative enhancements or listed in [roadmap.md](roadmap.md).

---

## Bug Fixes

Outstanding bugs and issues.

- **Flaky strip test.** `tests/cleave/viz/test_preset_schedule.py::test_the_strip_draws_names_and_redraws_when_they_change[projectm]` failed once in a full suite run (2026-11-28, during preset checks phase 1) and passed on its own and in two later full runs. Likely timing or shared state between tests. Find the cause and make it deterministic.

---

## Backlog

In priority order. The ImGui shell refactor is done; its plans, design page, and stills are in [plans-completed/](plans-completed/) (`menu-overhaul-*`, `action-buttons-and-dialogs-plan.md`, `context-menus-plan.md`).

1. **Performance review and remediations.** Profile the editor at large and maximised window sizes and fix what grows with window area. The frame timer (F3), the strip's incremental compose and the per-frame fixes from [plans-completed/architecture-performance-review.md](plans-completed/architecture-performance-review.md) are done. What is left: on Windows, record F3 sections at 1920x1080 and maximised 5120x1440 on the same project, then, if `flip()` dominates, add borderless fullscreen and an explicit vsync setting, and if the ImGui build grows with window height, cache fitted row text and skip rows scrolled out of view (phases 3 and 4 of [plans-completed/large-window-performance-plan.md](plans-completed/large-window-performance-plan.md)). Target: the maximised window within about 1-2 fps of 1920x1080. Include the PyInstaller freeze smoke test of the shell (menus, context menus, Menu key, high DPI, UI scale 200%).
2. **Mixer meter performance.** The Layout > Mixer audio and light meters (`cleave/viz/mixer_meters.py`, called from `app.tick_frame_core`) cost about 5-7 fps on buttercup (about 40 fps without them, so 12-15%), only while the Mixer page shows. Read the F3 Mixer meters row first to see whether the time is CPU or a GPU stall. Then try, measuring each: run the light meter at 10-15 Hz instead of every frame, or one layer per frame in turn; draw every layer's grid in one pass into one small texture and read it back with a single `read_into`, instead of one pass, external texture lookup, and readback per layer; check whether `readback.read()` a frame later still waits on the driver (a ring of two or three pixel buffers would hide that); sample a smaller grid, or a mip level; and take the audio RMS from a strided slice of the PCM. Target: the Mixer page within about 1-2 fps of the other pages.

---

## Timeline follow-ups

Rich cue levels, per-cue blend/role, stem conductor, visual limiter, and manual timeline-opacity nudges are shipped (see [plans-completed/improved-timeline-presets.md](plans-completed/improved-timeline-presets.md)).

The strip edits clips (move, trim, split, cut in and cut out), and record keeps authored levels: [plans-completed/timeline-clips-plan.md](plans-completed/timeline-clips-plan.md), finished. Still open from that plan:

- **Bulk command names.** Snap cues, Snap cues to markers, and Set cut type on cues act on clip edges now; rename them for consistent wording.
- **Multi-select, ripple delete, and copy/paste of clips.**

Generate timeline was rebuilt around song sections and intensity: [plans-completed/section-intensity-and-recall.md](plans-completed/section-intensity-and-recall.md). Still open:

- **Recall repeated sections.** A Generate option, off by default, so a section type that comes back looks like its first time.
  - **Dialog:** field `repeated sections`, after density, with **new each time** (default), **same look**, and **same look, building**. Both modes, session only, hidden when no section type comes back. When no layer will change presets on each clip, the option help says only the layers come back.
  - **What comes back:** which layers play, their timing, roles and blends, and presets on each-clip layers. Intensity is not matched: a recalled part uses its own marker's intensity and `LEVELS` row, so an intensity change still shows. **Building** adds one layer per recall within the intensity bounds, unless that marker's intensity is not normal.
  - **Matching:** a run is one or more back-to-back markers of one type (a `Part` run from `section_parts`). The first run of a type is the source, and later runs recall it part by part, by position in the run. A part with no source part is planned fresh and becomes a source. Plain markers never recall. Timing maps by bar offset from the part start: a shorter target truncates, a longer one loops the source, and with no bars it maps by seconds.
  - **Where:** a small `cleave/timeline_presets/recall.py` holds the `(source Part, target Part)` pairs and the bar-offset time map, used by both modes. In `plan_timeline`, a recalled part copies its source's `Target`s (phrase offsets by bars, active layers, lead, rank order, roles when the conductor is on); levels come from its own intensity; then `weave` runs as usual so spacing and crossfade rules hold. `weave._place_preset_changes` mirrors the source's recasts at markers and mapped bar offsets. Split mode copies section-level counts and swaps the same way.
  - **Presets:** after `PresetListController.repopulate` and `deal_list_onto_clips`, give the k-th switching clip of each recalled part the k-th preset of its source, by order rather than time (snap moves edges), then rebuild `preset_list` as clip order plus spares so `sync_each_clip_layers` leaves it alone. This stays inside the Generate edit, so undo and rollback cover it; `on_repopulate` needs the pairs. With preset list on use current list, this reorders the list but never changes which presets are in it.
  - **Verify:** equal, shorter, and longer parts; runs of different lengths; off-grid markers; no bars; a source past the last bar. Building stops at the bounds and an explicit intensity beats it. Recalled clips get the source's presets, undo restores, locked layers refuse, and other layers are untouched. Rerun the brightness and pacing rules in `tests/cleave/test_timeline_plan.py` with recall on, and every dialog combination on a real project through the controller with the snap passes. Update the changelog, the guide (Generate and Song Markers), and help.

---

## Preview and render size

Presets can look very different at different render sizes (see [.claude/rules/projectm-render-size.md](../../.claude/rules/projectm-render-size.md) for the measurements). The editor renders each layer at its on-screen size, at least 256 px wide, and preview quality shrinks lower layers further, down to a quarter. Offline render uses the project resolution. So a small preview (panels, help, and the timeline showing) can show a preset blown out to white that renders dark at 1080p, and a 4K render can look far darker and sparser than a preview that looked right. *martin - starfield sectors* is mostly white at 640x360, mean luma 0.24 at 1280x720, and 0.04 (near black) at 3840x2160. Only **output** preview quality matches the render.

- **Decide how to make preview and render agree.** Options, roughly in order of preference:
  - **One projectM size for everything.** Render projectM layers at one fixed size for the preview, the render, and checks, such as a project setting defaulting to 1920x1080 (or the project resolution, capped), and scale the result to the window or the output frame. Preview and render then match by design, and a 4K render costs far less, at the price of a softer upscaled image. Preview quality would then trade speed for a known mismatch and should say so in its help. The preset check size should follow this size, with a recalibration.
  - **Default preview to output size** where the machine keeps up, and fall back with a notice when it does not.
  - **Warn** in the preview (or the render dialog) when a layer's live size is far from its render size, so the user knows to check at output quality before rendering.
- Measure first: the cost of 1080p and 4K projectM layers on the Windows build, and how many presets in the 720p calibration sample change by more than a set amount between the preview sizes a typical window gives and 1080p / 4K.

---

## Preset check follow-ups

Load errors, too dark, and whiteout are built: [plans/preset-checks-plan.md](plans/preset-checks-plan.md) (render size and the 720p calibration under *Phase 3 as built*). Whiteout stays as it is: it flags blown-out white presets correctly at 720p.

- **Washout check.** A fourth render check, with its own blacklist folder, for presets that are pale and faded rather than white. Whiteout counts pixels above 0.92 luma, so it misses them. Measured at 720p over 5-30 s, three presets that strict whiteout caught at 320x180 and the user counts as washed out:
  - *Flexi, Phat, Zylot + Eo.S - work with lines of code*: near-white with fine grey linework. Mean luma 0.92, 73% of pixels above 0.92 (never reaches 85%), 94% above 0.75, saturation 0.01.
  - *Rovastar - Solarized Space*: a pale pinkish-grey field with blobs. Mean luma 0.70-0.75, about 5% above 0.92, saturation 0.05.
  - *Hexcollie, Flexi + Adam - Julian Sploosh*: grey-purple haze. Mean luma 0.40-0.52, nothing above 0.92, saturation 0.11-0.15. Borderline: more dull grey than pale, and catching it risks catching many grey presets.

  Both measurements were the same across two runs. *shifter - brain coral* (pure white) is a whiteout and stays one. A frame is a candidate for washed out when it is bright overall, low in colour, and low in contrast: for example mean luma above a level, mean saturation (max minus min channel) below one, and luma spread below one, held for a run of seconds like whiteout. Calibrate the way the plan's 720p calibration did (500 random Cream of the Crop presets, 30 s each, per-sample stats at 10 fps), recording mean luma, mean saturation, and luma standard deviation, then look at presets near each cut by eye. Related: the "flat image" idea in the plan (1 of 496 at 720p, *Goody - Aurora Totalis*) may fold into this. On WSL, run checks with `GALLIUM_DRIVER=d3d12`, or they render in software.
- **Clearer check controls.** *too dark strictness* and *whiteout strictness* (lenient / normal / strict) are hard to read: the word does not say which way blacklists more, or what is measured, and three steps leave no way past strict. Replace them with controls that state the measure:
  - **Whiteout:** `whiteout when` with a percentage, such as **85% white**: blacklist a preset that stays at least this share of the frame white. Steps of 5% (1% on the large step), about 70-99%; lower blacklists more. Calibration at 720p: 95 / 90 / 85% blacklist 0 / 2 / 3 of 496 presets, 80% adds 1 and 75% adds 2, and below about 80% presets with bright phases start to count (*Beat it up AdamFX REMIX 2 ...*). Default 90%.
  - **Whiteout duration:** an optional second row, `for`, such as **5 s** (about 2-10 s), the run that fails a preset (`WHITE_RUN_SEC`). Shorter catches presets that go white often but not for long, and also ones that flash white. The 15 s render window has to stay at least skip (5 s) plus duration, so a longer duration costs scan time.
  - **Too dark:** its measure (the brightest 4x4 blocks' 99.9th percentile luma) does not read as a number. Use labels that say what each step catches, such as **near black / very dim / dim**, or a brightness percentage if that reads well in the inspector. At 720p the current levels blacklist 3 / 7 / 13 of 496; strict adds dim but readable presets (brightest level 0.16-0.21, such as *shifter - ice ripples*), so look at those before choosing the new steps.
  - Each value is in its check's `cache_key`, so changing it re-checks presets, and loosening it restores presets that now pass, as today. Rename the config keys (`whiteout_strictness`, `dark_strictness`) to match; update the inspector rows and help, `check-presets` and `reset-blacklists` help, the guide's *Checking presets for problems* and Settings sections, and the changelog.

---

## Stem audio into projectM

Presets are written for a full mix. Volume is not the gap: projectM's `bass`, `mid`, and `treb` are each band's level divided by its own long-term average (`m_current / m_longAverage` in libprojectM `Audio/Loudness.cpp`, about a 4 s decay), so a constant gain on a quiet stem cancels out and an RMS-based sensitivity boost would change nothing. Gain only changes raw-amplitude parts: waveform size and the spectrum arrays. What stems do lose:

- **Empty bands.** A vocal stem has almost no bass, so its `bass` is near-silence over a near-silence average: noise, not "low".
- **Silence gaps.** When a stem drops out, the long average collapses, so on re-entry the relative values spike for a few seconds. In long silence the average falls below 0.001 and the value snaps to 1.0, so the preset idles at a fake "average" instead of going quiet.
- **Cross-band behaviour.** A bass stem drives only bass-linked motion. Mostly the point of Cleave, not a loss.

Work, in order:

1. **Measure.** Replay projectM's band maths in numpy (6-band split of the spectrum, the attack/decay rates in `Loudness::UpdateBandAverage`) on one project's mix and stems, and plot `bass` / `mid` / `treb` per stem against the mix. Confirm the empty-band noise and re-entry spikes before building anything.
2. **Beat sensitivity is not what it says.** `projectm_set_beat_sensitivity` stores a value nothing in our libprojectM reads. Cleave's own effect is a PCM pre-gain in `ProjectMInstance.feed_pcm` ([cleave/projectm.py](../../cleave/projectm.py)), which by the normalisation above does not change `bass` / `mid` / `treb`; it only scales waveforms and, above 1.0, pushes samples past +/-1. Drop the dead native call, then either rename the control to what it does (waveform gain, clamped) or make it change reactivity for real, such as expanding or compressing dynamics around the running average.
3. **Per-stem level normalisation.** Measure each stem's loudness once at separation time, store a gain, and apply it when feeding projectM, so stem waveforms draw at a size close to the mix's. Clamp to +/-1.
4. **Mix blend per layer.** A layer setting that feeds the stem plus a share of the full mix (about 0-30%, default 0). Fills empty bands and silence gaps so presets behave more as written, under the user's control.
5. **Silence gate.** When a stem is truly silent, keep the long average from collapsing (hold it, or feed clean silence and hold the layer), so re-entry does not spike. Compare against the blend, which may make this unnecessary.

User-visible steps need the changelog, guide, and help updates.

---

## Theme follow-ups

Settings > UI > Theme picks the live `Palette` in [cleave/viz/theme.py](../../cleave/viz/theme.py). The built-ins are Ultraviolet (the default), Chocolate, Mint, and Daylight (light); user theme files in the data folder's `themes/` add more ([cleave/viz/user_themes.py](../../cleave/viz/user_themes.py)). Draw code reads `palette()` at draw time, and `palette_generation()` rebuilds caches that hold drawn pixels.

- **Colour-blind-safe built-in theme.** Hover (violet) and selection (blue) are hard to tell apart with red-green colour blindness, and the navigator on (green), solo (red), and lock (amber) icons have the same problem. Separate them by lightness too, not only hue.
- **Pointer colours.** `pointer_cursor.py` still draws the mouse pointer in fixed black and white.
