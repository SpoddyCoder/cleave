# Measured preset traits

Replace hand-assigned preset roles with traits measured once and shipped with Cleave. Generate uses them to stop layers that play together from filling the frame at the same time. Users assign nothing and see no new setting.

Status: nothing built yet. Work in order:

1. **Remove preset roles.** Decided. Does not depend on the rest.
2. **Try the fill budget** on real videos. This decides whether phase 3 happens.
3. **Measure the whole library once and ship the results.** Only if phase 2 succeeds.

## Decisions

- Users never assign or see roles or traits, and Generate gets no new setting for them.
- Preset roles go completely, from existing installs too. No backward compatibility, no migration of role data, no automatic backup.
- A clip's own role stays as internal data only, because the visual limiter and Generate need it.
- The author runs the long measurement once; its results ship with Cleave.

## Why

- **Roles describe a layer's job at a moment, not a preset.** Generate works out who leads from the music. The same preset can lead one phrase and sit behind another, so labelling the preset is hard even for its author, and few users will do it.
- **The default Generate ignores roles.** "New, shuffled from folder" picks each clip's preset at random, without looking at the other layers. Nothing stops several full-frame presets from stacking.
- **Roles could not be measured either.** See below.

## Evidence so far

A throwaway test rendered the 242 presets that had a role (52 bed, 53 pulse, 73 lead, 64 accent) on WSL with the GPU, and repeated 60 of them in another order.

- Predicting the role from the measurements was right about 44% of the time (balanced accuracy; chance is 25%). Only lead was usable. Bed and pulse were hard to tell apart (AUC 0.64).
- Only 38% of presets moved clearly more on synthetic kicks than in silence, against 75% on hi-hat ticks. Matching presets to drums by kick response is not a sound basis.
- Frame fill was repeatable: correlation 0.97, and 88% of presets landed in the same of three bands on the second run. It partly agrees with the `lots-of-black` favourite tag (AUC 0.71 over all 242).
- Fill and reactivity are close to independent (correlation -0.09).

Layering 400 random sets of three presets, screen blend, every layer at full opacity:

| How the three were picked | Frame covered | Stacks with over 20% of the frame near white |
| --- | --- | --- |
| Random | 91% | 24% |
| One each of bed, pulse, and lead | 94% | 18% |
| One full, two mostly black | 95% | 14% |
| One medium, two mostly black | 75% | 2% |

Limits of this evidence: one person's favourites rather than the whole library, brightness only (no colour), and not Cleave's default colour blend or Generate's varied opacities. Phase 2 closes those gaps.

## Traits

Store raw numbers, never bands, so cut-offs can move without measuring again.

| Trait | Measured as | Used for |
| --- | --- | --- |
| Fill | Mean share of the frame with luma above 0.08, on music | The fill budget |
| Reactivity | Motion on music against motion in silence | A mild preference (phase 2 decides whether to keep it) |
| Brightness, near-white share, detail | Means on music | Stored for tuning |
| Motion in silence, on hits, and on music | Mean luma change between frames, per segment | Stored for tuning |
| Colourfulness, main hue | Mean saturation and dominant hue of the visible area, on music | Stored; no use planned yet |

Starting fill bands: **mostly black** below 0.35, **medium** from 0.35 to 0.75, **full** at 0.75 and above.

### Measuring

- 1280x720 at 30 fps, like preset screening. Fill depends on render size ([.claude/rules/projectm-render-size.md](../../../.claude/rules/projectm-render-size.md)), so do not lower it.
- 36 seconds per preset: 4 of music to warm up, 5 of silence, 6 of kicks, 6 of hi-hat ticks, 5 of sustained tone, 10 of music. Ignore the first second of each segment after the warm-up. Keep the sequence whole, since the cut-offs come from it.
- Read back at 160x90, averaged down on the GPU (mipmap level 3 of the 720p texture).
- Lock the preset, turn hard cuts off, and advance projectM's clock by 1/30 second a frame, as `PresetRunner` ([cleave/preset_screening/runner.py](../../../cleave/preset_screening/runner.py)) does.
- On WSL, set `GALLIUM_DRIVER=d3d12`, or it renders on the CPU and takes many times longer.
- Reuse the checker's child processes, crash and hang recovery, and resume ([cleave/preset_screening/scan.py](../../../cleave/preset_screening/scan.py)). Traits are numbers, not pass or fail, so they need their own result message and storage rather than a new `CheckId`.
- The test took about 0.8 seconds of wall time per preset with four processes, so about 3 hours for the 12,705 presets here. Screening caps itself at three (`MAX_JOBS`), which would be nearer 4.

Test signals, stereo at the clip's rate, peaks held to -1 to 1:

| Segment | Signal |
| --- | --- |
| Warm-up, music | `preset-screening-audio.flac`, from 0 s and from 10 s |
| Kicks, two a second | 0.9 x sine at 50 Hz with a short downward pitch sweep (phase `50t + 6(1 - exp(-30t))` cycles), decaying as `exp(-14t)` |
| Hi-hat ticks, two a second | 0.25 x differenced white noise (fixed seed), decaying as `exp(-45t)` |
| Sustained tone | 0.12 x each of sines at 220, 277.2, 329.6, 440, and 660 Hz |

Formulas, on Rec. 709 luma from 0 to 1:

- Motion: mean absolute luma change from one frame to the next, averaged over the segment.
- Reactivity: `log(music motion / (silence motion + 0.001) + 0.001)`. The middle value over the 242 was a ratio of about 2.3, a starting point for splitting steady from lively.
- Near-white share: luma above 0.6 per preset. The stacking test counted a stacked pixel as near white above 0.85.
- Detail: mean absolute difference between neighbouring pixels, across plus down.

## The fill budget

For the layers playing together, at any moment:

1. At most one preset is medium or full. It goes to the lead clip; the others are mostly black.
2. The section sets how far the lead may go: mostly black or medium in an intro, breakdown, or outro; medium elsewhere; medium or full in a chorus or drop.
3. A clip that plays alone may use any band.
4. A preset with no traits counts as medium.

The lead is the clip whose internal role is `lead`. Without song analysis there are no clip roles; use the clip with the highest opacity instead.

Rules for the awkward cases:

- **A preset can outlast its clip.** A clip that continues the preset before it does not pick one. Budget a preset over its whole span, up to the layer's next preset, including soft-cut overlap. If it leads for only part of that span, a layer it overlaps still has to be mostly black.
- **Order of picking.** Pick lead clips first, longest span first, then fill in the others against what is already chosen.
- **Small folders.** If the pool has no preset in the wanted band, take the nearest band. Never leave a clip empty. With **current directory**, each layer keeps its own folder.
- **Vetting.** A `Pick` carries the pool its replacement comes from. Make that the band's pool, so a swap keeps the budget.
- **Kept lists.** "Use current list" is unchanged. "Top up" budgets only its new presets, counting the kept ones where they play.
- **In order from folder** stays exactly in order, with no budget.
- **Timer and projectM layers** switch at times Generate does not plan. The layer with the most lead time draws from medium; the others draw from mostly black.
- **Split layout.** Layers in different regions do not cover each other. Budget only layers that share pixels.
- **Multiply and difference.** Black blacks out the layers under a multiply layer, so the budget is wrong there. Leave multiply and difference layers out of it.

Where it goes: a pure module `cleave/preset_traits.py` (load, bands) and `cleave/timeline_presets/fill_budget.py` (spans and lead in, wanted band per pick out), called from `plan_repopulate` in [cleave/viz/preset_list_populate.py](../../../cleave/viz/preset_list_populate.py). It must plan all layers together; today each is planned on its own.

## Phases

### Phase 1: remove preset roles

A preset stops having a role anywhere. Two different things are called role in the code; keep them apart:

| | Preset role | Clip role |
| --- | --- | --- |
| What | A label a user gave a preset | What a layer is doing during one clip, such as lead |
| Lives in | `roles` table in `cleave.db` | `SlotCue.role`, saved as `role` on a cue in the project YAML |
| Set by | The user | Generate (and, today, the user) |
| This phase | Delete it all | Keep the data, remove every control and label |

**Delete: library and backups**

- [cleave/preset_library.py](../../../cleave/preset_library.py): the `roles` table, `role_of`, `set_role`, `CurationEntry.role`, `with_role`, the role collections, the `[R:x]` markers and their tooltip. Raise `SCHEMA_VERSION` to 5 with an upgrade step that drops the table; the step is what removes roles from existing installs while keeping everything else.
- [cleave/preset_curation.py](../../../cleave/preset_curation.py): role entries, counts, and role changes. The reader stops looking for a role, so older backups still restore their favourites, tags, and blacklist with no special handling. Same for the shipped `default-*.json` files, whose empty `role` values can go when they are next rebuilt.

**Delete: editor**

- Preset right-click menu: the Role submenu, and Screen presets in this folder on a role folder (`preset_context_menu.py`).
- Preset curation: the C key and its role dialog (`preset_curation_controls.py`, `help_content.py`). C on the timeline is a different key binding (cut in) and stays.
- Preset browser: the role folders at the top level, with their help text.
- Screen presets: the Role scope (`preset_screening_scope.py`, `preset_screening_controls.py`).
- Presets > Library: the **with a role** row (`PRESETS_LIBRARY_ROLES` in `row_kinds.py`, `row_sections.py`, `row_specs/settings.py`).
- Populate list: **clip roles** (`preset_list_controls.py`; `plan_from_cue_marker_roles`, `populate_from_cue_marker_roles`, `catalog_has_role_presets`, and `DEFAULT_POPULATE_ROLE` in `preset_list_populate.py`).
- Generate: **new, by clip roles** (`cue roles` in `timeline_presets/repopulate.py`, `timeline_preset_controls.py`, `plan_repopulate`, and `_takes_folder_picks`).
- New clips and "another preset": `ClipPresetPicker` in `clip_presets.py` always picks from the layer's folder, and its callers in `timeline_clip_edits.py` stop passing a role.
- Text that lists roles among the things kept or saved: `curation_backup_controls.py` (including its Role changes line), `blacklist_reset_controls.py`, `new_presets_controls.py`, `cli.py` (`backup --presets`), and the pick-vetting help in `row_specs/settings.py` and `row_specs/track.py`.

**Hide: clip role**

- The clip inspector's **role** row (`TIMELINE_CLIP_ROLE`), for one clip and for several.
- The Role submenu in the clip right-click menu, for one clip and for several (`clip_context_menu.py`).
- The O key on the timeline (`timeline_controls.py`, `help_content.py`), and `set_role` in `timeline_clip_edits.py`.
- `CUE_ROLE_HELP_BLURB`, the marker letters, and the marker help in [cleave/cue_roles.py](../../../cleave/cue_roles.py), once nothing uses them.

Keep `CueRole` and `CUE_ROLES`, `SlotCue.role` and its YAML, the generator's use of roles (`conductor.py`, `plan.py`, `weave.py`, `lanes.py`, `emit.py`, `split_arrange.py`), copy and paste carrying it, and the visual limiter. The limiter dims layers by clip role, unset counting as pulse. The cost of hiding it is that nobody can choose by hand which layer the limiter protects; that is accepted.

**Docs and tests**

- User guide: the Roles section and every other mention, including the marker table, curation keys, clip editing, Populate, Generate, Screen presets, and backup. README: the two mentions, under `backup` and `cleave.db`.
- [.claude/rules/live-tuning-ui.md](../../../.claude/rules/live-tuning-ui.md): the clip inspector groups, clip menu, and `prompt_buttons` example.
- Changelog: a Removed bullet saying roles given to presets are deleted.
- Screenshots likely to go stale: `preset-browser.png`, `preset-curation.png`, `screen-presets.png`, `timeline-clip-menu.png`. Report them; do not retake them unless asked.
- Tests: remove the role ones, and add one that upgrading a version 4 database drops roles and keeps favourites, tags, blacklist, and screening results.

The first start after the update deletes the author's 242 labels. Older backups in the data folder still contain them.

**Done when** the editor, help, dialogs, guide, and README never mention a role for a preset or clip, `[R:` appears nowhere in `cleave/`, a search for `cue_roles` finds only the generator, timeline data and its config, limiter, and clipboard, and the full test suite passes.

### Phase 2: prove the fill budget on real videos

1. Add `scripts/measure_preset_traits.py` and measure all favourites (262 on the author's machine), colour included. Repeat about 60 in another order to check colour is repeatable too.
2. Build the fill budget behind a temporary developer switch, not a setting.
3. For at least four different songs, generate with **my favourites**, budget off and on, and render both offline at 1080p with the limiter off. Generate has no saved seed, so make one timeline and only re-deal its presets, passing the same seeded `rng` to `plan_repopulate` both times.
4. Compare the share of sampled frames that `washout_fraction` ([cleave/washout.py](../../../cleave/washout.py)) reports as washed out, then watch the pairs without knowing which is which.
5. Try the reactivity preference (livelier presets on drum layers) as a third version. Drop it if nobody can see it.

**Go ahead if** the budget at least halves the washed-out frames **and** is preferred in most pairs. Also check for the opposite failure: frames that now look empty. If it fails, tune the cut-offs once; if it still fails, drop the budget and skip phase 3.

### Phase 3: measure the library and ship

1. Run the script once over the four packs. Write `assets/preset-screening/preset-traits.json`: a measurement version, then numbers by preset content hash. Add it to `packaging/cleave.spec`.
2. Check the fill spread over the whole library, since the bands were set on favourites. Move the cut-offs if any band is too thin to pick from.
3. Remove the developer switch; the budget becomes how **new, shuffled from folder** picks.
4. Record how to rerun it when projectM is updated, in the update-dependencies skill.
5. Tests: bands, unknown presets, solo clips, presets that outlast clips, small folders, vet swaps, split, multiply, and a fixed seed giving the same result.
6. Changelog and the guide's Generate section.

### Later, not in this plan

- Measure presets that did not ship with Cleave, alongside screening as you go.
- Apply the budget to Randomize presets and a new project's first fill.
- Use hue to keep layers from clashing.
- Filter the preset browser by fill.

## Open questions

- Is one medium preset too sparse for a "very intense" section, where five layers can play? Phase 2 should include one.
