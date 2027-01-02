---
name: update-user-guide
description: >-
  Refresh Cleave's user guide (docs/user-guide/) and its screenshots
  against the current editor: capture every shot from a scripted editor run
  that quits by itself, launched in the background under a 2-minute hard
  limit, then crop, badge, and check the guide's text against what the
  editor shows. Use when asked to redo, refresh, or update the user guide,
  retake or add guide screenshots, or check the guide against the UI.
---

# Update the user guide

Screenshots come from the real editor, driven by a script inside the process: no clicking through a desktop, and no editor left running. Each run opens the editor on a copy of a project, plays through a list of steps, saves the window at each `shot`, and exits the moment its last step runs. A run takes 10 to 60 seconds.

Scripts live in [scripts/](scripts/). Everything below runs from the repo root, with `SK=.claude/skills/update-user-guide/scripts`.

## Rules that keep it fast

- **Always launch in the background** (`run_in_background: true`), never in the foreground. Wait for the completion notification, or with Monitor and an until-loop on the run's `exit` line. Do not poll with sleep.
- **Always wrap a run in `timeout 120`.** Two minutes is the hard limit for any one run. If a script needs longer, split it into several scripts.
- **Never launch the editor any other way** (no `python -m cleave play`, no desktop driving). The bare editor never exits, so the shell call blocks until its timeout: that is the multi-minute hang this skill exists to avoid.
- The harness also ends a run early when no frame is drawn for 30 seconds (`STALL_SEC`), printing every thread's stack. It uses faulthandler's C-level timer, which still fires when projectM or GL holds Python's lock. Exit 3, or a `Fatal Python error: Timeout` dump, means a stall; read the stack, fix the step, and rerun.
- `GALLIUM_DRIVER=d3d12` on every run, so WSL renders on the GPU rather than llvmpipe.
- The capture workspace is a copy. Never point the harness at the real data folder, and never save the project from a step.

## The run command

```bash
CAPTURE_DIR=<work> GALLIUM_DRIVER=d3d12 timeout 120 \
  /home/fernpa/anaconda3/envs/cleave/bin/python $SK/harness.py $SK/<steps>.py \
  > <work>/<steps>.log 2>&1; echo exit $? >> <work>/<steps>.log
```

Run it with `run_in_background: true`. Exit 0 with a `done N frames` line is success; 124 is the 2-minute limit; 3 is a stall; 4 is a step that raised (the log has the traceback). `<work>` is a folder in the session's scratchpad directory, never `/tmp` or the repo.

## Steps

1. **Find what changed.** `git log --oneline <last guide screenshot commit>..HEAD` (find it with `git log -3 -- docs/user-guide/images`), and the `## [Unreleased]` section of [CHANGELOG.md](../../../CHANGELOG.md). The guide text is kept current with each change (AGENTS.md), so expect mostly stale screenshots plus some drift; do not rewrite accurate sections. The guide is one page per area; [its README](../../../docs/user-guide/README.md) is the contents.
2. **Set up the workspace**: `bash $SK/setup_capture.sh <work> buttercup-24`. It makes two projects of one song, both marked up: `buttercup`, a new full mix project, which the guide leads with and most scripts open, and `buttercup-24`, a new stem project on the named project's stems, for the stem shots (a script picks it with `PROJECT`). It also makes a config with the default layout and navigator settings, an 1800 x 1080 window, and first-run steps done, and a database with no favourites or tags.
3. **Tour the editor.** Run `shots_tour.py`, then `python $SK/sheet.py 'tour_*' 'menu_*'` (with `CAPTURE_DIR` set) and read the sheets. Compare each page, tab, menu, and help column with the guide, and note anything the guide gets wrong.
4. **Capture.** Run `shots_main.py`, `shots_pages.py`, `shots_curation.py`, `shots_placement.py`, and `shots_stems.py`, each in the background under its own `timeout 120`. Two can run at once, each on its own copy of `<work>`. For the new project dialog, run `shot_new_project.py` by itself, in place of the harness and its steps file. Review them with `sheet.py`. For curation, copy the best of `curation0` to `curation3` to `out/curation.png`.
5. **Fix and rerun.** Coordinates in [scripts/common.py](scripts/common.py) and the step scripts assume the current layout; when a shot misses (wrong row, menu closed, nothing selected), take a probe shot, read the new position from it, and rerun only that script. Add a step script for a new screenshot rather than lengthening one past 2 minutes.
6. **Crop and badge**: `CAPTURE_DIR=<work> python $SK/finish.py` writes every image in `CROPS` to `docs/user-guide/images/`, and draws the numbered badges on `editor-overview.png`. Read the overview to check the badges sit on empty space and match the key under it in [the guide's README](../../../docs/user-guide/README.md) and the numbered list in [the-editor.md](../../../docs/user-guide/the-editor.md); move `BADGES` if not. Add new images to `CROPS`.
7. **Update the text.** Fix what the tour showed, follow [documentation-style.md](../../rules/documentation-style.md), place new images where they help a reader find something, and update captions and any "in the screenshot" references. Update [README.md](../../../README.md) wherever it describes what changed.
8. **Check** the guide: every `images/` reference exists, no image is unused, every link between pages and every `#anchor` matches a heading, the contents in the README list every page and its `##` headings, and every page is ASCII only.
9. **Report** shots you could not retake, and any editor bugs found along the way (add them to [docs/dev/todos.md](../../../docs/dev/todos.md) under Bug Fixes when the user asks). Do not commit unless asked; run `scripts/version_badge.py` before a commit.

## Writing steps

A steps module sets `STEPS`, a list of tuples (the full list is in the harness docstring). [scripts/common.py](scripts/common.py) has helpers:

| Helper | What it does |
| --- | --- |
| `setup(t)` | Wait for the project, pause, show help, seek to `t`, clear the warning toast. Start every script with it. |
| `opened(node_id)` | Select a navigator row and open its page. Ids are listed in its docstring; layer slots (`layer_3`) are the YAML names, not the stack order. |
| `run(command_id)` | Run a menu or inspector command, such as `project.render` or `timeline.generate` (ids in `cleave/viz/commands.py`). |
| `menu(name)` | Open a menu bar menu by clicking its title. |
| `full_mix_show(t)` | `setup(t)`, then the arrangement of "A good first project" in the guide: one visualizer with a preset for each section, and a second for the busy ones. Use it for any shot of the full mix project. |
| `generate()` | Generate a timeline, with the strip showing. |
| `strip_open` | Show the strip, in case the saved preference hides it. `generate()` calls it. |
| `click_clip(slot, sec, button)` | Seek into the clip nearest `sec` on a layer's strip row, whether the clips are its own or its stem's, and click (1) or right-click (3) it. Generated timelines are random, so never click a fixed point on the strip. |
| `best_of(name, go, times)` | Try `go(t)` at each time and stay at the one with the most colourful preview. |
| `preview_cards` | Hold the credits on screen. |
| `clear_toast` | Dismiss the warning over the preview. |
| `ESC`, `MENU_X` | Close a menu or dialog; the menu title positions. |

Prefer a `call` into controls (`run`, `opened`, `seek`) over clicking at coordinates; it survives layout changes. Use clicks for menus, context menus, and hover. Wait a few frames after each action (`("wait", 10)` to `("wait", 60)` for a preset load) before a `shot`.

## Known quirks

- `build_show` in `common.py` names its presets, from Cream of the Crop, so the shots look alike from run to run. `best_of` picks the most colourful moment.
- Click a marker on the time ruler and the keys go to the Song Markers page. Click a clip before sending the strip a key such as Ctrl+K.
- A projectM warning toast from the project's presets can sit over the top of the preview, and a seek that loads a preset can bring it back; `setup()`, `generate()`, and the overview step dismiss it.
- The project remembers whether the Mixer's audio line shows; check the shot rather than toggling it blindly.
- Curation mode asks to save when the project has unsaved changes, so `shots_curation.py` makes none before it.
- Audio is silent (the mix player is stubbed), so audio meters read empty in every shot.
