# Measured preset traits

Replace hand-assigned preset roles with traits measured once and shipped with Cleave. Generate uses them to stop layers that play together from filling the frame at the same time. Users assign nothing and see no new setting.

Status: phase 1 is done. Phase 2 is next, starting at its step 1; none of its code is written. Work in order:

1. **Remove preset roles.** Done.
2. **Try the fill budget** on real videos. This decides whether phase 3 happens.
3. **Measure the whole library once and ship the results.** Only if phase 2 succeeds.

## Decisions

- Users never assign or see roles or traits, and Generate gets no new setting for them.
- Preset roles go completely. No backward compatibility, no migration of role data, no automatic backup.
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
- Frame fill was repeatable: correlation 0.97, and 88% of presets landed in the same of three bands on the second run.
- Fill and reactivity are close to independent (correlation -0.09).

### Fill against the author's tags

The author's 262 favourites each carry exactly one tag. Two of the tags describe fill and were graded by eye: `lots-of-black` (98) and `full-colour-wash` (75). Both were measured in full, and the two tags separate well on fill (AUC 0.94, 95% interval 0.90 to 0.97).

| Tag | Presets | Median fill | Below 0.35 | 0.35 to 0.75 | 0.75 and above |
| --- | --- | --- | --- | --- | --- |
| `lots-of-black` | 98 | 0.31 | 54 | 36 | 8 |
| `full-colour-wash` | 75 | 0.93 | 1 | 13 | 61 |

- The 0.35 cut-off looks too strict: it misses 44 of the 98 `lots-of-black` presets. The single cut that best separates the two tags is about 0.69, chosen and scored on the same presets, so treat it as a guide.
- The other 89 favourites (`a-tier` and `b-tier`) range from nearly black to full. Those tags say nothing about fill, so there is no hand-graded medium group.
- The tags check the measurement. They do not show that a fill budget makes better videos.

### Stacking

Layering 400 random sets of three presets, screen blend, every layer at full opacity:

| How the three were picked | Frame covered | Stacks with over 20% of the frame near white |
| --- | --- | --- |
| Random | 91% | 24% |
| One each of bed, pulse, and lead | 94% | 18% |
| One full, two mostly black | 95% | 14% |
| One medium, two mostly black | 75% | 2% |

Limits of this evidence: mostly one person's picks rather than the whole library (135 of the 242 are current favourites), brightness only (no colour), and not Cleave's default colour blend or Generate's varied opacities. Phase 2 closes those gaps.

## Traits

Store raw numbers, never bands, so cut-offs can move without measuring again.

| Trait | Measured as | Used for |
| --- | --- | --- |
| Fill | Mean share of the frame with luma above 0.08, on music | The fill budget |
| Reactivity | Motion on music against motion in silence | A mild preference (phase 2 decides whether to keep it) |
| Brightness, near-white share, detail | Means on music | Stored for tuning |
| Motion in silence, on hits, and on music | Mean luma change between frames, per segment | Stored for tuning |
| Colourfulness, main hue | Mean saturation and dominant hue of the visible area, on music | Stored; no use planned yet |

Starting fill bands: **mostly black** below 0.35, **medium** from 0.35 to 0.75, **full** at 0.75 and above. Phase 2 sets the final cut-offs from the tags; the mostly black limit probably belongs nearer 0.5, but looser presets also cover more of the frame when stacked.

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

### Phase 1: remove preset roles (done)

Presets have no role anywhere: not in the library, backups, editor, help, or guide. What phase 2 needs to know:

- **Clip roles remain as internal data.** `SlotCue.role` (`CueRole` in [cleave/cue_roles.py](../../../cleave/cue_roles.py)) is still written by Generate, saved in the project YAML, carried by copy and paste, and read by the visual limiter, where unset counts as pulse. Nothing in the editor shows or changes it. The fill budget reads its lead from here.
- **`plan_repopulate` picks only from folders.** Its modes are `directory random`, `directory sequential`, `keep`, and `top up`, and it no longer takes a `catalog`. It still takes `rng`, and still plans each layer on its own.
- **`ClipPresetPicker`** (new clips and Pick another) picks from the layer's folder, without the budget.
- **The library is schema version 5, with no upgrade steps.** An older `cleave.db` does not open. The author's is already converted. Older curation backups restore without their roles, and a preset that had only a role is skipped.
- The 242 role labels used in the evidence above survive only in curation backups made before this phase.

Left over: `preset-browser.png`, `preset-curation.png`, `screen-presets.png`, and `timeline-clip-menu.png` in the user guide probably show roles and need retaking. The editor has not been checked by eye since the removal. Three tests open the real preset library (see [todos.md](../todos.md)).

### Phase 2: prove the fill budget on real videos

The code and data behind the evidence above were throwaway, so step 1 starts from the "Measuring" section and measures every favourite again. The tags are in the `favourite_tags` table of the author's `cleave.db`, keyed by preset content hash; open it read-only.

1. Add `scripts/measure_preset_traits.py` and measure all favourites (262 on the author's machine), colour included. Repeat about 60 in another order to check colour is repeatable too.
2. Look at the clearest mismatches between tag and fill by eye, to learn whether the measurement or the tag is off. Start with "the adventures of prismo jenkins - water mix" (`lots-of-black`, fill 1.00) and "noysez award losing bennett" (`full-colour-wash`, fill 0.31).
3. Set the cut-offs from part of the two tagged groups and check them on the rest. Repeat the stacking test with the new cut-offs before settling on them.
4. Build the fill budget behind a temporary developer switch, not a setting.
5. For at least four different songs, generate with **my favourites** in three versions, and render each offline at 1080p with the limiter off:
   - **Off:** no budget.
   - **Measured:** bands from measured fill.
   - **Tags:** `lots-of-black` counts as mostly black and `full-colour-wash` as full, whatever they measured. Other favourites keep their measured band. This shows how good the budget can be when the bands match the author's eye.

   Generate has no saved seed, so make one timeline per song and only re-deal its presets, passing an `rng` with the same seed to `plan_repopulate` each time.
6. Compare the share of sampled frames that `washout_fraction` ([cleave/washout.py](../../../cleave/washout.py)) reports as washed out, then watch the versions without knowing which is which.
7. Try the reactivity preference (livelier presets on drum layers) as a fourth version. Drop it if nobody can see it.

**Go ahead if** the measured budget at least halves the washed-out frames **and** is preferred to no budget for most songs. Also check for the opposite failure: frames that now look empty. If neither the measured nor the tags version passes, the budget is the problem rather than the measuring: drop it and skip phase 3. If only the tags version passes, tune the cut-offs once; if the measured version still fails, drop the budget and skip phase 3.

### Phase 3: measure the library and ship

1. Run the script once over the four packs. Write `assets/preset-screening/preset-traits.json`: a measurement version, then numbers by preset content hash. Add it to `packaging/cleave.spec`.
2. Check the fill spread over the whole library, since the cut-offs were set on favourites. Move the cut-offs if any band is too thin to pick from.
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
