---
name: change-touchpoints
description: Adding or changing a persisted YAML/session field, panel row, text layer, effect, post-FX pass, or config default. Exact files to edit; do not grep for a serializer or draw branch.
---

# Change touchpoints

Open these files; do not search for a parallel serializer or a `RowKind` branch in draw/controls.

**Persisted knob (config + UI)**

1. Default + parse in the matching `cleave/config_schema/` submodule (not `__init__.py`).
2. Session field in `cleave/viz/session.py`; import the default constant (no new literals).
3. Persist only via `persisted_session_payload` in `config_schema/persist.py`.
4. `RowKind` in `row_kinds.py`; `SPECS` in `row_specs/<domain>.py`. A new field is a `SectionNode` child of its page's `SectionDef` in `row_sections.py` (the page list is in `.claude/rules/live-tuning-ui.md`). A new visualizer field is a `RowKind` + `RowSpec` in `row_specs/track.py` and a child of `TRACK_SECTION` or one of the visualizer page sections. A new text layer field is one in `row_specs/text_layers.py` and a child in `text_layer_section` when it is a switch of the layer, in `text_clip_section` when it is a clip's words or times, or in `text_style_section`, `text_placement_section`, or `text_animation_section` when it is part of a clip's look. A new page also needs a navigator entry in `navigator.py`, a section mapping in `inspector.py`, and a header mapping in `row_hotkeys.py`.
5. Mutate via `LayerMutations` or public `*_controls`. Wire new controllers in `wiring.py`.
6. If the field gates row presence, add it to `view_state_structure_signature()` in `tuning_view_state.py` and a `test_structure_signature_invalidates_on_*` test in `tests/cleave/viz/test_view_state_structure.py`.

**Layer field in the file:** `config_schema/layers.py` reads and writes the one `layers` list. A text layer's own fields are descriptors in `config_schema/text_layers.py` (`TEXT_LAYER_FIELDS`), as are those of a clip's look (`TEXT_LOOK_FIELDS`, flattened for the rows by `TextLayerLook` in `viz/text_items.py`); a visualizer's are parsed in `config_schema/layers.py`. Key names use underscores. What every type shares (name, on/off, lock, order) is read through `cleave/viz/strip_rows.py`, so add a new shared field there. A text layer's lock is checked in `TextLayerControls`, not in the page or menu.

**Effect:** `effects/registry.py` + handler module + `handlers.py`. No branch in `effects/runtime.py`. Consume `LayerEffectState`; do not import viz.

**Post-FX / text layer `enabled`:** skip the block on the frame path (`frame_finish.py` / `post_fx.py`), not only dim the panel. Each Post-FX effect and text layer gates on its own `enabled`.

**Docs:** a user-visible change also updates [README.md](../../../README.md) and the page of [docs/user-guide/](../../../docs/user-guide/) that covers it in the same edit (rule in `AGENTS.md`, style in `.claude/rules/documentation-style.md`).
