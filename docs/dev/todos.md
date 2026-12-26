# Todos

Must-do items for Cleave. Everything else is iterative enhancements or listed in [roadmap.md](roadmap.md).

---

## Bug Fixes

Outstanding bugs and issues.

- An offline render can freeze and still report success. One of 11 full-length renders (three at once, WSL, D3D12) repeated a single frame from 3:10 to the end, and the same stretch rendered again was fine. The graphics device was probably lost. Check for a lost OpenGL context during a render, and stop with an error instead of finishing a frozen video.

## Song Markers

Follow-ups to dragging markers on the timeline strip.

- Undo and redo for song marker changes. Ctrl+Z ignores them all today: drop, move (dragged or typed), delete, type, intensity, and Snap song markers. Markers are not in `EditSnapshot` (`cleave/viz/edit_history.py`), and undo refuses to run once state has changed outside the history, so every marker edit has to be recorded together, not only drags. Then remove the "Ctrl+Z does not undo" notes from the user guide and the Snap song markers dialog.
- Carry clip edges along with a dragged song marker. Clip edges sitting on a marker stay put when it moves. Holding a modifier key during the drag (not Alt, which ignores snap) could move the edges on that marker with it, on every layer. Needs marker undo first, so the marker and clips undo as one step.
