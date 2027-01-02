# AGENTS.md

Shared agent instructions for Claude Code and Cursor. Path-scoped rules live in `.claude/rules/` (symlinked into `.cursor/rules/`); task skills live in `.claude/skills/` (symlinked into `.cursor/skills/`).

## Cleave

Live Milkdrop/libprojectM editor. Windows app is the product; CLI is for checkout, scripts, and CI.

- Entry: `python -m cleave play`. Commands: `separate`, `play`, `render`, `backup`, `restore`.
- Layers: visualizers (one to eight, default four) and any number of text layers, in one order with the Post-FX line in it (`session.layer_order`). Post-FX and the Washout Guards apply to the layers below the line. In the code, `session.layers`, `layer_z_order`, and slots mean visualizers only; `session.text` holds the rest. Live at display rate; offline fps from `render.fps`.
- Data: `projects/<slug>/`. Override with `CLEAVE_DATA`. Config: `cleave/config_schema/`. Templates: `assets/project-templates/`.
- Stem PCM stays native mono/stereo for projectM; mix playback is stereo; analysis is mono.
- Work list: [docs/dev/todos.md](docs/dev/todos.md).
- User-visible change: same-edit bullet under `## [Unreleased]` in [CHANGELOG.md](CHANGELOG.md) (`### Added` / `Changed` / `Fixed` / `Removed`). Skip refactors, tests, and docs. Do not change `cleave.__version__` or cut a tag unless asked.
- User-visible change: in the same edit, update [README.md](README.md) and the user guide wherever they describe what changed, and add a guide section for a new feature. The guide is one page per area in [docs/user-guide/](docs/user-guide/); [its README](docs/user-guide/README.md) is only the contents (a numbered screenshot of the editor with its key, then every page and its `##` headings), so update it when you add, rename, or remove one. Grep `docs/user-guide/*.md` for the setting or menu name: more than one page may mention it. Fix any statement the change makes wrong (menu paths, key names, labels, defaults). Keep the guide in end-user language ([.claude/rules/documentation-style.md](.claude/rules/documentation-style.md)). If a screenshot in `docs/user-guide/images/` no longer matches the UI, say so in your reply; do not launch the editor to retake it unless asked.

### Locate, then search

Do not glob `**/*.py`, grep the repo root, or spawn an explore subagent to find a home. `docs/dev/plans-completed/` is ignored (`.cursorignore`, and denied in `.claude/settings.json`). Open the files below, then grep only that directory. Tests: `tests/cleave/` mirrors `cleave/`; editor tests are `tests/cleave/viz/`.

- Panel row: `cleave/viz/row_kinds.py`, `row_specs/<domain>.py` (settings, project, layers, track, text_layers, post_fx, layout, stack, timeline), `row_sections.py`
- Mutation / input: `cleave/viz/layer_mutations.py`, matching `*_controls.py`, `wiring.py`
- Shell draw: `cleave/viz/shell_host.py` (layout, mouse events, context menus), then one module per region: `shell_menu_bar.py`, `shell_transport.py`, `shell_preview_status.py` (toasts and frame rate over the preview), `shell_placement.py` (the box and handles over the preview), `shell_placement_grid.py` (the nine-square popover; state in `placement_grid.py`), `shell_navigator.py`, `shell_inspector.py` (rows), `shell_inspector_values.py` (steppers, choices, colour), `shell_inspector_title.py`, `shell_inspector_clips.py` (a text page's clip buttons, above its tabs), `shell_inspector_layers.py` (the Layers page's list), `shell_splitters.py`, `shell_strip.py`; shared helpers in `shell_widgets.py` and `shell_windows.py`
- Drawing text: `cleave/viz/text_cards.py` (drawing, animation), `text_card_layout.py` (size, line breaks), `card_placement.py` (live box), `text_items.py` (looks up a text layer by key, what to call it: `TXT 1: <name>`, or its clip count, and `TextClipGroup`, the clips its pages edit). "Card" in these modules is the drawn panel, not a type of layer. Any clip can have a title
- Text layers: `cleave/text_layers.py` (clips, each with its own `TextLook`: style, placement, animation), `config_schema/text_layers.py` (YAML of one text layer and its clips' looks, and the look new text starts in; `config_schema/layers.py` reads and writes the whole list), `cleave/default_credits.py` (the clips of a new project's credits), `cleave/viz/text_layer_controls.py` (edits to a clip's words, times, and look, add, Fill with lyrics, hold text on screen), `text_layer_menu.py` (menu items shared by the navigator and strip), `timeline_text_edits.py` (clip edits on the strip and from the page's Add clip and Delete clip), `row_specs/text_layers.py`, `cleave/viz/layer_stack.py` (which clip draws), drawn by the modules above
- What layers are called: `cleave/layer_names.py` (`VIZ 1: Drums`, `TXT 1: Chorus`, the strip's short tags, name length), read through `strip_rows.row_name`
- Layer order and the Post-FX line: `cleave/layer_order.py` (row keys, the line, filling in and moving within an order), `cleave/viz/session.py` (`set_layer_order`, the one writer; `above_post_fx`; `stands_apart`), `cleave/viz/layer_stack.py` (draws a run of layers of any type)
- The split screen as a group: `cleave/viz/split_group.py` (who is in it, switching it, placing), rules in `cleave/layer_order.py` (`Arrangement`, `moves`, `dragged_to`); `session.split_group`, `behind_split`, `draws_split`, `drawn_layers`, `guards_act`; its own blend mode and opacity are `layout.split_blend_mode` and `split_opacity_pct`, drawn by `layer_pipeline.py` through `GlCompositor.split_buffer`, and edited on the Mixer (`RowKind.MIXER_SPLIT`); what it hides now is `layer_visibility.hidden_by_split`
- Full mix projects and separating on demand: `cleave/stems.py` (stem counts; 0 is the full mix only), `cleave/viz/stem_count_prompt.py` (the new project, Separate stems, and picked-a-missing-stem dialogs), `cleave/viz/session_loop.py` (runs the split, reopens the project)
- Any layer, whatever its type: `cleave/viz/strip_rows.py` (the one list, front to back, for the navigator, Layers page, and strip: name, type, on/off, lock), `layer_row_controls.py` (add, delete, and every move, of the Post-FX line too), `layer_row_menu.py` (what Add layer offers, Move up, Move down, Move above / below Post-FX), `add_layer_menu.py` (where the Add layer menu opens)
- Draw / type: `overlay_primitives.py`, `theme.py`, `imgui_theme.py`; `row_present_renderers.py` holds inspector value colours and the strip's row header icons
- Live state / YAML: `cleave/viz/session.py`, `cleave/config.py`, `config_schema/<section>.py`, `config_schema/persist.py`
- Frame / GPU: `cleave/viz/layer_pipeline.py` (up to the layers below the Post-FX line), `frame_finish.py` (Post-FX, then the layers above it), `layer_stack.py`, `cleave/gl_*.py`, `layer_composite.py`
- Effect: `cleave/effects/registry.py`, `handlers.py`, handler module
- Shipped preset lists: `cleave/default_blacklist.py`, `cleave/shipped_favourites.py`, their dialogs in `cleave/viz/default_blacklist_controls.py` and `shipped_favourites_controls.py`, builders in `scripts/build_*.py`
- Timeline generate: `cleave/timeline_presets/`
- Row clips: `cleave/viz/row_lanes.py` (every read of a layer's clips, its own or its stem's), `cleave/stem_presence.py` (where a stem plays), `cleave/viz/timeline_stem_controls.py` (the stem settings), `cleave/viz/row_fill_controls.py` (Follow stem, Fill whole song, Clear row, Fill all rows)
- Clip edits: `cleave/viz/timeline_clip_edits.py` (every edit to a layer's clips), `edit_history.py` (undo, and making a stem's clips the row's own), `clip_presets.py` (presets on clips, which locks refuse an edit, and the wording of each refusal)
- Clip edges moved by the time tools, on any type of row: `cleave/clip_edges.py` (the rules for room), `cleave/viz/edge_moves.py` (reads the rows, writes them back, keeps the selection)
- What waits for a take to stop, and its wording: `cleave/viz/take_waits.py`; what stops one first calls `TuningControls.stop_take`
- Layer levels on the frame path: `cleave/viz/layer_visibility.py` (clips, fades, takes, solo)
- Why a layer is or is not on screen: `cleave/viz/on_screen.py` (the on screen now lines and the Mixer card)
- Timeline strip UI: `cleave/viz/strip_rows.py` (which row is which layer or text), `timeline_overlay.py` (compose and caches), then `timeline_strip_state.py` (view state, per-row data), `timeline_strip_layout.py` (geometry, row header buttons), `timeline_strip_static.py` (cached panel), `timeline_strip_live.py` (playhead, flashes, transport, role glyphs), `timeline_strip_flash.py` (blink timing), `timeline_strip_hit.py` (hit testing)
- Context menu: `cleave/viz/context_menu.py` (state), `menu_rows.py` (draw), provider modules (`timeline_context_menu.py`)
- Runtime / window: `cleave/viz/app.py` (runtime, setup, teardown), `live_frame_loop.py` (per-frame loop), `shell_prompts.py` (modal, picker, tap sync on the top layer), `bootstrap.py`, `loading.py`
- CLI / IO: `cleave/cli.py`, `paths.py`, `stems.py`, `separate.py`

## Agent environment

- Python: `/home/fernpa/anaconda3/envs/cleave/bin/python` (same path for `pip`). Never bare `python` / `python3` / `pip`. Never create another env.
- Do not `pip install` unless asked or `requirements.txt` changed in this task. FFmpeg and libprojectM are already installed.
- Tests: `/home/fernpa/anaconda3/envs/cleave/bin/python tests/run_unit_tests.py` (pass `-k <name>` for a local change; full suite only when the change is cross-cutting).
- Do not launch the editor for routine verification (needs display and OpenGL).

## Editor first

Windows users run the frozen editor (Start Menu, desktop, drop on `cleave.exe`) with no terminal. CLI remains for checkout, scripts, and CI.

- Design the in-window path first (overlay, centered modal, or loading screen). No native menu bar means no Win32 menu. An ImGui menu bar in the OpenGL window is the intended chrome.
- Share logic outside viz; the editor presents. CLI may print to stderr when a console exists.
- Every delete or remove action asks in a confirm modal first, from every button, menu, and key, even when Undo covers it. Rules: "Deletes ask first" in [.claude/rules/live-tuning-ui.md](.claude/rules/live-tuning-ui.md).
- Do not ship a feature whose only progress or error channel is stdout/stderr.
- Long jobs (stem split, weight download, offline render, backup) show named status in the window, plus a progress bar when the work reports fraction. Failures use a modal or panel notification.
- CLI-only is fine for CI, `--help` / `--version`, and headless smoke. That does not replace the editor path for the same job.

Open the window first, then run work with progress into the loading screen. Do not finish Demucs (or similar) in the console, then launch the editor.

## No backward compatibility (default)

Unless the user asks for compatibility or a migration path, implement the current design only.

- Rename identifiers, files, functions, and docs to match; update all references in the same change.
- Remove superseded code, config keys, and docs. No aliases, wrappers, parallel paths, or commented-out old code.
- Do not add "previously" / "formerly" prose, dual naming, or deprecated aliases.

Phrases like "no backward compatibility", "clean break", or "full rename" are confirmation: replace fully without asking again.

Ask first only when a large change would drop existing project YAML or user files and the user has not already waived compatibility.

## Concise responses

Lead with the outcome or answer. Skip preamble, tool narration, and recap unless asked.

Include blockers, trade-offs, commands the user needs, and warnings. Scale length to the task: a few sentences for a simple question; what changed and where for an implementation.

## Versioned releases

`main` holds releases only: every commit on `main` is a tagged release (`vX.Y.Z`, including patch cuts such as `v0.3.1`). All work before a release happens on a pre-release branch named after its target (for example `0.5.0`), which merges into `main` only when a release is cut. No alpha, beta, or RC builds: dev builds are frozen and checked, then the release is cut. Process: [docs/dev/releases/README.md](docs/dev/releases/README.md). When asked to cut a release, follow the `cut-release` skill ([.claude/skills/cut-release/SKILL.md](.claude/skills/cut-release/SKILL.md)) (prepare changelog, version, and docs; do not commit, merge, or tag unless the user asks).

- Commit work to the current pre-release branch. Never commit work straight to `main`; if HEAD is `main` and there is no pre-release branch, ask which branch to create. Unreleased bullets: "Cleave" above.
- `__version__` is the target: `X.Y.Z.dev0` on a pre-release branch (set by the branch's first commit), `X.Y.Z` on the cut commit and `main`. Do not change it, add a dated `## [X.Y.Z]` section, tag, merge into `main`, or create a GitHub Release unless asked to cut a release or start a new pre-release branch. Dev builds display as `v0.5.0-dev.404 (9b1f65f6)` (commits since the last release tag, then the hash), from [cleave/build_version.py](cleave/build_version.py).
- The README version badge moves with every commit. On `main` (and on the cut commit itself) it shows the release, such as `v0.5.0`. On a pre-release branch it shows the dev build the Help > About Cleave dialog reports, minus the hash a commit cannot know about itself, such as `v0.5.0-dev.13`. [scripts/version_badge.py](scripts/version_badge.py) writes it for the commit about to be made; run it immediately before every `git commit` (the [scripts/git-hooks/pre-commit](scripts/git-hooks/pre-commit) hook runs it when `core.hooksPath` is `scripts/git-hooks`). Never hand-edit the badge. `--check` exits 1 if the staged badge is stale.
