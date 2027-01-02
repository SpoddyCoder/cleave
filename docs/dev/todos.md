# Todos

Must-do items for Cleave. Everything else is iterative enhancements or listed in [roadmap.md](roadmap.md).

---

## User guide: full mix first

Most people will use Cleave to cut and change Milkdrop presets over a song, with one or two visualizers on the full mix. The guide still mostly reads as if every project has four stems. The pages are correct for full mix projects; what is left is the order and the emphasis.

- Lead with a full mix project and one or two rows on the timeline: clips that turn each visualizer on and off, and a preset for each clip.
- Put stems after that, as the next step: separating a song later, visualizers that follow their stems, then four or more visualizers and split screen.
- Check the pages that assume four visualizers or stems, such as Timeline, Song markers and Generate, and Mixer and split screen.
- Retake the screenshots to match, starting with the editor overview, and add one of the new project dialog. Use the `update-user-guide` skill.
- Do the same for Getting Started in [README.md](../../README.md). The tagline stays.

**Done when** a new user can follow the guide from opening a song to a finished video without needing stems, and the stem workflows are all still there further on.

## Lyrics

Lyrics are a text layer with one clip for each line. **Fill with lyrics** turns a clip into a run of evenly timed lines. What is left is a quick way to fit them to the singing. From the [text layers plan](plans-completed/text-layers-plan.md).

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

- Stretch a group of selected clips to a new length, keeping their proportions. Until then, changing the length of a filled section means undoing, resizing the clip, and filling it again.
- Import and export timed lyric files (`.lrc`).
- Highlight each word as it is sung, inside a line's clip.
- Time lines from the vocal stem. Its loud and quiet parts could suggest line starts without speech recognition.
- Measure six text layers in a 4K render. Each panel is uploaded on every frame, changed or not, at about 1 ms for a line. If that is too slow, keep a texture for each text layer and upload only when its text changes.

## Backlog

Agreed, but not part of the work in hand.

- **Undo for adding and deleting visualizers.** Follows [phase 4 of layers and clips](plans-completed/layer-visibility-phase-4.md). Undo covers both for text layers but neither for visualizers, which stands out once they share a list. `EditSnapshot` in `cleave/viz/edit_history.py` does not hold which visualizers there are. Bringing back a deleted one also means rebuilding its live projectM layer (`LayerManager` in `cleave/viz/wiring.py`), its preset list, and its clips.
- **Measure frame times with layers on both sides of the Post-FX line.** The [free layer order plan](plans-completed/free-layer-order.md#performance) asked for this and no result was recorded. Use eight visualizers and three text layers, some of each above the line, and compare with the commit before the change (`0d831ab3`). A large slowdown means a mistake in the GL state handling.
- **Investigate opacity on a cover visualizer.** The **cover** blend mode works out how much a pixel hides from its brightness after opacity, as [the plan](plans-completed/free-layer-order.md#part-3-the-cover-blend-mode) says. So a bright shape at 50% opacity still hides everything behind it but turns dark, and a white shape fading in over white text dips to mid-grey halfway. The alternative is to measure brightness before opacity and multiply the cover by opacity, so the visualizer turns see-through evenly, as **solid** does. Nothing changes at 100% opacity. Try both on real presets, with clip fades and soft edges, which act as opacity does. The shader is `_COVER_BLEND_FRAG` in `cleave/gl_post_process.py`; the **cover** entry in `docs/user-guide/mixer-and-split-screen.md` describes the current behaviour.
