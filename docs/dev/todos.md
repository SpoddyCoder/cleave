# Todos

Must-do items for Cleave. Everything else is iterative enhancements or listed in [roadmap.md](roadmap.md).

---

## Finish layers and clips

What is left of the [layers and clips proposal](plans-completed/layer-visibility-proposal.md). All five phases are built and checked in the editor.

- **Retake the user guide screenshots.** Most are from before phases 2 and 4. They show the Overlay section, the opening and closing cards, eye icons on the strip, **Override visibility**, Clip Cuts, and stem names in capitals, and the text page from before it was [split into four](plans-completed/text-layer-pages.md). Use the `update-user-guide` skill. Its scripts have been brought up to date but not run since, so expect to fix some. Rename `overlay-card.png` while there, in the guide and in the skill's scripts.
- **"6 clips on 3 layers" should say visualizers.** It is the inspector's title with clips selected on several visualizers (`timeline_row_title` in `cleave/viz/navigator.py`). Only visualizers reach it, so it is the one title that missed the new words. `docs/user-guide/clips.md` quotes it, and two tests check it.

## Bug Fixes

Outstanding bugs and issues.

- **High priority: the preview dims while a project render runs.** The preview holds its last frame during a render, but Post-FX, the Washout Guards, and text are applied to that held frame again on every tick, so it slowly darkens and its effects build up. In a test, average brightness fell from 0.71 to 0.61 after 120 ticks. The rendered file is not affected. `LiveFrameLoop.render` in `cleave/viz/live_frame_loop.py` calls `draw_live_overlay` while `project_render.busy`, and that calls `finish_content_frame` on the content texture, which is already finished. While busy, only present the held frame and draw the strip.
- **Split screen with invert on can leave a black region.** With three visualizers and **invert** on, turning the first one off leaves part of the frame black once the wipe ends: half of it in strips, bars, radial, and checker, and 72% in plasma. With the middle one off, or **invert** off, nothing is black. The likely cause is that inverting swaps regions by `layer_count - 1 - index` over every visualizer, so one that is off can take the region of one that is on. See `_active_channels` and the shaders in `cleave/gl_masked_compositor.py`, and `_apply_invert` in `cleave/split_mask.py`. `tests/cleave/viz/test_split_group_gl_integration.py` has a harness to test it with.
- **Text fades apply their opacity twice.** A text layer with the **fade** animation is drawn at the square of its fade, so halfway through a linear fade it shows at 25%, not 50%. `live_text_alpha` returns the fade, and `composite_card_with_alpha` in `cleave/viz/text_cards.py` multiplies it by `panel_alpha`, which is the same fade. Apply it once. This changes how fades look in existing projects, so it needs a changelog entry.

## Editor

- **Three help texts are out of date.** The user guide already describes these correctly; only the help column is wrong.
  - Timeline strip: the Esc entry says "close timeline", but Esc returns focus to the navigator and leaves the strip open. In `cleave/viz/help_content.py`.
  - **Presets > Screening**: says **Screen presets** is at the foot of the page; it is at the top. In `cleave/viz/row_specs/settings.py`.
  - **Import Cleave favourites**: lists the packs the favourites come from but leaves out Cleave Presets. In `cleave/viz/row_specs/settings.py` (`PRESETS_IMPORT_FAVOURITES`).

## Check the split screen group

The [split screen group](plans-completed/split-group.md) is built, both steps. These checks are left.

- **Washout Guards, by eye on real songs.** Try a visualizer over the split screen, then one behind it with the split blended. A bright split must not hold that visualizer down, and highlight rolloff and chroma boost on the finished picture must not dull the regions. If either looks wrong, limit the guards to per layer while split screen is on.
- **Wipes, by eye**, as a visualizer joins or leaves the split while the song plays.
- **The Split screen card on the Mixer**, in the editor.
- **An HDR render with the split blended** over a layer behind it, with hard and feathered regions. The tests cover blending only at normal precision.
- **Frame rate on a real project at 4K**, in the preview and a render. Only flat test layers have been timed: an ordinary split cost the same as before.

## Lyrics

Lyrics are a text layer with one clip for each line. What is left is a quick way to get a song's words in and timed. From the [text layers plan](plans-completed/text-layers-plan.md). Ship the first two together, since pasted lyrics are little use until they are timed.

### Paste lyrics

- **Paste lyrics...** is a button on the text layer's own page (its Main tab), under **Clips**. It is not an item in the Add layer menu, which offers only Visualizer and Text. Settle first whether it fills the open layer or adds a new one, since the rest of this list was written for a new one. It opens a dialog with a large text box, and Confirm makes a text layer named Lyrics, at the back of the text layers like any other. It is a text layer like any other, not a type of its own. Like Text, it can be added during a take and while the timeline is locked. The dialog's text box must take a pasted song's worth of lines, scroll, and wrap; check what the Add text dialog's box already does first.
- Each line becomes a clip. Blank lines and section headings such as `[Chorus]` are skipped, and the dialog says how many lines it will add.
- Lines are spread evenly from the playhead to the end of the song. They are real clips from the start, so there is no separate "untimed" state to store or show.
- **Edit lyrics** on the text layer's own page (its Main tab), under **Clips** beside Add clip, opens the same dialog with the current lines. If the number of lines is unchanged, each keeps its time. Otherwise, matching lines keep theirs, and new ones share the gap between their neighbours. If there is no gap, the line before gives up half its time. The layer's lock and the timeline's lock both refuse it, as they do any change to its clips.
- The clips it makes start centred near the bottom, wrapped, with no background, and with a short fade. Lines added later take the look of the line before.

**Done when** pasting a full song's words gives an editable text layer in one undo step, with accents and non-Latin text either drawn or reported as missing from the font.

What was found while building text layers:

- The bundled font, DejaVu Sans Mono, has Latin, Greek, Cyrillic, Arabic, and music notes. It lacks Hebrew, Devanagari, Thai, Chinese, Japanese, Korean, and emoji. There is no fallback to another font, so those draw as boxes, and the dialog has to report them.
- `font.metrics` does not report a missing character: it returns the size of the box. To find one, compare how it draws with how a character no font has, such as U+10FFFF, draws.
- A null character cannot be drawn at all, and a tab may draw as a box. The dialog should strip the first and turn the second into a space.

### Tap timing

- **Tap timing** on the text layer's page, under **Clips**, starts playback a few seconds before the selected clip, or at the start of the song with none selected. A panel shows the current line, the next line, and the keys.

| Key | Does |
| --- | --- |
| Enter | Start the next line, and end the one before |
| C | Clear the screen, for an instrumental break |
| Backspace | Undo the last tap and jump back to just before it |
| Space | Pause or play |
| Esc | Finish and keep the taps so far |

- Tap times come from `tap_sec`, so the user's tap latency setting applies. Placement snap does not, since singing rarely lands on the grid.
- The last line ends at C, or after the average length of the tapped lines.
- Stopping early spreads the lines not reached over the time left. Lines before the starting clip never move.
- The whole pass is one undo step. While it runs it owns the keyboard, as tap latency calibration does, and recording a take is off. It changes clips, so the layer's lock and the timeline's lock refuse it, and it waits for a take to stop.

**Done when** a user can time a song in one play through, fix the second half in another pass without touching the first, and undo either.

### After that

- Import and export timed lyric files (`.lrc`).
- Highlight each word as it is sung, inside a line's clip.
- Time lines from the vocal stem. Its loud and quiet parts could suggest line starts without speech recognition.
- Measure six text layers in a 4K render. Each panel is uploaded on every frame, changed or not, at about 1 ms for a line. If that is too slow, keep a texture for each text layer and upload only when its text changes.

## Backlog

Agreed, but not part of the work in hand.

- **Undo for adding and deleting visualizers.** Follows [phase 4 of layers and clips](plans-completed/layer-visibility-phase-4.md). Undo covers both for text layers but neither for visualizers, which stands out once they share a list. `EditSnapshot` in `cleave/viz/edit_history.py` does not hold which visualizers there are. Bringing back a deleted one also means rebuilding its live projectM layer (`LayerManager` in `cleave/viz/wiring.py`), its preset list, and its clips.
- **Measure frame times with layers on both sides of the Post-FX line.** The [free layer order plan](plans-completed/free-layer-order.md#performance) asked for this and no result was recorded. Use eight visualizers and three text layers, some of each above the line, and compare with the commit before the change (`0d831ab3`). A large slowdown means a mistake in the GL state handling.
- **Investigate opacity on a cover visualizer.** The **cover** blend mode works out how much a pixel hides from its brightness after opacity, as [the plan](plans-completed/free-layer-order.md#part-3-the-cover-blend-mode) says. So a bright shape at 50% opacity still hides everything behind it but turns dark, and a white shape fading in over white text dips to mid-grey halfway. The alternative is to measure brightness before opacity and multiply the cover by opacity, so the visualizer turns see-through evenly, as **solid** does. Nothing changes at 100% opacity. Try both on real presets, with clip fades and soft edges, which act as opacity does. The shader is `_COVER_BLEND_FRAG` in `cleave/gl_post_process.py`; the **cover** entry in `docs/user-guide/mixer-and-split-screen.md` describes the current behaviour.
