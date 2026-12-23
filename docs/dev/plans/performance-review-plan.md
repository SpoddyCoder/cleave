# Performance review and remediations plan

Covers the "Performance review and remediations" item in [todos.md](../todos.md): the editor at large window sizes, the Mixer meters, and the freeze smoke test of the shell.

**Targets**

- Maximised 5120x1440 within 1-2 fps of 1920x1080 on the same project, with the picture rendered at the same size in both (see [Compare like with like](#compare-like-with-like)).
- The Mixer page within 1-2 fps of the other pages.
- No visible change to the picture, the meters, or offline render output.

**Rule for every fix:** measure, change one thing, measure again. Keep the change only if F3 shows the gain on Windows.

---

## What we know already

Measured on the dev machine (WSL) on 2026-12-23. Shell times come from a repaired scratch copy of [bench_shell_frame.py](../../../scripts/bench_shell_frame.py), which has no projectM, compositing, or timeline strip. They show how cost scales. They are not Windows frame times.

| Question | Result | Effect on the plan |
| --- | --- | --- |
| Does the ImGui build grow with window size? | No. 4 layers, first layer's page: 2.49 ms at 1920x1080, 2.48 ms at 5120x1440. Same pattern with 8 layers, on the Mixer, and on Preset List. | Row work is not a window-size fix. Confirm on Windows. |
| Does it grow with list length? | Yes, about 0.06 ms per row. Preset List with 5 / 20 / 100 / 250 entries: 2.4 / 3.3 / 8.3 / 17.6 ms. | Skipping off-screen rows is worth doing for long lists. |
| Is the Mixer's audio RMS expensive? | No. 6-11 microseconds per layer, including the PCM slice. | Drop the strided slice idea. |
| Would a smaller grid or a mip level help the light meters? | Unlikely, from reading the code. The shader takes one sample per grid cell, so a layer costs 144 samples at any texture size. Building mips would add work. | Drop both ideas unless GPU timing says otherwise. |

Also found in the code:

- **Borderless fullscreen exists.** F11 and Ctrl+F use SDL desktop fullscreen (`LoadingWindow.toggle_fullscreen`). What is left is to measure it, not add it.
- **Vsync looks off already.** Cleave never sets it, and SDL reports a swap interval of 0 on the dev machine. F3 now shows it, so confirm on Windows; a driver or desktop setting can still override it.
- **`Flip` cannot be read on its own.** F3 times the CPU only, so GPU work from any section can show up as a wait in `Flip`, or in the first call that needs a result.
- **The Mixer meters row undercounts.** The Output card's 64x36 grid runs inside `finish_content_frame`, so its cost lands in Composite, post-FX.
- **The Mixer adds a second GL state save and restore each frame.** `MixerMeters.update` opens its own `GlPostProcess.batch()`, apart from the one in `finish_content_frame`. Each save makes about 16 `glGet` calls, which can force a sync on some drivers.
- **Each meter has one pixel buffer, read a frame later.** If the GPU runs more than a frame behind, `readback.read()` waits.

### Compare like with like

The live picture is sized to the preview area, up to the project resolution (`live_content_size`). A bigger window therefore renders more projectM pixels at every quality except `output`. That is chosen quality, not overhead.

Use preview quality `output` for the target comparison, so both windows render the project resolution. Record the usual quality too, and report that difference separately.

---

## Phase 1: Make the measurements trustworthy

**Status: built.** Not yet seen running in the live editor or on Windows. F3's timing costs about 0.16 ms of CPU per frame on the dev machine (0.6 fps at 60), not counting drawing the panel.

1. **Repair the benchmark.** It fails in two places: it never calls `use_preset_root()`, and it fills `preset_list` with strings instead of `PresetListEntry`. Add a small smoke test so it cannot go stale unnoticed.
2. **Show the conditions on the F3 panel:** window size, preview size, content size, and swap interval (`SDL_GL_GetSwapInterval`, bound in [sdl_window.py](../../../cleave/viz/sdl_window.py)).
3. **Add GPU times to F3** for layers, composite, Mixer meters, and ImGui render. Timestamp queries wait in a short queue and are read only once finished. One frame in three is timed, only while F3 is on ([gl_timer.py](../../../cleave/gl_timer.py)). Under WSL the driver's clock never moves, so the column reads "GPU n/a".
4. **Split the Mixer cost:** time every `readback.read()` as its own Readback wait section, and count the Output card's grid under Mixer meters.

Files: [overlay_profiler.py](../../../cleave/viz/overlay_profiler.py), [profiler_panel.py](../../../cleave/viz/profiler_panel.py), [gl_post_process.py](../../../cleave/gl_post_process.py), [app.py](../../../cleave/viz/app.py), [frame_finish.py](../../../cleave/viz/frame_finish.py), [bench_shell_frame.py](../../../scripts/bench_shell_frame.py).

**Done when:** the benchmark runs, F3 shows CPU and GPU times, and turning F3 on does not itself move the frame rate by more than about 1 fps.

## Phase 2: Record the Windows baseline

Needs the Windows machine and its 5120x1440 display. Use buttercup, the same song position, and the timeline open. Let each case settle for 10 seconds, then take a screenshot of the F3 panel.

- Use a frozen dev build. A checkout runs an extra `glGetError` after each PyOpenGL call, which the freeze turns off ([gl_error_checking.py](../../../cleave/gl_error_checking.py)), so the two are not comparable.
- A section's GPU time includes any time the GPU sat idle waiting for the CPU. If it is close to the CPU time of the same section, treat it as an upper bound.
- Readback wait covers the visual limiter as well as the meters. Compare it with the Mixer page closed.

| Case | Window | Quality | Page |
| --- | --- | --- | --- |
| 1 | 1920x1080 | output | Layers |
| 2 | Maximised | output | Layers |
| 3 | Full screen editor (F11) | output | Layers |
| 4 | Play full screen (Ctrl+F) | output | none |
| 5 | 1920x1080 | output | Mixer |
| 6 | Maximised | output | Mixer |
| 7 | 1920x1080 | usual | Layers |
| 8 | Maximised | usual | Layers |

Repeat cases 1 and 2 at the end. If they differ from the first pass by more than 1 fps, the readings are too noisy to judge a 1-2 fps target: use a longer `CLEAVE_OVERLAY_PROFILE_INTERVAL`.

**Done when:** the numbers are in a results table at the end of this file.

## Phase 3: Fix the Mixer meters

**Status: built.** Still to be confirmed on Windows with cases 5 and 6. For a true "before" there, use a build of `70220bbc`, which has the new F3 and the old meters.

Cost added per frame, measured on the dev machine with 1920x1080 16-bit layers:

| Layers | GPU load | Before | After |
| --- | --- | --- | --- |
| 4 | light | 2.3 ms | 0.95 ms |
| 4 | heavy | 2.2 ms | 0.9 ms |
| 8 | light | 4.0 ms | 1.1 ms |
| 8 | heavy | 4.0 ms | 1.2 ms |

Nearly all of the old cost was CPU time: each layer had its own pass and pixel buffer read, about 0.5 ms each. At 40 fps, four layers now cost about 1.5 fps instead of 3.5.

What changed:

1. **One readback for everything.** Every layer's grid and the Output card's are drawn into one small texture and copied once ([gl_meter_grids.py](../../../cleave/gl_meter_grids.py)).
2. **No extra GL state save.** They are all sampled inside the `finish_content_frame` batch, where the Output card already was.
3. **No waiting.** Three pixel buffers with fences. If nothing has finished, the light meters carry on towards their last reading.

These came to one change, so they were measured together, not one by one.

**The visual limiter is separate and unchanged.** It still reads exactly one frame late, waiting if it must, so offline renders stay repeatable.

**Not done:** sampling less often. The target looks met without it, and it could miss short flashes. Come back to it only if Windows says otherwise.

## Phase 4: Fix what grows with window size

Choose from the Phase 2 numbers. Do only the rows that apply.

| What the baseline shows | Do this |
| --- | --- |
| Maximised is slow, F11 is fast | The desktop compositor is the likely cost. Look at how the maximised window is presented; if it cannot be fixed, recommend F11 in the user guide. |
| Frame rate snaps to fractions of the refresh rate | Vsync is on. Add the vsync setting below. |
| Composite or Layer render GPU time grows at `output` quality | Unexpected, since the content size is fixed. Trace that section before changing anything. |
| ImGui render GPU time grows | Look for overdraw: large translucent panels and full-window fills. |
| Strip compose or Strip upload grows | Check the upload counts. Full uploads during plain playback mean the static panel cache is missing. |
| ImGui build grows | Profile that page on Windows. The dev machine shows no growth. |
| Only the `usual` quality cases differ | The extra cost is picture size. No fix; explain preview quality in the guide. |

**Vsync setting, only if the numbers call for it.** Settings > General, `editor.vsync`, on / off, applied live through `SDL_GL_SetSwapInterval`, with a toast if the driver refuses. Follow the `change-touchpoints` skill, and update the changelog, README, and user guide in the same edit.

## Phase 5: Skip off-screen rows in long lists

Justified by list length, not window size, so it does not wait for Phase 2.

1. Profile Preset List at 100 entries to split the cost between building rows (`build_inspector_rows`) and drawing them (`InspectorPanel.draw_row`).
2. For a row fully outside the scroll area, reserve its exact height and skip its text, value, and buttons.
3. Always draw the row that is selected, being dragged, or being edited, so scroll follow, reordering, and text entry keep working.
4. Cache fitted text only if step 1 shows it still matters. Key it on text, width, and UI scale.

Main risk: a wrong reserved height makes the list jump while scrolling. Test one, two, and three-line rows, dividers, and headings at 100% and 200% UI scale. Check keyboard stepping, right-click, Shift+F10, and drag past the edge of the list.

**Done when:** 250 entries cost within 1 ms of 20 entries in the benchmark.

**Status: built.** `InspectorPanel._draw_rows` leaves out preset list entries that are out of view, and one spacer takes up the height of each run of them. Only those rows are skipped, since no other inspector list grows long; they are all two lines tall. While the mouse holds any item, every row is drawn, so a reorder drag costs what it did before.

At 100 entries, drawing was most of the cost. Once hidden rows were skipped, the rest was per-frame bookkeeping over whole lists: the unsaved changes check, preset marks and tags, and the row objects. Those are now kept per list. Fitted text is not cached (step 4), since only visible rows fit any.

ImGui build time, benchmark with four layers that each hold the list:

| Entries | Before | After |
| --- | --- | --- |
| 20 | 3.3 ms | 2.4 to 2.6 ms |
| 250 | 17.6 ms | 3.3 to 3.4 ms |

Tests cover row positions at three scroll offsets and 100%, 150%, and 200% UI scale, keyboard focus on a hidden entry, and a reorder drag. Still to check by hand in Phase 6: wheel scrolling, right-click, Shift+F10, and dragging past the edge of a long list.

## Phase 6: Verify and close out

1. Repeat the Phase 2 cases and add an "after" column to the results.
2. Run the full unit suite and the GL integration tests, since the frame path is shared with offline render.
3. Render a short clip before and after, with the limiter on, and compare decoded frames.
4. Smoke test a Windows freeze by hand:
   - every menu, including the Preview quality submenu
   - context menus on the navigator, inspector, strip, and preview
   - Menu key and Shift+F10
   - high DPI display scaling, and moving between displays if there are two
   - UI scale 200%
   - maximise, restore, F11, and Ctrl+F
   - F3 on and off, and the Mixer page
5. Add changelog bullets for user-visible gains, remove the item from [todos.md](../todos.md), and move this plan to `plans-completed/`.

---

## Order and dependencies

- Phase 1 comes first.
- Phases 3 and 5 can follow straight away and are independent of each other.
- Phase 4 waits for Phase 2.
- Phases 2 and 6 need someone at the Windows machine.

## Out of scope

- projectM's own render cost and preset choice.
- Changing the preview quality levels.
- Offline render speed.

## Results

To be filled in from Phase 2.
