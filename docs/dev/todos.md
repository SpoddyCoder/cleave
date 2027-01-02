# Todos

Must-do items for Cleave. Everything else is iterative enhancements or listed in [roadmap.md](roadmap.md).

---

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

## Third-party licences

The Windows zip and installer ship other people's libraries. projectM is LGPL-2.1, and a projectM maintainer has confirmed what that asks of an app that ships it: load it as a shared library, which Cleave does, and keep our own copy of everything needed to rebuild the DLLs, with directions for getting it from us. Pointing at the upstream repository is not enough, even with no changes.

### projectM, before 0.6.0

- **Check the published releases.** See whether any GitHub Release already has projectM source attached. This has not been looked at.
- **Put a complete source archive on each release**, next to the zip and installer. GitHub's own archive of the pinned commit is not complete: `vendor/projectm-eval` is a submodule and comes out empty. Ours needs:
  - projectM at the exact commit the DLLs were built from
  - the projectm-eval and GLM sources that build used
  - the [overlay port](../../packaging/windows/vcpkg-overlay/projectm/) and any vcpkg patches
  - build steps, including the vcpkg commit, which is not recorded today
- **Tell users where the source is**, in [NOTICE.txt](../../packaging/windows/licenses/libprojectM/NOTICE.txt), the README, and the release notes.
- **Credit projectM in Help > About Cleave** (`cleave/about.py`). The dialog shows Cleave's copyright, so add projectM's, its licence, and where the licence text is.
- **Say that the Commons Clause covers Cleave only**, not the third-party parts, in the README and wherever else the licence is described.
- **Ship the smaller notices.** `licenses/libprojectM/` has only the LGPL text. Add those for the code built into the DLLs, such as hlslparser, projectm-eval, GLM, glad, and stb_image.
- **Automate it.** The release workflow builds and uploads the source archive, and fails if its commit is not the one recorded for the DLLs. Add the vcpkg commit and the archive to the DLL steps in [dependency-updates.md](releases/dependency-updates.md).

**Done when** a user can get everything needed to rebuild the shipped DLLs from the same release page as the installer, and the installed app tells them so.

### Past releases

- v0.2.0 to v0.5.0 ship three different builds of the DLLs (v0.2.0 and v0.3.0 share one). Attach matching source to each release whose download stays up.
- The notices in v0.2.0 and v0.3.0 do not name a commit. Trace it, or consider withdrawing those downloads.

### Everything else we ship

- **FFmpeg.** The pinned build is GPLv3 and ships with its licence, but with no directions to its source. GPLv3 lets someone else host the source if clear directions sit beside the download. It must match the exact build and the libraries built into it, such as x264.
- **Python packages.** pygame-ce, soxr, and lameenc are LGPL, and some packages bundle other LGPL libraries, such as libsndfile. List what the Windows build contains, check that each licence file reaches `dist/cleave/`, and work out what source each one needs.

## Backlog

Agreed, but not part of the work in hand.

- **Undo for adding and deleting visualizers.** Follows [phase 4 of layers and clips](plans-completed/layer-visibility-phase-4.md). Undo covers both for text layers but neither for visualizers, which stands out once they share a list. `EditSnapshot` in `cleave/viz/edit_history.py` does not hold which visualizers there are. Bringing back a deleted one also means rebuilding its live projectM layer (`LayerManager` in `cleave/viz/wiring.py`), its preset list, and its clips.
- **Measure frame times with layers on both sides of the Post-FX line.** The [free layer order plan](plans-completed/free-layer-order.md#performance) asked for this and no result was recorded. Use eight visualizers and three text layers, some of each above the line, and compare with the commit before the change (`0d831ab3`). A large slowdown means a mistake in the GL state handling.
- **Investigate opacity on a cover visualizer.** The **cover** blend mode works out how much a pixel hides from its brightness after opacity, as [the plan](plans-completed/free-layer-order.md#part-3-the-cover-blend-mode) says. So a bright shape at 50% opacity still hides everything behind it but turns dark, and a white shape fading in over white text dips to mid-grey halfway. The alternative is to measure brightness before opacity and multiply the cover by opacity, so the visualizer turns see-through evenly, as **solid** does. Nothing changes at 100% opacity. Try both on real presets, with clip fades and soft edges, which act as opacity does. The shader is `_COVER_BLEND_FRAG` in `cleave/gl_post_process.py`; the **cover** entry in `docs/user-guide/mixer-and-split-screen.md` describes the current behaviour.
