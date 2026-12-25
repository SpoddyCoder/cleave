# Todos

Must-do items for Cleave. Everything else is iterative enhancements or listed in [roadmap.md](roadmap.md).

---

## Bug Fixes

Outstanding bugs and issues.

- Tests must never open the real preset library. Two in `tests/cleave/viz/test_loading.py` (`test_open_loading_window_uses_first_launch_geometry`, `test_restored_size_ignores_sizes_while_maximised`) and one in `tests/cleave/viz/test_project_menu.py` (`test_structure_signature_stable_for_render_quality_and_range`) open `cleave.db` in the user's data folder. Point `CLEAVE_DATA` at a temporary folder for the whole suite, so no test can reach real user data.
- An offline render can freeze and still report success. One of 11 full-length renders (three at once, WSL, D3D12) repeated a single frame from 3:10 to the end, and the same stretch rendered again was fine. The graphics device was probably lost. Check for a lost OpenGL context during a render, and stop with an error instead of finishing a frozen video.
