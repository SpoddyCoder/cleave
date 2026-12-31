---
description: Persist, session authority, effects registry, frame path, and config-schema invariants
paths:
  - "cleave/**/*.py"
  - "tests/cleave/**/*.py"
globs:
  - "cleave/**/*.py"
  - "tests/cleave/**/*.py"
alwaysApply: false
---

# Architecture

Prefer a cohesive abstraction over bolting onto an existing class when a change spans packages. Editor draw/rows: [live-tuning-ui](live-tuning-ui.md).

- **One list of layers.** The project file's `layers` is a list, front to back, in any mix of types, each with an `id` and a `type` (`visualizer`, `text`, or `post_fx` for the one Post-FX line). A visualizer with `follow_stem` off has its own `baseline` and `cues`. `config_schema/layers.py` reads and writes it. The session keeps visualizers and text apart, and their one order in `session.layer_order`, which only `set_layer_order` writes. With split screen on, the visualizers in it (`in_split`, not placed, below the line) are next to each other there; `split_group.py` changes the order, `in_split`, and the switch together.
- **Persist once.** New persisted fields go through `persisted_session_payload` in `cleave/config_schema/persist.py`.
- **Session owns live creative state.** After `session_from_cfg`, `TuningSession` owns layer creative fields. `CleaveConfig` is YAML bootstrap, immutable paths, and editor prefs. Text layer words, colours, margin, and padding are session-owned. Do not read leftover `cfg.layers` creative fields on the frame path or persist.
- **Dirty tracking is computed.** Mutate session; never reintroduce `mark_config_dirty()`.
- **Thin feature controllers.** `TuningControls` coordinates focus and input; feature work lives in `*_controls`. `make_tuning_controls` in `wiring.py` only assembles.
- **Readiness in types.** Prefer `VisualizerSeed` / `VisualizerCore` / live and render runtimes over optional fields plus `assert`.
- **Typed DI.** Pass small typed contexts (`ShellContext`, `CommandContext`), not dicts of lambdas or `setattr` by string.
- **Public APIs across modules.** No cross-module underscore imports.
- **One default per setting.** Defaults live in `cleave/config_schema/` submodules. Session and view-state dataclasses import those constants. `tests/cleave/test_config.py` source-scans for this.
- **Descriptor-driven config.** `editor`, `render.post_fx`, and each text layer use descriptors. `timeline` and the visualizers use bespoke parse. Importers use submodule paths; `config_schema/__init__.py` has no re-exports.
- **Registry-driven effects.** New effect = registry entry + handler module. No per-effect branches in `cleave/effects/runtime.py`. `cleave/effects/` does not import viz; it consumes `LayerEffectState`.
- **Shared frame path.** Live and offline call `frame_finish`. Layer composite goes through `LayerFramePipeline.composite`. Wipes are an explicit `MaskTransition`.
- **projectM time is monotonic.** `ProjectMFrameClock` via `set_frame_time`. Song playhead is for PCM, timeline, and effects only.
- **`enabled` gates the frame path.** Each `render.post_fx` effect and each text layer has its own `enabled`; there is no block-wide switch.
