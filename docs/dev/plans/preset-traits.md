# Measured preset traits

Replace hand-assigned preset roles with traits measured once and shipped with Cleave. Generate uses them to stop layers that play together from filling the frame at the same time. Users assign nothing; Generate gets one new choice, **frame fill**.

Status: done. The fill budget passed on favourites (see [Phase 2 results](#phase-2-results)) and on the whole library (see [Phase 3 results](#phase-3-results)), and frame fill ships with balanced as the default. All that is left is retaking the guide's `help-in-dialog.png`, which shows the Generate dialog without frame fill. The phases were:

1. **Remove preset roles.** Done.
2. **Try the fill budget** on real videos. Done: go ahead.
3. **Measure the whole library once, add the frame fill choice, and ship.** Done.

## Decisions

- Users never assign or see roles or traits.
- The fill budget ships, using measured fill. The trial's tags version is not needed.
- Generate gets one new choice, **frame fill** (see [Frame fill](#frame-fill)). This replaces an earlier decision to add no setting: the author's rankings differed by taste, not by quality. There is no second knob for emptiness, because nothing measured matched what the author called empty.
- No preference for livelier presets on drum layers. It showed no clear benefit.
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
| Reactivity | Motion on music against motion in silence | Stored; the preference tried in phase 2 was dropped |
| Brightness, near-white share, detail | Means on music | Stored for tuning |
| Motion in silence, on hits, and on music | Mean luma change between frames, per segment | Stored for tuning |
| Colourfulness, main hue | Mean saturation and dominant hue of the visible area, on music | Stored; no use planned yet |

Starting fill bands: **mostly black** below 0.35, **medium** from 0.35 to 0.75, **full** at 0.75 and above. Phase 2 moved the mostly black limit to 0.45 (`MEDIUM_FILL` in [cleave/preset_traits.py](../../../cleave/preset_traits.py)) and kept full at 0.75.

### Measuring

- 1280x720 at 30 fps, like preset screening. Fill depends on render size ([.claude/rules/projectm-render-size.md](../../../.claude/rules/projectm-render-size.md)), so do not lower it.
- 40 seconds per preset: 4 of music to warm up, 5 of silence, 6 of kicks, 6 of hi-hat ticks, 5 of sustained tone, 14 of music. Ignore the first second of each segment after the warm-up, and the first 4 of the last music: after the quiet tone, many presets flash white for a few seconds. Keep the sequence whole, since the cut-offs come from it.
- Read back at 160x90, averaged down on the GPU (mipmap level 3 of the 720p texture).
- Lock the preset, turn hard cuts off, and advance projectM's clock by 1/30 second a frame, as `PresetRunner` ([cleave/preset_screening/runner.py](../../../cleave/preset_screening/runner.py)) does.
- On WSL, set `GALLIUM_DRIVER=d3d12`, or it renders on the CPU and takes many times longer.
- Reuse the checker's child processes, crash and hang recovery, and resume ([cleave/preset_screening/scan.py](../../../cleave/preset_screening/scan.py)). Traits are numbers, not pass or fail, so they need their own result message and storage rather than a new `CheckId`.
- Phase 2 took 1.1 to 1.2 seconds of wall time per preset with four or five processes on an otherwise idle machine, for the shorter 36 second sequence. Allow 4 to 5 hours for the 12,705 presets here. Run nothing else heavy meanwhile: software video encoding alongside made good presets time out.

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

Where it is: [cleave/preset_traits.py](../../../cleave/preset_traits.py) (load, bands), [cleave/timeline_presets/fill_budget.py](../../../cleave/timeline_presets/fill_budget.py) (spans and lead in, bands per pick out), and [cleave/viz/fill_budget_spans.py](../../../cleave/viz/fill_budget_spans.py) (the session as spans), called from `plan_repopulate` in [cleave/viz/preset_list_populate.py](../../../cleave/viz/preset_list_populate.py) when it is given `band_of`.

### Frame fill

A choice in the Generate dialog, beside density. Density sets how many layers play; frame fill sets how much of the frame they cover.

| Choice | The budget |
| --- | --- |
| Airy | The lead is medium at most, even in a chorus or drop |
| Balanced (default) | The rules above, as tried in phase 2 |
| Full | The lead may be medium or full anywhere, and an intense or very intense section allows a second medium preset |
| Anything | No budget: Generate as it was |

Airy never picks a full preset, even for a clip that plays alone. The second medium preset under Full goes only to one that shows within intense sections, give or take a fade. The author compared all four on video in phase 3, and the names and rules stand.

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

**The test was to go ahead if** the measured budget at least halves the washed-out frames **and** is preferred to no budget for most songs. Also check for the opposite failure: frames that now look empty. If neither the measured nor the tags version passes, the budget is the problem rather than the measuring: drop it and skip phase 3. If only the tags version passes, tune the cut-offs once; if the measured version still fails, drop the budget and skip phase 3.

#### Phase 2 results

Built: [scripts/measure_preset_traits.py](../../../scripts/measure_preset_traits.py), [cleave/preset_traits.py](../../../cleave/preset_traits.py), [cleave/timeline_presets/fill_budget.py](../../../cleave/timeline_presets/fill_budget.py), and [cleave/viz/fill_budget_spans.py](../../../cleave/viz/fill_budget_spans.py). The developer switch is the environment variable `CLEAVE_FILL_BUDGET`, set to a results file from the script. Phase 3 removed it. The trial's own scripts, results, and videos have been deleted.

**Measuring.** All 262 favourites measured. Fill repeated at 0.99 over 60 presets in another order, and saturation at 0.96. Main hue is weaker: within 30 degrees for 88% of 60 presets measured twice (same order, separate runs), so treat it as rough.

**Mismatches.** Many `lots-of-black` presets that measured full were flashing white just after the tone, which the longer settling time fixes. With it the tags separate at AUC 0.95, up from 0.94. Others are a real difference of meaning: a dim grey or dim colour background counts as filled (prismo jenkins), and a busy but dark preset counts as mostly black (noysez award).

**Cut-offs.** Below 0.45 are 77% of `lots-of-black` and 1% of `full-colour-wash`; at or above 0.75 are 5% and 83%. The single cut that best separates the tags, chosen on half of them, was right for 87.5% of the other half (balanced). The 0.45 limit itself was picked from the table of all of them, not held out.

| Three favourites, screen blend | Frame covered | Stacks with over 20% near white |
| --- | --- | --- |
| Random | 94% | 30% |
| One full, two mostly black | 96% | 23% |
| One medium, two mostly black | 81% | 3% |
| Three mostly black | 56% | 0% |

**Videos.** Four songs, one timeline and one deal each, every layer drawing from all favourites, 1080p, limiter off, other Washout Guards on. Three songs have a "very intense" drop: section types were guessed from loudness, on the author's marker times in sights-and-sounds-26. buttercup-24 has no markers. Frames were sampled four times a second. A frame is washed out when `washout_fraction` passes 0.45, where the Mixer's lamp lights.

| Version | Washed-out frames | Mean washout share | Frame visible | Under 15% visible | Under 5% visible |
| --- | --- | --- | --- | --- | --- |
| Off | 1.8% | 3.9% | 75% | 7% | 4% |
| Measured | 0.0% | 0.8% | 55% | 11% | 3% |
| Tags | 0.5% | 1.9% | 57% | 10% | 4% |
| Measured, livelier drum layers | 0.4% | 1.1% | 53% | 12% | 4% |

- The measured budget passes the first test: washed-out frames fell in every song. They were rare to begin with, though (0.1%, 0.6%, 3.2%, and 4.7% by song), so this is weak evidence on its own.
- The cost is a darker, emptier picture: mean brightness fell by about 40%.
- The rules leave no medium or full preset on screen for 36% to 51% of each song. A lead whose preset overlaps a longer lead has to be mostly black, and then nothing takes its place. If the budget ever looks empty, let a layer be medium when nothing it overlaps is.
- With the real **my favourites** choice each layer gets one favourite collection at random, so a layer given only `full-colour-wash` cannot follow the budget. The trial did not cover this. The same limit applies to any single folder.

**Blind viewing.** The author ranked three of the songs without knowing the versions, and skipped drumwah-24 as not indicative.

| Song | 1st | 2nd | 3rd | 4th |
| --- | --- | --- | --- | --- |
| buttercup-24 | Measured | Off | Livelier drums | Tags |
| sights-and-sounds-26 | Measured | Tags and livelier drums (tied) | | Off |
| lofiopus | Livelier drums | Tags | Measured | Off |

- **Outcome: go ahead.** Measured beat no budget in all three songs, and also passed on washed-out frames.
- The author marked "washed out" for too busy as well as too bright. Only no budget got a full "yes" (sights-and-sounds-26). Busy moments were short and mostly suited the intense parts of the song, so they are a matter of taste, not a fault.
- The only full "yes" for empty was no budget on lofiopus, which had the most of its frame lit (81%). How much of the frame is lit does not predict what looks empty.
- The author found every version good and curated, and expects some rankings would change on another viewing. With three songs and one deal each, treat the order as encouraging, not proven.
- Every version drew from favourites, no budget included, so part of that quality comes from the favourites. The default Generate draws from the whole library, which has not been tried.

### Phase 3: measure the library and ship (done)

1. Decide whether to include the author's blacklisted presets, then run the script once over the four packs, on an otherwise idle machine. The script skips them today, and a preset with no traits counts as medium for everyone else. Write `assets/preset-screening/preset-traits.json`: a measurement version, then numbers by preset content hash. Add it to `packaging/cleave.spec`.
2. Check the fill spread over the whole library, since the cut-offs were set on favourites. Move the cut-offs if any band is too thin to pick from.
3. Add **frame fill** to the Generate dialog, with the four choices, and keep the last choice as the dialog's other choices are kept.
4. Render Airy, Balanced, and Full for the author to watch, on songs from phase 2. Include presets from the whole library, not only favourites, against Anything. If the budget does not help there, stop and rethink before shipping.
5. Remove the developer switch (`CLEAVE_FILL_BUDGET`); the budget becomes how **new, shuffled from folder** and **top up** pick.
6. Record how to rerun the measuring when projectM is updated, in the update-dependencies skill.
7. Tests: the four choices and loading the shipped file. The budget's own rules are covered already.
8. Changelog, README, and the guide's Generate section.
9. Delete the trial files, once the author agrees.

#### Phase 3 results

Every step is done. Blacklisted presets are measured too, since they are not blacklisted for everyone.

**The measurement.** All 12,705 presets measured, none failed, at 1.18 seconds each with five processes. The raw results are in `/home/fernpa/.local/share/cleave/preset-traits/traits.jsonl` on the author's machine. Against phase 2, the 262 favourites' fill has a correlation of 0.97, and 92% stay in the same band.

**The spread.** The cut-offs stay as they are: no band is too thin.

| Presets | Mostly black | Medium | Full |
| --- | --- | --- | --- |
| Whole library, without the author's blacklist | 31% | 20% | 49% |
| cream-of-the-crop | 33% | 21% | 46% |
| projectm-classic | 25% | 16% | 60% |

Of the 197 folders that hold presets, 15 have none that are mostly black and 18 have none that are medium. A layer given one of those gets the nearest band. 43 folders have fewer than three mostly black presets, so a layer there repeats them.

**The videos.** Each song kept one timeline and one random library folder per layer, and only its presets were dealt again for each choice. Rendered at 1080p with the limiter off. There were 11 videos rather than 12: on buttercup-24, which has no song markers, airy and balanced picked the same presets.

**Blind viewing.** The author ranked the versions of each song without knowing which was which.

| Song | 1st | 2nd | 3rd | 4th |
| --- | --- | --- | --- | --- |
| buttercup-24 | Balanced (same as airy) | Full | Anything | |
| sights-and-sounds-26 | Airy | Balanced | Full and anything (tied) | |
| lofiopus | Anything | Full | Airy | Balanced (void: the video froze) |

- Balanced beat anything in both songs where it could be judged. In lofiopus anything also beat airy and full, so the budget helps on library picks but does not always win. With three songs and one deal each, this is encouraging, not proven.
- Nothing looked empty or too dark, in any version. Only anything got a full "yes" for washed out (two songs of three).
- If anything, the videos were too busy, always in step with the song. Frame fill does not measure busyness; detail and motion are stored if that is ever worth trying.
- **Outcome: ship as built**, with balanced as the default.
- The author liked these much less than phase 2's, which drew from favourites. Curated presets matter at least as much as how they are layered (see Author's favourites in the [roadmap](../roadmap.md)).
- lofiopus balanced froze completely at 3:10, all layers at once, and stayed frozen to the end. The same stretch rendered again on its own was fine, so it was not a preset or the budget. Three renders were sharing the GPU under WSL; losing the graphics device is the likely cause, not a proven one. The render still reported success (see [todos.md](../todos.md)).

### Later, not in this plan

- Measure presets that did not ship with Cleave, alongside screening as you go.
- Apply the budget to Randomize presets and a new project's first fill.
- Use hue to keep layers from clashing.
- Filter the preset browser by fill.

## Open questions

- Is one medium preset too sparse for a "very intense" section with five layers? With four layers nobody complained, and Full allows a second.
