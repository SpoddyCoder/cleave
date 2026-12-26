# Todos

Must-do items for Cleave. Everything else is iterative enhancements or listed in [roadmap.md](roadmap.md).

---

## Bug Fixes

Outstanding bugs and issues.

- An offline render can freeze and still report success. One of 11 full-length renders (three at once, WSL, D3D12) repeated a single frame from 3:10 to the end, and the same stretch rendered again was fine. The graphics device was probably lost. Check for a lost OpenGL context during a render, and stop with an error instead of finishing a frozen video.

## Tests

Unit tests that touch real user data or depend on more than the code under test.

- Tests must never touch the real data folder. Set `CLEAVE_DATA` to a temporary folder once for the whole run, at the top of `tests/conftest.py`. A per-test fixture is not enough: the splash preset thread started by `open_loading_window` can outlive its test, and would go back to the real folder once the fixture is undone. Move the user config folder in `_isolated_user_config` to the same place for the same reason. The suite passes with `CLEAVE_DATA` set. Tests that reach the real folder today:
  - `cleave.db` and `presets/`: `test_open_loading_window_uses_first_launch_geometry`, `test_open_loading_window_fits_saved_size_to_desktop_and_maximises`, and `test_open_loading_window_sizes_for_a_simulated_screen` in `tests/cleave/viz/test_loading.py`. The thread can make a later test look responsible.
  - `projects/` (created if missing, then listed): `test_drives_listing_enters_a_volume` and `test_drives_listing_has_one_crumb` in `tests/cleave/viz/test_file_picker.py`, and `test_project_picker_closes_the_browser` in `tests/cleave/viz/test_preset_browser_controls.py`.
  - `models/` (created if missing): `test_write_demucs_stems_leaves_mix_mean_out_of_stems` in `tests/cleave/test_separate.py`.
  - `themes/` (user themes are loaded): 12 tests, mostly `test_run_*` in `tests/cleave/viz/test_app.py`.
- File picker tests list the real home folder: `test_new_project_starts_at_home_without_creating_projects` and `test_shortcut_focus_and_jump` in `tests/cleave/viz/test_file_picker.py`, and `test_click_shortcut_jumps` in `tests/cleave/viz/test_file_picker_surface.py`. Give them a temporary home.
- Tests can fail when files run in a different order. Graphics tests call `pygame.quit()`, but the font caches in `cleave/viz/overlay_primitives.py` and `cleave/viz/material_icons.py` keep fonts that no longer work. Five tests in `tests/cleave/viz/test_timeline_panel_cache.py` failed this way with "Invalid font". Clear both caches in `tests/conftest.py` when pygame restarts.
- About 220 graphics tests open visible windows, which can flash up on the desktop. Pass `pygame.HIDDEN`, as the other graphics tests do.
- `test_parallel_checkers_are_faster_than_one` in `tests/cleave/preset_screening/test_scan.py` compares real elapsed times, so it could fail on a busy machine. Check that jobs overlap instead.
- `tests/cleave/test_timeline_preset_mode.py` contains no tests. Write them or delete the file.

## Song Markers

Follow-ups to dragging markers on the timeline strip.

- Undo and redo for song marker changes. Ctrl+Z ignores them all today: drop, move (dragged or typed), delete, type, intensity, and Snap song markers. Markers are not in `EditSnapshot` (`cleave/viz/edit_history.py`), and undo refuses to run once state has changed outside the history, so every marker edit has to be recorded together, not only drags. Then remove the "Ctrl+Z does not undo" notes from the user guide and the Snap song markers dialog.
- Carry clip edges along with a dragged song marker. Clip edges sitting on a marker stay put when it moves. Holding a modifier key during the drag (not Alt, which ignores snap) could move the edges on that marker with it, on every layer. Needs marker undo first, so the marker and clips undo as one step.
